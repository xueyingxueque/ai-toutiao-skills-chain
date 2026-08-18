#!/usr/bin/env python3
"""ComfyUI引擎 · 执行器（薄层）— comfy-cli 引擎 + HTTP/WS 互补层。
用法:
  comfy.py health
  comfy.py inspect --workflow wf.json          # 查看子图节点暴露的可改参数（外层契约，不解析子图内部）
  comfy.py run --workflow wf.json [--overrides '{"子图节点标题":{"text":"...","text_1":"...","aspect_ratio":"16:9 (Widescreen)"}}'] [--aspect 16:9] [--output-dir out] [--timeout 2000]
  comfy.py run --dry-run --workflow wf.json
  comfy.py free
仅用 stdlib；Windows 路径请用盘符绝对路径（C:/...），勿用 /c/ 前导斜杠。

★ 注入铁律（所有工作流通用）：
   调用方 ONLY 传「子图节点暴露的可改参数」——先用 `inspect` 看某工作流暴露了哪些（如 303 暴露
   text/text_1/aspect_ratio/megapixels），按子图节点真实标题 + 这些暴露名注入。
   调用方绝不碰：内部节点 id、ResolutionSelector 枚举、KSampler 的 steps/cfg 等任何子图内部细节。
   引擎负责把边界参数落到内部节点：展开子图 → 按边界参数的「类型/标签」语义映射到内部节点注入
   （如 正向text→CLIPTextEncode(Positive)、aspect_ratio→ResolutionSelector），不读 definitions/、无全局参数黑名单。
   不同工作流暴露不同外层参数，自然各按其契约；工作流没暴露的参数，引擎不注入（要改就在 ComfyUI 提升为暴露参数或另存变体）。
   注：comfy-cli 无头展开不采纳子图实例的 widgets_values，所以引擎必须在展开后注入内部节点才能让改动生效。
"""
import argparse, json, os, shutil, subprocess, sys, time, urllib.request, urllib.parse, re, tempfile

SERVER = os.environ.get("COMFY_URL", "http://127.0.0.1:8188")
WORKFLOW_DIR = os.environ.get("COMFY_WORKFLOWS", r"<COMFYUI_ROOT>/user/default/workflows")
# comfy-cli 解析：env COMFY_BIN → PATH → 本机默认（ComfyUI/.venv，2026-08-09 实测存在）
_COMFY_DEFAULT = r"<COMFYUI_ROOT>/.venv/Scripts/comfy.exe"
COMFY_BIN = (os.environ.get("COMFY_BIN") or shutil.which("comfy")
             or (_COMFY_DEFAULT if os.path.exists(_COMFY_DEFAULT) else None))

def log(*a): print(*a, file=sys.stderr)

def http_json(path, data=None, method=None):
    url = SERVER + path
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data else None,
                                 headers={"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode())

# ---------- 导演引擎画幅简写 → ResolutionSelector 官方枚举（唯一真相源，仅作 --aspect 糖衣） ----------
ASPECT_MAP = {
    "9:16": "9:16 (Portrait Widescreen)",
    "16:9": "16:9 (Widescreen)",
    "1:1": "1:1 (Square)",
    "4:3": "4:3 (Standard)",
    "3:2": "3:2 (Photo)",
    "21:9": "21:9 (Ultrawide)",
    "2:3": "2:3 (Portrait Photo)",
    "3:4": "3:4 (Portrait Standard)",
}

TEXT_ENCODERS = {"CLIPTextEncode", "CLIPTextEncodeFlux", "CLIPTextEncodeSDXL"}
LORA_LOADERS = {"LoraLoader", "LoraLoaderModelOnly"}
# 子图 UI widget 名 → 展开后内部节点 input 名的已知别名（跨工作流通用语义，非全局黑名单）。
# 例：H3 视频工作流的 UI widget "value_1" 在 MiniMaxH3ImageToVideo 内部实为 "length"（帧数@24fps）。
INPUT_ALIASES = {"value_1": "length"}

# ---------- 子图（subgraph）工作流展开（comfy-cli 无头展开，得到含内部节点的 API prompt） ----------
_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)

def is_subgraph_workflow(ui):
    return any(_UUID_RE.match(str(n.get("type", ""))) for n in ui.get("nodes", []))

