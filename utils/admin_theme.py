"""后台管理 UI 主题（django-unfold / django-simpleui）全局配置与装配入口。

本模块是整个脚手架切换 admin UI 主题的唯一出口，供 config/settings/base.py 调用：

- ``validate_admin_ui(value)``：校验 ADMIN_UI 取值（unfold / simpleui）；
- ``build_third_party_apps(admin_ui)``：返回需前置注册的主题 app 列表；
- ``build_theme_settings(...)``：返回需合并进全局 settings 的主题配置 dict；
- ``ModelAdmin`` / ``UserAdmin``：按当前主题解析的兼容基类，业务 admin.py 只需
  从这里导入即可「一套代码、双主题可用」。

设计要点：
- base.py 在 ``env.read_env()`` 之前就会 import 本模块，因此基类不能在模块加载时
  立即绑定；改用 PEP 562 模块级 ``__getattr__`` 延迟解析，等到各 app 的 admin.py
  被导入时（此时 settings 已就绪）再按 ``settings.ADMIN_UI`` 选择真正的基类。
- 具体的 UNFOLD / SIMPLEUI_* 键名以已安装版本的官方文档 / 源码为准。
"""

from __future__ import annotations

from importlib.util import find_spec
from typing import TYPE_CHECKING, Any

from django.core.exceptions import ImproperlyConfigured
from django.urls import reverse_lazy

from utils.branding import site_logo_url

if TYPE_CHECKING:
    from django.http import HttpRequest

# ----------------------------- 主题常量 -----------------------------
DEFAULT_ADMIN_UI = "unfold"
# 支持的后台 UI 主题；非法取值启动即报错，避免拼写错误导致静默降级
ADMIN_UI_CHOICES = ("unfold", "simpleui")


def validate_admin_ui(value: str | None) -> str:
    """校验并规范化 ADMIN_UI 取值，空值回退默认主题。"""
    ui = (value or DEFAULT_ADMIN_UI).strip().lower()
    if ui not in ADMIN_UI_CHOICES:
        raise ImproperlyConfigured(
            f"ADMIN_UI={value!r} 不受支持，可选值：{', '.join(ADMIN_UI_CHOICES)}"
        )
    return ui


def build_third_party_apps(admin_ui: str) -> list[str]:
    """返回主题 app 列表；必须置于 django.contrib.admin 之前以覆盖其模板。

    - unfold：注册 ``unfold``，其 DefaultAppConfig.ready() 会把 admin.site 替换为
      UnfoldAdminSite，从而全站后台套用 unfold 样式；
    - simpleui：注册 ``simpleui``，它通过覆盖 admin 模板生效，无需替换 AdminSite。
    """
    ui = validate_admin_ui(admin_ui)
    if ui == "unfold":
        return ["unfold"]
    return ["simpleui"]


def check_admin_theme_dependency(admin_ui: str) -> None:
    """为显式选用但尚未安装的主题提供启动指引。"""
    if admin_ui == "simpleui" and find_spec("simpleui") is None:
        raise ImproperlyConfigured(
            "ADMIN_UI=simpleui 需要 django-simpleui。请执行 uv sync --extra simpleui，"
            "或将 ADMIN_UI 设置为 unfold。"
        )


