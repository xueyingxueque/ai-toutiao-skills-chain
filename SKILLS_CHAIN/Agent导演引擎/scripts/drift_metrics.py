#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
砚白 · 漂移度量面板（P2 · 2026-08-11）

根因：漂移是静默的（不报错、只衰减）。P0 有闸门、P1 有再锚定块，但"究竟漂没漂、往哪漂"
还靠感觉。本面板把规则执行与经验沉淀量化成可读信号，让衰减在变严重前被看到。

数据源（全确定性，不调模型）：
  • memory/gate_log.jsonl        —— 每次投喂前闸门执行结果（prompt_check 自动写）
  • memory/failure-modes.jsonl   —— 出片偏差 / 用户纠正（evolve 引擎写）
  • scripts/pending_rules.jsonl  —— 待复核规则（进化引擎写）

输出：
  --panel        文本仪表盘（默认）：通过率趋势 / 偏差率 / 纠正率 / 经验堆积 / 漂移信号
  --json         同数据 JSON（接自动化 / 长会话喂回注意力）
  --window N     只看最近 N 天（默认 30）

用法:
  python drift_metrics.py                 # 默认 30 天面板
  python drift_metrics.py --window 7     # 近 7 天
  python drift_metrics.py --json         # 机器可读

设计哲学（16-soul 伏矢 / 防幻觉方案）：智能在架构外。本面板只负责"把磁盘上已经
确定性发生的规则执行与经验，变成可观测的数字"——不新增判断，只量化既有。
"""
import os, re, sys, json, argparse
from datetime import datetime, timedelta
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
MEM_DIR = os.path.join(SKILL_DIR, 'memory')
GATE_LOG = os.path.join(MEM_DIR, 'gate_log.jsonl')
FAIL_MODES = os.path.join(MEM_DIR, 'failure-modes.jsonl')
PENDING = os.path.join(HERE, 'pending_rules.jsonl')

def _load(p):
    if not os.path.exists(p):
        return []
    out = []
    for line in open(p, encoding='utf-8'):
        line = line.strip()
        if line:
            try: out.append(json.loads(line))
            except Exception: pass
    return out

def _parse_ts(s):
    try: return datetime.strptime(s, '%Y-%m-%dT%H:%M')
    except Exception: return None

def build(window=30):
    cutoff = datetime.now() - timedelta(days=window)
    gate = [r for r in _load(GATE_LOG) if (t := _parse_ts(r.get('ts',''))) and t >= cutoff]
    fm = [r for r in _load(FAIL_MODES) if (t := _parse_ts(r.get('ts',''))) and t >= cutoff]
    pending = [r for r in _load(PENDING) if r.get('status') == 'pending']

    # ── 闸门执行趋势 ──
    n_gate = len(gate)
    n_pass = sum(1 for r in gate if r['outcome'] == 'pass')
    n_warn = sum(1 for r in gate if r['outcome'] == 'warn')
    n_err  = sum(1 for r in gate if r['outcome'] == 'error')
    pass_rate = (n_pass + n_warn) / n_gate * 100 if n_gate else 0.0  # 可投喂率（warn 不阻断）
    err_rate = n_err / n_gate * 100 if n_gate else 0.0

    # 按天分桶（最近 window 天，缺数据的天补 0）
    by_day = defaultdict(lambda: {'pass':0,'warn':0,'error':0,'total':0})
    for r in gate:
        d = r['ts'][:10]
        by_day[d][r['outcome']] = by_day[d].get(r['outcome'], 0) + 1
        by_day[d]['total'] += 1

    # ── 偏差经验：区分"运行期偏差(evolve引擎写:有 deviation_type/outcome)"与"知识库存量(旧格式:有 symptom)" ──
    def _is_evolve(r):
        return bool(r.get('deviation_type') or r.get('outcome'))
    evolve_recs = [r for r in fm if _is_evolve(r)]
    legacy_recs = [r for r in fm if not _is_evolve(r)]
    n_fm = len(fm)
    n_corrected = sum(1 for r in evolve_recs if r.get('corrected'))
    corr_rate = n_corrected / len(evolve_recs) * 100 if evolve_recs else 0.0
    by_channel = Counter(r.get('channel', '?') for r in evolve_recs)
    by_outcome = Counter(r.get('outcome', '?') for r in evolve_recs)
    def _type_of(r):
        return r.get('deviation_type') or (r.get('symptom', '')[:14] if r.get('symptom') else '未标注')
    by_type = Counter(_type_of(r) for r in evolve_recs)
    # 运行期未纠正偏差（真实漂移风险；旧知识库存量不计入，避免误报）
    evolve_uncorrected = [r for r in evolve_recs if not r.get('corrected')]

    # ── 漂移综合信号（只用运行期数据，旧知识库不计入） ──
    risk = len(evolve_uncorrected) + len(pending) + (1 if err_rate > 40 else 0)
    if risk >= 6 or err_rate > 60:
        verdict = '⚠ 高风险：运行期偏差/挂起堆积或阻断率偏高，建议立即重读 16-soul+18/19 号 + review pending'
    elif risk >= 2 or err_rate > 20:
        verdict = '◐ 中风险：有未消化经验，本会话 review 一次 pending'
    else:
        verdict = '✓ 低风险：规则稳定、经验已沉淀'

    return {
        'window_days': window,
        'gate': {
            'total': n_gate, 'pass': n_pass, 'warn': n_warn, 'error': n_err,
            'pass_rate': round(pass_rate, 1), 'err_rate': round(err_rate, 1),
            'by_day': dict(sorted(by_day.items())),
        },
        'failure_modes': {
            'total': n_fm, 'evolve': len(evolve_recs), 'legacy': len(legacy_recs),
            'corrected': n_corrected,
            'corr_rate': round(corr_rate, 1),
            'by_channel': dict(by_channel), 'by_outcome': dict(by_outcome),
            'by_type_top': by_type.most_common(5),
            'uncorrected': len(evolve_uncorrected),
        },
        'pending': len(pending),
        'drift_signal': verdict,
    }

def render_panel(d):
    L = []
    L.append('<!-- ══ 砚白 · 漂移度量面板（近 %d 天）══ -->' % d['window_days'])
    g = d['gate']
    L.append('【闸门执行趋势】')
    L.append(f"  总检查 {g['total']} 次 ｜ 可投喂率(pass+warn) {g['pass_rate']}% ｜ 阻断率(error) {g['err_rate']}%")
    if g['by_day']:
        L.append('  按天通过率(pass+warn / total)：')
        for day, c in g['by_day'].items():
            tot = c['total'] or 1
            rate = round((c['pass'] + c['warn']) / tot * 100)
            bar = '█' * int(rate/10) + '░' * (10 - int(rate/10))
            L.append(f"    {day}  {bar} {rate:3d}%  (e={c['error']},w={c['warn']},p={c['pass']})")
    fm = d['failure_modes']
    L.append('')
    L.append('【偏差经验（failure-modes）】')
    L.append(f"  总 {fm['total']} 条 ｜ 运行期 {fm['evolve']} ｜ 知识库存量 {fm['legacy']} ｜ 运行期已纠正 {fm['corrected']} ｜ 纠正率 {fm['corr_rate']}% ｜ 运行期未纠正 {fm['uncorrected']}")
    if fm['by_channel']:
        L.append('  按通道(运行期)：' + '，'.join(f'{k}={v}' for k, v in fm['by_channel'].items()))
    if fm['by_type_top']:
        L.append('  Top 偏差类型(运行期)：' + '；'.join(f'{t}({n})' for t, n in fm['by_type_top']))
    L.append('')
    L.append('【经验堆积】')
    L.append(f"  待复核规则(pending) {d['pending']} 条")
    L.append('')
    L.append(f"【漂移信号】{d['drift_signal']}")
    L.append('<!-- ══ 面板结束 ══ -->')
    return '\n'.join(L)

def main():
    ap = argparse.ArgumentParser(description='砚白漂移度量面板：量化规则执行与经验沉淀趋势')
    ap.add_argument('--window', type=int, default=30, help='只看最近 N 天（默认 30）')
    ap.add_argument('--json', action='store_true', help='输出 JSON（接自动化）')
    args = ap.parse_args()
    d = build(args.window)
    if args.json:
        print(json.dumps(d, ensure_ascii=False, indent=2))
    else:
        print(render_panel(d))
    return 0

if __name__ == '__main__':
    sys.exit(main())
