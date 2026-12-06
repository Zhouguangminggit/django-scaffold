#!/usr/bin/env python3
"""
一键启动脚本

自动完成：
  1. 检查 Python / uv / Node.js 环境
  2. 安装 Python 依赖（uv sync --locked）
  3. 安装前端依赖并构建 CSS（可选，需 Node.js）
  4. 执行数据库迁移（makemigrations + migrate）
  5. 初始化基础数据（超级用户 admin / admin123456）
  6. 启动开发服务器

用法：
  python scripts/startup.py              # 完整启动
  python scripts/startup.py --skip-css   # 跳过 CSS 构建
  python scripts/startup.py --port 8080  # 指定端口

跨平台兼容 macOS / Linux / Windows。
"""

from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
IS_WINDOWS = platform.system() == "Windows"
MIN_NODE_MAJOR = 22
FRONTEND_ASSETS = (
    "static/css/dist/base.css",
    "static/css/dist/flyonui.css",
    "static/js/dist/flyonui.js",
    "static/js/dist/echarts.min.js",
)
# uv sync 创建的虚拟环境 Python 路径（确保 manage.py 使用带依赖的解释器）
VENV_PYTHON = str(PROJECT_ROOT / (".venv/Scripts/python.exe" if IS_WINDOWS else ".venv/bin/python"))


# ── 命令行参数解析 ─────────────────────────────────────────────────────────────


def parse_args() -> argparse.Namespace:
    """解析命令行参数"""
    parser = argparse.ArgumentParser(description="一键启动项目（跨平台）")
    parser.add_argument("--skip-css", action="store_true", help="跳过前端 CSS 构建（无需 Node.js）")
    parser.add_argument("--setup", action="store_true", help="重新安装依赖、构建资源并执行迁移")
    parser.add_argument("--simpleui", action="store_true", help="安装 SimpleUI 可选依赖")
    parser.add_argument("--no-admin", action="store_true", help="跳过超级用户创建")
    parser.add_argument("--port", type=int, default=8000, help="开发服务器端口（默认 8000）")
    parser.add_argument("--host", default="127.0.0.1", help="开发服务器地址（默认 127.0.0.1）")
    return parser.parse_args()


# ── 工具函数 ──────────────────────────────────────────────────────────────────

_step_counter = 0


def step(msg: str) -> None:
    """打印带步骤编号的提示信息"""
    global _step_counter
    _step_counter += 1
    print(f"\n{'=' * 50}")
    print(f"  [{_step_counter}] {msg}")
    print(f"{'=' * 50}")


def run_cmd(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    check: bool = True,
    capture: bool = False,
) -> subprocess.CompletedProcess:
    """执行命令并实时显示输出"""
    kwargs: dict = {
        "cwd": cwd or PROJECT_ROOT,
    }
    if capture:
        kwargs["stdout"] = subprocess.PIPE
        kwargs["stderr"] = subprocess.PIPE
        kwargs["text"] = True
    else:
        kwargs.setdefault("stdout", None)
        kwargs.setdefault("stderr", None)

    # Windows 下 npm 命令可能需要 shell 解析（nvm 环境变量注入）
    use_shell = IS_WINDOWS and cmd and cmd[0] in ("npm", "npx")

    try:
        return subprocess.run(cmd, check=check, shell=use_shell, **kwargs)
    except FileNotFoundError:
        print(f"  ⚠️  命令不存在：{cmd[0]}")
        if check:
            sys.exit(1)
        return subprocess.CompletedProcess(cmd, returncode=1)
    except subprocess.CalledProcessError as e:
        if check:
            print(f"  ❌ 命令执行失败（退出码 {e.returncode}）")
            sys.exit(1)
        return subprocess.CompletedProcess(cmd, e.returncode)


def has_command(name: str) -> bool:
    """检查系统命令是否可用"""
    return shutil.which(name) is not None