def get_api_prompt(wf):
    """comfy run --print-prompt 拿到展开后的 API prompt（子图语义 id，如 '17:6'）。"""
    r = subprocess.run([COMFY_BIN, "run", "--workflow", wf, "--print-prompt"],
                       capture_output=True, text=True)
    for line in r.stdout.splitlines():
        try:
            j = json.loads(line)
            if j.get("type") == "envelope" and j.get("command") == "run" and j.get("ok"):
                return j["data"]["prompt"]
        except Exception:
            continue
    raise SystemExit(f"ERROR: 子图展开失败（comfy run --print-prompt 无有效输出）: {r.stderr[-500:]}")

def load_ui(wf):
    with open(wf, encoding="utf-8") as f:
        return json.load(f)

# ---------- 边界契约：子图实例节点暴露的可改参数 ----------
def find_subgraph_node_ui(ui, key):
    """UI 顶层找节点（子图节点）：① title 精确 → ② type 唯一 → ③ id 精确。只匹配顶层，子图内部节点不在 ui['nodes']。"""
    nodes = ui.get("nodes", [])
    for n in nodes:
        if n.get("title") == key:
            return n
    hits = [n for n in nodes if n.get("type") == key]
    if len(hits) == 1:
        return hits[0]
    if key in {str(n.get("id")) for n in nodes}:
        return next(n for n in nodes if str(n.get("id")) == key)
    return None

def node_exposed_params(ui_subgraph_node):
    """该子图节点暴露的可改参数名列表（inputs 中带 widget 的项）。"""
    out = []
    for inp in ui_subgraph_node.get("inputs", []):
        w = inp.get("widget")
        wname = w.get("name") if isinstance(w, dict) else w
        if wname:
            out.append(wname)
    return out

def boundary_input_spec(ui_subgraph_node, exposed_name):
    """取某暴露参数的 (type, label)，用于后续语义映射到内部节点。找不到返回 None。"""
    for inp in ui_subgraph_node.get("inputs", []):
        w = inp.get("widget")
        wname = w.get("name") if isinstance(w, dict) else w
        if wname == exposed_name:
            return {"type": inp.get("type"), "label": inp.get("localized_name") or inp.get("label") or ""}
    return None

def map_to_internal(api_prompt, spec, exposed_name):
    """按边界参数规格（类型/标签）在展开后的内部节点里找注入目标 → (nid, internal_key)。"""
    ct = spec.get("type"); label = spec.get("label") or ""
    is_text = exposed_name in ("text", "prompt", "positive", "text_1", "negative", "neg") \
              or (ct == "STRING" and ("正" in label or "负" in label))
    if is_text:
        cands = [(nid, n) for nid, n in api_prompt.items() if n.get("class_type") in TEXT_ENCODERS]
        if cands:
            if len(cands) == 1:
                nid, _ = cands[0]
            else:
                want = "Negative" if ("负" in label or exposed_name in ("text_1", "negative", "neg")) else "Positive"
                nid, _ = next(((i, x) for i, x in cands if want.lower() in (x.get("_meta", {}).get("title") or "").lower()), cands[0])
            return nid, "text"
        # 无 CLIPTextEncode（如 H3 视频工作流）→ 继续走下方通用兜底，找 input 名为 prompt 的节点
    if exposed_name in ("aspect_ratio", "megapixels", "multiple"):
        for nid, n in api_prompt.items():
            if n.get("class_type") == "ResolutionSelector":
                return nid, exposed_name
    if exposed_name == "lora_name":
        for nid, n in api_prompt.items():
            if n.get("class_type") in LORA_LOADERS:
                return nid, "lora_name"
    # duration 感知（0-Agent常用 FL2VA/I2V 工作流）：H3 的 value_1/duration 语义=「秒」，
    # 经 ComfyMathExpression(表达式 round(a*24)+17k+5网格对齐) 换算成帧数喂给 MiniMaxH3ImageToVideo.length。
    # 若展开后存在该换算链路，注入 PrimitiveFloat 源头（秒），让表达式换算；否则回落旧逻辑（value_1=帧数直塞 length）。
    if exposed_name in ("value_1", "duration"):
        for nid, n in api_prompt.items():
            if n.get("class_type") == "ComfyMathExpression":
                src = n.get("inputs", {}).get("values.a")
                if isinstance(src, list) and src and isinstance(src[0], str):
                    src_node = api_prompt.get(src[0])
                    if src_node and src_node.get("class_type") == "PrimitiveFloat":
                        return src[0], "value"
                break  # 有 ComfyMathExpression 但无 PrimitiveFloat 源 → 不再走 length 直塞
    # 通用兜底：widget 名 → 内部 input 名（含已知别名，如 H3 的 value_1→length）
    target = INPUT_ALIASES.get(exposed_name, exposed_name)
    if target != exposed_name:
        for nid, n in api_prompt.items():
            if target in n.get("inputs", {}):
                return nid, target
    for nid, n in api_prompt.items():
        if exposed_name in n.get("inputs", {}):
            return nid, exposed_name
    return None

