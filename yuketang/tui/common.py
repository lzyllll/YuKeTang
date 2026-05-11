from __future__ import annotations

import contextlib
import io
import json
import logging
import re
from dataclasses import dataclass, field
from html import unescape
from pathlib import Path
from typing import Any, Callable

from yuketang import YukeTangQrLoginClient
from yuketang.models import ExerciseListData, ExerciseProblem


CONFIG_FILE = "tui_config.json"
PROJECT_URL = "https://github.com/lzyllll"
DEFAULT_ACTIVITY_TEXT = "等待操作。"
LOG_LEVEL_VALUES = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARN": logging.WARNING,
    "ERROR": logging.ERROR,
}


def build_intro_text() -> str:
    return (
        "项目地址:\n"
        f"{PROJECT_URL}\n\n"
        "项目说明:\n"
        "- 当前仓库提供雨课堂课程树查看、配置管理和批量任务 TUI。仅仅支持https://www.yuketang.cn/站点\n"
        "非盈利声明:\n"
        "- 本项目仅供学习与技术交流使用。\n"
        "- 禁止将本项目、二次修改版本、打包成品或衍生工具用于售卖、代刷、引流或任何形式的盈利。\n"
        "- 如需分享，请保留原项目地址。"
    )


@dataclass(slots=True)
class ConfigSpec:
    key: str
    label: str
    choices: tuple[Any, ...]
    formatter: Callable[[Any], str]


@dataclass(slots=True)
class TreeRef:
    kind: str
    course_index: int | None = None
    chapter_id: int | None = None
    section_id: int | None = None
    leaf_id: int | None = None

    def same_target(self, other: "TreeRef | None") -> bool:
        if other is None:
            return False
        return (
            self.kind == other.kind
            and self.course_index == other.course_index
            and self.chapter_id == other.chapter_id
            and self.section_id == other.section_id
            and self.leaf_id == other.leaf_id
        )


@dataclass(slots=True)
class CourseRuntime:
    course: Any
    detail: Any
    chapters: list[Any]
    schedule: Any
    video_candidates: list[dict[str, Any]]
    exercise_details: dict[int, ExerciseListData] = field(default_factory=dict)
    exercise_errors: dict[int, str] = field(default_factory=dict)
    exercise_leaf_infos: dict[int, dict[str, Any]] = field(default_factory=dict)
    exercise_problem_indexes: dict[int, int] = field(default_factory=dict)
    exercise_drafts: dict[int, dict[int, list[str]]] = field(default_factory=dict)
    exercise_font_mappings: dict[str, dict[str, str]] = field(default_factory=dict)
    exercise_decrypted_leaf_ids: set[int] = field(default_factory=set)


def apply_logger_level(logger: logging.Logger, level_name: str) -> None:
    level = LOG_LEVEL_VALUES.get(level_name, logging.INFO)
    logger.setLevel(level)
    for handler in logger.handlers:
        handler.setLevel(level)


def build_logger(level_name: str = "INFO", log_file: str = "watch_videos.log") -> logging.Logger:
    logger = logging.getLogger("watch_videos_tui")
    if not logger.handlers:
        logger.propagate = False
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)s | %(message)s",
            datefmt="%H:%M:%S",
        )
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    apply_logger_level(logger, level_name)
    return logger


def load_client(cookies_file: str) -> YukeTangQrLoginClient:
    payload = json.loads(Path(cookies_file).read_text(encoding="utf-8"))
    cookies = payload.get("cookies")
    if not isinstance(cookies, dict):
        raise ValueError("登录信息缺少 cookies 字段。")
    return YukeTangQrLoginClient.from_cookies(cookies)


