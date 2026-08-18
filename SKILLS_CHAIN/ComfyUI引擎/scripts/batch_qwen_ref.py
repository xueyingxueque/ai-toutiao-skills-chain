# -*- coding: utf-8 -*-
"""批量生成 Qwen 参考图 S01-S08（303-2512 工作流，v1.4.3 边界契约注入）"""
import subprocess, json, sys, os

WF = "<COMFYUI_ROOT>/user/default/workflows/1-图像生成/1-文生图/303-2512文生图.json"
PROMPT_DIR = "<ENGINE_ROOT>/vox_full_test/qwen38_v4/提示词包/Qwen参考图"
OUT_DIR = "<ENGINE_ROOT>/vox_full_test/qwen38_v4/参考图"
NEG = "低分辨率，低画质，过度光滑，画面具有AI感，构图混乱，文字模糊，扭曲，多余元素"
SCRIPTS = "<SKILLS_ROOT>/ComfyUI引擎/scripts"

os.makedirs(OUT_DIR, exist_ok=True)

results = {}
for i in range(1, 9):
    name = f"S{i:02d}"
    f = os.path.join(PROMPT_DIR, name + ".txt")
    with open(f, "r", encoding="utf-8") as fh:
        prompt = fh.read().strip()
    overrides = {
        "B站UP（程序员萝卜）": {
            "text": prompt,
            "text_1": NEG,
        }
    }
    cmd = [
        sys.executable, "comfy.py", "run",
        "--workflow", WF,
        "--aspect", "16:9",
        "--overrides", json.dumps(overrides, ensure_ascii=False),
        "--output-dir", OUT_DIR,
        "--timeout", "180",
    ]
    print(f"=== {name} 开始 ===", flush=True)
    try:
        r = subprocess.run(cmd, cwd=SCRIPTS, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=240)
        out = r.stdout
        print(out[-1500:], flush=True)
        if r.stderr:
            print("STDERR:", r.stderr[-800:], flush=True)
        results[name] = {"rc": r.returncode, "out": out[-500:]}
    except subprocess.TimeoutExpired:
        results[name] = {"rc": -1, "out": "TIMEOUT"}
        print(f"{name} TIMEOUT", flush=True)
    print(f"=== {name} 结束 rc={results[name]['rc']} ===", flush=True)

print("ALL_DONE")
for k, v in results.items():
    print(f"{k}: rc={v['rc']}")
