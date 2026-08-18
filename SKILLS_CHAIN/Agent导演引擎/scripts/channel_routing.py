#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
砚白 · 跨模型路由 + fallback（P2 · 层 D · 2026-08-11）

根因（防幻觉方案 层 D）：通用原则（砚白审美）必须与通道语法（Qwen/H3/Klein/Z-Image）
分离——底座怎么换，闸门不变。本脚本是"题材 → 通道（适配器）→ 底座"的路由表，
底座故障时按 fallback 链自动换，砚白不挂。

与原则层解耦：本脚本【只决定用哪个通道/底座去跑】，规则执行仍走 prompt_check.py
的确定性闸门（通道语法 check + 跨通道原则层 check_yanbai/check_video 一律叠加）。
路由换了，闸门不变。

路由表（ROUTES）：
  每个通道：keywords（命中即推荐） + model（实际底座） + fallback（故障自动换的有序链）
  fallback 设计原则：同题材内可替代、质量降级可接受、最终兜底到最稳的通道。

用法:
  python channel_routing.py --describe "一张写实的东方古风人像，电影质感"
  python channel_routing.py --describe "电影感短视频，缓慢推进镜头" --verbose
  python channel_routing.py --next S-T-02          # 看 Qwen 故障时的 fallback 链
  python channel_routing.py --list                 # 打印整张路由表

