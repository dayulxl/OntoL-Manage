"""共享层 — 工具函数模块。"""
import sys
import io


def setup_utf8_encoding() -> None:
    """系统编码统一 UTF-8（Windows 默认 GBK → 强制 UTF-8）。

    应用入口 gateway/app.py 已自动调用，其他独立脚本按需调用：
        from common.utils import setup_utf8_encoding
        setup_utf8_encoding()
    """
    if sys.platform == "win32":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