# ----------------------------- 统一菜单定义 -----------------------------
# 业务菜单的唯一数据源：unfold / simpleui 两侧都从这里渲染，保证两个主题下
# 菜单分组顺序、入口一致。每个分组声明一个 settings 开关名，build 时按开关过滤。
#
# - unfold_icon：unfold 侧边栏 material icon 名；
# - simpleui_icon：simpleui Font Awesome 类名；
# - models：分组下的模型入口，reverse 目标为对应 admin changelist。
_ADMIN_MENU_DEFINITION: list[dict[str, Any]] = [
    {
        "key": "accounts",
        "title": "用户账户",
        "unfold_icon": "people",
        "simpleui_icon": "fas fa-user",
        "setting": "ADMIN_MENU_SHOW_ACCOUNTS",
        "models": [
            {
                "title": "用户管理",
                "unfold_icon": "people",
                "simpleui_icon": "fas fa-user-check",
                "url_name": "admin:accounts_user_changelist",
            },
        ],
    },
    {
        "key": "files",
        "title": "文件管理",
        "unfold_icon": "folder",
        "simpleui_icon": "fas fa-folder-open",
        "setting": "ADMIN_MENU_SHOW_FILES",
        "models": [
            {
                "title": "文件列表",
                "unfold_icon": "folder",
                "simpleui_icon": "fas fa-file-alt",
                "url_name": "admin:files_fileentry_changelist",
            },
        ],
    },
    {
        "key": "notifications",
        "title": "消息通知",
        "unfold_icon": "notifications",
        "simpleui_icon": "fas fa-bell",
        "setting": "ADMIN_MENU_SHOW_NOTIFICATIONS",
        "models": [
            {
                "title": "消息",
                "unfold_icon": "notifications",
                "simpleui_icon": "fas fa-envelope",
                "url_name": "admin:notifications_message_changelist",
            },
            {
                "title": "收件记录",
                "unfold_icon": "mark_email_read",
                "simpleui_icon": "fas fa-inbox",
                "url_name": "admin:notifications_messagerecipient_changelist",
            },
        ],
    },
    {
        "key": "audit",
        "title": "操作日志",
        "unfold_icon": "receipt_long",
        "simpleui_icon": "fas fa-clipboard-list",
        "setting": "ADMIN_MENU_SHOW_AUDIT",
        "models": [
            {
                "title": "操作日志",
                "unfold_icon": "receipt_long",
                "simpleui_icon": "fas fa-list",
                "url_name": "admin:audit_operationlog_changelist",
            },
        ],
    },
    {
        "key": "celery_beat",
        "title": "周期任务",
        "unfold_icon": "event",
        "simpleui_icon": "fas fa-clock",
        "setting": "ADMIN_MENU_SHOW_CELERY",
        "models": [
            {
                "title": "定时任务",
                "unfold_icon": "event",
                "simpleui_icon": "fas fa-calendar-check",
                "url_name": "admin:django_celery_beat_periodictask_changelist",
            },
        ],
    },
    {
        "key": "celery_results",
        "title": "异步任务结果",
        "unfold_icon": "task",
        "simpleui_icon": "fas fa-clipboard-check",
        "setting": "ADMIN_MENU_SHOW_CELERY",
        "models": [
            {
                "title": "任务结果",
                "unfold_icon": "task",
                "simpleui_icon": "fas fa-list-check",
                "url_name": "admin:django_celery_results_taskresult_changelist",
            },
            {
                "title": "任务组结果",
                "unfold_icon": "layers",
                "simpleui_icon": "fas fa-layer-group",
                "url_name": "admin:django_celery_results_groupresult_changelist",
            },
        ],
    },
    {
        "key": "seedkit",
        "title": "数据初始化",
        "unfold_icon": "database",
        "simpleui_icon": "fas fa-database",
        "setting": "ADMIN_MENU_SHOW_SEEDKIT",
        "models": [
            {
                "title": "初始化记录",
                "unfold_icon": "database",
                "simpleui_icon": "fas fa-play-circle",
                "url_name": "admin:seedkit_seedrun_changelist",
            },
            {
                "title": "初始化日志",
                "unfold_icon": "notes",
                "simpleui_icon": "fas fa-file-alt",
                "url_name": "admin:seedkit_seedrunlog_changelist",
            },
        ],
    },
]


def _menu_groups_visible(menu_settings: dict[str, bool]) -> list[dict[str, Any]]:
    """按 settings 开关过滤可见分组；未声明开关的分组默认显示。"""
    return [group for group in _ADMIN_MENU_DEFINITION if menu_settings.get(group["setting"], True)]


