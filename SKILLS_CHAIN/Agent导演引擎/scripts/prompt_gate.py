#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
砚白宪法式批判-修订闭环 — 四层防漂移架构的 B 层（生成后自检，2026-08-11 新增）

定位：A 确定性闸门(prompt_check) 只回答"过不过"；B 层在"不过"时给出**可执行的修订方向**——
逐条违规 → 映射 18/19 号宪法原则原文 → 给修订指引 → 多轮闭环 → 硬上限转人工。
这是"持续迭代写词能力"的执行引擎：生成 → 砚白批判 → 修订 → 再批判 → 放行/人工。

零幻觉保证：
  · 全程确定性（解析 prompt_check 输出 + 内置原则表），不调大模型、不臆造。
  · 原则原文从 18/19 号蒸馏进 PRINCIPLE 表（引用式，注明 §章节），与宪法同源。
  · 修订动作由砚白（当前模型）执行——脚本只做批判+门禁+闭环编排，不替代创作。

用法:
  # 单轮批判报告（给修订方向，不改稿）
  python prompt_gate.py --critique --tool S-T-02 --text "<草稿>"
  python prompt_gate.py --critique --tool video --text "<视频草稿>"

  # 多轮闭环编排（写 .review 修订清单 + 轮次 state + 硬上限转人工）
  python prompt_gate.py --gate --tool S-T-02 --draft-file draft.txt --max 3
  # 砚白据 draft.txt.review.md 改稿后，复跑同一命令即可进入下一轮