def save_login_info(cookies_file: str, payload: dict[str, Any]) -> None:
    Path(cookies_file).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def default_config() -> dict[str, Any]:
    return {
        "version": 1,
        "cookies_file": "yuketang_login_info.json",
        "login_timeout": 300,
        "logger_level": "INFO",
        "identity": 2,
        "target_rate": 1.0,
        "heartbeat_interval": 5,
        "batch_size": 1,
        "max_seconds": None,
        "playback_rate": 2.0,
        "sleep_jitter": 0.3,
        "force": False,
        "dry_run": False,
        "llm_api_key": "",
        "llm_base_url": "https://xxx.com/v1",
        "llm_model": "gpt-5.4-mini",
    }


CONFIG_SPECS = (
    ConfigSpec("identity", "课程身份", (2, 1), lambda value: "我听的课" if value == 2 else "我教的课"),
    ConfigSpec(
        "login_timeout",
        "登录超时",
        (120, 180, 300, 600),
        lambda value: f"{int(value)} 秒",
    ),
    ConfigSpec(
        "logger_level",
        "日志等级",
        ("DEBUG", "INFO", "WARN", "ERROR"),
        lambda value: str(value),
    ),
    ConfigSpec(
        "target_rate",
        "目标完成度",
        (0.9, 0.95, 1.0),
        lambda value: f"{float(value):.0%}",
    ),
    ConfigSpec(
        "heartbeat_interval",
        "心跳间隔",
        (3, 5, 10),
        lambda value: f"{int(value)} 秒",
    ),
    ConfigSpec(
        "batch_size",
        "批量提交",
        (1, 2, 3, 5),
        lambda value: f"{int(value)} 条",
    ),
    ConfigSpec(
        "max_seconds",
        "单视频补看上限",
        (None, 300, 600, 1200),
        lambda value: "不限制" if value is None else f"{int(value)} 秒",
    ),
    ConfigSpec(
        "playback_rate",
        "上报倍速",
        (1.0, 1.5, 2.0),
        lambda value: f"{float(value):.1f}x",
    ),
    ConfigSpec(
        "sleep_jitter",
        "等待抖动",
        (0.0, 0.3, 0.6),
        lambda value: f"{float(value):.1f} 秒",
    ),
    ConfigSpec("force", "忽略当前进度", (False, True), lambda value: "开" if value else "关"),
    ConfigSpec("dry_run", "仅演练不提交", (False, True), lambda value: "开" if value else "关"),
)

CONFIG_SPEC_BY_KEY = {spec.key: spec for spec in CONFIG_SPECS}

LEAF_TYPE_LABELS = {
    0: "视频",
    3: "资料",
    4: "作业",
    6: "考试",
    7: "讨论",
    8: "直播",
    9: "测试",
}
EXERCISE_LEAF_TYPES = {4, 6, 9}
HTML_LINE_BREAK_TAG_RE = re.compile(r"(?i)<br\s*/?>|</p>|</div>|</li>|<li[^>]*>")
HTML_IMG_TAG_RE = re.compile(r"(?i)<img\b[^>]*>")
HTML_TAG_RE = re.compile(r"(?is)<[^>]+>")


