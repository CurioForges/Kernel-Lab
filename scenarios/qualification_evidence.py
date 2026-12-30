"""Validate supplied evidence links, without turning module status into a verdict."""
import argparse
import collections
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CROSSWALK = ROOT / "scenarios/qualification-evidence-crosswalk.json"
WITNESSES = ROOT / "scenarios/qualification-variant-witnesses.json"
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
    require(set(oracles["rows"]) == atoms, "oracle gaps across all 136 families")
    require(oracles["normative_envelopes"], "missing performance and resource envelope anchors")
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
        support = row["support"]
        require(support["qualification"] == "NOT_QUALIFIED", "witness is not a qualification verdict")
        active = {(r["platform"], r["manifest_sha256"], r["result_sha256"]) for r in row["runs"]
                  if r["evidence_state"] == "matching_candidate_source" and r["result"] == "PASS"}
        selected = support["manifest_result_pairs"]
        if support["classification"] == "bounded_variant_witness":
            require(support["atoms"] and set(support["atoms"]) <= set(row["candidate_atoms"])
                    and selected and set(selected) == {r[0] for r in active}, "bad atom/platform witness")
            require(all((platform, *pair) in active for platform, pair in selected.items()),
                    "evidence pair does not bind an eligible run")
        else:
            require(support["classification"] == "historical_or_source_mismatch_only" and not active
                    and not support["atoms"] and not selected, "an eligible witness was left unattached")
    return rows


def validate_witnesses(index, oracles, plan):
    """Check index pointers and scoped axes, without grading whole atoms."""
    require(index["candidate"] == "ab9780cb1f42c665a1dec819b45ff2c82da157d9", "wrong witness candidate")
    platforms = {r["id"]: r["platform"] for r in plan["requirements"]}
    batches = [b["batch"] for b in index["batches"]]
    require(batches == sorted(set(batches)), "batches must be ordered and unique")
    seen = set()
    for b in index["batches"]:
        require(re.fullmatch(r"[a-z][a-z0-9_-]*", b["module"])
                and (ROOT / "scenarios/cases" / (b["module"] + ".py")).is_file()
                and b["limits"] and b["variants"], "missing witness scope")
        require(all(re.fullmatch(r"[a-f0-9]{40}", b[k]) for k in ("tested_commit", "tested_tree")),
                "bad witness revision")
        native = set(b["runs"])
        require(native and native <= {"linux", "windows"}, "invalid native run platforms")
        for pair in b["runs"].values():
            require(len(pair) == 2 and all(re.fullmatch(r"[a-f0-9]{64}", h) for h in pair), "bad run pair")
            require(tuple(pair) not in seen, "duplicate run pair")
            seen.add(tuple(pair))
        for atom, variants in b["variants"].items():
            axes = oracles["rows"].get(atom, {}).get("axes")
            require(axes and variants, f"unknown atom or empty variant: {atom}")
            for v in variants:
                require(set(v) == set(axes) and all(value in axes[k] for k, value in v.items()),
                        f"bad indexed variant: {atom}")
                if len(native) == 1:
                    platform = next(iter(native))
                    # A platform can be explicit in the oracle variant or in the
                    # formal requirement itself (for example, native_linux guard).
                    # Portable requirements without a matching axis still need both.
                    require(v.get("platform") == platform + "_x64" or
                            ("platform" not in axes and platforms.get(atom) == "native_" + platform),
                            f"single-platform witness needs matching explicit platform: {atom}")
    return index["batches"]


def summary(rows, oracles):
    lines = ["# 参数变体、判据和既有测试证据索引", "",
             "每行说明模块的候选断言、实际变体边界、已找回运行和可绑定的见证。匹配运行的 manifest/result 摘要对在机器可读索引中按平台保存。",
             "**运行 PASS 不是原子 PASS。** 只有断言、切点、匹配候选与源码以及独立结果都校准，才能将具体变体记为已验。此表不自动提升任何判据。",
             "优先级：同候选同源码可进一步逐断言复核；旧候选或不同源码只保留为历史对照；找不到运行不是失败。",
             "原始文件私有。机器可读索引保留制品、源码、manifest 和结果指纹，不包含诊断文本、路径或结果载荷。",
             "", "| 模块 | 原子项候选 | 实际断言边界与不足 | 保留运行 | 可绑定见证 |", "|---|---|---|---|---|"]
    for r in rows:
        stats = collections.Counter((t["evidence_state"], t["result"]) for t in r["runs"])
        hits = ", ".join(f"{state}:{result}×{n}" for (state,result),n in sorted(stats.items())) or "未找到"
        support = r["support"]
        selected = support["manifest_result_pairs"]
        bound = (", ".join(support["atoms"]) + "；" + ", ".join(selected) + "；" +
                 support["observed_variant"]) if selected else "无当前候选+源码一致的 PASS；历史或差异待复验"
        lines.append(f"| [{r['module']}](../{r['script']}) | {', '.join(r['candidate_atoms'])} | {r['scope']}。{r['limits']}。 | {hits} | {bound} |")
    lines.extend(["", "## 136 族显式变体和判据", "",
                  "每个字段的值是显式参数。多个字段需按契约配对；不适用的组合逐项说明，不能静默跳过。收到旧结果不等于命中任何一个切点。",
                  "性能、资源及长稳阈值另见机器可读 normative_envelopes 与原规范 §7。建议阈值在执行前冻结，不因结果不佳调宽；无法证实切点或证据不足，不算通过。", "",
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
    p.add_argument("--atom", help="Print bounded witness links and tuples not listed in the incremental index")
    args=p.parse_args()
    plan=json.loads(PLAN.read_text(encoding="utf-8"))
    cross=json.loads(CROSSWALK.read_text(encoding="utf-8"))
    oracles=json.loads(ORACLES.read_text(encoding="utf-8"))
    rows=validate(plan,cross,oracles)
    index = json.loads(WITNESSES.read_text(encoding="utf-8"))
    records = validate_witnesses(index, oracles, plan)
    if args.atom:
        require(args.atom in oracles["rows"], "unknown requirement")
        matching = [r for r in records if args.atom in r["variants"]]
        linked = [v for r in matching for v in r["variants"][args.atom]]
        axes = oracles["rows"][args.atom]["axes"]
        import itertools
        unlisted = [v for values in itertools.product(*axes.values())
                    if (v := dict(zip(axes, values))) not in linked]
        print(json.dumps({"atom": args.atom, "indexed_bounded_witnesses": matching,
                          "tuples_not_listed_in_incremental_index": unlisted,
                          "qualification": "NOT_EVALUATED"}, ensure_ascii=True))
        return
    text=summary(rows,oracles)
    if args.write:
        OUT.write_text(text,encoding="utf-8",newline="\n")
    else:
        require(OUT.read_text(encoding="utf-8")==text,"stale evidence summary")
    states=collections.Counter(e["evidence_state"] for r in rows for e in r["runs"])
    print(f"{len(rows)} modules; {sum(states.values())} retained runs; {len(oracles['rows'])} concrete oracle rows; {dict(states)}")


if __name__ == "__main__":
    main()
