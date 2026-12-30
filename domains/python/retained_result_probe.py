"""Source deliberately leaves terminal results in public SDK slots until released."""
import asyncio
import json
from pathlib import Path

from atelier_sdk import AtelierDomain, DomainRequestError

domain = AtelierDomain("source")
terminals = {}


def save(name, obj):
    path = Path(name)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj), encoding="utf-8")
    temp.replace(path)


@domain.on_receipt
def receipt(row):
    if row.get("target") == "target.work" and row.get("status") in ("completed", "execution_failed"):
        terminals.setdefault(row["message_id"], []).append(row["status"])


@domain.handler("run", {"purpose": "Result retention probe", "version": 1, "messages": [{
    "message_type": "RunRetention", "params_schema": {"const": {}},
    "data_schema": {"type": "object"}, "result_schema": {"type": "object"},
    "example": {"params": {}, "data": {}, "result": {}},
}]})
async def run(msg):
    baseline = domain.stats()["results"]
    known = {}
    for i in range(6):
        label = f"held-{i}"
        known[label] = await domain.send("target.work", "Work", data={"case": label, "fail": bool(i % 2)}, timeout=5)
    for _ in range(1400):
        if all(mid in terminals for mid in known.values()):
            break
        await asyncio.sleep(.01)
    else:
        raise AssertionError("terminal receipt missing")
    save("retained.json", {"ids": known, "before": baseline, "retained": domain.stats()["results"],
                           "terminal_receipts": terminals})
    for _ in range(1400):
        if Path("read-results").exists():
            break
        await asyncio.sleep(.01)
    else:
        raise AssertionError("read gate not opened")
    held = domain.stats()["results"]
    results = {}
    for label, mid in reversed(list(known.items())):
        try:
            row = await domain.wait_result(mid, timeout=2)
            results[label] = [row["message_id"], row["status"], row["data"]]
        except DomainRequestError as error:
            results[label] = [error.message_id, error.status, error.data]
    return {"held_before_read": held, "after_read": domain.stats()["results"], "results": results}


asyncio.run(domain.run_async())
