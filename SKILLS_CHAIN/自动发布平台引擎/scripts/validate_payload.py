#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
自动发布平台引擎 · 内容包校验器
校验 publish_task.json 是否符合 references/content_schema.md 规范。

用法：
    python validate_payload.py <publish_task.json>

退出码：
    0 = 校验通过
    1 = 校验失败（错误信息输出到 stderr）
    2 = 文件读取/解析错误
"""
import sys
import json
import os
from pathlib import Path

# 平台支持矩阵（与 content_schema.md §2 同步）
PLATFORM_MATRIX = {
    "toutiao": {"name": "今日头条", "content_types": ["article", "micro", "video"]},
    "douyin": {"name": "抖音", "content_types": ["video", "article"]},
    "xiaohongshu": {"name": "小红书", "content_types": ["image_text", "video"]},
    "qqmusic": {"name": "QQ音乐人", "content_types": ["single", "album"]},
    "netease": {"name": "网易云音乐人", "content_types": ["single", "album"]},
    "qishui": {"name": "汽水音乐人", "content_types": ["single"]},
}


def fail(code: str, message: str, step: str = "validate"):
    """输出标准错误结构"""
    err = {"code": code, "message": message, "step": step}
    print(json.dumps({"valid": False, "errors": [err]}, ensure_ascii=False), file=sys.stderr)
    sys.exit(1)


def check_file_exists(path_str: str, field_name: str):
    if not Path(path_str).exists():
        fail("PAYLOAD_INVALID", f"{field_name} 指向的文件不存在: {path_str}", "validate")


def validate_toutiao_article(payload: dict):
    if not (5 <= len(payload.get("title", "")) <= 30):
        fail("PAYLOAD_INVALID", f"title 长度需 5-30 字，当前 {len(payload.get('title', ''))} 字")
    content = payload.get("content_html", "")
    if not content or len(content.strip()) < 50:
        fail("PAYLOAD_INVALID", "content_html 非空且纯文本字数需 ≥ 50")
    # 禁用脚本/iframe 标签
    for tag in ["<script", "<iframe"]:
        if tag in content.lower():
            fail("PAYLOAD_INVALID", f"content_html 禁止包含 {tag} 标签")
    if "cover_image" in payload and payload["cover_image"]:
        check_file_exists(payload["cover_image"], "cover_image")
    tags = payload.get("tags", [])
    if tags and not (1 <= len(tags) <= 5):
        fail("PAYLOAD_INVALID", f"tags 数量需 1-5 个，当前 {len(tags)} 个")
    for t in tags:
        if not (2 <= len(t) <= 8):
            fail("PAYLOAD_INVALID", f"标签长度需 2-8 字: {t}")


def validate_toutiao_micro(payload: dict):
    text = payload.get("text", "")
    if not (1 <= len(text) <= 2000):
        fail("PAYLOAD_INVALID", f"text 长度需 1-2000 字，当前 {len(text)} 字")
    images = payload.get("images", [])
    if len(images) > 9:
        fail("PAYLOAD_INVALID", f"images 数量需 0-9 张，当前 {len(images)} 张")
    for img in images:
        check_file_exists(img, "images[]")
    topic = payload.get("topic", "")
    if topic and len(topic) > 20:
        fail("PAYLOAD_INVALID", f"topic 长度需 ≤ 20 字")


def validate_toutiao_video(payload: dict):
    vp = payload.get("video_path", "")
    if not vp:
        fail("PAYLOAD_INVALID", "video_path 必填")
    check_file_exists(vp, "video_path")
    ext = Path(vp).suffix.lower()
    if ext not in (".mp4", ".mov"):
        fail("PAYLOAD_INVALID", f"video_path 扩展名必须是 .mp4 或 .mov，当前 {ext}")
    if not (5 <= len(payload.get("title", "")) <= 30):
        fail("PAYLOAD_INVALID", f"title 长度需 5-30 字")
    if "cover_image" in payload and payload["cover_image"]:
        check_file_exists(payload["cover_image"], "cover_image")
    # video topic 建议必带（用户要求参与激励），缺失仅 warning 不阻断
    if not payload.get("topic"):
        warnings_collected.append("video topic 缺失：建议带 #头条视频激励企划# 参与激励（缺失不阻断发布）")


VALIDATORS = {
    ("toutiao", "article"): validate_toutiao_article,
    ("toutiao", "micro"): validate_toutiao_micro,
    ("toutiao", "video"): validate_toutiao_video,
}

# 非致命警告收集器（如 video topic 缺失），由 validator 追加
warnings_collected: list = []


def validate(task: dict) -> dict:
    """主校验函数，返回 {valid: bool, errors: [], warnings: []}"""
    warnings_collected.clear()
    # 顶层必填
    for k in ["task_id", "platform", "content_type", "payload"]:
        if k not in task:
            fail("PAYLOAD_INVALID", f"顶层字段缺失: {k}")

    platform = task["platform"]
    content_type = task["content_type"]

    # platform 合法性
    if platform not in PLATFORM_MATRIX:
        fail("PAYLOAD_INVALID", f"platform 不在支持矩阵: {platform}")

    # content_type 合法性
    supported = PLATFORM_MATRIX[platform]["content_types"]
    if content_type not in supported:
        fail("PAYLOAD_INVALID",
             f"platform={platform} 不支持 content_type={content_type}，支持: {supported}")

    # payload 校验
    validator = VALIDATORS.get((platform, content_type))
    if validator is None:
        # 预留平台未实现 validator，先放行（P1/P2 阶段补全）
        return {"valid": True, "errors": [], "warnings": [f"{platform}.{content_type} 校验器未实现，已放行"]}

    validator(task["payload"])

    # options.timeout_seconds 范围
    timeout = task.get("options", {}).get("timeout_seconds", 300)
    if not (30 <= timeout <= 3600):
        fail("PAYLOAD_INVALID", f"timeout_seconds 需 30-3600，当前 {timeout}")

    return {"valid": True, "errors": [], "warnings": list(warnings_collected)}


def main():
    if len(sys.argv) != 2:
        print("Usage: python validate_payload.py <publish_task.json>", file=sys.stderr)
        sys.exit(2)
    task_file = sys.argv[1]
    if not Path(task_file).exists():
        print(f"ERROR: 文件不存在: {task_file}", file=sys.stderr)
        sys.exit(2)
    try:
        with open(task_file, "r", encoding="utf-8") as f:
            task = json.load(f)
    except json.JSONDecodeError as e:
        print(f"ERROR: JSON 解析失败: {e}", file=sys.stderr)
        sys.exit(2)

    result = validate(task)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
