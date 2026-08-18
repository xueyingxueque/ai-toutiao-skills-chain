#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_prompt.py — Qwen-Image 提示词静态检测器（零模型消耗）

用途：在交付提示词前做最后一道兜底自检，找出会导致接口报错或明显质量事故的
      语法/规则问题。纯正则 + 字符串扫描，不调用任何 LLM，无外部依赖。

规则总表见 references/rules.md §6.2。

退出码：
  0  通过（可能含 WARN/INFO 建议）
  1  存在 BLOCK 级问题，必须改完复检

用法：
  python check_prompt.py --prompt "..." --negative "..." --target api --size 1664*928 --steps 50 --cfg 4.0
  python check_prompt.py --template '=== 主体 (subject) ===
  ...（完整结构化模板文本）...' --target api
  python check_prompt.py --file draft.txt            # 结构化模板文本（=== 字段 === 分块）
  python check_prompt.py --file draft.json           # {"prompt","negative","size","steps","cfg","seed","target"}
  python check_prompt.py --stdin --target local      # 模板/正向从 stdin 读
  python check_prompt.py --file draft.json --json    # 机器可读，便于 Agent 自动迭代
"""

import argparse
import json
import re
import sys

# ---------------------------------------------------------------------------
# 等级定义
# ---------------------------------------------------------------------------
LEVEL_BLOCK = "BLOCK"   # 必须改，退出码 1
LEVEL_WARN = "WARN"     # 高概率掉精度，建议改
LEVEL_INFO = "INFO"     # 优化建议，可选

# 目标环境正向上限（字符数）
# api：百炼硬限 800；v3：约 4.5K token（按字符粗估 4500）；local：宽松（不拦）
LENGTH_LIMIT = {"api": 800, "v3": 4500, "local": None}

# 官方推荐分辨率（用于 S003 非推荐值提示）
RECOMMENDED_SIZE = {
    "api": {"2048*2048", "2688*1536", "1536*2688", "2368*1728", "1728*2368"},
    "v3": {"2048*2048", "2688*1536", "1536*2688", "2368*1728", "1728*2368"},
    "local": {"1328*1328", "1664*928", "928*1664", "1472*1104",
              "1104*1472", "1584*1056", "1056*1584"},
}

# 像素总数硬区间（512*512 ~ 2048*2048）
MIN_PIXELS = 512 * 512          # 262144
MAX_PIXELS = 2048 * 2048        # 4194304

CJK_RE = re.compile(r"[\u4e00-\u9fff]")

# ---------------------------------------------------------------------------
# 词表
# ---------------------------------------------------------------------------
# 五要素关键词（位置 / 字体 / 载体 / 空间关系）——用于 Q005 启发式判断
POSITION_WORDS = ["top", "left", "right", "center", "centered", "bottom", "corner",
                  "居中", "顶部", "左侧", "右侧", "底部", "左上", "右上", "左下", "右下",
                  "标题", "页眉", "页脚", "上方", "下方"]
FONT_WORDS = ["font", "serif", "sans", "bold", "italic", "字体", "黑体", "宋体",
              "楷体", "微软雅黑", "字号", "字重", "粗体", "斜体"]
CARRIER_WORDS = ["banner", "poster", "sign", "board", "panel", "label", "badge",
                 "印刷", "载体", "海报", "招牌", "面板", "标签", "背景上", "书上", "屏幕上",
                 "on a", "printed on", "engraved on"]
SPATIAL_WORDS = ["next to", "above", "below", "beside", "near", "旁边", "上方", "下方",
                 "左侧", "右侧", "间隔", "之下", "之上"]

# N001：强否定词（BLOCK）
NEG_STRONG_CN = ["不要", "避免", "禁止", "不含", "不要有", "请勿", "不能有", "不应该", "切勿"]
NEG_STRONG_EN = ["without", "avoid", "exclude", "excluding", "don't", "dont", "never"]
# N002：软否定（WARN）
NEG_SOFT_CN = ["去掉", "移除", "不需", "无须", "没有", "无多余", "别"]
NEG_SOFT_EN = [r"\bno\b", r"\bnot\b"]
# 官方白名单用法（允许保留，不报 N002）
NEG_WHITELIST = ["no staged lighting", "no harsh shadows", "no flash"]

# W001/W002：权重
WEIGHT_IN_PAREN_RE = re.compile(r"\((?:[^()]|\([^()]*\))*?:\s*([\d.]+)\s*\)")

# A001：模糊形容词
VAGUE_WORDS = ["好看", "高级感", "大气", "精美", "唯美", "绝美", "震撼",
               "beautiful", "stunning", "masterpiece", "gorgeous", "aesthetic",
               "pretty", "amazing"]

# A003/A004：皮肤质感与防塑料（写实人像防"AI 油腻味"）
PORTRAIT_HINTS = ["portrait", "close-up", "headshot", "facial", "girl", "woman", "boy", "man",
                  "人像", "特写", "头像", "脸部", "女孩", "女性", "女人", "男人", "男孩", "脸"]
TEXTURE_WORDS = ["skin texture", "pores", "subsurface", "film grain", "毛孔",
                 "皮肤纹理", "肌肤", "颗粒", "textured skin"]
ANTI_PLASTIC_CORE = ["plastic skin", "smooth skin", "oily", "airbrushed", "油光",
                     "塑料皮肤", "塑料感", "油腻", "假光泽"]

# 全角特殊字符（A002）：只拦会破坏解析的 ＄＠（）＊ 等，不含中文正常标点（，。；：！？）
FULLWIDTH_RE = re.compile(r"[\uff04\uff20\uff08\uff09\uff0a]")

# 多视角关键词（V001/V002）
VIEW_WORDS = ["front view", "side view", "back view", "rear view", "3/4 view",
              "three-quarter view", "top view", "perspective view",
              "视角", "正视图", "侧视图", "后视图", "俯视图", "多视角", "多角度"]
CONSISTENCY_WORDS = ["consistent lighting", "same lighting", "unified lighting",
                     "keep consistency", "keep the consistency", "统一光照",
                     "一致的光照", "一致性", "视角一致", "比例一致"]
VIEW_SHORTCUT = ["同上", "如上文", "as above", "same as above", "same as before", "as before"]

# 质量/风格锚定词（I001）
QUALITY_WORDS = ["high quality", "high-resolution", "high quality", "8k", "4k", "uhd",
                 "detailed", "intricate", "sharp", "photorealistic", "cinematic",
                 "画质", "高清", "超清", "细腻", "清晰", "电影感", "摄影感",
                 "publication-ready", "print-sharp", "portrait", "render"]

# 负向核心模板词（L004 过弱判断）
NEG_CORE_CN = ["低分辨率", "低画质", "畸形", "ai感", "扭曲", "模糊"]
NEG_CORE_EN = ["low resolution", "low quality", "deformed", "ai-generated", "distorted", "blurred"]


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------
def count_cjk(text):
    return len(CJK_RE.findall(text or ""))


def ratio_cjk(text):
    n = len(text or "")
    return (count_cjk(text) / n) if n else 0.0


def is_latin_dominant(text):
    """负向以拉丁字母为主（用于 C001 不一致判断）"""
    if not text:
        return False
    latin = len(re.findall(r"[a-zA-Z]", text))
    return latin > count_cjk(text)


def extract_quoted_blocks(text):
    """提取英文双引号包裹的文字块（不含引号本身）"""
    return re.findall(r'"([^"]*)"', text or "")


def find_size(raw):
    """解析 size 参数，返回 (w, h) 或 None"""
    if not raw:
        return None
    m = re.match(r"^\s*(\d+)\s*\*\s*(\d+)\s*$", raw)
    if m:
        return int(m.group(1)), int(m.group(2))
    return None


# ---------------------------------------------------------------------------
# 主检测
# ---------------------------------------------------------------------------
def run_checks(prompt, negative, target, size_raw, steps, cfg, seed):
    issues = []

    def add(code, level, msg, detail=""):
        issues.append({"code": code, "level": level, "message": msg, "detail": detail})

    prompt = prompt or ""
    negative = negative or ""
    tgt = target or "api"

    # ---- L 系列：长度 ----
    limit = LENGTH_LIMIT.get(tgt)
    if limit is not None and len(prompt) > limit:
        add("L001", LEVEL_BLOCK,
            f"正向上限 {limit} 字符（{tgt}），当前 {len(prompt)} 字符，超长会被截断或报错",
            f"len={len(prompt)} limit={limit}")

    if not negative.strip():
        add("L002", LEVEL_WARN, "缺负向 Prompt；排除类需求无兜底，易出畸形/AI 感/文字扭曲")

    if len(negative) > 500:
        add("L003", LEVEL_BLOCK,
            f"负向上限 500 字符，当前 {len(negative)} 字符，超出会被截断",
            f"len={len(negative)}")

    if negative.strip():
        low = negative.lower()
        has_core = any(k in low for k in NEG_CORE_EN) or any(k in negative for k in NEG_CORE_CN)
        if not has_core:
            add("L004", LEVEL_WARN,
                "负向缺少官方模板核心项（低分辨率/低画质/畸形/AI感/扭曲/模糊），约束力偏弱")

    # ---- Q 系列：引号与文字渲染 ----
    # Q001 引号类型错误：检出中文/智能引号或成对单引号/角括号
    smart = re.findall(r"[\u201c\u201d\u2018\u2019\u300c\u300d\u300e\u300f]", prompt)
    if smart:
        add("Q001", LEVEL_BLOCK,
            "画面文字用了中文双引号/智能引号/角括号，模型识别误差 +30%；必须改用英文半角双引号 \" \"",
            f"found={smart[:5]}")

    # Q002 引号未闭合：英文双引号数量为奇数
    straight = prompt.count('"')
    if straight % 2 == 1:
        add("Q002", LEVEL_BLOCK,
            "英文双引号数量为奇数，存在未闭合引号，文字渲染必然错位")

    blocks = extract_quoted_blocks(prompt)
    has_text = len(blocks) > 0

    for b in blocks:
        if len(b) > 40 and not re.search(r"换行|第二行|newline|line break|line 2|每行", b):
            add("Q003", LEVEL_WARN,
                f"单个文字块过长（{len(b)} 字符）且未说明换行，易溢出或挤行：\u201c{b[:20]}…\u201d",
                f"block_len={len(b)}")
            break  # 只报一次，避免刷屏

    for b in blocks:
        if CJK_RE.search(b) and re.search(r"[a-zA-Z]", b):
            add("Q004", LEVEL_WARN,
                f"同一文字块内中英混排，模型易把中文当英文渲染：\u201c{b[:20]}…\u201d")
            break

    if has_text:
        low = prompt.lower()
        has_pos = any(w in low for w in POSITION_WORDS)
        has_font = any(w in low for w in FONT_WORDS)
        has_carrier = any(w in low for w in CARRIER_WORDS)
        has_spatial = any(w in low for w in SPATIAL_WORDS)
        # 五要素至少需覆盖 位置/字体/载体/空间关系 中的 2 项，否则掉精度
        cover = sum([has_pos, has_font, has_carrier, has_spatial])
        if cover < 2:
            add("Q005", LEVEL_WARN,
                "有引号文字但五要素（位置/字体/载体/空间关系）覆盖不足，建议按 位置→\"内容\"→字体→载体→空间关系 补全")

    # ---- N 系列：否定词 ----
    pl = prompt.lower()
    for w in NEG_STRONG_CN:
        if w in prompt:
            add("N001", LEVEL_BLOCK, f"正向含强否定词「{w}」，正向严禁否定，请移入负向 Prompt")
            break
    for w in NEG_STRONG_EN:
        if re.search(r"\b" + re.escape(w) + r"\b", pl):
            add("N001", LEVEL_BLOCK, f"正向含强否定词「{w}」，正向严禁否定，请移入负向 Prompt")
            break
    # 软否定（带白名单）
    wl_hit = any(w in pl for w in NEG_WHITELIST)
    if not wl_hit:
        for w in NEG_SOFT_CN:
            if w in prompt:
                add("N002", LEVEL_WARN, f"正向含疑似否定词「{w}」，确认是否应移入负向（官方习惯用语可保留）")
                break
        for pat in NEG_SOFT_EN:
            if re.search(pat, pl):
                add("N002", LEVEL_WARN, f"正向含疑似否定词 {pat}，确认是否应移入负向（官方习惯用语可保留）")
                break

    # ---- W 系列：权重 ----
    for m in WEIGHT_IN_PAREN_RE.finditer(prompt):
        try:
            val = float(m.group(1))
        except ValueError:
            continue
        if val > 1.3 or val < 0.8:
            add("W001", LEVEL_BLOCK,
                f"权重越界 (:{val})，合法区间 0.8~1.3，越界会被忽略甚至反效果")
            break
    # 裸权重：去掉所有括号组后，仍有 词:数字（0.5~2.0）形式
    no_paren = re.sub(r"\((?:[^()]|\([^()]*\))*\)", "", prompt)
    for m in re.finditer(r"([A-Za-z\u4e00-\u9fff][\w\u4e00-\u9fff]*)\s*:\s*([0-9]+\.?[0-9]*)", no_paren):
        try:
            v = float(m.group(2))
        except ValueError:
            continue
        if 0.5 <= v <= 2.0:
            add("W002", LEVEL_BLOCK,
                f"裸权重「{m.group(1)}:{m.group(2)}」未被括号包裹，格式应为 ({m.group(1)}:{m.group(2)})")
            break
    # 嵌套过深
    depth = 0
    max_depth = 0
    for ch in prompt:
        if ch == "(":
            depth += 1
            max_depth = max(max_depth, depth)
        elif ch == ")":
            depth -= 1
    if max_depth > 2:
        add("W003", LEVEL_WARN, f"括号嵌套层数 {max_depth} 超过 2 层，解析不稳定")

    # ---- S 系列：尺寸 ----
    if size_raw:
        if re.match(r"^\s*\d+\s*[xX×]\s*\d+\s*$", size_raw) and "*" not in size_raw:
            lvl = LEVEL_BLOCK if tgt == "api" else LEVEL_WARN
            add("S001", lvl,
                f"size 分隔符错误「{size_raw}」，必须用半角星号 *（如 1664*928）")
        dims = find_size(size_raw)
        if dims:
            w, h = dims
            total = w * h
            if total < MIN_PIXELS or total > MAX_PIXELS:
                add("S002", LEVEL_BLOCK,
                    f"size 像素总数 {total} 越界，合法区间 {MIN_PIXELS}~{MAX_PIXELS}（512*512~2048*2048）")
            else:
                if size_raw not in RECOMMENDED_SIZE.get(tgt, set()):
                    add("S003", LEVEL_INFO,
                        f"size {size_raw} 不在 {tgt} 官方推荐分辨率表，非致命但可能影响比例对齐")

    # ---- P 系列：参数 ----
    if steps is not None and (steps < 20 or steps > 80):
        add("P001", LEVEL_WARN, f"步数 {steps} 异常，常规 20~80；文字密集/多视角建议 60~80")
    if cfg is not None and (cfg > 7.0 or cfg < 1.0):
        add("P002", LEVEL_BLOCK, f"true_cfg_scale {cfg} 越界，合法区间 1.0~7.0（硬上限 7.0）")

    # ---- T 系列：文字场景参数 ----
    if has_text and len(blocks) >= 2:
        if steps is not None and steps < 60:
            add("T001", LEVEL_WARN, f"多块文字场景步数 {steps} 偏低，建议 60~80 保证文字精度")
        if cfg is not None and cfg < 5.0:
            add("T001", LEVEL_WARN, f"多块文字场景引导系数 {cfg} 偏低，建议 5.0~7.0")

    # ---- V 系列：多视角 ----
    view_hits = [w for w in VIEW_WORDS if w in pl]
    if len(view_hits) >= 2:
        if not any(w in pl for w in CONSISTENCY_WORDS):
            add("V001", LEVEL_WARN,
                f"检出多视角关键词（{', '.join(view_hits[:3])}…）但缺一致性约束（统一光照/keep consistency 等）")
        for w in VIEW_SHORTCUT:
            if w in prompt:
                add("V002", LEVEL_WARN, f"多视角用了简略指代「{w}」，每个视角必须完整重写核心特征，禁用指代")
                break
        # V003：人物多视角 → 纯文生图多面板并排不可靠，优先 img2img 流程
        if any(w in pl for w in PORTRAIT_HINTS):
            add("V003", LEVEL_INFO,
                "人物多视角/三视图：纯文生图无法可靠保证多面板并排与同一张脸（脸会漂移、排版不可控）。优先分步 img2img——先文生图出正面全身作身份锚点，复用该图 Edit 出背面/特写，最后拼图；Edit 开 Preserve Identity")

    # ---- A 系列：模糊 / 全角 ----
    for w in VAGUE_WORDS:
        if w.lower() in pl:
            add("A001", LEVEL_WARN, f"含模糊形容词「{w}」，对画质无实益，建议换成具体描述")
            break
    if FULLWIDTH_RE.search(prompt):
        add("A002", LEVEL_WARN, "正向含全角特殊字符（＄＠（）等），易触发解析异常，改用半角")

    # A003/A004：皮肤质感与防塑料（写实人像防"AI 油腻味"）
    if any(w in pl for w in PORTRAIT_HINTS):
        if not any(w in pl for w in TEXTURE_WORDS):
            add("A003", LEVEL_WARN,
                "人像场景缺皮肤纹理锚点（visible skin pores / natural skin texture / film grain，选 1~2 个即可）——默认输出磨皮塑料皮",
                detail="portrait hint detected, no texture anchor")
        if not any(w in negative.lower() for w in ANTI_PLASTIC_CORE):
            add("A004", LEVEL_WARN,
                "人像场景负向缺防塑料词（plastic skin / oily / 油光 / 塑料皮肤 等），AI 油腻感高发")

    # ---- C 系列：语言一致 ----
    if prompt.strip() and negative.strip():
        p_cjk = ratio_cjk(prompt)
        if p_cjk > 0.3 and is_latin_dominant(negative):
            add("C001", LEVEL_WARN, "正向以中文为主而负向为英文，语种不一致会产生语义偏差，负向应同语种")
        elif p_cjk < 0.1 and count_cjk(negative) > count_cjk(prompt) * 2 + 5:
            add("C001", LEVEL_WARN, "负向以中文为主而正向为英文，语种不一致，负向应同语种")

    # ---- I 系列：信息建议 ----
    plq = prompt.lower()
    if not any(w in plq for w in QUALITY_WORDS):
        add("I001", LEVEL_INFO, "正向缺画质/风格/摄影类锚定词，建议补 high quality / 细腻 / 电影感 等")
    # I002 仅在调用方显式传入参数上下文时检查（Agent 不输出 seed，纯提示词模式不误报）
    provided_any = any(x is not None for x in (steps, cfg, seed))
    if provided_any and (has_text and len(blocks) >= 2 or len(view_hits) >= 2) and seed is None:
        add("I002", LEVEL_INFO, "文字密集或多视角场景建议固定 seed，便于复现与局部迭代")

    return issues


# ---------------------------------------------------------------------------
# 报告渲染
# ---------------------------------------------------------------------------
def render_text(prompt, negative, target, size_raw, steps, cfg, seed, issues):
    lines = []
    lines.append("=" * 64)
    lines.append("Qwen-Image 提示词检测报告")
    lines.append("=" * 64)
    meta = []
    meta.append(f"target={target}")
    meta.append(f"prompt_len={len(prompt or '')}")
    meta.append(f"neg_len={len(negative or '')}")
    if size_raw:
        meta.append(f"size={size_raw}")
    if steps is not None:
        meta.append(f"steps={steps}")
    if cfg is not None:
        meta.append(f"cfg={cfg}")
    if seed is not None:
        meta.append(f"seed={seed}")
    lines.append(" | ".join(meta))
    lines.append("-" * 64)

    if not issues:
        lines.append("✅ 通过：未检出 BLOCK / WARN / INFO 问题。")
    else:
        order = {LEVEL_BLOCK: 0, LEVEL_WARN: 1, LEVEL_INFO: 2}
        issues_sorted = sorted(issues, key=lambda x: order.get(x["level"], 9))
        counts = {LEVEL_BLOCK: 0, LEVEL_WARN: 0, LEVEL_INFO: 0}
        for it in issues_sorted:
            counts[it["level"]] += 1
            tag = {"BLOCK": "✗", "WARN": "!", "INFO": "·"}[it["level"]]
            lines.append(f"[{tag}] {it['code']} ({it['level']}) {it['message']}")
        lines.append("-" * 64)
        lines.append(f"合计：BLOCK={counts[LEVEL_BLOCK]}  WARN={counts[LEVEL_WARN]}  INFO={counts[LEVEL_INFO]}")

    blocks = sum(1 for i in issues if i["level"] == LEVEL_BLOCK)
    lines.append("结论：" + ("❌ 存在 BLOCK 级问题，必须改完复检" if blocks else "✅ 可交付（WARN/INFO 已确认即可）"))
    lines.append("=" * 64)
    return "\n".join(lines)


def emit_text(prompt, negative):
    """导出可粘贴文本：六段正向拼成一段、负向拼成一段，去 === 字段 === 标记。"""
    out = []
    out.append("=== 正向 PROMPT（粘进 CLIP Text Encode / QwenTextEncode 的 text 框）===")
    out.append((prompt or "").strip())
    out.append("")
    out.append("=== 负向 NEGATIVE（粘进对应 negative 节点 text 框）===")
    out.append((negative or "").strip())
    return "\n".join(out)


# ---------------------------------------------------------------------------
# 结构化模板解析（填充式模板：=== 字段 === 分块 + 参数键值对）
# ---------------------------------------------------------------------------
SECTION_RE = re.compile(r"^===\s*(.+?)\s*===\s*$", re.MULTILINE)
FIELD_ALIASES = {
    "主体": "subject", "subject": "subject",
    "动作": "action", "action": "action",
    "环境": "environment", "environment": "environment",
    "文字": "text", "text": "text",
    "风格": "style", "style": "style",
    "画质": "quality", "quality": "quality",
    "负向": "negative", "negative": "negative",
    "参数": "params", "params": "params",
}
POSITIVE_FIELDS = ["subject", "action", "environment", "text", "style", "quality"]
PARAM_KEYS = {"size": "size", "steps": "steps", "cfg": "cfg",
              "true_cfg_scale": "cfg", "seed": "seed", "target": "target",
              "prompt_extend": "prompt_extend"}


def is_template(text):
    """是否结构化模板文本（含 === 字段 === 分段标记）"""
    return bool(SECTION_RE.search(text or ""))


def parse_template(text):
    """解析结构化提示词模板 → (prompt, negative, params_dict)。非模板返回 None。"""
    matches = list(SECTION_RE.finditer(text or ""))
    if not matches:
        return None
    fields = {}
    for i, m in enumerate(matches):
        label = m.group(1).strip().lower()
        field = None
        for k, v in FIELD_ALIASES.items():
            if label == k or label.startswith(k):
                field = v
                break
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        fields[field] = text[start:end].strip()
    prompt = "\n".join(fields.get(f, "") for f in POSITIVE_FIELDS).strip()
    negative = fields.get("negative", "")
    params = {}
    for line in fields.get("params", "").splitlines():
        if ":" not in line:
            continue
        k, _, v = line.partition(":")
        k, v = k.strip().lower(), v.strip()
        if k in PARAM_KEYS and v:
            params[PARAM_KEYS[k]] = v
    return prompt, negative, params


# ---------------------------------------------------------------------------
# 输入解析
# ---------------------------------------------------------------------------
def load_input(args):
    prompt, negative, size_raw, steps, cfg, seed, target = (
        args.prompt, args.negative, args.size, args.steps, args.cfg, args.seed, args.target)

    template_text = None
    if args.template:
        template_text = args.template
    elif args.file:
        with open(args.file, "r", encoding="utf-8") as f:
            raw = f.read()
        if raw.lstrip().startswith("{"):
            data = json.loads(raw)
            prompt = prompt or data.get("prompt", "")
            negative = negative if negative is not None else data.get("negative", "")
            size_raw = size_raw or data.get("size")
            steps = steps if steps is not None else data.get("steps")
            cfg = cfg if cfg is not None else data.get("cfg")
            seed = seed if seed is not None else data.get("seed")
            target = target or data.get("target", "local")
        elif is_template(raw):
            template_text = raw
        elif not prompt:
            prompt = raw  # 纯文本兜底为正向

    if template_text:
        tp, tn, tparams = parse_template(template_text)
        prompt = prompt or tp
        if negative is None:
            negative = tn
        size_raw = size_raw or tparams.get("size")
        if steps is None and "steps" in tparams:
            try:
                steps = int(tparams["steps"])
            except ValueError:
                pass
        if cfg is None and "cfg" in tparams:
            try:
                cfg = float(tparams["cfg"])
            except ValueError:
                pass
        if seed is None and "seed" in tparams:
            try:
                seed = int(tparams["seed"])
            except ValueError:
                pass
        target = target or tparams.get("target")

    if args.stdin:
        stdin_text = sys.stdin.read()
        if not prompt and not template_text:
            prompt = stdin_text

    return prompt or "", negative or "", target, size_raw, steps, cfg, seed


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------
def main():
    p = argparse.ArgumentParser(description="Qwen-Image 提示词静态检测器")
    p.add_argument("--prompt", help="正向提示词全文")
    p.add_argument("--negative", help="负向提示词全文")
    p.add_argument("--template", help="结构化提示词模板文本（=== 字段 === 分块 + 参数键值对）")
    p.add_argument("--file", help="JSON 文件 {prompt,negative,size,steps,cfg,seed,target}，或模板 .txt 文件，或纯文本兜底为正向")
    p.add_argument("--stdin", action="store_true", help="正向提示词从 stdin 读取")
    p.add_argument("--target", default=None, choices=["api", "local", "v3"],
                   help="目标环境：api(百炼) / local(diffusers) / v3(Qwen Image 3.0)；未指定时取 --file/--template 中的 target，否则默认 api")
    p.add_argument("--size", help="尺寸，如 1664*928")
    p.add_argument("--steps", type=int, help="num_inference_steps")
    p.add_argument("--cfg", type=float, help="true_cfg_scale")
    p.add_argument("--seed", type=int, help="随机种子（用于 I002 判断）")
    p.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    p.add_argument("--emit", action="store_true",
                   help="导出可粘贴文本：六段拼成一段正向 + 一段负向，去 === 标记；有 BLOCK 时只报错误、不导出")
    args = p.parse_args()

    if not args.prompt and not args.stdin and not args.file and not args.template:
        p.error("必须提供 --prompt / --stdin / --file / --template 之一")

    prompt, negative, target, size_raw, steps, cfg, seed = load_input(args)
    target = target or "local"
    issues = run_checks(prompt, negative, target, size_raw, steps, cfg, seed)

    if args.emit:
        blocks = [i for i in issues if i["level"] == LEVEL_BLOCK]
        if blocks:
            print(render_text(prompt, negative, target, size_raw, steps, cfg, seed, issues))
            sys.exit(1)
        print(emit_text(prompt, negative))
        sys.exit(0)

    if args.json:
        out = {
            "target": target,
            "prompt_len": len(prompt),
            "negative_len": len(negative),
            "size": size_raw,
            "steps": steps,
            "cfg": cfg,
            "seed": seed,
            "issues": issues,
            "block_count": sum(1 for i in issues if i["level"] == LEVEL_BLOCK),
            "warn_count": sum(1 for i in issues if i["level"] == LEVEL_WARN),
            "info_count": sum(1 for i in issues if i["level"] == LEVEL_INFO),
            "passed": not any(i["level"] == LEVEL_BLOCK for i in issues),
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(render_text(prompt, negative, target, size_raw, steps, cfg, seed, issues))

    sys.exit(1 if any(i["level"] == LEVEL_BLOCK for i in issues) else 0)


if __name__ == "__main__":
    main()
