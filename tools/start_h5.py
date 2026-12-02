"""H5 网页版一键启动：后端 + 静态服务器。

用法（在项目根目录执行）：
    python tools/start_h5.py

效果：
    1. 启动演示后端（SQLite + Mock AI，无需装 MySQL / 配 Key）
    2. 以 localhost 为 API 基址构建 H5 产物
    3. 用静态服务器托管 dist/build/h5
    4. 打印浏览器访问地址

停止：Ctrl+C（会一并关闭子进程）
"""
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

# 本脚本位于 <项目根>/tools/start_h5.py，因此上两级即项目根
ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
FRONTEND_DIR = ROOT / "frontend"

# H5 输出目录：每次用带时间戳的新目录，构建前无需删除既有产物
# （uni build 会清空输出目录，dist/build/h5/static 有 57+ 文件会触发批量删除保护）
def _h5_out_rel() -> str:
    """生成本次运行的 H5 输出目录名（带时间戳，保证每次都是全新空目录）。"""
    return "dist/build/h5web-" + datetime.now().strftime("%Y%m%d-%H%M%S")


H5_OUT_REL = _h5_out_rel()
H5_DIST = FRONTEND_DIR / H5_OUT_REL

BACKEND_PORT = 8000
WEB_PORT = 5173
API_BASE = f"http://localhost:{BACKEND_PORT}/api/v1"

# 允许 H5 静态服务器所在来源跨域访问后端
CORS_ORIGINS = ",".join([
    f"http://localhost:{WEB_PORT}",
    f"http://127.0.0.1:{WEB_PORT}",
])


def log(msg: str) -> None:
    print(f"[H5] {msg}", flush=True)


def build_h5(env: dict) -> bool:
    """构建 H5 产物。优先用 node 直跑 uni CLI，失败再退回 npm script。

    注意：Windows 下 node_modules/.bin/uni 是 shell 脚本，不能直接 CreateProcess，
    因此统一用 node 入口文件调用，跨平台一致。
    """
    frontend = FRONTEND_DIR
    bin_dir = frontend / "node_modules" / ".bin"

    def run(cmd: list, use_shell: bool = False) -> tuple[int, str]:
        """执行构建命令，返回 (returncode, 合并输出)。"""
        try:
            proc = subprocess.run(
                cmd, cwd=str(frontend), env=env,
                capture_output=True, text=True,
                encoding="utf-8", errors="replace",
                shell=use_shell, timeout=600,
            )
        except Exception as exc:                     # 启动失败（WinError 193/267 等）
            return -1, f"{type(exc).__name__}: {exc}"
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")

    # 候选 1：直接用 node 跑 uni CLI（跨平台最稳）
    cli_candidates = [
        frontend / "node_modules" / "@dcloudio" / "vite-plugin-uni" / "bin" / "uni.js",
        frontend / "node_modules" / "@dcloudio" / "uni-cli-shared" / "bin" / "uni.js",
    ]
    node = shutil.which("node") or shutil.which("node.exe")
    for cli in cli_candidates:
        if node and cli.exists():
            code, out = run([node, str(cli), "build", "-p", "h5"])
            if code == 0:
                return True
            log(f"  候选1 失败(code={code})：{out[-500:]}")

    # 候选 2：退回 npm script
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if npm:
        code, out = run([npm, "run", "build:h5"])
        if code == 0:
            return True
        log(f"  候选2 失败(code={code})：{out[-500:]}")

    # 候选 3：Windows shell 包装器（.cmd 需经 cmd.exe）
    for wrapper in (bin_dir / "uni.cmd", bin_dir / "uni"):
        if wrapper.exists():
            code, out = run([str(wrapper), "build", "-p", "h5"], use_shell=True)
            if code == 0:
                return True
            log(f"  候选3 失败(code={code})：{out[-500:]}")

    return False


def wait_http(url: str, timeout: float = 30.0) -> bool:
    """轮询等待 HTTP 服务就绪。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(url, timeout=3)
            return True
        except urllib.error.HTTPError:
            # 有响应即说明服务已起（401 之类也算就绪）
            return True
        except Exception:
            time.sleep(0.5)
    return False


def main() -> int:
    # 1. 构建 H5（显式指定 API 基址，避免 .env.local 里的局域网 IP 干扰本地浏览器）
    #
    # 关键点：uni 构建前会清空输出目录，而 dist/build/h5/static 有 57+ 个文件，
    # 会触发工作区的批量删除保护（SAFE_DELETE_BULK_CONFIRM_REQUIRED）导致构建失败。
    # 因此改用 UNI_OUTPUT_DIR 输出到一个全新目录，构建过程无需删除任何既有文件。
    log("构建 H5 产物…")
    env = os.environ.copy()
    env["VITE_API_BASE"] = API_BASE
    env["UNI_OUTPUT_DIR"] = str(H5_OUT_REL)
    if not build_h5(env):
        log("H5 构建失败")
        return 1
    if not H5_DIST.exists():
        log("H5 构建失败：产物目录不存在")
        return 1
    log(f"H5 构建完成 -> {H5_DIST}")

    # 2. 启动后端
    env["CORS_ORIGINS"] = CORS_ORIGINS
    backend = subprocess.Popen(
        [sys.executable, "run_demo.py"],
        cwd=str(BACKEND_DIR),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    log(f"启动后端（pid={backend.pid}）…")
    if not wait_http(f"http://127.0.0.1:{BACKEND_PORT}/api/v1/courses"):
        log("后端启动超时")
        backend.terminate()
        return 1
    log("后端就绪")

    # 3. 启动静态服务器
    web = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(WEB_PORT), "--bind", "0.0.0.0"],
        cwd=str(H5_DIST),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    log(f"静态服务器已启动（pid={web.pid}）")

    def shutdown(*_args) -> None:
        log("正在关闭…")
        for proc in (web, backend):
            try:
                proc.terminate()
            except Exception:
                pass
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    print()
    print("=" * 60)
    print(f"  浏览器访问：  http://localhost:{WEB_PORT}/")
    print(f"  登录方式：    输入昵称「答辩演示」→ 点「测试登录」")
    print(f"  接口地址：    {API_BASE}")
    print(f"  停止服务：    Ctrl+C")
    print("=" * 60)
    print()

    # 主进程常驻，等待子进程
    while True:
        if web.poll() is not None or backend.poll() is not None:
            log("子进程已退出，关闭主进程")
            shutdown()
        time.sleep(1)


if __name__ == "__main__":
    sys.exit(main())
