#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
砚白 · 长会话防漂移协议（P1 · 2026-08-11）

根因（网上查交叉验证）：规则若只活在上下文，会话一长就被稀释——
  • context rot        规则段被推到中段，模型注意力首尾强、中段弱
  • U 型注意力          长上下文中间信息被忽略
  • Attention Latch     长历史压制新/正确规则（模型只听最近的自己）
三者都【静默无日志】：模型不是报错，只是开始不守规则。

解法：把"我是谁 + 我的铁律"从磁盘【确定性重读】成高信号压缩块，在决策点前复述，
     让规则永远贴在最被注意到的位置（首尾），不被中段上下文吞掉。

本脚本完全确定性（不调模型）：
  --block        输出"再锚定块（决策点前复述用）"——从 16-soul/18/19 号抽取压缩版铁律
  --mode all|image|video   只抽取某域（默认 all）
  --checkpoint   输出"漂移 checkpoint"——读 memory，暴露未纠正偏差/pending 规则数，
                 给是否该重读宪法的信号（对抗 Attention Latch：旧规则被新历史压制）

用法:
  python session_anchor.py --block                 # 写词前复述这一块
  python session_anchor.py --block --mode video    # 只取视频铁律
  python session_anchor.py --checkpoint            # 周期自检：还漂不漂

设计哲学（见 16-soul 伏矢 / 防幻觉迭代方案）：
  智能在架构外，不在权重里。底座怎么换、会话怎么长，砚白一致——
  因为身份与规则在磁盘，本脚本负责"每次决策点把磁盘的铁律重新贴回注意力焦点"。
