# FastMeld

## 项目定位

**FastMeld** 是一款面向在校学生与 Web 初学者的 **Python 全栈开发基座**（基于 Django 5.2），主打“前后端融为一体、一键启动、自带管理后台、9 套主题轻松换肤”，帮助开发者跳过繁琐的环境配置与基础模块开发，快速构建课设、毕设及独立 Web 业务系统。

> 完整产品介绍、核心卖点与独立站展示文案见 [docs/product/README.md](docs/product/README.md)。

## 客户包一键启动

解压 `szgy-scaffold_日期_时间.zip`，安装 Python 3.12+、uv 和 Node.js 22+（含 npm），在解压后的项目目录运行 `python scripts/startup.py`。启动工具会按锁文件安装前端依赖，构建 daisyUI、FlyonUI 和后台静态资源。通过 `.env` 的 `FRONTEND_UI` 和 `FRONTEND_THEME` 选择前台内核与主题。

如果终端使用较旧版本的 Node.js，启动工具会提示如何切换或安装。已有静态资源或只需要启动后端时，可显式传入 `--skip-css`。

本地初始化成功后，再次执行同一命令会复用已有环境和静态资源，直接启动服务。如果前端产物缺失，脚本会重新构建。修改模型、模板或前端构建配置后，可以执行 `python scripts/startup.py --setup` 主动重新准备环境。

## Windows 本地开发

安装 Python 3.12+、uv 和 Node.js 22 后，在项目根目录用 PowerShell 执行以下命令。

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
uv sync --locked
npm install
npm run build:win
uv run python manage.py migrate
uv run python scripts/init_data.py
uv run python manage.py runserver
```

也可执行 `python scripts/startup.py` 一键启动。其余 Make 目标可直接执行 Makefile 中对应的 uv、Python 或 npm 命令。

```powershell
uv run ruff format .
uv run ruff check . --fix
uv run ruff check .
uv run python manage.py check
uv run pytest
```

Windows 默认安装 Unfold。需要 SimpleUI 时，使用 `uv sync --locked --extra simpleui` 后在 `.env` 设置 `ADMIN_UI=simpleui`。一键启动时使用 `python scripts/startup.py --simpleui`。SimpleUI 2026.1.13 需要从源码构建。如果出现长路径错误，可将项目移至较短的目录，例如 `C:\src\app`，并在同一终端设置 `$env:UV_CACHE_DIR = 'C:\uv-cache'`（使用有写权限的目录），再执行安装。

本次调整涉及依赖和启动流程。模型、业务记录和展示资源的种子配置无需调整。