退出码: 0=通过 1=有 ERROR（必须修订，达上限转人工） 2=有 WARN（建议修订）
"""
import sys, os, re, json, argparse, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
CHECK_SCRIPT = os.path.join(HERE, 'prompt_check.py')

# ───────────────────── 原则原文（从 18/19 号蒸馏，引用式） ─────────────────────
# key = 闸门输出里的 [YB-xx] / [VD-xx] 短标签
PRINCIPLE = {
    'YB-01': {
        'name': '果词承重',
        'principle': '果词（高级/治愈/电影感/震撼/史诗感）不可直接生成，须退回可见可渲染的"因"——尺度、光效、结构、动作。',
        'fix': '把果词换成具体因："宏大"→低角度仰拍+广角边缘畸变+主体占满画幅；"治愈"→暖侧光+柔焦+低饱和；"电影感"→宽幅构图+浅景深+运动模糊。删掉果词本身。',
        'ref': '18号 §四 反模式1',
    },
    'YB-02': {
        'name': '抽象开头缺锚点',
        'principle': '以可见视觉元素（光/色/形/物）开头，抽象概念藏视觉描述后，不裸奔。',
        'fix': '把"黑洞/孤独/死亡"等概念挪到视觉锚点之后；开头给具体光/色/形/物（如"一束冷蓝侧光勾勒她的下颌轮廓"）。',
        'ref': '18号 §四 反模式2',
    },
    'YB-03': {
        'name': '内部情绪标签',
        'principle': '情绪必须由可见行为承载，禁止把"她很悲伤/内心矛盾"这类标签写进提示词（标签不可渲染）。',
        'fix': '改为行为：下颌缓缓下垂、双肩向内收紧、视线低垂、指节发白、呼吸停滞。删掉一切"感到/很X"标签。',
        'ref': '18号 §四 反模式3',
    },
    'YB-04': {
        'name': '显隐无藏点',
        'principle': '显隐美学要求若隐若现——至少一处藏点（雾/纱/留白/未完成动作/停顿）。',
        'fix': '补一处藏点：薄雾半掩远景、纱幔透出轮廓、画面一侧大留白、动作停在将完成未完成。',
        'ref': '18号 §五 审美闸',
    },
    'YB-05': {
        'name': '东方骨相缺位',
        'principle': '国风/古风题材用东方骨相，禁西方混血脸硬套。',
        'fix': '改东方骨相写法：鹅蛋脸、自然骨感、柔和下颌、平和眉眼；去掉"混血/欧美/western"。',
        'ref': '18号 §二 东方骨相',
    },
    'YB-06': {
        'name': '屏幕可观察性',
        'principle': '每句话必须能在屏幕上指出对应视觉证据（光/色/形/物/位置/姿态）。',
        'fix': '逐句补可见视觉词：位置（左/右/上/下）、姿态、光向、色彩、轮廓、服装、发型。删掉无指代的空泛句。',
        'ref': '18号 §五 审美闸',
    },
    'YB-07': {
        'name': '参数化内容进正文',
        'principle': '比例/负面/尺寸/安全区是 workflow 参数（aspect_ratio/negative/size），写进 prompt 正文会被当画字或不认。',
        'fix': '把"8%、底部留白 8%、928*1664、安全区"等移到参数节点；正文只留画面描述。',
        'ref': '18号 §四 反模式3',
    },
    'YB-08': {
        'name': '场外说明',
        'principle': '每条提示词必须自足——引擎不读上文，"沿用上文/承接上一镜"会被当作无效上下文，必翻车。',
        'fix': '把被引用的内容直接写全（机位/光线/氛围全部重述），不要用"沿用/承接/如上"指代。',
        'ref': '18号 §四 反模式5',
    },
    'YB-09': {
        'name': '泛词堆砌',
        'principle': '抽象泛词（高级/唯美/氛围/精致…）没有重点指向，密集堆砌 = 无重点 = 模型跑偏。',
        'fix': '挑 1 个核心情绪词，其余换成具体锚点：光的方向、色相、形体、动作、材质。',
        'ref': '18号 §四 反模式7',
    },
    'VD-01': {
        'name': '旁白代运镜',
        'principle': '视频靠镜头语言承载，"画面很震撼/极具史诗感"是旁白式评价，不可渲染。',
        'fix': '写具体运镜（推/拉/摇/移/跟/升/降）+ 可见画面；删"画面很X/极具X"。例："镜头从她低垂的眼睫缓缓上摇至眉骨"。',
        'ref': '19号 §三 VD-01',
    },
    'VD-02': {
        'name': '运镜无因',
        'principle': '每个运镜须服务情绪/叙事动机，不为炫技。',
        'fix': '给运镜加动机：压迫（低角度推近）、逃离（后拉+升）、凝视（缓慢推近面部）、抽离（拉远显孤独）。',
        'ref': '19号 §三 VD-02',
    },
    'VD-03': {
        'name': '声画脱节',
        'principle': '声音与画面同构——静默处画面也留白，音乐起处画面有呼应。',
        'fix': '声音词配画面呼应：低频渐强→画面暗部压迫；弦乐慢板→人物慢动作；静默→画面定格留白。',
        'ref': '19号 §三 VD-03',
    },
    'VD-04': {
        'name': '节奏平',
        'principle': '视频需节奏曲线（起承转合 + 至少一处停顿/呼吸点）。',
        'fix': '加呼吸点：一处停顿留白、渐快/渐慢、慢动作、缓入缓出。避免全程匀速。',
        'ref': '19号 §三 VD-04',
    },
    'VD-05': {
        'name': '时长堆砌',
        'principle': '镜头用时序/叙事逻辑串联，时长服务节奏而非堆数。',
        'fix': '用"然后/接着/此时/突然/逐渐"串镜头；时长只在节奏关键点出现，不纯列数字。',
        'ref': '19号 §三 VD-05',
    },
    'VD-06': {
        'name': '复合运镜',
        'principle': '一个镜头只给一个运镜——复合运镜（推+摇+移一起写）模型无法同时执行，画面乱飘。',
        'fix': '单镜只留一个运镜；要复合就拆成两镜，中间用剪辑点接。',
        'ref': '19号 §三 反模式（复合运镜）',
    },
    'VD-07': {
        'name': '景别单调',
        'principle': '景别按情绪走（交代用全景/情绪用近景/特写），同一景别连超 3 镜 = 视觉呼吸缺失，观众想划走。',
        'fix': '转折处强制切一次反差景别；保证同镜别不连超 3 镜。',
        'ref': '19号 §三 反模式（景别单调）',
    },
    'VD-08': {
        'name': '机位契约缺失',
        'principle': '机位行为必须显式声明（Camera Contract）——静态锁定/慢推/单手持，模型才会照做；只写"镜头环绕"不写契约，模型按训练先验默认乱动。',
        'fix': '先声明机位契约（Static locked-off / Slow push-in only / 单手持漂移），再写主体动作；配负面约束排除不想要的机位动作。',
        'ref': '19号 §三 反模式（机位契约）',
    },
    'VD-09': {
        'name': '锚定手势剪切缺失',
        'principle': '跨独立片段拼接要用锚定手势（Anchor-gesture cut）：出片末尾与入片开头写同一重复手势，两段才能 cut on action。',
        'fix': '在场景 N 最后一镜与场景 N+1 第一镜写同一个重复手势（摸耳/推门/转头），让独立渲染的两段接得干净。',
        'ref': '19号 §三 反模式（锚定手势剪切）',
    },
}

# 通道语法类违规（无 YB/VD 标签）的通用修订指引
CHANNEL_GUIDE = {
    'S-T-02': '按 Qwen 中文通道五铁律：hex 转自然语言、英文负面/工程标签移 negative/metadata、比例尺寸移参数、画面文字进英文引号、描述式长句。',
    'S-T-01': '按 H3 六段式（subject_definitions/summary/retention_analysis/detailed_description/overall_soundscape/non_diegetic_music），官方执行语言（对齐两位小数/时间戳毫秒/运镜机械写法）。',
    'S-T-04': 'Klein 吃一句话自然语言指令，词序即权重（最重要在前），禁标签沙拉。',
    'S-T-03': 'Z-Image 中文直喂短句、无 CFG 全正向（负面词改正向表达，否则召唤）。',
    'video': '视频专项：除镜头语言外，注意声画同构、节奏曲线（见 VD 系列）。',
    'yanbai': '砚白原则层（见 YB 系列）。',
}

def run_check(tool, text):
    r = subprocess.run([sys.executable, CHECK_SCRIPT, '--tool', tool, '--text', text],
                       capture_output=True, text=True, encoding='utf-8')
    return r.returncode, r.stdout + r.stderr

def parse_findings(stdout):
    """解析 prompt_check 输出：提取 [ERROR]/[WARN] 行 + 内部 [YB-xx]/[VD-xx] 标签。"""
    out = []
    for line in stdout.splitlines():
        m = re.match(r'\s*\[(ERROR|WARN)\]\s+(.*)', line)
        if not m:
            continue
        sev, msg = m.group(1), m.group(2).strip()
        tag_m = re.search(r'\[(YB-\d+|VD-\d+)\b', msg)
        tag = tag_m.group(1) if tag_m else None
        out.append({'sev': sev, 'tag': tag, 'msg': msg})
    return out

def build_report(tool, text, round_no=None):
    code, out = run_check(tool, text)
    findings = parse_findings(out)
    errors = [f for f in findings if f['sev'] == 'ERROR']
    warns = [f for f in findings if f['sev'] == 'WARN']
    return {'tool': tool, 'code': code, 'errors': errors, 'warns': warns,
            'round': round_no, 'raw': out}

def print_report(rep, max_round=None):
    bar = '═' * 60
    head = "砚白宪法式批判报告"
    ch = rep['tool']
    round_s = f"第 {rep['round']} 轮" if rep['round'] else "单轮"
    cap = f"（{ch}）" + (f" · {round_s}" if rep['round'] else "")
    print(bar)
    print(f"{head}{cap}")
    print(bar)
    print(f"【ERROR · 必须修订】 {len(rep['errors'])} 条")
    for f in rep['errors']:
        print('  ─' + '-' * 50)
        print(fmt_item_channel(f, rep['tool']))
    print(f"【WARN · 建议修订】 {len(rep['warns'])} 条")
    for f in rep['warns']:
        print('  ─' + '-' * 50)
        print(fmt_item_channel(f, rep['tool']))
    print('-' * 60)
    if rep['code'] == 0:
        print("  裁决：✅ 通过 —— 可投喂")
    elif rep['code'] == 1:
        print("  裁决：❌ 必须修订（有 ERROR）｜ 修订方向已生成，请砚白据此改稿后复跑")
    else:
        print("  裁决：⚠️ 建议修订（仅 WARN）｜ 可投喂，但建议处理以提升质量")
    if max_round:
        print(f"  硬上限：{max_round} 轮（超限转人工，不自动放行）")
    print(bar)

def fmt_item_channel(f, tool):
    """按通道选择原则表或通道指引，返回批判块文本。"""
    if f['tag'] and f['tag'] in PRINCIPLE:
        p = PRINCIPLE[f['tag']]
        return (f"  ▸ 违反原则（{p['ref']} · {p['name']}）：{p['principle']}\n"
                f"  ▸ 修订指引：{p['fix']}\n"
                f"  ▸ 闸门原句：{f['msg']}")
    guide = CHANNEL_GUIDE.get(tool, CHANNEL_GUIDE['S-T-02'])
    return (f"  ▸ 通道规范（{tool}）：{guide}\n"
            f"  ▸ 闸门原句：{f['msg']}")

def _state_path(draft_file):
    return draft_file + '.gate_state.json'

def gate_loop(tool, draft_file, max_round):
    with open(draft_file, encoding='utf-8') as f:
        text = f.read()
    sp = _state_path(draft_file)
    state = {'round': 0, 'tool': tool}
    if os.path.exists(sp):
        try:
            state = json.load(open(sp, encoding='utf-8'))
            if state.get('tool') != tool:
                state = {'round': 0, 'tool': tool}
        except Exception:
            state = {'round': 0, 'tool': tool}
    # 本轮 = 已完成轮次 + 1
    this_round = state['round'] + 1
    rep = build_report(tool, text, round_no=this_round)
    print_report(rep, max_round=max_round)
    # 写 .review 修订清单（不污染原稿）
    review_file = draft_file + '.review.md'
    _write_review(review_file, rep, max_round)
    if rep['code'] == 0:
        if os.path.exists(sp):
            os.remove(sp)
        print(f"\n[闭环] ✅ 完美通过（无 ERROR 无 WARN），state 已清。修订清单见 {review_file}")
        return 0
    if rep['code'] == 2:
        # WARN = 开放审美域建议，可投喂，不消耗轮次、不逼模型改审美
        if os.path.exists(sp):
            os.remove(sp)
        print(f"\n[闭环] ✅ 通过（仅 WARN，可投喂；建议处理以提升质量），state 已清。修订清单见 {review_file}")
        return 0
    if this_round >= max_round:
        state['round'] = this_round
        json.dump(state, open(sp, 'w', encoding='utf-8'))
        print(f"\n[闭环] ⛔ 已达硬上限 {max_round} 轮仍未通过 → 转人工裁决（不自动放行）。state 保留。")
        return 1
    state['round'] = this_round
    json.dump(state, open(sp, 'w', encoding='utf-8'))
    print(f"\n[闭环] 第 {this_round} 轮失败，修订清单已写入 {review_file}（轮次 {this_round}/{max_round}）。请砚白据此改稿后复跑本命令进入下一轮。")
    return rep['code']

def _write_review(path, rep, max_round):
    lines = [f"# 砚白修订清单（{rep['tool']} · 第 {rep['round']} 轮 / 上限 {max_round}）", '']
    if rep['errors']:
        lines.append(f"## 必须修订（ERROR {len(rep['errors'])}）")
        for f in rep['errors']:
            lines.append('')
            lines.append(fmt_item_channel(f, rep['tool']))
    if rep['warns']:
        lines.append('')
        lines.append(f"## 建议修订（WARN {len(rep['warns'])}）")
        for f in rep['warns']:
            lines.append('')
            lines.append(fmt_item_channel(f, rep['tool']))
    lines.append('')
    lines.append('---')
    lines.append('修订后复跑：`python prompt_gate.py --gate --tool %s --draft-file <原稿> --max %d`' % (rep['tool'], max_round))
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')

def main():
    ap = argparse.ArgumentParser(description='砚白宪法式批判-修订闭环（B 层）：生成→批判→修订→再批判→放行/人工')
    ap.add_argument('--critique', action='store_true', help='单轮批判报告（给修订方向，不改稿）')
    ap.add_argument('--gate', action='store_true', help='多轮闭环编排（写 .review 清单 + 轮次 state + 硬上限转人工）')
    ap.add_argument('--tool', required=True, help='目标通道（S-T-01/02/03/04 / yanbai / video）')
    ap.add_argument('--text', help='提示词草稿（--critique 用）')
    ap.add_argument('--draft-file', help='草稿文件路径（--gate 用，原稿不动，清单写 .review.md）')
    ap.add_argument('--max', type=int, default=3, help='硬上限轮次（默认 3，超限转人工）')
    args = ap.parse_args()

    if args.critique:
        if not args.text:
            ap.error('--critique 需 --text')
        rep = build_report(args.tool, args.text)
        print_report(rep)
        return rep['code']
    if args.gate:
        if not args.draft_file:
            ap.error('--gate 需 --draft-file')
        return gate_loop(args.tool, args.draft_file, args.max)
    ap.error('需 --critique 或 --gate')

if __name__ == '__main__':
    sys.exit(main())
