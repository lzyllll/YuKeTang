from __future__ import annotations

from typing import Any

from textual import work
from textual.widgets import Button
from yuketang.core.constants import BASE_URL
from yuketang.utils.video import get_video_duration, pick_preferred_video_url

from .common import format_range, format_task_status, get_leaf_rate

class WatchVideosWatchMixin:
        def handle_watch_selected_course(self) -> None:
            if self._watch_task_active or self.query_one("#btn_watch_course", Button).disabled:
                self.append_log("有任务正在执行中，请稍候再开始模拟观看。", "WARN")
                return

            if self.client is None:
                self.append_log("请先登录。", "ERROR")
                return

            self.show_screen("course_view", focus=False)

            target = self.get_watch_target_ref()
            if target is None or target.course_index is None:
                self.append_log("请先在课程树中选中课程、章节、小节或视频节点。", "ERROR")
                return

            course_index = target.course_index
            if course_index not in self.course_runtime:
                self.pending_watch_course_index = course_index
                self.pending_watch_target = target
                self.append_log("课程尚未加载，先加载章节与完成度。")
                self.load_course_worker(course_index)
                return

            runtime = self.course_runtime[course_index]
            selection = self.get_watch_selection(target, runtime)
            if selection is None:
                self.append_log("当前选中节点无法解析观看范围。", "ERROR")
                return
            scope_label, selected = selection
            if not selected:
                self.append_log(f"{scope_label} 下没有可处理的视频。", "WARN")
                return

            self.pending_watch_target = None
            self._watch_task_active = True
            self.refresh_action_buttons()
            self.run_watch_worker(course_index, scope_label, selected)

        def on_course_schedule_refreshed(self, course_index: int, schedule: Any) -> None:
            selected_ref = self.get_selected_tree_ref()
            runtime = self.course_runtime.get(course_index)
            if runtime is None:
                return
            runtime.schedule = schedule
            for item in runtime.video_candidates:
                item["schedule_rate"] = get_leaf_rate(schedule, item["leaf"].id)
            course_node = self.find_course_node(course_index)
            if course_node is not None:
                self.populate_course_node(course_node, course_index, runtime)
            self.restore_tree_selection(selected_ref)
            self.update_selected_info()

        @work(thread=True)
        def run_watch_worker(
            self,
            course_index: int,
            scope_label: str,
            selected: list[dict[str, Any]],
        ) -> None:
            self.call_from_thread(self.set_busy, True)
            try:
                if self.client is None:
                    raise RuntimeError("客户端未初始化。")
                runtime = self.course_runtime.get(course_index)
                if runtime is None:
                    raise RuntimeError("课程尚未加载完成。")

                options = self.get_watch_options()
                pending_selected, pre_skipped = self.filter_watch_candidates(
                    selected,
                    target_rate=float(options["target_rate"]),
                    force=bool(options["force"]),
                )
                if not pending_selected:
                    if pre_skipped > 0:
                        self.call_from_thread(
                            self.set_progress_status,
                            format_task_status(
                                phase="无需执行",
                                course_name=runtime.detail.course_name,
                            ),
                        )
                        self.call_from_thread(
                            self.append_log,
                            f"{scope_label} 下的视频已全部达到目标完成度，无需执行。",
                            "WARN",
                        )
                        return
                    raise RuntimeError(f"{scope_label} 下没有可处理的视频。")

                executable_selected: list[dict[str, Any]] = []
                live_skipped = 0
                if not options["force"]:
                    self.call_from_thread(
                        self.set_progress_status,
                        format_task_status(
                            phase="预检查完成度",
                            course_name=runtime.detail.course_name,
                        ),
                    )
                    for item in pending_selected:
                        leaf = item["leaf"]
                        try:
                            leaf_info = self.client.get_leaf_info(
                                classroom_id=runtime.course.classroom_id,
                                leaf_id=leaf.id,
                                university_id=runtime.detail.uv_id,
                                platform_id=runtime.detail.platform,
                            )
                            progress = self.client.get_video_watch_progress(
                                course_id=int(leaf_info["course_id"]),
                                user_id=int(leaf_info["user_id"]),
                                classroom_id=runtime.course.classroom_id,
                                video_id=leaf.id,
                            )
                            current_rate = float(progress.get("rate") or item.get("schedule_rate") or 0.0)
                            if current_rate >= options["target_rate"]:
                                live_skipped += 1
                                item["schedule_rate"] = current_rate
                                self.call_from_thread(
                                    self.append_log,
                                    f"预检查跳过 {leaf.name}，当前完成度 {current_rate:.0%} 已达目标。",
                                    "INFO",
                                    False,
                                )
                                continue
                            item["prefetched_leaf_info"] = leaf_info
                            item["prefetched_progress"] = progress
                            executable_selected.append(item)
                        except Exception as exc:
                            self.call_from_thread(
                                self.append_log,
                                f"预检查 {leaf.name} 失败，将继续进入正式流程: {exc}",
                                "WARN",
                            )
                            executable_selected.append(item)
                else:
                    executable_selected = list(pending_selected)

                if not executable_selected:
                    total_skipped = pre_skipped + live_skipped
                    self.call_from_thread(
                        self.set_progress_status,
                        format_task_status(
                            phase="无需执行",
                            course_name=runtime.detail.course_name,
                        ),
                    )
                    self.call_from_thread(
                        self.append_log,
                        f"{scope_label} 下的视频在预检查后已全部达到目标完成度，无需执行。",
                        "WARN",
                    )
                    if total_skipped > 0:
                        self.call_from_thread(
                            self.set_progress_meta,
                            f"进度: --/-- | 已过滤 {total_skipped} 个任务",
                        )
                    return

                self.call_from_thread(self.reset_progress, len(executable_selected))
                self.call_from_thread(
                    self.set_progress_status,
                    format_task_status(
                        phase="准备执行",
                        course_name=runtime.detail.course_name,
                    ),
                )
                self.call_from_thread(
                    self.append_log,
                    (
                        f"开始执行模拟观看：{scope_label} | 原始视频数={len(selected)} | "
                        f"待处理视频数={len(executable_selected)}"
                    ),
                )
                if pre_skipped > 0:
                    self.call_from_thread(
                        self.append_log,
                        f"已预过滤 {pre_skipped} 个已达标视频，不再进入任务进度迭代。",
                    )
                if live_skipped > 0:
                    self.call_from_thread(
                        self.append_log,
                        f"已在正式执行前额外过滤 {live_skipped} 个实时已达标视频。",
                    )
                processed = 0
                skipped = pre_skipped + live_skipped
                failed = 0

                for index, item in enumerate(executable_selected, start=1):
                    chapter = item["chapter"]
                    section = item["section"]
                    leaf = item["leaf"]
                    try:
                        leaf_info = item.get("prefetched_leaf_info")
                        if not leaf_info:
                            leaf_info = self.client.get_leaf_info(
                                classroom_id=runtime.course.classroom_id,
                                leaf_id=leaf.id,
                                university_id=runtime.detail.uv_id,
                                platform_id=runtime.detail.platform,
                            )
                        media = leaf_info.get("content_info", {}).get("media", {})
                        ccid = media.get("ccid") or media.get("ccurl") or ""
                        duration = float(media.get("duration") or 0.0)
                        if media.get("type") != "video" or not ccid:
                            self.call_from_thread(
                                self.append_log,
                                f"[{index}] 跳过 {leaf.name}，非视频或者没有ccid。",
                                "WARN",
                            )
                            skipped += 1
                            continue

                        if duration <= 0:
                            try:
                                playurl = self.client.get_video_playurl(
                                    classroom_id=runtime.course.classroom_id,
                                    leaf_id=leaf.id,
                                    ccid=str(ccid),
                                )
                                source_summary = {
                                    key: len(value) if isinstance(value, list) else 1
                                    for key, value in playurl.playurl.sources.items()
                                }
                                self.call_from_thread(
                                    self.append_log,
                                    (
                                        f"[{index}] {leaf.name} 接口时长为 0，开始尝试 mp4 解析: "
                                        f"ccid={ccid}, sources={source_summary}"
                                    ),
                                    "DEBUG",
                                    False,
                                )
                                video_url = pick_preferred_video_url(playurl)
                                self.call_from_thread(
                                    self.append_log,
                                    (
                                        f"[{index}] {leaf.name} 已选择视频源: "
                                        f"{video_url.split('?', 1)[0] if video_url else '<empty>'}"
                                    ),
                                    "DEBUG",
                                    False,
                                )
                                if video_url:
                                    parsed_duration = get_video_duration(
                                        video_url,
                                        session=self.client.session,
                                        headers={
                                            "Accept": "*/*",
                                            "Origin": BASE_URL,
                                            "Referer": f"{BASE_URL}/",
                                        },
                                        debug=lambda message, leaf_name=leaf.name, current_index=index: self.call_from_thread(
                                            self.append_log,
                                            f"[{current_index}] {leaf_name} mp4-debug | {message}",
                                            "DEBUG",
                                            False,
                                        ),
                                    )
                                    self.call_from_thread(
                                        self.append_log,
                                        f"[{index}] {leaf.name} mp4 解析结果: {parsed_duration!r}",
                                        "DEBUG",
                                        False,
                                    )
                                    if parsed_duration and parsed_duration > 0:
                                        duration = parsed_duration
                                        self.call_from_thread(
                                            self.append_log,
                                            f"[{index}] {leaf.name} 接口时长为 0，已从 mp4 解析到 {duration:.2f}s。",
                                            "INFO",
                                            False,
                                        )
                            except Exception as exc:
                                self.call_from_thread(
                                    self.append_log,
                                    f"[{index}] {leaf.name} mp4 时长解析失败: {exc}",
                                    "WARN",
                                )

                        if duration <= 0:
                            self.call_from_thread(
                                self.append_log,
                                f"[{index}] 跳过 {leaf.name}，尝试mp4解析，仍然无法解析视频时长。",
                                "WARN",
                            )
                            skipped += 1
                            continue

                        progress = item.get("prefetched_progress")
                        if not progress:
                            progress = self.client.get_video_watch_progress(
                                course_id=int(leaf_info["course_id"]),
                                user_id=int(leaf_info["user_id"]),
                                classroom_id=runtime.course.classroom_id,
                                video_id=leaf.id,
                            )
                        current_rate = float(progress.get("rate") or item["schedule_rate"] or 0.0)
                        current_point = float(progress.get("last_point") or 0.0)
                        self.call_from_thread(
                            self.set_progress_time,
                            current_point,
                            duration,
                            item_index=index,
                            item_total=len(executable_selected),
                        )
                        self.call_from_thread(
                            self.append_log,
                            (
                                f"[{index}] {chapter.name} / {section.name} / {leaf.name} "
                                f"rate={current_rate:.4f} point={format_range(current_point, duration)}"
                            ),
                            "INFO",
                            False,
                        )

                        if not options["force"] and current_rate >= options["target_rate"]:
                            self.call_from_thread(
                                self.append_log,
                                f"[{index}] {leaf.name} 已达到目标完成度，跳过。",
                                "WARN",
                            )
                            skipped += 1
                            continue

                        if options["dry_run"]:
                            self.call_from_thread(
                                self.set_progress_status,
                                format_task_status(
                                    phase="演练模式",
                                    course_name=runtime.detail.course_name,
                                    chapter_name=chapter.name,
                                    section_name=section.name,
                                    leaf_name=leaf.name,
                                ),
                            )
                            self.call_from_thread(
                                self.set_progress_meta,
                                f"进度: --/-- | 任务 {index}/{len(executable_selected)}",
                            )
                            self.call_from_thread(
                                self.append_log,
                                f"[{index}] {leaf.name} dry_run 已开启，不提交心跳。",
                            )
                            skipped += 1
                            continue

                        self.call_from_thread(
                            self.set_progress_status,
                            format_task_status(
                                phase="模拟观看",
                                course_name=runtime.detail.course_name,
                                chapter_name=chapter.name,
                                section_name=section.name,
                                leaf_name=leaf.name,
                            )
                        )
                        self.call_from_thread(
                            self.set_progress_meta,
                            f"进度: --/-- | 任务 {index}/{len(executable_selected)}",
                        )

                        result = self.client.simulate_video_watch(
                            classroom_id=runtime.course.classroom_id,
                            leaf_id=leaf.id,
                            university_id=runtime.detail.uv_id,
                            platform_id=runtime.detail.platform,
                            course_id=int(leaf_info["course_id"]),
                            user_id=int(leaf_info["user_id"]),
                            sku_id=int(leaf_info["sku_id"]),
                            ccid=str(ccid),
                            duration=duration,
                            target_rate=float(options["target_rate"]),
                            heartbeat_interval=int(options["heartbeat_interval"]),
                            batch_size=int(options["batch_size"]),
                            max_seconds=options["max_seconds"],
                            playback_rate=float(options["playback_rate"]),
                            sleep_jitter=float(options["sleep_jitter"]),
                            emit=lambda message: self.call_from_thread(
                                self.append_log,
                                message,
                                "INFO",
                                False,
                            ),
                            progress_callback=lambda current, _target, *, _duration=duration, _index=index, _total=len(executable_selected): self.call_from_thread(
                                self.set_progress_time,
                                current,
                                _duration,
                                item_index=_index,
                                item_total=_total,
                            ),
                        )
                        after = result["after"]
                        item["schedule_rate"] = float(after.get("rate") or item["schedule_rate"] or 0.0)
                        self.call_from_thread(
                            self.append_log,
                            (
                                f"完成: {leaf.name} | "
                                f"before={float(result['before'].get('rate') or 0.0):.4f} "
                                f"after={float(after.get('rate') or 0.0):.4f} "
                                f"last_point={format_range(float(after.get('last_point') or 0.0), duration)} "
                                f"batches={int(result.get('posted_batches') or 0)}"
                            ),
                            "INFO",
                            False,
                        )
                        processed += 1
                    except Exception as exc:
                        failed += 1
                        self.call_from_thread(
                            self.append_log,
                            f"[{index}] 处理 {leaf.name} 失败: {exc}",
                            "ERROR",
                        )

                refreshed_schedule = self.client.get_course_schedule(
                    classroom_id=runtime.course.classroom_id,
                    course_sign=runtime.detail.course_sign,
                    university_id=runtime.detail.uv_id,
                    platform_id=runtime.detail.platform,
                )
                self.call_from_thread(self.on_course_schedule_refreshed, course_index, refreshed_schedule)
                self.call_from_thread(
                    self.set_progress_status,
                    format_task_status(
                        phase="执行完成",
                        course_name=runtime.detail.course_name,
                    ),
                )
                self.call_from_thread(
                    self.append_log,
                    (
                        f"执行完成: scope={scope_label}, processed={processed}, skipped={skipped}, "
                        f"failed={failed}, total={len(selected)}, pending={len(pending_selected)}"
                    ),
                )
            except Exception as exc:
                self.call_from_thread(self.set_progress_status, format_task_status(phase="执行失败"))
                self.call_from_thread(self.append_log, f"执行失败: {exc}", "ERROR")
            finally:
                self.call_from_thread(self.set_busy, False)
                self._watch_task_active = False
                self.call_from_thread(self.refresh_action_buttons)

