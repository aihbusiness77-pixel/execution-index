"""Per-collection fee schedules.

A pool's fee tier is not always constant. Concentrated liquidity pools on
Algebra based protocols, such as Camelot, SushiSwap V3 and Ramses, expose a
dynamic fee that the protocol may change over time. Reading the fee once when
the universe was frozen and reusing it for every later swap would silently
misstate the fee that was actually charged.

The collector therefore samples ``fee()`` on chain at several points inside
the collection window and stores the result as a schedule of constant fee
segments. Each swap is then charged the fee that was in force at its own
block, and every segment records how the value was obtained:

``on_chain``
    The value was read on chain at a block inside the segment.

``on_chain_nearest``
    The historical read failed, which happens on public endpoints that do
    not serve state older than roughly ten thousand blocks. The nearest
    available read was reused and the segment is flagged.

``frozen``
    The fee of an immutable pool is reused from the value captured when the
    universe was frozen. This is only used for constant fee pools.

Immutable pools are sampled at three points across the window and a
disagreement between those points would be reported. Variable fee pools are
sampled finely, because their fee can move by a meaningful amount inside a
window that is only a few thousand blocks wide.
"""

from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from typing import Any, Sequence

from .rpc import SELECTOR_FEE, JsonRpc

# How many blocks apart a variable fee pool is sampled.
DEFAULT_PROBE_STEP = 500

# How many points an immutable pool is sampled at.
CONSTANT_POOL_PROBES = 3

# How many fee reads are issued at the same time.
READ_WORKERS = 8


@dataclass(frozen=True)
class FeeSegment:
    """A range of blocks over which the pool fee is constant."""

    from_block: int
    to_block: int
    fee_ppm: int
    source: str
    probed_at_block: int | None = None

    def contains(self, block_number: int) -> bool:
        return self.from_block <= block_number <= self.to_block


@dataclass(frozen=True)
class FeeSchedule:
    """The fee history of one pool over one collection window."""

    pool_address: str
    from_block: int
    to_block: int
    segments: tuple[FeeSegment, ...]
    constant: bool
    frozen_fee_ppm: int

    def fee_at(self, block_number: int) -> tuple[int, str]:
        """Return the fee in parts per million and its provenance."""
        for segment in self.segments:
            if segment.contains(block_number):
                return segment.fee_ppm, segment.source
        if self.segments:
            nearest = min(
                self.segments,
                key=lambda segment: min(
                    abs(block_number - segment.from_block),
                    abs(block_number - segment.to_block),
                ),
            )
            return nearest.fee_ppm, nearest.source
        return self.frozen_fee_ppm, "frozen"

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["segments"] = [asdict(segment) for segment in self.segments]
        return payload


def _read_fee(rpc: JsonRpc, pool_address: str, block_number: int) -> int | None:
    """Read ``fee()`` at a historical block, or ``None`` if unavailable."""
    try:
        raw = rpc.eth_call(pool_address, SELECTOR_FEE, block=hex(block_number))
    except Exception:
        return None
    if not raw or raw in ("0x", ""):
        return None
    try:
        return int(raw, 16)
    except ValueError:
        return None


def _read_fees_at(
    rpc: JsonRpc,
    addresses: Sequence[str],
    block_number: int,
    workers: int = READ_WORKERS,
) -> dict[str, int]:
    """Read ``fee()`` for many pools at one block.

    The batch is attempted first, because one request costs less than many.
    An endpoint that rejects batches, or that serves no state at that
    block, leaves some or all of the pools unread, and the missing ones
    are then read one at a time, a few at a time.
    """
    if not addresses:
        return {}
    block = hex(block_number)
    readings: dict[str, int] = {}

    try:
        results = rpc.eth_calls(
            [(address, SELECTOR_FEE) for address in addresses], block=block
        )
        for address, raw in results.items():
            try:
                readings[address.lower()] = int(raw, 16)
            except (TypeError, ValueError):
                continue
    except Exception:
        pass

    missing = [address for address in addresses if address.lower() not in readings]
    if not missing:
        return readings

    def read(address: str) -> tuple[str, int | None]:
        try:
            raw = rpc.call("eth_call", [{"to": address, "data": SELECTOR_FEE}, block])
            if not raw or raw in ("0x", ""):
                return address, None
            return address, int(raw, 16)
        except Exception:
            return address, None

    with ThreadPoolExecutor(max_workers=workers) as executor:
        for address, value in executor.map(read, missing):
            if value is not None:
                readings[address.lower()] = value
    return readings


