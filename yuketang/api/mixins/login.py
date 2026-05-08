from __future__ import annotations

import json
import time
from typing import Callable

from ...models import LoginResult
from ...utils.wechat import login_succeeded


class LoginFlowMixin:
    def login(
        self,
        timeout_seconds: int = 300,
        render_mode: str = "unicode",
        emit: Callable[[str], None] = print,
    ) -> LoginResult:
        deadline = time.time() + timeout_seconds
        attempt = 0

        while time.time() < deadline:
            attempt += 1
            emit(f"[{attempt}] 正在获取新的微信登录二维码...")
            qr_context = self.prepare_qr_login()
            emit("请使用微信扫描下面的二维码登录雨课堂：")
            self.render_qr(qr_context, render_mode)
            if qr_context.decoded_qr_content:
                emit(f"二维码内容: {qr_context.decoded_qr_content}")

            wx_code = self.poll_wechat_login(qr_context.uuid, deadline, emit=emit)
            if not wx_code:
                if time.time() < deadline:
                    emit("二维码已失效或已取消，正在刷新...")
                    continue
                break

            emit("扫码已确认，正在完成雨课堂登录...")
            callback_response = self.callback_yuketang_login(qr_context.config, wx_code)
            result = self.collect_login_result(callback_response)
            if not login_succeeded(result):
                raise RuntimeError(
                    "回调完成，但用户信息接口未返回成功结果: "
                    + json.dumps(result.to_dict(), ensure_ascii=False)
                )
            return result

        raise TimeoutError("等待扫码超时，未完成登录。")

    def login_and_get_cookies(
        self,
        timeout_seconds: int = 300,
        render_mode: str = "unicode",
        emit: Callable[[str], None] = print,
    ) -> dict[str, str]:
        return self.login(
            timeout_seconds=timeout_seconds,
            render_mode=render_mode,
            emit=emit,
        ).cookies

    def login_and_get_cookie_header(
        self,
        timeout_seconds: int = 300,
        render_mode: str = "unicode",
        emit: Callable[[str], None] = print,
    ) -> str:
        return self.login(
            timeout_seconds=timeout_seconds,
            render_mode=render_mode,
            emit=emit,
        ).cookie_header


__all__ = ["LoginFlowMixin"]
