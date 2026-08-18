#!/usr/bin/env python3
"""ComfyUI引擎 · 调优引擎 — 启动档/量化库/加速栈 + 自动降级链 + 基线入库 tuning_profile.json。
用法:
  tune.py suggest --model wan2.2_i2v
  tune.py record --model wan2.2_i2v --elapsed 250 --vram 11.7 --quant q4 --accel teacache --res 832x480
  tune.py degrade --model wan2.2_i2v --reason OOM
  tune.py show
"""
import argparse, json, os, sys

PROFILE = os.path.join(os.path.dirname(__file__), "..", "assets", "tuning_profile.json")

# 启动档（本机已验证 / 待实测标注）
# 注意：本机真实启动统一走 launch_comfyui.ps1（参数已固化），以下 STARTUP 仅为 tune.py suggest 的参考档，
# 统一采用 2026-08-10 定稿的 --use-pytorch-cross-attention（黑图真凶 sage 已弃用）。
STARTUP = {
    "flux":  {"args": "--use-pytorch-cross-attention --cache-lru 1 --reserve-vram 1", "note": "Qwen-Image 生图（pytorch SDPA 定稿）"},
    "video": {"args": "--use-pytorch-cross-attention --reserve-vram 2", "note": "Wan2.2/VACE（禁 --lowvram）"},
    "sdxl":  {"args": "--use-pytorch-cross-attention --cache-lru 1 --reserve-vram 1", "note": "SDXL 日常"},
    "batch": {"args": "--use-pytorch-cross-attention --cache-lru 4", "note": "批量"},
}
# 量化库（2026 矩阵）
QUANTS = ["gguf", "int8_convrot", "nvfp4", "fp8_scaled", "svdq-int4"]
# 加速栈（按顺序叠加）
ACCEL_CHAIN = ["teacache", "sage", "torch_compile", "async_offload"]  # async_offload 待验证
# OOM 降级链
DEGRADE_CHAIN = ["normalvram", "reserve-vram", "lowvram", "novram"]

def load():
    if os.path.exists(PROFILE):
        with open(PROFILE, encoding="utf-8") as f:
            return json.load(f)
    return {"baselines": {}, "degrade_history": []}

def save(prof):
    os.makedirs(os.path.dirname(PROFILE), exist_ok=True)
    with open(PROFILE, "w", encoding="utf-8") as f:
        json.dump(prof, f, ensure_ascii=False, indent=2)

def cmd_suggest(a):
    prof = load()
    base = prof["baselines"].get(a.model)
    print(json.dumps({
        "model": a.model,
        "profile": base.get("profile", {}) if base else {"startup": "video" if "wan" in a.model or "h3" in a.model else "sdxl"},
        "quant_candidates": QUANTS,
        "accel_chain": ACCEL_CHAIN,
        "baseline": base,
    }, ensure_ascii=False))

def cmd_record(a):
    prof = load()
    prof["baselines"][a.model] = {
        "profile": {"startup": a.startup or "sdxl", "quant": a.quant, "accel": a.accel.split(",") if a.accel else []},
        "baseline": {"elapsed_s": a.elapsed, "vram_peak_gb": a.vram, "frames": a.frames, "res": a.res},
        "updated": __import__("datetime").datetime.now().isoformat(timespec="minutes"),
    }
    save(prof)
    print(json.dumps({"status": "ok", "model": a.model, "written": PROFILE}, ensure_ascii=False))

def cmd_degrade(a):
    prof = load()
    cur = prof["baselines"].get(a.model, {}).get("profile", {}).get("startup")
    nxt = None
    if cur in DEGRADE_CHAIN:
        i = DEGRADE_CHAIN.index(cur)
        nxt = DEGRADE_CHAIN[i + 1] if i + 1 < len(DEGRADE_CHAIN) else "novram"
    hist = prof.setdefault("degrade_history", [])
    hist.append({"ts": __import__("datetime").datetime.now().isoformat(timespec="minutes"),
                 "model": a.model, "reason": a.reason, "from": cur, "to": nxt})
    save(prof)
    print(json.dumps({"status": "ok", "suggested_next": nxt,
                      "advice": f"已降级到 {nxt or 'novram'}；仍 OOM 则换量化（Q4/GGUF）+ 降分辨率"}, ensure_ascii=False))

def cmd_show(a):
    print(json.dumps(load(), ensure_ascii=False, indent=2))

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("suggest"); s.add_argument("--model", required=True)
    r = sub.add_parser("record"); r.add_argument("--model", required=True); r.add_argument("--elapsed", type=float)
    r.add_argument("--vram", type=float); r.add_argument("--quant"); r.add_argument("--accel")
    r.add_argument("--res"); r.add_argument("--frames", type=int); r.add_argument("--startup")
    d = sub.add_parser("degrade"); d.add_argument("--model", required=True); d.add_argument("--reason")
    sub.add_parser("show")
    a = p.parse_args()
    globals()[f"cmd_{a.cmd}"](a)
