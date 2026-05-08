from __future__ import annotations

import ast
import re
from typing import Any

import requests

from ..core.constants import BASE_URL
from ..models import LoginResult


def parse_wechat_poll_js(script_text: str) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for key, raw_value in re.findall(
        r"window\.([A-Za-z_][A-Za-z0-9_]*)\s*=\s*('[^']*'|\"[^\"]*\"|\d+);",
        script_text,
    ):
        if raw_value.startswith(("'", '"')):
            fields[key] = ast.literal_eval(raw_value)
        else:
            fields[key] = int(raw_value)
    return fields


def fetch_json_or_text(session: requests.Session, url: str) -> dict[str, Any]:
    response = session.get(
        url,
        headers={"Referer": f"{BASE_URL}/v2/web/index"},
        timeout=20,
    )
    result: dict[str, Any] = {
        "status_code": response.status_code,
        "final_url": response.url,
        "content_type": response.headers.get("content-type", ""),
    }
    try:
        result["body"] = response.json()
    except ValueError:
        result["body"] = response.text[:1000]
    return result


def login_succeeded(result: LoginResult) -> bool:
    body = result.api_v3_user_basic_info.get("body", {})
    return isinstance(body, dict) and body.get("code") == 0


__all__ = ["fetch_json_or_text", "login_succeeded", "parse_wechat_poll_js"]