def _probe_blocks(
    from_block: int, to_block: int, step: int, count: int | None = None
) -> list[int]:
    """Blocks at which the fee is sampled, oldest first."""
    if count is not None and count > 1:
        span = max(1, to_block - from_block)
        points = [from_block + (span * index) // (count - 1) for index in range(count)]
        return sorted(set(points))
    blocks: list[int] = []
    block = from_block
    while block <= to_block:
        blocks.append(block)
        block += step
    if not blocks or blocks[-1] != to_block:
        blocks.append(to_block)
    return blocks


def build_schedules(
    rpc: JsonRpc,
    universe: Sequence[dict[str, Any]],
    from_block: int,
    to_block: int,
    probe_step: int = DEFAULT_PROBE_STEP,
    state_rpc: JsonRpc | None = None,
) -> dict[str, FeeSchedule]:
    """Build a fee schedule for every pool in the universe.

    The fee of a pool whose fee tier is immutable by construction is sampled
    at three points. The fee of a pool with a dynamic fee tier is sampled at
    a fine interval. Both are read on chain.

    The state reads are made through ``state_rpc`` when one is given. The
    public endpoints serve state for only the last few thousand blocks, so
    a window that was collected a day ago cannot be priced exactly through
    them, while an endpoint that serves the archive can.
    """
    reader = state_rpc or rpc
    constant_pools = [
        pool for pool in universe if not pool.get("variable_fee", False)
    ]
    variable_pools = [
        pool for pool in universe if pool.get("variable_fee", False)
    ]

    readings: dict[str, list[tuple[int, int]]] = {}

    def probe(group: list[dict[str, Any]], blocks: list[int]) -> None:
        addresses = [pool["address"].lower() for pool in group]
        for block in blocks:
            values = _read_fees_at(reader, addresses, block)
            for address, fee_ppm in values.items():
                readings.setdefault(address, []).append((block, fee_ppm))

    if constant_pools:
        probe(
            constant_pools,
            _probe_blocks(from_block, to_block, probe_step, count=CONSTANT_POOL_PROBES),
        )
    if variable_pools:
        probe(variable_pools, _probe_blocks(from_block, to_block, probe_step))

    schedules: dict[str, FeeSchedule] = {}
    for pool in universe:
        address = pool["address"].lower()
        frozen = int(pool.get("fee_ppm", 0))
        variable = bool(pool.get("variable_fee", False))
        points = sorted(readings.get(address, []))
        if not points:
            schedules[address] = FeeSchedule(
                pool_address=address,
                from_block=from_block,
                to_block=to_block,
                segments=(
                    FeeSegment(
                        from_block=from_block,
                        to_block=to_block,
                        fee_ppm=frozen,
                        source="frozen",
                    ),
                ),
                constant=True,
                frozen_fee_ppm=frozen,
            )
            continue

        distinct = {fee for _block, fee in points}
        constant = len(distinct) == 1

        segments: list[FeeSegment] = []
        for index, (block, fee_ppm) in enumerate(points):
            segment_start = from_block if index == 0 else block
            segment_end = points[index + 1][0] - 1 if index + 1 < len(points) else to_block
            if segment_end < segment_start:
                segment_end = segment_start
            source = "on_chain" if index > 0 or block == from_block else "on_chain_nearest"
            if not variable:
                # The fee tier of an immutable pool cannot change, so a
                # reading from anywhere in the window applies to the whole
                # window. The samples confirm that the value did not move.
                source = "on_chain"
            segments.append(
                FeeSegment(
                    from_block=segment_start,
                    to_block=segment_end,
                    fee_ppm=fee_ppm,
                    source=source,
                    probed_at_block=block,
                )
            )

        # The oldest part of the window may be older than any successful read.
        if points[0][0] > from_block and variable:
            oldest = segments[0]
            segments[0] = FeeSegment(
                from_block=from_block,
                to_block=oldest.to_block,
                fee_ppm=oldest.fee_ppm,
                source="on_chain_nearest",
                probed_at_block=oldest.probed_at_block,
            )

        schedules[address] = FeeSchedule(
            pool_address=address,
            from_block=from_block,
            to_block=to_block,
            segments=tuple(segments),
            constant=constant,
            frozen_fee_ppm=frozen,
        )
    return schedules


def save_schedules(path: str, schedules: dict[str, FeeSchedule]) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    payload = {
        "pools": {address: schedule.to_dict() for address, schedule in schedules.items()},
        "pools_with_fee_change": sorted(
            address for address, schedule in schedules.items() if not schedule.constant
        ),
        "pools_read_from_frozen_value": sorted(
            address
            for address, schedule in schedules.items()
            if all(segment.source == "frozen" for segment in schedule.segments)
        ),
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
