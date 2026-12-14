"""Pure Python Keccak-256.

The project has a hard constraint: standard library only, no paid
dependencies and no build step. Ethereum uses the original Keccak padding
(0x01), not the NIST SHA-3 padding (0x06), so ``hashlib.sha3_256`` cannot be
used. This module implements Keccak-256 from the specification so that the
repository can verify its own event topics and function selectors.

The implementation is used only for verification and fixture generation, never
on the hot path.
"""

from __future__ import annotations

_ROUND_CONSTANTS = (
    0x0000000000000001,
    0x0000000000008082,
    0x800000000000808A,
    0x8000000080008000,
    0x000000000000808B,
    0x0000000080000001,
    0x8000000080008081,
    0x8000000000008009,
    0x000000000000008A,
    0x0000000000000088,
    0x0000000080008009,
    0x000000008000000A,
    0x000000008000808B,
    0x800000000000008B,
    0x8000000000008089,
    0x8000000000008003,
    0x8000000000008002,
    0x8000000000000080,
    0x000000000000800A,
    0x800000008000000A,
    0x8000000080008081,
    0x8000000000008080,
    0x0000000080000001,
    0x8000000080008008,
)

# Offsets indexed by lane position x + 5 * y.
_ROTATIONS = (
    0, 1, 62, 28, 27,
    36, 44, 6, 55, 20,
    3, 10, 43, 25, 39,
    41, 45, 15, 21, 8,
    18, 2, 61, 56, 14,
)

_MASK = (1 << 64) - 1


def _rotl(value: int, shift: int) -> int:
    if shift == 0:
        return value
    return ((value << shift) | (value >> (64 - shift))) & _MASK


def _keccak_f1600(state: list[int]) -> None:
    """In place Keccak-f[1600] permutation on a 25 lane state."""
    for round_constant in _ROUND_CONSTANTS:
        # Theta
        c = [
            state[x] ^ state[x + 5] ^ state[x + 10] ^ state[x + 15] ^ state[x + 20]
            for x in range(5)
        ]
        d = [c[(x - 1) % 5] ^ _rotl(c[(x + 1) % 5], 1) for x in range(5)]
        for x in range(5):
            for y in range(5):
                state[x + 5 * y] ^= d[x]

        # Rho and Pi
        b = [0] * 25
        for x in range(5):
            for y in range(5):
                b[y + 5 * ((2 * x + 3 * y) % 5)] = _rotl(
                    state[x + 5 * y], _ROTATIONS[x + 5 * y]
                )

        # Chi
        for y in range(5):
            row = [b[x + 5 * y] for x in range(5)]
            for x in range(5):
                state[x + 5 * y] = row[x] ^ ((~row[(x + 1) % 5] & _MASK) & row[(x + 2) % 5])

        # Iota
        state[0] ^= round_constant


def keccak256(data: bytes) -> bytes:
    """Return the 32 byte Keccak-256 digest of ``data``."""
    rate = 136  # 1088 bits, the rate of Keccak-256

    padded = bytearray(data)
    padded.append(0x01)
    while len(padded) % rate != 0:
        padded.append(0x00)
    padded[-1] ^= 0x80

    state = [0] * 25
    for offset in range(0, len(padded), rate):
        block = padded[offset : offset + rate]
        for lane in range(rate // 8):
            state[lane] ^= int.from_bytes(block[lane * 8 : lane * 8 + 8], "little")
        _keccak_f1600(state)

    output = bytearray()
    for lane in range(4):  # 4 lanes are enough for 32 bytes
        output += state[lane].to_bytes(8, "little")
    return bytes(output)


def selector(signature: str) -> str:
    """Return the 4 byte function selector of a Solidity signature."""
    return "0x" + keccak256(signature.encode("utf-8")).hex()[:8]


def event_topic(signature: str) -> str:
    """Return the 32 byte topic0 of an event signature."""
    return "0x" + keccak256(signature.encode("utf-8")).hex()
