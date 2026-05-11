from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class BaseYukeTangModel(BaseModel):
    model_config = ConfigDict(extra="ignore")


class QrContext(BaseYukeTangModel):
    config: dict[str, Any]
    uuid: str
    wx_login_url: str
    qr_image_bytes: bytes
    decoded_qr_content: str | None


class LoginResult(BaseYukeTangModel):
    cookies: dict[str, str]
    cookie_header: str
    callback: dict[str, Any]
    api_v3_user_basic_info: dict[str, Any]
    api_web_lesson_user_info: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump()


class CourseTeacher(BaseYukeTangModel):
    user_id: int | None = None
    name: str
    avatar: str | None = None
    picture: str | None = None


class CourseSummary(BaseYukeTangModel):
    en_name: str | None = None
    manage_permission: bool | None = None
    name: str
    short_name: str | None = None
    admin_id: int | None = None
    platform: int | None = None
    university_id: int | None = None
    type: int | None = None
    id: int
    is_pro: bool | None = None
    university_mini_logo: str | None = None
    university_name: str | None = None


class CourseCard(BaseYukeTangModel):
    term: int | None = None
    name: str
    short_name: str | None = None
    students_count: int | None = None
    time: int | None = None
    teacher: CourseTeacher
    published_kg_id: Any | None = None
    create_time: int | None = None
    role: int
    agent_id: int | None = None
    project_type: Any | None = None
    ways_of_operation: int | None = None
    university_course_series_id: str | None = None
    color_code: int | None = None
    classroom_id: int
    top_time: int | None = None
    course: CourseSummary


class ClassroomSettings(BaseYukeTangModel):
    group: bool | None = None
    discussion: bool | None = None
    classmates: bool | None = None
    questions: bool | None = None


class ClassroomExtraInfo(BaseYukeTangModel):
    has_classend: bool | None = None
    is_continue_study_of_classend_by_classroom: bool | None = None
    is_continue_study_of_classend_by_uv: bool | None = None


class ClassroomDetail(BaseYukeTangModel):
    id: int
    name: str
    short_name: str | None = None
    course_id: int
    course_name: str
    students_count: int | None = None
    course_short_name: str | None = None
    teacher_name: str | None = None
    teacher_avatar: str | None = None
    uv_id: int
    university_logo: str | None = None
    university_domain: str | None = None
    user_role: int
    settings: ClassroomSettings
    transcript_status: bool | None = None
    free_sku_id: int | None = None
    platform: int
    course_sign: str
    extra_info: ClassroomExtraInfo | None = None
    class_start: int | None = None
    class_end: int | None = None


class CourseLeaf(BaseYukeTangModel):
    name: str
    is_locked: bool
    start_time: int
    chapter_id: int
    section_id: int
    leaf_type: int
    id: int
    is_show: bool
    end_time: int
    score_deadline: int
    is_open_type: bool
    is_score: bool
    is_assessed: bool
    order: int
    leafinfo_id: int


class CourseSection(BaseYukeTangModel):
    order: int
    leaf_list: list[CourseLeaf] | None = None
    chapter_id: int | None = None
    id: int
    name: str
    section_id: int | None = None
    leaf_type: int | None = None
    is_show: bool | None = None
    is_locked: bool | None = None
    start_time: int | None = None
    end_time: int | None = None
    score_deadline: int | None = None
    is_open_type: bool | None = None
    is_score: bool | None = None
    is_assessed: bool | None = None
    leafinfo_id: int | None = None
    is_third_party: bool | None = None
    is_group: bool | None = None
    score_type: int | None = None
    group_id: int | None = None
    snapshot_group_id: int | None = None
    create_type: int | None = None
    open_exercise_type_label: str | None = None


class CourseChapter(BaseYukeTangModel):
    section_leaf_list: list[CourseSection]
    order: int
    id: int
    name: str


class CourseChapterTree(BaseYukeTangModel):
    course_id: int
    course_name: str | None = None
    course_chapter: list[CourseChapter]


class CourseSchedule(BaseYukeTangModel):
    leaf_schedules: dict[str, float]
    total_schedule: float


class AudioVideoPlayurl(BaseYukeTangModel):
    sources: dict[str, list[str] | str] = Field(default_factory=dict)
    group: str | None = None


