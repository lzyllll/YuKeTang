from __future__ import annotations

from pathlib import Path
import time
from typing import Any

from textual import work
from yuketang import YukeTangQrLoginClient
from yuketang.utils.wechat import login_succeeded

from .common import (
    CourseRuntime,
    TreeRef,
    build_qr_text,
    count_exercise_leaves,
    format_percent,
    format_task_status,
    get_leaf_rate,
    iter_video_leaves,
    load_client,
    save_login_info,
    save_qr_image_file,
)

class WatchVideosLoginMixin:
        def handle_refresh_courses(self) -> None:
            if self.client is None:
                self.check_login_status_worker()
                return
            self.show_screen("course_view", focus=False)
            self.refresh_courses_worker()

        def start_qr_login(self) -> None:
            if self._busy_counter > 0:
                self.append_log("当前有任务执行中，请稍后再开始登录。", "WARN")
                return
            self._qr_login_active = True
            self.show_login_screen("login_qr_view")
            self.show_screen("control_view", focus=False)
            self.set_qr("正在生成登录二维码...")
            self.update_qr_status("请稍候，正在准备登录二维码。")
            self.start_qr_login_worker()

        @work(thread=True)
        def check_login_status_worker(self) -> None:
            self.call_from_thread(self.set_busy, True)
            try:
                cookies_file = str(self.config["cookies_file"])
                if not Path(cookies_file).exists():
                    self.call_from_thread(
                        self.update_logged_out,
                        f"未找到 {cookies_file}",
                    )
                    return

                client = load_client(cookies_file)
                courses = client.get_courses(identity=int(self.config["identity"]))
                self.call_from_thread(
                    self.on_logged_in,
                    client,
                    courses,
                    f"读取本地 cookies ({cookies_file})",
                )
            except Exception as exc:
                self.call_from_thread(
                    self.update_logged_out,
                    f"登录状态无效: {exc}",
                )
            finally:
                self.call_from_thread(self.set_busy, False)

        @work(thread=True)
        def start_qr_login_worker(self) -> None:
            self.call_from_thread(self.set_busy, True)
            try:
                cookies_file = str(self.config["cookies_file"])
                timeout_seconds = int(self.config["login_timeout"])
                client = YukeTangQrLoginClient()
                self.call_from_thread(self.append_log, "正在准备登录二维码...")
                qr_context = client.prepare_qr_login()
                qr_image_path = save_qr_image_file(qr_context)
                if qr_image_path is not None:
                    self.call_from_thread(self.append_log, f"登录二维码图片已保存: {qr_image_path}")
                qr_text = build_qr_text(client, qr_context, qr_image_path=qr_image_path)
                self.call_from_thread(self.set_qr, qr_text)
                self.call_from_thread(self.update_qr_status, "请使用微信扫码并确认登录。")
                self.call_from_thread(self.append_log, "请使用微信扫码并确认登录。")

                deadline = time.time() + timeout_seconds
                wx_code = client.poll_wechat_login(
                    qr_context.uuid,
                    deadline,
                    emit=lambda msg: self.call_from_thread(self.append_log, msg),
                )
                if not wx_code:
                    raise TimeoutError("登录超时或已取消。")

                callback_response = client.callback_yuketang_login(qr_context.config, wx_code)
                login_result = client.collect_login_result(callback_response)
                if not login_succeeded(login_result):
                    raise RuntimeError("登录回调完成，但用户信息接口未返回成功。")

                save_login_info(
                    cookies_file,
                    {
                        "cookies": login_result.cookies,
                        "cookie_header": login_result.cookie_header,
                        "callback": login_result.callback,
                    },
                )
                courses = client.get_courses(identity=int(self.config["identity"]))
                self.call_from_thread(self.update_qr_status, "登录成功，正在进入主界面...")
                self.call_from_thread(self.append_log, f"登录成功，已保存到 {cookies_file}")
                self.call_from_thread(self.on_logged_in, client, courses, "登录")
            except Exception as exc:
                self.call_from_thread(self.update_qr_status, "登录失败，请查看登录状态。")
                self.call_from_thread(self.append_log, f"登录失败: {exc}", "ERROR")
                self.call_from_thread(
                    self.update_logged_out,
                    f"登录失败: {exc}",
                )
            finally:
                self.call_from_thread(self.set_busy, False)

        @work(thread=True)
        def refresh_courses_worker(self) -> None:
            self.call_from_thread(self.set_busy, True)
            try:
                if self.client is None:
                    raise RuntimeError("客户端未初始化。")
                courses = self.client.get_courses(identity=int(self.config["identity"]))
                self.call_from_thread(
                    self.on_logged_in,
                    self.client,
                    courses,
                    "刷新课程列表",
                )
            except Exception as exc:
                self.call_from_thread(self.append_log, f"刷新课程列表失败: {exc}", "ERROR")
            finally:
                self.call_from_thread(self.set_busy, False)

        @work(thread=True)
        def load_course_worker(self, course_index: int) -> None:
            if course_index in self.loading_course_indexes:
                return

            self.loading_course_indexes.add(course_index)
            self.call_from_thread(self.set_busy, True)
            try:
                if self.client is None:
                    raise RuntimeError("请先登录。")
                if course_index < 0 or course_index >= len(self.courses):
                    raise RuntimeError("课程索引无效。")

                course = self.courses[course_index]
                self.call_from_thread(
                    self.set_progress_status,
                    format_task_status(
                        phase="正在加载课程",
                        course_name=course.name,
                    ),
                )
                self.call_from_thread(self.append_log, f"正在加载课程: {course.name}")
                detail = self.client.get_classroom_detail(
                    classroom_id=course.classroom_id,
                    role=course.role,
                    university_id=course.course.university_id,
                    platform_id=course.course.platform,
                )
                chapters = self.client.get_course_chapters(
                    classroom_id=course.classroom_id,
                    course_sign=detail.course_sign,
                    university_id=detail.uv_id,
                    platform_id=detail.platform,
                )
                schedule = self.client.get_course_schedule(
                    classroom_id=course.classroom_id,
                    course_sign=detail.course_sign,
                    university_id=detail.uv_id,
                    platform_id=detail.platform,
                )

                candidates: list[dict[str, Any]] = []
                for chapter, section, leaf in iter_video_leaves(chapters):
                    candidates.append(
                        {
                            "chapter": chapter,
                            "section": section,
                            "leaf": leaf,
                            "schedule_rate": get_leaf_rate(schedule, leaf.id),
                        }
                    )

                self.call_from_thread(
                    self.on_course_loaded,
                    course_index,
                    detail,
                    chapters,
                    schedule,
                    candidates,
                )
            except Exception as exc:
                self.call_from_thread(self.on_course_load_failed, course_index, str(exc))
            finally:
                self.loading_course_indexes.discard(course_index)
                self.call_from_thread(self.set_busy, False)

        def on_course_loaded(
            self,
            course_index: int,
            detail: Any,
            chapters: list[Any],
            schedule: Any,
            candidates: list[dict[str, Any]],
        ) -> None:
            selected_ref = self.get_selected_tree_ref()
            course = self.courses[course_index]
            runtime = CourseRuntime(
                course=course,
                detail=detail,
                chapters=chapters,
                schedule=schedule,
                video_candidates=candidates,
            )
            self.course_runtime[course_index] = runtime
            course_node = self.find_course_node(course_index)
            if course_node is not None:
                self.populate_course_node(course_node, course_index, runtime)
                course_node.expand()
            self.restore_tree_selection(selected_ref)
            self.update_selected_info()
            self.set_progress_status(
                format_task_status(
                    phase="课程已加载",
                    course_name=detail.course_name,
                )
            )
            self.append_log(
                (
                    f"课程已加载: {detail.course_name} | 章节数={len(chapters)} | "
                    f"视频数={len(candidates)} | 习题数={count_exercise_leaves(chapters)} | "
                    f"总完成度={format_percent(float(schedule.total_schedule or 0.0))}"
                )
            )
            if self.pending_watch_course_index == course_index:
                self.pending_watch_course_index = None
                target = self.pending_watch_target or TreeRef(kind="course", course_index=course_index)
                self.pending_watch_target = None
                selection = self.get_watch_selection(target, runtime)
                if selection is None:
                    self.append_log("课程已加载，但无法解析待执行的观看范围。", "ERROR")
                else:
                    scope_label, selected = selection
                    if not selected:
                        self.append_log(f"{scope_label} 下没有可处理的视频。", "WARN")
                    else:
                        self.append_log(f"课程已加载，开始执行模拟观看：{scope_label}")
                        self._watch_task_active = True
                        self.refresh_action_buttons()
                        self.run_watch_worker(course_index, scope_label, selected)

        def on_course_load_failed(self, course_index: int, message: str) -> None:
            if self.pending_watch_course_index == course_index:
                self.pending_watch_course_index = None
                self.pending_watch_target = None
            self.set_progress_status(format_task_status(phase="课程加载失败"))
            self.append_log(f"加载课程失败: {message}", "ERROR")

