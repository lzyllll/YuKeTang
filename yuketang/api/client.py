from __future__ import annotations

from ..models import LoginResult, QrContext
from .mixins import (
    CourseApiMixin,
    LoginFlowMixin,
    SessionMixin,
    VideoWatchMixin,
    WechatAuthMixin,
)


class YukeTangQrLoginClient(
    SessionMixin,
    CourseApiMixin,
    VideoWatchMixin,
    WechatAuthMixin,
    LoginFlowMixin,
):
    pass


def login(timeout_seconds: int = 300, render_mode: str = "unicode") -> LoginResult:
    client = YukeTangQrLoginClient()
    return client.login(timeout_seconds=timeout_seconds, render_mode=render_mode)


def login_and_get_cookies(
    timeout_seconds: int = 300,
    render_mode: str = "unicode",
) -> dict[str, str]:
    return login(timeout_seconds=timeout_seconds, render_mode=render_mode).cookies


def login_and_get_cookie_header(
    timeout_seconds: int = 300,
    render_mode: str = "unicode",
) -> str:
    return login(timeout_seconds=timeout_seconds, render_mode=render_mode).cookie_header


__all__ = [
    "LoginResult",
    "QrContext",
    "YukeTangQrLoginClient",
    "login",
    "login_and_get_cookie_header",
    "login_and_get_cookies",
]
