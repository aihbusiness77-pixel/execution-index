"""Compile the contract with solc and check the committed artifact."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "contracts", "ExecutionIndex.sol")
ARTIFACT = os.path.join(ROOT, "contracts", "build", "ExecutionIndex.json")

SOLC_VERSION = "0.8.24+commit.e11b9ed9"
SETTINGS = {
    "optimizer": {"enabled": True, "runs": 200},
    "evmVersion": "paris",
    "outputSelection": {
        "*": {
            "*": [
                "abi",
                "evm.bytecode.object",
                "evm.deployedBytecode.object",
                "evm.bytecode.linkReferences",
                "metadata",
            ]
        }
    },
}


def find_solc() -> str | None:
    candidates = []
    if os.environ.get("SOLC"):
        candidates.append(os.environ["SOLC"])
    local = os.path.join(
        os.environ.get("LOCALAPPDATA", ""), "execution-index-tools", "solc-0.8.24.exe"
    )
    candidates.append(local)
    found = shutil.which("solc")
    if found:
        candidates.append(found)
    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            return candidate
    return None


def compile_source(solc: str, source_path: str) -> dict:
    with open(source_path, "r", encoding="utf-8") as handle:
        content = handle.read()
    payload = {
        "language": "Solidity",
        "sources": {"contracts/ExecutionIndex.sol": {"content": content}},
        "settings": SETTINGS,
    }
    process = subprocess.run(
        [solc, "--standard-json"],
        input=json.dumps(payload).encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    output = json.loads(process.stdout.decode("utf-8"))
    errors = [entry for entry in output.get("errors", []) if entry.get("severity") == "error"]
    if errors:
        for entry in errors:
            print(entry.get("formattedMessage", entry.get("message")), file=sys.stderr)
        raise SystemExit("the contract does not compile")
    contract = output["contracts"]["contracts/ExecutionIndex.sol"]["ExecutionIndex"]
    return {
        "contract": "ExecutionIndex",
        "source": "contracts/ExecutionIndex.sol",
        "source_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "compiler": SOLC_VERSION,
        "settings": SETTINGS,
        "abi": contract["abi"],
        "bytecode": "0x" + contract["evm"]["bytecode"]["object"],
        "deployed_bytecode": "0x" + contract["evm"]["deployedBytecode"]["object"],
        "bytecode_sha256": hashlib.sha256(
            bytes.fromhex(contract["evm"]["bytecode"]["object"])
        ).hexdigest(),
    }


def main() -> int:
    check = "--check" in sys.argv
    solc = find_solc()
    if solc is None:
        print(
            "solc was not found. Install it and put it on the path, or set "
            "SOLC to its location.",
            file=sys.stderr,
        )
        return 1
    version = subprocess.run(
        [solc, "--version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False
    ).stdout.decode("utf-8")
    built = compile_source(solc, SOURCE)
    built["compiler_version_output"] = version.strip().splitlines()[-1]

    if check:
        if not os.path.exists(ARTIFACT):
            print("the committed artifact is missing", file=sys.stderr)
            return 1
        with open(ARTIFACT, "r", encoding="utf-8") as handle:
            committed = json.load(handle)
        if committed.get("bytecode") != built.get("bytecode"):
            print(
                "the committed bytecode differs from a fresh compilation",
                file=sys.stderr,
            )
            return 1
        if committed.get("abi") != built.get("abi"):
            print("the committed interface differs from a fresh compilation", file=sys.stderr)
            return 1
        print(
            json.dumps(
                {
                    "compiler": built["compiler_version_output"],
                    "bytecode_sha256": built["bytecode_sha256"],
                    "bytecode_bytes": len(built["bytecode"]) // 2 - 1,
                    "result": "the committed artifact is what the compiler produces",
                },
                indent=2,
            )
        )
        return 0

    os.makedirs(os.path.dirname(ARTIFACT), exist_ok=True)
    with open(ARTIFACT, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(built, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(
        json.dumps(
            {
                "artifact": os.path.relpath(ARTIFACT, ROOT),
                "compiler": built["compiler_version_output"],
                "bytecode_sha256": built["bytecode_sha256"],
                "bytecode_bytes": len(built["bytecode"]) // 2 - 1,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
