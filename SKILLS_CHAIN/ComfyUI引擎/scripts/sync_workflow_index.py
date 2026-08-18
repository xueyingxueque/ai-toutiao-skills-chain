# -*- coding: utf-8 -*-
"""动态同步工作流索引：把「全量测试结果」合并进 workflow_index.json
=====================================================================
为什么需要：工作流会持续调整/更新，测试状态也会变（未跑通 → 测试通 → 可用）。
本脚本把 <ENGINE_ROOT>/comfy_scan/ 下的测试结果（coverage_results.json + health_report_v4.json）
合并进 ComfyUI引擎 的 workflow_index.json，让调用方（comfy.py / 导演引擎）永远读到最新状态。

用法（用户测通新工作流后执行）：
    cd <SKILLS_ROOT>/ComfyUI引擎/scripts
    python sync_workflow_index.py

数据源（按优先级覆盖）：
    1. <ENGINE_ROOT>/comfy_scan/coverage_results.json  ← 全量冒烟测试结果（OK/FAIL/SKIP_MODEL + 耗时 + 定位/场景）
    2. <ENGINE_ROOT>/comfy_scan/health_report_v4.json  ← 静态体检（节点/模型三态）
    3. 无测试记录的工作流 → test_state=UNKNOWN（按静态体检 READY 判断可试跑）

产出：workflow_index.json 每个条目增加字段：
    test_state: OK | FAIL | SKIP_MODEL | UNKNOWN
    elapsed_s: 实测耗时（秒）
    test_error: 测试失败原因（截断）
    定位/场景: 从覆盖率结果继承（调用方选工作流的依据）
"""
import json, os, sys, time

BASE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(BASE)                      # ComfyUI引擎/
INDEX_PATH = os.path.join(SKILL_ROOT, "workflow_index.json")
SCAN_DIR = r"<ENGINE_ROOT>/comfy_scan"
COVERAGE = os.path.join(SCAN_DIR, "coverage_results.json")
HEALTH = os.path.join(SCAN_DIR, "health_report_v4.json")
WF_ROOT = r"<COMFYUI_ROOT>/user/default/workflows"


def rel_to_abs(rel):
    """相对路径（coverage 用）→ 绝对路径（索引用）"""
    return os.path.join(WF_ROOT, rel.replace("/", os.sep))


def load_test_results():
    """返回 {abs_path: {test_state, elapsed, error, 定位, 场景}}"""
    out = {}
    if os.path.exists(COVERAGE):
        data = json.load(open(COVERAGE, encoding="utf-8"))
        # coverage 是累积追加的（多轮），按 path 取最新
        latest = {}
        for r in data:
            latest[r["path"]] = r
        for rel, r in latest.items():
            st = r.get("status", "UNKNOWN")
            # ERROR（转换期异常）视为 FAIL
            if st == "ERROR":
                st = "FAIL"
            out[rel_to_abs(rel)] = {
                "test_state": st,
                "elapsed_s": r.get("elapsed"),
                "test_error": (r.get("error") or "")[:120] if st != "OK" else None,
                "定位": r.get("定位", ""),
                "场景": r.get("场景", ""),
            }
    return out


def load_health():
    """返回 {rel_path: health 记录}（静态体检）"""
    out = {}
    if os.path.exists(HEALTH):
        data = json.load(open(HEALTH, encoding="utf-8"))
        for w in data.get("workflows", []):
            out[w["path"]] = w
    return out


def main():
    tests = load_test_results()
    health = load_health()
    if os.path.exists(INDEX_PATH):
        index = json.load(open(INDEX_PATH, encoding="utf-8"))
    else:
        index = {"scanned_dir": WF_ROOT, "server_object_info": True, "workflows": []}

    by_abs = {}
    for w in index.get("workflows", []):
        p = w.get("path", "")
        by_abs[p] = w

    # 用 health 的完整清单兜底（若索引缺失某些工作流）
    for rel, hw in health.items():
        ap = rel_to_abs(rel)
        if ap not in by_abs:
            by_abs[ap] = {
                "name": os.path.basename(ap),
                "path": ap,
                "state": hw.get("status", "UNKNOWN"),
                "missing_nodes": hw.get("missing_nodes", []),
                "models": hw.get("missing_models_refs", []) or [],
                "api_format": False,
                "error": None,
            }

    updated = 0
    for ap, w in by_abs.items():
        t = tests.get(ap)
        if not t:
            # 无测试记录：静态 READY → 可试跑；其余维持
            if w.get("state") == "READY" and "test_state" not in w:
                w["test_state"] = "UNKNOWN"
            continue
        w["test_state"] = t["test_state"]
        if t["elapsed_s"] is not None:
            w["elapsed_s"] = t["elapsed_s"]
        if t["test_error"]:
            w["test_error"] = t["test_error"]
        if t["定位"]:
            w["定位"] = t["定位"]
        if t["场景"]:
            w["场景"] = t["场景"]
        updated += 1

    wfs = list(by_abs.values())
    # 汇总
    from collections import Counter
    ts = Counter(w.get("test_state", "UNKNOWN") for w in wfs)
    ss = Counter(w.get("state", "UNKNOWN") for w in wfs)
    index["workflows"] = wfs
    index["synced_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    index["summary_test"] = dict(ts)
    index["summary_static"] = dict(ss)
    json.dump(index, open(INDEX_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print("同步完成：%d 个工作流，%d 条测试状态更新" % (len(wfs), updated))
    print("测试状态分布:", dict(ts))
    print("静态状态分布:", dict(ss))


if __name__ == "__main__":
    main()
