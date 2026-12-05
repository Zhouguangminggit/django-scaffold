"""文件管理模块测试。

文件管理为后台型能力（前台页面已移除），覆盖：上传落盘、
selector 可见性与访问隔离、删除清理物理文件、超大 / 非法类型拒绝、
后台 Admin 只读管理边界。
"""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.files.models import FileCategory, FileEntry
from apps.files.selectors import get_accessible_file, visible_files
from apps.files.services import delete_file, save_upload

User = get_user_model()

PASSWORD = "StrongPwd123"


def _upload(name="report.txt", content=b"hello", content_type="text/plain"):
    return SimpleUploadedFile(name, content, content_type=content_type)


@pytest.fixture
def alice(db):
    return User.objects.create_user(username="alice", password=PASSWORD)


@pytest.fixture
def admin_user(db):
    return User.objects.create_user(username="admin2", password=PASSWORD, is_staff=True)


# ----------------------------- services 直接复用 -----------------------------
@pytest.mark.django_db
def test_save_upload_creates_entry_and_file(alice, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    entry = save_upload(_upload(), user=alice, category=FileCategory.DOCUMENT)
    assert entry.pk
    assert entry.original_name == "report.txt"
    assert entry.size > 0
    assert entry.file.name.startswith(f"uploads/{alice.pk}/")
    assert entry.file.storage.exists(entry.file.name)


@pytest.mark.django_db
def test_save_upload_rejects_bad_extension(alice, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    with pytest.raises(ValidationError):
        save_upload(_upload(name="evil.exe"), user=alice)


@pytest.mark.django_db
def test_save_upload_rejects_oversize(alice, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    big = _upload(name="big.txt", content=b"x" * (2 * 1024 * 1024))
    with pytest.raises(ValidationError):
        save_upload(big, user=alice, max_bytes=1024)


@pytest.mark.django_db
def test_delete_file_removes_physical(alice, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    entry = save_upload(_upload(), user=alice)
    stored = entry.file.name
    delete_file(entry)
    assert not FileEntry.objects.filter(pk=entry.pk).exists()
    assert not entry.file.storage.exists(stored)


# ----------------------------- selector 可见性隔离 -----------------------------
@pytest.mark.django_db
def test_visible_files_only_own_for_normal_user(alice, admin_user, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    mine = save_upload(_upload(name="mine.txt"), user=alice)
    theirs = save_upload(_upload(name="theirs.txt"), user=admin_user)

    entries = visible_files(alice)
    assert mine in entries
    assert theirs not in entries

    # staff 可见全部
    assert theirs in visible_files(admin_user)


@pytest.mark.django_db
def test_visible_files_category_filter(alice, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    doc = save_upload(_upload(name="a.txt"), user=alice, category=FileCategory.DOCUMENT)
    img = save_upload(_upload(name="b.png"), user=alice, category=FileCategory.IMAGE)
    assert list(visible_files(alice, category=FileCategory.DOCUMENT)) == [doc]
    assert img not in visible_files(alice, category=FileCategory.DOCUMENT)


@pytest.mark.django_db
def test_get_accessible_file_permission(alice, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    entry = save_upload(_upload(name="secret.txt"), user=alice)

    mallory = User.objects.create_user(username="mallory", password=PASSWORD)
    assert get_accessible_file(mallory, entry.pk) is None
    assert get_accessible_file(alice, entry.pk) == entry
    assert get_accessible_file(alice, 999999) is None


# ----------------------------- 后台 Admin 管理边界 -----------------------------
@pytest.mark.django_db
def test_admin_changelist_visible_for_staff_and_add_denied(
    client, alice, admin_user, tmp_path, settings
):
    settings.MEDIA_ROOT = tmp_path
    save_upload(_upload(name="mine.txt"), user=alice)
    admin_user.user_permissions.add(
        Permission.objects.get(codename="view_fileentry"),
        Permission.objects.get(codename="change_fileentry"),
    )

    client.force_login(admin_user)
    resp = client.get(reverse("admin:files_fileentry_changelist"))
    assert resp.status_code == 200
    assert "mine.txt" in resp.content.decode()

    # 后台禁止手动新增文件记录
    add_resp = client.get(reverse("admin:files_fileentry_add"))
    assert add_resp.status_code == 403


@pytest.mark.django_db
def test_admin_pages_require_staff(client, alice):
    client.force_login(alice)
    resp = client.get(reverse("admin:files_fileentry_changelist"))
    assert resp.status_code == 302
    assert "/admin/login/" in resp["Location"]