class AudioVideoPlayurlData(BaseYukeTangModel):
    playurl: AudioVideoPlayurl = Field(default_factory=AudioVideoPlayurl)


class ExerciseUserInfo(BaseYukeTangModel):
    user_id: int | None = None
    name: str | None = None
    avatar: str | None = None
    number: str | None = None


class ExerciseOption(BaseYukeTangModel):
    #选项
    key: str
    #选项内容，html格式，可能包含加密字体的字符以及图片
    value: str
    show_editor: bool | None = Field(default=None, alias="showEditor")


class ExerciseProblemContent(BaseYukeTangModel):
    problem_id: int = Field(alias="ProblemID")
    problem_type: int | None = Field(default=None, alias="ProblemType")
    type: str = Field(alias="Type")
    type_text: str | None = Field(default=None, alias="TypeText")
    # html 格式的题目内容，可能包含加密字体的字符以及图片
    body: str = Field(alias="Body")
    score: float | None = Field(default=None, alias="Score")
    options: list[ExerciseOption] = Field(default_factory=list, alias="Options")


class ExerciseProblemUser(BaseYukeTangModel):
    count: int | None = None
    comment: list[Any] | None = None
    remark: str | None = None
    is_show_answer: bool | None = None
    exercise_is_show_answer: bool | None = None
    my_score: str | float | None = None
    my_count: int | None = None
    is_right: bool | None = None
    is_correct: bool | None = None
    submit_time: str | None = None
    answer: str | list[str] | None = None
    my_answer: list[str] | None = None
    my_answers: dict[str, Any] | list[str] | Any | None = None
    is_show_explain: bool | None = None
    result_id: int | None = None
    status: int | None = None

    @model_validator(mode="before")
    @classmethod
    def _normalize_answers(cls, data: Any) -> Any:
        if isinstance(data, dict):
            my_answer = data.get("my_answer")
            my_answers = data.get("my_answers")
            if not my_answer:
                if isinstance(my_answers, dict):
                    data["my_answer"] = [str(k) for k, v in my_answers.items() if v]
                elif isinstance(my_answers, list):
                    data["my_answer"] = [str(x) for x in my_answers]
        return data


class ExerciseProblem(BaseYukeTangModel):
    index: int
    score: float | None = None
    content: ExerciseProblemContent
    user: ExerciseProblemUser = Field(default_factory=ExerciseProblemUser)
    problem_id: int


class ExerciseListData(BaseYukeTangModel):
    is_show_answer: bool | None = None
    score_type: int | None = None
    exercise_id: int
    description: str | None = None
    show_answer: int | None = None
    user_info: ExerciseUserInfo | None = None
    problems: list[ExerciseProblem] = Field(default_factory=list)
    font: str | None = None


class ExerciseSubmitPayload(BaseYukeTangModel):
    classroom_id: int
    problem_id: int
    answer: list[str]


class Mp4Box(BaseYukeTangModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    start: int
    size: int
    header_size: int
    box_type: bytes

    @property
    def payload_start(self) -> int:
        return self.start + self.header_size

    @property
    def end(self) -> int:
        return self.start + self.size


class VideoHeartbeatEvent(BaseYukeTangModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    interval_seconds: int = Field(alias="i")
    event_type: str = Field(alias="et")
    platform: str = Field(alias="p")
    provider: str = Field(alias="n")
    business: str = Field(alias="lob")
    current_point: float = Field(alias="cp")
    from_point: float = Field(alias="fp")
    to_point: float = Field(alias="tp")
    playback_rate: float = Field(alias="sp")
    timestamp_ms: str = Field(alias="ts")
    user_id: int = Field(alias="u")
    course_id: int = Field(alias="c")
    leaf_id: int = Field(alias="v")
    cc_id: str = Field(alias="cc")
    duration: float = Field(alias="d")
    page_id: str = Field(alias="pg")
    sequence: int = Field(alias="sq")
    content_type: str = Field(alias="t")
    user_ip: str = Field(alias="uip")
    sku_id: str = Field(alias="skuid")
    classroom_id: str = Field(alias="classroomid")
    cards_id: int
    slide: int
    video_url: str = Field(alias="v_url")

    def to_payload(self) -> dict[str, Any]:
        return self.model_dump(by_alias=True)
