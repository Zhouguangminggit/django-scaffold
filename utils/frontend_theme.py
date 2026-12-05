"""前台 UI 内核（daisyUI / FlyonUI）与主题预设的全局配置与装配入口。

本模块是脚手架切换前台 UI 的唯一出口，供 config/settings/base.py 调用：

- ``validate_frontend_ui(value)``：校验 FRONTEND_UI 取值（daisyui / flyonui）；
- ``validate_frontend_theme(ui, value)``：校验 FRONTEND_THEME 在该内核下的合法值；
- ``build_frontend_settings(ui, theme)``：返回需合并进全局 settings 的前端配置 dict。

设计要点：
- base.py 在 ``env.read_env()`` 之前就会 import 本模块，因此保持纯函数形态：
  参数进、结果出，import 期不读取 settings / env。
- 主题注册名三者同一字符串：CSS ``@plugin ... themes`` 注册名 = FRONTEND_THEME
  合法值 = ``<html data-theme>`` 值，无映射表。名单唯一数据源为
  ``FRONTEND_THEME_PRESETS``，与 CSS 入口的一致性由 tests/test_frontend_theme.py
  的产物选择器守护测试保证。
- 表单控件类串完整字面量保留在本模块内，Tailwind ``@source "../../utils"``
  可提取；业务 forms 在 __init__ 期读取 settings.FRONTEND_FORM_CLASSES。
"""

from __future__ import annotations

from django.core.exceptions import ImproperlyConfigured

# ----------------------------- 内核常量 -----------------------------
DEFAULT_FRONTEND_UI = "daisyui"
# 支持的前台 UI 内核；非法取值启动即报错，避免拼写错误导致静默降级
FRONTEND_UI_CHOICES = ("daisyui", "flyonui")

# 主题预设唯一数据源：内核 -> 主题名 -> 风格说明（供文档与调试展示）。
# 新增主题时同步修改对应 CSS 入口（static/css/base.css / flyonui.css）的 themes 注册。
FRONTEND_THEME_PRESETS: dict[str, dict[str, str]] = {
    "daisyui": {
        "light": "冷白默认（内置）",
        "dark": "深色兜底（内置）",
        "corporate": "商务蓝、小圆角、平面边框感、紧凑（内置）",
        "warm": "琥珀陶土暖色、大圆角软阴影、宽松（自定义）",
    },
    "flyonui": {
        "shadcn": "中性灰近黑、边框主导、紧凑（内置，默认）",
        "luxury": "深黑金色、衬线 premium 质感（内置）",
        "soft": "粉紫 pastel、大圆角大软阴影（内置）",
        "light": "浅色兜底（内置）",
        "dark": "深色兜底（内置）",
    },
}

_DEFAULT_THEMES = {"daisyui": "light", "flyonui": "shadcn"}

# 两内核共享的语义表单控件类子集（input/select/textarea 两库同名）。
# 文件控件例外：daisyUI 用 file-input，FlyonUI 复用 input（样式 ::file-selector-button）。
# 不含 daisyUI v4 遗留的 *-bordered（v5 已失效）。
FRONTEND_FORM_CLASSES: dict[str, dict[str, str]] = {
    "daisyui": {
        "input": "input w-full",
        "textarea": "textarea w-full",
        "select": "select w-full",
        "file_input": "file-input w-full",
    },
    "flyonui": {
        "input": "input w-full",
        "textarea": "textarea w-full",
        "select": "select w-full",
        "file_input": "input w-full",
    },
}

# tabs 容器变体类两库不同名（daisyUI: tabs-box；FlyonUI: tabs-bordered），
# 由模板以 {{ FRONTEND_TABS_CLASS }} 取值，tabs/tab/tab-active 基础类两库同构。
FRONTEND_TABS_CLASSES: dict[str, str] = {
    "daisyui": "tabs-box",
    "flyonui": "tabs-bordered",
}

# 消息提示（Toast）基类按内核取形态：daisyUI 用实心 alert，FlyonUI 用浅色 alert-soft。
# alert-{info,success,warning,error} 语义后缀两库同构，模板与 common.js 统一取
# {{ FRONTEND_ALERT_BASE_CLASS }}，不写死单内核类名。
FRONTEND_ALERT_BASE_CLASSES: dict[str, str] = {
    "daisyui": "alert",
    "flyonui": "alert alert-soft",
}


def validate_frontend_ui(value: str | None) -> str:
    """校验并规范化 FRONTEND_UI 取值，空值回退默认内核。"""
    ui = (value or DEFAULT_FRONTEND_UI).strip().lower()
    if ui not in FRONTEND_UI_CHOICES:
        raise ImproperlyConfigured(
            f"FRONTEND_UI={value!r} 不受支持，可选值：{', '.join(FRONTEND_UI_CHOICES)}"
        )
    return ui


def validate_frontend_theme(ui: str, value: str | None) -> str:
    """校验 FRONTEND_THEME 在指定内核下的合法值，空值回退该内核默认主题。"""
    ui = validate_frontend_ui(ui)
    presets = FRONTEND_THEME_PRESETS[ui]
    theme = (value or "").strip().lower()
    if not theme:
        return _DEFAULT_THEMES[ui]
    if theme not in presets:
        raise ImproperlyConfigured(
            f"FRONTEND_THEME={value!r} 在 FRONTEND_UI={ui} 下不可用，可选值：{', '.join(presets)}"
        )
    return theme


def build_frontend_settings(ui: str, theme: str | None) -> dict:
    """返回需合并进全局 settings 的前端配置。

    - FRONTEND_CSS：当前内核的编译产物（static/ 相对路径）；
    - FRONTEND_JS：当前内核附加 JS（flyonui 交互组件运行时）；
    - FRONTEND_FORM_CLASSES：表单控件类串，业务 forms 统一取值；
    - FRONTEND_TABS_CLASS：当前内核的 tabs 容器变体类；
    - FRONTEND_ALERT_BASE_CLASS：当前内核的消息提示基类；
    - FRONTEND_THEMES：当前内核主题名单（供文档 / 调试）。
    """
    ui = validate_frontend_ui(ui)
    theme = validate_frontend_theme(ui, theme)
    return {
        "FRONTEND_UI": ui,
        "FRONTEND_THEME": theme,
        "FRONTEND_CSS": "css/dist/base.css" if ui == "daisyui" else "css/dist/flyonui.css",
        "FRONTEND_JS": [] if ui == "daisyui" else ["js/dist/flyonui.js"],
        "FRONTEND_FORM_CLASSES": dict(FRONTEND_FORM_CLASSES[ui]),
        "FRONTEND_TABS_CLASS": FRONTEND_TABS_CLASSES[ui],
        "FRONTEND_ALERT_BASE_CLASS": FRONTEND_ALERT_BASE_CLASSES[ui],
        "FRONTEND_THEMES": dict(FRONTEND_THEME_PRESETS[ui]),
    }
