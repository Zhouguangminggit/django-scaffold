"""前台 UI 内核（daisyUI / FlyonUI）与主题预设装配逻辑测试。

覆盖 utils/frontend_theme.py 的纯函数装配（校验、settings dict 生成）、
context processor 注入、表单控件类接线、双内核渲染冒烟矩阵，
以及 CSS 产物主题选择器守护（防 Python 名单与 CSS 注册漂移）。
"""

import copy
import re

import pytest
from django.conf import settings
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ImproperlyConfigured
from django.template.loader import render_to_string
from django.test import RequestFactory, override_settings
from django.urls import reverse

from utils.frontend_theme import (
    DEFAULT_FRONTEND_UI,
    FRONTEND_THEME_PRESETS,
    build_frontend_settings,
    validate_frontend_theme,
    validate_frontend_ui,
)


# ----------------------------- 校验函数 -----------------------------
@pytest.mark.parametrize(
    "raw,expected",
    [
        ("daisyui", "daisyui"),
        ("flyonui", "flyonui"),
        ("FLYONUI", "flyonui"),  # 大小写不敏感
        ("  daisyui  ", "daisyui"),  # 去除首尾空白
        ("", DEFAULT_FRONTEND_UI),  # 空值回退默认
        (None, DEFAULT_FRONTEND_UI),  # 未设置回退默认
    ],
)
def test_validate_frontend_ui_ok(raw, expected):
    assert validate_frontend_ui(raw) == expected


def test_validate_frontend_ui_rejects_unknown():
    with pytest.raises(ImproperlyConfigured, match="daisyui, flyonui"):
        validate_frontend_ui("bootstrap")


@pytest.mark.parametrize(
    "ui,raw,expected",
    [
        ("daisyui", "", "light"),  # 空值回退内核默认
        ("daisyui", None, "light"),
        ("flyonui", "", "shadcn"),
        ("flyonui", "LUXURY", "luxury"),  # 大小写不敏感
        ("daisyui", " warm ", "warm"),
        ("flyonui", "soft", "soft"),
    ],
)
def test_validate_frontend_theme_ok(ui, raw, expected):
    assert validate_frontend_theme(ui, raw) == expected


@pytest.mark.parametrize(
    "ui,theme",
    [
        ("daisyui", "shadcn"),  # 跨内核组合拒绝
        ("flyonui", "warm"),
        ("daisyui", "nope"),
    ],
)
def test_validate_frontend_theme_rejects(ui, theme):
    with pytest.raises(ImproperlyConfigured, match="可选值"):
        validate_frontend_theme(ui, theme)


# ----------------------------- 装配函数 -----------------------------
def test_build_frontend_settings_daisyui():
    conf = build_frontend_settings("daisyui", None)
    assert conf["FRONTEND_UI"] == "daisyui"
    assert conf["FRONTEND_THEME"] == "light"
    assert conf["FRONTEND_CSS"] == "css/dist/base.css"
    assert conf["FRONTEND_JS"] == []
    assert conf["FRONTEND_TABS_CLASS"] == "tabs-box"
    assert conf["FRONTEND_THEMES"] == FRONTEND_THEME_PRESETS["daisyui"]
    assert conf["FRONTEND_FORM_CLASSES"]["input"] == "input w-full"
    assert conf["FRONTEND_FORM_CLASSES"]["file_input"] == "file-input w-full"


def test_build_frontend_settings_flyonui():
    conf = build_frontend_settings("flyonui", "luxury")
    assert conf["FRONTEND_UI"] == "flyonui"
    assert conf["FRONTEND_THEME"] == "luxury"
    assert conf["FRONTEND_CSS"] == "css/dist/flyonui.css"
    assert conf["FRONTEND_JS"] == ["js/dist/flyonui.js"]
    assert conf["FRONTEND_TABS_CLASS"] == "tabs-bordered"
    assert conf["FRONTEND_THEMES"] == FRONTEND_THEME_PRESETS["flyonui"]
    # FlyonUI 无 file-input 组件，文件控件复用 input 类
    assert conf["FRONTEND_FORM_CLASSES"]["file_input"] == "input w-full"


def test_build_frontend_settings_rejects_cross_kernel():
    with pytest.raises(ImproperlyConfigured):
        build_frontend_settings("daisyui", "shadcn")


