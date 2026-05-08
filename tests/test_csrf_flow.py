import unittest
from unittest.mock import Mock, patch

import requests

from yuketang.api.client import YukeTangQrLoginClient
from yuketang.models import ExerciseSubmitPayload


class CsrfFlowTests(unittest.TestCase):
    def test_collect_login_result_fetches_csrf_cookie(self) -> None:
        client = YukeTangQrLoginClient()
        client.session.cookies.set("sessionid", "abc")

        callback_response = Mock(spec=requests.Response)
        callback_response.url = "https://www.yuketang.cn/authorize/wx-qrlogin?success=1"
        callback_response.status_code = 200
        callback_response.history = []

        with patch(
            "yuketang.api.mixins.auth.fetch_json_or_text",
            return_value={"success": True, "data": {}},
        ), patch.object(client.session, "get") as mock_get:
            mock_get.return_value = Mock(spec=requests.Response)
            # mock getting csrftoken cookie
            client.session.cookies.set("csrftoken", "mock_csrf_token")
            result = client.collect_login_result(callback_response)

        self.assertEqual("abc", result.cookies["sessionid"])
        self.assertEqual("mock_csrf_token", result.cookies["csrftoken"])
        mock_get.assert_called_once_with(
            "https://www.yuketang.cn/v/course_meta/user_info",
            headers={"X-Requested-With": "XMLHttpRequest", "Accept": "application/json"}
        )

    def test_submit_exercise_problem_sends_request_without_csrf_cookie(self) -> None:
        client = YukeTangQrLoginClient()
        payload = ExerciseSubmitPayload(
            classroom_id=28960773,
            problem_id=123456,
            answer=["A"],
        )

        submit_response = Mock(spec=requests.Response)
        submit_response.raise_for_status.return_value = None
        submit_response.json.return_value = {"success": True, "data": {}}

        client.session.post = Mock(return_value=submit_response)  # type: ignore[method-assign]

        client.submit_exercise_problem(
            classroom_id=28960773,
            leaf_id=75002655,
            sku_id=14622104,
            university_id=1,
            platform_id=3,
            payload=payload,
        )

        client.session.post.assert_called_once()
        headers = client.session.post.call_args.kwargs["headers"]
        self.assertEqual("https://www.yuketang.cn", headers["Origin"])
        self.assertNotIn("X-CSRFToken", headers)

    def test_submit_exercise_problem_uses_csrf_cookie_when_available(self) -> None:
        client = YukeTangQrLoginClient()
        client.session.cookies.set("csrftoken", "cookie-token")
        payload = ExerciseSubmitPayload(
            classroom_id=28960773,
            problem_id=123456,
            answer=["A"],
        )

        submit_response = Mock(spec=requests.Response)
        submit_response.raise_for_status.return_value = None
        submit_response.json.return_value = {"success": True, "data": {}}

        client.session.post = Mock(return_value=submit_response)  # type: ignore[method-assign]

        client.submit_exercise_problem(
            classroom_id=28960773,
            leaf_id=75002655,
            sku_id=14622104,
            university_id=1,
            platform_id=3,
            payload=payload,
        )

        headers = client.session.post.call_args.kwargs["headers"]
        self.assertEqual("cookie-token", headers["X-CSRFToken"])


if __name__ == "__main__":
    unittest.main()
