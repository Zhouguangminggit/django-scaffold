"""模板全局上下文处理器。

在 settings.TEMPLATES 的 context_processors 中注册后，
所有模板无需显式传参即可获得这些变量。
"""

from django.conf import settings
from django.http import HttpRequest

from utils.branding import site_logo_url


def site_info(request: HttpRequest) -> dict:
    """注入站点信息与当前请求的 request-id。"""
    return {
        "SITE_NAME": getattr(settings, "SITE_NAME", "FastMeld"),
        "SITE_DESCRIPTION": getattr(
            settings,
            "SITE_DESCRIPTION",
            "面向在校学生与初学者的 Python 全栈 Web 开发基座",
        ),
        "SITE_LOGO": site_logo_url(request),
        "REQUEST_ID": getattr(request, "request_id", ""),
    }


def notification_badge(request: HttpRequest) -> dict:
    """为已登录用户注入未读消息数与最近消息预览，供导航栏铃铛面板全局使用。

    延迟导入 notifications，避免通用层与业务模块的循环依赖；
    未登录或模块未就绪时返回空值。
    """
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {"UNREAD_MESSAGE_COUNT": 0, "RECENT_MESSAGES": []}
    try:
        from apps.notifications import selectors

        return {
            "UNREAD_MESSAGE_COUNT": selectors.unread_count(user),
            "RECENT_MESSAGES": selectors.recent_inbox(user),
        }
    except Exception:  # noqa: BLE001 - 角标不应影响页面渲染
        return {"UNREAD_MESSAGE_COUNT": 0, "RECENT_MESSAGES": []}


def frontend_ui(request: HttpRequest) -> dict:
    """注入前台 UI 内核与主题配置，供 base.html 选择 CSS 产物 / data-theme / 内核 JS。"""
    return {
        "FRONTEND_UI": settings.FRONTEND_UI,
        "FRONTEND_THEME": settings.FRONTEND_THEME,
        "FRONTEND_CSS": settings.FRONTEND_CSS,
        "FRONTEND_JS": settings.FRONTEND_JS,
        "FRONTEND_TABS_CLASS": settings.FRONTEND_TABS_CLASS,
        "FRONTEND_ALERT_BASE_CLASS": settings.FRONTEND_ALERT_BASE_CLASS,
    }
