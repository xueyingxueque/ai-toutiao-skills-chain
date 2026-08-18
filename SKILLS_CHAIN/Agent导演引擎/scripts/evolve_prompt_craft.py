#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
砚白自我进化引擎 — 写提示词能力的持续迭代闭环（2026-08-11 新增）

根因：砚白能力若"养在模型里"会随上下文腐化、随底座更换而漂移、随会话结束而丢失。
解法：把"观察 → 归因 → 提规则 → 回归 → 沉淀"全搬到磁盘，模型只当无状态执行器。

映射业界范式（全在磁盘、非写权重）：
  Reflexion    失败 → 写结构化教训 → 下次带 lesson（failure-modes.jsonl）
  Voyager      验证过的规则进"技能库" → 越用越强（prompt_check.py 闸门）
  Mem0         ADD/UPDATE/DELETE/NOOP + 来源/置信（provenance）
  Production   观察 → 程序性规则（promotion），规则前置注入
  Hermes       经验 → 技能 → 改进 → 沉淀（daily log / 伏矢）

防幻觉/防误判双保险：
  ① 提议的规则【不自动生效】，进 pending_rules.jsonl 待复核 + 回归通过才入闸门；
  ② 每条经验带 source/ts/confidence/corrected，可回滚可追溯；
  ③ 提规则后必须跑评测集回归（prompt_eval_set.jsonl），正例误杀即拒收。

用法:
  # 记录一次观察（出片失败/用户纠正/自审次优）
  python evolve_prompt_craft.py --observe-file obs.json
  python evolve_prompt_craft.py --observe '{"channel":"video","outcome":"fail","deviation_type":"新:转场无动机","deviation":"转场切换生硬","user_note":"这里转得太突兀","source":"user-feedback"}'

  # 跑评测集回归（CI 门禁：正例不能误杀、反例必须抓）
  python evolve_prompt_craft.py --regress

  # 列出待复核的提议规则
  python evolve_prompt_craft.py --pending

  # 周期自动 review：按 staleness 给 pending 打分，输出 promote/驳回 建议
  python evolve_prompt_craft.py --review-pending

  # 人工复核通过后，把提议沉淀进宪法（写进 18/19 号 markdown；代码编辑提示另打印）
  python evolve_prompt_craft.py --promote <pending_id>

