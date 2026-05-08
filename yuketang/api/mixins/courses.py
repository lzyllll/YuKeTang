from __future__ import annotations

from typing import Any

from ...core.constants import (
    AUDIOVIDEO_PLAYURL_URL,
    BASE_URL,
    EXERCISE_LIST_URL,
    EXERCISE_PROBLEM_APPLY_URL,
    LEARN_COURSE_CHAPTER_URL,
    LEARN_COURSE_SCHEDULE_URL,
    LEARN_LEAF_INFO_URL,
    WEB_CLASSROOM_DETAIL_URL,
    WEB_COURSES_LIST_URL,
)
from ...core.http import ensure_success_payload
from ...models import (
    AudioVideoPlayurlData,
    ClassroomDetail,
    CourseCard,
    CourseChapter,
    CourseChapterTree,
    CourseSchedule,
    ExerciseListData,
    ExerciseProblemUser,
    ExerciseSubmitPayload,
)


class CourseApiMixin:
    def get_courses(self, identity: int = 2) -> list[CourseCard]:
        self.session.headers.update(
            {
                "xt-agent": "web",
                "x-client": "web",
                "terminal-type": "web",
            }
        )
        data = self._request_json(
            "GET",
            WEB_COURSES_LIST_URL,
            params={"identity": identity},
            referer=f"{BASE_URL}/v2/web/index",
        )
        return [CourseCard.model_validate(item) for item in data["data"]["list"]]

    def get_classroom_detail(
        self,
        classroom_id: int,
        role: int,
        university_id: int | None = None,
        platform_id: int | None = None,
        term: str = "latest",
    ) -> ClassroomDetail:
        if university_id is not None and platform_id is not None:
            self.apply_learning_context(university_id, platform_id, classroom_id=classroom_id)
        params: dict[str, Any] = {"role": role, "term": term, "classroom_id": classroom_id}
        if university_id is not None:
            params["uv_id"] = university_id
        data = self._request_json(
            "GET",
            WEB_CLASSROOM_DETAIL_URL.format(classroom_id=classroom_id),
            params=params,
            referer=f"{BASE_URL}/v2/web/studentLog/{classroom_id}?classroom_id={classroom_id}",
        )
        return ClassroomDetail.model_validate(data["data"])

    def get_course_chapters(
        self,
        classroom_id: int,
        course_sign: str,
        university_id: int,
        platform_id: int,
        term: str = "latest",
    ) -> list[CourseChapter]:
        self.apply_learning_context(university_id, platform_id, classroom_id=classroom_id)
        studycontent_url = (
            f"{BASE_URL}/pro/lms/{course_sign}/{classroom_id}/studycontent"
            f"?university_id={university_id}&platform_id={platform_id}&classroom_id={classroom_id}"
            "&IS_SIMPLE=false&isObeserveMode=false&leftMenu=true&iframe_from=ykt"
        )
        data = self._request_json(
            "GET",
            LEARN_COURSE_CHAPTER_URL,
            params={
                "cid": classroom_id,
                "sign": course_sign,
                "term": term,
                "uv_id": university_id,
                "classroom_id": classroom_id,
            },
            referer=studycontent_url,
        )
        chapter_tree = CourseChapterTree.model_validate(data["data"])
        return chapter_tree.course_chapter

    def get_course_schedule(
        self,
        classroom_id: int,
        course_sign: str,
        university_id: int,
        platform_id: int,
        term: str = "latest",
    ) -> CourseSchedule:
        self.apply_learning_context(university_id, platform_id, classroom_id=classroom_id)
        studycontent_url = (
            f"{BASE_URL}/pro/lms/{course_sign}/{classroom_id}/studycontent"
            f"?university_id={university_id}&platform_id={platform_id}&classroom_id={classroom_id}"
            "&IS_SIMPLE=false&isObeserveMode=false&leftMenu=true&iframe_from=ykt"
        )
        data = self._request_json(
            "GET",
            LEARN_COURSE_SCHEDULE_URL,
            params={
                "cid": classroom_id,
                "sign": course_sign,
                "term": term,
                "uv_id": university_id,
                "classroom_id": classroom_id,
            },
            referer=studycontent_url,
        )
        return CourseSchedule.model_validate(data["data"])

    def get_leaf_info(
        self,
        classroom_id: int,
        leaf_id: int,
        university_id: int,
        platform_id: int,
    ) -> dict[str, Any]:
        self.apply_learning_context(university_id, platform_id, classroom_id=classroom_id)
        response = self.session.get(
            LEARN_LEAF_INFO_URL.format(classroom_id=classroom_id, leaf_id=leaf_id),
            headers={
                "Referer": (
                    f"{BASE_URL}/v2/web/xcloud/video-student/{classroom_id}/{leaf_id}"
                    "?hide_return=1"
                )
            },
            timeout=20,
        )
        response.raise_for_status()
        return ensure_success_payload(response.json())["data"]

    def get_video_playurl(
        self,
        *,
        classroom_id: int,
        leaf_id: int,
        ccid: str,
    ) -> AudioVideoPlayurlData:
        data = self._request_json(
            "GET",
            AUDIOVIDEO_PLAYURL_URL,
            params={
                "video_id": ccid,
                "provider": "cc",
                "file_type": 1,
                "is_single": 0,
                "domain": "www.yuketang.cn",
            },
            referer=f"{BASE_URL}/v2/web/xcloud/video-student/{classroom_id}/{leaf_id}",
        )
        return AudioVideoPlayurlData.model_validate(data.get("data", {}))

    def get_exercise_list(
        self,
        *,
        classroom_id: int,
        leaf_id: int,
        sku_id: int,
        exercise_id: int,
        university_id: int,
        platform_id: int,
    ) -> ExerciseListData:
        self.apply_learning_context(university_id, platform_id, classroom_id=classroom_id)
        data = self._request_json(
            "GET",
            EXERCISE_LIST_URL.format(exercise_id=exercise_id),
            referer=(
                f"{BASE_URL}/v2/web/cloud/student/exercise/"
                f"{classroom_id}/{leaf_id}/{sku_id}?hide_return=1"
            ),
        )
        return ExerciseListData.model_validate(data.get("data", {}))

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
        headers = {
            "Origin": BASE_URL,
            "Referer": referer,
        }
        csrf_token = self.session.cookies.get("csrftoken", "")
        if csrf_token:
            headers["X-CSRFToken"] = csrf_token
        response = self.session.post(
            EXERCISE_PROBLEM_APPLY_URL,
            json=payload.model_dump(),
            headers=headers,
            timeout=20,
        )
        response.raise_for_status()
        data = ensure_success_payload(response.json())
        return ExerciseProblemUser.model_validate(data.get("data", {}))


__all__ = ["CourseApiMixin"]
