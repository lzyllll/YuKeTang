import os
import re
import json
import logging
import argparse
from pathlib import Path
from typing import Any, Optional

from openai import OpenAI

from yuketang.tui.common import load_client, load_config_file, iter_exercise_leaves, html_to_text, default_config
from yuketang.models import ExerciseSubmitPayload
from yuketang.utils.decoder import build_font_mapping_with_ocr

logger = logging.getLogger(__name__)

class LLMDictSolver:
    """使用大语言模型（如 OpenAI 兼容接口）来解答各种题型的解析器"""
    
    def __init__(self, api_key: str, base_url: str, model: str, timeout: float = 30.0):
        # max_retries=1 是为了避免在请求过程中遇到网络问题时无限重试，导致程序长时间挂起
        self.client = OpenAI(api_key=api_key, base_url=base_url, max_retries=1)
        self.model = model
        self.timeout = timeout
        
    def parse_answer(self, answer_text: str, problem_type: str) -> list[str]:
        """解析大模型的返回文本为标准答案列表"""
        import ast
        try:
            if "[" in answer_text and "]" in answer_text:
                arr_str = answer_text[answer_text.find("["):answer_text.rfind("]")+1]
                return ast.literal_eval(arr_str)
        except:
            pass
        
        # 回退方案：提取 A-F 大写字母
        if problem_type in {"SingleChoice", "MultipleChoice"} or problem_type in {1, 2, 3, 6}:
            letters = re.findall(r'[A-F]', answer_text)
            return list(dict.fromkeys(letters))
        
        return [answer_text.strip()]

    def get_answer(self, decrypted_body: str, decrypted_options: list, problem_type: str) -> list[str]:
        """拼接 Prompt 并向大模型请求答案"""
        prompt = f"你是一个帮助解答选择题/填空题的助手。题目内容如下：\n\n题干：\n{decrypted_body}\n\n"
        log_msg = f"\n=== 题目准备提交给AI ===\n题干：\n{decrypted_body}\n"
        
        if decrypted_options:
            prompt += "选项：\n"
            log_msg += "选项：\n"
            for opt in decrypted_options:
                prompt += f"{opt.key}. {opt.value}\n"
                log_msg += f"{opt.key}. {opt.value}\n"
                
        logger.info(log_msg.strip())
                
        prompt += "\n请直接给出答案，格式为严格的 JSON 字符串数组，例如：['A'] 或者 ['A', 'B']。如果你非常不确定答案或者无法解答，请严格返回空数组 []。不要有任何额外的解释。"
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a helpful assistant that answers questions clearly and strictly follows formatting rules."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.0,
                timeout=self.timeout
            )
            
            answer_text = response.choices[0].message.content.strip()
            return self.parse_answer(answer_text, problem_type)
        except Exception as e:
            logger.error(f"请求 AI 时发生异常或超时: {e}")
            return []