def apply_overrides_boundary(ui, api_prompt, overrides):
    """只注入「子图节点暴露的参数」；引擎展开后按边界契约落到内部节点。未暴露的参数直接报错。"""
    for key, vals in overrides.items():
        sub = find_subgraph_node_ui(ui, key)
        if not sub:
            raise SystemExit(f"ERROR: 找不到顶层节点锚点 '{key}'（只匹配顶层节点；子图内部节点不可注入）")
        exposed = node_exposed_params(sub)
        sub_id = sub.get("id")
        # 普通顶层节点（LoadImage / SaveVideo 等）展开后 id 直接保留为独立 key；
        # 必须原地注入，避免 map_to_internal 对多同类节点（如双 LoadImage 首尾帧）做全局搜索错投。
        # 子图实例（UUID 型）展开为 id:* 多个内部节点，str(id) 不存在独立 key → 走语义路由。
        direct_key = str(sub_id) if str(sub_id) in api_prompt else None
        for exposed_name, value in vals.items():
            # UI 别名归一化：Agent 用语义名 duration（秒），UI 暴露名可能是 value_1
            if exposed_name == "duration" and exposed_name not in exposed and "value_1" in exposed:
                exposed_name = "value_1"
            spec = boundary_input_spec(sub, exposed_name)
            if not spec:
                raise SystemExit(
                    f"ERROR: 顶层节点 '{key}' 未暴露参数 '{exposed_name}'（其暴露参数={exposed}）。"
                    f"子图内部参数不容许注入；如需改请在 ComfyUI 提升为暴露参数或另存变体。")
            if direct_key is not None and exposed_name in api_prompt[direct_key].get("inputs", {}):
                nid, ikey = direct_key, exposed_name
            else:
                tgt = map_to_internal(api_prompt, spec, exposed_name)
                if not tgt:
                    raise SystemExit(f"ERROR: 展开后找不到 '{exposed_name}' 对应的内部节点（该工作流可能未使用此类节点）")
                nid, ikey = tgt
            api_prompt[nid]["inputs"][ikey] = value
    return api_prompt

