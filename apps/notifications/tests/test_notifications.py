"""消息通知模块测试。

覆盖：定向消息 / 全站公告 / 事件通知的发送与收件记录、已读与全部已读、
软删除隔离、用户间权限隔离、路由访问（列表/详情打开即已读/删除）、
注册欢迎事件、导航栏未读角标。
"""

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from apps.notifications.models import Message, MessageAudience, MessageLevel, MessageRecipient
from apps.notifications.selectors import inbox, unread_count
from apps.notifications.services import (
    delete_for_user,
    mark_all_read,
    mark_read,
    notify_user,
    publish_announcement,
    send_message,
)

User = get_user_model()

PASSWORD = "StrongPwd123"


@pytest.fixture
def alice(db):
    return User.objects.create_user(username="alice", password=PASSWORD, nickname="爱丽丝")


@pytest.fixture
def bob(db):
    return User.objects.create_user(username="bob", password=PASSWORD, nickname="鲍勃")


# ----------------------------- services 层 -----------------------------
@pytest.mark.django_db
def test_send_message_creates_recipients(alice, bob):
    message = send_message("测试标题", "测试正文", recipients=[alice, bob])
    assert message.audience == MessageAudience.DIRECTED
    assert MessageRecipient.objects.filter(message=message).count() == 2


@pytest.mark.django_db
def test_send_message_deduplicates_within_one_message(alice):
    # 同一用户重复出现在收件列表，唯一约束 + ignore_conflicts 仅产生一条记录
    message = send_message("重复", "内容", recipients=[alice, alice, alice])
    assert MessageRecipient.objects.filter(message=message, user=alice).count() == 1


@pytest.mark.django_db
def test_publish_announcement_expands_to_all_active_users(alice, bob):
    admin = User.objects.create_user(username="admin0", password=PASSWORD, is_active=True)
    inactive = User.objects.create_user(username="gone", password=PASSWORD, is_active=False)
    message = publish_announcement("公告", "全站公告内容")
    assert message.audience == MessageAudience.ANNOUNCEMENT
    recipients = set(
        MessageRecipient.objects.filter(message=message).values_list("user_id", flat=True)
    )
    assert recipients == {alice.pk, bob.pk, admin.pk}
    assert inactive.pk not in recipients


@pytest.mark.django_db
def test_notify_user_uses_system_audience(alice):
    message = notify_user(alice, "系统", "事件内容", level=MessageLevel.SUCCESS)
    assert message.audience == MessageAudience.SYSTEM
    assert message.level == MessageLevel.SUCCESS
    assert unread_count(alice) == 1


# ----------------------------- 已读 / 删除 -----------------------------
@pytest.mark.django_db
def test_mark_read_and_mark_all_read(alice, bob):
    notify_user(alice, "a1", "内容")
    notify_user(alice, "a2", "内容")
    notify_user(bob, "b1", "内容")

    entry = inbox(alice).first()
    mark_read(entry)
    entry.refresh_from_db()
    assert entry.is_read and entry.read_at is not None
    assert unread_count(alice) == 1

    updated = mark_all_read(alice)
    assert updated == 1
    assert unread_count(alice) == 0
    # 不影响其他用户
    assert unread_count(bob) == 1


@pytest.mark.django_db
def test_delete_is_soft_and_per_user(alice, bob):
    message = send_message("共享消息", "内容", recipients=[alice, bob])
    entry = MessageRecipient.objects.get(message=message, user=alice)
    delete_for_user(entry)
    assert MessageRecipient.objects.filter(pk=entry.pk).exists()  # 记录仍在，仅标记删除
    entry.refresh_from_db()
    assert entry.deleted
    # alice 收件箱不可见，bob 仍可见
    assert not inbox(alice).filter(message=message).exists()
    assert inbox(bob).filter(message=message).exists()


# ----------------------------- 个人中心「我的通知」Tab 与动作端点 -----------------------------
@pytest.mark.django_db
def test_profile_notifications_tab_lists_inbox(client, alice):
    notify_user(alice, "Tab 消息", "Tab 正文")
    c = Client()
    c.force_login(alice)
    body = c.get("/accounts/profile/").content.decode()
    assert "我的通知" in body
    assert "Tab 消息" in body


