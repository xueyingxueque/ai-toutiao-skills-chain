#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三轨混音脚本：口播（TTS）+ BGM + SFX
BGM 两种模式：
  h3（默认）：用 H3 每段自带音轨（overall_soundscape 音效 + non_diegetic_music BGM，
              音效与画面动效天然同步）——零外部依赖兜底
  library：从 BGM 库选曲（--bgm-track 指定），情绪更精准（需音频素材库有素材）
SFX：--sfx 时间码插入（从 SFX 库选，补强 H3 音轨不足）
口播响时 BGM 自动闪避（sidechaincompress），口播停（无台词镜）BGM/音效正常音量。

用法：
# H3 模式（零依赖）
python mix_audio.py --videos S01.mp4,S02.mp4... --voice 配音_对齐.wav \
  --final-video 成片_无音.mp4 --durations 8,6,7,5,6,4,5,5 --silent S05 --out 成片_混音.mp4
# 库选曲模式（BGM 用素材库，SFX 时间码插入）
python mix_audio.py --voice 配音_对齐.wav --final-video 成片_无音.mp4 \
  --durations 8,6,7,5,6,4,5,5 --bgm-track 音频素材库/BGM/昂扬/rising.mp3 \
  --sfx "5.5,SFX/印章/stamp.wav,0.8;37.5,SFX/转场/whoosh.wav,0.6" --out 成片_混音.mp4