def load_config_file(path: str = CONFIG_FILE) -> tuple[dict[str, Any], str | None]:
    config = default_config()
    file_path = Path(path)
    if not file_path.exists():
        return config, None

    try:
        payload = json.loads(file_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return config, f"读取配置文件失败，已使用默认配置: {exc}"

    if not isinstance(payload, dict):
        return config, "配置文件格式不是 JSON 对象，已使用默认配置。"

    cookies_file = payload.get("cookies_file")
    if isinstance(cookies_file, str) and cookies_file.strip():
        config["cookies_file"] = cookies_file.strip()

    for spec in CONFIG_SPECS:
        value = payload.get(spec.key, config[spec.key])
        if value in spec.choices:
            config[spec.key] = value

    for key in ["llm_api_key", "llm_base_url", "llm_model"]:
        if key in payload and isinstance(payload[key], str):
            config[key] = payload[key].strip()

    return config, None


def save_config_file(config: dict[str, Any], path: str = CONFIG_FILE) -> None:
    payload = {
        "version": config["version"],
        "cookies_file": config["cookies_file"],
    }
    for spec in CONFIG_SPECS:
        payload[spec.key] = config[spec.key]
    for key in ["llm_api_key", "llm_base_url", "llm_model"]:
        payload[key] = config.get(key, "")
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def iter_video_leaves(chapters):
    for chapter in chapters:
        for section in chapter.section_leaf_list:
            for leaf in iter_section_leaves(section):
                if leaf.leaf_type == 0:
                    yield chapter, section, leaf


def iter_exercise_leaves(chapters):
    for chapter in chapters:
        for section in chapter.section_leaf_list:
            for leaf in iter_section_leaves(section):
                if leaf.leaf_type in EXERCISE_LEAF_TYPES:
                    yield chapter, section, leaf


def iter_section_leaves(section):
    leaves = section.leaf_list or []
    if leaves:
        for leaf in leaves:
            yield leaf
        return
    if getattr(section, "leaf_type", None) is not None:
        yield section


def get_leaf_rate(schedule, leaf_id: int) -> float:
    return float(schedule.leaf_schedules.get(str(leaf_id)) or 0.0)


def average_rate(values: list[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)


def leaf_type_label(leaf_type: int | None) -> str:
    if leaf_type is None:
        return "未知"
    return LEAF_TYPE_LABELS.get(leaf_type, f"类型 {leaf_type}")


def count_exercise_leaves(chapters) -> int:
    return sum(1 for _ in iter_exercise_leaves(chapters))


def format_percent(rate: float) -> str:
    return f"{rate:.0%}"


def format_mmss(seconds: float) -> str:
    total_seconds = max(0, int(seconds))
    minutes, secs = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def format_range(current_seconds: float, total_seconds: float) -> str:
    return f"{format_mmss(current_seconds)}/{format_mmss(total_seconds)}"


def display_name(value: Any | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    name = getattr(value, "name", None)
    if isinstance(name, str):
        return name
    return str(value)


def format_task_status(
    *,
    phase: str | None = None,
    course_name: str | None = None,
    chapter_name: str | None = None,
    section_name: str | None = None,
    leaf_name: str | None = None,
) -> str:
    lines = ["当前任务"]
    phase_text = display_name(phase) or "空闲"
    course_text = display_name(course_name)
    chapter_text = display_name(chapter_name)
    section_text = display_name(section_name)
    leaf_text = display_name(leaf_name)
    lines.append(f"  阶段: {phase_text}")
    if course_text:
        lines.append(f"  课程: {course_text}")
    if chapter_text:
        lines.append(f"  章节: {chapter_text}")
    if section_text:
        lines.append(f"  小节: {section_text}")
    if leaf_text:
        lines.append(f"  节点: {leaf_text}")
    return "\n".join(lines)


def html_to_text(value: str | None) -> str:
    if not value:
        return ""

    def _replace_img(match: re.Match) -> str:
        img_tag = match.group(0)
        src_match = re.search(r'(?i)src=["\']([^"\']+)["\']', img_tag)
        if src_match:
            return f"[picture: {src_match.group(1)}]"
        return "[picture]"

    text = HTML_LINE_BREAK_TAG_RE.sub("\n", value)
    text = HTML_IMG_TAG_RE.sub(_replace_img, text)
    text = HTML_TAG_RE.sub("", text)
    text = unescape(text)
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip()


def compact_text(value: str | None, limit: int = 72) -> str:
    text = html_to_text(value)
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 3)].rstrip() + "..."


def compact_inline_text(value: str | None, limit: int = 160) -> str:
    text = html_to_text(value)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 3)].rstrip() + "..."


def answer_to_text(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, list):
        items = [str(item).strip() for item in value if str(item).strip()]
        return ", ".join(items) if items else "-"
    text = str(value).strip()
    return text or "-"


def parse_optional_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def format_score_value(value: Any) -> str:
    score = parse_optional_float(value)
    return "--" if score is None else f"{score:.2f}"