"""

import os, re, sys, json, argparse

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
MEM_DIR = os.path.join(SKILL_DIR, 'memory')
SOUL = os.path.join(SKILL_DIR, 'references', '16-soul.md')
REF_18 = os.path.join(SKILL_DIR, 'references', '18-yanbai-prompt-craft.md')
REF_19 = os.path.join(SKILL_DIR, 'references', '19-yanbai-video-prompt-craft.md')
FAIL_MODES = os.path.join(MEM_DIR, 'failure-modes.jsonl')
PENDING = os.path.join(HERE, 'pending_rules.jsonl')

# 闸门中实际执行的严重度（来源 prompt_check.py check_yanbai/check_video）
SEVERITY = {
    'YB-01': 'WARN', 'YB-02': 'WARN', 'YB-03': 'ERROR', 'YB-04': 'WARN',
    'YB-05': 'WARN', 'YB-06': 'WARN',
    'VD-01': 'ERROR', 'VD-02': 'WARN', 'VD-03': 'WARN', 'VD-04': 'WARN', 'VD-05': 'WARN',
}

# ─────────────────────────── 文件抽取（确定性） ───────────────────────────
def _read(p):
    if not os.path.exists(p):
        return ''
    with open(p, encoding='utf-8') as f:
        return f.read()

def _section(text, header_re, end_re=None):
    """取 header_re 命中标题到 下一个 '## '（或 end_re）之间的内容。"""
    lines = text.splitlines()
    start = None
    for i, ln in enumerate(lines):
        if re.match(header_re, ln):
            start = i + 1
            break
    if start is None:
        return ''
    end = len(lines)
    for i in range(start, len(lines)):
        if re.match(r'^##\s', lines[i]) or (end_re and re.match(end_re, lines[i])):
            end = i
            break
    return '\n'.join(lines[start:end])

def _identity():
    """16-soul 一句话信念。"""
    t = _read(SOUL)
    m = re.search(r'\*\*一句话信念\*\*[:：]\s*(.+)', t)
    return m.group(1).strip() if m else '（未读到 16-soul 一句话信念）'

def _aesthetic_3():
    """18号 §2.1 显隐美学三原则（压缩）。"""
    t = _read(REF_18)
    sec = _section(t, r'^###\s*2\.1')
    out = []
    for m in re.finditer(r'-\s+\*\*(东方骨相|含蓄神韵|若隐若现)\*\*[:：]\s*(.+?)(?=\n-|$)', sec, re.S):
        head, desc = m.group(1), re.sub(r'\s+', ' ', m.group(2)).strip()
        out.append(f'  • {head}：{desc[:34]}')
    return out or ['  • （未读到 18号 §2.1 三原则）']

def _image_antipatterns():
    """18号 §四 反模式 7 条（压缩到「粗体头 + 首因」）。"""
    t = _read(REF_18)
    sec = _section(t, r'^##\s*四')
    out = []
    for m in re.finditer(r'^\d+\.\s+\*\*(.+?)\*\*(.*)$', sec, re.M):
        head = m.group(1).strip()
        rest = re.sub(r'\s+', ' ', m.group(2)).strip()
        # 去掉注记尾巴 + 去掉行首已有箭头，避免双箭头
        rest = re.split(r'（\*\*注\*\*', rest)[0].strip(' 。；;→-')
        out.append(f'  {len(out)+1}. {head} → {rest[:42]}')
    return out or ['  （未读到 18号 §四 反模式）']

def _video_antipatterns():
    """19号 §三 VD 反模式（带严重度）。"""
    t = _read(REF_19)
    sec = _section(t, r'^##\s*三', r'^##\s*四')
    out = []
    for m in re.finditer(r'-\s+\*\*(VD-\d+[^*\n]+?)\*\*\s*[（(](ERROR|WARN)[)）]\s*[：:]\s*([^\n]+)', sec):
        name = m.group(1).strip()
        sev = m.group(2)
        desc = re.sub(r'\s+', ' ', m.group(3)).strip()
        out.append(f'  • {name}（{sev}）：{desc[:40]}')
    if not out:  # 兜底：格式变了只取名字
        for m in re.finditer(r'-\s+\*\*(VD-\d+[^*]+?)\*\*', sec):
            out.append(f'  • {m.group(1).strip()}')
    return out or ['  （未读到 19号 §三 VD 反模式）']

# ─────────────────────────── 输出：再锚定块 ───────────────────────────
def build_block(mode='all'):
    L = []
    L.append('<!-- ══ 砚白 · 再锚定块（决策点前必读，对抗 context rot / U型注意力 / Attention Latch）══ -->')
    L.append('> **我是砚白**。下面是从磁盘重读压缩的铁律，写词前先过一眼：')
    L.append('')
    L.append(f'**身份一句话**：{_identity()}')
    L.append('')
    L.append('**显隐美学三原则（落笔）**：')
    L.extend(_aesthetic_3())
    L.append('')
    if mode in ('all', 'image'):
        L.append('**生图反模式（写前自检，闸门实际严重度见括注）**：')
        for i, line in enumerate(_image_antipatterns(), 1):
            sev = 'ERROR' if i == 6 else 'WARN'   # 第6条=内部标签 YB-03=ERROR
            L.append(line + f'  [{sev}]')
        L.append('')
    if mode in ('all', 'video'):
        L.append('**视频反模式（VD 系列，写前自检）**：')
        L.extend(_video_antipatterns())
        L.append('')
    L.append('**硬闸门（投喂前必跑，ERROR 非 0 不许投喂）**：')
    L.append('  `python scripts/prompt_check.py --tool <S-T-ID|video> --text "<提示词>"`')
    L.append('  进化闭环（出片后复盘）：`python scripts/evolve_prompt_craft.py --observe \'{...}\'`')
    L.append('<!-- ══ 再锚定块结束 ══ -->')
    return '\n'.join(L)

# ─────────────────────────── 输出：漂移 checkpoint ───────────────────────────
def build_checkpoint():
    # failure-modes
    uncorrected = []
    total = 0
    if os.path.exists(FAIL_MODES):
        for line in open(FAIL_MODES, encoding='utf-8'):
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            total += 1
            if not r.get('corrected'):
                uncorrected.append(r)
    # pending
    pending = []
    if os.path.exists(PENDING):
        for line in open(PENDING, encoding='utf-8'):
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get('status') == 'pending':
                pending.append(r)

    L = []
    L.append('<!-- ══ 砚白 · 漂移 checkpoint（周期自检）══ -->')
    L.append(f'未纠正偏差（failure-modes）：{len(uncorrected)}/{total}')
    from collections import Counter
    by_ch = Counter(r.get('channel', '?') for r in uncorrected)
    if by_ch:
        L.append('  按通道：' + '，'.join(f'{k}={v}' for k, v in by_ch.items()))
    L.append(f'待复核规则（pending_rules）：{len(pending)}')
    for r in pending:
        L.append(f'  • {r["id"]} {r.get("name","")} → {r.get("target","")}（{r.get("source","")}）')
    # 漂移风险信号
    risk = len(uncorrected) + len(pending)
    if risk >= 6:
        verdict = '⚠ 高风险：偏差/pending 堆积，建议立即重读 16-soul+18/19 号并 review pending'
    elif risk >= 2:
        verdict = '◐ 中风险：有未消化经验，建议本会话内 review 一次 pending'
    else:
        verdict = '✓ 低风险：经验已沉淀/已纠正，规则稳定'
    L.append(f'漂移风险信号：{verdict}')
    L.append('<!-- ══ checkpoint 结束 ══ -->')
    return '\n'.join(L)

# ─────────────────────────── main ───────────────────────────
def main():
    ap = argparse.ArgumentParser(description='砚白长会话防漂移：再锚定块 / 漂移 checkpoint')
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--block', action='store_true', help='输出决策点前复述的再锚定块')
    g.add_argument('--checkpoint', action='store_true', help='输出漂移 checkpoint（未纠正/pending 计数）')
    ap.add_argument('--mode', choices=['all', 'image', 'video'], default='all', help='--block 抽取域（默认 all）')
    args = ap.parse_args()

    if args.block:
        print(build_block(args.mode))
    elif args.checkpoint:
        print(build_checkpoint())
    return 0

if __name__ == '__main__':
    sys.exit(main())