（--videos=各镜 H3 视频，提取音轨做 BGM/SFX；--final-video=concat_firstlast 拼接好的无音成片）
"""
import argparse, json, subprocess, sys
from pathlib import Path

def log(m):
    print(m, flush=True)

def probe(f):
    p = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(f)],
                       capture_output=True, text=True)
    return json.loads(p.stdout)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--videos", default="", help="各镜 H3 视频，逗号分隔（h3 模式提取音轨做 BGM）")
    ap.add_argument("--voice", required=True, help="对齐口播音轨（dub_align 输出）")
    ap.add_argument("--final-video", required=True, help="拼接好的无音成片（concat_firstlast 输出）")
    ap.add_argument("--durations", required=True, help="每镜时长，逗号分隔")
    ap.add_argument("--silent", default="", help="无台词镜，逗号分隔（这些镜 BGM 不闪避、正常音量）")
    ap.add_argument("--bgm-track", default="", help="BGM 库选曲路径（库选曲模式；留空=H3 音轨模式）")
    ap.add_argument("--sfx", default="", help="SFX 插入：\"时间码,文件路径,音量;...\"（可多组，分号分隔）")
    ap.add_argument("--bgm-vol", type=float, default=0.35, help="BGM 底音量")
    ap.add_argument("--duck-db", type=float, default=-6.0, help="口播时 BGM 闪避量（dB）")
    ap.add_argument("--loudness", type=float, default=-16.0, help="整体响度目标（LUFS，默认 -16 双栈规范；无台词镜传 -18）")
    ap.add_argument("-o", "--out", required=True, help="输出混音成品（视频+三轨音频）")
    args = ap.parse_args()

    videos = args.videos.split(",") if args.videos else []
    durations = [float(x) for x in args.durations.split(",")]
    silent = set(x.strip() for x in args.silent.split(",") if x.strip())
    total_dur = sum(durations)

    work = Path(args.out).parent
    # 1. 构建 BGM 轨：库选曲模式 or H3 音轨模式
    if args.bgm_track:
        bgm_src = args.bgm_track
        # 裁剪到总时长（库选曲需适配片长）
        bgm_all = work / "bgm_track.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", bgm_src,
                        "-t", f"{total_dur}", "-c:a", "pcm_s16le", str(bgm_all)], check=True)
        log(f"[1] BGM 库选曲: {bgm_src}（裁剪到 {total_dur}s）")
    else:
        if not videos:
            log("[ERROR] 库选曲模式需 --bgm-track；或 H3 模式需 --videos")
            sys.exit(1)
        if len(videos) != len(durations):
            log(f"[ERROR] 视频数 {len(videos)} != 镜长数 {len(durations)}")
            sys.exit(1)
        bgm_parts = []
        for i, (vid, dur) in enumerate(zip(videos, durations)):
            tag = f"B{i+1:02d}"
            wav = work / f"bgm_{tag}.wav"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vid,
                            "-vn", "-c:a", "pcm_s16le", str(wav)], check=True)
            bgm_parts.append(wav)
        cfile = work / "bgm_concat.txt"
        cfile.write_text("\n".join(f"file '{p.name}'" for p in bgm_parts), encoding="utf-8")
        bgm_all = work / "bgm_all.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                        "-i", str(cfile), "-c", "copy", str(bgm_all)], check=True)
        log(f"[1] BGM 轨已拼接: {bgm_all}（{len(videos)} 镜 H3 音轨）")

    # 2. SFX 时间码插入（从 SFX 库选，补强 H3 音轨不足）
    sfx_fc = ""
    sfx_inputs = []
    if args.sfx:
        sfx_items = [s.strip() for s in args.sfx.split(";") if s.strip()]
        for j, item in enumerate(sfx_items):
            parts = [p.strip() for p in item.split(",")]
            t, fpath = float(parts[0]), parts[1]
            vol = float(parts[2]) if len(parts) > 2 else 0.8
            if not Path(fpath).exists():
                log(f"[WARN] SFX 文件不存在，跳过: {fpath}")
                continue
            sfx_inputs.append(("-i", str(fpath)))
            # 时长不超全片
            sfx_fc += f"[{2+j}:a]adelay={int(t*1000)}|{int(t*1000)},volume={vol}[s{j}];"
        log(f"[1.5] SFX 插入 {len(sfx_items)} 组（时间码对齐）")

    # 3. 混音：BGM + 口播 + SFX，口播时 BGM 闪避
    voice = args.voice
    vol = args.bgm_vol
    duck = 10 ** (args.duck_db / 20)  # dB → 线性
    # 侧链：口播 asplit → 一路闪避 BGM，一路进 amix
    sidechain = (
        f"[1:a]asplit=2[v1][v2];"
        f"[0:a]volume={vol}[bgm];"
        f"[bgm][v2]sidechaincompress=threshold=0.02:ratio=20:attack=20:release=350[ducked]"
    )
    if sfx_fc:
        # BGM(ducked) + 口播(v1) + 各 SFX(sj) → amix
        sfx_mix_ins = "".join(f"[s{j}]" for j in range(len(sfx_items)) if sfx_items)
        n_total = 2 + len([s for s in sfx_items if s])
        fc = (
            f"{sfx_fc}"
            f"{sidechain};"
            f"[ducked][v1]{sfx_mix_ins}amix=inputs={n_total}:normalize=0,alimiter=limit=0.95[out]"
        )
    else:
        fc = f"{sidechain};[ducked][v1]amix=inputs=2:normalize=0,alimiter=limit=0.95[out]"
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-i", str(bgm_all), "-i", voice]
    for s in sfx_inputs:
        cmd += [s[0], s[1]]
    cmd += ["-filter_complex", fc, "-map", "[out]", "-c:a", "pcm_s16le", str(work / "mix_audio.wav")]
    rc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if rc.returncode != 0:
        log(f"[ERROR] 混音失败: {rc.stderr[-500:]}")
        sys.exit(1)
    log(f"[2] 混音完成（BGM 底音量 {vol}，口播闪避 {args.duck_db}dB）")

    # 2.5 响度归一（双栈规范 · True Peak ≤ -1dBTP）
    luf = args.loudness
    wav_raw = work / "mix_audio.wav"
    wav_norm = work / "mix_audio_norm.wav"
    norm = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav_raw),
            "-af", f"loudnorm=I={luf}:TP=-1.0:LRA=11", "-c:a", "pcm_s16le", str(wav_norm)]
    rc3 = subprocess.run(norm, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if rc3.returncode != 0:
        log(f"[WARN] loudnorm 失败，用原始混音轨: {rc3.stderr[-200:]}")
        wav_norm = wav_raw
    else:
        log(f"[2.5] 响度归一到 {luf} LUFS（True Peak ≤ -1dBTP）")
        wav_raw.unlink(missing_ok=True)
        wav_norm.rename(wav_raw)

    # 3. 合成成片：拼接好的成片视频 + 混音轨
    cmd2 = ["ffmpeg", "-y", "-loglevel", "error",
            "-i", args.final_video, "-i", str(work / "mix_audio.wav"),
            "-map", "0:v", "-map", "1:a",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", args.out]
    rc2 = subprocess.run(cmd2, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if rc2.returncode != 0:
        log(f"[ERROR] 合成成片失败: {rc2.stderr[-500:]}")
        sys.exit(1)
    d = probe(args.out)
    log(f"[OK] 成片完成: {args.out}（{round(float(d['format']['duration']),1)}s）")

if __name__ == "__main__":
    main()
