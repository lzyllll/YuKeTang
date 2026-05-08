from __future__ import annotations

BASE_URL = "https://www.yuketang.cn"
AUTH_CONFIG_URL = f"{BASE_URL}/api/v3/user/login/wechat-auth-param"
USER_BASIC_INFO_URL = f"{BASE_URL}/api/v3/user/basic-info"
WEB_LESSON_USER_INFO_URL = f"{BASE_URL}/api/web_lesson/user_info/"
# 获取crsftoken的接口，会在cookie里设置csrftoken 之后在headers里的 x-csrftoken里使用这个值
COURSE_META_USER_INFO_URL = f"{BASE_URL}/v/course_meta/user_info"
WEB_COURSES_LIST_URL = f"{BASE_URL}/v2/api/web/courses/list"
WEB_CLASSROOM_DETAIL_URL = f"{BASE_URL}/v2/api/web/classrooms/{{classroom_id}}"
LEARN_CLASSROOM_INFO_URL = f"{BASE_URL}/mooc-api/v1/lms/learn/classroom_info/"
LEARN_COURSE_CHAPTER_URL = f"{BASE_URL}/mooc-api/v1/lms/learn/course/chapter"
LEARN_COURSE_SCHEDULE_URL = f"{BASE_URL}/mooc-api/v1/lms/learn/course/schedule"
LEARN_LEAF_INFO_URL = f"{BASE_URL}/mooc-api/v1/lms/learn/leaf_info/{{classroom_id}}/{{leaf_id}}/"
EXERCISE_LIST_URL = f"{BASE_URL}/mooc-api/v1/lms/exercise/get_exercise_list/{{exercise_id}}/"
EXERCISE_PROBLEM_APPLY_URL = f"{BASE_URL}/mooc-api/v1/lms/exercise/problem_apply/"
AUDIOVIDEO_PLAYURL_URL = f"{BASE_URL}/api/open/audiovideo/playurl"
VIDEO_WATCH_PROGRESS_URL = f"{BASE_URL}/video-log/get_video_watch_progress/"
VIDEO_HEARTBEAT_URL = f"{BASE_URL}/video-log/heartbeat/"
WX_QRCONNECT_URL = "https://open.weixin.qq.com/connect/qrconnect"
WX_QRCODE_URL = "https://open.weixin.qq.com/connect/qrcode/{uuid}"
WX_POLL_URL = "https://lp.open.weixin.qq.com/connect/l/qrconnect"
SUCCESS_PATH = "/authorize/wx-qrlogin?success=1"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/147.0.0.0 Safari/537.36"
)

__all__ = [
    "AUDIOVIDEO_PLAYURL_URL",
    "AUTH_CONFIG_URL",
    "BASE_URL",
    "COURSE_META_USER_INFO_URL",
    "EXERCISE_LIST_URL",
    "EXERCISE_PROBLEM_APPLY_URL",
    "LEARN_CLASSROOM_INFO_URL",
    "LEARN_COURSE_CHAPTER_URL",
    "LEARN_COURSE_SCHEDULE_URL",
    "LEARN_LEAF_INFO_URL",
    "SUCCESS_PATH",
    "USER_AGENT",
    "USER_BASIC_INFO_URL",
    "VIDEO_HEARTBEAT_URL",
    "VIDEO_WATCH_PROGRESS_URL",
    "WEB_CLASSROOM_DETAIL_URL",
    "WEB_COURSES_LIST_URL",
    "WEB_LESSON_USER_INFO_URL",
    "WX_POLL_URL",
    "WX_QRCODE_URL",
    "WX_QRCONNECT_URL",
]