def _unfold_sidebar_navigation(
    menu_settings: dict[str, bool] | None = None,
) -> list[dict[str, Any]]:
    """unfold 侧边栏导航：按统一菜单定义渲染，受配置开关控制显隐。

    unfold 的分组结构为 ``{"items": [...]}``；每个模型项直接平铺为可点击入口。
    unfold 使用自带的站点首页（``/admin/``），不额外注入统计入口。
    """
    groups = _menu_groups_visible(menu_settings or {})
    return [
        {
            "items": [
                {
                    "title": model["title"],
                    "icon": model["unfold_icon"],
                    "link": reverse_lazy(model["url_name"]),
                }
                for group in groups
                for model in group["models"]
            ]
        }
    ]


def _simpleui_menus(menu_settings: dict[str, bool] | None = None) -> list[dict[str, Any]]:
    """simpleui 自定义菜单：按统一菜单定义渲染分组 + models 入口。

    - ``system_keep: False`` 时 simpleui 用此列表完全替换系统默认菜单，
      因此分组顺序即最终菜单顺序（业务模块在前、异步结果在后）；
    - 「首页」统计页由 simpleui 自带首页 tab（``SIMPLEUI_HOME_PAGE``）承载，
      不在这里重复注入菜单项。
    """
    groups = _menu_groups_visible(menu_settings or {})
    return [
        {
            "name": group["title"],
            "icon": group["simpleui_icon"],
            "models": [
                {
                    "name": model["title"],
                    "icon": model["simpleui_icon"],
                    "url": reverse_lazy(model["url_name"]),
                }
                for model in group["models"]
            ],
        }
        for group in groups
    ]


def environment_callback(request: HttpRequest) -> str:
    """unfold 顶部环境角标：dev 绿色、prod 红色，基于 DEBUG / SETTINGS_MODULE。"""
    from django.conf import settings
    from django.utils.html import format_html

    is_prod = settings.SETTINGS_MODULE.endswith("prod") or not settings.DEBUG
    label = "生产环境" if is_prod else "开发环境"
    color = "#dc2626" if is_prod else "#16a34a"
    return format_html(
        '<span style="background:{color};color:#fff;padding:2px 8px;'
        'border-radius:9999px;font-size:12px;">{label}</span>',
        color=color,
        label=label,
    )


def _build_unfold_settings(
    *,
    site_name: str,
    debug: bool,
    menu_settings: dict[str, bool] | None = None,
) -> dict[str, Any]:
    """构造 Unfold 配置，保留主题的标题和图标布局。"""
    config: dict[str, Any] = {
        # ---- 站点品牌 ----
        "SITE_TITLE": site_name,
        "SITE_HEADER": site_name,
        "SITE_SYMBOL": site_name[:1].upper(),
        "SITE_ICON": site_logo_url,
        "SITE_URL": "/",
        # ---- 顶部栏与扩展开关 ----
        "SHOW_HISTORY": True,
        "SHOW_VIEW_ON_SITE": True,
        "SHOW_SEARCH": True,
        "SHOW_SETTINGS": True,
        "ENVIRONMENT": "utils.admin_theme.environment_callback",
        # ---- 侧边栏导航分组 ----
        "SIDEBAR": {
            "show_search": True,
            "show_all_applications": True,
            "navigation": _unfold_sidebar_navigation(menu_settings),
        },
        # ---- 登录页 ----
        # redirect_after 指向 unfold 自带的站点首页（/admin/），保留默认 app 列表视图
        "LOGIN": {
            "image": None,
            "redirect_after": reverse_lazy("admin:index"),
        },
        # 允许深色/浅色主题切换
        "THEME_LOCK": False,
        # ---- 颜色主题：primary 主色调（dev 绿、prod 蓝）----
        "COLORS": {
            "primary": {
                "500": "22 163 74" if debug else "37 99 235",
                "600": "21 128 61" if debug else "29 78 216",
            }
        },
    }
    return config