退出码: 0=正常 1=回归失败（有正例被误杀） 2=参数/IO 错误
"""
import sys, os, re, json, argparse, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
MEM_DIR = os.path.join(SKILL_DIR, 'memory')
FAIL_MODES = os.path.join(MEM_DIR, 'failure-modes.jsonl')
DECISION_CARDS = os.path.join(MEM_DIR, 'decision-cards.jsonl')
PENDING = os.path.join(HERE, 'pending_rules.jsonl')
EVAL_SET = os.path.join(HERE, 'prompt_eval_set.jsonl')
CHECK_SCRIPT = os.path.join(HERE, 'prompt_check.py')
REF_18 = os.path.join(SKILL_DIR, 'references', '18-yanbai-prompt-craft.md')
REF_19 = os.path.join(SKILL_DIR, 'references', '19-yanbai-video-prompt-craft.md')

# 已知偏差类型 → 映射到的原则 id（已知规律直接归因；"新:" 前缀=待蒸馏的新规律）
KNOWN_TYPES = {
    'YB-01': '18号 §四 反模式1 果词承重',
    'YB-02': '18号 §四 反模式2 抽象开头缺锚点',
    'YB-03': '18号 §四 反模式3 内部情绪标签',
    'YB-04': '18号 §五 审美闸 显隐藏点',
    'YB-05': '18号 §二 东方骨相',
    'YB-06': '18号 §五 审美闸 屏幕可观察性',
    'VD-01': '19号 视频反模式1 旁白代运镜',
    'VD-02': '19号 视频反模式2 运镜无因',
    'VD-03': '19号 视频反模式3 声画脱节',
    'VD-04': '19号 视频反模式4 节奏平',
    'VD-05': '19号 视频反模式5 时长堆砌',
}

def _append_jsonl(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'a', encoding='utf-8') as f:
        f.write(json.dumps(obj, ensure_ascii=False) + '\n')

def _load_jsonl(path):
    if not os.path.exists(path):
        return []
    out = []
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                try: out.append(json.loads(line))
                except Exception: pass
    return out

def run_check(channel, prompt):
    """跑 prompt_check.py，返回 (exit_code, stdout)。"""
    r = subprocess.run([sys.executable, CHECK_SCRIPT, '--tool', channel, '--text', prompt],
                       capture_output=True, text=True, encoding='utf-8')
    return r.returncode, r.stdout + r.stderr

# ─────────────────────────── 观察记录 ───────────────────────────
def observe(obs):
    ts = obs.get('ts') or _now()
    channel = obs.get('channel', 'yanbai')
    outcome = obs.get('outcome', 'pass')  # pass|fail|partial
    dtype = obs.get('deviation_type', '')
    deviation = obs.get('deviation', '')
    user_note = obs.get('user_note', '')
    source = obs.get('source', 'self-review')  # user-feedback|self-review|eval
    intent = obs.get('intent', '')
    produced = obs.get('produced_prompt', '')

    # 1) 结构化记录（带 provenance）
    rec = {
        'ts': ts, 'channel': channel, 'intent': intent,
        'outcome': outcome, 'deviation_type': dtype, 'deviation': deviation,
        'user_note': user_note, 'source': source, 'confidence': obs.get('confidence', 0.6),
        'corrected': False,
    }
    _append_jsonl(FAIL_MODES, rec)

    print(f"[记录] failure-modes +1  (outcome={outcome}, type={dtype or '—'}, source={source})")

    # 2) 用户明确纠正 / 误判 → 标 corrected（防错规则污染）
    if source == 'user-feedback' and re.search(r'(不是|误判|错|其实|已修复|不是你)', user_note):
        # 在既有 failure-modes / decision-cards 中找相似 type 标记 corrected
        _mark_corrected(dtype)
        print(f"[纠正] 检测到用户纠偏信号，已将相似 '{dtype}' 记录标记 corrected=True")

    # 3) 新规律 → 提规则进 pending（不自动生效）
    if outcome in ('fail', 'partial') and dtype.startswith('新:'):
        new_name = dtype[2:].strip()
        proposal = {
            'id': _gen_id(), 'ts': ts, 'channel': channel,
            'name': new_name, 'deviation': deviation, 'user_note': user_note,
            'source': source, 'status': 'pending',
            'target': 'video' if channel in ('video', 'S-T-01') else 'yanbai',
            'draft_principle': obs.get('draft_principle', f'[待蒸馏] {new_name}：{deviation}'),
            'severity': obs.get('severity', 'warn'),
        }
        _append_jsonl(PENDING, proposal)
        print(f"[提议] 新规律 '{new_name}' → pending_rules.jsonl (id={proposal['id']})，待复核+回归")
        # 立即跑回归基线，暴露当前闸门是否已有误杀
        _regress(quiet=True)
        return 0

    # 已知规律 → 提示映射到哪条原则
    if dtype in KNOWN_TYPES:
        print(f"[归因] 命中已知原则：{KNOWN_TYPES[dtype]}")
    elif outcome in ('fail', 'partial'):
        print(f"[归因] 偏差类型 '{dtype}' 未映射到已知原则 → 建议人工判定是否升为新规律（deviation_type 加 '新:' 前缀再 observe）")
    return 0

def _now():
    from datetime import datetime
    return datetime.now().strftime('%Y-%m-%dT%H:%M')

def _gen_id():
    import time
    return 'PR' + str(int(time.time()))[-7:]

def _mark_corrected(dtype):
    # 轻量：在 failure-modes 中把同 type 的未 corrected 记录标 corrected
    rows = _load_jsonl(FAIL_MODES)
    changed = 0
    for r in rows:
        if r.get('deviation_type') == dtype and not r.get('corrected'):
            r['corrected'] = True
            r['correction'] = '用户纠偏：标注为误判/非本因'
            changed += 1
    if changed:
        with open(FAIL_MODES, 'w', encoding='utf-8') as f:
            for r in rows: f.write(json.dumps(r, ensure_ascii=False) + '\n')
    # decision-cards 同样处理（按 rule_extracted 模糊匹配）
    drows = _load_jsonl(DECISION_CARDS)
    dch = 0
    for r in drows:
        if dtype in str(r.get('rule_extracted', '')) and not r.get('corrected'):
            r['corrected'] = True
            r['correction'] = '用户纠偏：标注为误判/非本因'
            dch += 1
    if dch:
        with open(DECISION_CARDS, 'w', encoding='utf-8') as f:
            for r in drows: f.write(json.dumps(r, ensure_ascii=False) + '\n')
    print(f"[纠正] failure-modes 标 corrected {changed} 条 / decision-cards {dch} 条")

# ─────────────────────────── 回归门禁 ───────────────────────────
def _regress(quiet=False):
    cases = _load_jsonl(EVAL_SET)
    if not cases:
        print('[回归] 评测集为空'); return True
    fails = 0
    for i, c in enumerate(cases, 1):
        ch, expect, prompt = c['channel'], c.get('expect', 'pass'), c['prompt']
        code, _ = run_check(ch, prompt)
        # 正例 = 无 ERROR（exit 0 或 2 均可；WARN 不阻断，不算误杀）
        ok = (expect == 'pass' and code in (0, 2)) or (expect == 'warn' and code == 2) or (expect == 'error' and code == 1)
        if not ok:
            fails += 1
            if not quiet:
                print(f"  ✗ 用例{i} [{ch}] 期望 {expect} 实得 exit={code} → 误杀/漏抓！")
        elif not quiet:
            print(f"  ✓ 用例{i} [{ch}] 期望 {expect} 实得 exit={code}")
    if fails:
        print(f"[回归] ❌ 失败 {fails}/{len(cases)}（有正例误杀或反例漏抓）")
        return False
    print(f"[回归] ✅ 全过 {len(cases)}/{len(cases)}")
    return True

# ─────────────────────────── pending / promote ───────────────────────────
def list_pending():
    rows = _load_jsonl(PENDING)
    if not rows:
        print('[pending] 无待复核规则'); return
    for r in rows:
        print(f"  • {r['id']} [{r['status']}] {r['name']} → {r['target']} | {r.get('draft_principle','')[:60]}")

def review_pending():
    """周期自动 review：按 staleness(age+观察频次+置信) 给 pending 打分排序，
    输出建议 promote / 驳回 / 观察 清单。改规则不自动生效——只给建议，人工裁决。"""
    from datetime import datetime
    rows = [r for r in _load_jsonl(PENDING) if r.get('status') == 'pending']
    if not rows:
        print('[review] 无待复核规则'); return
    now = datetime.now()
    # 统计 failure-modes 中同源偏差出现次数（观察频次 → 越常被验证越该升规则）
    fm = _load_jsonl(FAIL_MODES)
    type_hits = {}
    for r in fm:
        t = r.get('deviation_type', '')
        if t.startswith('新:'):
            type_hits[t[2:].strip()] = type_hits.get(t[2:].strip(), 0) + 1
    scored = []
    for r in rows:
        ts = r.get('ts', '')
        try:
            age_days = (now - datetime.strptime(ts, '%Y-%m-%dT%H:%M')).days
        except Exception:
            age_days = 0
        conf = r.get('confidence', 0.6)
        name = r.get('name', '')
        freq = type_hits.get(name, 0)
        # 评分：频次权重最高（被反复观察=真规律），其次置信，再次 age（久未决=该清）
        score = freq * 2.0 + conf + min(age_days, 30) * 0.05
        verdict = 'promote' if (freq >= 1 and conf >= 0.6) else ('observe' if age_days < 14 else 'expire')
        scored.append((score, r, freq, age_days, verdict))
    scored.sort(reverse=True)
    print('[review] 周期自动 review（仅建议，规则不自动生效，需人工 --promote）：')
    for score, r, freq, age_days, verdict in scored:
        tag = {'promote': '✓ 建议沉淀', 'observe': '◐ 继续观察', 'expire': '✗ 久未验证建议驳回'}[verdict]
        print(f"  {tag} | {r['id']} {r['name']} → {r['target']} | 频次={freq} 置信={r.get('confidence',0.6)} 龄={age_days}天 分={score:.2f}")
        if verdict == 'promote':
            print(f"        → python evolve_prompt_craft.py --promote {r['id']}")

def promote(pid):
    rows = _load_jsonl(PENDING)
    hit = [r for r in rows if r['id'] == pid]
    if not hit:
        print(f"[promote] 未找到 {pid}"); return 2
    r = hit[0]
    if r['status'] != 'pending':
        print(f"[promote] {pid} 状态={r['status']}，跳过"); return 2
    # 先回归，确保当前闸门没坏
    if not _regress(quiet=True):
        print(f"[promote] ⚠ 回归未过，拒绝沉淀（先修闸门再 promote）"); return 1
    # 写进宪法 markdown（安全：文本文档）
    target_ref = REF_19 if r['target'] == 'video' else REF_18
    line = f"- **{r['name']}**（{'ERROR' if r['severity']=='error' else 'WARN'}）：{r.get('draft_principle','')}"
    with open(target_ref, encoding='utf-8') as f:
        txt = f.read()
    # 挂到"反模式/专项"段之后（简单追加到文件尾的"待蒸馏区"，由人工归位）
    marker = '## 待蒸馏规律（进化引擎沉淀，人工归位）'
    if marker not in txt:
        txt = txt.rstrip() + f"\n\n{marker}\n"
    txt = txt.rstrip() + f"\n{line}  _(来源 {r['source']} {r['ts']}，promote {pid})_\n"
    with open(target_ref, 'w', encoding='utf-8') as f:
        f.write(txt)
    r['status'] = 'promoted'
    with open(PENDING, 'w', encoding='utf-8') as f:
        for x in rows: f.write(json.dumps(x, ensure_ascii=False) + '\n')
    print(f"[promote] ✅ 规则 '{r['name']}' 已沉淀进 {os.path.basename(target_ref)}")
    print(f"[promote] 如需模型无关硬阻断，请人工把对应正则加入 prompt_check.py 的 check_yanbai/check_video（见 19号 §待蒸馏规律）")
    return 0

def main():
    ap = argparse.ArgumentParser(description='砚白自我进化引擎：观察→归因→提规则→回归→沉淀')
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--observe-file', help='观察记录 JSON 文件路径')
    g.add_argument('--observe', help='观察记录 JSON 字符串')
    g.add_argument('--regress', action='store_true', help='跑评测集回归门禁')
    g.add_argument('--pending', action='store_true', help='列出待复核提议规则')
    g.add_argument('--review-pending', action='store_true', help='周期自动 review：按 staleness 打分，给 promote/驳回 建议')
    g.add_argument('--promote', help='把 pending 规则沉淀进宪法（传 pending id）')
    args = ap.parse_args()

    if args.regress:
        return 0 if _regress() else 1
    if args.pending:
        list_pending(); return 0
    if args.review_pending:
        review_pending(); return 0
    if args.promote:
        return promote(args.promote)
    # observe
    if args.observe_file:
        with open(args.observe_file, encoding='utf-8') as f:
            obs = json.load(f)
    else:
        obs = json.loads(args.observe)
    return observe(obs)

if __name__ == '__main__':
    sys.exit(main())
