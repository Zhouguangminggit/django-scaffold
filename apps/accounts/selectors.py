"""用户账户查询逻辑（selectors）。

视图与 services 通过 selectors 获取用户，避免直接散 filter 查询，
便于后续统一加缓存或扩展查询条件。
"""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password

User = get_user_model()


def get_user_by_id(pk: int):
    """按主键获取用户，不存在返回 None。"""
    return User.objects.filter(pk=pk).first()


def get_user_by_username(username: str):
    """按用户名获取用户，不存在返回 None。"""
    return User.objects.filter(username=username).first()


def user_exists(username: str) -> bool:
    """用户名是否已存在。"""
    return User.objects.filter(username=username).exists()


def get_demo_admin_credentials() -> dict[str, str] | None:
    """仅在显式启用且初始化凭据仍有效时展示。"""
    if not settings.SHOW_DEMO_ADMIN or not settings.DEFAULT_ADMIN_PASSWORD:
        return None
    user = User.objects.filter(
        username=settings.DEFAULT_ADMIN_USERNAME, is_active=True, is_superuser=True, is_staff=True
    ).first()
    password = settings.DEFAULT_ADMIN_PASSWORD
    if user and check_password(password, user.password):
        return {"username": user.username, "password": password}
    return None
