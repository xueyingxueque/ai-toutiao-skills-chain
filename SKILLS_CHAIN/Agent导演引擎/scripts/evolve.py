#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
进化闭环执行器 — Agent 导演引擎 暗幕 EVOLVE

进化的本质不是记录，是改写自己的决策规则。只写日志不改规则 = 假进化。

用法:
  开工前（必跑，3 秒钟省你半小时）:
      python evolve.py recall --input-type article --channel hyperframes

  收工后（强制）:
      python evolve.py log --project "程序员真相" --input-type article \
          --channel hyperframes --planned 60 --actual 58.4 \
          --qc L1=pass,L2=pass,L3=fail,L4=pass --cost 0 --minutes 18 \
          --fallback tts_layer1_failed

      python evolve.py card --situation "3000字长文做60s" --decision "砍成单一论点" \
          --rationale "L3诊断内容过载" --outcome good \
          --rule "长文入视频，宁可1个点讲透"

      python evolve.py fail --symptom "口播与画面差2.3s" --cause "按字数估时长没用TTS实测" \
          --fix "先合成音频取真实时长再排分镜" --channel hyperframes

      python evolve.py pattern --name "认知颠覆60s科普" --from-sb storyboard.json

      python evolve.py cap --channel hyperframes --result success --minutes 18

  定期:
      python evolve.py review          # 横向复盘 + E5 触发检查
      python evolve.py stats           # 看一眼家底