def problem_max_score(problem: ExerciseProblem) -> float:
    return parse_optional_float(problem.score) or parse_optional_float(problem.content.score) or 0.0


def problem_earned_score(problem: ExerciseProblem) -> float | None:
    return parse_optional_float(problem.user.my_score)


def infer_submit_score(problem: ExerciseProblem, user_update: dict[str, Any]) -> float | None:
    score = parse_optional_float(user_update.get("my_score"))
    if score is not None:
        return score
    is_right = user_update.get("is_right")
    if is_right is None:
        is_right = user_update.get("is_correct")
    if is_right is True:
        return problem_max_score(problem)
    if is_right is False:
        return 0.0
    return None


def score_gain(before_score: float | None, after_score: float | None) -> float | None:
    if after_score is None:
        return None
    if before_score is None:
        return after_score
    return after_score - before_score


def format_score_pair(earned_score: Any, total_score: Any) -> str:
    return f"{format_score_value(earned_score)}/{format_score_value(total_score)}"


def format_submit_score_result(
    *,
    before_score: float | None,
    after_score: float | None,
    max_score: float,
    is_right: bool | None,
) -> str:
    parts = ["结果: 提交成功"]
    if is_right is not None:
        parts.append(f"判定: {'正确' if is_right else '错误'}")
    parts.append(f"本题得分: {format_score_pair(after_score, max_score)}")
    gained_score = score_gain(before_score, after_score)
    if gained_score is not None:
        if before_score is None:
            parts.append(f"本次拿分: {format_score_value(gained_score)}")
        else:
            parts.append(f"分数变化: {gained_score:+.2f}")
    return " | ".join(parts)


def is_exercise_leaf_type(leaf_type: int | None) -> bool:
    return leaf_type in EXERCISE_LEAF_TYPES


def exercise_problem_answered(problem: ExerciseProblem) -> bool:
    user = problem.user
    if (user.my_count or 0) > 0:
        return True
    if user.submit_time:
        return True
    if user.my_answer:
        return any(str(item).strip() for item in user.my_answer)
    return False


def exercise_problem_status(problem: ExerciseProblem) -> str:
    if not exercise_problem_answered(problem):
        return "未答"
    if problem.user.is_right is True:
        return "正确"
    if problem.user.is_right is False:
        return "错误"
    return "已答"


def summarize_exercise(exercise: ExerciseListData) -> dict[str, Any]:
    total = len(exercise.problems)
    answered = sum(1 for problem in exercise.problems if exercise_problem_answered(problem))
    correct = sum(1 for problem in exercise.problems if problem.user.is_right is True)
    wrong = sum(1 for problem in exercise.problems if problem.user.is_right is False)
    total_score = sum(problem_max_score(problem) for problem in exercise.problems)
    earned_score = sum(problem_earned_score(problem) or 0.0 for problem in exercise.problems)
    type_counts: dict[str, int] = {}
    for problem in exercise.problems:
        type_name = problem.content.type_text or problem.content.type or "未知题型"
        type_counts[type_name] = type_counts.get(type_name, 0) + 1
    return {
        "total": total,
        "answered": answered,
        "correct": correct,
        "wrong": wrong,
        "unanswered": max(0, total - answered),
        "earned_score": earned_score,
        "total_score": total_score,
        "type_counts": type_counts,
    }


def summarize_exercise_collection(exercises: list[ExerciseListData]) -> dict[str, Any]:
    summaries = [summarize_exercise(exercise) for exercise in exercises]
    return {
        "sets": len(exercises),
        "total": sum(summary["total"] for summary in summaries),
        "answered": sum(summary["answered"] for summary in summaries),
        "correct": sum(summary["correct"] for summary in summaries),
        "wrong": sum(summary["wrong"] for summary in summaries),
        "unanswered": sum(summary["unanswered"] for summary in summaries),
        "earned_score": sum(summary["earned_score"] for summary in summaries),
        "total_score": sum(summary["total_score"] for summary in summaries),
    }


