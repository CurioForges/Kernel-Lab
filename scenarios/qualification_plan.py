"""Validate and render the qualification design, without issuing test verdicts."""
import argparse
import collections
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "scenarios/qualification-plan.json"
CATALOG = ROOT / "scenarios/catalog.json"
SUMMARY = ROOT / "specification/QUALIFICATION-CASE-MATRIX.md"


def need(condition, error):
    if not condition:
        raise ValueError(error)


def ids(records, key):
    result = {}
    for record in records:
        item = record[key]
        need(item not in result, f"duplicate {key}: {item}")
        result[item] = record
    return result


def validate(plan, catalog):
    need(plan["schema_version"] == 1, "unknown planning schema")
    source = ids(catalog, "id")
    need(len(source) == 136, "expected all 136 catalog families")
    need(plan["catalog_semantics"] == catalog, "catalog semantics drifted; re-audit the plan")
    requirements = ids(plan["requirements"], "id")
    aliases = ids(plan["aliases"], "alias")
    cases = ids(plan["cases"], "id")
    families = collections.defaultdict(list)
    for ident, row in requirements.items():
        family = row["family"]
        need(family in source and re.fullmatch(f"{family}\\.\\d{{2}}", ident), f"bad atom id {ident}")
        need(row["assertion"].strip() and row["oracle"].strip(), f"blank assertion/oracle: {ident}")
        need(row["platform"] in {"outside_round_macos", "native_linux", "native_windows",
                                  "one_primary_native", "native_linux_and_windows"}, f"unknown scope: {ident}")
        need(row["gate"] in {"g1_g2", "after_g2", "after_g3"}, f"unknown gate: {ident}")
        families[family].append(ident)
    need(set(families) == set(source), "family missing assertions")
    for ident, row in aliases.items():
        parent = row["canonical"]
        need(ident in requirements and parent in requirements and ident != parent
             and parent not in aliases and row["why"].strip(), f"bad equivalence: {ident}")
        need(all(requirements[ident][k] == requirements[parent][k] for k in ("platform", "gate")),
             f"scope differs: {ident} and {parent}")

    inverse = collections.defaultdict(list)
    for name, case in cases.items():
        need(re.fullmatch(r"case-[a-z0-9-]+", name) and case["setup"].strip(), f"bad case: {name}")
        need(case["status"] == "planned", f"test verdict does not belong in case design: {name}")
        refs = case["checks"]
        need(refs and len(refs) == len(set(refs)), f"empty/duplicate case checks: {name}")
        for ref in refs:
            need(ref in requirements and ref not in aliases, f"unknown/noncanonical reference: {name}/{ref}")
            inverse[ref].append(name)
    need(set(inverse) == set(requirements) - set(aliases), "missing canonical coverage")
    for ident, variant_axes in plan["matrix_axes"].items():
        need(ident in requirements and variant_axes
             and all(vals and len(set(vals)) == len(vals) for vals in variant_axes.values()), f"bad matrix: {ident}")

    hints = plan["existing_module_candidates"]
    need(set(hints) == set(source), "sample hints omit a family")
    modules = {name for values in hints.values() for name in values}
    for name in modules:
        need(re.fullmatch(r"[a-z][a-z0-9_]*", name)
             and (ROOT / "scenarios/cases" / (name + ".py")).is_file(), f"invalid sample module {name}")
    for sample in plan["known_sample_candidates"]:
        need(sample["module"] in modules and sample["requirements"]
             and all(ident in requirements for ident in sample["requirements"])
             and sample["evidence_limit"].strip() and sample["verdict"] == "candidate_sample_not_qualification",
             "sample hint must not claim a verdict")
    return requirements, aliases, cases, families, inverse


