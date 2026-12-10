"""H5 演示静态服务（禁用缓存版本）。

用途：本地演示 uni-app 的 H5 构建产物。与 `python -m http.server` 的区别是
对 HTML/JS/CSS 一律返回 no-store，避免浏览器复用旧 index.html，从而加载到
已经不存在（hash 已变）的旧 chunk，表现为页面还是老版本、点击没反应。

用法：
    python serve_frontend.py                # 默认端口 5173，自动取 dist/build 下最新的 h5web-*
    python serve_frontend.py 5173           # 指定端口
    python serve_frontend.py 5173 <目录>     # 指定端口与目录
"""
from __future__ import annotations

import os
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
BUILD_ROOT = os.path.join(ROOT, "frontend", "dist", "build")


def latest_build_dir() -> str | None:
    """取 dist/build 下最新的 h5web-* 目录。"""
    if not os.path.isdir(BUILD_ROOT):
        return None
    candidates = [
        os.path.join(BUILD_ROOT, name)
        for name in os.listdir(BUILD_ROOT)
        if name.startswith("h5web-") and os.path.isdir(os.path.join(BUILD_ROOT, name))
    ]
    if not candidates:
        return None
    return max(candidates, key=os.path.getmtime)


class NoCacheHandler(SimpleHTTPRequestHandler):
    """静态文件服务 + 禁止缓存 + SPA 兜底。"""

    def end_headers(self) -> None:  # noqa: D102
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()

    def send_head(self):  # noqa: D102
        path = self.translate_path(self.path)
        # 只有不带扩展名且不存在的路径才回退到 index.html（uni-app H5 用 hash 路由，通常用不到）
        if not os.path.exists(path):
            name = os.path.basename(path.rstrip("/"))
            if "." not in name:
                index = os.path.join(os.path.dirname(path), "index.html")
                if os.path.exists(index):
                    self.path = "/index.html"
        return super().send_head()

    def log_message(self, fmt: str, *args) -> None:  # noqa: D102
        sys.stderr.write("[serve] " + fmt % args + "\n")


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5173
    directory = sys.argv[2] if len(sys.argv) > 2 else latest_build_dir()
    if not directory or not os.path.isdir(directory):
        print("找不到 H5 构建目录，请先执行 npm run build:h5")
        return 1

    handler = partial(NoCacheHandler, directory=directory)
    server = ThreadingHTTPServer(("0.0.0.0", port), handler)
    print(f"H5 演示服务已启动: http://127.0.0.1:{port}/")
    print(f"服务目录: {directory}")
    print("按 Ctrl+C 停止")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
