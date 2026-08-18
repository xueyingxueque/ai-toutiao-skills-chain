#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
剧组点名器 — Agent 导演引擎 岗位完整性自检

与 storyboard_validate.py 的分工：
    storyboard_validate.py  技术校验（结构合法/时间轴/锚点子串）—— "写得对不对"
    crew_check.py           岗位点名（16 个岗位各自的产出物到位没）—— "谁的活没干"

用法:
    python crew_check.py <storyboard.json> [--tier minimal|standard|full] [--pre-delivery]

    --tier          剧组配置档，默认 standard
                    minimal  = 极简5岗（编剧/导演/摄像/剪辑/演员）
                    standard = 标准10岗（+分镜/灯光/音效/字幕/一致性总监）
                    full     = 完整16岗
    --pre-delivery  交付前模式，录音师岗强制要求 tts_measured

退出码: 0=全员在岗 1=有致命缺岗(🔴) 2=有非致命缺岗 3=文件问题

岗位定义见 references/13-crew-roles.md
"""
import sys, json, os, re, argparse, unicodedata

# ---------- 严重度 ----------
FATAL, MAJOR, MINOR, OPT = "fatal", "major", "minor", "optional"
SEV_ICON = {FATAL: "🔴", MAJOR: "🟠", MINOR: "🟡", OPT: "🟢"}

# ---------- 三档配置 ----------
TIERS = {
    "minimal":  ["01", "02", "04", "08", "10"],
    "standard": ["01", "02", "03", "04", "05", "08", "10", "12", "13", "15"],
    "full":     ["01", "02", "03", "04", "05", "06", "07", "08", "09",
                 "10", "11", "12", "13", "14", "15", "16"],
}

STAGE = {  # 岗位号 -> 分组
    **{k: "前期" for k in ["01", "02", "03", "04", "05", "06", "07", "08", "09"]},
    **{k: "后期" for k in ["10", "11", "12", "13", "14"]},
    **{k: "AI增补" for k in ["15", "16"]},
}

COLOR_WORDS = ["色", "调", "暖", "冷", "饱和", "胶片", "黑白", "青", "橙", "灰", "高对比", "低对比"]
KEY_BEATS = {"hook", "climax", "cta"}
# 复合运镜：一镜只给一个运镜（铁律来自 08-shot-language.md）
MULTI_CAM = re.compile(r"(推|拉|摇|移|跟|升降|环绕|甩)[^，,。;；]{0,6}(后|再|然后|接着|同时|并)")


def feat_count(anchor: str) -> int:
    """角色锚点特征数：按中英文分隔符切分后的非空片段"""
    if not anchor:
        return 0
    return len([p for p in re.split(r"[，,、;；]", anchor) if p.strip()])


def pad(s: str, width: int) -> str:
    """按终端显示宽度补齐（中文/全角占2列），避免点名表错行"""
    w = sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in s)
    return s + " " * max(0, width - w)


class Roll:
    """点名结果收集器"""

    def __init__(self):
        self.rows = []   # (岗位号, 名称, 状态, 严重度, 说明)

    def ok(self, no, name, msg):
        self.rows.append((no, name, "ok", None, msg))

    def miss(self, no, name, sev, msg):
        self.rows.append((no, name, "miss", sev, msg))

    def skip(self, no, name, msg):
        self.rows.append((no, name, "skip", None, msg))


def check(sb, tier, pre_delivery):
    meta = sb.get("meta", {}) or {}
    anchors = sb.get("anchors", {}) or {}
    shots = sb.get("shots", []) or []
    chars = anchors.get("characters", []) or []
    scenes = anchors.get("scenes", []) or []
    style = anchors.get("style", {}) or {}
    audio_a = anchors.get("audio", {}) or {}
    n = len(shots)
    active = set(TIERS[tier])
    r = Roll()

    def hat(no, name, sev, fn):
        """戴上一顶帽子；不在本档则标记跳过"""
        if no not in active:
            r.skip(no, name, f"{tier}档跳过")
            return
        try:
            problem = fn()
        except Exception as e:                      # 结构异常不许让点名整体崩
            r.miss(no, name, sev, f"检查异常：{e}")
            return
        if problem:
            r.miss(no, name, sev, problem)
        else:
            r.ok(no, name, "在岗")

    # ---------------- 前期 ----------------

    def _screenwriter():
        bad = []
        if not meta.get("logline"):
            bad.append("meta.logline 缺失（没有一句话主题）")
        elif len(str(meta["logline"])) > 25:
            bad.append(f"logline {len(str(meta['logline']))}字，超20字上限")
        empty = [s.get("id") for s in shots
                 if not (s.get("script") or (s.get("visual") or {}).get("content"))]
        if empty:
            bad.append(f"{len(empty)}镜既无台词也无画面事件 {empty[:5]}")
        beats = [s.get("beat") for s in shots]
        if "hook" not in beats:
            bad.append("无 hook 镜（黄金三秒无着落）")
        return " · ".join(bad)

    def _director():
        bad = []
        if not meta.get("tone"):
            bad.append("meta.tone 缺失（调性未定）")
        if not meta.get("render_channel"):
            bad.append("meta.render_channel 未选（通道没定）")
        if not meta.get("platform"):
            bad.append("meta.platform 未定（不知道给谁看）")
        if not meta.get("fallback_chain"):
            bad.append("fallback_chain 为空（违反 R5 降级不失败）")
        return " · ".join(bad)

    def _storyboarder():
        bad = []
        miss = [s.get("id") for s in shots if not (s.get("visual") or {}).get("shot_size")]
        if miss:
            bad.append(f"{len(miss)}镜无景别 {miss[:5]}")
        sizes = {(s.get("visual") or {}).get("shot_size") for s in shots}
        sizes.discard(None)
        if n >= 3 and len(sizes) < 2:
            bad.append(f"全片仅 {sizes or '无'} 一种景别，视觉疲劳")
        nocomp = [s.get("id") for s in shots if not (s.get("visual") or {}).get("content")]
        if nocomp:
            bad.append(f"{len(nocomp)}镜无画面内容描述")
        return " · ".join(bad)

    def _dp():
        bad = []
        nop = [s.get("id") for s in shots if not (s.get("visual") or {}).get("prompt")]
        if nop:
            bad.append(f"{len(nop)}镜无最终提示词 {nop[:5]}")
        nocam = [s.get("id") for s in shots if not (s.get("visual") or {}).get("camera")]
        if nocam:
            bad.append(f"{len(nocam)}镜无运镜")
        multi = [s.get("id") for s in shots
                 if MULTI_CAM.search(str((s.get("visual") or {}).get("camera") or ""))]
        if multi:
            bad.append(f"{len(multi)}镜复合运镜（一镜只给一个）{multi[:5]}")
        return " · ".join(bad)

    def _gaffer():
        lt = anchors.get("lighting") or {}
        if not lt.get("anchor"):
            return "anchors.lighting.anchor 缺失 → 画面会平、AI味重"
        return ""

    def _sound_rec():
        bad = []
        spk = [s.get("id") for s in shots
               if s.get("script") and not (s.get("voice") or {}).get("speaker")]
        if spk:
            bad.append(f"{len(spk)}镜有台词但未指定说话人")
        if pre_delivery:
            notm = [s.get("id") for s in shots if s.get("duration_source") != "tts_measured"]
            if notm:
                bad.append(f"{len(notm)}镜时长非TTS实测 → 必然声画错位 {notm[:5]}")
            nomd = [s.get("id") for s in shots
                    if s.get("script") and not (s.get("voice") or {}).get("measured_duration")]
            if nomd:
                bad.append(f"{len(nomd)}镜未回写 measured_duration")
        return " · ".join(bad)

    def _script_sup():
        # 场记：本项目是否已在片场日志留痕
        log = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "..", "memory", "production-log.jsonl")
        title = meta.get("title") or ""
        if not os.path.exists(log) or os.path.getsize(log) == 0:
            return "production-log.jsonl 为空 → 收工后必须 evolve.py log（R8）"
        if title:
            try:
                with open(log, encoding="utf-8") as f:
                    if title not in f.read():
                        return f"日志中无「{title}」记录 → 收工后补 evolve.py log"
            except Exception:
                pass
        return ""

    def _actor():
        bad = []
        noem = [s.get("id") for s in shots
                if s.get("script") and not (s.get("voice") or {}).get("emotion")]
        if noem:
            bad.append(f"{len(noem)}镜无情绪标注 → 配音会像机器念稿")
        noarc = [c.get("id") for c in chars if not c.get("arc")]
        if noarc and chars:
            bad.append(f"角色 {noarc} 无情绪弧线(arc)")
        return " · ".join(bad)

    def _art():
        bad = []
        if not chars:
            bad.append("anchors.characters 为空")
        for c in chars:
            fc = feat_count(c.get("anchor", ""))
            if fc < 5:
                bad.append(f"角色{c.get('id')} 锚点仅{fc}个特征(需≥5) → 会跑脸")
        if not scenes:
            bad.append("anchors.scenes 为空（场景无锚点）")
        else:
            nocont = [s.get("id") for s in scenes if not s.get("continuity")]
            if nocont:
                bad.append(f"场景{nocont} 无 continuity 元素（道具无延续）")
        return " · ".join(bad)

    # ---------------- 后期 ----------------

    def _editor():
        bad = []
        if not shots:
            return "无镜头"
        first = shots[0]
        if float(first.get("duration", 99)) > 3.0:
            bad.append(f"首镜 {first.get('duration')}s >3s → 黄金三秒失守")
        t = 0.0
        for s in shots:
            if abs(float(s.get("t_in", -1)) - t) > 0.01:
                bad.append(f"镜{s.get('id')} 时间轴断裂(t_in应={t:.2f})")
                break
            t = float(s.get("t_out", t))
        notr = [s.get("id") for s in shots[1:] if not s.get("transition")]
        if notr:
            bad.append(f"{len(notr)}镜无转场标注")
        if n:
            asl = sum(float(s.get("duration", 0)) for s in shots) / n
            plat = meta.get("platform", "")
            if plat in ("douyin", "kuaishou", "xhs") and asl > 4.5:
                bad.append(f"平均镜长 {asl:.1f}s 偏长（{plat}建议≤4.5s）")
        return " · ".join(bad)

    def _colorist():
        a = str(style.get("anchor") or "")
        if not a:
            return "anchors.style.anchor 缺失 → 全片无统一色调"
        if not any(w in a for w in COLOR_WORDS):
            return f"style.anchor 无色调关键词 → 段落间会跳色（当前：{a[:24]}）"
        return ""

    def _sound_design():
        bad = []
        bgm = audio_a.get("bgm") or {}
        if not bgm.get("mood"):
            bad.append("anchors.audio.bgm 未定（无BGM情绪/BPM）")
        if not (audio_a.get("mix") or {}):
            bad.append("三轨混音配比 mix 未设 → 人声可能被BGM盖住")
        keym = [s.get("id") for s in shots
                if s.get("beat") in KEY_BEATS and not (s.get("audio") or {}).get("bgm_cue")]
        if keym:
            bad.append(f"关键镜{keym} 无 bgm_cue → 情绪推不上去")
        return " · ".join(bad)

    def _subtitler():
        nos = [s.get("id") for s in shots
               if s.get("script") and not (s.get("subtitle") or {}).get("text")]
        if nos:
            return f"{len(nos)}镜无字幕 → 无声播放场景全流失 {nos[:5]}"
        return ""

    def _vfx():
        need = [s.get("id") for s in shots if (s.get("visual") or {}).get("physics")]
        if not need:
            return ""   # 不需要特效是正常的
        return ""

    # ---------------- AI 增补 ----------------

    def _continuity():
        bad = []
        amap = {c.get("id"): c.get("anchor", "") for c in chars}
        neg = str(style.get("negative") or "")
        if not neg:
            bad.append("style.negative 缺失 → 六指/畸变无防线")
        broken, noneg = [], []
        for s in shots:
            v = s.get("visual") or {}
            p = str(v.get("prompt") or "")
            if not p:
                continue
            for cid in (v.get("characters_in_frame") or []):
                a = amap.get(cid)
                if a and a not in p:
                    broken.append(s.get("id"))
                    break
            if neg and not p.rstrip().endswith(neg.rstrip()):
                noneg.append(s.get("id"))
        if broken:
            bad.append(f"{len(broken)}镜 prompt 未含角色锚点原句 → 会跑脸 {broken[:5]}")
        if noneg:
            bad.append(f"{len(noneg)}镜 prompt 未以负面约束结尾 {noneg[:5]}")
        return " · ".join(bad)

    def _prompt_eng():
        bad = []
        amap = {c.get("id"): c.get("anchor", "") for c in chars}
        smap = {s.get("id"): s.get("anchor", "") for s in scenes}
        wrong = []
        for s in shots:
            v = s.get("visual") or {}
            p = str(v.get("prompt") or "")
            if not p:
                continue
            cin = v.get("characters_in_frame") or []
            ca = amap.get(cin[0]) if cin else None
            sa = smap.get(v.get("scene_ref"))
            # 拼接顺序：角色锚点 → 场景锚点 → …（角色必须在场景之前）
            if ca and sa and ca in p and sa in p and p.index(ca) > p.index(sa):
                wrong.append(s.get("id"))
        if wrong:
            bad.append(f"{len(wrong)}镜拼接顺序错（角色锚点应在场景锚点之前）{wrong[:5]}")
        short = [s.get("id") for s in shots
                 if 0 < len(str((s.get("visual") or {}).get("prompt") or "")) < 40]
        if short:
            bad.append(f"{len(short)}镜提示词过短(<40字) → 模型自由发挥不可控")
        return " · ".join(bad)

    # ---------------- 点名 ----------------
    hat("01", "编剧",          FATAL, _screenwriter)
    hat("02", "导演",          FATAL, _director)
    hat("03", "分镜师",        MAJOR, _storyboarder)
    hat("04", "摄像师DP",      MAJOR, _dp)
    hat("05", "灯光师",        MAJOR, _gaffer)
    hat("06", "录音师",        FATAL if pre_delivery else MAJOR, _sound_rec)
    hat("07", "场记",          MINOR, _script_sup)
    hat("08", "演员",          MINOR, _actor)
    hat("09", "美术服化道",    MINOR, _art)
    hat("10", "剪辑师",        MAJOR, _editor)
    hat("11", "调色师",        MINOR, _colorist)
    hat("12", "音效配乐",      MAJOR, _sound_design)
    hat("13", "字幕师",        MINOR, _subtitler)
    hat("14", "特效VFX",       OPT,   _vfx)
    hat("15", "一致性总监",    FATAL, _continuity)
    hat("16", "提示词工程师",  MAJOR, _prompt_eng)
    return r


def main():
    ap = argparse.ArgumentParser(description="剧组点名器：按 16 岗位检查分镜完整性")
    ap.add_argument("storyboard")
    ap.add_argument("--tier", choices=list(TIERS), default="standard")
    ap.add_argument("--pre-delivery", action="store_true", help="交付前模式，录音岗强制TTS实测")
    a = ap.parse_args()

    if not os.path.exists(a.storyboard):
        print(f"[!] 找不到文件: {a.storyboard}")
        return 3
    try:
        with open(a.storyboard, encoding="utf-8") as f:
            sb = json.load(f)
    except Exception as e:
        print(f"[!] JSON 解析失败: {e}")
        return 3

    r = check(sb, a.tier, a.pre_delivery)

    title = (sb.get("meta") or {}).get("title", "未命名")
    print(f"\n{'='*62}")
    print(f" 剧组点名 · {title}   [{a.tier}档"
          f"{' · 交付前' if a.pre_delivery else ''}]")
    print(f"{'='*62}")

    cur = None
    for no, name, st, sev, msg in r.rows:
        stage = STAGE[no]
        if stage != cur:
            print(f"\n【{stage}】")
            cur = stage
        if st == "ok":
            print(f"  ✔ {no} {pad(name, 14)}在岗")
        elif st == "skip":
            print(f"  ○ {no} {pad(name, 14)}{msg}")
        else:
            print(f"  ✗ {no} {pad(name, 14)}{SEV_ICON[sev]} {msg}")

    miss = [x for x in r.rows if x[2] == "miss"]
    fatal = [x for x in miss if x[3] == FATAL]
    print(f"\n{'-'*62}")
    if not miss:
        print(f"✅ 全员在岗（{a.tier}档 {len(TIERS[a.tier])} 岗）")
        return 0
    print(f"缺岗 {len(miss)} 个" + (f"，其中致命 {len(fatal)} 个 🔴" if fatal else ""))
    if fatal:
        print("\n🔴 致命缺岗必须补齐才能往下走：")
        for no, name, _, _, msg in fatal:
            print(f"   {no} {name} → {msg}")
        print("\n   三条红线：主题 · 一致性 · 声画同步。缺一即废，别自欺欺人。")
        return 1
    print("   非致命缺岗可带病上路，但请在片场日志里写明为什么省。")
    return 2


if __name__ == "__main__":
    sys.exit(main())
