"""Validate supplied evidence links, without turning module status into a verdict."""
import argparse
import collections
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CROSSWALK = ROOT / "scenarios/qualification-evidence-crosswalk.json"
ORACLES = ROOT / "scenarios/qualification-variant-oracles.json"
PLAN = ROOT / "scenarios/qualification-plan.json"
OUT = ROOT / "specification/QUALIFICATION-EVIDENCE-CROSSWALK.md"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(plan, crosswalk, oracles):
    expected = {x for xs in plan["existing_module_candidates"].values() for x in xs}
    atoms = {r["id"] for r in plan["requirements"]}
    rows = crosswalk["modules"]
    require(len(rows) == len(expected) == 75 and {r["module"] for r in rows} == expected,
            "baseline 75 module inventory must be exact")
    require(crosswalk["baseline"] == "0fd98ca68c056cfb2e4fb4aaed6202da32491a3b", "wrong audit base")
    require(set(oracles["rows"]) == {a for a in atoms if a[0] in {"B", "C", "D", "F", "G"}}, "refined group oracle gaps")
    for atom, item in oracles["rows"].items():
        require(item["axes"] and item["rule"] and all(vals and isinstance(vals, list) for vals in item["axes"].values()),
                f"unusable variant: {atom}")
    for row in rows:
        require(set(row["candidate_atoms"]) <= atoms and row["candidate_atoms"] and row["scope"] and row["limits"],
                f"unreviewed module {row['module']}")
        require(row["script"] == "scenarios/cases/" + row["module"] + ".py", "bad source locator")
        for run in row["runs"]:
            require(run["result"] in {"PASS", "FAIL", "INFRA_ERROR", "NOT_RUN", "NO_RESULT", "INTERRUPTED", "INVALID"}
                    and run["evidence_state"] in {"matching_candidate_source", "candidate_source_differs",
                                                  "other_build", "missing_fingerprint"}, "bad run state")
            require(all(re.fullmatch(r"[a-f0-9]{64}", run[k]) for k in ("manifest_sha256","result_sha256")),
                    "bad evidence digest")
    return rows


def summary(rows, oracles):
    lines = ["# 既有测试证据索引（复核中）", "",
             "每行说明该模块的断言可能承接哪些原子项、实际变体边界及已经找回的运行。",
             "**运行 PASS 不是原子 PASS。** 只有断言、切点、匹配候选与源码以及独立结果都校准，才能将具体变体记为已验。此表不自动提升任何判据。",
             "优先级：同候选同源码可进一步逐断言复核；旧候选或不同源码只保留为历史对照；找不到运行不是失败。",
             "原始文件私有。机器可读索引保留制品、源码、manifest 和结果指纹，不包含诊断文本、路径或结果载荷。",
             "", "| 模块 | 原子项候选 | 实际断言边界与不足 | 保留运行 |", "|---|---|---|---|"]
    for r in rows:
        stats = collections.Counter((t["evidence_state"], t["result"]) for t in r["runs"])
        hits = ", ".join(f"{state}:{result}×{n}" for (state,result),n in sorted(stats.items())) or "未找到"
        lines.append(f"| [{r['module']}](../{r['script']}) | {', '.join(r['candidate_atoms'])} | {r['scope']}。{r['limits']}。 | {hits} |")
    lines.extend(["", "## B、C、D、F、G 组显式变体和判据", "",
                  "每个字段的值是显式参数。多个字段需按契约配对；不适用的组合逐项说明，不能静默跳过。收到旧结果不等于命中任何一个切点。",
                  "A/E/H/J/K/L/M 的详细变体表仍待逐项复核。", "",
                  "| 原子项 | 参数 | 通过判据 |", "|---|---|---|"])
    for atom, item in oracles["rows"].items():
        axes="；".join(f"{k}={' / '.join(vals)}" for k,vals in item["axes"].items())
        lines.append(f"| {atom} | {axes} | {item['rule']} |")
    return "\n".join(lines)+"\n"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args=p.parse_args()
    plan=json.loads(PLAN.read_text(encoding="utf-8"))
    cross=json.loads(CROSSWALK.read_text(encoding="utf-8"))
    oracles=json.loads(ORACLES.read_text(encoding="utf-8"))
    rows=validate(plan,cross,oracles)
    text=summary(rows,oracles)
    if args.write:
        OUT.write_text(text,encoding="utf-8",newline="\n")
    else:
        require(OUT.read_text(encoding="utf-8")==text,"stale evidence summary")
    states=collections.Counter(e["evidence_state"] for r in rows for e in r["runs"])
    print(f"{len(rows)} modules; {sum(states.values())} retained runs; {len(oracles['rows'])} concrete oracle rows; {dict(states)}")


if __name__ == "__main__":
    main()
