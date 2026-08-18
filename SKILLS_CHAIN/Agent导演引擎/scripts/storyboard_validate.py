#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
分镜校验器 — Agent 导演引擎 幕三自检

用法:
    python storyboard_validate.py <storyboard.json> [--strict] [--pre-delivery]

    --strict        警告也视为失败
    --pre-delivery  交付前模式，额外强制 duration_source == tts_measured

退出码: 0=通过 1=有ERROR 2=--strict下有WARN 3=文件问题
"""
import sys, json, os

VALID_BEATS = {"hook", "setup", "develop", "turn", "climax", "payoff", "cta"}
VALID_SIZES = {"大远景", "远景", "全景", "中景", "中近景", "近景", "特写", "大特写"}
VALID_TL_SRC = {"estimated", "tts_measured", "asr_measured", "srt_given"}

E, W, I = [], [], []


def err(m): E.append(m)
def warn(m): W.append(m)
def info(m): I.append(m)


def validate(sb, pre_delivery=False):
    meta = sb.get("meta", {})
    anchors = sb.get("anchors", {})
    shots = sb.get("shots", [])

    # ---------- meta ----------
    for k in ("title", "platform", "aspect", "fps", "total_duration", "render_channel"):
        if k not in meta:
            err(f"meta 缺少必填字段: {k}")
    if not meta.get("fallback_chain"):
        err("meta.fallback_chain 为空 —— 违反铁律 R5（降级不失败），每条主通道必须有 fallback")

    # ---------- shots 基础 ----------
    if not shots:
        err("shots 为空")
        return

    total = round(sum(float(s.get("duration", 0)) for s in shots), 2)
    declared = float(meta.get("total_duration", 0))
    if abs(total - declared) > 0.5:
        err(f"meta.total_duration({declared}) 与 Σshots.duration({total}) 差 {abs(total-declared):.2f}s > 0.5s")

    # ---------- 锚点索引 ----------
    char_ids = {c.get("id"): c for c in anchors.get("characters", [])}
    scene_ids = {s.get("id") for s in anchors.get("scenes", [])}
    style = anchors.get("style", {}) or {}
    negative = (style.get("negative") or "").strip()
    if not negative:
        err("anchors.style.negative 为空 —— 负面约束必须存在（防崩坏）")

    # 角色锚点五级密度
    for cid, c in char_ids.items():
        a = (c.get("anchor") or "").strip()
        if not a:
            err(f"角色 {cid} 缺 anchor 原句")
            continue
        feats = [x for x in a.replace("，", ",").split(",") if x.strip()]
        if len(feats) < 5:
            err(f"角色 {cid} 锚点仅 {len(feats)} 个特征，需 ≥5（L1年龄性别/L2面部标识/L3发型/L4服装/L5配件）")

    # ---------- hook ----------
    first = shots[0]
    if first.get("beat") != "hook":
        err(f"首镜 beat={first.get('beat')}，必须为 hook")
    if float(first.get("duration", 99)) > 3.0:
        err(f"hook 镜时长 {first.get('duration')}s > 3.0s —— 违反黄金三秒铁律")

    # ---------- 逐镜 ----------
    prev_out = None
    for idx, s in enumerate(shots):
        sid = s.get("id", idx + 1)
        tag = f"镜{sid}"

        ti, to = s.get("t_in"), s.get("t_out")
        dur = s.get("duration")
        if ti is None or to is None or dur is None:
            err(f"{tag} 缺 t_in/t_out/duration")
            continue
        ti, to, dur = float(ti), float(to), float(dur)

        if abs((to - ti) - dur) > 0.01:
            err(f"{tag} duration({dur}) ≠ t_out-t_in({to-ti:.2f})")
        if idx == 0 and abs(ti) > 0.01:
            err(f"{tag} 首镜 t_in 应为 0，实为 {ti}")
        if prev_out is not None and abs(ti - prev_out) > 0.01:
            err(f"{tag} t_in({ti}) 与上一镜 t_out({prev_out}) 不连续")
        prev_out = to

        if s.get("beat") not in VALID_BEATS:
            warn(f"{tag} beat='{s.get('beat')}' 不在标准集 {sorted(VALID_BEATS)}")

        ds = s.get("duration_source")
        if ds not in VALID_TL_SRC:
            warn(f"{tag} duration_source='{ds}' 非法")
        if pre_delivery and ds == "estimated":
            err(f"{tag} duration_source 仍为 estimated —— 交付前必须用 TTS 实测时长回写（防声画错位）")

        if not (s.get("script") or "").strip():
            warn(f"{tag} script 为空（纯画面镜请确认是刻意留白）")

        v = s.get("visual") or {}
        if not isinstance(v, dict):
            err(f"{tag} visual 必须是对象而不是 {type(v).__name__} —— 见 references/07-storyboard-dsl.md，"
                f"画面描述放 visual.content，不要把 visual 写成一句话")
            continue
        if v.get("shot_size") not in VALID_SIZES:
            warn(f"{tag} shot_size='{v.get('shot_size')}' 不在8级景别内")

        cam = (v.get("camera") or "").strip()
        if not cam:
            warn(f"{tag} 未指定 camera（不确定就写「固定镜头」）")
        else:
            # 一镜一运镜
            moves = ["推镜", "拉镜", "摇镜", "横移", "跟拍", "环绕", "升降", "甩镜"]
            hit = [m for m in moves if m in cam]
            if len(hit) > 1:
                err(f"{tag} 复合运镜 {hit} —— 违反「一镜一运镜」，AI模型几乎必崩，请拆成两镜")
            # 运镜时长不得超过镜头时长
            import re as _re
            m = _re.search(r'(\d+(?:\.\d+)?)\s*秒', cam) or _re.search(r'(\d+(?:\.\d+)?)\s*s\b', cam)
            if m and float(m.group(1)) > dur + 0.01:
                err(f"{tag} 运镜时长 {m.group(1)}s > 镜头时长 {dur}s")

        sref = v.get("scene_ref")
        if sref and scene_ids and sref not in scene_ids:
            err(f"{tag} scene_ref='{sref}' 不存在于 anchors.scenes")

        prompt = v.get("prompt") or ""
        for cid in (v.get("characters_in_frame") or []):
            if cid not in char_ids:
                err(f"{tag} 角色 '{cid}' 未在 anchors.characters 中定义（凭空出现）")
                continue
            a = (char_ids[cid].get("anchor") or "").strip()
            if a and prompt and a not in prompt:
                err(f"{tag} prompt 未逐字包含角色 {cid} 的锚点原句 —— 跨镜必变脸")
        if prompt and negative and negative not in prompt:
            warn(f"{tag} prompt 未追加全局负面约束")

        if not (s.get("subtitle") or {}).get("text") and (s.get("script") or "").strip():
            warn(f"{tag} 有口播但无字幕文本")

    # ---------- 全片节奏 ----------
    asl = total / len(shots)
    info(f"镜头数 {len(shots)}｜总时长 {total}s｜平均镜头长度 ASL {asl:.2f}s")
    if asl > 6:
        warn(f"ASL {asl:.2f}s 偏长，短视频建议 2–4s，划走风险高")
    if asl < 1.2:
        warn(f"ASL {asl:.2f}s 过碎，观众来不及看清")

    long_static = [s.get("id") for s in shots
                   if float(s.get("duration", 0)) > 5
                   and not (s.get("visual") or {}).get("camera", "").replace("固定镜头", "").strip()]
    if long_static:
        warn(f"镜 {long_static} 时长>5s 且无运镜 —— 确认画面有持续变化，否则观众划走")

    beats = [s.get("beat") for s in shots]
    if "climax" not in beats:
        warn("全片无 climax beat —— 情绪曲线是平线，必然平淡")
    if beats[-1] not in ("payoff", "cta"):
        warn(f"末镜 beat='{beats[-1]}'，建议 payoff 或 cta，避免硬断")

    # 景别单一
    sizes = {(s.get("visual") or {}).get("shot_size") for s in shots}
    sizes.discard(None)
    if len(sizes) <= 1:
        warn(f"全片仅用 {sizes} 一种景别 —— 视觉疲劳，必须有变化")


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__ or "分镜校验器 — Agent 导演引擎 幕三自检；--pre-delivery 强制 duration_source == tts_measured")
    parser.add_argument("path", help="storyboard.json 路径")
    parser.add_argument("--strict", action="store_true", help="WARN 也视为失败")
    parser.add_argument("--pre-delivery", action="store_true", help="交付前模式：强制 duration_source == tts_measured")
    args = parser.parse_args()
    path, strict, pre = args.path, args.strict, args.pre_delivery

    if not os.path.exists(path):
        print(f"[FATAL] 文件不存在: {path}"); sys.exit(3)
    try:
        with open(path, 'r', encoding='utf-8') as f:
            sb = json.load(f)
    except Exception as ex:
        print(f"[FATAL] JSON 解析失败: {ex}"); sys.exit(3)

    validate(sb, pre_delivery=pre)

    print("=" * 62)
    print(f"分镜校验 — {os.path.basename(path)}" + ("  [交付前模式]" if pre else ""))
    print("=" * 62)
    for m in I: print(f"  [INFO]  {m}")
    for m in W: print(f"  [WARN]  {m}")
    for m in E: print(f"  [ERROR] {m}")
    print("-" * 62)
    print(f"  ERROR {len(E)} ｜ WARN {len(W)}")
    if E:
        print("  ❌ 不通过 —— 禁止进入幕四 SHOOT，先修 ERROR")
        sys.exit(1)
    if W and strict:
        print("  ❌ strict 模式下 WARN 视为失败")
        sys.exit(2)
    print("  ✅ 通过" + ("（有 WARN，建议处理）" if W else ""))
    sys.exit(0)


if __name__ == '__main__':
    main()
