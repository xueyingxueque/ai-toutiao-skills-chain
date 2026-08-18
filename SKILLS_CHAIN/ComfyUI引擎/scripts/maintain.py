#!/usr/bin/env python3
"""ComfyUI引擎 · 维护引擎 — 升级 + 快照回滚 + 健康检查 + 节点/模型补齐。
用法:
  maintain.py health                 # /system_stats + object_info 节点数
  maintain.py snapshot [--list]      # 打快照（comfy node snapshot，未支持则提示走 Manager）
  maintain.py update                 # 先 snapshot 再 git pull / comfy update
  maintain.py update-nodes           # comfy node update-all（先 snapshot）
  maintain.py install-node <id>      # registry-only
  maintain.py free                   # 释放显存
纪律：任何 git pull / update-all / 装节点前先 snapshot。
"""
import argparse, json, os, shutil, subprocess, sys, urllib.request

SERVER = os.environ.get("COMFY_URL", "http://127.0.0.1:8188")
COMFYUI_DIR = os.environ.get("COMFYUI_DIR", r"<COMFYUI_ROOT>")
_COMFY_DEFAULT = r"<COMFYUI_ROOT>/.venv/Scripts/comfy.exe"
COMFY_BIN = (os.environ.get("COMFY_BIN") or shutil.which("comfy")
             or (_COMFY_DEFAULT if os.path.exists(_COMFY_DEFAULT) else None))

def log(*a): print(*a, file=sys.stderr)

def http_json(path, timeout=15):
    with urllib.request.urlopen(SERVER + path, timeout=timeout) as r:
        return json.loads(r.read().decode())

def run(cmd, timeout=600):
    log("RUN:", " ".join(cmd))
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

def cmd_health(a):
    out = {"comfy_cli": bool(COMFY_BIN), "comfy_bin": COMFY_BIN}
    try:
        ss = http_json("/system_stats")
        out["server"] = True
        out["version"] = ss.get("system", {}).get("comfyui_version")
        d = ss.get("devices", [{}])[0]
        out["vram_total_gb"] = round(d.get("vram_total", 0) / 1024 ** 3, 1)
        out["vram_free_gb"] = round(d.get("vram_free", 0) / 1024 ** 3, 1)
    except Exception:
        out["server"] = False
    try:
        obj = http_json("/object_info", timeout=30)
        out["node_classes"] = len(obj)
    except Exception:
        out["node_classes"] = None
    print(json.dumps(out, ensure_ascii=False))

def cmd_snapshot(a):
    if a.list:
        r = run([COMFY_BIN, "node", "simple-show", "snapshot-list"])
        print(r.stdout[-3000:] or r.stderr[-3000:])
        return
    r = run([COMFY_BIN, "node", "snapshot"])
    if r.returncode == 0:
        print(json.dumps({"status": "ok", "msg": "快照已打（comfy node snapshot）"}, ensure_ascii=False))
    else:
        print(json.dumps({"status": "manual",
                          "msg": "comfy node snapshot 未支持（待实测），请用 ComfyUI-Manager 前端 Snapshot 面板手动拍快照后再操作"},
                         ensure_ascii=False))

def cmd_update(a):
    cmd_snapshot(argparse.Namespace(list=False))
    # 本体更新：优先 comfy update，失败回退 git pull
    r = run([COMFY_BIN, "update"])
    if r.returncode != 0:
        log("comfy update 失败（待实测），回退 git pull")
        r = run(["git", "-C", COMFYUI_DIR, "pull"])
    print(json.dumps({"status": "ok" if r.returncode == 0 else "error",
                      "cmd": "comfy update" if "comfy" in " ".join(r.args) else f"git pull in {COMFYUI_DIR}",
                      "tail": (r.stdout + r.stderr)[-1500:]}, ensure_ascii=False))

def cmd_update_nodes(a):
    cmd_snapshot(argparse.Namespace(list=False))
    r = run([COMFY_BIN, "node", "update-all"], timeout=1800)
    print(json.dumps({"status": "ok" if r.returncode == 0 else "error",
                      "tail": (r.stdout + r.stderr)[-1500:]}, ensure_ascii=False))

def cmd_install_node(a):
    cmd_snapshot(argparse.Namespace(list=False))
    r = run([COMFY_BIN, "node", "install", a.id])
    print(json.dumps({"status": "ok" if r.returncode == 0 else "error",
                      "tail": (r.stdout + r.stderr)[-1500:]}, ensure_ascii=False))

def cmd_free(a):
    req = urllib.request.Request(SERVER + "/free", data=b'{"unload_models":true,"free_memory":true}',
                                 headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=15)
        print(json.dumps({"status": "ok", "msg": "显存已释放"}))
    except Exception as e:
        print(json.dumps({"status": "error", "reason": str(e)}))

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("health")
    s = sub.add_parser("snapshot"); s.add_argument("--list", action="store_true")
    sub.add_parser("update"); sub.add_parser("update-nodes")
    i = sub.add_parser("install-node"); i.add_argument("id")
    sub.add_parser("free")
    a = p.parse_args()
    globals()[f"cmd_{a.cmd}"](a)
