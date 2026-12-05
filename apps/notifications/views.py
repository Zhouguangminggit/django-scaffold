"""消息通知视图（动作端点）。

通知内容统一在个人中心「我的通知」Tab 展示，本模块不再提供独立列表 / 详情页，
只保留标记已读 / 全部已读 / 删除三类 POST 动作端点。
所有访问均需登录，且严格限定用户只能操作自己的收件记录。
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.text import Truncator
from django.views.decorators.http import require_POST

from . import selectors
from .services import delete_for_user, mark_all_read, mark_read


def _profile_tab_url() -> str:
    """动作完成后的回跳目标：个人中心「我的通知」Tab。"""
    return f"{reverse('accounts:profile')}#tab=notifications"


@login_required
@require_POST
def mark_read_view(request: HttpRequest, pk: int) -> HttpResponse:
    """标记单条已读。fetch 请求返回 JSON（Tab 内展开即读，不整页刷新）。"""
    recipient = get_object_or_404(selectors.inbox(request.user), pk=pk)
    mark_read(recipient)
    if request.headers.get("X-Requested-With") == "fetch":
        return JsonResponse({"ok": True})
    return redirect(_profile_tab_url())


@login_required
@require_POST
def mark_all_read_view(request: HttpRequest) -> HttpResponse:
    """全部标记已读（POST）。"""
    updated = mark_all_read(request.user)
    if updated:
        messages.success(request, f"已将 {updated} 条未读消息标记为已读")
    else:
        messages.info(request, "当前没有未读消息，无需处理")
    return redirect(_profile_tab_url())


@login_required
@require_POST
def delete_view(request: HttpRequest, pk: int) -> HttpResponse:
    """删除单条收件记录（POST，软删除）。"""
    recipient = get_object_or_404(selectors.inbox(request.user), pk=pk)
    delete_for_user(recipient)
    # 标题最长 200 字，截断后 Toast 不会被撑成长条
    title = Truncator(recipient.message.title).chars(24)
    messages.success(request, f"通知「{title}」已删除")
    return redirect(_profile_tab_url())