"""
import os, sys, json, argparse, datetime, collections

HERE = os.path.dirname(os.path.abspath(__file__))
MEM = os.path.join(os.path.dirname(HERE), "memory")
TPL = os.path.join(os.path.dirname(HERE), "templates")

F_LOG = os.path.join(MEM, "production-log.jsonl")
F_CARD = os.path.join(MEM, "decision-cards.jsonl")
F_FAIL = os.path.join(MEM, "failure-modes.jsonl")
F_PAT = os.path.join(MEM, "pattern-library.json")
F_CAP = os.path.join(MEM, "capability-matrix.json")


def now():
    return datetime.datetime.now().isoformat(timespec="minutes")


def ensure_mem():
    os.makedirs(MEM, exist_ok=True)
    os.makedirs(TPL, exist_ok=True)
    for f in (F_LOG, F_CARD, F_FAIL):
        if not os.path.exists(f):
            open(f, "w", encoding="utf-8").close()
    if not os.path.exists(F_PAT):
        _dump(F_PAT, {"patterns": [], "updated": now()})
    if not os.path.exists(F_CAP):
        _dump(F_CAP, {"channels": {}, "updated": now()})


def _load(p, default):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _dump(p, obj):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def _lines(p):
    if not os.path.exists(p):
        return []
    out = []
    with open(p, encoding="utf-8") as f:
        for ln in f:
            ln = ln.strip()
            if ln:
                try:
                    out.append(json.loads(ln))
                except Exception:
                    pass
    return out


def _append(p, obj):
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


# ---------------- E1 片场日志 ----------------
def cmd_log(a):
    qc = {}
    if a.qc:
        for kv in a.qc.split(","):
            if "=" in kv:
                k, v = kv.split("=", 1)
                qc[k.strip().upper()] = v.strip().lower()
    rec = {
        "ts": now(),
        "project": a.project,
        "input_type": a.input_type,
        "channel_used": a.channel,
        "fallback_triggered": a.fallback or [],
        "duration_planned": a.planned,
        "duration_actual": a.actual,
        "qc": qc,
        "cost": a.cost,
        "wall_time_min": a.minutes,
        "user_feedback": a.feedback,
    }
    _append(F_LOG, rec)
    print(f"[E1] 片场日志已写入（第 {len(_lines(F_LOG))} 条）")

    # 顺手更新能力矩阵
    if a.channel:
        result = "fail" if any(v == "fail" for v in qc.values()) else "success"
        _cap_update(a.channel, result, a.minutes, note=a.project)
        print(f"[E4] 能力矩阵已同步：{a.channel} → {result}")

    _check_triggers(verbose=True)


# ---------------- E2 决策卡 ----------------
def cmd_card(a):
    rec = {
        "ts": now(),
        "situation": a.situation,
        "decision": a.decision,
        "rationale": a.rationale,
        "outcome": a.outcome,
        "reusable": a.outcome in ("good", "great"),
        "rule_extracted": a.rule,
        "user_corrected": bool(a.user_corrected),
    }
    _append(F_CARD, rec)
    print(f"[E2] 决策卡已写入（第 {len(_lines(F_CARD))} 张）")
    if a.user_corrected:
        print("[E5·触发] 用户纠正了决策 → 现在就把这条规则写进 SKILL.md 或对应 reference，别只留日志")
        print(f"        规则：{a.rule}")


# ---------------- 失败模式 ----------------
def cmd_fail(a):
    prev = _lines(F_FAIL)
    same = [x for x in prev if x.get("symptom") == a.symptom]
    rec = {
        "ts": now(),
        "symptom": a.symptom,
        "cause": a.cause,
        "fix": a.fix,
        "channel": a.channel,
        "layer": a.layer,
        "occurrence": len(same) + 1,
    }
    _append(F_FAIL, rec)
    print(f"[E4] 失败模式已入库（该症状第 {rec['occurrence']} 次）")
    if rec["occurrence"] >= 2:
        print("=" * 60)
        print("[E5·触发] 同一错误第 2 次出现 —— 必须改写规则，不许只记日志！")
        print(f"  症状：{a.symptom}")
        print(f"  根因：{a.cause}")
        print(f"  修法：{a.fix}")
        print(f"  动作：把修法写进 SKILL.md 铁律或 references/14-qc-loop.md 的失败模式表")
        print("=" * 60)


# ---------------- E3 模板沉淀 ----------------
def _abstract_sb(sb):
    """把具体分镜抽象成可复用结构骨架（去内容留结构）"""
    shots = sb.get("shots", [])
    total = round(sum(float(s.get("duration", 0)) for s in shots), 1)
    skeleton = []
    for s in shots:
        d = float(s.get("duration", 0))
        v = s.get("visual") if isinstance(s.get("visual"), dict) else {}
        skeleton.append({
            "beat": s.get("beat"),
            "duration": d,
            "ratio": round(d / total, 3) if total else 0,
            "size": v.get("shot_size"),
            "camera": v.get("camera"),
            "angle": v.get("angle"),
            "purpose": s.get("purpose") or s.get("note"),
        })
    return {
        "total_duration": total,
        "shot_count": len(shots),
        "beat_sequence": [s.get("beat") for s in shots],
        "skeleton": skeleton,
        "style_negative": sb.get("anchors", {}).get("style", {}).get("negative"),
    }


def cmd_pattern(a):
    lib = _load(F_PAT, {"patterns": [], "updated": now()})
    entry = {
        "name": a.name,
        "created": now(),
        "input_type": a.input_type,
        "platform": a.platform,
        "channel": a.channel,
        "use_count": 1,
        "success_count": 1,
        "promoted": False,
    }
    if a.from_sb:
        if not os.path.exists(a.from_sb):
            print(f"[FATAL] 找不到 {a.from_sb}")
            sys.exit(3)
        sb = _load(a.from_sb, {})
        entry["structure"] = _abstract_sb(sb)
        m = sb.get("meta", {})
        entry.setdefault("platform", m.get("platform"))
        entry.setdefault("input_type", m.get("input_type"))

    exist = next((p for p in lib["patterns"] if p["name"] == a.name), None)
    if exist:
        exist["use_count"] = exist.get("use_count", 0) + 1
        exist["success_count"] = exist.get("success_count", 0) + 1
        exist["last_used"] = now()
        if entry.get("structure"):
            exist["structure"] = entry["structure"]
        print(f"[E3] 模板「{a.name}」已复用 {exist['use_count']} 次，成功 {exist['success_count']} 次")
        if exist["success_count"] >= 3 and not exist.get("promoted"):
            exist["promoted"] = True
            tp = os.path.join(TPL, f"{a.name}.json")
            _dump(tp, exist)
            print("=" * 60)
            print(f"[E5·触发] 连续成功 3 次 → 已提升为默认模板：templates/{a.name}.json")
            print("          下次同类输入直接套这个骨架，不用从零想结构")
            print("=" * 60)
    else:
        lib["patterns"].append(entry)
        print(f"[E3] 新模板「{a.name}」已沉淀（共 {len(lib['patterns'])} 个）")
    lib["updated"] = now()
    _dump(F_PAT, lib)


# ---------------- E4 能力矩阵 ----------------
def _cap_update(channel, result, minutes=None, note=None):
    cap = _load(F_CAP, {"channels": {}, "updated": now()})
    ch = cap["channels"].setdefault(channel, {
        "status": "unknown", "success_count": 0, "fail_count": 0,
        "consecutive_fail": 0, "avg_minutes": None, "runs": 0, "notes": []
    })
    ch["runs"] = ch.get("runs", 0) + 1
    if result == "success":
        ch["success_count"] += 1
        ch["consecutive_fail"] = 0
        ch["status"] = "healthy"
    else:
        ch["fail_count"] += 1
        ch["consecutive_fail"] = ch.get("consecutive_fail", 0) + 1
        if ch["consecutive_fail"] >= 3:
            ch["status"] = "degraded"
    if minutes:
        prev, n = ch.get("avg_minutes"), ch["runs"]
        ch["avg_minutes"] = round(minutes if prev is None else (prev * (n - 1) + minutes) / n, 1)
    if note:
        ch["notes"] = (ch.get("notes", []) + [f"{now()} {result} {note}"])[-8:]
    ch["last_run"] = now()
    cap["updated"] = now()
    _dump(F_CAP, cap)
    return ch


def cmd_cap(a):
    if a.register:
        cap = _load(F_CAP, {"channels": {}, "updated": now()})
        cap["channels"].setdefault(a.channel, {
            "status": "unknown", "success_count": 0, "fail_count": 0,
            "consecutive_fail": 0, "avg_minutes": None, "runs": 0, "notes": []
        })
        cap["channels"][a.channel]["registered"] = now()
        if a.desc:
            cap["channels"][a.channel]["desc"] = a.desc
        _dump(F_CAP, cap)
        print(f"[E4] 新执行器已登记：{a.channel}")
        return
    ch = _cap_update(a.channel, a.result, a.minutes)
    print(f"[E4] {a.channel} → {a.result}｜成功{ch['success_count']} 失败{ch['fail_count']} "
          f"均耗时{ch['avg_minutes']}min 状态[{ch['status']}]")
    if ch["status"] == "degraded":
        print(f"[E5·触发] {a.channel} 连续失败 {ch['consecutive_fail']} 次 → 标记 degraded，"
              f"路由决策树里降权，优先走备用通道")


# ---------------- 开工前检索 ----------------
def cmd_recall(a):
    logs, cards, fails = _lines(F_LOG), _lines(F_CARD), _lines(F_FAIL)
    cap = _load(F_CAP, {"channels": {}})
    lib = _load(F_PAT, {"patterns": []})

    print("=" * 66)
    print("  开工前记忆检索 —— 别在同一个坑里摔第二次")
    print("=" * 66)

    if a.input_type:
        rel = [l for l in logs if l.get("input_type") == a.input_type]
        print(f"\n【同类输入历史】input_type={a.input_type} 共 {len(rel)} 次")
        for l in rel[-3:]:
            qc = l.get("qc", {})
            bad = [k for k, v in qc.items() if v == "fail"]
            print(f"  · {l.get('ts')} {l.get('project')} 走 {l.get('channel_used')}，"
                  f"{l.get('wall_time_min')}min，{'QC挂在' + ','.join(bad) if bad else 'QC全绿'}")
        ch_stat = collections.Counter(l.get("channel_used") for l in rel)
        if ch_stat:
            print(f"  → 该输入类型最常用通道：{ch_stat.most_common(1)[0][0]}")

    relf = [f for f in fails
            if not a.channel or a.channel in (f.get("channel") or "") or (f.get("channel") in ("", "*"))]
    seen = {}
    for f in relf:
        s = f.get("symptom")
        if s not in seen or f.get("occurrence", 1) >= seen[s].get("occurrence", 1):
            seen[s] = f
    ranked = sorted(seen.values(), key=lambda x: -x.get("occurrence", 1))[:8]
    print(f"\n【失败模式警戒】{len(seen)} 类相关（按复发次数排序，展示前 {len(ranked)} 条）")
    for f in ranked:
        tag = f"×{f.get('occurrence')}" if f.get("occurrence", 1) > 1 else " "
        print(f"  ⚠{tag} {f.get('symptom')}")
        print(f"     根因：{f.get('cause')}")
        print(f"     修法：{f.get('fix')}")

    print(f"\n【通道健康度】")
    if cap.get("channels"):
        for name, c in sorted(cap["channels"].items(),
                              key=lambda x: -(x[1].get("success_count", 0))):
            flag = {"healthy": "✔", "degraded": "✗", "unknown": "?",
                    "unavailable": "✗"}.get(c.get("status"), "?")
            am = c.get("avg_minutes")
            am = f"{am}min" if am else "未实测"
            print(f"  {flag} {name:<16} 成功{c.get('success_count',0)}/失败{c.get('fail_count',0)}"
                  f"  均耗时{am:<8}[{c.get('status')}]  {c.get('desc','')[:34]}")
    else:
        print("  （空 —— 首次运行，跑完一条就有数据了）")

    reusable = [c for c in cards if c.get("reusable") and c.get("rule_extracted")]
    print(f"\n【可复用决策规则】{len(reusable)} 条")
    for c in reusable[-6:]:
        star = "★" if c.get("user_corrected") else "·"
        print(f"  {star} {c.get('rule_extracted')}")

    pats = lib.get("patterns", [])
    if a.input_type:
        pats = [p for p in pats if not p.get("input_type") or p.get("input_type") == a.input_type] or pats
    print(f"\n【可套用模板】{len(pats)} 个")
    for p in pats[-5:]:
        pm = "【默认】" if p.get("promoted") else ""
        st = p.get("structure", {})
        print(f"  · {pm}{p.get('name')}  {st.get('total_duration','?')}s/"
              f"{st.get('shot_count','?')}镜  用过{p.get('use_count',0)}次")
        if st.get("beat_sequence"):
            print(f"     beat: {'→'.join(str(b) for b in st['beat_sequence'])}")
    print("\n" + "=" * 66)
    if not logs:
        print("  首跑。跑完记得 evolve.py log，下次这里就有料了。")
    print("=" * 66)


# ---------------- E5 触发检查 + 横向复盘 ----------------
def _check_triggers(verbose=False):
    logs, fails = _lines(F_LOG), _lines(F_FAIL)
    hits = []
    n = len(logs)
    if n and n % 10 == 0:
        hits.append(f"累计 {n} 次生产 → 该做横向复盘了：跑 evolve.py review")
    cap = _load(F_CAP, {"channels": {}})
    for name, c in cap.get("channels", {}).items():
        if c.get("status") == "degraded":
            hits.append(f"通道 {name} 处于 degraded，路由时降权或先修")
    sym = collections.Counter(f.get("symptom") for f in fails)
    for s, cnt in sym.items():
        if cnt >= 2:
            hits.append(f"「{s}」已出现 {cnt} 次 → 必须写进 SKILL.md/reference，改规则不是记日志")
    if verbose and hits:
        print("-" * 60)
        print("[E5 触发提醒]")
        for h in hits:
            print(f"  ! {h}")
        print("-" * 60)
    return hits


def cmd_review(a):
    logs, cards, fails = _lines(F_LOG), _lines(F_CARD), _lines(F_FAIL)
    cap = _load(F_CAP, {"channels": {}})
    if not logs:
        print("还没有生产记录，先干活再复盘。")
        return
    print("=" * 66)
    print(f"  横向复盘 · 累计 {len(logs)} 次生产 · {now()}")
    print("=" * 66)

    ch = collections.Counter(l.get("channel_used") for l in logs)
    ch_fail = collections.Counter()
    for l in logs:
        if any(v == "fail" for v in (l.get("qc") or {}).values()):
            ch_fail[l.get("channel_used")] += 1
    print("\n[1] 哪条通道最稳")
    for name, cnt in ch.most_common():
        f = ch_fail.get(name, 0)
        rate = round((cnt - f) / cnt * 100) if cnt else 0
        avg = cap.get("channels", {}).get(name, {}).get("avg_minutes")
        print(f"  {name:<16} 用 {cnt} 次  QC通过率 {rate}%  均耗时 {avg}min")
    best = max(ch.items(), key=lambda x: (x[1] - ch_fail.get(x[0], 0)))[0] if ch else None
    if best:
        print(f"  → 主力通道建议：{best}")

    it = collections.Counter(l.get("input_type") for l in logs)
    it_fail = collections.Counter()
    for l in logs:
        if any(v == "fail" for v in (l.get("qc") or {}).values()):
            it_fail[l.get("input_type")] += 1
    print("\n[2] 哪类输入最容易翻车")
    for name, cnt in it.most_common():
        f = it_fail.get(name, 0)
        print(f"  {name:<12} {cnt} 次，翻车 {f} 次" + ("   ← 重点关注" if f and f / cnt > 0.3 else ""))

    layer = collections.Counter()
    for l in logs:
        for k, v in (l.get("qc") or {}).items():
            if v == "fail":
                layer[k] += 1
    print("\n[3] QC 最常挂在哪层")
    if layer:
        for k, v in layer.most_common():
            hint = {"L1": "技术：渲染/音频合成参数", "L2": "一致性：锚点密度不够",
                    "L3": "叙事：立意与节奏没想透", "L4": "平台：画幅时长没按规矩来"}.get(k, "")
            print(f"  {k} 挂 {v} 次   {hint}")
        top = layer.most_common(1)[0][0]
        print(f"  → 下阶段重点补强：{top}")
    else:
        print("  （无 QC 失败记录）")

    print("\n[4] 降级链触发情况")
    fb = collections.Counter()
    for l in logs:
        for x in (l.get("fallback_triggered") or []):
            fb[x] += 1
    if fb:
        for k, v in fb.most_common():
            print(f"  {k} 触发 {v} 次" + ("   ← 该修主链路了" if v >= 3 else ""))
    else:
        print("  主链路一直没掉过，稳。")

    print("\n[5] 已沉淀规则")
    for c in [c for c in cards if c.get("rule_extracted")][-8:]:
        print(f"  · {c['rule_extracted']}")

    hits = _check_triggers()
    print("\n[6] E5 触发项")
    if hits:
        for h in hits:
            print(f"  ! {h}")
    else:
        print("  无待处理触发。")

    print("\n" + "=" * 66)
    print("  复盘不是写总结。上面每条「→」都要落成 SKILL.md / reference 的实际改动。")
    print("=" * 66)


def cmd_stats(a):
    print(f"片场日志 {len(_lines(F_LOG))} 条 | 决策卡 {len(_lines(F_CARD))} 张 | "
          f"失败模式 {len(_lines(F_FAIL))} 条 | 模板 {len(_load(F_PAT, {'patterns':[]})['patterns'])} 个 | "
          f"通道 {len(_load(F_CAP, {'channels':{}})['channels'])} 条")
    _check_triggers(verbose=True)


def main():
    ensure_mem()
    ap = argparse.ArgumentParser(description="Agent 导演引擎 · 进化闭环")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("log", help="E1 写片场日志")
    p.add_argument("--project", required=True)
    p.add_argument("--input-type", required=True)
    p.add_argument("--channel", required=True)
    p.add_argument("--planned", type=float)
    p.add_argument("--actual", type=float)
    p.add_argument("--qc", help="L1=pass,L2=pass,L3=fail,L4=pass")
    p.add_argument("--cost", type=float, default=0)
    p.add_argument("--minutes", type=float)
    p.add_argument("--fallback", nargs="*")
    p.add_argument("--feedback")
    p.set_defaults(func=cmd_log)

    p = sub.add_parser("card", help="E2 写决策卡")
    p.add_argument("--situation", required=True)
    p.add_argument("--decision", required=True)
    p.add_argument("--rationale", default="")
    p.add_argument("--outcome", default="good", choices=["great", "good", "mixed", "bad"])
    p.add_argument("--rule", default="")
    p.add_argument("--user-corrected", action="store_true")
    p.set_defaults(func=cmd_card)

    p = sub.add_parser("fail", help="失败模式入库")
    p.add_argument("--symptom", required=True)
    p.add_argument("--cause", required=True)
    p.add_argument("--fix", required=True)
    p.add_argument("--channel", default="")
    p.add_argument("--layer", default="", help="L1/L2/L3/L4")
    p.set_defaults(func=cmd_fail)

    p = sub.add_parser("pattern", help="E3 模板沉淀")
    p.add_argument("--name", required=True)
    p.add_argument("--from-sb", help="从 storyboard.json 抽象结构")
    p.add_argument("--input-type")
    p.add_argument("--platform")
    p.add_argument("--channel")
    p.set_defaults(func=cmd_pattern)

    p = sub.add_parser("cap", help="E4 能力矩阵更新")
    p.add_argument("--channel", required=True)
    p.add_argument("--result", choices=["success", "fail"], default="success")
    p.add_argument("--minutes", type=float)
    p.add_argument("--register", action="store_true", help="登记新执行器")
    p.add_argument("--desc")
    p.set_defaults(func=cmd_cap)

    p = sub.add_parser("recall", help="开工前记忆检索")
    p.add_argument("--input-type")
    p.add_argument("--channel")
    p.set_defaults(func=cmd_recall)

    p = sub.add_parser("review", help="横向复盘 + E5 触发检查")
    p.set_defaults(func=cmd_review)

    p = sub.add_parser("stats", help="看家底")
    p.set_defaults(func=cmd_stats)

    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
