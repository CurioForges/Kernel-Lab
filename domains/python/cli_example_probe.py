"""Synthetic example used to verify shell and Kernel envelope fidelity."""
import asyncio
import json
import os
import sys
from pathlib import Path

PARAMS = {"query": "O'Brien said \"hi\""}
DATA = {"nested": {"path": "a\\b", "quotes": "\u2018one\u2019", "unicode": "\u96ea"}, "values": [0, None]}
KIND = "InspectExample"


def main():
    from atelier_sdk import AtelierDomain

    role, generation, root = sys.argv[1:]
    domain = AtelierDomain(role)
    example = {"params": PARAMS, "data": DATA, "result": {"generation": generation}}

    @domain.handler("example", {"purpose": "Round-trip a published shell example", "version": 1, "messages": [
        {"message_type": KIND, "params_schema": {"const": PARAMS}, "data_schema": {"const": DATA},
         "result_schema": {"type": "object"}, "example": example}
    ]})
    async def echo(msg):
        fields = {"type": msg.message_type, "params": msg.params, "data": msg.data, "generation": generation}
        evidence = {"message_id": msg.message_id, **fields}
        with (Path(root) / "example-execution.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(evidence) + "\n")
            f.flush()
            os.fsync(f.fileno())
        return fields

    asyncio.run(domain.run_async())


if __name__ == "__main__":
    main()