def check_frontend_prerequisites() -> None:
    """检查当前终端实际使用的 Node.js 和 npm。"""
    node = shutil.which("node")
    version = ""
    if node:
        result = run_cmd([node, "--version"], capture=True, check=False)
        if result.returncode == 0:
            version = result.stdout.strip()
        print(f"  Node.js {version or '版本读取失败'}（{node}）")

    major = re.fullmatch(r"v?(\d+)\.\d+\.\d+", version)
    if not major or int(major[1]) < MIN_NODE_MAJOR:
        print(f"  ❌ 前端构建需要 Node.js {MIN_NODE_MAJOR}+，当前版本：{version or '不可用'}。")
    elif has_command("npm"):
        result = run_cmd(["npm", "--version"], capture=True, check=False)
        if result.returncode == 0:
            print(f"  npm {result.stdout.strip()}")
            return
        print("  ❌ npm 无法执行。")
    else:
        print("  ❌ 当前终端找不到 npm。")

    if IS_WINDOWS:
        print("     使用 nvm-windows：先用 nvm list available 查询版本，再执行")
        print("     nvm install <22.x.x 或更高版本号> 和 nvm use <同一版本号>。")
    else:
        print(
            f"     使用 nvm：执行 nvm install {MIN_NODE_MAJOR}，再执行 nvm use {MIN_NODE_MAJOR}。"
        )
    print(
        f"     也可下载安装 Node.js {MIN_NODE_MAJOR}+（含 npm）：https://nodejs.org/zh-cn/download"
    )
    print("     安装后重新打开终端，用 node --version 和 npm --version 确认后重试。")
    print("     已构建静态资源或仅需启动后端时，可显式传入 --skip-css。")
    sys.exit(1)


# ── 各步骤实现 ────────────────────────────────────────────────────────────────


def check_prerequisites() -> None:
    """检查必要的环境依赖"""
    step("检查环境")

    # Python 版本
    py_version = platform.python_version()
    py_major, py_minor = sys.version_info[:2]
    print(f"  Python {py_version}")
    if py_major < 3 or (py_major == 3 and py_minor < 12):
        print("  ⚠️  项目要求 Python 3.12+，当前版本可能不兼容")
        print("     下载地址：https://www.python.org/downloads/")

    # uv
    if has_command("uv"):
        result = run_cmd(["uv", "--version"], capture=True, check=False)
        ver = result.stdout.strip() if result.returncode == 0 else "已安装"
        print(f"  uv {ver}")
    else:
        print("  ❌ 未找到 uv（Python 包管理器）")
        print("     安装方式：https://docs.astral.sh/uv/getting-started/installation/")
        sys.exit(1)

    # .env 文件
    env_file = PROJECT_ROOT / ".env"
    if env_file.exists():
        print("  .env 已就绪")
    else:
        print("  ⚠️  .env 文件不存在，将自动创建默认配置")
        env_local = PROJECT_ROOT / ".env.local"
        if env_local.exists():
            shutil.copy2(env_local, env_file)
            print("  ✅ 已从 .env.local 复制生成 .env")
        else:
            print("  ⚠️  .env.local 也不存在，将使用 Django 默认配置")


def install_python_deps(simpleui: bool) -> None:
    """安装 Python 依赖，可按需启用 SimpleUI。"""
    step("安装 Python 依赖")
    cmd = ["uv", "sync", "--locked"]
    if simpleui:
        cmd.extend(["--extra", "simpleui"])
    run_cmd(cmd)
    print("  ✅ Python 依赖安装完成")


def missing_frontend_assets() -> list[str]:
    missing = []
    for asset in FRONTEND_ASSETS:
        output = PROJECT_ROOT / asset
        if not output.is_file() or output.stat().st_size == 0:
            missing.append(asset)
    return missing


def build_css() -> None:
    """安装前端依赖并构建 CSS"""
    step("构建前端 CSS")

    run_cmd(["npm", "ci", "--include=dev"])
    print("  ✅ npm 依赖安装完成")

    build_cmd = "build:win" if IS_WINDOWS else "build"
    run_cmd(["npm", "run", build_cmd])
    missing = missing_frontend_assets()
    if missing:
        print(f"  ❌ 缺少有效构建产物：{', '.join(missing)}，请重试 npm run {build_cmd}")
        sys.exit(1)
    print("  ✅ daisyUI、FlyonUI 与后台静态资源构建完成")