# ----------------------------- 运行时接线 -----------------------------
def test_context_processor_injects_frontend_vars(client):
    resp = client.get(reverse("home"))
    assert resp.context["FRONTEND_UI"] == settings.FRONTEND_UI
    assert resp.context["FRONTEND_THEME"] == settings.FRONTEND_THEME
    assert resp.context["FRONTEND_CSS"] == settings.FRONTEND_CSS
    assert resp.context["FRONTEND_TABS_CLASS"] == settings.FRONTEND_TABS_CLASS


@pytest.mark.parametrize("ui", ["daisyui", "flyonui"])
def test_form_widget_classes_follow_kernel(ui):
    from apps.accounts.forms import LoginForm
    from apps.files.forms import FileUploadForm

    conf = build_frontend_settings(ui, None)
    with override_settings(**conf):
        login = LoginForm()
        assert "input" in login.fields["username"].widget.attrs["class"]
        assert "bordered" not in login.fields["username"].widget.attrs["class"]
        upload = FileUploadForm()
        assert (
            upload.fields["file"].widget.attrs["class"]
            == conf["FRONTEND_FORM_CLASSES"]["file_input"]
        )
        assert upload.fields["category"].widget.attrs["class"] == "select w-full"


# ----------------------------- 渲染冒烟矩阵 -----------------------------
def _kernel_overrides(ui):
    """构造切换内核所需的 override_settings 参数（含模板覆盖层 DIRS）。"""
    overrides = build_frontend_settings(ui, None)
    templates = copy.deepcopy(settings.TEMPLATES)
    templates[0]["DIRS"] = [
        settings.BASE_DIR / "templates" / "ui" / ui,
        settings.BASE_DIR / "templates",
    ]
    overrides["TEMPLATES"] = templates
    return overrides


@pytest.mark.django_db
@pytest.mark.parametrize("ui", ["daisyui", "flyonui"])
def test_render_matrix_both_kernels(client, django_user_model, ui):
    user = django_user_model.objects.create_user(username=f"matrix-{ui}", password="pw12345!")
    conf = build_frontend_settings(ui, None)
    with override_settings(**_kernel_overrides(ui)):
        anonymous_pages = [reverse("home"), reverse("accounts:login"), reverse("accounts:register")]
        for url in anonymous_pages:
            html = client.get(url).content.decode()
            assert f'data-theme="{conf["FRONTEND_THEME"]}"' in html, url
            assert conf["FRONTEND_CSS"] in html, url

        client.force_login(user)
        authed_pages = [
            reverse("accounts:profile"),
            reverse("files:list"),
            reverse("notifications:list"),
        ]
        for url in authed_pages:
            resp = client.get(url)
            assert resp.status_code == 200, url
            html = resp.content.decode()
            assert f'data-theme="{conf["FRONTEND_THEME"]}"' in html, url

        # 导航栏内核覆盖层生效：flyonui 用 JS dropdown，daisyui 用 focus dropdown
        navbar_html = client.get(reverse("home")).content.decode()
        if ui == "flyonui":
            assert "dropdown-toggle" in navbar_html
            assert "js/dist/flyonui.js" in navbar_html
        else:
            assert "dropdown-end" in navbar_html
            assert "dropdown-toggle" not in navbar_html


@pytest.mark.parametrize("ui", ["daisyui", "flyonui"])
def test_error_and_password_reset_pages_render(client, ui):
    with override_settings(DEBUG=False, **_kernel_overrides(ui)):
        resp = client.get("/definitely-not-exists/")
        assert resp.status_code == 404
        assert b"404" in resp.content

    with override_settings(**_kernel_overrides(ui)):
        request = RequestFactory().get("/accounts/password-reset/")
        request.user = AnonymousUser()
        html = render_to_string(
            "registration/password_reset_form.html", {"form": PasswordResetForm()}, request=request
        )
        assert "<form" in html


# ----------------------------- CSS 产物守护 -----------------------------
@pytest.mark.parametrize(
    "ui,artifact",
    [("daisyui", "base.css"), ("flyonui", "flyonui.css")],
)
def test_theme_presets_registered_in_css_artifact(ui, artifact):
    """每个预设主题必须在对应编译产物中注册，防止 Python/CSS 名单漂移。"""
    path = settings.BASE_DIR / "static" / "css" / "dist" / artifact
    if not path.exists():
        pytest.skip(f"CSS 产物未构建：{artifact}（先执行 make css）")
    css = path.read_text(encoding="utf-8")
    for theme in FRONTEND_THEME_PRESETS[ui]:
        assert re.search(rf'\[data-theme=["\']?{theme}["\']?\]', css), (
            f"{artifact} 缺少主题 {theme}，请同步 CSS 入口 themes 注册"
        )
