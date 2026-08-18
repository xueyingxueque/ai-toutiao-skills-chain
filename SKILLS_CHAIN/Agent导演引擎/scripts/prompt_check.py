#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
提示词规则检查器 — Agent 导演引擎 幕四 Step B 硬闸门（2026-08-10 新增）

链路问题根因：导演引擎/其他 Agent 可能"先生成通用提示词，再决定工具"，导致提示词语法
与目标工具不匹配（Qwen 中文通道吃描述式长句+五铁律、H3 吃六段式、Klein 吃一句话指令、
Z-Image 吃中文短句）。本检查器在**投喂目标工具前**按该工具规范强校验。

用法:
    python prompt_check.py --tool S-T-02 --file <提示词文件或文本>
    python prompt_check.py --tool S-T-01 --file prompts/h3_prompt.txt
    python prompt_check.py --tool S-T-02 --text "<提示词内容>"
    python prompt_check.py --tool yanbai --text "<提示词内容>"   # 仅查砚白原则层
    python prompt_check.py --tool video --text "<视频提示词内容>"   # 视频专项 + 原则层叠加
    python prompt_check.py --tool S-T-02 --text "<...>" --no-principles  # 跳过原则层

退出码: 0=通过 1=有 ERROR（必须修复后投喂） 2=有 WARN（建议处理）
注: 查 S-T-xx / video 时自动叠加砚白原则层（模型无关、跨通道）；--no-principles 关闭。
"""
import sys, re, argparse, os, json
from datetime import datetime

# ============ 各工具检查器 ============
def check_qwen(text):
    """S-T-02 Qwen 中文通道 · 五条铁律 + 结构规范（S-T-02 §11 + 官方比对 2026-08-10）"""
    errors, warns = [], []
    # ① hex 颜色码
    hexes = re.findall(r'#[0-9A-Fa-f]{6}\b', text)
    if hexes:
        errors.append(f"含 hex 颜色码 {hexes} → 必须转自然语言（如 #FFD400 → 鲜艳的 Vox 亮黄）")
    # ② 英文负面/工程标签
    neg = re.findall(r'\b(no|without|avoid|don\'t|not)\s+\w+', text, re.I)
    if neg:
        errors.append(f"含英文负面词 {neg[:3]} → 移到 ComfyUI negative 字段，不进 Qwen prompt")
    labels = re.findall(r'\b(Hard constraints|Camera and composition|Transition anchor|Opening state|Minimum acceptance|Action verbs|Sound):', text)
    if labels:
        errors.append(f"含英文工程标签 {labels} → 移到 metadata，不进 Qwen prompt")
    # ③ 比例百分比 / 尺寸
    pct = re.findall(r'\d+\s?%', text)
    if pct:
        errors.append(f"含比例百分比 {pct} → 移到 aspect_ratio/crop 参数（如 底部留 8%）")
    size = re.findall(r'\d{3,4}\s?[x×*]\s?\d{3,4}', text)
    if size:
        errors.append(f"含尺寸 {size} → 移到 size 参数（官方枚举 928*1664 等）")
    # ④ 长度上限（官方 800 字符 max/plus，1300 token 2.0 系列；保守按 800 字符）
    if len(text) > 800:
        warns.append(f"长度 {len(text)} > 800 字符（官方 max/plus 上限，超出自动截断）")
    # ⑤ 上屏文字引号检查：画面文字必须进引号
    # （引号内文字是允许的 screen text；不在引号内的裸英文单词可能是漏网）
    # ⑥ 中文「」画面文字检查（2026-08-10 新增：Qwen 官方要求画面内文字进英文双引号）
    zh = re.findall(r'「([^」]+)」', text)
    if zh:
        warns.append(f"画面内文字用了中文「」{zh[:3]} → 官方要求进英文双引号标记（Qwen 识别更稳）")
    # ⑦ 高质量描述检查（P-00 六层框架：光线/角度/占比是 4-6 层专业分水岭，缺则画质打折）
    if not re.search(r'光|影|阴', text):
        warns.append("缺光线描述（光源方向/柔硬度/动机）→ 模型默认光照，多张面板光感不一致")
    if not re.search(r'平视|俯视|仰视|视角|机位', text):
        warns.append("缺镜头角度（平视/俯视/仰视）→ 构图视角不明确")
    if not re.search(r'占据|占画面|%|居中|偏左|偏右|左上|右下|约七成|三分之一', text):
        warns.append("缺主体占比/位置（主体占画面多少/在画面哪里）→ 主体尺度不明确")
    if not re.search(r'一只|一个|一块|一张|三只|三个|一根|一条|一台|一面|一道|两', text):
        warns.append("缺精确数量词（一只/三个/一张）→ 主体数量不明确，模型可能多加")
    # ⑧ 概念裸奔启发式检查（2026-08-10 用户纠偏：文字标签≥2 且缺实体载体 = 概念未视觉化）
    labels = re.findall(r'(?:写着|标|标签)[^"「]{0,4}["「][^"」]{1,8}["」]', text)
    entities = re.findall(r'剪贴|纸剪|立牌|卡片|纸带|纸盒|堤坝|围栏|盾牌|杯子|手机|机器人|时间线|比例条|建筑|文件|印章', text)
    if len(labels) >= 2 and len(entities) < 2:
        warns.append(f"疑似概念裸奔（{len(labels)} 个文字标签但实体载体少）→ 每个新闻概念必须视觉化为可辨认剪贴实体，禁止只靠文字标签")
    # ⑨ 描述式长句检查：无引号内的逗号分隔关键词堆（Qwen 不吃关键词堆）
    # 简化：检测是否含 "，"+ 单一词 堆砌模式（连续 3+ 个 2-4 字词逗号分隔且无完整句）
    segs = [s for s in text.split('。') if s and len(s) < 12 and ',' not in s and '，' not in s and '的' not in s]
    if len(segs) >= 3:
        warns.append(f"疑似关键词堆（{len(segs)} 个短碎片段）→ Qwen 吃描述式长句不吃关键词堆")
    return errors, warns

def check_h3(text):
    """S-T-01 H3 · 一律六段式 + 官方执行语言检查（17 号 §2.4 + §12 + 用户拍板 v7.1.4 / 2026-08-10 深挖增强）"""
    errors, warns = [], []
    # 六段式 section 检查
    sections = ['subject_definitions', 'summary', 'retention_analysis', 'detailed_description',
                'overall_soundscape', 'non_diegetic_music']
    missing = [s for s in sections if s not in text]
    if missing:
        errors.append(f"H3 一律六段式缺 {missing} → 补全（subject_definitions/summary/retention_analysis/detailed_description/overall_soundscape/non_diegetic_music）")
    # 媒体编号检查（<Audio 3> 坑：两参考视频带声轨时主驱动音频是 <Audio 3> 不是 <Audio 1>）
    media = re.findall(r'<(?:Picture|Video|Audio|Subject)\s*\d+>', text)
    if media and '<Audio 1>' in media and len(re.findall(r'<Video\s*\d+>', text)) >= 2:
        warns.append("含 <Audio 1> 且 ≥2 参考视频 → 复核音频编号（T8mars 坑：主驱动音频可能是 <Audio 3>）")
    # ── 官方执行语言检查（17 号 §12 · 2026-08-10 融入 unknowlei/官方规范）──
    # ① 对齐指令时长两位小数（FL2VA/L2VA 的 S.SS，如 8.00）
    aligns = re.findall(r'(aligns with the [\d.]+-second mark|aligns with the [\d.]+-second mark of the target video)', text)
    for a in aligns:
        m = re.search(r'([\d.]+)-second', a)
        if m and '.' not in m.group(1):
            errors.append(f"对齐指令时长 {m.group(1)} 缺两位小数 → 官方要求 S.SS 格式（如 8.00）")
        elif m and m.group(1).count('.') == 1 and len(m.group(1).split('.')[1]) != 2:
            errors.append(f"对齐指令时长 {m.group(1)} 小数位不为 2 → 官方要求精确两位小数（如 8.00）")
    # ② 切镜时间戳格式（MM:SS.mmm 毫秒三位）与递增
    stamps = re.findall(r'\[Shot\s*\d+\]\s*(?:At\s+)?(\d{2}:\d{2}\.\d{3})', text)
    prev = 0.0
    for s in stamps:
        mm, ss_ms = s.split(':')
        t = int(mm) * 60 + float(ss_ms)
        if t <= prev:
            errors.append(f"切镜时间戳 {s} 未严格递增（{prev:.3f} → {t:.3f}）→ 官方要求严格递增且在时长内")
        prev = t
    bad_stamp = re.findall(r'\[Shot\s*\d+\]\s*At\s+(\d{2}:\d{2}(?!\.\d{3})\b)', text)
    if bad_stamp:
        errors.append(f"切镜时间戳 {bad_stamp} 缺毫秒 → 官方格式 MM:SS.mmm（如 00:03.500）")
    # ③ 环绕运镜禁忌（orbit 直写，含变形词）
    if re.search(r'\borbit[a-z]*\b', text, re.I):
        warns.append("出现 'orbit' → 官方建议机械连贯写法 truck left + pan right（或反向）替代")
    # ④ 运镜词机械混淆（Zoom vs Push 混用句）
    if re.search(r'zoom\s+in\b.*(?:toward|into|towards)', text, re.I) and re.search(r'\bpush\s+in\b', text, re.I):
        warns.append("同时出现 Zoom In 与 Push In → 复核：Zoom=变焦机身不动，Push=机身位移，勿混用")
    # ⑤ 旁白唇闭合（voiceover 无 lips remain closed）
    if re.search(r'off-screen voiceover', text, re.I) and not re.search(r'lips? remain(?:s)? completely closed', text, re.I):
        warns.append("旁白 voiceover 缺唇闭合声明 → 官方要求紧跟 while his lips remain completely closed（防口型乱动）")
    # ⑥ 跨剪台词 sceneTrans
    if re.search(r'continues? (?:across|through|into)|carries? over from', text, re.I) and '<scenetrans>' not in text and 'scenetrans' not in text:
        warns.append("检测到跨剪台词语义但缺 <scenetrans> → 切点两端标 <scenetrans> + 明说声音连续")
    # ⑦ non_diegetic_music 情绪词（砚白纪律）
    ndm = re.search(r'non_diegetic_music: (.*?)(?:\n\n|\Z)', text, re.S)
    if ndm and re.search(r'悲伤|宏大|史诗|忧伤|紧张|浪漫|神秘|壮丽|温馨|压抑|欢快|凄凉', ndm.group(1)):
        warns.append("non_diegetic_music 含情绪词 → 只写乐器+速度/节奏+动态（禁抽象情绪词）")
    # ⑧ API 角色互斥（first_frame/last_frame 与 reference_* 并存）
    if re.search(r'\bfirst[_ ]frame\b|\blast[_ ]frame\b', text, re.I) and re.search(r'reference[_ ](?:image|video|audio)', text, re.I):
        warns.append("first/last_frame 角色与 reference_* 并存 → 官方 API 互斥；混合需求走 reference_image + <Picture N> 锚点（17 号 §12.5）")
    # 帧数/时长不可在 prompt 校验（工作流层），跳过
    return errors, warns

def check_klein(text):
    """S-T-04 Klein · 一句话指令 + 词序即权重 + 禁标签沙拉（S-T-04 §2）"""
    errors, warns = [], []
    # ① 长度：一句话指令（自然语言，不是长描述）
    if len(text) > 200:
        warns.append(f"Klein 吃一句话指令，长度 {len(text)} 偏长 → 精简为自然语言一句话")
    # ② 禁标签沙拉：逗号堆砌无完整句
    if text.count(',') + text.count('，') > 8:
        warns.append("疑似标签沙拉（逗号过多）→ Klein 禁标签沙拉，用自然语言描述")
    # ③ 词序即权重：最重要的信息应在前
    return errors, warns

def check_zimage(text):
    """S-T-03 Z-Image · 中文直喂短句 + 无 CFG 负面全正向（S-T-03 §3）"""
    errors, warns = [], []
    # ① 中文直喂（短句）
    if len(text) > 100:
        warns.append(f"Z-Image 中文直喂短句，长度 {len(text)} 偏长 → 精简")
    # ② 无 CFG：负面词写进正向 = 召唤
    neg = re.findall(r'(不要|没有|禁止|无\w+\s)', text)
    if neg:
        warns.append(f"Z-Image 无 CFG 模式负面词 {neg[:3]} 会召唤概念 → 全部改正向表达")
    return errors, warns

def check_yanbai(text):
    """砚白原则层闸门（18号 §四反模式 + §五审美闸 → 可测试违规条件 · 2026-08-11 新增）
    原则 = 模型无关（审美判断不随底座变），跨通道适用。
    严重度：ERROR=明确结构性错（硬阻断）；WARN=开放审美域提示（不阻断，留人工终审）。
    误杀防护：开放审美一律 WARN，绝不因审美主观判 ERROR。"""
    errors, warns = [], []
    # YB-01 果词承重（高级/治愈/电影感/氛围好/震撼/史诗感…不可生成，须退因）
    fruit = re.findall(r'(高级|治愈|电影感|氛围好|氛围感|震撼|史诗感|高级感|大片感|高级感)', text)
    if fruit:
        warns.append(f"[YB-01 果词承重] 命中果词 {list(set(fruit))} → 不可生成，必须退回可见可渲染的因（尺度/光效/结构）")
    # YB-02 抽象概念词开头缺可见锚点（黑洞/孤独/死亡/震撼…开头且无光色形物）
    abstract_head = re.match(r'\s*(黑洞|孤独|死亡|震撼|高级|史诗|孤独感)\b', text)
    if abstract_head and not re.search(r'(光|色|形|物|颜色|亮|发光|轮廓|形态|星|环|盘)', text[:40]):
        warns.append("[YB-02 抽象开头缺锚点] 以抽象概念词开头且前 40 字无可见视觉元素 → 以光/色/形/物开头，概念藏视觉后")
    # YB-03 内部情绪标签（ERROR：明确结构性错——情绪由行为承载，禁写标签进提示词）
    inner = re.findall(r'(角色感到矛盾|他很悲伤|内心矛盾|人物感到|她很痛苦|他很难过|内心独白[:：]|角色很矛盾)', text)
    if inner:
        errors.append(f"[YB-03 内部标签] 命中内部情绪标签 {inner} → 情绪由行为承载，禁止把标签写进提示词")
    # YB-04 显隐无藏点（全直给，无若隐若现）
    if not re.search(r'(雾|纱|留白|未完成|停顿|朦胧|若隐若现|半透|隐|藏)', text):
        warns.append("[YB-04 显隐无藏点] 整段无若隐若现藏点 → 加一处藏点（雾/纱/留白/未完成动作）")
    # YB-05 东方骨相缺位（西方混血脸硬套国风）
    if re.search(r'(混血|欧美|西方脸|western|foreign)', text, re.I) and re.search(r'(国风|古风|东方|中式|汉服|古装)', text):
        warns.append("[YB-05 东方骨相缺位] 西方混血脸硬套国风 → 改东方骨相写法（鹅蛋脸/自然骨感/柔和下颌）")
    # YB-06 屏幕可观察性（整段无任何可指证视觉词）
    if not re.search(r'(光|色|形|物|位置|左侧|右侧|上方|下方|占据|背景|前景|轮廓|姿态|表情|服装|发型|画面)', text):
        warns.append("[YB-06 屏幕可观察性] 整段无可指证视觉词 → 每句必须能在屏幕指出对应证据")
    # YB-07 参数化内容进正文（比例/负面/百分比/尺寸写进画面描述 → 引擎当画字或不认）
    param = re.findall(r'\d+\s?%|\d{3,4}\s?[x×*]\s?\d{3,4}|安全区|negative|aspect ratio|负面提示|分辨率', text, re.I)
    if param:
        warns.append(f"[YB-07 参数化内容进正文] 命中参数化内容 {param[:4]} → 比例/负面/尺寸移到 workflow 参数（aspect_ratio/negative/size），不写进 prompt 正文")
    # YB-08 场外说明（引用上文/上下文 → 引擎不读上下文必翻车，ERROR：结构性硬错）
    ref_out = re.findall(r'(沿用|承接上|如上|同上|同左|上文|上一镜|接着上|参考前|同上文)', text)
    if ref_out:
        errors.append(f"[YB-08 场外说明] 命中场外引用 {ref_out} → 引擎不读上文，每条提示词必须自足；把被引用的内容直接写全，不要用'沿用/承接'指代")
    # YB-09 泛词堆砌（抽象泛词密集且无具体锚点 → 无重点 = 跑偏）
    junk = re.findall(r'(高级|唯美|氛围|精致|震撼|大片感|史诗|质感|优雅|大气|纯净|治愈|梦幻|酷炫|奢华)', text)
    if len(set(junk)) >= 4:
        warns.append(f"[YB-09 泛词堆砌] 抽象泛词达 {len(set(junk))} 个不同 {sorted(set(junk))} → 泛词无重点 = 跑偏；挑 1 个核心词，其余换具体锚点（光/色/形/物/动作）")
    return errors, warns

def check_video(text):
    """视频提示词专项闸门（19号 · 2026-08-11 新增）
    视频比生图多三维：时间 + 声音 + 节奏。检查视频特有反模式。
    模型无关、跨通道（H3 视频 / MiniMax / Kling / Remotion）通用。
    严重度：ERROR=结构性硬错（旁白代运镜）；WARN=审美域提示。"""
    errors, warns = [], []
    # VD-01 旁白代运镜（"画面很震撼/很高级"无镜头语言 → ERROR）
    if re.search(r'(画面很|镜头很|很震撼|很高级|很史诗|极具|非常美)', text):
        errors.append("[VD-01 旁白代运镜] 命中'画面很X/极具X'式旁白 → 视频靠镜头语言承载，必须写具体运镜（推/拉/摇/移/跟）+ 可见画面，禁旁白式评价")
    # VD-02 运镜无因（出现运镜词但无情绪/意图动机）
    cam = re.search(r'(推近|拉近|拉远|摇|平移|跟随|环绕|俯冲|上升|下降|推进|后拉)', text)
    if cam and not re.search(r'(因为|为了|显[现示]|强调|揭示|压迫|逃离|凝视|跟随|带入|抽离|悬停)', text):
        warns.append(f"[VD-02 运镜无因] 运镜 '{cam.group(1)}' 缺动机 → 每个运镜须服务于情绪/叙事（压迫/逃离/凝视/抽离），不为炫技")
    # VD-03 声音与画面脱节（有声音词但无画面呼应 / 有画面无声音设计）
    has_sound = re.search(r'(环境音|音乐|音效|静默|留白声|低频|弦乐|大提琴|鼓点|寂静)', text)
    has_visual = re.search(r'(镜头|画面|光|影|轮廓|姿态|运动|切|转场)', text)
    if has_sound and not has_visual:
        warns.append("[VD-03 声画脱节] 有声音设计但无画面呼应 → 声音须与画面同构（静默处画面也留白）")
    # VD-04 节奏平（全程无变速/无呼吸点）
    if not re.search(r'(停顿|留白|渐快|渐慢|骤停|呼吸|静帧|慢动作|加速|缓入|缓出)', text):
        warns.append("[VD-04 节奏平] 整段无呼吸/变速点 → 视频需节奏曲线（起承转合 + 至少一处停顿留白/臭肺呼吸感）")
    # VD-05 时长堆砌（纯列镜头无时间感）
    if re.search(r'(^\s*(\d+[\.。]?\s*[秒s])+\s*$)', text) or (len(re.findall(r'\d+\s*[秒s]', text)) >= 4 and not re.search(r'(然后|接着|此时|突然|逐渐|最终)', text)):
        warns.append("[VD-05 时长堆砌] 疑似纯时长罗列 → 用叙事逻辑串联镜头，时长服务于节奏而非堆数")
    # VD-06 复合运镜（单段多个运镜指令 → 模型无法同时执行，画面乱飘）
    compound = re.findall(r'(推拉摇移|推摇|拉摇|推拉|摇移|环绕俯冲)', text)
    cams = re.findall(r'(推近|拉近|拉远|推进|后拉|上摇|下摇|横移|平移|跟随|跟拍|环绕|俯冲|上升|下降|升降|推镜|摇镜)', text)
    if compound or len(cams) >= 3:
        warns.append(f"[VD-06 复合运镜] 单段复合/多个运镜指令（{'、'.join(compound) if compound else str(len(cams))+'个运镜词'}）→ 一个镜头只给一个运镜；要复合就拆两镜，中间用剪辑点接")
    # VD-07 景别单调（同一景别 ≥3 且无反差景别 → 视觉呼吸缺失，想划走）
    shots = re.findall(r'(全景|远景|中景|近景|特写|大特写|半身)', text)
    if shots:
        from collections import Counter
        cnt = Counter(shots)
        most, n = cnt.most_common(1)[0]
        if n >= 3 and len(cnt) < 2:
            warns.append(f"[VD-07 景别单调] '{most}' 连用 {n} 次且无反差景别 → 景别按情绪走（交代用全景/情绪用近景/特写），同一景别不许连超 3 镜")
    # VD-08 机位契约缺失（Higgsfield Camera Contract + 4 层运动层级蒸馏 · 2026-08-11）
    # 有镜头运动但未显式声明机位契约（静态/锁定/缓推/手持）→ 模型按训练先验默认乱动
    hf_motion = re.search(r'(运镜|镜头移动|镜头运动|环绕|俯冲|跟拍|跟移|大范围移动)', text)
    if hf_motion and not re.search(r'(静态|锁定|固定|手持|缓推|慢推|急推|机位|不动|静止|稳定|零运动|no movement|slow push)', text, re.I):
        warns.append(f"[VD-08 机位契约缺失] 有镜头运动 '{hf_motion.group(1)}' 但未声明机位契约 → 先显式声明机位行为（Static locked-off / Slow push-in only / 单手持漂移）再写主体动作，防模型默认乱动")
    # VD-09 锚定手势剪切缺失（Higgsfield Anchor-gesture cut 蒸馏 · 2026-08-11）
    # 跨独立片段拼接但未写同一重复手势 → 两段各自渲染接不干净
    hf_splice = re.search(r'(拼接|衔接|两段|跨剪|接片|合成|下一段|续接|跨镜头|接在一起)', text)
    if hf_splice and not re.search(r'(重复.{0,4}(动作|手势)|同一.{0,4}(动作|手势)|相同.{0,4}(动作|手势)|锚定手势|复现.{0,4}动作|同样的动作)', text):
        warns.append(f"[VD-09 锚定手势剪切缺失] 提及拼接 '{hf_splice.group(1)}' 但未写锚定手势 → 出片末尾与入片开头写同一重复手势（摸耳/推门/转头），让两段 cut on action")
    return errors, warns

CHECKS = {
    'S-T-02': check_qwen,
    'S-T-01': check_h3,
    'S-T-04': check_klein,
    'S-T-03': check_zimage,
    'yanbai': check_yanbai,
    'video': check_video,
}

# 闸门执行日志（P2 漂移度量面板的数据源）：每次投喂前检查都追加一条
SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GATE_LOG = os.path.join(SKILL_DIR, 'memory', 'gate_log.jsonl')

def _log_gate(tool, n_chars, n_err, n_warn, code):
    """把本次闸门执行结果落盘（确定性、不调模型），供 drift_metrics 聚合趋势。"""
    try:
        os.makedirs(os.path.dirname(GATE_LOG), exist_ok=True)
        rec = {
            'ts': datetime.now().strftime('%Y-%m-%dT%H:%M'),
            'tool': tool, 'chars': n_chars,
            'errors': n_err, 'warns': n_warn,
            'outcome': 'error' if code == 1 else ('warn' if code == 2 else 'pass'),
        }
        with open(GATE_LOG, 'a', encoding='utf-8') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    except Exception:
        pass

def main():
    parser = argparse.ArgumentParser(description="提示词规则检查器 — 幕四 Step B 硬闸门：投喂前按目标工具规范强校验")
    parser.add_argument('--tool', required=True, help='目标工具 ID（S-T-01 / S-T-02 / S-T-03 / S-T-04 / yanbai / video）')
    parser.add_argument('--file', help='提示词文件路径')
    parser.add_argument('--text', help='提示词内容（与 --file 二选一）')
    parser.add_argument('--no-principles', action='store_true', help='跳过砚白原则层检查（仅查通道语法）')
    args = parser.parse_args()

    if args.file:
        with open(args.file, encoding='utf-8') as f:
            text = f.read()
    elif args.text:
        text = args.text
    else:
        parser.error('必须提供 --file 或 --text')

    fn = CHECKS.get(args.tool)
    if not fn:
        print(f"[FATAL] 未知工具 {args.tool}（支持 S-T-01/02/03/04/yanbai/video）"); sys.exit(3)

    # 多段文件逐条检查（2026-08-10 优化）：按 "### " 或 "###P" 分段；跳过 "---" 前的头部说明
    segments = re.split(r'\n(?=###\s*P?\d)', text)
    if len(segments) <= 1:
        segments = [text]  # 单条
    all_errors, all_warns = [], []
    for i, seg in enumerate(segments):
        seg = seg.strip()
        if not seg:
            continue
        # 跳过头部说明段与备注段（含画幅/视觉圣经/备注等元数据，非画面 prompt 正文）
        # 仅当 i==0 且该段含 '---' 或元数据关键字才跳过——单条 prompt 必须真实检查（2026-08-10 修复：此前 i==0 一律跳过=假通过）
        is_header = i == 0 and ('---' in seg or any(k in seg for k in ('出图执行备注', 'Qwen 中文通道规则', '声画 1:1')))
        if is_header:
            continue
        errs, warns = fn(seg)
        # 砚白原则层跨通道叠加（2026-08-11 新增）：原则=模型无关，所有通道都过
        # 仅当 --no-principles 或专查 yanbai 时跳过（yanbai 模式下 fn 已是 check_yanbai，避免重复）
        if not args.no_principles and args.tool != 'yanbai':
            p_errs, p_warns = check_yanbai(seg)
            errs += p_errs
            warns += p_warns
        label = seg.split('\n')[0][:30] if '\n' in seg else f'段{i+1}'
        for e in errs: all_errors.append(f'[{label}] {e}')
        for w in warns: all_warns.append(f'[{label}] {w}')

    result_code = 1 if all_errors else (2 if all_warns else 0)
    _log_gate(args.tool, len(text), len(all_errors), len(all_warns), result_code)
    print("=" * 62)
    print(f"提示词规则检查 — {args.tool} | 分段 {len(segments)} 段 | 字符数 {len(text)}")
    print("=" * 62)
    for e in all_errors: print(f"  [ERROR] {e}")
    for w in all_warns:  print(f"  [WARN]  {w}")
    print("-" * 62)
    print(f"  ERROR {len(all_errors)} ｜ WARN {len(all_warns)}")
    if all_errors:
        print("  ❌ 不通过 —— 修复后再投喂（提示词语法与工具不匹配 = 必然翻车）")
    elif all_warns:
        print("  ⚠️ 通过（有 WARN，建议处理）")
    else:
        print("  ✅ 通过")
    sys.exit(result_code)

if __name__ == '__main__':
    main()
