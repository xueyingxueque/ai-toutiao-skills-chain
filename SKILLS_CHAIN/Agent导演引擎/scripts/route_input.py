#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
输入形态探测器 — Agent 导演引擎 幕一

用法:
    python route_input.py <路径或文本> [<路径2> ...]
    python route_input.py --text "一句话灵感"
    python route_input.py <LOCAL_D>/src/article.md <LOCAL_D>/src/voice.mp3

输出: intake 骨架 JSON（stdout），含 input_type / timeline_source / 解构建议
"""
import sys, os, json, re, subprocess, shutil

AUDIO_EXT = {'.mp3', '.wav', '.m4a', '.flac', '.aac', '.ogg', '.wma'}
VIDEO_EXT = {'.mp4', '.mov', '.mkv', '.avi', '.webm', '.flv', '.m4v'}
IMAGE_EXT = {'.png', '.jpg', '.jpeg', '.webp', '.bmp', '.gif'}
SUB_EXT = {'.srt', '.vtt', '.ass', '.ssa'}
DATA_EXT = {'.csv', '.xlsx', '.xls', '.tsv'}
TEXT_EXT = {'.md', '.txt', '.markdown', '.rst', '.docx'}

# 每种形态的解构规程摘要（与 references/02-input-router.md 对应）
PLAYBOOK = {
    "audio":    ("ASR转写取真实时间戳 → 按语义合并为2-5s镜头单元 → 直接生成时间轴", "asr_measured"),
    "video":    ("抽关键帧+场景切分+ASR → 逆向拆解结构 或 输出clip_segments交S-T-10混剪", "asr_measured"),
    "subtitle": ("已有时间轴，每条字幕映射为一镜（相邻短句可合并）", "srt_given"),
    "images":   ("逐图打标 → 找叙事线排序 → 每图配文 → S-T-08/S-T-07 + KenBurns", "estimated"),
    "data":     ("找结论 → 挑3个冲击性数字 → 配对比参照物 → 强制S-T-05代码渲染", "estimated"),
    "url":      ("先抓取正文，再按 article/长文 重新判定", "estimated"),
    "novel":    ("情节点抽取 → 画曲线取高潮段 → 角色/场景描写直接转锚点卡", "estimated"),
    "article":  ("提炼论点链 → 判断论点关系 → 砍≥70% → 改写口语 → 估时长", "estimated"),
    "vo_script":("按标点切句 → 合并<8字/拆分>30字 → 逐句标语气 → 逐句配画面点", "estimated"),
    "outline":  ("每项一场 → 补过渡镜 → 补钩子 → 补落点", "estimated"),
    "spark":    ("反向扩写四问(受众/情绪/画面/冲突) → 扩成200-400字骨架 → 走article流程", "estimated"),
}

CHANNEL_HINT = {
    "audio": "按内容判断；有真人声优先 S-T-12 / S-T-07",
    "video": "二创走 S-T-10；复刻走对应内容类型通道",
    "subtitle": "S-T-08（白板手绘原生支持SRT）或 S-T-07",
    "images": "S-T-08 或 S-T-07 + KenBurns",
    "data": "S-T-05（Remotion，生图会画错数字）",
    "novel": "S-T-02 → S-T-01（图生视频）；预算允许可 S-T-09",
    "article": "S-T-07（知识类首选）",
    "vo_script": "S-T-07 / S-T-12",
    "outline": "S-T-07",
    "spark": "S-T-07（先确认扩写方向再定）",
    "url": "抓取后重判",
}

ORAL_MARKERS = ['你', '咱们', '其实', '对吧', '是不是', '记住', '注意', '来', '好',
                '那么', '这样', '知道吗', '告诉你', '不信', '我跟你说']
OUTLINE_PAT = re.compile(r'^\s*(?:[一二三四五六七八九十]+[、.]|\d+[、.)]|[-*+]\s|#{1,6}\s)', re.M)


def probe_duration(path):
    """有 ffprobe 就取真实时长"""
    if not shutil.which('ffprobe'):
        return None
    try:
        out = subprocess.run(
            ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
             '-of', 'default=nw=1:nk=1', path],
            capture_output=True, text=True, timeout=30)
        return round(float(out.stdout.strip()), 2)
    except Exception:
        return None


def classify_text(text):
    n = len(text.strip())
    if n < 50:
        return "spark"
    outline_hits = len(OUTLINE_PAT.findall(text))
    lines = [l for l in text.splitlines() if l.strip()]
    if lines and outline_hits >= max(3, len(lines) * 0.4):
        return "outline"
    if n > 3000:
        # 小说特征：引号对话密集 或 章节标记
        if text.count('"') + text.count('“') > 20 or re.search(r'第[一二三四五六七八九十百\d]+章', text):
            return "novel"
        return "article" if n <= 8000 else "novel"
    # 口播稿特征：短句 + 口语标记密度
    sents = re.split(r'[。！？!?\n]', text)
    sents = [s for s in sents if s.strip()]
    if sents:
        avg_len = sum(len(s) for s in sents) / len(sents)
        oral = sum(text.count(m) for m in ORAL_MARKERS)
        if avg_len < 22 and oral / max(n, 1) > 0.012:
            return "vo_script"
    if n >= 300:
        return "article"
    return "vo_script"


def classify_path(p):
    ext = os.path.splitext(p)[1].lower()
    if ext in AUDIO_EXT: return "audio"
    if ext in VIDEO_EXT: return "video"
    if ext in IMAGE_EXT: return "images"
    if ext in SUB_EXT:   return "subtitle"
    if ext in DATA_EXT:  return "data"
    if ext in TEXT_EXT:
        try:
            with open(p, 'r', encoding='utf-8', errors='ignore') as f:
                return classify_text(f.read())
        except Exception:
            return "article"
    return "article"


# 时间轴可靠度：数字越大越优先作为骨架
TIMELINE_RANK = {"asr_measured": 3, "srt_given": 2, "estimated": 1, "none": 0}


def main():
    args = sys.argv[1:]
    if not args or args[0] in ('-h', '--help'):
        print(__doc__)
        sys.exit(0)

    items = []
    if args[0] == '--text':
        raw = ' '.join(args[1:])
        items.append({"ref": "<inline-text>", "type": classify_text(raw),
                      "chars": len(raw), "duration": None})
    else:
        img_group = []
        for a in args:
            if a.startswith('http://') or a.startswith('https://'):
                items.append({"ref": a, "type": "url", "chars": None, "duration": None})
                continue
            if not os.path.exists(a):
                items.append({"ref": a, "type": classify_text(a), "chars": len(a),
                              "duration": None, "note": "路径不存在，按纯文本处理"})
                continue
            t = classify_path(a)
            if t == "images":
                img_group.append(a)
                continue
            entry = {"ref": a, "type": t, "chars": None, "duration": None}
            if t in ("audio", "video"):
                entry["duration"] = probe_duration(a)
            elif t not in ("data",):
                try:
                    entry["chars"] = os.path.getsize(a)
                except Exception:
                    pass
            items.append(entry)
        if img_group:
            items.append({"ref": img_group, "type": "images",
                          "count": len(img_group), "duration": None})

    # 选骨架：时间轴可靠度最高者
    def rank(it):
        return TIMELINE_RANK.get(PLAYBOOK.get(it["type"], ("", "none"))[1], 0)
    primary = max(items, key=rank)
    ptype = primary["type"]
    playbook, tl = PLAYBOOK.get(ptype, ("按 article 流程处理", "estimated"))

    out = {
        "input_type": ptype,
        "raw_refs": [it["ref"] for it in items],
        "detected": items,
        "is_mixed": len(items) > 1,
        "skeleton_from": primary["ref"] if len(items) > 1 else None,
        "timeline_source": tl,
        "playbook": playbook,
        "channel_hint": CHANNEL_HINT.get(ptype, "S-T-07"),
        "known_duration_sec": primary.get("duration"),
        "constraints": {"platform": "douyin", "aspect": "9:16",
                        "duration": primary.get("duration") or 60,
                        "budget": "free", "language": "zh", "subtitle": True},
        "next_actions": [
            "① 按 playbook 解构素材，填充 core_content",
            "② 跑意图穿透 L0-L4，填充 penetration",
            "③ 读 memory/failure-modes.jsonl + pattern-library.json，填充 memory_hits",
            "④ 产出完整 intake.json，进入幕二 PLAN"
        ]
    }
    if len(items) > 1:
        out["mix_rule"] = "以时间轴最可靠者为骨架，其余作素材挂载"
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
