#!/usr/bin/env python3
"""ComfyUI引擎 · 工作流索引器 — 契约式：workflow JSON 即契约，扫描出 READY/NEED_PLUGIN/NEED_MODEL/BLOCKED。
用法:
  gen_workflow_index.py [--dir <COMFYUI_ROOT>/user/default/workflows] [--out workflow_index.json]
仅用 stdlib；若 ComfyUI 在线则实时查 /object_info，否则用缓存 object_info_nodes.json。
自动跳过 ComfyUI 自身文件（.index.json / Unsaved Workflow.json）。
"""
import argparse, json, os, sys, urllib.request

SERVER = os.environ.get("COMFY_URL", "http://127.0.0.1:8188")
DEFAULT_DIR = r"<COMFYUI_ROOT>/user/default/workflows"
SKIP_FILES = {".index.json", "Unsaved Workflow.json"}
OBJ_CACHE = r"<ENGINE_ROOT>/comfy_scan/object_info_nodes.json"  # 既有权威缓存（3445 节点）

LOADER_MODEL_KEYS = {
    "CheckpointLoaderSimple": "ckpt_name", "UNETLoader": "unet_name", "DiffusionModelLoader": "model_name",
    "CLIPLoader": "clip_name", "VAELoader": "vae_name", "LoraLoader": "lora_name",
    "LoraLoaderModelOnly": "lora_name", "LoadImage": "image", "LoadVideo": "video",
}
VIRTUAL_NODES = {"Reroute", "PrimitiveNode", "Note", "MarkdownNote", "GetNode", "SetNode", "GroupNode"}

# 节点类型 → models/ 子目录映射（2026-08-09 修复：原实现把「工作流引用模型」直接当「缺失模型」，
# 从不查磁盘——导致 305_h3_全能参考 等模型齐全的工作流永远标 NEED_MODEL）
MODELS_ROOT = os.environ.get("COMFY_MODELS", r"<COMFYUI_ROOT>/models")
MODEL_DIR_MAP = {
    "UNETLoader": "diffusion_models", "DiffusionModelLoader": "diffusion_models",
    "CheckpointLoaderSimple": "checkpoints",
    "CLIPLoader": "text_encoders",
    "VAELoader": "vae",
    "LoraLoader": "loras", "LoraLoaderModelOnly": "loras",
    "LoadImage": "input", "LoadVideo": "input",
}

def model_missing(model_file, node_type):
    """按节点类型映射 models 子目录查磁盘；未知类型全目录兜底。文件存在 = 不算缺失。"""
    sub = MODEL_DIR_MAP.get(node_type)
    if sub and os.path.exists(os.path.join(MODELS_ROOT, sub, model_file)):
        return False
    for root, _, files in os.walk(MODELS_ROOT):
        if model_file in files:
            return False
    return True

def load_object_info():
    try:
        with urllib.request.urlopen(f"{SERVER}/object_info", timeout=20) as r:
            return json.loads(r.read().decode())
    except Exception:
        if os.path.exists(OBJ_CACHE):
            with open(OBJ_CACHE, encoding="utf-8") as f:
                return json.load(f)
        return {}

def classify_wf(path):
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    is_api = "nodes" not in raw
    nodes = raw.get("nodes", [])
    # 收集必需节点（虚拟节点/子图占位排除）
    req_types = set()
    for n in nodes:
        t = n.get("type", "")
        if t in VIRTUAL_NODES or t.startswith("__") or "-" in t:
            continue
        req_types.add(t)
    # 收集必需模型文件（带节点类型，供磁盘存在性检查）
    req_models = {}
    for n in nodes:
        t = n.get("type", "")
        if t in LOADER_MODEL_KEYS and n.get("widgets_values"):
            v = n["widgets_values"][0]
            if isinstance(v, str) and v and not v.startswith("$"):
                req_models[v] = t
    return {"api_format": is_api, "node_types": sorted(req_types),
            "model_deps": req_models, "models": sorted(req_models.keys())}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dir", default=DEFAULT_DIR)
    p.add_argument("--out", default="workflow_index.json")
    a = p.parse_args()
    obj = load_object_info()
    index = {"scanned_dir": a.dir, "server_object_info": bool(obj), "workflows": []}
    n_ready = n_p = n_m = n_blocked = 0
    for root, _, files in os.walk(a.dir):
        for fn in sorted(files):
            if not fn.endswith(".json"):
                continue
            if fn in SKIP_FILES:
                continue
            path = os.path.join(root, fn)
            try:
                info = classify_wf(path)
            except Exception as e:
                info = {"api_format": None, "node_types": [], "models": [], "parse_error": str(e)}
            missing_nodes = [t for t in info.get("node_types", []) if t and t not in obj]
            missing_models = [m for m, t in info.get("model_deps", {}).items() if model_missing(m, t)]
            if missing_nodes and missing_models:
                state, n_blocked = "BLOCKED", n_blocked + 1
            elif missing_nodes:
                state, n_p = "NEED_PLUGIN", n_p + 1
            elif missing_models:
                state, n_m = "NEED_MODEL", n_m + 1
            else:
                state, n_ready = "READY", n_ready + 1
            index["workflows"].append({
                "name": fn, "path": path, "state": state,
                "missing_nodes": missing_nodes[:10], "models": info.get("models", []),
                "missing_models": missing_models[:10],
                "api_format": info.get("api_format"),
                "error": info.get("parse_error"),
            })
    index["summary"] = {"total": len(index["workflows"]), "READY": n_ready,
                        "NEED_PLUGIN": n_p, "NEED_MODEL": n_m, "BLOCKED": n_blocked}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)
    print(json.dumps(index["summary"], ensure_ascii=False))
    print(f"索引已写: {os.path.abspath(a.out)}")

if __name__ == "__main__":
    main()