@pytest.mark.django_db
def test_nid_query_marks_read_and_expands(client, alice):
    """铃铛面板点击消息跳入：?nid= 打开即已读，并把该条作为展开项传给 Tab。"""
    notify_user(alice, "铃铛直达", "正文")
    entry = MessageRecipient.objects.get(user=alice)
    c = Client()
    c.force_login(alice)
    resp = c.get(f"/accounts/profile/?nid={entry.pk}")
    assert resp.status_code == 200
    assert f'openNid: "{entry.pk}"' in resp.content.decode()
    entry.refresh_from_db()
    assert entry.is_read


@pytest.mark.django_db
def test_nid_of_other_user_not_read_or_expanded(client, alice, bob):
    notify_user(alice, "私密", "内容")
    entry = MessageRecipient.objects.get(user=alice)
    c = Client()
    c.force_login(bob)
    resp = c.get(f"/accounts/profile/?nid={entry.pk}")
    assert resp.status_code == 200
    assert f'openNid: "{entry.pk}"' not in resp.content.decode()
    entry.refresh_from_db()
    assert not entry.is_read


@pytest.mark.django_db
def test_mark_read_ajax_returns_json(client, alice):
    notify_user(alice, "1", "内容")
    entry = MessageRecipient.objects.get(user=alice)
    c = Client()
    c.force_login(alice)
    resp = c.post(f"/notifications/{entry.pk}/read/", headers={"x-requested-with": "fetch"})
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}
    entry.refresh_from_db()
    assert entry.is_read


@pytest.mark.django_db
def test_mark_read_plain_redirects_to_tab(client, alice):
    notify_user(alice, "1", "内容")
    entry = MessageRecipient.objects.get(user=alice)
    c = Client()
    c.force_login(alice)
    resp = c.post(f"/notifications/{entry.pk}/read/")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("#tab=notifications")


@pytest.mark.django_db
def test_mark_read_get_not_allowed(client, alice):
    c = Client()
    c.force_login(alice)
    assert c.get("/notifications/1/read/").status_code == 405


@pytest.mark.django_db
def test_action_endpoints_require_login(client):
    resp = client.post("/notifications/1/read/")
    assert resp.status_code == 302
    assert "/accounts/login/" in resp["Location"]


@pytest.mark.django_db
def test_delete_view_post(client, alice):
    notify_user(alice, "待删除", "内容")
    entry = MessageRecipient.objects.get(user=alice)
    c = Client()
    c.force_login(alice)
    resp = c.post(f"/notifications/{entry.pk}/delete/")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("#tab=notifications")
    entry.refresh_from_db()
    assert entry.deleted


@pytest.mark.django_db
def test_mark_all_read_view(client, alice):
    notify_user(alice, "1", "内容")
    notify_user(alice, "2", "内容")
    c = Client()
    c.force_login(alice)
    resp = c.post("/notifications/read-all/")
    assert resp.status_code == 302
    assert unread_count(alice) == 0


@pytest.mark.django_db
def test_unread_badge_in_navbar(client, alice):
    notify_user(alice, "角标", "内容")
    c = Client()
    c.force_login(alice)
    body = c.get("/").content.decode()
    # 铃铛预览面板：角标计数 + 最近消息标题直达个人中心通知 Tab
    assert "消息通知" in body
    assert "badge-error" in body and ">1</span>" in body
    assert "角标" in body
    assert "#tab=notifications" in body


# ----------------------------- 事件自动通知 -----------------------------
@pytest.mark.django_db
def test_register_sends_welcome_notification(client):
    resp = client.post(
        "/accounts/register/",
        {
            "username": "newbie",
            "nickname": "新人",
            "password1": PASSWORD,
            "password2": PASSWORD,
        },
    )
    assert resp.status_code == 302
    newbie = User.objects.get(username="newbie")
    msg = Message.objects.filter(recipients=newbie, audience=MessageAudience.SYSTEM).first()
    assert msg is not None
    assert "欢迎" in msg.title