def format_exercise_score_overview(
    exercises: list[ExerciseListData],
    *,
    total_sets: int | None = None,
) -> list[str]:
    summary = summarize_exercise_collection(exercises)
    loaded_sets = summary["sets"]
    set_text = str(loaded_sets) if total_sets is None else f"{loaded_sets}/{total_sets}"
    if loaded_sets == 0:
        return [
            f"已加载习题集: {set_text}",
            "分数: --/--",
            "提示: 选中具体习题后会加载并显示分数。",
        ]
    return [
        f"已加载习题集: {set_text}",
        (
            f"答题情况: 已答 {summary['answered']}/{summary['total']} | "
            f"正确 {summary['correct']} | 错误 {summary['wrong']} | 未答 {summary['unanswered']}"
        ),
        f"分数: {format_score_pair(summary['earned_score'], summary['total_score'])}",
    ]


def render_exercise_detail(
    exercise: ExerciseListData,
    *,
    include_problems: bool = True,
) -> str:
    summary = summarize_exercise(exercise)
    lines = [
        (
            f"答题情况: 已答 {summary['answered']}/{summary['total']} | "
            f"正确 {summary['correct']} | 错误 {summary['wrong']} | 未答 {summary['unanswered']}"
        ),
        f"分数情况: {format_score_pair(summary['earned_score'], summary['total_score'])}",
    ]
    if summary["type_counts"]:
        type_text = " | ".join(
            f"{name} {count}" for name, count in sorted(summary["type_counts"].items())
        )
        lines.append(f"题型: {type_text}")

    if not include_problems:
        return "\n".join(lines)

    if not exercise.problems:
        lines.append("题目: 暂无")
        return "\n".join(lines)

    lines.append("题目明细:")
    for problem in exercise.problems:
        score_text = problem_earned_score(problem)
        max_score = problem_max_score(problem)
        lines.append(
            (
                f"{problem.index}. {problem.content.type_text or problem.content.type or '未知题型'} "
                f"[{exercise_problem_status(problem)}] "
                f"{format_score_pair(score_text, max_score)}"
            )
        )
        lines.append(f"   题干: {compact_text(problem.content.body, 64) or '-'}")
        answer_parts = [f"我的 {answer_to_text(problem.user.my_answer)}"]
        if problem.user.is_show_answer and problem.user.answer not in (None, "", []):
            answer_parts.append(f"正确 {answer_to_text(problem.user.answer)}")
        options_text = " ; ".join(
            f"{option.key}={compact_text(option.value, 18) or '-'}"
            for option in problem.content.options
        )
        if options_text:
            answer_parts.append(f"选项 {options_text}")
        lines.append(f"   答案: {' | '.join(answer_parts)}")
    return "\n".join(lines)


def is_supported_objective_problem(problem: ExerciseProblem) -> bool:
    return problem.content.type in {"SingleChoice", "MultipleChoice"} or (
        problem.content.problem_type in {1, 2, 3, 6}
    )


def is_multiple_choice_problem(problem: ExerciseProblem) -> bool:
    return problem.content.type == "MultipleChoice" or problem.content.problem_type in {2, 3}


def normalize_answer_list(answer: list[str] | str | None, problem: ExerciseProblem) -> list[str]:
    if not answer:
        return []
    option_order = {option.key: index for index, option in enumerate(problem.content.options)}
    
    if isinstance(answer, str):
        answer = [answer]

    values = []
    for item in answer:
        s = str(item).strip()
        if not s:
            continue
        if problem.content.type == "MultipleChoice" or problem.content.problem_type in {2, 3}:
            import re
            parts = re.findall(r'[A-Za-z]', s)
            for p in parts:
                values.append(p.upper())
        else:
            values.append(s)

    deduped = list(dict.fromkeys(values))
    return sorted(deduped, key=lambda item: option_order.get(item, 999))


def current_or_submitted_answer(problem: ExerciseProblem, draft: list[str] | None) -> list[str]:
    if draft:
        return normalize_answer_list(draft, problem)
    return normalize_answer_list(problem.user.my_answer, problem)