# ---------- 产物下载（/history → /view） ----------
def fetch_outputs(prompt_id, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    hist = http_json(f"/history/{prompt_id}")
    outs = []
    if prompt_id not in hist:
        return outs
    for node_id, node_out in hist[prompt_id].get("outputs", {}).items():
        for key in ("images", "videos", "gifs", "audio"):
            for item in node_out.get(key, []):
                fname = item["filename"]
                sub = item.get("subfolder", "")
                typ = item.get("type", "output")
                path = f"{out_dir}/{fname}"
                url = f"{SERVER}/view?filename={urllib.parse.quote(fname)}&subfolder={urllib.parse.quote(sub)}&type={typ}"
                try:
                    with urllib.request.urlopen(url, timeout=60) as r, open(path, "wb") as f:
                        f.write(r.read())
                    outs.append({"file": path, "node_id": node_id, "type": key, "filename": fname})
                except Exception as e:
                    log(f"下载失败 {fname}: {e}")
    return outs

# ---------- 命令 ----------
def cmd_health(a):
    cli = COMFY_BIN
    try:
        ss = http_json("/system_stats")
        ok = ss.get("system", {}).get("comfyui_version")
        vram = ss.get("devices", [{}])[0].get("vram_free")
        print(json.dumps({"comfy_cli": bool(cli), "comfy_bin": cli, "server": True, "version": ok,
                          "vram_free_gb": round(vram / 1024 ** 3, 1) if vram else None}, ensure_ascii=False))
    except Exception:
        print(json.dumps({"comfy_cli": bool(cli), "comfy_bin": cli, "server": False}, ensure_ascii=False))

def cmd_inspect(a):
    """只打印顶层节点 + 各自暴露的可改参数（外层契约发现工具，不解析子图内部）。"""
    ui = load_ui(a.workflow)
    print(json.dumps({
        "file": a.workflow,
        "is_subgraph": is_subgraph_workflow(ui),
        "top_level_nodes": [
            {"id": n.get("id"), "type": n.get("type"), "title": n.get("title"),
             "exposed_params": node_exposed_params(n)}
            for n in ui.get("nodes", [])
        ],
    }, ensure_ascii=False, indent=2))

def cmd_run(args):
    if not COMFY_BIN:
        print(json.dumps({"status": "error", "type": "NO_COMFY_CLI",
                          "reason": "comfy-cli 未找到；设 COMFY_BIN 或安装 comfy-cli"}, ensure_ascii=False))
        sys.exit(1)
    ui = load_ui(args.workflow)
    need_patch = bool(args.overrides) or bool(args.aspect)
    wf = args.workflow
    if need_patch:
        api_prompt = get_api_prompt(args.workflow)   # 展开为含内部节点的 API prompt
        # 边界参数 → 内部节点注入（只注入调用方传的；未暴露的参数会在 apply_overrides_boundary 内报错）
        if args.overrides:
            api_prompt = apply_overrides_boundary(ui, api_prompt, args.overrides)
        # --aspect：注入 ResolutionSelector 的 aspect_ratio（糖衣，避免调用方拼内部枚举）
        if args.aspect:
            rs = [(nid, n) for nid, n in api_prompt.items() if n.get("class_type") == "ResolutionSelector"]
            if not rs:
                raise SystemExit("ERROR: 该工作流展开后无 ResolutionSelector 节点，无法用 --aspect 设置画幅")
            api_prompt[rs[0][0]]["inputs"]["aspect_ratio"] = ASPECT_MAP[args.aspect]
        # patched 写临时目录，避免污染 workflows 目录被索引扫描误扫
        patched = tempfile.mktemp(suffix=".patched_api.json")
        with open(patched, "w", encoding="utf-8") as f:
            json.dump(api_prompt, f, ensure_ascii=False)
        wf = patched
    if args.dry_run:
        log("RUN:", "comfy run --workflow", wf, "--print-prompt")
        r = subprocess.run([COMFY_BIN, "run", "--workflow", wf, "--print-prompt"],
                           capture_output=True, text=True)
        print(r.stdout, r.stderr, file=sys.stderr if r.returncode else sys.stdout)
        return
    t0 = time.time()
    r = subprocess.run([COMFY_BIN, "run", "--workflow", wf, "--wait", "--timeout", str(args.timeout)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(json.dumps({"status": "error", "type": "RUN_FAILED", "reason": r.stderr[-2000:]},
                         ensure_ascii=False))
        sys.exit(1)
    hist = http_json("/history")
    pid = next(reversed(list(hist.keys()))) if hist else None
    outs = fetch_outputs(pid, args.output_dir) if pid else []
    print(json.dumps({"status": "success", "prompt_id": pid, "outputs": outs,
                      "elapsed_s": round(time.time() - t0, 1)}, ensure_ascii=False))

def cmd_free(a):
    try:
        http_json("/free", {"unload_models": True, "free_memory": True}, method="POST")
        print(json.dumps({"status": "success", "msg": "显存已释放"}))
    except Exception as e:
        print(json.dumps({"status": "error", "reason": str(e)}))

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("health")
    ins = sub.add_parser("inspect"); ins.add_argument("--workflow", required=True)
    r = sub.add_parser("run"); r.add_argument("--workflow", required=True)
    r.add_argument("--overrides", type=json.loads); r.add_argument("--output-dir", default="outputs")
    r.add_argument("--aspect", choices=list(ASPECT_MAP.keys()), help="画幅简写，引擎内部映射到 ResolutionSelector 的 aspect_ratio（仅当工作流展开后有该节点）；不要手动拼内部枚举")
    r.add_argument("--timeout", type=int, default=2000); r.add_argument("--dry-run", action="store_true")
    sub.add_parser("free")
    a = p.parse_args()
    globals()[f"cmd_{a.cmd}"](a)
