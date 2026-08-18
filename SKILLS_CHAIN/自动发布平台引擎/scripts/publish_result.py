#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
自动发布平台引擎 · 发布结果格式化器
按 references/content_schema.md §4 的 PublishResult 结构格式化输出。

用法（被其他脚本/Agent 调用）：
    from publish_result import PublishResult
    r = PublishResult.success(task_id="...", platform="toutiao", ...)
    r.save(output_path)
    print(r.to_json())

或命令行：
    python publish_result.py success --task-id X --platform toutiao --post-url https://...
    python publish_result.py failure --task-id X --platform toutiao --code SUBMIT_FAILED --message "..." --step submit
"""
import sys
import json
import argparse
from datetime import datetime
from pathlib import Path


class PublishResult:
    """发布结果统一结构"""

    def __init__(self, task_id: str, platform: str, content_type: str):
        self.task_id = task_id
        self.platform = platform
        self.content_type = content_type
        self.success = False
        self.post_id = None
        self.post_url = None
        self.published_at = None
        self.screenshot = None
        self.error = None
        self.warnings = []
        self.duration_seconds = 0.0
        self._start = datetime.now()

    @classmethod
    def success(cls, task_id: str, platform: str, content_type: str,
                post_id: str = None, post_url: str = None,
                screenshot: str = None, warnings: list = None):
        r = cls(task_id, platform, content_type)
        r.success = True
        r.post_id = post_id
        r.post_url = post_url
        r.published_at = datetime.now().astimezone().isoformat()
        r.screenshot = screenshot
        if warnings:
            r.warnings = warnings
        r.duration_seconds = round((datetime.now() - r._start).total_seconds(), 2)
        return r

    @classmethod
    def failure(cls, task_id: str, platform: str, content_type: str,
                code: str, message: str, step: str,
                screenshot: str = None, stack: str = None,
                warnings: list = None):
        r = cls(task_id, platform, content_type)
        r.success = False
        r.error = {"code": code, "message": message, "step": step, "stack": stack}
        r.screenshot = screenshot
        if warnings:
            r.warnings = warnings
        r.duration_seconds = round((datetime.now() - r._start).total_seconds(), 2)
        return r

    def to_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "success": self.success,
            "platform": self.platform,
            "content_type": self.content_type,
            "post_id": self.post_id,
            "post_url": self.post_url,
            "published_at": self.published_at,
            "screenshot": self.screenshot,
            "error": self.error,
            "warnings": self.warnings,
            "duration_seconds": self.duration_seconds,
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    def save(self, output_path: str):
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(self.to_json())


def main():
    p = argparse.ArgumentParser(description="自动发布平台引擎 result formatter")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_success = sub.add_parser("success")
    p_success.add_argument("--task-id", required=True)
    p_success.add_argument("--platform", required=True)
    p_success.add_argument("--content-type", required=True)
    p_success.add_argument("--post-id")
    p_success.add_argument("--post-url")
    p_success.add_argument("--screenshot")
    p_success.add_argument("--output")

    p_failure = sub.add_parser("failure")
    p_failure.add_argument("--task-id", required=True)
    p_failure.add_argument("--platform", required=True)
    p_failure.add_argument("--content-type", required=True)
    p_failure.add_argument("--code", required=True)
    p_failure.add_argument("--message", required=True)
    p_failure.add_argument("--step", required=True)
    p_failure.add_argument("--screenshot")
    p_failure.add_argument("--output")

    args = p.parse_args()

    if args.cmd == "success":
        r = PublishResult.success(
            args.task_id, args.platform, args.content_type,
            post_id=args.post_id, post_url=args.post_url,
            screenshot=args.screenshot
        )
    else:
        r = PublishResult.failure(
            args.task_id, args.platform, args.content_type,
            args.code, args.message, args.step,
            screenshot=args.screenshot
        )

    if args.output:
        r.save(args.output)
    print(r.to_json())


if __name__ == "__main__":
    main()