class AutoExerciseRunner:
    """自动答题执行器，负责课程遍历、习题获取、字体解密和提交管理"""
    
    def __init__(self, yuketang_client: Any, config: dict, solver: LLMDictSolver, max_problems: Optional[int] = None):
        self.client = yuketang_client
        self.config = config
        self.solver = solver
        self.max_problems = max_problems
        self.problems_answered = 0
        self.font_mapping_cache: dict[str, dict[str, str]] = {}
        
    def run(self, target_course_id: Optional[int] = None) -> None:
        courses = self.client.get_courses(identity=self.config["identity"])
        if not courses:
            logger.warning("未找到任何课程")
            return

        if not target_course_id:
            print("\n找到以下课程：")
            for c in courses:
                print(f"[{c.classroom_id}] {c.name} (教师: {c.teacher.name})")
            print("-" * 40)
            try:
                choice = input("请输入要答题的课程 ID (直接回车跳过/退出): ").strip()
                if not choice:
                    logger.info("未输入课程 ID，退出。")
                    return
                target_course_id = int(choice)
            except ValueError:
                logger.error("无效的课程 ID，请重新运行并输入正确的数字。")
                return

        for course in courses:
            if target_course_id and course.classroom_id != target_course_id:
                continue
            if self._check_limit():
                break
            self._process_course(course)
            
    def _check_limit(self) -> bool:
        """检查是否到达了最大答题数限制"""
        if self.max_problems is not None and self.problems_answered >= self.max_problems:
            logger.info("达到最大答题数量限制，准备退出。")
            return True
        return False

    def _process_course(self, course: Any) -> None:
        """处理单门课程的所有章节"""
        logger.info(f"开始检查课程: {course.name} (classroom_id: {course.classroom_id})")
        detail = self.client.get_classroom_detail(
            classroom_id=course.classroom_id,
            role=course.role,
            university_id=course.course.university_id,
        )
        if not detail:
            logger.warning(f"获取课程详情失败: {course.name}")
            return
            
        chapters = self.client.get_course_chapters(
            classroom_id=course.classroom_id,
            course_sign=detail.course_sign,
            university_id=detail.uv_id,
            platform_id=detail.platform,
        )
        
        for chapter, section, leaf in iter_exercise_leaves(chapters):
            if self._check_limit():
                break
            self._process_leaf(course, detail, leaf)
            
    def _process_leaf(self, course: Any, detail: Any, leaf: Any) -> None:
        """处理单个习题集节点 (Leaf)"""
        try:
            leaf_info = self.client.get_leaf_info(
                classroom_id=course.classroom_id,
                leaf_id=leaf.id,
                university_id=detail.uv_id,
                platform_id=detail.platform,
            )
            
            exercise_id = int(leaf_info.get("content_info", {}).get("leaf_type_id") or 0)
            sku_id = int(leaf_info.get("sku_id") or 0)
            
            if exercise_id <= 0 or sku_id <= 0:
                return
                
            try:
                exercise_detail = self.client.get_exercise_list(
                    classroom_id=course.classroom_id,
                    leaf_id=leaf.id,
                    sku_id=sku_id,
                    exercise_id=exercise_id,
                    university_id=detail.uv_id,
                    platform_id=detail.platform,
                )
            except Exception as e:
                logger.error(f"获取习题列表失败 ({leaf.name}): {e}")
                return
                
            self._solve_exercise(course, detail, leaf, sku_id, exercise_detail)
        except Exception as e:
            logger.error(f"处理 {leaf.name} 失败: {e}")

    def _solve_exercise(self, course: Any, detail: Any, leaf: Any, sku_id: int, exercise_detail: Any) -> None:
        """执行该习题集下的所有题目"""
        
        # 0. 提前过滤：只筛选出真正需要解答的题目
        # 这样如果一个习题集都已经做完了，就不会去下载它的字体和浪费时间做 OCR 分析了
        problems_to_solve = []
        for obj in exercise_detail.problems:
            if self._check_limit():
                break
            # 判断是否已经回答正确
            if getattr(obj.user, 'is_right', None) is True:
                continue
            # 如果没有剩余次数，跳过
            attempt_limit = getattr(obj.user, 'count', 0) or 0
            current_attempts = getattr(obj.user, 'my_count', 0) or 0
            if attempt_limit > 0 and current_attempts >= attempt_limit:
                continue
                
            problems_to_solve.append(obj)
            
        if not problems_to_solve:
            logger.info(f"习题集 [{leaf.name}] 已全对或无剩余答题次数，直接跳过。")
            return

        font_url = exercise_detail.font
        if font_url not in self.font_mapping_cache:
            self.font_mapping_cache[font_url] = {}
            
        cached_mapping = self.font_mapping_cache[font_url]
        
        # 1. 收集并在必要时使用 OCR 解密由于字体混淆导致的乱码（仅针对还需要解答的题目）
        used_chars = set()
        for obj in problems_to_solve:
            used_chars.update(html_to_text(obj.content.body))
            if getattr(obj.content, 'options', None):
                for opt in obj.content.options:
                    used_chars.update(html_to_text(opt.value))
                    
        missing_chars = {c for c in used_chars if c not in cached_mapping}
        if missing_chars:
            logger.info(f"发现 {len(missing_chars)} 个未映射的混淆字符，正在从 {font_url} 下载字体并进行 OCR 分析...")
            new_mapping = build_font_mapping_with_ocr(font_url, chars_to_map=missing_chars)
            cached_mapping.update(new_mapping)
            
        def decrypt(t):
            return "".join(cached_mapping.get(c, c) for c in t) if t else ""

        # 2. 遍历解题和提交
        for obj in problems_to_solve:
            if self._check_limit():
                break
                
            problem_type = obj.content.type_text or obj.content.type or ""
            
            # 准备题干和选项的解密明文
            decrypted_body_text = decrypt(html_to_text(obj.content.body))
            decrypted_options = []
            if getattr(obj.content, 'options', None):
                from copy import copy
                for opt in obj.content.options:
                    dec_opt = copy(opt)
                    dec_opt.value = decrypt(html_to_text(opt.value))
                    decrypted_options.append(dec_opt)
            
            logger.info(f"正在解答题目 {obj.index}: {decrypted_body_text[:30]}...")
            
            answer = self.solver.get_answer(
                decrypted_body_text, 
                decrypted_options,
                problem_type
            )
            
            # 过滤掉可能的空字符串（如 ['']），只要最终没有实质的回答内容，就不进行提交
            valid_answers = [a for a in answer if str(a).strip()]
            if not valid_answers or valid_answers == []:
                logger.warning(f"未能解析出答案或AI不确定: {obj.index} (跳过提交)")
                continue
                
            logger.info(f"获取到的答案为: {valid_answers}")
            
            payload = ExerciseSubmitPayload(
                classroom_id=course.classroom_id,
                problem_id=obj.problem_id,
                answer=valid_answers
            )
            
            try:
                self.client.submit_exercise_problem(
                    classroom_id=course.classroom_id,
                    leaf_id=leaf.id,
                    sku_id=sku_id,
                    university_id=detail.uv_id,
                    platform_id=detail.platform,
                    payload=payload
                )
                logger.info("✅ 提交成功")
                self.problems_answered += 1
            except Exception as e:
                logger.error(f"❌ 提交失败: {e}")

def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    parser = argparse.ArgumentParser(description="自动批量答题脚本")
    parser.add_argument("--course_id", type=int, help="指定要答题的课程 ID，默认为所有我听的课")
    parser.add_argument("--max_problems", type=int, default=None, help="最多回答的题目数量，如果不设置则默认全部回答")
    args = parser.parse_args()
    config, _ = load_config_file()
    if not config:
        config = default_config()

    cookies_file = config["cookies_file"]
    if not Path(cookies_file).exists():
        logger.error(f"找不到 Cookies 文件: {cookies_file}，请先使用 tui.py 登录。")
        return
    client = load_client(cookies_file)
    
    solver = LLMDictSolver(
        api_key="sk-xxx",  # 请替换为你的 OpenAI API Key
        base_url="https://xxxxxx/v1",
        model="deepseek-v4-flash"
    )
    
    runner = AutoExerciseRunner(client, config, solver, args.max_problems)
    runner.run(args.course_id)

if __name__ == '__main__':
    main()
