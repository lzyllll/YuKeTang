from __future__ import annotations

import logging
from typing import Any

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False


class LLMDictSolver:
    """使用大语言模型（如 OpenAI 兼容接口）来解答各种题型的解析器"""

    def __init__(self, api_key: str, base_url: str, model: str, timeout: float = 30.0):
        if not OPENAI_AVAILABLE:
            raise RuntimeError("未安装 openai，无法使用 AI 自动答题。请执行 pip install openai")
        self.client = OpenAI(api_key=api_key, base_url=base_url, max_retries=1)
        self.model = model
        self.timeout = timeout

    def parse_answer(self, answer_text: str, problem_type: str | int) -> list[str]:
        import ast
        try:
            if "[" in answer_text and "]" in answer_text:
                arr_str = answer_text[answer_text.find("["):answer_text.rfind("]")+1]
                return [str(v).strip() for v in ast.literal_eval(arr_str)]
        except Exception:
            pass

        if problem_type in {"SingleChoice", "MultipleChoice"} or str(problem_type) in {"1", "2", "3", "6"}:
            import re
            letters = re.findall(r'[A-F]', answer_text)
            return list(dict.fromkeys(letters))

        return [answer_text.strip()]

    def get_answer(self, decrypted_body: str, decrypted_options: list[Any], problem_type: str | int, logger: logging.Logger) -> list[str]:
        prompt = f"你是一个帮助解答选择题/填空题的助手。题目内容如下：\n\n题干：\n{decrypted_body}\n\n"
        log_msg = f"\n=== 题目准备提交给AI ===\n题干：\n{decrypted_body}\n"

        if decrypted_options:
            prompt += "选项：\n"
            log_msg += "选项：\n"
            for opt in decrypted_options:
                prompt += f"{opt.key}. {opt.value}\n"
                log_msg += f"{opt.key}. {opt.value}\n"

        logger.debug(log_msg.strip())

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
