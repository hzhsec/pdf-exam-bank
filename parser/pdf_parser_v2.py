"""
PDF 题库解析器 - pdfplumber 版本
支持中文 PDF 的题目结构识别、答案和解析提取
"""

import pdfplumber
import re
import json
from typing import List, Optional
from dataclasses import dataclass, asdict
from pathlib import Path


@dataclass
class Question:
    """题目数据结构"""
    id: int
    question: str
    options: dict
    images: list
    answer: Optional[str] = None
    analysis: Optional[str] = None


class PDFQuestionParser:
    """PDF 题库解析器"""

    def __init__(self, pdf_path: str, output_dir: str = "data", image_dir: str = "images"):
        self.pdf_path = pdf_path
        self.output_dir = Path(output_dir)
        self.image_dir = Path(image_dir)
        self.questions: List[Question] = []

        # 确保输出目录存在
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.image_dir.mkdir(parents=True, exist_ok=True)

    def parse(self) -> List[Question]:
        """解析整个 PDF 文件"""
        print(f"开始解析 PDF: {self.pdf_path}")

        all_text = []

        with pdfplumber.open(self.pdf_path) as pdf:
            print(f"PDF 页数：{len(pdf.pages)}")

            # 逐页提取文本
            for i, page in enumerate(pdf.pages):
                text = page.extract_text()
                if text:
                    all_text.append(text)

        # 合并文本并分割题目
        full_text = "\n".join(all_text)
        self.questions = self._split_questions(full_text)

        print(f"解析完成，共识别 {len(self.questions)} 道题目")

        return self.questions

    def _split_questions(self, text: str) -> List[Question]:
        """将文本分割为题目"""
        questions = []
        lines = text.split('\n')

        current_question = None
        current_options = {}
        current_option_key = None
        question_count = 0

        for line in lines:
            line_stripped = line.strip()

            if not line_stripped:
                continue

            # 检查是否为新题目开始（题号）
            q_match = re.match(r'^(\d+)[.．、]\s*(.*)', line_stripped)

            if q_match:
                # 保存上一题
                if current_question is not None:
                    question_count += 1
                    current_question.id = question_count
                    current_question.options = current_options if current_options else {}
                    questions.append(current_question)

                # 创建新题目
                question_text = q_match.group(2).strip()

                current_question = Question(
                    id=0,
                    question=question_text,
                    options={},
                    images=[],
                    answer=None,
                    analysis=None
                )
                current_options = {}
                current_option_key = None

            elif current_question is not None:
                # 检查是否为答案行（如：答案：B）
                if line_stripped.startswith('答案') or line_stripped.startswith('参考答案'):
                    # 提取答案字母
                    for ch in 'ABCDabcd':
                        if ch.upper() in line_stripped[:15]:
                            current_question.answer = ch.upper()
                            break
                    continue

                # 检查是否为解析行（如：解析：xxx）
                if line_stripped.startswith('解析') or line_stripped.startswith('答案解析'):
                    # 移除"解析："前缀
                    for marker in ['解析：', '解析 :', '答案解析：', '答案解析 :']:
                        if line_stripped.startswith(marker):
                            current_question.analysis = line_stripped[len(
                                marker):].strip()
                            break
                    continue

                # 检查是否为选项 A/B/C/D
                opt_match = re.match(
                    r'^([A-D])[.．、]\s*(.*)', line_stripped, re.IGNORECASE)

                if opt_match:
                    option_key = opt_match.group(1).upper()
                    option_content = opt_match.group(2).strip()

                    current_options[option_key] = option_content
                    current_option_key = option_key

                elif current_option_key:
                    # 续接当前选项内容（处理换行）
                    current_options[current_option_key] += " " + line_stripped

                else:
                    # 续接题干内容
                    current_question.question += " " + line_stripped

        # 保存最后一题
        if current_question is not None:
            question_count += 1
            current_question.id = question_count
            current_question.options = current_options if current_options else {}
            questions.append(current_question)

        return questions

    def save_to_json(self, filename: str = "questions.json"):
        """保存题目到 JSON 文件"""
        output_path = self.output_dir / filename

        data = [asdict(q) for q in self.questions]

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        print(f"题目已保存到：{output_path}")
        return output_path

    def get_statistics(self) -> dict:
        """获取解析统计信息"""
        stats = {
            'total_questions': len(self.questions),
            'with_answers': sum(1 for q in self.questions if q.answer),
            'with_analysis': sum(1 for q in self.questions if q.analysis),
        }
        return stats


def main():
    """主函数"""
    import os

    base = r'c:\Users\huangzonghui\Desktop\test\ques'
    pdf_files = [f for f in os.listdir(base) if f.endswith('.pdf')]

    if not pdf_files:
        print("未找到 PDF 文件")
        return

    pdf_path = os.path.join(base, pdf_files[0])

    parser = PDFQuestionParser(
        pdf_path=pdf_path,
        output_dir='data',
        image_dir='images'
    )

    questions = parser.parse()
    parser.save_to_json()

    stats = parser.get_statistics()
    print(f"\n解析统计:")
    print(f"总题目数：{stats['total_questions']}")
    print(f"含答案题目：{stats['with_answers']}")
    print(f"含解析题目：{stats['with_analysis']}")


if __name__ == "__main__":
    main()
