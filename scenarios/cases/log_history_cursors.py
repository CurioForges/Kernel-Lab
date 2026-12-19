"""Compare cursor pages with an independent SQL snapshot across log appends."""
from oracles.ledger import query
from scenarios.cases.log_mode_isolation import PREFIX, attach, wait_for
from scenarios.common import require

CASE = {
    "id": "log_history_cursors", "title": "Log history uses exclusive stable cursors across later appends",
    "families": ["H05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/log_mode_probe.py", "oracles/ledger.py",
                "scenarios/cases/log_mode_isolation.py", "scenarios/common.py"],
}
FIELDS = ("id", "message", "source_domain", "level", "layer", "phase")


def run(lab):
    attach(lab, "listener", "history")
    wait_for((lab.root / "listener-subscribed").exists, "listener started")
    for role in ("logalpha", "logbeta"):
        attach(lab, role, "emit")

    def emit(role):
        assert require(lab.call(role + ".emit", "Emit", {}), "completed")["data"] == {"producer": role}

    def db_rows():
        return query(lab.db, "SELECT id,message,source_domain,level,layer,phase FROM hub_logs "
                             "WHERE message LIKE ? ORDER BY id DESC", (PREFIX + "%",))

    def history(**params):
        return require(lab.call("listener.history", "History", params), "completed")["data"]

    def entries(page):
        return [tuple(row[key] for key in FIELDS) for row in page["logs"]]

    emit("logalpha")
    emit("logbeta")
    wait_for(lambda: len(db_rows()) >= 8, "initial two producers imported")
    original = db_rows()
    assert len(original) == 8

    head = history(limit=1)
    assert entries(head) == original[:1] and head["has_more"] and head["next_before_id"] == original[0][0], head
    emit("logalpha")
    wait_for(lambda: len(db_rows()) >= 12, "newer producer records imported between pages")
    after = db_rows()
    assert len(after) == 12 and after[4:] == original

    collected = entries(head)
    cursor = head["next_before_id"]
    for _ in range(4):
        if cursor is None:
            break
        next_page = history(limit=3, before_id=cursor)
        batch = entries(next_page)
        remaining = [r for r in original if r[0] < cursor]
        assert batch == remaining[:3], next_page
        assert next_page["has_more"] == (len(remaining) > 3), next_page
        assert next_page["next_before_id"] == (batch[-1][0] if len(remaining) > 3 else None), next_page
        collected.extend(batch)
        cursor = next_page["next_before_id"]
    assert cursor is None and collected == original
    fresh = history(limit=2000)
    assert entries(fresh) == after and fresh["total"] == 12 and not fresh["has_more"], fresh

    # Changing a filter is an explicit new predicate at the supplied cursor.
    cutoff = after[0][0]
    fresh_only = {}
    for options, matches in (
        ({"domain_id": "logalpha"}, lambda row: row[2] == "logalpha"),
        ({"source_domain": "logbeta", "level": "warn"}, lambda row: row[2] == "logbeta" and row[3] == "WARNING"),
        ({"phase": "test-phase"}, lambda row: row[5] == "test-phase"),
        ({"layer": "SUBPROCESS"}, lambda row: row[4] == "SUBPROCESS"),
    ):
        all_matching = [r for r in after if matches(r)]
        wanted = [r for r in all_matching if r[0] < cutoff]
        actual = history(limit=20, before_id=cutoff, **options)
        assert wanted and entries(actual) == wanted and not actual["has_more"], actual
        fresh_filtered = history(limit=20, **options)
        assert entries(fresh_filtered) == all_matching, fresh_filtered
        assert fresh_filtered["total"] == len(all_matching) and not fresh_filtered["has_more"]
        assert fresh_filtered["next_before_id"] is None, fresh_filtered
        fresh_only[next(iter(options))] = [r[0] for r in all_matching if r[0] >= cutoff]
    assert fresh_only["domain_id"] == [cutoff] and fresh_only["source_domain"] == [], fresh_only
    lab.save(lab.root / "filter-refresh-witness.json", {"cutoff": cutoff, "fresh_only": fresh_only})
    empty = history(limit=1, before_id=original[-1][0])
    assert entries(empty) == [] and not empty["has_more"] and empty["next_before_id"] is None, empty
    return {"stable_original_rows": len(collected), "new_append_rows": 4, "filters": 4,
            "fresh_history_rows": len(after), "tested_limits": [1, 3, 20, 2000]}
