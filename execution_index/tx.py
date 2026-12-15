"""Signing Ethereum transactions, standard library only.

The project has a hard constraint: standard library only, no build step and
no paid dependencies. To publish the index on a testnet without a wallet
application, the project signs its own transactions: RLP encoding, EIP-1559
envelopes, and ECDSA over secp256k1 with the deterministic nonce of RFC 6979,
so that a signature is reproducible and a test vector can be published.

Nothing here is used on the collection path. The collector reads only. This
module exists so that the published artifact can also exist on a chain,
from a machine with nothing installed.

The implementation is checked against published vectors always, and against
a reference implementation when one happens to be installed.
"""

from __future__ import annotations

import hashlib
import hmac
from typing import Any

from .keccak import keccak256

# --- The curve --------------------------------------------------------------

# secp256k1, as in SEC 2 section 2.4.1.
P = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
GX = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
GY = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8
B = 7

# EIP-1559 transaction types.
TYPE_EIP1559 = 0x02


class SigningError(ValueError):
    """Raised when a key or a signature cannot be used."""


# --- Points -----------------------------------------------------------------


def _inverse(value: int, modulus: int) -> int:
    return pow(value, modulus - 2, modulus)


def _point_add(p: tuple[int, int] | None, q: tuple[int, int] | None):
    if p is None:
        return q
    if q is None:
        return p
    x1, y1 = p
    x2, y2 = q
    if x1 == x2 and (y1 + y2) % P == 0:
        return None
    if p == q:
        slope = (3 * x1 * x1) * _inverse(2 * y1, P) % P
    else:
        slope = (y2 - y1) * _inverse(x2 - x1, P) % P
    x3 = (slope * slope - x1 - x2) % P
    y3 = (slope * (x1 - x3) - y1) % P
    return (x3, y3)


def _point_multiply(k: int, point: tuple[int, int]):
    result = None
    addend = point
    while k:
        if k & 1:
            result = _point_add(result, addend)
        addend = _point_add(addend, addend)
        k >>= 1
    return result


def public_key(private_key: int) -> bytes:
    """The uncompressed public key, without the 0x04 prefix."""
    if not 1 <= private_key < N:
        raise SigningError("the private key is out of range")
    point = _point_multiply(private_key, (GX, GY))
    if point is None:
        raise SigningError("the private key does not have a public key")
    return point[0].to_bytes(32, "big") + point[1].to_bytes(32, "big")


def address_from_public_key(pubkey: bytes) -> bytes:
    """The 20 byte address of a public key."""
    return keccak256(pubkey)[12:]


def checksum_address(address: bytes | str) -> str:
    """An address in the EIP-55 mixed case form."""
    if isinstance(address, str):
        raw = bytes.fromhex(address.lower().removeprefix("0x"))
    else:
        raw = address
    body = raw.hex()
    digest = keccak256(body.encode("ascii")).hex()
    out = "0x"
    for index, character in enumerate(body):
        if character in "0123456789":
            out += character
        elif int(digest[index], 16) >= 8:
            out += character.upper()
        else:
            out += character
    return out


def private_to_address(private_key: int | bytes) -> str:
    """The checksummed address of a private key."""
    if isinstance(private_key, bytes):
        private_key = int.from_bytes(private_key, "big")
    return checksum_address(address_from_public_key(public_key(private_key)))


# --- RFC 6979 ---------------------------------------------------------------


def _rfc6979_k(private_key: int, digest: bytes) -> int:
    """The deterministic nonce of RFC 6979, section 3.2."""
    key = private_key.to_bytes(32, "big")
    h1 = digest
    value = b"\x01" * 32
    k = b"\x00" * 32
    h1_int = int.from_bytes(h1, "big")
    h1_octets = (h1_int % N).to_bytes(32, "big")
    k = hmac.new(k, value + b"\x00" + key + h1_octets, hashlib.sha256).digest()
    value = hmac.new(k, value, hashlib.sha256).digest()
    k = hmac.new(k, value + b"\x01" + key + h1_octets, hashlib.sha256).digest()
    value = hmac.new(k, value, hashlib.sha256).digest()
    while True:
        value = hmac.new(k, value, hashlib.sha256).digest()
        candidate = int.from_bytes(value, "big")
        if 1 <= candidate < N:
            return candidate
        k = hmac.new(k, value + b"\x00", hashlib.sha256).digest()
        value = hmac.new(k, value, hashlib.sha256).digest()


def sign_digest(private_key: int, digest: bytes) -> tuple[int, int, int]:
    """Sign a 32 byte digest, with the low-s form Ethereum expects.

    Returns the recovery identifier, the r value and the s value.
    """
    if isinstance(private_key, bytes):
        private_key = int.from_bytes(private_key, "big")
    if not 1 <= private_key < N:
        raise SigningError("the private key is out of range")
    z = int.from_bytes(digest, "big")
    attempt = 0
    while True:
        k = _rfc6979_k(private_key, digest)
        attempt += 1
        point = _point_multiply(k, (GX, GY))
        if point is None:
            continue
        x, y = point
        r = x % N
        if r == 0:
            continue
        s = _inverse(k, N) * (z + r * private_key) % N
        if s == 0:
            continue
        recovery = y & 1
        if x >= N:
            recovery |= 2
        if s > N // 2:
            s = N - s
            recovery ^= 1
        return recovery, r, s


