"""初始化项目基础数据。

用法（项目根目录）：
    uv run python scripts/init_data.py [--username admin] [--password admin123456] [--email admin@example.com]

说明：
- 幂等执行：超级用户已存在时跳过创建；
- 默认使用 dev 配置，可通过环境变量 DJANGO_SETTINGS_MODULE 覆盖；
- 后续业务模块（如字典、角色等）的基础数据可在此脚本中按模块追加。
"""

import argparse
import os
import sys
from pathlib import Path

# 保证直接执行脚本时项目根可导入（config / utils）
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from loguru import logger  # noqa: E402


def ensure_superuser(username: str, password: str, email: str) -> None:
    """幂等创建超级用户。"""
    user_model = get_user_model()
    if user_model.objects.filter(username=username).exists():
        logger.info("用户 {} 已存在，跳过创建。", username)
        return

    user_model.objects.create_superuser(
        username=username,
        password=password,
        email=email,
    )
    logger.info("超级用户 {} 已创建，可前往 /admin/ 登录后台。", username)


def main() -> None:
    parser = argparse.ArgumentParser(description="初始化项目基础数据（超级用户）")
    parser.add_argument("--username", default=settings.DEFAULT_ADMIN_USERNAME, help="管理员用户名")
    parser.add_argument("--password", default=settings.DEFAULT_ADMIN_PASSWORD, help="管理员密码")
    parser.add_argument("--email", default="admin@example.com", help="管理员邮箱")
    parser.add_argument("--demo-only", action="store_true", help="仅在启用演示模式时初始化")
    args = parser.parse_args()
    if args.demo_only and not settings.SHOW_DEMO_ADMIN:
        return
    if not args.username.strip() or not args.password.strip():
        parser.error("管理员用户名和密码不能为空")

    ensure_superuser(args.username, args.password, args.email)


if __name__ == "__main__":
    main()
