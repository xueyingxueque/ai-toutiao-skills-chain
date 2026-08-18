#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""首尾帧联动拼接脚本
规则（用户确认）：H3 每段第 0 帧 = first_frame 参考图 = 上场尾帧的承接画面，
直接 concat 会出现"同一画面重复一帧"卡顿 → 每段去掉第 0 帧再拼接。
用法：python concat_firstlast.py S01.mp4 S02.mp4 ... -o 成片.mp4
"""
import subprocess, sys, os
from pathlib import Path

def log(m):
    print(m, flush=True)

def main():
    args = [a for a in sys.argv[1:]]
    out = None
    if "-o" in args:
        i = args.index("-o")
        out = args[i+1]
        args = args[:i] + args[i+2:]
    if not args or not out:
        log("用法: python concat_firstlast.py S01.mp4 S02.mp4 ... -o 成片.mp4")
        sys.exit(1)

    inputs = args
    n = len(inputs)
    log(f"[STEP] 输入 {n} 段: {inputs}")
    log(f"[STEP] 规则: 每段去除第 0 帧（=上场尾帧承接画面，防重复帧卡顿）")

    # 构造 filter_complex：每段 trim 去掉第 0 帧 + 音频保留（若有）
    fc_parts = []
    for i in range(n):
        fc_parts.append(f"[{i}:v]trim=start_frame=1,setpts=PTS-STARTPTS[v{i}]")
        fc_parts.append(f"[{i}:a]anull[a{i}]")  # 音频原样（无音频的段 anull 兼容）
    # concat
    vins = "".join(f"[v{i}]" for i in range(n))
    ains = "".join(f"[a{i}]" for i in range(n))
    fc_parts.append(f"{vins}{ains}concat=n={n}:v=1:a=1[vout][aout]")
    fc = ";".join(fc_parts)

    cmd = ["ffmpeg", "-y"]
    for f in inputs:
        cmd += ["-i", f]
    cmd += ["-filter_complex", fc, "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k", out]
    log(f"[CMD] ffmpeg 拼接（去每段首帧）: {out}")
    rc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if rc.returncode != 0:
        # 有的段可能无音频 → 降级为只拼视频
        log(f"[WARN] 带音频拼接失败（可能某段无音轨），降级为仅视频拼接: {rc.stderr[-300:]}")
        fc2 = ";".join(
            [f"[{i}:v]trim=start_frame=1,setpts=PTS-STARTPTS[v{i}]" for i in range(n)] +
            [f"{''.join(f'[v{i}]' for i in range(n))}concat=n={n}:v=1:a=0[vout]"]
        )
        cmd2 = ["ffmpeg", "-y"]
        for f in inputs:
            cmd2 += ["-i", f]
        cmd2 += ["-filter_complex", fc2, "-map", "[vout]",
                 "-c:v", "libx264", "-preset", "medium", "-crf", "18", out]
        rc = subprocess.run(cmd2, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if rc.returncode != 0:
            log(f"[ERROR] 拼接失败: {rc.stderr[-500:]}")
            sys.exit(1)
        log(f"[OK] 降级成功（仅视频）: {out}")
    else:
        log(f"[OK] 拼接完成: {out}")

    # 验证
    p = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", out],
                       capture_output=True, text=True)
    import json
    d = json.loads(p.stdout)
    log(f"[VERIFY] 成片时长: {round(float(d['format']['duration']),1)}s")

if __name__ == "__main__":
    main()