# --- RLP --------------------------------------------------------------------


def _rlp_length(length: int, offset: int) -> bytes:
    if length < 56:
        return bytes([length + offset])
    encoded = length.to_bytes((length.bit_length() + 7) // 8, "big")
    return bytes([len(encoded) + offset + 55]) + encoded


def address_bytes(address: str | bytes | None) -> bytes:
    """The 20 bytes of an address, or the empty value for a creation."""
    if address is None:
        return b""
    if isinstance(address, bytes):
        return address
    text = address.lower().removeprefix("0x")
    if len(text) != 40:
        raise SigningError("an address is 20 bytes")
    return bytes.fromhex(text)


def rlp_encode(item: Any) -> bytes:
    """RLP encoding, as in the yellow paper appendix B."""
    if isinstance(item, (bytes, bytearray)):
        data = bytes(item)
        if len(data) == 1 and data[0] < 0x80:
            return data
        return _rlp_length(len(data), 0x80) + data
    if isinstance(item, int):
        if item < 0:
            raise SigningError("negative integers are not encoded here")
        if item == 0:
            return b"\x80"
        return rlp_encode(item.to_bytes((item.bit_length() + 7) // 8, "big"))
    if isinstance(item, (list, tuple)):
        payload = b"".join(rlp_encode(entry) for entry in item)
        return _rlp_length(len(payload), 0xC0) + payload
    raise SigningError(f"cannot RLP encode {type(item).__name__}")


# --- Transactions -----------------------------------------------------------


def _access_list_eip2930(address: str, chain_id: int) -> list:
    return [[address.lower(), [], ""]]


def sign_transaction(
    private_key: int | bytes,
    chain_id: int,
    nonce: int,
    gas: int,
    to: str | None,
    data: bytes,
    value: int = 0,
    max_fee_per_gas: int = 0,
    max_priority_fee_per_gas: int = 0,
    access_list: list | None = None,
    transaction_type: int = TYPE_EIP1559,
) -> bytes:
    """A signed transaction, ready for ``eth_sendRawTransaction``.

    The EIP-1559 form is the default because it is what every current
    endpoint expects. The legacy form is kept for the chains that do not
    support it.
    """
    if isinstance(private_key, bytes):
        private_key = int.from_bytes(private_key, "big")
    if access_list is None:
        access_list = []

    if transaction_type == TYPE_EIP1559:
        unsigned = [
            chain_id,
            nonce,
            max_priority_fee_per_gas,
            max_fee_per_gas,
            gas,
            address_bytes(to),
            value,
            data,
            access_list,
        ]
        payload = rlp_encode(unsigned)
        signing_hash = keccak256(bytes([TYPE_EIP1559]) + payload)
        recovery, r, s = sign_digest(private_key, signing_hash)
        signed = [
            chain_id,
            nonce,
            max_priority_fee_per_gas,
            max_fee_per_gas,
            gas,
            address_bytes(to),
            value,
            data,
            access_list,
            recovery,
            r,
            s,
        ]
        return bytes([TYPE_EIP1559]) + rlp_encode(signed)

    # The legacy form, with the EIP-155 replay protection. The gas price
    # of the legacy form is the maximum fee of the EIP-1559 form. The
    # signing payload carries the chain id and the two zeros; the signed
    # transaction keeps the original nine fields, with the chain id folded
    # into the recovery byte.
    gas_price = max_fee_per_gas
    unsigned = [nonce, gas_price, gas, address_bytes(to), value, data, chain_id, 0, 0]
    signing_hash = keccak256(rlp_encode(unsigned))
    recovery, r, s = sign_digest(private_key, signing_hash)
    signed = [
        nonce,
        gas_price,
        gas,
        address_bytes(to),
        value,
        data,
        recovery + 35 + chain_id * 2,
        r,
        s,
    ]
    return rlp_encode(signed)


def transaction_hash(raw: bytes) -> bytes:
    """The hash of a signed transaction."""
    if raw[0] == TYPE_EIP1559:
        return keccak256(raw)
    return keccak256(raw)


def recover_address(digest: bytes, r: int, s: int, recovery: int) -> str:
    """The address that signed a digest, used to check a signature."""
    if not 1 <= r < N or not 1 <= s < N:
        raise SigningError("the signature is out of range")
    x = r + N if recovery & 2 else r
    if x >= P:
        raise SigningError("the signature is not a curve point")
    y_squared = (pow(x, 3, P) + B) % P
    y = pow(y_squared, (P + 1) // 4, P)
    if (y & 1) != (recovery & 1):
        y = P - y
    point = (x, y)
    z = int.from_bytes(digest, "big")
    r_inv = _inverse(r, N)
    point1 = _point_multiply(r_inv * s % N, point)
    point2 = _point_multiply(r_inv * (N - z) % N, (GX, GY))
    combined = _point_add(point1, point2)
    if combined is None:
        raise SigningError("the signature does not recover a public key")
    return checksum_address(address_from_public_key(
        combined[0].to_bytes(32, "big") + combined[1].to_bytes(32, "big")
    ))