退出码 0=正常。
"""
import sys, argparse

# 通道 = 适配器（prompt_check.py CHECKS 已存在），model = 实际底座，fallback = 故障自动换链
ROUTES = {
    'S-T-02': {
        'name': 'Qwen-Image 303', 'model': 'qwen-image',
        'topic': '写实人像 / 东方骨相 / 中文画面 / 高质感 / 电影感生图',
        'keywords': ['写实', '人像', '国风', '古风', '汉服', '东方', '高质', '电影感', '写真',
                     '胶片', '氛围', '骨相', '古装', '水墨', '工笔'],
        'fallback': ['S-T-04', 'S-T-03'],
    },
    'S-T-03': {
        'name': 'Z-Image', 'model': 'z-image',
        'topic': '中文直喂短句 / 快速出图 / 国风意象',
        'keywords': ['快速', '短句', '直喂', '意象', '简单', '一笔', '草图风'],
        'fallback': ['S-T-02'],
    },
    'S-T-04': {
        'name': 'Klein / Flux.2-Klein', 'model': 'klein',
        'topic': '一句话指令 / 概念化 / 风格化 / 词序即权重',
        'keywords': ['概念', '一句话', '风格化', '抽象', '极简', '一句话指令', '氛围感概念'],
        'fallback': ['S-T-02'],
    },
    'S-T-01': {
        'name': 'H3 视频', 'model': 'h3-video',
        'topic': '电影感视频 / 六段式 / 口播 / 产品视频',
        'keywords': ['电影感视频', '口播', '产品视频', '六段', '分镜', '短视频', '宣传片',
                     '运镜', '镜头', '转场', 'vlog'],
        'fallback': ['video-MiniMax', 'video-Kling', 'remotion'],
    },
    'video': {
        'name': '视频通用（MiniMax/Kling/Remotion 抽象）', 'model': 'video-generic',
        'topic': '视频提示词（跨底座通用语法，check_video 适用）',
        'keywords': ['视频', '动态', '动画', 'mv', '预告'],
        'fallback': ['video-MiniMax', 'video-Kling', 'remotion'],
    },
    'remotion': {
        'name': 'Remotion（代码动画）', 'model': 'remotion',
        'topic': '代码驱动动画 / 数据可视化 / 精准运动',
        'keywords': ['代码动画', '数据可视化', '精准', '程序化', '图表动画', 'keyframe'],
        'fallback': ['video-Kling', 'S-T-01'],
    },
}

# 视频子通道（更细的底座，供 S-T-01 / video 的 fallback 展开）
VIDEO_SUB = {
    'video-MiniMax': {'name': 'MiniMax-H3', 'model': 'minimax-h3', 'fallback': ['video-Kling', 'remotion']},
    'video-Kling':   {'name': 'Kling', 'model': 'kling', 'fallback': ['remotion', 'S-T-01']},
}

def recommend(desc, verbose=False):
    """关键词打分 → 首选通道 + fallback 链。返回 dict。"""
    desc = desc or ''
    scores = {}
    for cid, r in ROUTES.items():
        # 视频子通道由 video 通道展开，不单独打分
        if cid in ('video-MiniMax', 'video-Kling'):
            continue
        s = sum(1 for k in r['keywords'] if k in desc)
        if s:
            scores[cid] = s
    if not scores:
        # 无关键词命中 → 默认按题材猜：含"视频/镜头"归视频，否则归最稳的 Qwen
        cid = 'video' if any(w in desc for w in ('视频', '镜头', '运镜', '分镜', '动画')) else 'S-T-02'
        return _pack(cid, desc, reason='无明确关键词，按题材默认路由', verbose=verbose)
    best = max(scores, key=scores.get)
    reason = '关键词命中：' + '、'.join(k for k in ROUTES[best]['keywords'] if k in desc)
    return _pack(best, desc, reason=reason, verbose=verbose)

def _pack(cid, desc, reason='', verbose=False):
    r = ROUTES.get(cid, {})
    chain = [cid] + r.get('fallback', [])
    # 展开视频子通道（video-MiniMax 等）
    expanded = []
    for c in chain:
        if c in ROUTES:
            expanded.append((c, ROUTES[c]['name'], ROUTES[c]['model']))
        elif c in VIDEO_SUB:
            expanded.append((c, VIDEO_SUB[c]['name'], VIDEO_SUB[c]['model']))
    return {
        'recommended': cid,
        'model': r.get('model', '?'),
        'topic': r.get('topic', ''),
        'reason': reason,
        'fallback_chain': expanded,  # [(channel, name, model), ...]
    }

def next_chain(tool):
    """给定当前通道，返回 fallback 链（不含自身）。"""
    if tool in ROUTES:
        chain = ROUTES[tool]['fallback']
    elif tool in VIDEO_SUB:
        chain = VIDEO_SUB[tool]['fallback']
    else:
        return []
    out = []
    for c in chain:
        src = ROUTES.get(c) or VIDEO_SUB.get(c)
        if src:
            out.append((c, src['name'], src['model']))
    return out

def render_rec(rec, verbose):
    L = []
    L.append('<!-- ══ 砚白 · 跨模型路由 ══ -->')
    L.append(f"推荐通道：{rec['recommended']}（底座 {rec['model']}）")
    L.append(f"适用：{rec['topic']}")
    L.append(f"判定：{rec['reason']}")
    L.append('fallback 链（首选故障→依次自动换，砚白不挂）：')
    for i, (c, name, model) in enumerate(rec['fallback_chain']):
        tag = '★首选' if i == 0 else f'  ↳ 兜底{i}'
        L.append(f"  {tag}  {c} ｜ {name} ｜ {model}")
    if verbose:
        L.append('')
        L.append('提示：路由只决定「用哪个底座跑」；规则执行仍走确定性闸门——')
        L.append('  python scripts/prompt_check.py --tool %s --text "<提示词>"' % rec['recommended'])
    L.append('<!-- ══ 路由结束 ══ -->')
    return '\n'.join(L)

def main():
    ap = argparse.ArgumentParser(description='砚白跨模型路由 + fallback：题材→通道→底座，故障自动换')
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--describe', help='自然语言题材描述 → 推荐通道 + fallback 链')
    g.add_argument('--next', help='给定当前通道，输出 fallback 链（不含自身）')
    g.add_argument('--list', action='store_true', help='打印整张路由表')
    ap.add_argument('--verbose', action='store_true', help='附带闸门命令提示')
    args = ap.parse_args()

    if args.list:
        print('<!-- ══ 砚白 · 路由表 ══ -->')
        for cid, r in ROUTES.items():
            print(f"  {cid} ｜ {r['name']} ｜ {r['model']}")
            print(f"    适用：{r['topic']}")
            print(f"    触发词：{','.join(r['keywords'][:6])}…")
            print(f"    fallback：{' → '.join(r['fallback'])}")
        print('  视频子底座：' + '，'.join(f"{k}({v['name']})" for k, v in VIDEO_SUB.items()))
        print('<!-- ══ 路由表结束 ══ -->')
        return 0
    if args.next:
        chain = next_chain(args.next)
        print(f"通道 {args.next} 的 fallback 链：")
        if not chain:
            print('  （无，已是兜底）')
        for i, (c, name, model) in enumerate(chain, 1):
            print(f"  {i}. {c} ｜ {name} ｜ {model}")
        return 0
    if args.describe:
        rec = recommend(args.describe, verbose=args.verbose)
        print(render_rec(rec, args.verbose))
        return 0
    return 0

if __name__ == '__main__':
    sys.exit(main())
