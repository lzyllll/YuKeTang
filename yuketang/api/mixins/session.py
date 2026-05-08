from __future__ import annotations

from typing import Any, TypeVar

import requests

from ...core.http import build_session, ensure_success_payload

TClient = TypeVar("TClient", bound="SessionMixin")


class SessionMixin:
    session: requests.Session

    def __init__(self, session: requests.Session | None = None):
        self.session = session or build_session()

    @classmethod
    def from_cookies(cls: type[TClient], cookies: dict[str, str]) -> TClient:
        client = cls()
        client.set_cookies(cookies)
        return client

    def set_cookies(self, cookies: dict[str, str]) -> None:
        self.session.cookies.update(cookies)

    def _request_json(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        referer: str | None = None,
    ) -> dict[str, Any]:
        headers: dict[str, str] = {}
        if referer:
            headers["Referer"] = referer
        response = self.session.request(
            method,
            url,
            params=params,
            headers=headers,
            timeout=20,
        )
        response.raise_for_status()
        return ensure_success_payload(response.json())

    def apply_learning_context(
        self,
        university_id: int,
        platform_id: int,
        classroom_id: int | None = None,
    ) -> None:
        self.session.headers.update(
            {
                "xt-agent": "web",
                "x-client": "web",
                "terminal-type": "web",
                "university-id": str(university_id),
                "platform-id": str(platform_id),
                "uv-id": str(university_id),
            }
        )
        self.session.cookies.update(
            {
                "uv_id": str(university_id),
                "university_id": str(university_id),
                "platform_id": str(platform_id),
                "platform_type": "0",
                "xtbz": "ykt",
            }
        )
        if classroom_id is not None:
            self.session.cookies.update(
                {
                    "classroomId": str(classroom_id),
                    "classroom_id": str(classroom_id),
                }
            )
            self.session.headers.update({"classroom-id": str(classroom_id)})


__all__ = ["SessionMixin"]
