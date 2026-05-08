# YukeTang CSRF Submit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make exercise submission reliably acquire and send `csrftoken` by warming it after login and lazily recovering it before submit when needed.

**Architecture:** Add a small CSRF helper on the authenticated session path, then use it from both the WeChat login result collection flow and the exercise submit flow. Cover the behavior with focused `unittest` cases that assert both the no-op path and the recovery path.

**Tech Stack:** Python 3.10+, `requests`, stdlib `unittest`, existing YukeTang API mixins and models.

---

### File Structure

**Files:**
- Create: `tests/test_csrf_flow.py`
- Modify: `yuketang/api/mixins/session.py`
- Modify: `yuketang/api/mixins/auth.py`
- Modify: `yuketang/api/mixins/courses.py`

**Responsibilities:**
- `yuketang/api/mixins/session.py`: shared CSRF warm-up helper that inspects cookies and issues the fallback same-origin request.
- `yuketang/api/mixins/auth.py`: ensure login completion leaves the session with `csrftoken` when possible.
- `yuketang/api/mixins/courses.py`: ensure submit requests always use a warmed token and send the correct header casing.
- `tests/test_csrf_flow.py`: regression tests for warm-up and submit behavior.

### Task 1: Add Failing Regression Tests

**Files:**
- Create: `tests/test_csrf_flow.py`

- [ ] **Step 1: Write the failing tests**

```python
import unittest
from unittest.mock import Mock

import requests

from yuketang.api.client import YukeTangQrLoginClient
from yuketang.models import ExerciseSubmitPayload


class CsrfFlowTests(unittest.TestCase):
    def test_collect_login_result_warms_csrf_cookie_when_missing(self) -> None:
        client = YukeTangQrLoginClient()
        client.session.cookies.set("sessionid", "abc")

        callback_response = Mock(spec=requests.Response)
        callback_response.url = "https://www.yuketang.cn/v2/web"
        callback_response.status_code = 200
        callback_response.history = []

        def fake_fetch_json_or_text(session: requests.Session, url: str) -> dict:
            return {"success": True, "data": {}}

        def fake_request(method: str, url: str, **kwargs):
            client.session.cookies.set("csrftoken", "token-from-warmup")
            response = Mock(spec=requests.Response)
            response.raise_for_status.return_value = None
            return response

        client.session.request = Mock(side_effect=fake_request)  # type: ignore[method-assign]

        with unittest.mock.patch(
            "yuketang.api.mixins.auth.fetch_json_or_text",
            side_effect=fake_fetch_json_or_text,
        ):
            result = client.collect_login_result(callback_response)

        self.assertEqual("token-from-warmup", result.cookies["csrftoken"])

    def test_submit_exercise_problem_warms_csrf_and_sends_header(self) -> None:
        client = YukeTangQrLoginClient()
        payload = ExerciseSubmitPayload(
            classroom_id=28960773,
            problem_id=123456,
            answer=["A"],
        )

        calls: list[tuple[str, str, dict]] = []

        def fake_request(method: str, url: str, **kwargs):
            calls.append((method, url, kwargs))
            if method == "GET":
                client.session.cookies.set("csrftoken", "token-from-exercise-page")
                warm_response = Mock(spec=requests.Response)
                warm_response.raise_for_status.return_value = None
                return warm_response

            submit_response = Mock(spec=requests.Response)
            submit_response.raise_for_status.return_value = None
            submit_response.json.return_value = {"success": True, "data": {}}
            return submit_response

        client.session.request = Mock(side_effect=fake_request)  # type: ignore[method-assign]
        client.session.post = Mock(side_effect=lambda url, **kwargs: fake_request("POST", url, **kwargs))  # type: ignore[method-assign]

        client.submit_exercise_problem(
            classroom_id=28960773,
            leaf_id=75002655,
            sku_id=14622104,
            university_id=1,
            platform_id=3,
            payload=payload,
        )

        submit_headers = calls[-1][2]["headers"]
        self.assertEqual("token-from-exercise-page", submit_headers["X-CSRFToken"])
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m unittest tests.test_csrf_flow -v`
Expected: FAIL because `collect_login_result` does not warm `csrftoken`, and `submit_exercise_problem` does not guarantee `X-CSRFToken` after recovery.

- [ ] **Step 3: Commit the failing tests**

