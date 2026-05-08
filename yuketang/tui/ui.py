from __future__ import annotations

from pathlib import Path
import time
from typing import Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import (
    Button,
    ContentSwitcher,
    Footer,
    Header,
    Input,
    OptionList,
    ProgressBar,
    RichLog,
    Static,
    Tree,
)
from textual.widgets.option_list import Option
from yuketang import YukeTangQrLoginClient

from .common import (
    CONFIG_FILE,
    CONFIG_SPECS,
    CONFIG_SPEC_BY_KEY,
    DEFAULT_ACTIVITY_TEXT,
    PROJECT_URL,
    CourseRuntime,
    TreeRef,
    average_rate,
    apply_logger_level,
    build_intro_text,
    build_logger,
    chapter_exercise_count,
    chapter_leaf_count,
    count_exercise_leaves,
    format_percent,
    format_exercise_score_overview,
    format_range,
    format_summary_pairs,
    format_task_status,
    get_leaf_rate,
    is_exercise_leaf_type,
    iter_section_leaves,
    join_detail_sections,
    leaf_type_label,
    load_config_file,
    save_config_file,
    section_exercise_count,
    section_leaf_count,
)

class WatchVideosUiMixin:
        CSS = """
        Screen {
            layout: vertical;
            background: $surface;
        }

        #tab_bar {
            height: auto;
            margin: 0 1 1 1;
        }

        #tab_bar Button {
            width: 1fr;
            margin-top: 0;
            margin-right: 1;
        }

        #tab_bar Button:last-child {
            margin-right: 0;
        }

        #screen_switcher {
            height: 1fr;
        }

        #control_view,
        #intro_view,
        #config_view,
        #course_view,
        #exercise_view,
        #log_view {
            height: 1fr;
        }

        #control_view,
        #intro_view,
        #config_view,
        #exercise_view,
        #log_view {
            padding: 0 1 1 1;
        }

        #login_screen_switcher,
        #login_select_view,
        #login_qr_view,
        #login_status_view {
            height: 1fr;
        }

        .panel {
            border: heavy $accent;
            padding: 1;
            height: 1fr;
            background: $panel;
        }

        #login_panel {
            width: 1fr;
            min-width: 58;
        }

        #intro_panel,
        #config_ai_panel {
            width: 1fr;
            min-width: 40;
        }

        #config_general_panel {
            width: 46;
            min-width: 38;
        }

        #course_layout,
        #detail_stack,
        #detail_columns,
        #detail_main,
        #detail_side,
        #exercise_header,
        #exercise_panel,
        #log_panel {
            height: 1fr;
        }

        #exercise_header {
            height: auto;
        }

        #exercise_title {
            width: 1fr;
            height: auto;
            text-style: bold;
        }

        #exercise_header Button {
            width: 14;
            margin-top: 0;
            margin-right: 1;
        }

        #exercise_header Button:last-child {
            margin-right: 0;
        }

        #course_tree_panel {
            width: 54;
            min-width: 42;
        }

        #course_detail_panel {
            width: 1fr;
            min-width: 52;
        }

        #detail_columns {
            margin-top: 1;
        }

        #detail_main {
            width: 2fr;
            min-width: 26;
        }

        #detail_side {
            width: 3fr;
            min-width: 30;
            margin-left: 1;
        }

        .section {
            margin-top: 1;
            text-style: bold;
        }

        .section:first-child {
            margin-top: 0;
        }

        #intro_box,
        #login_select_status,
        #login_status,
        #config_hint,
        #config_options,
        #exercise_problem_scroll,
        #qr_status,
        #qr_only_box,
        #course_tree,
        #detail_box,
        #activity_box,
        #log,
        #progress_meta,
        #progress_status {
            border: round $secondary;
        }

        #intro_box,
        #login_select_status,
        #login_status,
        #config_hint,
        #exercise_problem_scroll,
        #qr_status,
        #detail_box,
        #activity_box,
        #log,
        #progress_meta,
        #progress_status {
            padding: 1;
        }

        #intro_box,
        #login_select_status,
        #config_hint,
        #exercise_problem_scroll,
        #btn_ex_detail_toggle,
        #btn_ex_back,
        #qr_status,
        #qr_only_box,
        #course_tree,
        #detail_box,
        #activity_box,
        #log,
        #progress_meta,
        #progress_status {
            margin-top: 1;
        }

        #intro_box,
        #config_options {
            height: 1fr;
        }

        #qr_status {
            height: auto;
        }

        #qr_only_box {
            height: 1fr;
            overflow-x: auto;
            overflow-y: auto;
            text-wrap: nowrap;
        }

        #detail_box {
            height: 1fr;
            overflow: auto;
        }

        #exercise_problem_scroll {
            height: 1fr;
            overflow: auto;
        }

        #exercise_problem_detail {
            height: auto;
        }

        #btn_ex_detail_toggle {
            display: none;
        }

        #activity_box {
            height: 8;
            overflow: auto;
        }

        #log {
            height: 1fr;
            overflow: auto;
        }

        #course_tree {
            height: 1fr;
        }

        #course_actions {
            height: auto;
            margin-top: 1;
        }

        #course_actions Button {
            width: 1fr;
            margin-top: 0;
            margin-right: 1;
        }

        #course_actions Button:last-child {
            margin-right: 0;
        }

        Button {
            width: 100%;
            margin-top: 1;
        }

        #progress {
            margin-top: 1;
        }
        """

        BINDINGS = [
            ("q", "quit", "退出"),
            ("l", "trigger_login", "登录"),
            ("i", "open_intro", "项目"),
            ("c", "open_config", "配置"),
            ("g", "toggle_log", "日志"),
            ("r", "refresh_courses", "刷新课程"),
            ("w", "watch_selected_course", "刷当前层级"),
            ("escape", "back_to_main", "返回主区"),
        ]

        def __init__(self) -> None:
            super().__init__()
            self.config, self.config_warning = load_config_file()
            self.logger = build_logger(str(self.config["logger_level"]))
            self.client: YukeTangQrLoginClient | None = None
            self.courses: list[Any] = []
            self.course_runtime: dict[int, CourseRuntime] = {}
            self.loading_course_indexes: set[int] = set()
            self.loading_exercise_leaf_keys: set[tuple[int, int]] = set()
            self.submitting_exercise_leaf_keys: set[tuple[int, int]] = set()
            self.pending_watch_course_index: int | None = None
            self.pending_watch_target: TreeRef | None = None
            self._last_main_screen = "control_view"
            self._busy_counter = 0
            self._watch_task_active = False
            self._qr_login_active = False
            self._exercise_detail_open_ref: tuple[int, int] | None = None

        def compose(self) -> ComposeResult:
            yield Header(show_clock=True)
            with Horizontal(id="tab_bar"):
                yield Button("● 登录", id="btn_tab_control", variant="primary")
                yield Button("项目", id="btn_tab_intro")
                yield Button("配置", id="btn_tab_config")
                yield Button("课程", id="btn_tab_course")
                yield Button("日志", id="btn_tab_log")
            with ContentSwitcher(initial="control_view", id="screen_switcher"):
                with Vertical(id="control_view"):
                    with Vertical(id="login_panel", classes="panel"):
                        with ContentSwitcher(initial="login_select_view", id="login_screen_switcher"):
                            with Vertical(id="login_select_view"):
                                yield Static("选择登录方式", classes="section")
                                yield Static("当前未登录，请选择登录方式。", id="login_select_status")
                                yield Button("扫码登录", id="btn_qr_login", variant="primary")

                            with Vertical(id="login_qr_view"):
                                yield Static("扫码登录", classes="section")
                                with Horizontal():
                                    with Vertical(id="qr_left"):
                                        yield Static("登录二维码将在这里显示。", id="qr_only_box")
                                    with Vertical(id="qr_right"):
                                        yield Static("未开始扫码登录。点击“扫码登录”后将在这里展示二维码。", id="qr_status")

                            with Vertical(id="login_status_view"):
                                yield Static("登录状态", classes="section")
                                yield Static("正在检查登录状态...", id="login_status")
                                yield Button("退出登录", id="btn_logout", variant="error")

                with Vertical(id="intro_view"):
                    with Vertical(id="intro_panel", classes="panel"):
                        yield Static("项目说明", classes="section")
                        yield Static(build_intro_text(), id="intro_box")

                with Horizontal(id="config_view"):
                    with Vertical(id="config_general_panel", classes="panel"):
                        yield Static("通用配置", classes="section")
                        yield Static("方向键选择配置项，回车切换；修改后自动保存。", id="config_hint")
                        yield OptionList(id="config_options")
                    with Vertical(id="config_ai_panel", classes="panel"):
                        yield Static("AI 自动答题", classes="section")
                        yield Static("修改输入框内容后自动保存。建议优先填写兼容 OpenAI 接口的配置。")
                        yield Static("API Key", classes="section")
                        yield Input(placeholder="请输入 API Key", id="input_llm_api_key")
                        yield Static("Base URL", classes="section")
                        yield Input(placeholder="https://api.openai.com/v1", id="input_llm_base_url")
                        yield Static("模型名称", classes="section")
                        yield Input(placeholder="gpt-3.5-turbo", id="input_llm_model")

                with Horizontal(id="course_view"):
                    with Vertical(id="course_tree_panel", classes="panel"):
                        yield Static("课程树", classes="section")
                        with Horizontal(id="course_actions"):
                            yield Button("刷新", id="btn_refresh_courses", variant="primary")
                            yield Button("看视频", id="btn_watch_course", variant="success")
                            yield Button("AI作答", id="btn_auto_exercise", variant="warning")
                        yield Tree("课程", id="course_tree")

                    with Vertical(id="course_detail_panel", classes="panel"):
                        with Vertical(id="detail_stack"):
                            with Horizontal(id="detail_columns"):
                                with Vertical(id="detail_main"):
                                    yield Static("当前选中", classes="section")
                                    yield Static("请先登录，再选择课程。", id="detail_box")
                                    yield Button("查看答题详细", id="btn_ex_detail_toggle", variant="primary")
                                with Vertical(id="detail_side"):
                                    yield Static("最近事件", classes="section")
                                    yield Static(DEFAULT_ACTIVITY_TEXT, id="activity_box")
                                    yield Static("任务进度", classes="section")
                                    yield ProgressBar(total=1, id="progress")
                                    yield Static("进度: --/--", id="progress_meta")
                                    yield Static(format_task_status(), id="progress_status")

                with Vertical(id="exercise_view"):
                    with Vertical(id="exercise_panel", classes="panel"):
                        with Horizontal(id="exercise_header"):
                            yield Static("答题详细", id="exercise_title")
                            yield Button("返回课程", id="btn_ex_back")
                        with VerticalScroll(id="exercise_problem_scroll", can_focus=True):
                            yield Static("请选择课程页中的习题后进入。", id="exercise_problem_detail")
                with Vertical(id="log_view"):
                    with Vertical(id="log_panel", classes="panel"):
                        yield Static("全部日志", classes="section")
                        yield Static("包含启动、登录、任务、调试和错误信息。")
                        yield RichLog(
                            id="log",
                            markup=False,
                            wrap=True,
                            auto_scroll=True,
                            max_lines=None,
                        )
            yield Footer()

        def on_mount(self) -> None:
            self.title = "雨课堂选择式 TUI"
            self.sub_title = "切换栏模式：登录 / 项目 / 配置 / 课程 / 日志"
            tree = self.query_one("#course_tree", Tree)
            tree.show_root = False
            tree.root.expand()
            self.refresh_config_options()
            self.reset_progress(1)
            self.refresh_action_buttons()
            self.update_tab_bar()
            self.update_activity_text(DEFAULT_ACTIVITY_TEXT)
            self.append_log(f"已启动，配置文件为 {CONFIG_FILE}。")
            self.append_log(f"项目仅供学习交流，禁止盈利；项目地址: {PROJECT_URL}", "WARN")
            if self.config_warning:
                self.append_log(self.config_warning, "WARN")
            self.show_screen("control_view", focus=False)
            self.focus_default_widget()
            self.check_login_status_worker()

        def action_trigger_login(self) -> None:
            self.show_screen("control_view")

        def action_open_config(self) -> None:
            self.open_config_view()

        def action_open_intro(self) -> None:
            self.show_screen("intro_view")

        def action_refresh_courses(self) -> None:
            self.handle_refresh_courses()

        def action_watch_selected_course(self) -> None:
            self.handle_watch_selected_course()

        def action_toggle_log(self) -> None:
            if self.current_screen_id() == "log_view":
                self.show_screen(self._last_main_screen or "course_view")
            else:
                self.show_screen("log_view")

        def action_back_to_main(self) -> None:
            if self.current_screen_id() == "exercise_view":
                self.close_exercise_detail_view()
                return
            if self.current_screen_id() == "log_view":
                fallback = "course_view" if self.client is not None else "control_view"
                self.show_screen(self._last_main_screen or fallback)
                return
            target = "course_view" if self.client is not None else "control_view"
            self.show_screen(target)

        def append_log(self, message: str, level: str = "INFO", to_ui: bool = True) -> None:
            line = f"{time.strftime('%H:%M:%S')} | {level:<5} | {message}"
            self.query_one("#log", RichLog).write(line)
            if level != "DEBUG" and (to_ui or level in {"WARN", "ERROR"}):
                self.update_activity_text(line)
            if level == "ERROR":
                self.logger.error(message)
            elif level == "WARN":
                self.logger.warning(message)
            elif level == "DEBUG":
                self.logger.debug(message)
            else:
                self.logger.info(message)

        def update_activity_text(self, text: str) -> None:
            self.query_one("#activity_box", Static).update(text)

        def focus_default_widget(self) -> None:
            current = self.current_screen_id()
            if current == "course_view":
                self.set_focus(self.query_one("#course_tree", Tree))
            elif current == "exercise_view":
                self.set_focus(self.query_one("#exercise_problem_scroll", VerticalScroll))
            elif current == "config_view":
                self.set_focus(self.query_one("#config_options", OptionList))
            elif current == "log_view":
                self.set_focus(self.query_one("#log", RichLog))
            elif current == "intro_view":
                self.set_focus(self.query_one("#btn_tab_intro", Button))
            else:
                login_current = self.current_login_screen_id()
                if login_current == "login_status_view":
                    self.set_focus(self.query_one("#btn_logout", Button))
                elif login_current == "login_qr_view":
                    self.set_focus(self.query_one("#btn_tab_control", Button))
                else:
                    self.set_focus(self.query_one("#btn_qr_login", Button))

        def current_screen_id(self) -> str:
            current = self.query_one("#screen_switcher", ContentSwitcher).current
            return current or "control_view"

        def current_login_screen_id(self) -> str:
            current = self.query_one("#login_screen_switcher", ContentSwitcher).current
            return current or "login_select_view"

        def show_login_screen(self, screen_id: str) -> None:
            self.query_one("#login_screen_switcher", ContentSwitcher).current = screen_id

        def update_tab_bar(self) -> None:
            current = self.current_screen_id()
            labels = (
                ("btn_tab_control", "登录", "control_view"),
                ("btn_tab_intro", "项目", "intro_view"),
                ("btn_tab_config", "配置", "config_view"),
                ("btn_tab_course", "课程", "course_view"),
                ("btn_tab_log", "日志", "log_view"),
            )
            for button_id, label, view_id in labels:
                button = self.query_one(f"#{button_id}", Button)
                button.label = f"● {label}" if current == view_id else label
                button.variant = "primary" if current == view_id else "default"

        def show_screen(self, screen_id: str, *, focus: bool = True) -> None:
            if screen_id != "log_view":
                self._last_main_screen = screen_id
            self.query_one("#screen_switcher", ContentSwitcher).current = screen_id
            self.update_tab_bar()
            if not focus:
                return
            self.focus_default_widget()

        def refresh_action_buttons(self) -> None:
            busy = self._busy_counter > 0
            self.query_one("#btn_qr_login", Button).disabled = busy
            self.query_one("#btn_logout", Button).disabled = busy or self.client is None
            self.query_one("#btn_refresh_courses", Button).disabled = busy
            self.query_one("#btn_watch_course", Button).disabled = busy or self.client is None or self._watch_task_active
            self.query_one("#btn_auto_exercise", Button).disabled = busy or self.client is None or self._watch_task_active

        def set_busy(self, busy: bool) -> None:
            if busy:
                self._busy_counter += 1
            else:
                self._busy_counter = max(0, self._busy_counter - 1)
            self.refresh_action_buttons()

        def reset_progress(self, total: int) -> None:
            self.query_one("#progress", ProgressBar).update(total=1, progress=0)
            self.set_progress_meta(f"进度: --/-- | 共 {max(1, total)} 个任务")
            self.set_progress_status(format_task_status())

        def set_progress_meta(self, text: str) -> None:
            self.query_one("#progress_meta", Static).update(text)

        def set_progress_time(
            self,
            current_seconds: float,
            total_seconds: float,
            *,
            item_index: int | None = None,
            item_total: int | None = None,
        ) -> None:
            safe_total = max(1.0, float(total_seconds or 0.0))
            safe_current = max(0.0, min(float(current_seconds or 0.0), safe_total))
            self.query_one("#progress", ProgressBar).update(
                total=max(1, int(safe_total)),
                progress=min(max(0, int(safe_current)), max(1, int(safe_total))),
            )
            text = f"进度: {format_range(safe_current, safe_total)}"
            if item_index is not None and item_total is not None:
                text = f"{text} | 任务 {item_index}/{item_total}"
            self.set_progress_meta(text)

        def set_progress_status(self, text: str) -> None:
            self.query_one("#progress_status", Static).update(text)

        def set_qr(self, text: str) -> None:
            self.query_one("#qr_only_box", Static).update(text)

        def update_qr_status(self, text: str) -> None:
            self.query_one("#qr_status", Static).update(text)

        def update_login_status(self, text: str) -> None:
            self.query_one("#login_status", Static).update(text)

        def update_login_select_status(self, text: str) -> None:
            self.query_one("#login_select_status", Static).update(text)

        def update_detail_text(self, text: str) -> None:
            self.query_one("#detail_box", Static).update(text)

        def render_logged_out_detail(self, message: str) -> str:
            return join_detail_sections(
                (
                    "状态",
                    (
                        "当前未登录。",
                        message,
                        "请在左侧选择登录方式，完成后再浏览课程树。",
                    ),
                ),
                (
                    "提示",
                    (
                        "首次进入会尝试读取本地 cookies。",
                        f"登录信息默认保存在 {self.config['cookies_file']}。",
                    ),
                ),
            )

        def render_logged_in_status(self, courses: list[Any], source: str) -> str:
            return join_detail_sections(
                (
                    "状态",
                    format_summary_pairs(
                        [
                            ("登录结果", "已登录"),
                            ("来源", source),
                            ("cookies 文件", self.config["cookies_file"]),
                            ("课程身份", CONFIG_SPEC_BY_KEY["identity"].formatter(self.config["identity"])),
                            ("课程数", len(courses)),
                        ]
                    ),
                ),
            )

        def render_course_detail_text(
            self,
            course: Any,
            runtime: CourseRuntime | None,
        ) -> str:
            overview = format_summary_pairs(
                [
                    ("课程", course.name),
                    ("教师", course.teacher.name),
                    ("classroom_id", course.classroom_id),
                ]
            )
            if runtime is None:
                return join_detail_sections(
                    ("概览", overview),
                    ("状态", ("尚未加载章节。", "展开课程节点后会自动拉取章节、进度和习题概况。")),
                )
            exercise_count = count_exercise_leaves(runtime.chapters)
            metrics = format_summary_pairs(
                [
                    ("总完成度", format_percent(float(runtime.schedule.total_schedule or 0.0))),
                    ("章节数", len(runtime.chapters)),
                    ("视频数", len(runtime.video_candidates)),
                    ("习题数", exercise_count),
                ]
            )
            return join_detail_sections(
                ("概览", overview),
                ("统计", metrics),
                (
                    "习题分数",
                    format_exercise_score_overview(
                        list(runtime.exercise_details.values()),
                        total_sets=exercise_count,
                    ),
                ),
            )

        def render_chapter_detail_text(self, runtime: CourseRuntime, chapter: Any) -> str:
            rates = [
                get_leaf_rate(runtime.schedule, leaf.id)
                for section in chapter.section_leaf_list
                for leaf in iter_section_leaves(section)
            ]
            exercise_leaf_ids = [
                leaf.id
                for section in chapter.section_leaf_list
                for leaf in iter_section_leaves(section)
                if is_exercise_leaf_type(leaf.leaf_type)
            ]
            loaded_exercises = [
                runtime.exercise_details[leaf_id]
                for leaf_id in exercise_leaf_ids
                if leaf_id in runtime.exercise_details
            ]
            return join_detail_sections(
                (
                    "位置",
                    format_summary_pairs(
                        [
                            ("课程", runtime.detail.course_name),
                            ("章节", chapter.name),
                        ]
                    ),
                ),
                (
                    "统计",
                    format_summary_pairs(
                        [
                            ("章节完成度", format_percent(average_rate(rates))),
                            ("小节数", len(chapter.section_leaf_list)),
                            ("部分数", chapter_leaf_count(chapter)),
                            ("习题数", chapter_exercise_count(chapter)),
                        ]
                    ),
                ),
                (
                    "习题分数",
                    format_exercise_score_overview(
                        loaded_exercises,
                        total_sets=chapter_exercise_count(chapter),
                    ),
                ),
            )

        def render_section_detail_text(self, runtime: CourseRuntime, chapter: Any, section: Any) -> str:
            rates = [get_leaf_rate(runtime.schedule, leaf.id) for leaf in iter_section_leaves(section)]
            exercise_leaf_ids = [
                leaf.id
                for leaf in iter_section_leaves(section)
                if is_exercise_leaf_type(leaf.leaf_type)
            ]
            loaded_exercises = [
                runtime.exercise_details[leaf_id]
                for leaf_id in exercise_leaf_ids
                if leaf_id in runtime.exercise_details
            ]
            return join_detail_sections(
                (
                    "位置",
                    format_summary_pairs(
                        [
                            ("课程", runtime.detail.course_name),
                            ("章节", chapter.name),
                            ("小节", section.name),
                        ]
                    ),
                ),
                (
                    "统计",
                    format_summary_pairs(
                        [
                            ("小节完成度", format_percent(average_rate(rates))),
                            ("部分数", section_leaf_count(section)),
                            ("习题数", section_exercise_count(section)),
                        ]
                    ),
                ),
                (
                    "习题分数",
                    format_exercise_score_overview(
                        loaded_exercises,
                        total_sets=section_exercise_count(section),
                    ),
                ),
            )

        def render_leaf_header_text(
            self,
            runtime: CourseRuntime,
            chapter: Any,
            section: Any,
            leaf: Any,
        ) -> str:
            rate = get_leaf_rate(runtime.schedule, leaf.id)
            status = ["未开放"] if leaf.is_locked else []
            return join_detail_sections(
                (
                    "位置",
                    format_summary_pairs(
                        [
                            ("课程", runtime.detail.course_name),
                            ("章节", chapter.name),
                            ("小节", section.name),
                            ("部分", leaf.name),
                        ]
                    ),
                ),
                (
                    "状态",
                    format_summary_pairs(
                        [
                            ("类型", leaf_type_label(leaf.leaf_type)),
                            ("完成度", format_percent(rate)),
                            ("leaf_id", leaf.id),
                            ("附加状态", " / ".join(status) if status else None),
                        ]
                    ),
                ),
            )

        def reset_qr_panel(self, *, logged_in: bool) -> None:
            if logged_in:
                self.update_qr_status("当前已登录，如需切换账号可重新登录。")
                self.set_qr("登录二维码区域空闲。")
            else:
                self.update_qr_status("未开始扫码登录。点击“扫码登录”后将在这里展示二维码。")
                self.set_qr("登录二维码将在这里显示。")

        def logout(self) -> None:
            if self._busy_counter > 0:
                self.append_log("当前有任务执行中，请稍后再退出登录。", "WARN")
                return
            cookies_file = Path(str(self.config["cookies_file"]))
            try:
                if cookies_file.exists():
                    cookies_file.unlink()
            except Exception as exc:
                self.append_log(f"删除登录信息失败: {exc}", "ERROR")
                return
            self.append_log("已退出登录，本地登录信息已清除。")
            self.update_logged_out("已退出登录，本地登录信息已清除。")

        def refresh_config_options(self) -> None:
            option_list = self.query_one("#config_options", OptionList)
            option_list.clear_options()
            for spec in CONFIG_SPECS:
                option_list.add_option(
                    Option(
                        f"{spec.label}: {spec.formatter(self.config[spec.key])}",
                        id=spec.key,
                    )
                )
            
            self.query_one("#input_llm_api_key", Input).value = self.config.get("llm_api_key", "")
            self.query_one("#input_llm_base_url", Input).value = self.config.get("llm_base_url", "")
            self.query_one("#input_llm_model", Input).value = self.config.get("llm_model", "")

        def on_input_changed(self, event: Input.Changed) -> None:
            input_id = event.input.id
            if input_id == "input_llm_api_key":
                self.config["llm_api_key"] = event.value
            elif input_id == "input_llm_base_url":
                self.config["llm_base_url"] = event.value
            elif input_id == "input_llm_model":
                self.config["llm_model"] = event.value
            self.persist_config()

        def update_logged_out(self, message: str) -> None:
            self.client = None
            self.courses = []
            self.course_runtime = {}
            self.loading_course_indexes.clear()
            self.loading_exercise_leaf_keys.clear()
            self.submitting_exercise_leaf_keys.clear()
            self.pending_watch_course_index = None
            self.pending_watch_target = None
            self._watch_task_active = False
            self._exercise_detail_open_ref = None
            self.clear_course_tree()
            self.reset_qr_panel(logged_in=False)
            self.show_login_screen("login_select_view")
            self.show_screen("control_view", focus=False)
            self._qr_login_active = False
            self.reset_progress(1)
            self.update_login_select_status(
                (
                    f"未登录\n"
                    f"{message}\n"
                    "请选择登录方式。"
                )
            )
            self.refresh_action_buttons()
            self.update_exercise_action_buttons(enabled=False)
            self.update_detail_text(self.render_logged_out_detail(message))
            self.focus_default_widget()

        def on_logged_in(self, client: YukeTangQrLoginClient, courses: list[Any], source: str) -> None:
            self.client = client
            self.courses = courses
            self.course_runtime = {}
            self.loading_course_indexes.clear()
            self.loading_exercise_leaf_keys.clear()
            self.submitting_exercise_leaf_keys.clear()
            self.pending_watch_course_index = None
            self.pending_watch_target = None
            self._watch_task_active = False
            self._qr_login_active = False
            self._exercise_detail_open_ref = None
            self.rebuild_course_tree()
            self.reset_progress(1)
            self.update_login_status(self.render_logged_in_status(courses, source))
            self.reset_qr_panel(logged_in=True)
            self.show_login_screen("login_status_view")
            self.show_screen("course_view", focus=False)
            self.refresh_action_buttons()
            self.append_log(f"登录有效，已加载课程 {len(courses)} 门。")
            self.update_exercise_action_buttons(enabled=False)
            if not courses:
                self.append_log("当前身份下没有课程，可切换配置里的“课程身份”后刷新。", "WARN")
                self.update_detail_text(
                    join_detail_sections(
                        ("状态", ("当前身份下没有课程。", "可以去配置页切换“课程身份”后刷新课程列表。")),
                    )
                )
            else:
                self.update_detail_text(
                    join_detail_sections(
                        ("状态", ("请在左侧课程树中选择课程。", "展开节点后会自动加载章节、进度和习题详情。")),
                    )
                )
            self.focus_default_widget()

        def persist_config(self) -> bool:
            try:
                save_config_file(self.config)
            except Exception as exc:
                self.append_log(f"保存配置失败: {exc}", "ERROR")
                return False
            return True

        def open_config_view(self) -> None:
            self.refresh_config_options()
            self.show_screen("config_view", focus=False)
            self.set_focus(self.query_one("#config_options", OptionList))

        def get_watch_options(self) -> dict[str, Any]:
            return {
                "target_rate": float(self.config["target_rate"]),
                "heartbeat_interval": int(self.config["heartbeat_interval"]),
                "batch_size": int(self.config["batch_size"]),
                "max_seconds": self.config["max_seconds"],
                "playback_rate": float(self.config["playback_rate"]),
                "sleep_jitter": float(self.config["sleep_jitter"]),
                "force": bool(self.config["force"]),
                "dry_run": bool(self.config["dry_run"]),
            }

        def cycle_config_value(self, key: str) -> None:
            spec = CONFIG_SPEC_BY_KEY[key]
            current = self.config[key]
            try:
                index = spec.choices.index(current)
            except ValueError:
                index = -1
            self.config[key] = spec.choices[(index + 1) % len(spec.choices)]
            self.refresh_config_options()
            if key == "logger_level":
                apply_logger_level(self.logger, str(self.config[key]))
            if self.persist_config():
                self.append_log(f"{spec.label} 已切换为 {spec.formatter(self.config[key])}，并已保存。")
            if key == "identity" and self.client is not None:
                self.handle_refresh_courses()

        def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
            option_id = event.option.id or ""
            if event.option_list.id == "config_options":
                if option_id in CONFIG_SPEC_BY_KEY:
                    self.cycle_config_value(option_id)

        def on_button_pressed(self, event: Button.Pressed) -> None:
            button_id = event.button.id
            if button_id == "btn_tab_control":
                self.show_screen("control_view")
            elif button_id == "btn_tab_intro":
                self.show_screen("intro_view")
            elif button_id == "btn_tab_config":
                self.show_screen("config_view")
            elif button_id == "btn_tab_course":
                if self.current_screen_id() == "exercise_view":
                    self.close_exercise_detail_view()
                else:
                    self.show_screen("course_view")
            elif button_id == "btn_tab_log":
                self.show_screen("log_view")
            elif button_id == "btn_qr_login":
                self.start_qr_login()
            elif button_id == "btn_logout":
                self.logout()
            elif button_id == "btn_refresh_courses":
                self.handle_refresh_courses()
            elif button_id == "btn_watch_course":
                self.handle_watch_selected_course()
            elif button_id == "btn_auto_exercise":
                self.handle_auto_exercise_course()
            elif button_id == "btn_ex_detail_toggle":
                self.toggle_exercise_detail_view()
            elif button_id == "btn_ex_back":
                self.close_exercise_detail_view()

        def on_key(self, event) -> None:
            key = getattr(event, "key", "")
            if self.current_screen_id() == "exercise_view":
                return
            option_index: int | None = None
            if key.isdigit() and key != "0":
                option_index = int(key) - 1
            elif len(key) == 1 and "a" <= key.lower() <= "i":
                option_index = ord(key.lower()) - ord("a")
            if option_index is not None:
                if self.current_screen_id() != "exercise_view":
                    return
                context = self.get_exercise_context()
                if context is not None:
                    self.toggle_current_exercise_option(option_index)
                    event.stop()

        def on_tree_node_highlighted(self, event: Tree.NodeHighlighted) -> None:
            self.update_selected_info(event.node)

        def on_tree_node_selected(self, event: Tree.NodeSelected) -> None:
            self.update_selected_info(event.node)
            course_index = self.get_selected_course_index(event.node)
            if course_index is not None and course_index not in self.course_runtime:
                self.load_course_worker(course_index)

        def on_tree_node_expanded(self, event: Tree.NodeExpanded) -> None:
            course_index = self.get_selected_course_index(event.node)
            if course_index is not None and course_index not in self.course_runtime:
                self.load_course_worker(course_index)

