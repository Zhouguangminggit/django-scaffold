"""操作日志模块测试。

覆盖：装饰器对登录 / 登出 / 注册的记录、文件上传（头像端点）记录、
装饰器动态埋点语义、匿名（登录失败）不记录、record_operation 直接调用、后台只读权限。
"""

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpResponse
from django.test import RequestFactory

from apps.audit.decorators import log_operation
from apps.audit.models import OperationAction, OperationLog
from apps.audit.services import record_operation

User = get_user_model()

PASSWORD = "StrongPwd123"


@pytest.fixture
def alice(db):
    return User.objects.create_user(username="alice", password=PASSWORD)


# ----------------------------- 认证类埋点 -----------------------------
@pytest.mark.django_db
def test_login_records_log(client, alice):
    client.post("/accounts/login/", {"username": "alice", "password": PASSWORD})
    log = OperationLog.objects.filter(action=OperationAction.LOGIN).first()
    assert log is not None
    assert log.user == alice
    assert log.username == "alice"
    assert log.module == "accounts"


@pytest.mark.django_db
def test_failed_login_not_recorded(client, alice):
    client.post("/accounts/login/", {"username": "alice", "password": "wrong-pass"})
    assert not OperationLog.objects.filter(action=OperationAction.LOGIN).exists()


@pytest.mark.django_db
def test_logout_records_authenticated_user(client, alice):
    client.force_login(alice)
    client.post("/accounts/logout/")
    log = OperationLog.objects.filter(action=OperationAction.LOGOUT).first()
    assert log is not None
    assert log.user == alice


@pytest.mark.django_db
def test_register_records_log(client):
    client.post(
        "/accounts/register/",
        {"username": "bob", "nickname": "Bob", "password1": PASSWORD, "password2": PASSWORD},
    )
    assert OperationLog.objects.filter(action=OperationAction.REGISTER, username="bob").exists()


# ----------------------------- 业务写操作埋点 -----------------------------
@pytest.mark.django_db
def test_file_upload_records_log(client, alice, tmp_path, settings):
    """文件上传埋点经由头像即时上传端点验证（前台文件页已移除，动作类型复用 FILE_UPLOAD）。"""
    settings.MEDIA_ROOT = tmp_path
    client.force_login(alice)
    client.post(
        "/accounts/profile/avatar/",
        {"avatar": SimpleUploadedFile("doc.png", b"\x89PNG fake", content_type="image/png")},
    )
    log = OperationLog.objects.filter(action=OperationAction.FILE_UPLOAD).first()
    assert log is not None
    assert log.object_repr == "doc.png"


@pytest.mark.django_db
def test_log_operation_records_detail(alice):
    """装饰器通用语义：视图内 request.audit_detail 作为操作对象记录（文件删除等后台型操作复用）。"""

    @log_operation(OperationAction.FILE_DELETE, module="files")
    def fake_view(request):
        request.audit_detail = "del.txt"
        return HttpResponse("ok")

    request = RequestFactory().post("/x")
    request.user = alice
    assert fake_view(request).status_code == 200

    log = OperationLog.objects.filter(action=OperationAction.FILE_DELETE).first()
    assert log is not None
    assert log.object_repr == "del.txt"
    assert log.user == alice


# ----------------------------- services 直接调用 -----------------------------
def test_record_operation_skips_anonymous():
    request = RequestFactory().get("/")

    class Anon:
        is_authenticated = False

    request.user = Anon()
    assert record_operation(request, OperationAction.LOGIN) is None


@pytest.mark.django_db
def test_record_operation_with_user(alice):
    request = RequestFactory().get("/", headers={"user-agent": "pytest-agent"})
    request.user = alice
    request.request_id = "abc123"
    log = record_operation(request, OperationAction.LOGIN, module="accounts", object_repr="obj")
    assert log is not None
    assert log.user_agent == "pytest-agent"
    assert log.request_id == "abc123"


# ----------------------------- 后台只读权限 -----------------------------
@pytest.mark.django_db
def test_admin_read_only(alice):
    from django.contrib import admin

    from apps.audit.admin import OperationLogAdmin

    site = admin.site
    model_admin = site._registry[OperationLog]
    request = RequestFactory().get("/admin/")
    request.user = alice
    assert model_admin.has_add_permission(request) is False
    assert model_admin.has_change_permission(request) is False
    assert isinstance(model_admin, OperationLogAdmin)