```bash
git add tests/test_csrf_flow.py
git commit -m "test: cover csrf warmup for login and exercise submit"
```

### Task 2: Add Shared CSRF Warm-Up Helper

**Files:**
- Modify: `yuketang/api/mixins/session.py`
- Test: `tests/test_csrf_flow.py`

- [ ] **Step 1: Write the minimal helper implementation**

```python
    def ensure_csrf_token(
        self,
        *,
        referer: str,
        warmup_url: str | None = None,
    ) -> str:
        token = self.session.cookies.get("csrftoken", "")
        if token:
            return token

        response = self.session.request(
            "GET",
            warmup_url or referer,
            headers={"Referer": referer},
            timeout=20,
        )
        response.raise_for_status()

        token = self.session.cookies.get("csrftoken", "")
        if not token:
            raise RuntimeError("未能获取 csrftoken。")
        return token
```

- [ ] **Step 2: Run the targeted tests**

Run: `python -m unittest tests.test_csrf_flow -v`
Expected: Still FAIL, but now only in login collection and submit call sites that do not yet use the helper.

- [ ] **Step 3: Commit the helper**

```bash
git add yuketang/api/mixins/session.py tests/test_csrf_flow.py
git commit -m "feat: add shared csrf warmup helper"
```

### Task 3: Warm CSRF During Login Result Collection

**Files:**
- Modify: `yuketang/api/mixins/auth.py`
- Test: `tests/test_csrf_flow.py`

- [ ] **Step 1: Call the helper from `collect_login_result`**

```python
    def collect_login_result(self, callback_response: requests.Response) -> LoginResult:
        self.ensure_csrf_token(
            referer=f"{BASE_URL}/authorize/wx-qrlogin",
            warmup_url=BASE_URL,
        )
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
```

- [ ] **Step 2: Run the targeted tests**

Run: `python -m unittest tests.test_csrf_flow -v`
Expected: The login warm-up test passes; the submit test still fails until the submit path uses the helper.

- [ ] **Step 3: Commit the login warm-up**

```bash
git add yuketang/api/mixins/auth.py tests/test_csrf_flow.py
git commit -m "feat: warm csrf token after login callback"
```

### Task 4: Warm CSRF Before Exercise Submit

**Files:**
- Modify: `yuketang/api/mixins/courses.py`
- Test: `tests/test_csrf_flow.py`

- [ ] **Step 1: Replace direct cookie lookup with helper-backed token acquisition**

```python
    def submit_exercise_problem(
        self,
        *,
        classroom_id: int,
        leaf_id: int,
        sku_id: int,
        university_id: int,
        platform_id: int,
        payload: ExerciseSubmitPayload,
    ) -> ExerciseProblemUser:
        self.apply_learning_context(university_id, platform_id, classroom_id=classroom_id)
        referer = (
            f"{BASE_URL}/v2/web/cloud/student/exercise/"
            f"{classroom_id}/{leaf_id}/{sku_id}?hide_return=1"
        )
        csrf_token = self.ensure_csrf_token(referer=referer)
        response = self.session.post(
            EXERCISE_PROBLEM_APPLY_URL,
            json=payload.model_dump(),
            headers={
                "Origin": BASE_URL,
                "Referer": referer,
                "X-CSRFToken": csrf_token,
            },
            timeout=20,
        )
        response.raise_for_status()
        data = ensure_success_payload(response.json())
        return ExerciseProblemUser.model_validate(data.get("data", {}))
```

- [ ] **Step 2: Run the targeted tests**

Run: `python -m unittest tests.test_csrf_flow -v`
Expected: PASS

- [ ] **Step 3: Commit the submit fix**

```bash
git add yuketang/api/mixins/courses.py tests/test_csrf_flow.py
git commit -m "fix: ensure csrf token for exercise submit"
```

### Task 5: Final Verification

**Files:**
- Modify: none
- Test: `tests/test_csrf_flow.py`

- [ ] **Step 1: Run the focused regression suite**

Run: `python -m unittest tests.test_csrf_flow -v`
Expected: PASS

- [ ] **Step 2: Run broader discovery for accidental regressions**

Run: `python -m unittest discover -s tests -p "test_*.py" -v`
Expected: PASS

- [ ] **Step 3: Summarize verification evidence**

```text
Record the exact commands run, exit codes, and the number of passing tests before claiming completion.
```
