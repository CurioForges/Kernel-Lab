"""Predeclared F12 bounded initial/deep pages with sparse and dense field matches."""
import json
import time

from oracles.ledger import query, snapshot
from oracles.storage import check_page
from scenarios.storage_fixture import attach_storage, call, op, success

CASE = {
    "id": "storage_page_density_depth",
    "title": "Sparse and dense initial and deep pages match with or without indexes",
    "families": ["F12"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/storage_probe.py", "oracles/ledger.py",
                "oracles/storage.py", "scenarios/storage_fixture.py"],
}
ROLE = "densitystore"
TABLE = "store_densitystore"
N, LIMIT = 800, 20
MAX_WALL_SECONDS = 3
FIELD_INDEX = f"idx_storage_json_{TABLE.encode().hex()}_data_{'group_class'.encode().hex()}"


def run(lab):
    attach_storage(lab, ROLE)
    model = {f"r{i:04}": {"rank": (i * 19) % 83, "group_class": "sparse" if i % 10 == 0 else "dense"}
             for i in range(N)}
    ids = list(model)
    for offset in range(0, N, 25):
        ops = (op("StorageInsert", {"record_id": k, "category": "proof"}, model[k])
               for k in ids[offset:offset + 25])
        assert all(success(r)["inserted"] for r in call(lab, ROLE, *ops))

    def rows():
        physical = query(lab.db, f"SELECT record_id,data,created_at,updated_at FROM {TABLE} ORDER BY record_id")
        assert {key: json.loads(raw) for key, raw, _, _ in physical} == model
        return physical

    def indexes():
        names = {n for n, in query(lab.db, "SELECT name FROM sqlite_schema WHERE type='index' AND tbl_name=?",
                                  (TABLE,))}
        return {n for n in names if n == FIELD_INDEX or n.startswith(f"idx_storage_order_{TABLE}_")}

    frozen = rows()
    traces = {}
    measured_ids = set()
    sorted_ids = sorted(model, key=lambda key: (model[key]["rank"], key))
    for phase in ("absent", "present"):
        idx = indexes()
        if phase == "absent":
            assert not idx, idx
        else:
            assert FIELD_INDEX in idx and len(idx) == 2, idx
        traces[phase] = {}
        for variant in ("sparse", "dense"):
            wanted = [key for key in sorted_ids if model[key]["group_class"] == variant]
            assert len(wanted) == (80 if variant == "sparse" else 720)
            all_ids, elapsed, cursor = [], [], None
            for offset in range(0, len(wanted), LIMIT):
                params = {"page": True, "category": "proof", "limit": LIMIT,
                          "filter": {"group_class": variant},
                          "order_by": {"column": "data", "key": "rank", "type": "integer", "direction": "asc"}}
                if cursor:
                    params["cursor"] = cursor
                start = time.monotonic_ns()
                receipt, = call(lab, ROLE, op("StorageQuery", params))
                duration = (time.monotonic_ns() - start) / 1_000_000_000
                assert duration <= MAX_WALL_SECONDS, (phase, variant, offset, duration)
                elapsed.append(round(duration * 1000, 3))
                assert receipt["message_id"] not in measured_ids
                measured_ids.add(receipt["message_id"])
                result = success(receipt)
                cursor = check_page(result, wanted[offset:offset + LIMIT], offset + LIMIT < len(wanted))
                assert all(row["data"] == model[row["record_id"]] for row in result["items"])
                all_ids.extend(row["record_id"] for row in result["items"])
            assert all_ids == wanted and len(set(all_ids)) == len(wanted)
            traces[phase][variant] = {"ids": all_ids, "initial_rows_skipped": 0,
                                      "deep_rows_skipped": len(wanted) - LIMIT, "pages": len(elapsed),
                                      "page_wall_ms": elapsed}
        assert rows() == frozen and indexes() == idx
        if phase == "absent":
            cfg = lab.root / "density-index.json"
            lab.save(cfg, {"db_path": str(lab.db), "project_root": str(lab.root / "objects"), "domains": []})
            lab.close()
            assert lab.p.poll() is not None
            rc, reply = lab.cli("--config", str(cfg), "--rebuild-storage-indexes")
            assert rc == 0, reply
            lab.start()
            attach_storage(lab, ROLE)
    for variant in ("sparse", "dense"):
        assert traces["absent"][variant]["ids"] == traces["present"][variant]["ids"]
    s = snapshot(lab.db)
    assert s["integrity"] == [("ok",)] and s["live"] == s["outbox"] == 0
    return {"dataset_rows": N, "page_limit": LIMIT, "wall_metric": "outer SDK probe + receipt trace",
            "max_per_page_ms": MAX_WALL_SECONDS * 1000, "unique_query_receipts": len(measured_ids),
            "rows_and_order_unchanged": True, "queries": traces}
