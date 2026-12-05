"""用户账户表单。

登录 / 注册 / 资料编辑 / 修改密码。统一为输入控件注入当前 UI 内核的语义类
（类串来自 settings.FRONTEND_FORM_CLASSES），错误信息由模板中的 `.form-error`
渲染，故此处不重复处理样式之外的逻辑。
"""

from django import forms
from django.conf import settings
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    UserCreationForm,
)

from utils.validators import validate_phone, validate_username

from .models import User


def _apply_input_classes(form: forms.BaseForm) -> None:
    """为表单所有字段控件统一附加语义控件类（按控件类型取对应类串）。"""
    classes = settings.FRONTEND_FORM_CLASSES
    for field in form.fields.values():
        widget = field.widget
        if isinstance(widget, forms.CheckboxInput):
            continue
        if isinstance(widget, forms.FileInput):
            key = "file_input"
        elif isinstance(widget, forms.Textarea):
            key = "textarea"
        elif isinstance(widget, forms.Select):
            key = "select"
        else:
            key = "input"
        existing = widget.attrs.get("class", "")
        widget.attrs["class"] = f"{existing} {classes[key]}".strip()


class LoginForm(AuthenticationForm):
    """登录表单（用户名 + 密码）。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_input_classes(self)


class RegisterForm(UserCreationForm):
    """注册表单：用户名、昵称、密码、确认密码。"""

    nickname = forms.CharField(
        label="昵称",
        max_length=50,
        required=True,
        help_text="展示在导航栏的个人昵称",
    )

    class Meta:
        model = User
        fields = ("username", "nickname")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_input_classes(self)

    def clean_username(self) -> str:
        username = self.cleaned_data["username"]
        return validate_username(username)

    def save(self, commit: bool = True) -> User:
        user = super().save(commit=False)
        user.nickname = self.cleaned_data["nickname"]
        if commit:
            user.save()
        return user


class ProfileForm(forms.ModelForm):
    """个人资料编辑：昵称、邮箱、手机号。头像走个人中心即时上传端点，不在此表单内。"""

    class Meta:
        model = User
        fields = ("nickname", "email", "phone")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_input_classes(self)

    def clean_phone(self) -> str:
        phone = self.cleaned_data.get("phone", "")
        if phone:
            return validate_phone(phone)
        return phone


class PasswordUpdateForm(PasswordChangeForm):
    """修改密码（复用 Django 内置旧密码校验与强度校验）。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_input_classes(self)
