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
from django.contrib.messages import DEBUG, ERROR, SUCCESS, Message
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
    assert conf["FRONTEND_ALERT_BASE_CLASS"] == "alert"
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
    # FlyonUI 消息提示用浅色形态，避免居中 Toast 在深色主题下整块高饱和
    assert conf["FRONTEND_ALERT_BASE_CLASS"] == "alert alert-soft"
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
    assert resp.context["FRONTEND_ALERT_BASE_CLASS"] == settings.FRONTEND_ALERT_BASE_CLASS


@pytest.mark.parametrize("ui", ["daisyui", "flyonui"])
def test_form_widget_classes_follow_kernel(ui):
    from django import forms

    from apps.accounts.forms import LoginForm, _apply_input_classes

    class _KernelProbeForm(forms.Form):
        """覆盖四类控件，验证 _apply_input_classes 按内核映射（含 file_input）。"""

        text = forms.CharField()
        memo = forms.CharField(widget=forms.Textarea)
        kind = forms.ChoiceField(choices=[("a", "A")], widget=forms.Select)
        attachment = forms.FileField()

    conf = build_frontend_settings(ui, None)
    with override_settings(**conf):
        login = LoginForm()
        assert "input" in login.fields["username"].widget.attrs["class"]
        assert "bordered" not in login.fields["username"].widget.attrs["class"]

        probe = _KernelProbeForm()
        _apply_input_classes(probe)
        classes = conf["FRONTEND_FORM_CLASSES"]
        assert probe.fields["text"].widget.attrs["class"] == classes["input"]
        assert probe.fields["memo"].widget.attrs["class"] == classes["textarea"]
        assert probe.fields["kind"].widget.attrs["class"] == classes["select"]
        assert probe.fields["attachment"].widget.attrs["class"] == classes["file_input"]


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
            f"{reverse('accounts:profile')}?nid=1#tab=notifications",
        ]
        for url in authed_pages:
            resp = client.get(url)
            assert resp.status_code == 200, url
            html = resp.content.decode()
            assert f'data-theme="{conf["FRONTEND_THEME"]}"' in html, url
            # 个人中心骨架：Tab 栏等分卡片宽度 + 面板固定最小高度，Toast 浮层挂载点就位
            assert f"tabs {conf['FRONTEND_TABS_CLASS']} w-full" in html, url
            assert "tab flex-1 justify-center" in html, url
            assert "min-h-[22rem]" in html, url
            assert f'data-alert-base="{conf["FRONTEND_ALERT_BASE_CLASS"]}"' in html, url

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


# ----------------------------- 消息提示 Toast -----------------------------
@pytest.mark.parametrize(
    "ui,expected_base",
    [("daisyui", "alert"), ("flyonui", "alert alert-soft")],
)
def test_toast_layer_follows_kernel(ui, expected_base):
    """右上角 Toast 浮层常驻渲染，基类按内核取值，级别后缀两内核共享。"""
    request = RequestFactory().get("/")
    request.user = AnonymousUser()
    items = [
        Message(SUCCESS, "资料保存成功"),
        Message(ERROR, "操作失败"),
        Message(DEBUG, "调试信息"),
    ]
    with override_settings(**build_frontend_settings(ui, None)):
        html = render_to_string("includes/messages.html", {"messages": items}, request=request)

    assert f'data-alert-base="{expected_base}"' in html
    assert "alert-success" in html and "alert-error" in html
    # DEBUG 级别回退到 info，不产生 alert-debug
    assert "alert-info" in html and "alert-debug" not in html
    assert "toast-card" in html
    # 弹出位置：右上角向下堆叠，pt-20 避开 sticky 导航栏
    assert "fixed right-0 top-0" in html and "items-end" in html
    # 长度契约：随文案自适应，保底 min-w-48、超宽在 max-w-sm 处换行
    assert "min-w-48 max-w-sm" in html and "max-w-md" not in html


def test_toast_item_classes_stay_in_sync_between_template_and_js():
    """服务端模板与 common.js 的条目类名必须一致，否则两种提示形态会漂移。"""
    template = (settings.BASE_DIR / "templates" / "includes" / "messages.html").read_text(
        encoding="utf-8"
    )
    script = (settings.BASE_DIR / "static" / "js" / "common.js").read_text(encoding="utf-8")

    tpl_match = re.search(
        r'class="\{\{ FRONTEND_ALERT_BASE_CLASS \}\} alert-\{\{ level \}\} ([^"]+)"', template
    )
    js_match = re.search(r"TOAST_ITEM_CLASSES =\s*(.+?);", script, re.S)
    assert tpl_match and js_match, "Toast 条目类名定义位置已变动，请同步本守护测试"

    js_literal = " ".join(re.findall(r'"([^"]*)"', js_match.group(1)))
    assert set(tpl_match.group(1).split()) == set(js_literal.split())


def test_toast_root_renders_without_messages(client):
    """无消息时浮层容器仍在，保证 window.showToast 有挂载点。"""
    html = client.get(reverse("home")).content.decode()
    assert "data-toast-root" in html
    assert 'data-alert-base="' in html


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


@pytest.mark.parametrize("artifact", ["base.css", "flyonui.css"])
def test_toast_animation_compiled_in_css_artifact(artifact):
    """_shared.css 的 Toast 进出动画必须进入两套产物，防止漏跑 make css。"""
    path = settings.BASE_DIR / "static" / "css" / "dist" / artifact
    if not path.exists():
        pytest.skip(f"CSS 产物未构建：{artifact}（先执行 make css）")
    css = path.read_text(encoding="utf-8")
    assert ".toast-card" in css
    assert "@keyframes toast-in" in css and "@keyframes toast-out" in css
