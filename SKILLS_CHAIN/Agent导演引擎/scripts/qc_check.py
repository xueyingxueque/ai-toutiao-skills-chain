#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
四层质检器 — Agent 导演引擎 幕五 CUT

用法:
    python qc_check.py <video.mp4> [--sb storyboard.json] [--platform douyin]
                       [--frames out_dir] [--report qc-report.json] [--strict]

四层:
    L1 技术层   ffprobe/ffmpeg 自动检：分辨率·画幅·时长·帧率·音轨·响度·黑场·静音
    L2 一致性层  抽帧生成目检清单（角色/场景/风格锚点逐镜比对，需人眼过）
    L3 叙事层   读 storyboard 校验：黄金3秒·情绪曲线·高潮·落点·CTA
    L4 平台层   画幅/时长/码率/字幕安全区，按平台规则校验

退出码: 0=通过 1=有ERROR 2=--strict下有WARN 3=文件/依赖问题
"""
import sys, os, json, subprocess, shutil, argparse, datetime

# ---------- 平台规则表 ----------
PLATFORM_RULES = {
    "douyin":    {"aspect": "9:16", "dur": (5, 300),  "min_h": 1080, "safe_top": 0.12, "safe_bottom": 0.18},
    "xiaohongshu": {"aspect": "9:16", "dur": (5, 300), "min_h": 1080, "safe_top": 0.10, "safe_bottom": 0.20},
    "shipinhao": {"aspect": "9:16", "dur": (5, 1800), "min_h": 1080, "safe_top": 0.10, "safe_bottom": 0.16},
    "bilibili":  {"aspect": "16:9", "dur": (10, 7200), "min_h": 1080, "safe_top": 0.06, "safe_bottom": 0.10},
    "youtube":   {"aspect": "16:9", "dur": (10, 43200), "min_h": 1080, "safe_top": 0.06, "safe_bottom": 0.10},
    "shorts":    {"aspect": "9:16", "dur": (5, 180),  "min_h": 1080, "safe_top": 0.12, "safe_bottom": 0.18},
    "wechat_ch": {"aspect": "9:16", "dur": (5, 1800), "min_h": 1080, "safe_top": 0.10, "safe_bottom": 0.16},
    "generic":   {"aspect": None,   "dur": (1, 99999), "min_h": 720,  "safe_top": 0.08, "safe_bottom": 0.12},
}

E, W, I, MANUAL = [], [], [], []


def err(layer, m):  E.append(f"[{layer}] {m}")
def warn(layer, m): W.append(f"[{layer}] {m}")
def info(layer, m): I.append(f"[{layer}] {m}")
def manual(layer, m): MANUAL.append(f"[{layer}] {m}")


def have(binname):
    return shutil.which(binname) is not None


def run(cmd, timeout=180):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True,
                           encoding="utf-8", errors="ignore", timeout=timeout)
        return p.returncode, p.stdout or "", p.stderr or ""
    except Exception as e:
        return -1, "", str(e)


def gcd(a, b):
    while b:
        a, b = b, a % b
    return a


def aspect_str(w, h):
    if not w or not h:
        return "?"
    g = gcd(w, h) or 1
    return f"{w//g}:{h//g}"


# ---------- L1 技术层 ----------
def layer1(video, probe_cache):
    if not have("ffprobe"):
        err("L1", "找不到 ffprobe，技术层无法自动检 —— 装 ffmpeg 或人工核对")
        return {}
    rc, out, _ = run(["ffprobe", "-v", "quiet", "-print_format", "json",
                      "-show_format", "-show_streams", video])
    if rc != 0:
        err("L1", f"ffprobe 读不动这个文件：{video}")
        return {}
    data = json.loads(out or "{}")
    vs = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    as_ = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    fmt = data.get("format", {})

    tech = {
        "duration": round(float(fmt.get("duration", 0) or 0), 2),
        "size_mb": round(int(fmt.get("size", 0) or 0) / 1048576, 2),
        "bitrate_kbps": round(int(fmt.get("bit_rate", 0) or 0) / 1000),
        "has_audio": as_ is not None,
    }
    if vs:
        w, h = int(vs.get("width", 0)), int(vs.get("height", 0))
        fr = vs.get("r_frame_rate", "0/1")
        try:
            n, d = fr.split("/")
            fps = round(float(n) / float(d), 2) if float(d) else 0
        except Exception:
            fps = 0
        tech.update({"width": w, "height": h, "aspect": aspect_str(w, h),
                     "fps": fps, "vcodec": vs.get("codec_name")})
        if h < 720:
            err("L1", f"分辨率过低 {w}x{h}，竖屏最低 1080x1920、横屏最低 1920x1080")
        if fps < 23:
            warn("L1", f"帧率 {fps}fps 偏低，可能卡顿感明显（建议 ≥24）")
        info("L1", f"画面 {w}x{h} @{fps}fps，画幅 {tech['aspect']}，编码 {vs.get('codec_name')}")
    else:
        err("L1", "没有视频轨")

    if as_:
        tech["acodec"] = as_.get("codec_name")
        tech["sample_rate"] = as_.get("sample_rate")
        info("L1", f"音轨 {as_.get('codec_name')} @{as_.get('sample_rate')}Hz")
    else:
        err("L1", "没有音轨 —— 无声视频基本等于废片，检查 TTS/BGM 是否合成失败")

    if tech["duration"] < 1:
        err("L1", f"时长仅 {tech['duration']}s，渲染大概率截断了")
    info("L1", f"时长 {tech['duration']}s，体积 {tech['size_mb']}MB，码率 {tech['bitrate_kbps']}kbps")

    # 响度 / 黑场 / 静音 —— 需要 ffmpeg
    if have("ffmpeg"):
        rc, _, se = run(["ffmpeg", "-hide_banner", "-nostats", "-i", video,
                         "-af", "ebur128=peak=true", "-f", "null", "-"], timeout=300)
        lufs = None
        for line in se.splitlines():
            if "I:" in line and "LUFS" in line:
                try:
                    lufs = float(line.split("I:")[1].split("LUFS")[0].strip())
                except Exception:
                    pass
        if lufs is not None:
            tech["lufs"] = lufs
            if lufs > -12:
                warn("L1", f"整体响度 {lufs} LUFS 偏高，容易爆音（短视频平台目标 -14±1）")
            elif lufs < -20:
                warn("L1", f"整体响度 {lufs} LUFS 偏低，手机外放听不清（目标 -14±1）")
            else:
                info("L1", f"响度 {lufs} LUFS，在合理区间")

        rc, _, se = run(["ffmpeg", "-hide_banner", "-nostats", "-i", video,
                         "-vf", "blackdetect=d=0.5:pix_th=0.10", "-f", "null", "-"], timeout=300)
        blacks = [l for l in se.splitlines() if "black_start" in l]
        if blacks:
            tech["black_segments"] = len(blacks)
            warn("L1", f"检出 {len(blacks)} 段 ≥0.5s 黑场：{blacks[0].strip()[:90]}")

        rc, _, se = run(["ffmpeg", "-hide_banner", "-nostats", "-i", video,
                         "-af", "silencedetect=n=-45dB:d=1.5", "-f", "null", "-"], timeout=300)
        sils = [l for l in se.splitlines() if "silence_start" in l]
        if sils:
            tech["silence_segments"] = len(sils)
            warn("L1", f"检出 {len(sils)} 段 ≥1.5s 静音，确认是留白还是漏配音")
    else:
        warn("L1", "没有 ffmpeg，跳过响度/黑场/静音检测")

    probe_cache.update(tech)
    return tech


# ---------- L2 一致性层（抽帧 + 目检清单）----------
def layer2(video, sb, frames_dir):
    if not sb:
        warn("L2", "没给 storyboard.json，一致性层只能靠肉眼全片过一遍")
        manual("L2", "全片目检：主角形象/场景/色调是否前后一致")
        return []
    shots = sb.get("shots", [])
    anchors = sb.get("anchors", {})
    if not shots:
        warn("L2", "storyboard 里没有 shots")
        return []

    picks = []
    if frames_dir and have("ffmpeg"):
        os.makedirs(frames_dir, exist_ok=True)
        for s in shots:
            t_in = float(s.get("t_in", 0))
            dur = float(s.get("duration", 0))
            mid = t_in + dur / 2
            fp = os.path.join(frames_dir, f"shot_{str(s.get('id','x')).zfill(2)}_{mid:.1f}s.jpg")
            rc, _, _ = run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                            "-ss", f"{mid:.2f}", "-i", video, "-frames:v", "1",
                            "-q:v", "3", fp], timeout=60)
            if rc == 0 and os.path.exists(fp):
                picks.append(fp)
        if picks:
            info("L2", f"已抽 {len(picks)} 张镜头中点帧 → {frames_dir}（拿去九宫格对照）")
        else:
            warn("L2", "抽帧失败，检查 ffmpeg 与视频时长")
    else:
        warn("L2", "未指定 --frames 或缺 ffmpeg，跳过抽帧")

    for c in anchors.get("characters", []):
        manual("L2", f"角色 {c.get('id')} {c.get('name','')}：逐帧核对「{c.get('anchor','')[:60]}…」是否每镜一致")
    for sc in anchors.get("scenes", []):
        manual("L2", f"场景 {sc.get('id')}：核对「{sc.get('anchor','')[:60]}…」空间关系不跳戏")
    st = anchors.get("style", {})
    if st:
        manual("L2", f"风格：全片色调/景深/颗粒是否统一 —— 锚点「{st.get('anchor','')[:60]}…」")
        neg = st.get("negative", "")
        if neg:
            manual("L2", f"负面项排查：{neg}（重点看手指/文字水印/畸变）")
    return picks


# ---------- L3 叙事层 ----------
def layer3(sb, tech):
    if not sb:
        warn("L3", "没给 storyboard.json，叙事层只能人工判断")
        manual("L3", "自问：前3秒抓人吗？高潮在哪？结尾给了什么？")
        return
    shots = sb.get("shots", [])
    if not shots:
        return
    beats = [s.get("beat") for s in shots]
    total_sb = round(sum(float(s.get("duration", 0)) for s in shots), 2)

    first = shots[0]
    if first.get("beat") != "hook":
        err("L3", f"首镜 beat={first.get('beat')} 不是 hook —— 开场没钩子，完播率直接崩")
    if float(first.get("duration", 99)) > 3.0:
        warn("L3", f"首镜 {first.get('duration')}s > 3s，黄金三秒被稀释")

    if "climax" not in beats:
        err("L3", "整条片子没有 climax 镜头 —— 情绪曲线是平的，看完没记忆点")
    if "payoff" not in beats and "cta" not in beats:
        warn("L3", "没有 payoff/cta 落点，观众看完不知道要干嘛")

    if tech.get("duration"):
        drift = abs(tech["duration"] - total_sb)
        if drift > max(1.5, total_sb * 0.05):
            err("L3", f"成片 {tech['duration']}s 与分镜预算 {total_sb}s 偏差 {drift:.1f}s —— 声画对不上或渲染丢镜")
        else:
            info("L3", f"成片时长 {tech['duration']}s 对齐分镜预算 {total_sb}s（偏差 {drift:.1f}s）")

    n = len(shots)
    if tech.get("duration") and n:
        asl = tech["duration"] / n
        info("L3", f"平均镜头长度 ASL={asl:.1f}s（{n} 个镜头）")
        if asl > 6:
            warn("L3", f"ASL {asl:.1f}s 偏慢，短视频建议 2–4s，快节奏 1.5–2.5s")
        if asl < 1.2:
            warn("L3", f"ASL {asl:.1f}s 过快，观众来不及看清画面")

    sizes = [(s.get("visual") or {}).get("shot_size") for s in shots
             if isinstance(s.get("visual"), dict) and (s.get("visual") or {}).get("shot_size")]
    if sizes and len(set(sizes)) == 1:
        warn("L3", f"全片景别都是「{sizes[0]}」—— 视觉单调，插几个特写/远景做呼吸")

    manual("L3", "通读一遍：主题句能不能一句话说清？看完的人会转发吗？")


# ---------- L4 平台层 ----------
def layer4(tech, platform, sb):
    rule = PLATFORM_RULES.get(platform, PLATFORM_RULES["generic"])
    info("L4", f"按「{platform}」规则校验")

    if rule["aspect"] and tech.get("aspect") and tech["aspect"] != rule["aspect"]:
        err("L4", f"画幅 {tech['aspect']} ≠ 平台要求 {rule['aspect']} —— 会被裁或加黑边")
    lo, hi = rule["dur"]
    d = tech.get("duration", 0)
    if d and not (lo <= d <= hi):
        err("L4", f"时长 {d}s 超出 {platform} 建议区间 {lo}–{hi}s")
    if tech.get("height") and tech["height"] < rule["min_h"]:
        warn("L4", f"短边分辨率 {tech['height']} < {rule['min_h']}，平台压制后画质会糊")
    if tech.get("bitrate_kbps") and tech["bitrate_kbps"] < 2000:
        warn("L4", f"码率 {tech['bitrate_kbps']}kbps 偏低，运动画面会有块状")

    manual("L4", f"字幕安全区：顶部 {int(rule['safe_top']*100)}%、底部 {int(rule['safe_bottom']*100)}% 内不要压关键信息（会被UI遮）")
    if sb and sb.get("meta", {}).get("platform") and sb["meta"]["platform"] != platform:
        warn("L4", f"storyboard 标的平台是 {sb['meta']['platform']}，本次按 {platform} 检 —— 确认没搞错渠道")


# ---------- 主流程 ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--sb", help="storyboard.json 路径")
    ap.add_argument("--platform", default=None, help="douyin/xiaohongshu/shipinhao/bilibili/youtube/shorts/wechat_ch/generic")
    ap.add_argument("--frames", help="抽帧输出目录（做一致性目检）")
    ap.add_argument("--report", help="质检报告 JSON 输出路径")
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args()

    if not os.path.exists(a.video):
        print(f"[FATAL] 找不到视频：{a.video}")
        sys.exit(3)

    sb = None
    if a.sb:
        if not os.path.exists(a.sb):
            print(f"[FATAL] 找不到分镜：{a.sb}")
            sys.exit(3)
        with open(a.sb, encoding="utf-8") as f:
            sb = json.load(f)

    platform = a.platform or (sb or {}).get("meta", {}).get("platform") or "douyin"

    tech = {}
    layer1(a.video, tech)
    frames = layer2(a.video, sb, a.frames)
    layer3(sb, tech)
    layer4(tech, platform, sb)

    print("=" * 66)
    print(f"  四层质检 · {os.path.basename(a.video)} · 平台[{platform}]")
    print("=" * 66)
    for m in I:
        print(f"  ·  {m}")
    if W:
        print("-" * 66)
        for m in W:
            print(f"  ⚠  {m}")
    if E:
        print("-" * 66)
        for m in E:
            print(f"  ✗  {m}")
    if MANUAL:
        print("-" * 66)
        print("  【需人眼过的项】")
        for m in MANUAL:
            print(f"  □  {m}")
    print("=" * 66)

    verdict = "REJECT" if E else ("REVIEW" if W else "PASS")
    print(f"  判定：{verdict}   ERROR={len(E)}  WARN={len(W)}  待目检={len(MANUAL)}")
    if verdict == "REJECT":
        print("  → 不许交付。先修 ERROR，修完重跑。失败原因记进 memory/failure-modes.jsonl")
    elif verdict == "REVIEW":
        print("  → 可交付但有瑕疵。逐条看 WARN，能修就修，修不了在交付说明里讲清楚")
    else:
        print("  → 自动项全过。把「待目检」清单过一遍就能出片")
    print("=" * 66)

    if a.report:
        rep = {
            "video": os.path.abspath(a.video),
            "checked_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "platform": platform,
            "verdict": verdict,
            "tech": tech,
            "errors": E, "warnings": W, "info": I, "manual_checks": MANUAL,
            "frames": frames,
        }
        os.makedirs(os.path.dirname(os.path.abspath(a.report)) or ".", exist_ok=True)
        with open(a.report, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
        print(f"  报告已写入 {a.report}")

    if E:
        sys.exit(1)
    if W and a.strict:
        sys.exit(2)
    sys.exit(0)


if __name__ == "__main__":
    main()
