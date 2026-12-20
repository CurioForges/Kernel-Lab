"""Hold detached SDK waits and business execution at separate observable gates."""
import asyncio
import json
from pathlib import Path
import sys
import time

from atelier_sdk import AtelierDomain, DomainExecutionFailed, DomainRequestError

role = sys.argv[1]
root = Path.cwd()
domain = AtelierDomain(role)


def contract(kind):
    return {"purpose": "Lab Python SDK result ownership", "version": 1, "messages": [{
        "message_type": kind, "params_schema": {"const": {}}, "data_schema": {"type": "object"},
        "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}},
    }]}


async def until(predicate):
    for _ in range(1600):
        if predicate():
            return
        await asyncio.sleep(.005)
    raise RuntimeError("fixture checkpoint missing")


if role == "target":
    @domain.handler("work", contract("Work"))
    async def work(msg):
        label = msg.data["case"]
        with (root / "result-target-executions.jsonl").open("a", encoding="utf8") as log:
            log.write(json.dumps({"id": msg.message_id, "label": label}) + "\n")
        entry = root / (label + "-entered.json")
        temp = entry.with_suffix(".tmp")
        temp.write_text(json.dumps({"id": msg.message_id, "label": label}), encoding="utf8")
        temp.replace(entry)
        await until((root / (label + "-release")).exists)
        outcome = {"label": label, "accept": not msg.data["fail"]}
        if msg.data["fail"]:
            raise DomainExecutionFailed(outcome)
        return outcome

else:
    stages = {}

    @domain.on_receipt
    def receipts(row):
        if row.get("target") == "target.work":
            stages.setdefault(row["message_id"], []).append(row)

    async def outcome(awaitable):
        try:
            result = await awaitable
        except DomainRequestError as error:
            return {"id": error.message_id, "status": error.status, "data": error.data}
        return {"id": result["message_id"], "status": result["status"], "data": result["data"]}

    @domain.handler("test", contract("Test"))
    async def test(msg):
        mode, fail, label = (msg.data[k] for k in ("mode", "fail", "case"))
        baseline = domain.stats()["results"]
        arguments = ("target.work", "Work", {}, {"case": label, "fail": fail})
        entry = root / (label + "-entered.json")
        release = root / (label + "-release")
        requested = None
        request_modes = {"request", "request_timeout", "request_cancel"}
        if mode in request_modes:
            requested = asyncio.create_task(outcome(domain.request(
                *arguments, timeout=1.25 if mode == "request_timeout" else 8)))
        else:
            mid = await domain.send(*arguments, timeout=8)
        await until(entry.exists)
        authoritative_id = json.loads(entry.read_text(encoding="utf8"))["id"]
        if requested is not None:
            assert not requested.done()
            mid = authoritative_id
        assert mid == authoritative_id
        await until(lambda: [r["status"] for r in stages.get(mid, [])] == ["sent", "received", "started"])
        assert domain.stats()["results"] == baseline + 1

        expected = {"id": mid, "status": "execution_failed" if fail else "completed",
                    "data": {"label": label, "accept": not fail}}
        local = []
        values = []
        wait_elapsed_ns = None
        if mode == "wait_none":
            before = time.monotonic_ns()
            (root / (label + "-unbounded-wait")).write_text(str(before), encoding="ascii")
            values = [await outcome(domain.wait_result(mid, timeout=None))]
            wait_elapsed_ns = time.monotonic_ns() - before
        elif mode == "request":
            release.touch(exist_ok=False)
            values = [await requested]
        elif mode in {"request_timeout", "request_cancel", "manual_cancel"}:
            if mode == "manual_cancel":
                joined = asyncio.Event()

                async def pending_wait():
                    joined.set()
                    return await domain.wait_result(mid, timeout=8)

                held = asyncio.create_task(pending_wait())
                await joined.wait()
            else:
                held = requested
            assert not held.done()
            if mode != "request_timeout":
                held.cancel()
            try:
                await held
            except asyncio.TimeoutError:
                assert mode == "request_timeout"
                local.append("timeout")
            except asyncio.CancelledError:
                assert mode in {"request_cancel", "manual_cancel"}
                local.append("cancel")
            else:
                raise AssertionError("business outcome appeared before gate")
            owned_by_caller = mode == "manual_cancel"
            assert domain.stats()["results"] == baseline + int(owned_by_caller)
            assert [r["status"] for r in stages[mid]] == ["sent", "received", "started"]
            if not owned_by_caller:
                assert (await outcome(domain.wait_result(mid, timeout=.01)))["status"] == "unknown_message"
            # Controller independently reads the live and audit tables before
            # opening the target gate. Local wait outcome is not its oracle.
            (root / (label + "-local-stop")).touch(exist_ok=False)
            await until(release.exists)
            if owned_by_caller:
                values = [await outcome(domain.wait_result(mid, timeout=8))]
        elif mode in {"parallel", "in_use"}:
            started = [asyncio.Event(), asyncio.Event()]

            async def wait_one(event):
                event.set()
                return await outcome(domain.wait_result(mid, timeout=8))

            waiters = [asyncio.create_task(wait_one(event)) for event in started]
            await asyncio.gather(*(event.wait() for event in started))
            assert all(not waiter.done() for waiter in waiters)
            if mode == "in_use":
                try:
                    domain.forget_result(mid)
                except DomainRequestError as error:
                    assert (error.status, error.message_id) == ("result_in_use", mid)
                    local.append(error.status)
                else:
                    raise AssertionError("forget succeeded with known active waiters")
                assert domain.stats()["results"] == baseline + 1
            release.touch(exist_ok=False)
            values = await asyncio.gather(*waiters)
            assert len(values) == 2
        elif mode == "timeout":
            try:
                await domain.wait_result(mid, timeout=.02)
            except asyncio.TimeoutError:
                local.append("timeout")
            else:
                raise AssertionError("wait completed while the target gate was shut")
            assert domain.stats()["results"] == baseline + 1
            assert [r["status"] for r in stages[mid]] == ["sent", "received", "started"]
            release.touch(exist_ok=False)
            values = [await outcome(domain.wait_result(mid, timeout=8))]
        elif mode == "forget":
            assert domain.forget_result(mid) is True
            assert domain.forget_result(mid) is False
            assert domain.stats()["results"] == baseline
            assert (await outcome(domain.wait_result(mid, timeout=.01)))["status"] == "unknown_message"
            local.append("forgotten")
            release.touch(exist_ok=False)
        else:
            assert mode == "manual"
            release.touch(exist_ok=False)
            values = [await outcome(domain.wait_result(mid, timeout=8))]

        await until(lambda: len(stages[mid]) >= 4)
        assert [r["status"] for r in stages[mid]] == ["sent", "received", "started", expected["status"]]
        assert stages[mid][-1]["data"] == expected["data"]
        assert values == ([expected] * (2 if mode in {"parallel", "in_use"} else 1)
                          if mode not in {"forget", "request_timeout", "request_cancel"} else [])
        gone = await outcome(domain.wait_result(mid, timeout=.01))
        assert gone["status"] == "unknown_message" and gone["id"] == mid
        assert domain.stats()["results"] == baseline
        return {"expected": expected, "local": local, "consumers": len(values),
                "slots_before": baseline, "slots_after": domain.stats()["results"],
                "wait_elapsed_ns": wait_elapsed_ns}


asyncio.run(domain.run_async())