def render(plan, result):
    req, aliases, cases, families, inverse = result
    lines = [
        "# 可靠性验收：原子要求与共享用例清单",
        "",
        "这是**施工清单，不是验收结果**。权威语义仍来自 [QUALIFICATION-v1](QUALIFICATION-v1.md) 和固定候选的公开契约。",
        "机器可读真源：[qualification-plan.json](../scenarios/qualification-plan.json)。现有模块目录见 [IMPLEMENTATION-STATUS](IMPLEMENTATION-STATUS.md)。",
        "",
        f"- 规范来源提交：`{plan['spec_baseline']}`。",
        f"- {len(families)} 个场景族 → {len(req)} 条判定项 → {len(inverse)} 条去重后的判定项（{len(aliases)} 条等价入口保留映射）。",
        f"- {len(cases)} 个共享测试方案，其中 {sum(len(c['checks']) > 1 for c in cases.values())} 个复用同次实验验证多个判定项。",
        "- 本轮资格范围原生 Linux/Windows x64。没有执行不等于失败；其他平台不算通过。长期场景保留 G2/G3 前置门槛。",
        "- 表中的旧模块是复用候选，不是原子要求已验收；更细的样本和未验证部分在 JSON 的 known_sample_candidates。",
        "",
        "## 结构与实施顺序",
        "",
        "1. **先读取要求**：场景族是索引；每条判定项用稳定 ID。各参数值、平台、SDK、故障切点逐变体独立记录，不能被一个通过结果代替。JSON 的 matrix_axes 显式补充最容易误合并的矩阵；同一判定项文字中的其他变体同样必做。",
        "2. **再看等价与复用**：只有触发条件、预期和独立判据相同才合并为同一判定项；原 ID 保留。相同环境但断言不同的，可以复用一次实验但必须分别打勾。组合负载和单因素结果不能互证。",
        "3. **先盘点再补测**：逐一核对旧模块的真实断言和证据，把样本映射到明确的平台、制品和变体；覆盖不足就扩充同一用例，避免重写。再按规范 §9.1 顺序补缺：账本/身份/故障切点优先，其次资源隔离、各 SDK/平台和组合场景。固定候选样本不能冒充正式发布包验收。",
        "4. **验收单独留证**：每个执行单元记录用例、原子 ID、变体、平台/SDK、候选及摘要、实际切点、独立判据和 PASS/FAIL/INFRA_ERROR/NOT_RUN/N/A/SPEC_GAP；有缺口不能整族通过。正式 72h/30d 不与短测混记。",
        "",
        "## 场景族 → 原子要求 → 用例",
        "",
        "| 场景族 | 原子要求 | 共享用例 ID（可在 JSON 搜索） | 现有复用候选 |",
        "|---|---|---|---|",
    ]
    for family, atoms in families.items():
        group = sorted({case for atom in atoms for case in inverse[aliases.get(atom, {}).get("canonical", atom)]})
        hints = plan["existing_module_candidates"][family]
        lines.append(f"| {family} | {', '.join(atoms)} | {', '.join(group)} | {', '.join(hints) if hints else '—'} |")
    lines.extend(["", "## 逐条判定及用例索引", ""])
    for family, atoms in families.items():
        lines.extend([f"### {family}", "", "| 原子 ID | 必须看到的结果 | 用例 ID |",
                      "|---|---|---|"])
        for atom in atoms:
            current = aliases.get(atom, {}).get("canonical", atom)
            clause = req[atom]["assertion"].replace("|", "\\|")
            lines.append(f"| {atom} | {clause} | {', '.join(inverse[current])} |")
        lines.append("")
    lines.extend(["", "## 等价要求登记", ""])
    for alias in aliases.values():
        lines.append(f"- {alias['alias']} → {alias['canonical']}：{alias['why']}")
    return "\n".join(lines) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = p.parse_args()
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    cat = json.loads(CATALOG.read_text(encoding="utf-8"))
    result = validate(plan, cat)
    summary = render(plan, result)
    if args.write:
        SUMMARY.write_text(summary, encoding="utf-8", newline="\n")
    else:
        need(SUMMARY.read_text(encoding="utf-8") == summary, "rendered case matrix is stale")
    req, aliases, cases, families, _ = result
    print(f"{len(families)} families, {len(req)} requirements, {len(aliases)} aliases, {len(cases)} planned cases")


if __name__ == "__main__":
    main()