# ----------------------------- SimpleUI 配置 -----------------------------
def _build_simpleui_settings(menu_settings: dict[str, bool] | None = None) -> dict[str, Any]:
    """构造 SIMPLEUI_* 平铺配置（基础配置 + 自定义菜单 + 净化项）。

    说明：当前 simpleui 版本已内置本地静态资源（无 CDN 依赖），无需 SIMPLEUI_STATIC_OFFLINE。
    ``SIMPLEUI_CONFIG`` 用自定义菜单完全替换系统默认菜单（``system_keep: False``），
    分组顺序由 ``_ADMIN_MENU_DEFINITION`` 决定，显隐受 menu_settings 开关控制。
    """
    settings_map: dict[str, Any] = {
        # ---- 基础配置 ----
        "SIMPLEUI_HOME_PAGE": reverse_lazy("admin-dashboard"),
        "SIMPLEUI_HOME_TITLE": "首页",
        "SIMPLEUI_HOME_ICON": "fa fa-home",
        "SIMPLEUI_INDEX": reverse_lazy("admin:index"),
        "SIMPLEUI_DEFAULT_THEME": "admin.lte.css",
        "SIMPLEUI_ICON": {
            "异步任务结果": "fas fa-clipboard-check",
            "任务结果": "fas fa-list-check",
            "任务组结果": "fas fa-layer-group",
            "Celery Results": "fas fa-clipboard-check",
            "Task results": "fas fa-list-check",
            "Group results": "fas fa-layer-group",
        },
        # ---- 自定义菜单：完全替换系统默认菜单，按统一菜单定义渲染 ----
        "SIMPLEUI_CONFIG": {
            "system_keep": False,
            "menus": _simpleui_menus(menu_settings),
        },
        # ---- 净化项：关闭上报分析与登录页粒子动画 ----
        "SIMPLEUI_ANALYSIS": False,
        "SIMPLEUI_LOGIN_PARTICLES": False,
        # 首页服务器信息 / 快捷操作面板开关
        "SIMPLEUI_HOME_INFO": False,
        "SIMPLEUI_HOME_QUICK": True,
    }
    return settings_map


def build_theme_settings(
    admin_ui: str,
    *,
    site_name: str,
    debug: bool = False,
    menu_settings: dict[str, bool] | None = None,
) -> dict[str, Any]:
    """按当前主题返回需合并进全局 settings 的配置 dict。"""
    ui = validate_admin_ui(admin_ui)
    if ui == "unfold":
        return {
            "UNFOLD": _build_unfold_settings(
                site_name=site_name,
                debug=debug,
                menu_settings=menu_settings,
            )
        }
    return _build_simpleui_settings(menu_settings)


# ----------------------------- 兼容基类（延迟解析） -----------------------------
def _resolve_admin_ui() -> str:
    """在 settings 就绪后解析当前主题；未就绪时回退默认值。"""
    try:
        from django.conf import settings

        if settings.configured:
            return validate_admin_ui(getattr(settings, "ADMIN_UI", DEFAULT_ADMIN_UI))
    except Exception:  # noqa: BLE001 - settings 尚未就绪时的兜底
        pass
    return DEFAULT_ADMIN_UI


def _resolve_base_class(name: str) -> Any:
    """按当前主题返回 ModelAdmin / UserAdmin 兼容基类。"""
    ui = _resolve_admin_ui()
    if ui == "unfold":
        from unfold.admin import ModelAdmin as UnfoldModelAdmin

        if name == "UserAdmin":
            # unfold 未提供 UserAdmin，复用原生 auth UserAdmin 即可正常渲染
            from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

            return DjangoUserAdmin
        return UnfoldModelAdmin

    from django.contrib.admin import ModelAdmin as DjangoModelAdmin

    if name == "UserAdmin":
        from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

        return DjangoUserAdmin
    return DjangoModelAdmin


def __getattr__(name: str) -> Any:
    """PEP 562 模块级延迟属性：按需解析 ModelAdmin / UserAdmin 基类。

    app 的 admin.py 在 django.setup() 之后导入本模块，此时 settings 已就绪，
    可据 ADMIN_UI 选择正确的基类，实现「一套 admin 代码、双主题可用」。
    """
    if name in ("ModelAdmin", "UserAdmin"):
        return _resolve_base_class(name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
