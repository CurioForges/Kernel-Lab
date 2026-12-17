"""Traverse frozen, typed storage orders using a separate expected-record model."""
import json
import time
from itertools import product

from oracles.ledger import query, snapshot
from oracles.storage import check_page
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_frozen_order_pagination", "title": "Frozen storage order across cursor pages",
    "families": ["F07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py", "oracles/ledger.py",
                "oracles/storage.py", "scenarios/storage_fixture.py"],
}
ROLE = "frozenorder"


def run(lab):
    attach_storage(lab, ROLE)
    seeds = {
        "d": ({"rank": 2, "label": "z"}, {"rank": -1, "label": "z"}),
        "a": ({"rank": -1, "label": "\u00e9"}, {"rank": 2, "label": "a"}),
        "c": ({"rank": 2, "label": "a"}, {"rank": 2, "label": "a"}),
        "b": ({"rank": -1, "label": "a"}, {"rank": 0, "label": "\u00e9"}),
        "missing": ({}, {}),
        "wrong": ({"rank": "2", "label": 3}, {"rank": True, "label": 3}),
        "null": ({"rank": None, "label": None}, {"rank": None, "label": None}),
    }
    for key, (data, params) in seeds.items():
        receipt, = call(lab, ROLE, op("StorageInsert", {"record_id": key, "category": "proof", **params}, data))
        assert success(receipt)["inserted"] is True
        time.sleep(0.025)

    def physical():
        return query(lab.db, "SELECT record_id,data,params,created_at,updated_at "
                             "FROM store_frozenorder ORDER BY record_id")

    added = physical()
    assert len(added) == len(seeds)
    receipt, = call(lab, ROLE, op("StorageUpdate", {"record_id": "d", "patch": True}, {"updated": True}))
    seeds["d"][0]["updated"] = True
    assert success(receipt)["data"] == seeds["d"][0]
    frozen = physical()
    assert set(r[0] for r in frozen) == set(seeds)
    native = {"created_at": {}, "updated_at": {}}
    for key, data, params, created, updated in frozen:
        assert json.loads(data) == seeds[key][0]
        keys = json.loads(params)
        assert {k: keys[k] for k in ("rank", "label") if k in keys} == seeds[key][1]
        native["created_at"][key] = created
        native["updated_at"][key] = updated
    assert min(native["created_at"], key=native["created_at"].get) == "d"
    assert max(native["updated_at"], key=native["updated_at"].get) == "d"
    assert native["created_at"] == {r[0]: r[3] for r in added}

    orders = [(k, {"column": k}, v) for k, v in native.items()]
    for index, column in enumerate(("data", "params")):
        for field, kind, typ in (("rank", "integer", int), ("label", "string", str)):
            eligible = {k: values[index][field] for k, values in seeds.items()
                        if type(values[index].get(field)) is typ}
            assert len(eligible) == 4 and len(set(eligible.values())) < len(eligible)
            keys = {k: v.encode("utf-8") if typ is str else v for k, v in eligible.items()}
            orders.append((f"{column}_{kind}", {"column": column, "key": field, "type": kind}, keys))

    traces, request_ids = [], set()

    def page(order, limit, cursor, category="proof"):
        receipt, = call(lab, ROLE, op("StorageQuery", {"page": True, "category": category,
                                                       "order_by": order, "limit": limit, "cursor": cursor}))
        assert receipt["message_id"] not in request_ids
        request_ids.add(receipt["message_id"])
        return success(receipt)

    for (name, base, keys), direction, limit in product(orders, ("asc", "desc"), (1, 2)):
        order = dict(base, direction=direction)
        expected = sorted(keys, key=lambda k: (keys[k], k.encode("utf-8")), reverse=direction == "desc")
        cursor, seen_cursors, actual, pages = None, set(), [], []
        for i in range(0, len(expected), limit):
            want = expected[i:i + limit]
            more = i + limit < len(expected)
            answer = page(order, limit, cursor)
            cursor = check_page(answer, want, more)
            ids = [item["record_id"] for item in answer["items"]]
            assert all(item["data"] == seeds[item["record_id"]][0] for item in answer["items"])
            if cursor is not None:
                assert cursor not in seen_cursors
                seen_cursors.add(cursor)
            actual.extend(ids)
            pages.append({"ids": ids, "count": answer["count"], "has_more": answer["has_more"],
                          "cursor_present": cursor is not None})
        assert expected == actual and len(actual) == len(set(actual))
        empty = page(order, limit, None, "unused")
        check_page(empty, [], False)
        traces.append({"sort": name, "direction": direction, "limit": limit, "expected": expected,
                       "pages": pages, "empty": {"count": empty["count"], "has_more": empty["has_more"],
                                                "cursor_present": empty["next_cursor"] is not None}})
    assert physical() == frozen
    db = snapshot(lab.db)
    assert db["integrity"] == [("ok",)] and db["live"] == db["outbox"] == 0
    return {"rows": len(frozen), "public_queries": len(request_ids), "traces": traces}
