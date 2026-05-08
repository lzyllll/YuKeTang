from __future__ import annotations

import json
from typing import Any

import requests

from .constants import USER_AGENT


def build_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": USER_AGENT,
            "xtbz": "ykt",
            "Xt-Agent": "h5",
            "Accept": "application/json, text/plain, */*",
        }
    )
    return session


def ensure_ok_json(response: requests.Response) -> dict[str, Any]:
    response.raise_for_status()
    data = response.json()
    if data.get("code") != 0:
        raise RuntimeError(f"接口返回异常: {json.dumps(data, ensure_ascii=False)}")
    return data


def ensure_success_payload(data: dict[str, Any]) -> dict[str, Any]:
    if data.get("code") not in (None, 0):
        raise RuntimeError(f"接口返回异常: {json.dumps(data, ensure_ascii=False)}")
    if data.get("errcode") not in (None, 0):
        raise RuntimeError(f"接口返回异常: {json.dumps(data, ensure_ascii=False)}")
    if data.get("success") is False:
        raise RuntimeError(f"接口返回异常: {json.dumps(data, ensure_ascii=False)}")
    return data


__all__ = ["build_session", "ensure_ok_json", "ensure_success_payload"]