def render_exercise_problem_detail(
    exercise: ExerciseListData,
    problem: ExerciseProblem,
    question_index: int,
    draft: list[str] | None,
    *,
    submitting: bool = False,
) -> str:
    selected_answers = current_or_submitted_answer(problem, draft)
    option_keys = {option.key for option in problem.content.options}
    selected_answers = [item for item in selected_answers if item in option_keys]
    score_text = problem_earned_score(problem)
    attempt_limit = "不限次" if not problem.user.count else str(problem.user.count)
    lines = [
        f"第 {question_index + 1}/{len(exercise.problems)} 题 | {problem.content.type_text or problem.content.type or '未知题型'}",
        (
            f"状态: {exercise_problem_status(problem)} | "
            f"得分: {format_score_pair(score_text, problem_max_score(problem))} | "
            f"提交次数: {(problem.user.my_count or 0)}/{attempt_limit}"
        ),
        "",
        "题目",
        html_to_text(problem.content.body) or "-",
    ]

    if problem.content.options:
        lines.extend(["", "选项"])
        multi = is_multiple_choice_problem(problem)
        for index, option in enumerate(problem.content.options, start=1):
            checked = option.key in selected_answers
            marker = "[*]" if checked else "[ ]"
            if not multi:
                marker = "(*)" if checked else "( )"
            option_text = html_to_text(option.value) or "-"
            lines.append(f"{index}. {marker} {option.key}. {option_text}")
    else:
        lines.extend(["", "选项", "未解析到选项（接口未返回 Options）。"])

    answer_parts = [f"当前草稿: {answer_to_text(selected_answers)}"]
    if problem.user.my_answer:
        answer_parts.append(f"已提交: {answer_to_text(problem.user.my_answer)}")
    if problem.user.is_show_answer and problem.user.answer not in (None, "", []):
        answer_parts.append(f"正确答案: {answer_to_text(problem.user.answer)}")
    lines.extend(["", "答案", " | ".join(answer_parts)])
    if submitting:
        lines.append("状态: 正在提交...")
    if not is_supported_objective_problem(problem):
        lines.append("当前 TUI 仅支持单选、多选题提交。")
    else:
        lines.append("操作: 鼠标滚轮滚动题目列表并点击选择 | 1-9 选项 | s 或按钮提交")
    return "\n".join(lines)


def render_exercise_all_problem_detail(
    exercise: ExerciseListData,
    drafts: dict[int, list[str]] | None = None,
) -> str:
    if not exercise.problems:
        return "暂无题目。"

    blocks: list[str] = []
    for question_index, problem in enumerate(exercise.problems, start=1):
        draft = (drafts or {}).get(problem.problem_id)
        selected_answers = current_or_submitted_answer(problem, draft)
        option_keys = {option.key for option in problem.content.options}
        selected_answers = [item for item in selected_answers if item in option_keys]
        score_text = problem_earned_score(problem)
        attempt_limit = "不限次" if not problem.user.count else str(problem.user.count)
        lines = [
            (
                f"第 {question_index}/{len(exercise.problems)} 题 | "
                f"{problem.content.type_text or problem.content.type or '未知题型'} | "
                f"{exercise_problem_status(problem)} | "
                f"得分 {format_score_pair(score_text, problem_max_score(problem))} | "
                f"次数 {(problem.user.my_count or 0)}/{attempt_limit}"
            ),
            "",
            html_to_text(problem.content.body) or "-",
            "",
            "选项",
        ]

        if problem.content.options:
            multi = is_multiple_choice_problem(problem)
            for index, option in enumerate(problem.content.options, start=1):
                checked = option.key in selected_answers
                marker = "[*]" if checked else "[ ]"
                if not multi:
                    marker = "(*)" if checked else "( )"
                option_text = html_to_text(option.value) or "-"
                lines.append(f"{index}. {marker} {option.key}. {option_text}")
        else:
            lines.append("未解析到选项（接口未返回 Options）。")

        answer_parts = []
        if selected_answers:
            answer_parts.append(f"当前/已选: {answer_to_text(selected_answers)}")
        if problem.user.is_show_answer and problem.user.answer not in (None, "", []):
            answer_parts.append(f"正确答案: {answer_to_text(problem.user.answer)}")
        if answer_parts:
            lines.extend(["", "答案", " | ".join(answer_parts)])

        blocks.append("\n".join(lines))

    return "\n\n" + ("\n\n" + "-" * 48 + "\n\n").join(blocks)


