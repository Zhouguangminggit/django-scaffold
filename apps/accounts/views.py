"""用户账户视图（函数视图 + 模板渲染）。

登录 / 注册 / 退出 / 个人中心。业务逻辑下沉 services，视图只负责编排请求。
"""

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from apps.audit.decorators import log_operation
from apps.audit.models import OperationAction
from apps.notifications import selectors as notifications_selectors
from apps.notifications import services as notifications_services
from utils.constants import ALLOWED_IMAGE_EXTENSIONS, MAX_UPLOAD_SIZE
from utils.decorators import anonymous_required
from utils.validators import validate_file_extension, validate_file_size

from .forms import LoginForm, PasswordUpdateForm, ProfileForm, RegisterForm
from .selectors import get_demo_admin_credentials
from .services import change_password, register_user, update_profile

# 个人中心右侧 Tab 注册表：业务模块扩展 Tab（订单 / 审核 / 收藏等）时，
# 在此追加 {"id", "label", "template"} 并提供对应模板片段即可，
# profile.html 统一渲染 Tab 按钮与内容面板，无需改动页面骨架。
PROFILE_TABS = [
    {"id": "profile", "label": "个人资料", "template": "accounts/_tab_profile.html"},
    {"id": "notifications", "label": "我的通知", "template": "notifications/_tab_inbox.html"},
    {"id": "password", "label": "修改密码", "template": "accounts/_tab_password.html"},
]

# 「我的通知」Tab 展示最近若干条收件记录（铃铛预览另有全量入口前的最新 5 条）
INBOX_TAB_LIMIT = 20


def _profile_tab_url(tab_id: str) -> str:
    """个人中心带 Tab 锚点的 URL；表单提交后回跳保持当前 Tab 激活。"""
    return f"{reverse('accounts:profile')}#tab={tab_id}"


@never_cache
@anonymous_required
@log_operation(OperationAction.LOGIN, module="accounts")
def login_view(request: HttpRequest) -> HttpResponse:
    """登录：用户名 + 密码。成功后回跳 next 或首页。"""
    form = LoginForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        login(request, user)
        messages.success(request, f"欢迎回来，{user.display_name}")
        next_url = request.POST.get("next") or request.GET.get("next") or "/"
        return redirect(next_url)
    return render(
        request,
        "accounts/login.html",
        {"form": form, "demo_admin": get_demo_admin_credentials()},
    )


@anonymous_required
@log_operation(OperationAction.REGISTER, module="accounts")
def register_view(request: HttpRequest) -> HttpResponse:
    """注册：成功后自动登录并进入个人中心。"""
    form = RegisterForm(data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        # 业务逻辑下沉 service：创建用户（含哈希密码）并发送注册欢迎通知
        user = register_user(
            username=form.cleaned_data["username"],
            nickname=form.cleaned_data["nickname"],
            password=form.cleaned_data["password1"],
        )
        login(request, user)
        messages.success(request, "注册成功，已自动登录，建议先完善个人资料")
        return redirect("accounts:profile")
    return render(request, "accounts/register.html", {"form": form})


@login_required
@log_operation(OperationAction.LOGOUT, module="accounts")
def logout_view(request: HttpRequest) -> HttpResponse:
    """退出登录（仅接受 POST，避免GET预取导致的意外登出）。"""
    if request.method == "POST":
        logout(request)
        messages.info(request, "已安全退出登录")
    return redirect("/")


@login_required
def profile_view(request: HttpRequest) -> HttpResponse:
    """个人中心：左侧头像与基础信息，右侧 Tab（资料编辑 / 改密，业务可扩展）。"""
    profile_form = ProfileForm(request.POST or None, instance=request.user)
    password_form = PasswordUpdateForm(request.user, data=None)

    if (
        request.method == "POST"
        and request.POST.get("form") == "profile"
        and profile_form.is_valid()
    ):
        update_profile(
            request.user,
            nickname=profile_form.cleaned_data["nickname"],
            email=profile_form.cleaned_data["email"],
            phone=profile_form.cleaned_data["phone"],
        )
        messages.success(request, "个人资料已保存")
        return redirect(_profile_tab_url("profile"))

    if request.method == "POST" and request.POST.get("form") == "password":
        password_form = PasswordUpdateForm(request.user, data=request.POST)
        if password_form.is_valid():
            change_password(
                request.user,
                old_password=password_form.cleaned_data["old_password"],
                new_password=password_form.cleaned_data["new_password1"],
            )
            # 未调用 update_session_auth_hash，改密后当前会话失效，提示重新登录
            messages.success(request, "密码修改成功，请使用新密码重新登录")
            return redirect(_profile_tab_url("password"))

    context = {
        "profile_form": profile_form,
        "password_form": password_form,
        "profile_tabs": PROFILE_TABS,
    }
    context.update(_notifications_tab_context(request))
    return render(request, "accounts/profile.html", context)


def _notifications_tab_context(request: HttpRequest) -> dict:
    """「我的通知」Tab 数据：收件箱列表、未读数与展开项。

    导航栏铃铛面板点击某条消息跳入时带 ?nid=，此处完成“打开即已读”（与原详情页语义一致）。
    """
    nid = request.GET.get("nid") or ""
    expanded_nid = ""
    if nid.isdigit():
        recipient = notifications_selectors.get_for_user(request.user, int(nid))
        if recipient is not None:
            notifications_services.mark_read(recipient)
            expanded_nid = str(recipient.pk)

    return {
        "inbox_entries": notifications_selectors.inbox(request.user)[:INBOX_TAB_LIMIT],
        "unread_total": notifications_selectors.unread_count(request.user),
        "expanded_nid": expanded_nid,
    }


@login_required
@require_POST
@log_operation(OperationAction.FILE_UPLOAD, module="accounts")
def avatar_update_view(request: HttpRequest) -> HttpResponse:
    """头像即时上传（JSON）：个人中心点击头像选文件后立即更新，不整页提交。"""
    uploaded = request.FILES.get("avatar")
    if uploaded is None:
        return JsonResponse({"ok": False, "message": "请选择图片文件"}, status=400)

    try:
        validate_file_size(uploaded, MAX_UPLOAD_SIZE)
        validate_file_extension(getattr(uploaded, "name", ""), ALLOWED_IMAGE_EXTENSIONS)
    except ValidationError as exc:
        return JsonResponse({"ok": False, "message": exc.messages[0]}, status=400)

    request.audit_detail = getattr(uploaded, "name", "")
    user = update_profile(request.user, avatar=uploaded)
    return JsonResponse({"ok": True, "avatar_url": user.avatar.url})
