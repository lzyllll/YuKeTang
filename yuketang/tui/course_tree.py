from __future__ import annotations

from typing import Any

from textual.widgets import Button, Static, Tree

from .common import (
    CourseRuntime,
    ExerciseProblem,
    TreeRef,
    average_rate,
    count_exercise_leaves,
    format_score_pair,
    format_percent,
    format_summary_pairs,
    is_exercise_leaf_type,
    is_multiple_choice_problem,
    is_supported_objective_problem,
    iter_section_leaves,
    join_detail_sections,
    leaf_type_label,
    normalize_answer_list,
    render_exercise_detail,
    render_exercise_all_problem_detail,
    summarize_exercise,
    get_leaf_rate,
)

class WatchVideosCourseTreeMixin:
        def clear_course_tree(self) -> None:
            tree = self.query_one("#course_tree", Tree)
            tree.root.remove_children()
            tree.root.expand()

        def rebuild_course_tree(self) -> None:
            tree = self.query_one("#course_tree", Tree)
            tree.root.remove_children()
            for course_index, course in enumerate(self.courses):
                runtime = self.course_runtime.get(course_index)
                if runtime is None:
                    label = (
                        f"{course.name} | 教师: {course.teacher.name} | classroom_id={course.classroom_id}"
                    )
                    course_node = tree.root.add(
                        label,
                        data=TreeRef(kind="course", course_index=course_index),
                        expand=False,
                    )
                    course_node.add_leaf("展开后加载章节与完成度", data=TreeRef(kind="placeholder"))
                else:
                    course_node = tree.root.add(
                        "",
                        data=TreeRef(kind="course", course_index=course_index),
                        expand=False,
                    )
                    self.populate_course_node(course_node, course_index, runtime)
            tree.root.expand()

        def capture_expanded_state(
            self,
            course_node,
        ) -> tuple[set[int], set[tuple[int, int]]]:
            expanded_chapters: set[int] = set()
            expanded_sections: set[tuple[int, int]] = set()
            for chapter_node in course_node.children:
                data = getattr(chapter_node, "data", None)
                if not isinstance(data, TreeRef) or data.kind != "chapter":
                    continue
                if chapter_node.is_expanded and data.chapter_id is not None:
                    expanded_chapters.add(data.chapter_id)
                for section_node in chapter_node.children:
                    section_data = getattr(section_node, "data", None)
                    if not isinstance(section_data, TreeRef) or section_data.kind != "section":
                        continue
                    if (
                        section_node.is_expanded
                        and data.chapter_id is not None
                        and section_data.section_id is not None
                    ):
                        expanded_sections.add((data.chapter_id, section_data.section_id))
            return expanded_chapters, expanded_sections

        def populate_course_node(
            self,
            course_node,
            course_index: int,
            runtime: CourseRuntime,
        ) -> None:
            expanded_chapters, expanded_sections = self.capture_expanded_state(course_node)
            course_node.remove_children()
            course_node.set_label(
                (
                    f"[{format_percent(float(runtime.schedule.total_schedule or 0.0))}] "
                    f"{runtime.course.name} | 教师: {runtime.course.teacher.name} | "
                    f"视频数: {len(runtime.video_candidates)} | 习题数: {count_exercise_leaves(runtime.chapters)}"
                )
            )
            for chapter in runtime.chapters:
                chapter_rates = [
                    get_leaf_rate(runtime.schedule, leaf.id)
                    for section in chapter.section_leaf_list
                    for leaf in iter_section_leaves(section)
                ]
                chapter_rate = average_rate(chapter_rates)
                chapter_node = course_node.add(
                    f"[{format_percent(chapter_rate)}] {chapter.name}",
                    data=TreeRef(
                        kind="chapter",
                        course_index=course_index,
                        chapter_id=chapter.id,
                    ),
                    expand=chapter.id in expanded_chapters,
                )
                for section in chapter.section_leaf_list:
                    section_rates = [
                        get_leaf_rate(runtime.schedule, leaf.id) for leaf in iter_section_leaves(section)
                    ]
                    section_rate = average_rate(section_rates)
                    section_node = chapter_node.add(
                        f"[{format_percent(section_rate)}] {section.name}",
                        data=TreeRef(
                            kind="section",
                            course_index=course_index,
                            chapter_id=chapter.id,
                            section_id=section.id,
                        ),
                        expand=(chapter.id, section.id) in expanded_sections,
                    )
                    leaves = list(iter_section_leaves(section))
                    if not leaves:
                        section_node.add_leaf("暂无部分", data=TreeRef(kind="placeholder"))
                        continue
                    for leaf in leaves:
                        rate = get_leaf_rate(runtime.schedule, leaf.id)
                        status = []
                        if leaf.is_locked:
                            status.append("未开放")
                        if leaf.id in runtime.exercise_details:
                            summary = summarize_exercise(runtime.exercise_details[leaf.id])
                            status.append(f"已答{summary['answered']}/{summary['total']}")
                            status.append(
                                f"分数{format_score_pair(summary['earned_score'], summary['total_score'])}"
                            )
                        elif leaf.id in runtime.exercise_errors:
                            status.append("答题加载失败")
                        suffix = f" | {'/'.join(status)}" if status else ""
                        section_node.add_leaf(
                            (
                                f"[{format_percent(rate)}] {leaf.name} "
                                f"({leaf_type_label(leaf.leaf_type)}, leaf_id={leaf.id}{suffix})"
                            ),
                            data=TreeRef(
                                kind="leaf",
                                course_index=course_index,
                                chapter_id=chapter.id,
                                section_id=section.id,
                                leaf_id=leaf.id,
                            ),
                        )

        def find_course_node(self, course_index: int):
            tree = self.query_one("#course_tree", Tree)
            for node in tree.root.children:
                data = getattr(node, "data", None)
                if isinstance(data, TreeRef) and data.kind == "course" and data.course_index == course_index:
                    return node
            return None

        def current_tree_node(self):
            return self.query_one("#course_tree", Tree).cursor_node

        def get_selected_course_index(self, node=None) -> int | None:
            current = node or self.current_tree_node()
            while current is not None:
                data = getattr(current, "data", None)
                if isinstance(data, TreeRef) and data.course_index is not None:
                    return data.course_index
                current = getattr(current, "parent", None)
            return None

        def get_selected_tree_ref(self, node=None) -> TreeRef | None:
            current = node or self.current_tree_node()
            data = getattr(current, "data", None) if current is not None else None
            if isinstance(data, TreeRef):
                return data
            return None

        def find_tree_node_by_ref(self, target: TreeRef):
            tree = self.query_one("#course_tree", Tree)
            stack = [tree.root]
            while stack:
                node = stack.pop()
                data = getattr(node, "data", None)
                if isinstance(data, TreeRef) and data.same_target(target):
                    return node
                stack.extend(reversed(node.children))
            return None

        def restore_tree_selection(self, target: TreeRef | None) -> None:
            if target is None:
                return
            node = self.find_tree_node_by_ref(target)
            if node is None:
                return
            tree = self.query_one("#course_tree", Tree)
            tree.move_cursor(node)
            tree.select_node(node)
            tree.scroll_to_node(node)

        def get_watch_target_ref(self, node=None) -> TreeRef | None:
            current = node or self.current_tree_node()
            course_index = self.get_selected_course_index(current)
            if course_index is None:
                return None
            data = self.get_selected_tree_ref(current)
            if not isinstance(data, TreeRef) or data.course_index is None:
                return TreeRef(kind="course", course_index=course_index)
            return TreeRef(
                kind=data.kind,
                course_index=data.course_index,
                chapter_id=data.chapter_id,
                section_id=data.section_id,
                leaf_id=data.leaf_id,
            )

        def get_runtime(self, course_index: int) -> CourseRuntime | None:
            return self.course_runtime.get(course_index)

        def resolve_chapter(self, runtime: CourseRuntime, chapter_id: int):
            for chapter in runtime.chapters:
                if chapter.id == chapter_id:
                    return chapter
            return None

        def resolve_section(self, runtime: CourseRuntime, chapter_id: int, section_id: int):
            for chapter in runtime.chapters:
                if chapter.id != chapter_id:
                    continue
                for section in chapter.section_leaf_list:
                    if section.id == section_id:
                        return chapter, section
            return None, None

        def resolve_leaf(self, runtime: CourseRuntime, chapter_id: int, section_id: int, leaf_id: int):
            chapter, section = self.resolve_section(runtime, chapter_id, section_id)
            if chapter is None or section is None:
                return None, None, None
            for leaf in iter_section_leaves(section):
                if leaf.id == leaf_id:
                    return chapter, section, leaf
            return chapter, section, None

        def get_watch_selection(
            self,
            target: TreeRef,
            runtime: CourseRuntime,
        ) -> tuple[str, list[dict[str, Any]]] | None:
            if target.kind == "course":
                return f"课程《{runtime.detail.course_name}》", list(runtime.video_candidates)

            if target.kind == "chapter" and target.chapter_id is not None:
                chapter = self.resolve_chapter(runtime, target.chapter_id)
                if chapter is None:
                    return None
                items = [
                    item for item in runtime.video_candidates if item["chapter"].id == target.chapter_id
                ]
                return f"章节《{chapter.name}》", items

            if (
                target.kind == "section"
                and target.chapter_id is not None
                and target.section_id is not None
            ):
                chapter, section = self.resolve_section(runtime, target.chapter_id, target.section_id)
                if chapter is None or section is None:
                    return None
                items = [
                    item
                    for item in runtime.video_candidates
                    if item["chapter"].id == target.chapter_id
                    and item["section"].id == target.section_id
                ]
                return f"小节《{section.name}》", items

            if (
                target.kind == "leaf"
                and target.chapter_id is not None
                and target.section_id is not None
                and target.leaf_id is not None
            ):
                chapter, section, leaf = self.resolve_leaf(
                    runtime,
                    target.chapter_id,
                    target.section_id,
                    target.leaf_id,
                )
                if chapter is None or section is None or leaf is None:
                    return None
                items = [item for item in runtime.video_candidates if item["leaf"].id == target.leaf_id]
                return f"部分《{leaf.name}》", items

            return None

        def filter_watch_candidates(
            self,
            items: list[dict[str, Any]],
            *,
            target_rate: float,
            force: bool,
        ) -> tuple[list[dict[str, Any]], int]:
            if force:
                return list(items), 0
            pending = [
                item for item in items if float(item.get("schedule_rate") or 0.0) < target_rate
            ]
            return pending, max(0, len(items) - len(pending))

        def update_exercise_action_buttons(
            self,
            *,
            enabled: bool,
            can_submit: bool = False,
            detail_open: bool = False,
            submitting: bool = False,
        ) -> None:
            try:
                detail_button = self.query_one("#btn_ex_detail_toggle", Button)
            except Exception:
                return

            detail_button.display = enabled
            detail_button.disabled = not enabled
            detail_button.label = "查看答题详细"

        def is_exercise_detail_open(self, course_index: int | None, leaf_id: int | None) -> bool:
            if course_index is None or leaf_id is None:
                return False
            return self._exercise_detail_open_ref == (course_index, leaf_id)

        def toggle_exercise_detail_view(self) -> None:
            context = self.get_exercise_context()
            if context is None:
                self.append_log("请先选中一道作业/考试/测试题。", "WARN")
                return
            data, runtime, _chapter, _section, leaf, exercise_detail, _index, _problem = context
            if exercise_detail is None:
                self.append_log("题目详情尚未加载完成。", "WARN")
                return
            if not exercise_detail.problems:
                self.append_log("该习题暂无题目。", "WARN")
                return
            key = (data.course_index, leaf.id)
            self._exercise_detail_open_ref = key
            if leaf.id not in runtime.exercise_decrypted_leaf_ids:
                self.show_screen("exercise_view", focus=False)
                self.query_one("#exercise_problem_detail", Static).update("正在加载并解密题目，请稍候...")
                if key not in self.loading_exercise_leaf_keys:
                    self.loading_exercise_leaf_keys.add(key)
                    self.load_exercise_detail_worker(
                        data.course_index,
                        data.chapter_id,
                        data.section_id,
                        data.leaf_id,
                    )
                return
            self.update_selected_info()
            self.show_screen("exercise_view", focus=False)
            self.set_focus(self.query_one("#exercise_problem_scroll"))

        def close_exercise_detail_view(self) -> None:
            self._exercise_detail_open_ref = None
            self.show_screen("course_view", focus=False)
            self.update_selected_info()
            self.set_focus(self.query_one("#course_tree", Tree))

        def update_exercise_detail_page(
            self,
            exercise_detail,
            runtime: CourseRuntime,
            leaf_id: int,
            *,
            submitting: bool,
        ) -> None:
            self.query_one("#exercise_problem_detail", Static).update(
                render_exercise_all_problem_detail(
                    exercise_detail,
                    runtime.exercise_drafts.get(leaf_id, {}),
                )
            )

        def get_selected_leaf_context(self):
            current = self.current_tree_node()
            data = getattr(current, "data", None) if current is not None else None
            if not isinstance(data, TreeRef):
                return None
            if (
                data.kind != "leaf"
                or data.course_index is None
                or data.chapter_id is None
                or data.section_id is None
                or data.leaf_id is None
            ):
                return None
            runtime = self.get_runtime(data.course_index)
            if runtime is None:
                return None
            chapter, section, leaf = self.resolve_leaf(
                runtime,
                data.chapter_id,
                data.section_id,
                data.leaf_id,
            )
            if chapter is None or section is None or leaf is None:
                return None
            return data, runtime, chapter, section, leaf

        def get_exercise_context(self):
            context = self.get_selected_leaf_context()
            if context is None:
                return None
            data, runtime, chapter, section, leaf = context
            if not is_exercise_leaf_type(leaf.leaf_type):
                return None
            exercise_detail = runtime.exercise_details.get(leaf.id)
            if exercise_detail is None:
                return data, runtime, chapter, section, leaf, None, None, None
            if not exercise_detail.problems:
                return data, runtime, chapter, section, leaf, exercise_detail, None, None
            index = runtime.exercise_problem_indexes.get(leaf.id, 0)
            index = max(0, min(index, len(exercise_detail.problems) - 1))
            runtime.exercise_problem_indexes[leaf.id] = index
            problem = exercise_detail.problems[index]
            return data, runtime, chapter, section, leaf, exercise_detail, index, problem

        def get_problem_draft(self, runtime: CourseRuntime, leaf_id: int, problem: ExerciseProblem) -> list[str]:
            leaf_drafts = runtime.exercise_drafts.setdefault(leaf_id, {})
            if problem.problem_id not in leaf_drafts:
                leaf_drafts[problem.problem_id] = normalize_answer_list(problem.user.my_answer, problem)
            return leaf_drafts[problem.problem_id]

        def set_problem_draft(
            self,
            runtime: CourseRuntime,
            leaf_id: int,
            problem: ExerciseProblem,
            answers: list[str],
        ) -> None:
            leaf_drafts = runtime.exercise_drafts.setdefault(leaf_id, {})
            leaf_drafts[problem.problem_id] = normalize_answer_list(answers, problem)

        def change_exercise_problem(self, delta: int) -> None:
            context = self.get_exercise_context()
            if context is None:
                self.append_log("请先选中一道作业/考试/测试题。", "WARN")
                return
            data, runtime, _chapter, _section, leaf, exercise_detail, index, problem = context
            if exercise_detail is None or index is None or problem is None:
                self.append_log("题目详情尚未加载完成。", "WARN")
                return
            target = index + delta
            if target < 0 or target >= len(exercise_detail.problems):
                return
            runtime.exercise_problem_indexes[leaf.id] = target
            self.update_selected_info()

        def toggle_current_exercise_option(self, option_index: int) -> None:
            context = self.get_exercise_context()
            if context is None:
                return
            data, runtime, _chapter, _section, leaf, exercise_detail, index, problem = context
            if exercise_detail is None or problem is None:
                return
            if not self.is_exercise_detail_open(data.course_index, leaf.id):
                return
            if not is_supported_objective_problem(problem):
                self.append_log("当前题型暂不支持在 TUI 中作答。", "WARN")
                return
            if option_index < 0 or option_index >= len(problem.content.options):
                return
            option_key = problem.content.options[option_index].key
            current_answers = self.get_problem_draft(runtime, leaf.id, problem).copy()
            if is_multiple_choice_problem(problem):
                if option_key in current_answers:
                    current_answers.remove(option_key)
                else:
                    current_answers.append(option_key)
            else:
                current_answers = [option_key]
            self.set_problem_draft(runtime, leaf.id, problem, current_answers)
            self.update_selected_info()

        def submit_current_exercise_answer(self) -> None:
            context = self.get_exercise_context()
            if context is None:
                self.append_log("请先选中一道作业/考试/测试题。", "WARN")
                return
            data, runtime, _chapter, _section, leaf, exercise_detail, index, problem = context
            if exercise_detail is None or problem is None:
                self.append_log("题目详情尚未加载完成。", "WARN")
                return
            if not self.is_exercise_detail_open(data.course_index, leaf.id):
                self.append_log("请先点击“查看答题详细”，再提交题目。", "WARN")
                return
            if not is_supported_objective_problem(problem):
                self.append_log("当前题型暂不支持在 TUI 中提交。", "WARN")
                return
            answers = self.get_problem_draft(runtime, leaf.id, problem).copy()
            if not answers:
                self.append_log("请先选择答案再提交。", "WARN")
                return
            key = (data.course_index, leaf.id)
            if key in self.submitting_exercise_leaf_keys:
                self.append_log("该习题正在提交中，请稍候。", "WARN")
                return
            self.submitting_exercise_leaf_keys.add(key)
            self.update_selected_info()
            self.submit_exercise_answer_worker(
                data.course_index,
                data.chapter_id,
                data.section_id,
                data.leaf_id,
                problem.problem_id,
                answers,
            )

        def update_selected_info(self, node=None) -> None:
            current = node or self.current_tree_node()
            if current is None:
                self.update_exercise_action_buttons(enabled=False)
                self.update_detail_text("暂无选中项。")
                return

            data = getattr(current, "data", None)
            if not isinstance(data, TreeRef):
                self.update_exercise_action_buttons(enabled=False)
                self.update_detail_text("暂无选中项。")
                return

            if data.course_index is None or data.course_index >= len(self.courses):
                self.update_exercise_action_buttons(enabled=False)
                self.update_detail_text("暂无可用课程。")
                return

            course = self.courses[data.course_index]
            runtime = self.get_runtime(data.course_index)

            if data.kind == "course":
                self.update_exercise_action_buttons(enabled=False)
                self.update_detail_text(self.render_course_detail_text(course, runtime))
                return

            if runtime is None:
                self.update_exercise_action_buttons(enabled=False)
                self.update_detail_text(
                    join_detail_sections(
                        ("概览", format_summary_pairs([("课程", course.name), ("教师", course.teacher.name)])),
                        ("状态", ("该课程尚未加载。", "请先展开课程节点，再查看章节、小节和习题详情。")),
                    )
                )
                return

            if data.kind == "chapter" and data.chapter_id is not None:
                chapter = self.resolve_chapter(runtime, data.chapter_id)
                self.update_exercise_action_buttons(enabled=False)
                if chapter is None:
                    self.update_detail_text("未找到该章节。")
                else:
                    self.update_detail_text(self.render_chapter_detail_text(runtime, chapter))
                return

            if data.kind == "section" and data.chapter_id is not None and data.section_id is not None:
                chapter, section = self.resolve_section(runtime, data.chapter_id, data.section_id)
                if chapter is None or section is None:
                    self.update_exercise_action_buttons(enabled=False)
                    self.update_detail_text("未找到该小节。")
                    return
                self.update_exercise_action_buttons(enabled=False)
                self.update_detail_text(self.render_section_detail_text(runtime, chapter, section))
                return

            if (
                data.kind == "leaf"
                and data.chapter_id is not None
                and data.section_id is not None
                and data.leaf_id is not None
            ):
                chapter, section, leaf = self.resolve_leaf(
                    runtime,
                    data.chapter_id,
                    data.section_id,
                    data.leaf_id,
                )
                if chapter is None or section is None or leaf is None:
                    self.update_exercise_action_buttons(enabled=False)
                    self.update_detail_text("未找到该部分。")
                    return
                detail_parts = [self.render_leaf_header_text(runtime, chapter, section, leaf)]
                if is_exercise_leaf_type(leaf.leaf_type):
                    exercise_detail = runtime.exercise_details.get(leaf.id)
                    exercise_error = runtime.exercise_errors.get(leaf.id)
                    submitting = (data.course_index, leaf.id) in self.submitting_exercise_leaf_keys
                    if exercise_detail is not None:
                        if exercise_detail.problems:
                            detail_open = self.is_exercise_detail_open(data.course_index, leaf.id)
                            problem_index = runtime.exercise_problem_indexes.get(leaf.id, 0)
                            problem_index = max(0, min(problem_index, len(exercise_detail.problems) - 1))
                            runtime.exercise_problem_indexes[leaf.id] = problem_index
                            problem = exercise_detail.problems[problem_index]
                            draft = self.get_problem_draft(runtime, leaf.id, problem)
                            detail_parts.append(
                                "答题概况\n"
                                + render_exercise_detail(exercise_detail, include_problems=False)
                            )
                            if detail_open:
                                self.update_exercise_detail_page(
                                    exercise_detail,
                                    runtime,
                                    leaf.id,
                                    submitting=submitting,
                                )
                            self.update_exercise_action_buttons(
                                enabled=True,
                                detail_open=detail_open,
                                can_submit=is_supported_objective_problem(problem) and bool(draft),
                                submitting=submitting,
                            )
                        else:
                            detail_parts.append(
                                "答题概况\n"
                                + render_exercise_detail(exercise_detail, include_problems=False)
                            )
                            self.update_exercise_action_buttons(enabled=False)
                    elif exercise_error:
                        detail_parts.append("答题状态\n" + f"加载失败: {exercise_error}")
                        self.update_exercise_action_buttons(enabled=False)
                    else:
                        detail_parts.append("答题状态\n加载中...")
                        self.update_exercise_action_buttons(enabled=False)
                        key = (data.course_index, data.leaf_id)
                        if key not in self.loading_exercise_leaf_keys:
                            self.loading_exercise_leaf_keys.add(key)
                            self.load_exercise_detail_worker(
                                data.course_index,
                                data.chapter_id,
                                data.section_id,
                                data.leaf_id,
                            )
                else:
                    self.update_exercise_action_buttons(enabled=False)
                self.update_detail_text("\n\n".join(detail_parts))
                return

            self.update_exercise_action_buttons(enabled=False)
            self.update_detail_text("暂无选中项。")

