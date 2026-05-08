from __future__ import annotations

import re
import time
from typing import Any, Callable
from urllib.parse import quote, urlencode

import requests

from ...core.constants import (
    AUTH_CONFIG_URL,
    BASE_URL,
    COURSE_META_USER_INFO_URL,
    SUCCESS_PATH,
    USER_AGENT,
    USER_BASIC_INFO_URL,
    WEB_LESSON_USER_INFO_URL,
    WX_POLL_URL,
    WX_QRCODE_URL,
    WX_QRCONNECT_URL,
)
from ...core.http import ensure_ok_json
from ...models import LoginResult, QrContext
from ...utils.cookies import cookies_to_header
from ...utils.qr import decode_qr_payload, render_qr_content
from ...utils.wechat import fetch_json_or_text, parse_wechat_poll_js


class WechatAuthMixin:
    def get_wechat_auth_config(self) -> dict[str, Any]:
        response = self.session.post(
            AUTH_CONFIG_URL,
            json={},
            headers={
                "Origin": BASE_URL,
                "Referer": f"{BASE_URL}/authorize/wx-qrlogin",
                "Content-Type": "application/json;charset=UTF-8",
            },
            timeout=20,
        )
        return ensure_ok_json(response)["data"]

    def build_wechat_login_url(self, config: dict[str, Any]) -> str:
        redirect_uri = f"{config['redirectUri']}?path={quote(SUCCESS_PATH, safe='')}"
        params = {
            "appid": config["appId"],
            "scope": "snsapi_login",
            "redirect_uri": redirect_uri,
            "state": config["state"],
            "login_type": "jssdk",
            "self_redirect": "true",
            "stylelite": "1",
            "ts": str(int(time.time() * 1000)),
        }
        return f"{WX_QRCONNECT_URL}?{urlencode(params)}"

    def prepare_qr_login(self) -> QrContext:
        config = self.get_wechat_auth_config()
        wx_login_url = self.build_wechat_login_url(config)
        response = self.session.get(
            wx_login_url,
            headers={"Referer": f"{BASE_URL}/authorize/wx-qrlogin"},
            timeout=20,
        )
        response.raise_for_status()

        match = re.search(r"/connect/qrcode/([A-Za-z0-9_-]+)", response.text)
        if not match:
            raise RuntimeError("未能从微信登录页提取二维码 UUID。")

        uuid_value = match.group(1)
        qr_response = self.session.get(
            WX_QRCODE_URL.format(uuid=uuid_value),
            headers={"Referer": wx_login_url},
            timeout=20,
        )
        qr_response.raise_for_status()

        return QrContext(
            config=config,
            uuid=uuid_value,
            wx_login_url=wx_login_url,
            qr_image_bytes=qr_response.content,
            decoded_qr_content=decode_qr_payload(qr_response.content),
        )

    def render_qr(self, qr_context: QrContext, render_mode: str = "unicode") -> None:
        if not qr_context.decoded_qr_content:
            raise RuntimeError(
                "未能解析二维码内容，当前仅支持按内容重建二维码渲染。"
            )
        render_qr_content(qr_context.decoded_qr_content, render_mode)

    def poll_wechat_login(
        self,
        uuid_value: str,
        deadline: float,
        emit: Callable[[str], None] = print,
    ) -> str | None:
        last_code: int | None = None
        scanned_prompted = False

        while time.time() < deadline:
            params: dict[str, Any] = {"uuid": uuid_value}
            if last_code is not None:
                params["last"] = last_code

            remaining = max(1, int(deadline - time.time()))
            try:
                response = requests.get(
                    WX_POLL_URL,
                    params=params,
                    headers={"User-Agent": USER_AGENT},
                    timeout=min(30, remaining),
                )
                response.raise_for_status()
            except requests.RequestException:
                if time.time() >= deadline:
                    break
                time.sleep(1)
                continue

            data = parse_wechat_poll_js(response.text)
            code = int(data.get("wx_errcode", 0))
            if code:
                last_code = code

            if code == 408:
                continue
            if code == 404:
                if not scanned_prompted:
                    emit("已扫码，请在微信里确认登录。")
                    scanned_prompted = True
                continue
            if code == 405:
                return data.get("wx_code")
            if code in {402, 403}:
                return None

            emit(f"收到未识别的微信状态码: {code}，原始返回: {response.text.strip()}")
            time.sleep(1)

        return None

    def callback_yuketang_login(self, config: dict[str, Any], wx_code: str) -> requests.Response:
        response = self.session.get(
            config["redirectUri"],
            params={"path": SUCCESS_PATH, "code": wx_code, "state": config["state"]},
            headers={"Referer": f"{BASE_URL}/authorize/wx-qrlogin"},
            allow_redirects=True,
            timeout=20,
        )
        response.raise_for_status()
        return response

    def collect_login_result(self, callback_response: requests.Response) -> LoginResult:
        # 获取 csrf cookie
        self.session.get(COURSE_META_USER_INFO_URL, headers={"X-Requested-With": "XMLHttpRequest", "Accept": "application/json"})
        
        cookies = self.session.cookies.get_dict()
        return LoginResult(
            cookies=cookies,
            cookie_header=cookies_to_header(cookies),
            callback={
                "final_url": callback_response.url,
                "status_code": callback_response.status_code,
                "history": [
                    {"status_code": item.status_code, "url": item.url}
                    for item in callback_response.history
                ],
            },
            api_v3_user_basic_info=fetch_json_or_text(self.session, USER_BASIC_INFO_URL),
            api_web_lesson_user_info=fetch_json_or_text(self.session, WEB_LESSON_USER_INFO_URL),
        )


__all__ = ["WechatAuthMixin"]
