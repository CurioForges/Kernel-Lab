"""Resume genuine storage cursors after replacing the isolated Kernel process."""
import json

from oracles.ledger import query, snapshot
from oracles.storage import check_page
from scenarios.storage_fixture import attach_storage, call, op, success
from scenarios.terminal_delete_fixture import abort_owned_kernel

CASE = {
    "id": "storage_cursor_restart_limit_change", "title": "Storage keyset continuation after restart with new limit",
    "families": ["F09", "F10"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py", "oracles/ledger.py",
                "oracles/storage.py", "scenarios/storage_fixture.py", "scenarios/terminal_delete_fixture.py"],
}
ROLE = "cursorresume"


def run(lab):
    attach_storage(lab, ROLE)
    model = {"e": 4, "a": -1, "g": 5, "c": 2, "f": 4, "b": 2, "d": 3}
    for key, rank in model.items():
        r, = call(lab, ROLE, op("StorageInsert", {"record_id": key, "category": "proof"}, {"rank": rank}))
        assert success(r)["inserted"] is True

    def records():
        return query(lab.db, "SELECT * FROM store_cursorresume ORDER BY record_id")

    frozen = records()
    assert {k: json.loads(v)["rank"] for k, v in
            query(lab.db, "SELECT record_id,data FROM store_cursorresume")} == model
    request_ids = set()

    def page(order, limit, cursor, wanted, has_more):
        r, = call(lab, ROLE, op("StorageQuery", {"category": "proof", "page": True,
                    "order_by": order, "limit": limit, "cursor": cursor}))
        assert r["message_id"] not in request_ids
        request_ids.add(r["message_id"])
        answer = success(r)
        next_cursor = check_page(answer, wanted, has_more)
        actual = [x["record_id"] for x in answer["items"]]
        assert all(x["data"] == {"rank": model[x["record_id"]]} for x in answer["items"])
        return next_cursor, actual

    variants = []
    for direction in ("asc", "desc"):
        order = {"column": "data", "key": "rank", "type": "integer", "direction": direction}
        expected = sorted(model, key=lambda k: (model[k], k), reverse=direction == "desc")
        for start, next_limit in ((1, 3), (3, 1)):
            cursor, first = page(order, start, None, expected[:start], True)
            prefix, expected_next = expected[start:start + next_limit], start + next_limit
            _, baseline = page(order, next_limit, cursor, prefix, expected_next < len(expected))
            _, fixed = page(order, start, cursor, expected[start:start + start], start + start < len(expected))
            assert len(baseline) != len(fixed) and baseline[:1] == fixed[:1]
            variants.append((order, expected, start, next_limit, cursor, first, baseline))
    assert records() == frozen

    old = lab.p
    abort_owned_kernel(lab, "resume authentic cursors with unchanged isolated storage")
    assert old.poll() is not None
    lab.start()
    assert lab.p.pid != old.pid and records() == frozen
    attach_storage(lab, ROLE)

    traces = []
    for order, expected, start, limit, cursor, first, baseline in variants:
        actual = first.copy()
        pages = []
        for offset in range(start, len(expected), limit):
            more = offset + limit < len(expected)
            cursor, ids = page(order, limit, cursor, expected[offset:offset + limit], more)
            pages.append({"ids": ids, "has_more": more})
            actual.extend(ids)
        assert pages[0]["ids"] == baseline and actual == expected and len(set(actual)) == len(model)
        traces.append({"direction": order["direction"], "original_limit": start, "continued_limit": limit,
                       "original_ids": first, "pre_restart_continuation": baseline, "post_restart_pages": pages})
    assert records() == frozen
    db = snapshot(lab.db)
    assert db["integrity"] == [("ok",)] and db["live"] == db["outbox"] == 0
    return {"old_process_terminated": True, "new_process_distinct": True, "frozen_rows": len(frozen),
            "public_queries": len(request_ids), "traces": traces}
