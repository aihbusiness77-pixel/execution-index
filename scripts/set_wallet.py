"""Put a private key into the wallet file, without the key passing through
the chat or the shell history.

The project signs its testnet deployments with the key in
`.secrets/wallet.json`, which the repository ignores. If the funded wallet
is a wallet that was created elsewhere, the key has to get into that file.

The safe way is the clipboard. Copy the key in the wallet application,
then run:

    python scripts/set_wallet.py --from-clipboard

The key is read from the Windows clipboard, written to the ignored file,
and the address is derived from it with the project's own code, so the
address in the file is checked against the key rather than typed by
hand. The key is never printed.

The other route is standard input, which is useful when the key comes
from somewhere else:

    python scripts/set_wallet.py

and the key is pasted into the terminal, where it is not echoed.

    python scripts/set_wallet.py --print
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from execution_index.tx import private_to_address  # noqa: E402

WALLET = os.path.join(ROOT, ".secrets", "wallet.json")

PURPOSE = (
    "The signing key for the testnet deployments of the Execution Index. "
    "It holds testnet funds only. It is ignored by git and must never be "
    "committed, pasted into a chat, a ticket or a pull request."
)

WARNING = (
    "Never commit this file and never send the key anywhere. If the key "
    "leaks, move it: create a new wallet, fund it from a faucet, deploy "
    "again and delete this one."
)


def read_clipboard() -> str:
    """The text on the Windows clipboard."""
    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(
            "the clipboard could not be read: " + (result.stderr or "").strip()
        )
    return result.stdout.strip()


def read_stdin() -> str:
    """The key, read from standard input."""
    import getpass

    try:
        return getpass.getpass("private key: ")
    except (EOFError, OSError):
        return sys.stdin.readline().strip()


def normalize(key: str) -> str:
    """The key as 64 hexadecimal characters, without a prefix."""
    text = key.strip().replace(" ", "")
    if text.startswith("0x") or text.startswith("0X"):
        text = text[2:]
    if len(text) != 64:
        raise SystemExit(f"a private key is 64 hexadecimal characters, this is {len(text)}")
    try:
        int(text, 16)
    except ValueError:
        raise SystemExit("the private key is not hexadecimal")
    return text


def address_of(key: str) -> str:
    """The checksummed address the key derives to."""
    return private_to_address(int(key, 16))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--from-clipboard",
        action="store_true",
        help="read the key from the Windows clipboard",
    )
    parser.add_argument(
        "--print",
        action="store_true",
        help="print the address the key derives to, without writing the file",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="replace an existing wallet file",
    )
    args = parser.parse_args()

    if args.print:
        key = normalize(read_clipboard() if args.from_clipboard else read_stdin())
        print(address_of(key))
        return 0

    if os.path.exists(WALLET) and not args.force:
        with open(WALLET, "r", encoding="utf-8") as handle:
            current = json.load(handle)
        print(f"a wallet file already exists: {current.get('address')}")
        print("pass --force to replace it")
        return 1

    key = normalize(read_clipboard() if args.from_clipboard else read_stdin())
    address = address_of(key)
    os.makedirs(os.path.dirname(WALLET), exist_ok=True)
    with open(WALLET, "w", encoding="utf-8") as handle:
        json.dump(
            {
                "address": address,
                "private_key": key,
                "purpose": PURPOSE,
                "warning": WARNING,
            },
            handle,
            indent=2,
        )
        handle.write("\n")

    # Read the file back and check it, so that what is on disk is what
    # was meant, and not what was typed.
    with open(WALLET, "r", encoding="utf-8") as handle:
        written = json.load(handle)
    if written.get("address") != address:
        raise SystemExit("the wallet file does not carry the address of the key")
    if address_of(normalize(written.get("private_key", ""))) != address:
        raise SystemExit("the key in the wallet file does not derive to its address")

    print(f"the wallet file now holds {address}")
    print("the key was not printed and the file is ignored by git")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
