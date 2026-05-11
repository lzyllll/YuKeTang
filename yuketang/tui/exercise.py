from __future__ import annotations

import time
from typing import Any

from textual import work
from textual.widgets import Button
from yuketang.models import ExerciseListData, ExerciseProblem, ExerciseSubmitPayload
from yuketang.utils.decoder import OCRFontDecoder, BitmapFontDecoder, HAS_DDDDOCR
from yuketang.utils.solver import LLMDictSolver

# 全局解码器实例：根据是否带有 ddddocr 自动选择
if HAS_DDDDOCR:
    EXAM_FONT_DECODER = OCRFontDecoder()
else:
    EXAM_FONT_DECODER = BitmapFontDecoder()

from .common import (
    CourseRuntime,
    answer_to_text,
    build_problem_log_text,
    format_submit_score_result,
    format_task_status,
    html_to_text,
    infer_submit_score,
    is_exercise_leaf_type,
    is_supported_objective_problem,
    iter_exercise_leaves,
    normalize_answer_list,
    parse_optional_float,
    problem_max_score,
    score_gain,
)

class WatchVideosExerciseMixin:
        def decrypt_exercise_detail(
            self,
            runtime: CourseRuntime,
            exercise_detail: ExerciseListData,
        ) -> ExerciseListData:
            font_url = exercise_detail.font
            if not font_url:
                return exercise_detail

            cached_mapping = runtime.exercise_font_mappings.setdefault(font_url, {})
            used_chars = set()
            for problem in exercise_detail.problems:
                used_chars.update(html_to_text(problem.content.body))
                for option in problem.content.options:
                    used_chars.update(html_to_text(option.value))

            missing_chars = {char for char in used_chars if char not in cached_mapping}
            if missing_chars:
                self.call_from_thread(
                    self.append_log,
                    f"解析 {len(missing_chars)} 个习题混淆字符，完成后显示明文题干和选项...",
                )
                cached_mapping.update(
                    EXAM_FONT_DECODER.build_font_mapping(font_url, chars_to_map=missing_chars)
                )

            for problem in exercise_detail.problems:
                problem.content.body = "".join(
                    cached_mapping.get(char, char) for char in problem.content.body
                )
                for option in problem.content.options:
                    option.value = "".join(
                        cached_mapping.get(char, char) for char in option.value
                    )
            return exercise_detail

        def find_exercise_problem(
            self,
            exercise_detail: ExerciseListData | None,
            problem_id: int,
        ) -> ExerciseProblem | None:
            if exercise_detail is None:
                return None
            for problem in exercise_detail.problems:
                if problem.problem_id == problem_id:
                    return problem
            return None

        def fetch_latest_exercise_detail(
            self,
            runtime: CourseRuntime,
            leaf_id: int,
            leaf_info: dict[str, Any],
        ) -> ExerciseListData | None:
            if self.client is None:
                return None
            exercise_id = int(leaf_info.get("content_info", {}).get("leaf_type_id") or 0)
            sku_id = int(leaf_info.get("sku_id") or 0)
            if exercise_id <= 0 or sku_id <= 0:
                return None
            exercise_detail = self.client.get_exercise_list(
                classroom_id=runtime.course.classroom_id,
                leaf_id=leaf_id,
                sku_id=sku_id,
                exercise_id=exercise_id,
                university_id=runtime.detail.uv_id,
                platform_id=runtime.detail.platform,
            )
            exercise_detail = self.decrypt_exercise_detail(runtime, exercise_detail)
            runtime.exercise_decrypted_leaf_ids.add(leaf_id)
            return exercise_detail

        def handle_auto_exercise_course(self) -> None:
            if self._watch_task_active or self.query_one("#btn_auto_exercise", Button).disabled:
                self.append_log("有任务正在执行中，请稍候再操作。", "WARN")
                return

            if self.client is None:
                self.append_log("请先登录。", "ERROR")
                return

            self.show_screen("course_view", focus=False)

            target = self.get_watch_target_ref()
            if target is None or target.course_index is None:
                self.append_log("请先在课程树中选中课程、章节或习题节点。", "ERROR")
                return

            course_index = target.course_index
            if course_index not in self.course_runtime:
                self.append_log("请先双击课程节点加载章节内容后，再使用自动答题。", "WARN")
                return

            runtime = self.course_runtime[course_index]
            
            items = []
            scope_label = "未知"
            if target.kind == "course":
                scope_label = f"课程《{runtime.detail.course_name}》"
                items = list(iter_exercise_leaves(runtime.chapters))
            elif target.kind == "chapter" and target.chapter_id is not None:
                chapter = self.resolve_chapter(runtime, target.chapter_id)
                if chapter:
                    scope_label = f"章节《{chapter.name}》"
                    for chap, sec, leaf in iter_exercise_leaves(runtime.chapters):
                        if chap.id == target.chapter_id:
                            items.append((chap, sec, leaf))
            elif target.kind == "section" and target.chapter_id is not None and target.section_id is not None:
                chap, sec = self.resolve_section(runtime, target.chapter_id, target.section_id)
                if chap and sec:
                    scope_label = f"小节《{sec.name}》"
                    for chapter_item, section_item, leaf_item in iter_exercise_leaves(runtime.chapters):
                        if chapter_item.id == target.chapter_id and section_item.id == target.section_id:
                            items.append((chapter_item, section_item, leaf_item))
            elif target.kind == "leaf" and target.leaf_id is not None:
                for chapter_item, section_item, leaf_item in iter_exercise_leaves(runtime.chapters):
                    if leaf_item.id == target.leaf_id:
                        scope_label = f"习题《{leaf_item.name}》"
                        items.append((chapter_item, section_item, leaf_item))

            if not items:
                self.append_log(f"{scope_label} 下未找到习题。", "WARN")
                return
            
            api_key = self.config.get("llm_api_key", "").strip()
            if not api_key:
                self.append_log("缺少 AI API Key。请在配置页填入 API Key 回车保存后再试。", "ERROR")
                return

            self._watch_task_active = True
            self.refresh_action_buttons()
            self.append_log(f"启动自动答题: 范围 {scope_label}，共 {len(items)} 个节点。")
            self.run_auto_exercise_worker(course_index, items)

        @work(thread=True)
        def run_auto_exercise_worker(self, course_index: int, items: list) -> None:
            self.call_from_thread(self.set_busy, True)
            try:
                solver = LLMDictSolver(
                    api_key=self.config.get("llm_api_key", "").strip(),
                    base_url=self.config.get("llm_base_url", "https://api.openai.com/v1").strip(),
                    model=self.config.get("llm_model", "gpt-3.5-turbo").strip(),
                )
                runtime = self.course_runtime[course_index]
                detail = runtime.detail
                font_mapping_cache = {}
                total_gained_score = 0.0

                for idx, (chapter, section, leaf) in enumerate(items, start=1):
                    if not self._watch_task_active:
                        self.append_log("自动答题已手动终止。")
                        break

                    self.call_from_thread(self.set_progress_status, format_task_status(
                        phase="查询习题详情",
                        course_name=detail.course_name,
                        chapter_name=chapter.name,
                        section_name=section.name,
                        leaf_name=leaf.name
                    ))

                    if leaf.id not in runtime.exercise_details:
                        try:
                            leaf_info = self.client.get_leaf_info(
                                classroom_id=runtime.course.classroom_id,
                                leaf_id=leaf.id,
                                university_id=detail.uv_id,
                                platform_id=detail.platform,
                            )
                            runtime.exercise_leaf_infos[leaf.id] = leaf_info
                            exercise_id = int(leaf_info.get("content_info", {}).get("leaf_type_id") or 0)
                            sku_id = int(leaf_info.get("sku_id") or 0)
                            
                            if exercise_id > 0 and sku_id > 0:
                                ex_detail = self.client.get_exercise_list(
                                    classroom_id=runtime.course.classroom_id,
                                    leaf_id=leaf.id,
                                    sku_id=sku_id,
                                    exercise_id=exercise_id,
                                    university_id=detail.uv_id,
                                    platform_id=detail.platform,
                                )
                                runtime.exercise_details[leaf.id] = ex_detail
                        except Exception as exc:
                            runtime.exercise_errors[leaf.id] = str(exc)

                    ex_detail = runtime.exercise_details.get(leaf.id)
                    if not ex_detail:
                        self.append_log(f"无法获取习题详情，跳过 {leaf.name}", "WARN")
                        continue

                    problems_to_solve = []
                    for prob in ex_detail.problems:
                        if getattr(prob.user, 'is_right', None) is True:
                            continue
                        attempt_limit = getattr(prob.user, 'count', 0) or 0
                        current_attempts = getattr(prob.user, 'my_count', 0) or 0
                        if attempt_limit > 0 and current_attempts >= attempt_limit:
                            continue
                        if not is_supported_objective_problem(prob):
                            continue
                        problems_to_solve.append(prob)

                    if not problems_to_solve:
                        self.append_log(f"习题集 [{leaf.name}] 已全对或无剩余答题次数，跳过。")
                        continue

                    font_url = ex_detail.font
                    if font_url and font_url not in font_mapping_cache:
                        font_mapping_cache[font_url] = {}
                    cached_mapping = font_mapping_cache.get(font_url, {})

                    used_chars = set()
                    for prob in problems_to_solve:
                        used_chars.update(html_to_text(prob.content.body))
                        if getattr(prob.content, 'options', None):
                            for opt in prob.content.options:
                                used_chars.update(html_to_text(opt.value))
                    
                    missing_chars = {c for c in used_chars if c not in cached_mapping}
                    if missing_chars and font_url:
                        self.append_log(f"解析 {len(missing_chars)} 个混淆字符 (这可能需要长达几十秒)...")
                        try:
                            new_mapping = EXAM_FONT_DECODER.build_font_mapping(font_url, chars_to_map=missing_chars)
                            cached_mapping.update(new_mapping)
                        except Exception as e:
                            self.append_log(f"解析混淆字体失败: {e}", "ERROR")
                    
                    def decrypt(t):
                        return "".join(cached_mapping.get(c, c) for c in t) if t else ""

                    for prob_idx, prob in enumerate(problems_to_solve, start=1):
                        if not self._watch_task_active:
                            break

                        self.call_from_thread(self.set_progress_status, format_task_status(
                            phase=f"AI解题 ({prob_idx}/{len(problems_to_solve)})",
                            course_name=detail.course_name,
                            chapter_name=chapter.name,
                            section_name=section.name,
                            leaf_name=leaf.name
                        ))

                        problem_type = prob.content.type_text or prob.content.type or ""
                        decrypted_body_text = decrypt(html_to_text(prob.content.body))
                        decrypted_options = []
                        if getattr(prob.content, 'options', None):
                            from copy import copy
                            for opt in prob.content.options:
                                dec_opt = copy(opt)
                                dec_opt.value = decrypt(html_to_text(opt.value))
                                decrypted_options.append(dec_opt)
                        
                        answer = solver.get_answer(decrypted_body_text, decrypted_options, problem_type, self.logger)
                        valid_answers = [a for a in answer if str(a).strip()]
                        problem_log_text = build_problem_log_text(
                            leaf_name=leaf.name,
                            problem_index=prob.index,
                            problem_text=decrypted_body_text,
                            options=decrypted_options,
                            answers=valid_answers if valid_answers else None,
                        )

                        if not valid_answers or valid_answers == []:
                            self.append_log(f"{problem_log_text}\n结果: 未能解析出答案，跳过", "WARN")
                            continue

                        payload = ExerciseSubmitPayload(
                            classroom_id=runtime.course.classroom_id,
                            problem_id=prob.problem_id,
                            answer=valid_answers
                        )
                        
                        l_info = runtime.exercise_leaf_infos.get(leaf.id, {})
                        sku_id = int(l_info.get("sku_id") or 0)
                        
                        self.append_log(f"{problem_log_text}\n结果: 准备提交")
                        try:
                            user_update = self.client.submit_exercise_problem(
                                classroom_id=runtime.course.classroom_id,
                                leaf_id=leaf.id,
                                sku_id=sku_id,
                                university_id=detail.uv_id,
                                platform_id=detail.platform,
                                payload=payload
                            )
                            user_update_data = user_update.model_dump(exclude_none=True)
                            before_score = parse_optional_float(prob.user.my_score)
                            after_score = infer_submit_score(prob, user_update_data)
                            refreshed_exercise_detail = None
                            if after_score is None:
                                try:
                                    refreshed_exercise_detail = self.fetch_latest_exercise_detail(
                                        runtime,
                                        leaf.id,
                                        l_info,
                                    )
                                except Exception as refresh_exc:
                                    self.append_log(f"刷新习题分数失败: {leaf.name} | {refresh_exc}", "WARN")
                                refreshed_problem = self.find_exercise_problem(
                                    refreshed_exercise_detail,
                                    prob.problem_id,
                                )
                                if refreshed_problem is not None:
                                    after_score = parse_optional_float(refreshed_problem.user.my_score)
                            gained_score = score_gain(before_score, after_score)
                            if gained_score is not None:
                                total_gained_score += gained_score
                            self.call_from_thread(
                                self.on_exercise_answer_submitted,
                                course_index,
                                leaf.id,
                                prob.problem_id,
                                user_update_data,
                                problem_log_text,
                                refreshed_exercise_detail,
                            )
                        except Exception as e:
                            self.append_log(f"{problem_log_text}\n结果: 提交失败 | {e}", "ERROR")

                        time.sleep(1)

            except Exception as e:
                self.append_log(f"自动答题任务异常: {e}", "ERROR")
            finally:
                self._watch_task_active = False
                self.call_from_thread(self.refresh_action_buttons)
                self.call_from_thread(self.set_busy, False)
                if "total_gained_score" in locals():
                    self.append_log(f"自动答题任务结束。本次累计分数变化: {total_gained_score:+.2f}")
                else:
                    self.append_log("自动答题任务结束。")

        @work(thread=True)
        def load_exercise_detail_worker(
            self,
            course_index: int,
            chapter_id: int,
            section_id: int,
            leaf_id: int,
        ) -> None:
            key = (course_index, leaf_id)
            try:
                if self.client is None:
                    raise RuntimeError("请先登录。")
                runtime = self.course_runtime.get(course_index)
                if runtime is None:
                    raise RuntimeError("课程尚未加载。")
                chapter, section, leaf = self.resolve_leaf(runtime, chapter_id, section_id, leaf_id)
                if chapter is None or section is None or leaf is None:
                    raise RuntimeError("未找到习题部分。")
                if not is_exercise_leaf_type(leaf.leaf_type):
                    return

                leaf_info = self.client.get_leaf_info(
                    classroom_id=runtime.course.classroom_id,
                    leaf_id=leaf.id,
                    university_id=runtime.detail.uv_id,
                    platform_id=runtime.detail.platform,
                )
                exercise_id = int(leaf_info.get("content_info", {}).get("leaf_type_id") or 0)
                sku_id = int(leaf_info.get("sku_id") or 0)
                if exercise_id <= 0:
                    raise RuntimeError("未拿到习题 ID。")
                if sku_id <= 0:
                    raise RuntimeError("未拿到 sku_id。")
                runtime.exercise_leaf_infos[leaf.id] = leaf_info

                exercise_detail = self.client.get_exercise_list(
                    classroom_id=runtime.course.classroom_id,
                    leaf_id=leaf.id,
                    sku_id=sku_id,
                    exercise_id=exercise_id,
                    university_id=runtime.detail.uv_id,
                    platform_id=runtime.detail.platform,
                )
                exercise_detail = self.decrypt_exercise_detail(runtime, exercise_detail)
                runtime.exercise_decrypted_leaf_ids.add(leaf.id)
                self.call_from_thread(
                    self.on_exercise_detail_loaded,
                    course_index,
                    leaf_id,
                    exercise_detail,
                )
            except Exception as exc:
                self.call_from_thread(
                    self.on_exercise_detail_load_failed,
                    course_index,
                    leaf_id,
                    str(exc),
                )
            finally:
                self.loading_exercise_leaf_keys.discard(key)

        def on_exercise_detail_loaded(
            self,
            course_index: int,
            leaf_id: int,
            exercise_detail: ExerciseListData,
        ) -> None:
            selected_ref = self.get_selected_tree_ref()
            runtime = self.course_runtime.get(course_index)
            if runtime is None:
                return
            runtime.exercise_details[leaf_id] = exercise_detail
            runtime.exercise_errors.pop(leaf_id, None)
            if exercise_detail.problems and leaf_id not in runtime.exercise_problem_indexes:
                runtime.exercise_problem_indexes[leaf_id] = 0
            course_node = self.find_course_node(course_index)
            if course_node is not None:
                self.populate_course_node(course_node, course_index, runtime)
            self.restore_tree_selection(selected_ref)
            self.update_selected_info()

        def on_exercise_detail_load_failed(
            self,
            course_index: int,
            leaf_id: int,
            message: str,
        ) -> None:
            selected_ref = self.get_selected_tree_ref()
            runtime = self.course_runtime.get(course_index)
            if runtime is None:
                return
            runtime.exercise_errors[leaf_id] = message
            self.append_log(f"加载习题详情失败: leaf_id={leaf_id} | {message}", "WARN")
            course_node = self.find_course_node(course_index)
            if course_node is not None:
                self.populate_course_node(course_node, course_index, runtime)
            self.restore_tree_selection(selected_ref)
            self.update_selected_info()

        @work(thread=True)
        def submit_exercise_answer_worker(
            self,
            course_index: int,
            chapter_id: int,
            section_id: int,
            leaf_id: int,
            problem_id: int,
            answers: list[str],
        ) -> None:
            key = (course_index, leaf_id)
            try:
                if self.client is None:
                    raise RuntimeError("请先登录。")
                runtime = self.course_runtime.get(course_index)
                if runtime is None:
                    raise RuntimeError("课程尚未加载。")
                _chapter, _section, leaf = self.resolve_leaf(runtime, chapter_id, section_id, leaf_id)
                if leaf is None:
                    raise RuntimeError("未找到习题部分。")
                leaf_info = runtime.exercise_leaf_infos.get(leaf_id)
                if not leaf_info:
                    raise RuntimeError("习题元数据未加载。")
                sku_id = int(leaf_info.get("sku_id") or 0)
                if sku_id <= 0:
                    raise RuntimeError("未拿到 sku_id。")

                payload = ExerciseSubmitPayload(
                    classroom_id=runtime.course.classroom_id,
                    problem_id=problem_id,
                    answer=answers,
                )
                user_update = self.client.submit_exercise_problem(
                    classroom_id=runtime.course.classroom_id,
                    leaf_id=leaf_id,
                    sku_id=sku_id,
                    university_id=runtime.detail.uv_id,
                    platform_id=runtime.detail.platform,
                    payload=payload,
                )
                user_update_data = user_update.model_dump(exclude_none=True)
                refreshed_exercise_detail = None
                problem = self.find_exercise_problem(runtime.exercise_details.get(leaf_id), problem_id)
                if problem is not None and infer_submit_score(problem, user_update_data) is None:
                    try:
                        refreshed_exercise_detail = self.fetch_latest_exercise_detail(
                            runtime,
                            leaf_id,
                            leaf_info,
                        )
                    except Exception as refresh_exc:
                        self.call_from_thread(
                            self.append_log,
                            f"刷新习题分数失败: leaf_id={leaf_id} | {refresh_exc}",
                            "WARN",
                        )
                self.call_from_thread(
                    self.on_exercise_answer_submitted,
                    course_index,
                    leaf_id,
                    problem_id,
                    user_update_data,
                    None,
                    refreshed_exercise_detail,
                )
            except Exception as exc:
                self.call_from_thread(
                    self.on_exercise_answer_submit_failed,
                    course_index,
                    leaf_id,
                    problem_id,
                    str(exc),
                )
            finally:
                self.submitting_exercise_leaf_keys.discard(key)
                self.call_from_thread(self.update_selected_info)

        def on_exercise_answer_submitted(
            self,
            course_index: int,
            leaf_id: int,
            problem_id: int,
            user_update: dict[str, Any],
            problem_log_text: str | None = None,
            refreshed_exercise_detail: ExerciseListData | None = None,
        ) -> None:
            selected_ref = self.get_selected_tree_ref()
            runtime = self.course_runtime.get(course_index)
            if runtime is None:
                return
            exercise_detail = runtime.exercise_details.get(leaf_id)
            if exercise_detail is None:
                return
            old_problem = self.find_exercise_problem(exercise_detail, problem_id)
            before_score = parse_optional_float(old_problem.user.my_score) if old_problem is not None else None
            if refreshed_exercise_detail is not None:
                runtime.exercise_details[leaf_id] = refreshed_exercise_detail
                exercise_detail = refreshed_exercise_detail
            submitted_problem: ExerciseProblem | None = None
            for problem in exercise_detail.problems:
                if problem.problem_id != problem_id:
                    continue
                submitted_problem = problem
                max_score = problem_max_score(problem)
                merged_user = {
                    **problem.user.model_dump(),
                    **user_update,
                }
                if merged_user.get("is_correct") is not None and merged_user.get("is_right") is None:
                    merged_user["is_right"] = bool(merged_user["is_correct"])
                if merged_user.get("my_score") in (None, ""):
                    inferred_score = infer_submit_score(problem, merged_user)
                    if inferred_score is not None:
                        merged_user["my_score"] = inferred_score
                problem.user = type(problem.user).model_validate(merged_user)
                problem.user.my_answer = normalize_answer_list(problem.user.my_answer, problem)
                runtime.exercise_drafts.setdefault(leaf_id, {})[problem.problem_id] = normalize_answer_list(
                    problem.user.my_answer,
                    problem,
                )
                after_score = parse_optional_float(problem.user.my_score)
                is_right = problem.user.is_right
                break
            if submitted_problem is not None:
                result_text = format_submit_score_result(
                    before_score=before_score,
                    after_score=after_score,
                    max_score=max_score,
                    is_right=is_right,
                )
                self.append_log(
                    (
                        problem_log_text
                        or build_problem_log_text(
                            leaf_name=f"leaf_id={leaf_id}",
                            problem_index=submitted_problem.index,
                            problem_text=submitted_problem.content.body,
                            options=submitted_problem.content.options,
                            answers=(
                                submitted_problem.user.my_answer
                                or user_update.get("my_answer")
                                or user_update.get("answer")
                            ),
                        )
                    )
                    + f"\n{result_text}"
                )
            else:
                self.append_log(
                    f"习题提交成功: leaf_id={leaf_id} problem_id={problem_id} "
                    f"answer={answer_to_text(user_update.get('my_answer') or user_update.get('answer'))}"
                )
            course_node = self.find_course_node(course_index)
            if course_node is not None:
                self.populate_course_node(course_node, course_index, runtime)
            self.restore_tree_selection(selected_ref)
            self.update_selected_info()

        def on_exercise_answer_submit_failed(
            self,
            course_index: int,
            leaf_id: int,
            problem_id: int,
            message: str,
        ) -> None:
            runtime = self.course_runtime.get(course_index)
            exercise_detail = runtime.exercise_details.get(leaf_id) if runtime is not None else None
            failed_problem = None
            if exercise_detail is not None:
                for problem in exercise_detail.problems:
                    if problem.problem_id == problem_id:
                        failed_problem = problem
                        break
            if failed_problem is not None:
                self.append_log(
                    build_problem_log_text(
                        leaf_name=f"leaf_id={leaf_id}",
                        problem_index=failed_problem.index,
                        problem_text=failed_problem.content.body,
                        options=failed_problem.content.options,
                    )
                    + f"\n结果: 提交失败 | {message}",
                    "ERROR",
                )
            else:
                self.append_log(
                    f"习题提交失败: leaf_id={leaf_id} problem_id={problem_id} | {message}",
                    "ERROR",
                )