def run_migrations() -> None:
    """执行数据库迁移"""
    step("数据库迁移")

    manage = [VENV_PYTHON, "manage.py"]

    # makemigrations：检测模型变更生成迁移文件
    run_cmd([*manage, "makemigrations"], check=False)

    # migrate：应用迁移到数据库
    run_cmd([*manage, "migrate"])
    print("  ✅ 数据库迁移完成")


def init_data(no_admin: bool) -> None:
    """初始化基础数据（超级用户等）"""
    if no_admin:
        print("\n  ℹ️  跳过超级用户创建（--no-admin）")
        return

    step("初始化基础数据")

    init_script = PROJECT_ROOT / "scripts" / "init_data.py"
    if init_script.exists():
        run_cmd([VENV_PYTHON, str(init_script)])
        print("  ✅ 基础数据初始化完成")
        print("     管理员账号：admin / admin123456")
    else:
        print("  ⚠️  scripts/init_data.py 不存在，跳过初始化")


def start_server(host: str, port: int) -> None:
    """启动开发服务器"""
    step(f"启动开发服务器 → http://{host}:{port}")

    print("\n  🚀 服务器即将启动，按 Ctrl+C 停止")
    print("  如产品需要授权，请在浏览器打开页面并联网激活。\n")

    manage = [VENV_PYTHON, "manage.py"]
    run_cmd([*manage, "runserver", f"{host}:{port}"], check=False)


# ── 主流程 ────────────────────────────────────────────────────────────────────


def _read_site_name() -> str:
    """从 .env 或 .env.local 读取 SITE_NAME，用于启动横幅显示"""
    for env_file in (PROJECT_ROOT / ".env", PROJECT_ROOT / ".env.local"):
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                if line.startswith("SITE_NAME="):
                    return line.split("=", 1)[1].strip()
    return "项目"


def prepare_project(args: argparse.Namespace) -> None:
    """已完成初始化的默认本地环境可直接启动。"""
    marker = PROJECT_ROOT / ".venv" / ".startup-ready"
    setup_options = f"simpleui={args.simpleui}\nno_admin={args.no_admin}\n"
    local_settings = os.environ.get("DJANGO_SETTINGS_MODULE", "config.settings.dev")
    setup_inputs = ("uv.lock", "pyproject.toml")
    prepared = (
        not args.setup
        and local_settings == "config.settings.dev"
        and marker.is_file()
        and Path(VENV_PYTHON).is_file()
        and (PROJECT_ROOT / ".env").is_file()
        and (PROJECT_ROOT / "db.sqlite3").is_file()
        and marker.read_text(encoding="utf-8") == setup_options
        and all(
            (PROJECT_ROOT / source).stat().st_mtime_ns <= marker.stat().st_mtime_ns
            for source in setup_inputs
        )
    )
    build_frontend = not args.skip_css and (args.setup or missing_frontend_assets())
    if build_frontend:
        check_frontend_prerequisites()
    if prepared:
        print("  ℹ️  本地初始化已完成")
    else:
        marker.unlink(missing_ok=True)
        check_prerequisites()
        install_python_deps(args.simpleui)

    if build_frontend:
        build_css()
    elif args.skip_css:
        print("  ℹ️  跳过前端构建（--skip-css）")
    else:
        print("  ℹ️  使用已构建的前端静态资源")

    if not prepared:
        run_migrations()
        init_data(no_admin=args.no_admin)
        if local_settings == "config.settings.dev":
            marker.write_text(setup_options, encoding="utf-8")


def main() -> None:
    site_name = _read_site_name()
    title = f"{site_name} 一键启动工具"
    # 中文字符占两个显示宽度，用 ljust 补齐方框
    padded = title + " " * max(0, 42 - sum(2 if ord(c) > 127 else 1 for c in title))
    print()
    print(f"  ╔{'═' * 46}╗")
    print(f"  ║  {padded}  ║")
    print(f"  ╚{'═' * 46}╝")
    print()

    args = parse_args()

    try:
        prepare_project(args)
        start_server(host=args.host, port=args.port)

    except KeyboardInterrupt:
        print("\n\n  👋 已停止")
        sys.exit(0)


if __name__ == "__main__":
    main()
