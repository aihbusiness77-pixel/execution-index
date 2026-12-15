"""A small ABI encoder and decoder, standard library only.

The project has a hard constraint: standard library only, no build step and
no paid dependencies. To call a contract without a library, the project
encodes the call itself.

The encoder covers what the published contract needs: the elementary types,
strings, and arrays of them. It is not a general purpose encoder, and it
says so when it meets a type it does not know.
"""

from __future__ import annotations

import re
from typing import Any

from .keccak import keccak256

WORD = 32

_UINT = re.compile(r"^uint(\d+)$")
_INT = re.compile(r"^int(\d+)$")
_BYTES = re.compile(r"^bytes(\d+)$")
_ARRAY = re.compile(r"^(.*)\[(\d*)\]$")


class AbiError(ValueError):
    """Raised when a type or a value cannot be encoded."""


def selector(signature: str) -> bytes:
    """The four byte selector of a function signature."""
    return keccak256(signature.encode("ascii"))[:4]


def _is_dynamic(kind: str) -> bool:
    if kind in ("string", "bytes"):
        return True
    match = _ARRAY.match(kind)
    if match:
        length = match.group(2)
        return length == "" or _is_dynamic(match.group(1))
    return False


def _encode_uint(value: int, bits: int) -> bytes:
    if bits % 8 or not 8 <= bits <= 256:
        raise AbiError(f"uint{bits} is not a type")
    if value < 0:
        raise AbiError("negative values are not encoded in an unsigned type")
    if value >= 1 << bits:
        raise AbiError(f"the value does not fit in uint{bits}")
    return value.to_bytes(WORD, "big")


def _encode_int(value: int, bits: int) -> bytes:
    if bits % 8 or not 8 <= bits <= 256:
        raise AbiError(f"int{bits} is not a type")
    limit = 1 << (bits - 1)
    if not -limit <= value < limit:
        raise AbiError(f"the value does not fit in int{bits}")
    return (value & ((1 << bits) - 1)).to_bytes(WORD, "big")


def _encode_single(kind: str, value: Any) -> bytes:
    match = _UINT.match(kind)
    if match:
        return _encode_uint(int(value), int(match.group(1)))
    match = _INT.match(kind)
    if match:
        return _encode_int(int(value), int(match.group(1)))
    if kind == "address":
        text = str(value).lower().removeprefix("0x")
        if len(text) != 40:
            raise AbiError("an address is 20 bytes")
        return bytes(12) + bytes.fromhex(text)
    if kind == "bool":
        return _encode_uint(1 if value else 0, 8)
    match = _BYTES.match(kind)
    if match:
        width = int(match.group(1))
        raw = bytes(value)
        if len(raw) != width:
            raise AbiError(f"bytes{width} needs exactly {width} bytes")
        return raw + bytes(WORD - width)
    raise AbiError(f"unknown type: {kind}")


def _encode_dynamic(kind: str, value: Any) -> bytes:
    if kind == "string":
        raw = str(value).encode("utf-8")
        return len(raw).to_bytes(WORD, "big") + raw + bytes((-len(raw)) % WORD)
    if kind == "bytes":
        raw = bytes(value)
        return len(raw).to_bytes(WORD, "big") + raw + bytes((-len(raw)) % WORD)
    match = _ARRAY.match(kind)
    if match:
        element = match.group(1)
        length = match.group(2)
        items = list(value)
        if length and len(items) != int(length):
            raise AbiError(f"the array needs exactly {length} elements")
        if not _is_dynamic(element):
            payload = b"".join(_encode_single(element, item) for item in items)
            if length:
                return payload
            return len(items).to_bytes(WORD, "big") + payload
        raise AbiError("arrays of dynamic elements are not supported")
    raise AbiError(f"unknown type: {kind}")


def encode(types: list[str], values: list[Any]) -> bytes:
    """Encode a list of values, as the ABI specifies."""
    if len(types) != len(values):
        raise AbiError("the types and the values have different lengths")
    # Every type contributes one word to the head, so the head is known
    # before the tail is built. The offsets in the head point into the
    # tail, and they are measured from the start of the head.
    head_size = WORD * len(types)
    head = b""
    tail = b""
    for kind, value in zip(types, values):
        if _is_dynamic(kind):
            offset = head_size + len(tail)
            head += offset.to_bytes(WORD, "big")
            tail += _encode_dynamic(kind, value)
        else:
            head += _encode_single(kind, value)
    return head + tail


def encode_call(signature: str, types: list[str], values: list[Any]) -> bytes:
    """The calldata of a call, selector first."""
    return selector(signature) + encode(types, values)


def decode_string(data: bytes) -> str:
    """Decode a string returned by a call."""
    if len(data) < 64:
        raise AbiError("the payload is too short for a string")
    offset = int.from_bytes(data[:32], "big")
    if offset + 32 > len(data):
        raise AbiError("the string is out of the payload")
    length = int.from_bytes(data[offset : offset + 32], "big")
    start = offset + 32
    if start + length > len(data):
        raise AbiError("the string is out of the payload")
    return data[start : start + length].decode("utf-8")


def decode_static(types: list[str], data: bytes) -> list[Any]:
    """Decode a list of static values from a word aligned payload."""
    if len(data) < WORD * len(types):
        raise AbiError("the payload is shorter than the types require")
    out: list[Any] = []
    for index, kind in enumerate(types):
        word = data[index * WORD : (index + 1) * WORD]
        match = _UINT.match(kind)
        if match:
            out.append(int.from_bytes(word, "big"))
            continue
        match = _INT.match(kind)
        if match:
            bits = int(match.group(1))
            value = int.from_bytes(word, "big")
            if value >= 1 << (bits - 1):
                value -= 1 << bits
            out.append(value)
            continue
        if kind == "address":
            out.append("0x" + word[12:].hex())
            continue
        if kind == "bool":
            out.append(bool(int.from_bytes(word, "big")))
            continue
        match = _BYTES.match(kind)
        if match:
            out.append(word[: int(match.group(1))])
            continue
        raise AbiError(f"unknown type: {kind}")
    return out