def build_problem_log_text(
    *,
    leaf_name: str,
    problem_index: Any,
    problem_text: str | None,
    options: list[Any] | None = None,
    answers: list[str] | None = None,
) -> str:
    option_text = " | ".join(
        f"{getattr(option, 'key', '?')}. {compact_inline_text(getattr(option, 'value', None), 72) or '-'}"
        for option in (options or [])
    )
    lines = [
        f"{leaf_name} 第{problem_index}题",
        f"题目: {compact_inline_text(problem_text, 220) or '-'}",
    ]
    if option_text:
        lines.append(f"选项: {option_text}")
    if answers is not None:
        lines.append(f"答案: {answer_to_text(answers)}")
    return "\n".join(lines)


def join_detail_sections(*sections: tuple[str, list[str] | tuple[str, ...] | str | None]) -> str:
    blocks: list[str] = []
    for title, body in sections:
        if body is None:
            continue
        if isinstance(body, str):
            lines = [line.rstrip() for line in body.splitlines() if line.strip()]
        else:
            lines = [str(line).rstrip() for line in body if str(line).strip()]
        if not lines:
            continue
        blocks.append(f"{title}\n" + "\n".join(lines))
    return "\n\n".join(blocks)


def format_summary_pairs(pairs: list[tuple[str, Any]]) -> list[str]:
    return [f"{label}: {value}" for label, value in pairs if value not in (None, "")]


def chapter_leaf_count(chapter: Any) -> int:
    return sum(1 for section in chapter.section_leaf_list for _ in iter_section_leaves(section))


def chapter_exercise_count(chapter: Any) -> int:
    return sum(
        1
        for section in chapter.section_leaf_list
        for leaf in iter_section_leaves(section)
        if is_exercise_leaf_type(leaf.leaf_type)
    )


def section_leaf_count(section: Any) -> int:
    return sum(1 for _ in iter_section_leaves(section))


def section_exercise_count(section: Any) -> int:
    return sum(1 for leaf in iter_section_leaves(section) if is_exercise_leaf_type(leaf.leaf_type))


def save_qr_image_file(qr_context, output_dir: str = ".runtime") -> Path | None:
    image_bytes = getattr(qr_context, "qr_image_bytes", None)
    uuid_value = getattr(qr_context, "uuid", "unknown")
    if not image_bytes:
        return None
    try:
        target_dir = Path(output_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        target_file = target_dir / f"wechat_qr_{uuid_value}.png"
        target_file.write_bytes(image_bytes)
    except Exception:
        return None
    return target_file.resolve()


def build_qr_text(
    client: YukeTangQrLoginClient,
    qr_context,
    *,
    qr_image_path: Path | None = None,
) -> str:
    stream = io.StringIO()
    try:
        with contextlib.redirect_stdout(stream):
            client.render_qr(qr_context, render_mode="unicode")
    except Exception:
        qr_output = ""
    else:
        qr_output = stream.getvalue().strip("\n")

    parts: list[str] = []
    if qr_output:
        parts.append(qr_output)
    else:
        parts.append("终端二维码渲染失败，可尝试扫码下方图片文件。")

    if qr_image_path is not None:
        parts.append(f"原始二维码图片:\n{qr_image_path}")

    if qr_context.decoded_qr_content:
        parts.append(f"二维码内容:\n{qr_context.decoded_qr_content}")

    return "\n\n".join(parts)


