import json
from pathlib import Path
from yuketang import YukeTangQrLoginClient
from yuketang.models import ClassroomDetail, CourseChapter, CourseSchedule

info = json.loads(Path("yuketang_login_info.json").read_text(encoding="utf-8"))

client = YukeTangQrLoginClient.from_cookies(info["cookies"])

courses = client.get_courses(identity=2)   # 1=我教的课, 2=我听的课
course = courses[0]
detail: ClassroomDetail = client.get_classroom_detail(
    classroom_id=course.classroom_id,
    role=course.role,
    university_id=course.course.university_id,
    platform_id=course.course.platform,
)

chapters: list[CourseChapter] = client.get_course_chapters(
    classroom_id=course.classroom_id,
    course_sign=detail.course_sign,
    university_id=detail.uv_id,
    platform_id=detail.platform,
)

schedule:CourseSchedule = client.get_course_schedule(
    classroom_id=course.classroom_id,
    course_sign=detail.course_sign,
    platform_id=detail.platform,
    university_id=detail.uv_id,
)

media = client.get_leaf_info(
    leaf_id=75003178,
    classroom_id=course.classroom_id,
    university_id=detail.uv_id,
    platform_id=detail.platform,
)
print(media)
