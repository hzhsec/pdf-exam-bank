"""
PDF 题库解析器 - 核心模块
使用 PyMuPDF (fitz) 解析 PDF 题库文件
支持题目结构识别、文本提取、图片提取
"""

import fitz  # PyMuPDF
import re
import json
import os
from collections import Counter
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
from pathlib import Path


@dataclass
class Question:
    """题目数据结构"""
    id: int
    question: str
    options: Dict[str, str]
    images: List[str]
    answer: Optional[str] = None
    analysis: Optional[str] = None
    source_page: Optional[int] = None


def find_default_pdf() -> Optional[str]:
    """自动查找可用的 PDF 文件。"""
    script_dir = Path(__file__).resolve().parent
    search_dirs = [Path.cwd(), Path.cwd().parent, script_dir, script_dir.parent]
    candidates = []
    seen = set()

    for search_dir in search_dirs:
        if not search_dir.exists():
            continue
        for pattern in ("*.pdf", "*.PDF"):
            for candidate in search_dir.glob(pattern):
                resolved = candidate.resolve()
                if resolved in seen:
                    continue
                seen.add(resolved)
                candidates.append(candidate)

    preferred = [item for item in candidates if "题库" in item.name]
    chosen = preferred[0] if preferred else (candidates[0] if candidates else None)
    return str(chosen) if chosen else None


class PDFQuestionParser:
    """PDF 题库解析器"""

    def __init__(self, pdf_path: str, output_dir: str = "data", image_dir: str = "images"):
        """
        初始化解析器

        Args:
            pdf_path: PDF 文件路径
            output_dir: JSON 输出目录
            image_dir: 图片保存目录
        """
        self.pdf_path = pdf_path
        self.output_dir = Path(output_dir)
        self.image_dir = Path(image_dir)
        self.questions: List[Question] = []
        self.errors: List[str] = []

        # 确保输出目录存在
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.image_dir.mkdir(parents=True, exist_ok=True)

        # 正则表达式模式
        self.patterns = {
            # 匹配题号：1. 或 1．或 1、
            'question_number': re.compile(r'^(\d+)[.．、]\s*(?!\d{1,3}[.．])'),
            # 匹配选项：A. xxx
            'option': re.compile(r'^([A-D])[.．、]\s*(.*)', re.IGNORECASE),
            # 仅匹配选项标签
            'option_label': re.compile(r'^([A-D])[.．、]\s*', re.IGNORECASE),
            # 匹配答案：答案：A 或 参考答案：B
            'answer': re.compile(
                r'(?:参考答案|答案)\s*[：:;；]?\s*[（(]?\s*([A-DＡ-Ｄ])[）)]?',
                re.IGNORECASE
            ),
            # 匹配解析：解析：xxx
            'analysis': re.compile(r'(?:答案解析|解析)\s*[：:]\s*(.*)', re.IGNORECASE),
            'answer_is': re.compile(
                r'(?:答案是|参考答案是)\s*[（(]?\s*([A-DＡ-Ｄ])[）)]?',
                re.IGNORECASE
            ),
            'page_marker': re.compile(r'^__PAGE_(\d+)__$'),
        }

    def parse(self) -> List[Question]:
        """
        解析整个 PDF 文件

        Returns:
            题目列表
        """
        print(f"开始解析 PDF: {self.pdf_path}")

        try:
            doc = fitz.open(self.pdf_path)
            print(f"PDF 页数：{len(doc)}")

            questions = []
            current_question = None
            current_options = {}
            current_option_key = None
            question_count = 0

            def finalize_question():
                """保存当前题目并清空状态。"""
                nonlocal question_count, current_question, current_options, current_option_key

                if current_question is None:
                    return

                question_count += 1
                current_question.id = question_count
                current_question.options = current_options if current_options else {}
                questions.append(current_question)

                current_question = None
                current_options = {}
                current_option_key = None

            def process_line(line: str):
                """按行更新当前题目状态。"""
                nonlocal current_question, current_options, current_option_key

                line = line.strip()
                if not line:
                    return

                q_match = self.patterns['question_number'].match(line)
                if q_match:
                    finalize_question()

                    question_text = line[q_match.end():].strip()
                    current_question = Question(
                        id=0,
                        question=question_text,
                        options={},
                        images=[],
                        answer=None,
                        source_page=page_num + 1
                    )
                    current_options = {}
                    current_option_key = None
                    return

                if current_question is None:
                    return

                answer_match = self.patterns['answer'].search(line)
                analysis_match = self.patterns['analysis'].search(line)

                if answer_match and self._is_metadata_line(line):
                    current_question.answer = self._normalize_answer_char(
                        answer_match.group(1)
                    )
                    if analysis_match:
                        analysis_text = analysis_match.group(1).strip()
                        if analysis_text:
                            current_question.analysis = self._merge_text(
                                current_question.analysis,
                                analysis_text
                            )
                    return

                if analysis_match and self._is_metadata_line(line):
                    analysis_text = analysis_match.group(1).strip()
                    if analysis_text:
                        current_question.analysis = self._merge_text(
                            current_question.analysis,
                            analysis_text
                        )
                    return

                opt_match = self.patterns['option'].match(line)
                if opt_match:
                    option_key = opt_match.group(1).upper()
                    option_content = opt_match.group(2).strip()
                    option_content = self._extract_embedded_metadata(
                        option_content,
                        current_question
                    )
                    current_options[option_key] = option_content.strip()
                    current_option_key = option_key
                    return

                if current_option_key:
                    if current_question.answer and not self.patterns['option'].match(line):
                        current_question.analysis = self._merge_text(
                            current_question.analysis,
                            line
                        )
                        return

                    continuation = self._extract_embedded_metadata(
                        line,
                        current_question
                    )
                    if continuation:
                        current_options[current_option_key] = self._merge_text(
                            current_options[current_option_key],
                            continuation
                        )
                    return

                current_question.question = self._merge_text(
                    current_question.question,
                    line
                )

            # 逐页按“图片位置 + 文本块顺序”解析，避免图片挂错题
            for page_num in range(len(doc)):
                page = doc[page_num]
                page_events = []

                # 文本块按页面纵坐标排序，图片也按纵坐标插入同一序列
                text_blocks = page.get_text("blocks")
                for block in text_blocks:
                    text = block[4].strip() if len(block) > 4 else ""
                    if text:
                        page_events.append({
                            "type": "text",
                            "y": block[1] if len(block) > 1 else 0,
                            "text": text,
                        })

                images = self._extract_images_from_page(page, page_num)
                for image in images:
                    page_events.append({
                        "type": "image",
                        "y": image["center_y"],
                        "image": image,
                    })

                page_events.sort(key=lambda item: (item["y"], 0 if item["type"] == "image" else 1))

                for event in page_events:
                    if event["type"] == "image":
                        if current_question is not None:
                            current_question.images.append(event["image"]["filename"])
                        continue

                    for line in event["text"].split("\n"):
                        process_line(line)

            doc.close()
            finalize_question()
            self.questions = questions

            print(f"解析完成，共识别 {len(self.questions)} 道题目")

            if self.errors:
                print(f"\n警告：发现 {len(self.errors)} 个异常:")
                for err in self.errors[:10]:  # 只显示前 10 个
                    print(f"  - {err}")

            return self.questions

        except Exception as e:
            print(f"解析失败：{str(e)}")
            raise

    def _extract_images_from_page(self, page, page_num: int) -> List[Dict]:
        """
        从页面提取图片

        Args:
            page: PDF 页面对象
            page_num: 页码

        Returns:
            图片信息列表
        """
        images = []
        image_list = page.get_images()

        for img_index, img_info in enumerate(image_list):
            try:
                xref = img_info[0]
                rects = page.get_image_rects(xref)
                rect = rects[0] if rects else None

                # 提取图片
                base_image = page.parent.extract_image(xref)
                if not base_image:
                    continue

                image_bytes = base_image["image"]
                image_ext = base_image["ext"]

                # 生成唯一文件名
                img_filename = f"page_{page_num + 1}_img_{img_index + 1}.{image_ext}"
                img_path = self.image_dir / img_filename

                # 保存图片
                with open(img_path, "wb") as f:
                    f.write(image_bytes)

                images.append({
                    'filename': img_filename,
                    'path': str(img_path),
                    'page': page_num + 1,
                    'index': img_index + 1,
                    'center_y': ((rect.y0 + rect.y1) / 2) if rect else 0,
                })

                print(f"  提取图片：{img_filename}")

            except Exception as e:
                self.errors.append(
                    f"图片提取失败 (页{page_num + 1}, 图{img_index + 1}): {str(e)}")

        return images

    def _split_questions(self, text: str, images_info: List[Dict]) -> List[Question]:
        """
        将文本分割为题目

        Args:
            text: 完整文本
            images_info: 图片信息列表

        Returns:
            题目列表
        """
        questions = []
        lines = text.split('\n')

        current_question = None
        current_options = {}
        current_option_key = None
        question_count = 0

        # 记录每道题可能关联的图片（基于页码）
        current_page = 1
        current_question_page = 1

        def finalize_question():
            nonlocal question_count, current_question, current_options, current_option_key

            if current_question is None:
                return

            question_count += 1
            current_question.id = question_count
            current_question.options = current_options if current_options else {}
            current_question.source_page = current_question_page
            questions.append(current_question)

            current_question = None
            current_options = {}
            current_option_key = None

        for line in lines:
            line = line.strip()

            if not line:
                continue

            page_match = self.patterns['page_marker'].match(line)
            if page_match:
                current_page = int(page_match.group(1))
                continue

            # 检查是否为新题目开始
            q_match = self.patterns['question_number'].match(line)

            if q_match:
                finalize_question()

                # 创建新题目
                question_num = int(q_match.group(1))
                question_text = line[q_match.end():].strip()

                current_question = Question(
                    id=0,  # 后续统一分配
                    question=question_text,
                    options={},
                    images=[],
                    answer=None,
                    source_page=current_page
                )
                current_question_page = current_page
                current_options = {}
                current_option_key = None

            elif current_question is not None:
                answer_match = self.patterns['answer'].search(line)
                analysis_match = self.patterns['analysis'].search(line)

                if answer_match and self._is_metadata_line(line):
                    current_question.answer = self._normalize_answer_char(
                        answer_match.group(1)
                    )
                    if analysis_match:
                        analysis_text = analysis_match.group(1).strip()
                        if analysis_text:
                            current_question.analysis = self._merge_text(
                                current_question.analysis,
                                analysis_text
                            )
                    continue

                if analysis_match and self._is_metadata_line(line):
                    analysis_text = analysis_match.group(1).strip()
                    if analysis_text:
                        current_question.analysis = self._merge_text(
                            current_question.analysis,
                            analysis_text
                        )
                    continue

                # 检查是否为选项
                opt_match = self.patterns['option'].match(line)

                if opt_match:
                    option_key = opt_match.group(1).upper()
                    option_content = opt_match.group(2).strip()
                    option_content = self._extract_embedded_metadata(
                        option_content,
                        current_question
                    )
                    current_options[option_key] = option_content.strip()
                    current_option_key = option_key

                elif current_option_key:
                    if current_question.answer and not self.patterns['option'].match(line):
                        current_question.analysis = self._merge_text(
                            current_question.analysis,
                            line
                        )
                        continue

                    continuation = self._extract_embedded_metadata(
                        line,
                        current_question
                    )
                    if continuation:
                        current_options[current_option_key] = self._merge_text(
                            current_options[current_option_key],
                            continuation
                        )

                else:
                    # 续接题干内容
                    current_question.question = self._merge_text(
                        current_question.question,
                        line
                    )

        finalize_question()

        page_question_counts = Counter(
            q.source_page for q in questions if q.source_page is not None
        )
        for question in questions:
            related_images = self._find_related_images(
                question,
                images_info,
                page_question_counts
            )
            question.images = [img['filename'] for img in related_images]

        return questions

    def _find_related_images(self, question: Question, images_info: List[Dict],
                             page_question_counts: Counter) -> List[Dict]:
        """
        查找与题目相关的图片

        简化策略：由于难以精确判断图片归属，采用以下规则：
        1. 如果题干中包含"如图"、"下图"等关键词，尝试关联最近的图片
        2. 否则不关联图片

        Args:
            question_text: 题干文本
            images_info: 所有图片信息
            question_index: 题目索引

        Returns:
            相关图片列表
        """
        related = []
        question_page = question.source_page
        if question_page is None:
            return related

        page_images = [img for img in images_info if img['page'] == question_page]
        if not page_images:
            return related

        combined_text = " ".join(
            [question.question] + list(question.options.values())
        )
        image_keywords = ['如图', '下图', '上图', '图示', '图中', '所示']
        has_image_ref = any(keyword in combined_text for keyword in image_keywords)

        if has_image_ref or page_question_counts.get(question_page, 0) == 1:
            related.extend(page_images)

        return related

    def _extract_embedded_metadata(self, text: str, question: Question) -> str:
        """从选项或续行中拆出答案和解析，返回净化后的显示文本。"""
        cleaned = text.strip()

        answer_match = self.patterns['answer'].search(cleaned)
        if not answer_match:
            answer_match = self.patterns['answer_is'].search(cleaned)
        if answer_match:
            question.answer = self._normalize_answer_char(answer_match.group(1))
            trailing_text = text[answer_match.end():].strip(" ：:;；，,。. ")
            cleaned = text[:answer_match.start()].strip()
            if trailing_text:
                question.analysis = self._merge_text(question.analysis, trailing_text)

        analysis_match = self.patterns['analysis'].search(text)
        if analysis_match:
            analysis_text = analysis_match.group(1).strip()
            if analysis_text:
                question.analysis = self._merge_text(question.analysis, analysis_text)
            if answer_match:
                cleaned = cleaned.strip()
            else:
                cleaned = text[:analysis_match.start()].strip()

        cleaned = re.sub(
            r'(?:答案|参考答案)\s*[：:;；]?\s*(?:我们给出的)?$',
            '',
            cleaned
        ).strip()

        return cleaned.strip()

    def _is_metadata_line(self, text: str) -> bool:
        stripped = text.strip()
        return (
            stripped.startswith('答案')
            or stripped.startswith('参考答案')
            or stripped.startswith('答案是')
            or stripped.startswith('参考答案是')
            or stripped.startswith('解析')
            or stripped.startswith('答案解析')
        )

    def _merge_text(self, base: Optional[str], extra: Optional[str]) -> str:
        if not base:
            return (extra or "").strip()
        if not extra:
            return base.strip()
        return f"{base.strip()} {extra.strip()}".strip()

    def _normalize_answer_char(self, value: str) -> str:
        translation = str.maketrans("ＡＢＣＤａｂｃｄ", "ABCDABCD")
        return value.translate(translation).upper()

    def save_to_json(self, filename: str = "questions.json"):
        """
        保存题目到 JSON 文件

        Args:
            filename: 输出文件名
        """
        output_path = self.output_dir / filename

        data = []
        for q in self.questions:
            q_dict = asdict(q)
            q_dict.pop('source_page', None)
            data.append(q_dict)

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        print(f"题目已保存到：{output_path}")
        return output_path

    def get_statistics(self) -> Dict:
        """获取解析统计信息"""
        stats = {
            'total_questions': len(self.questions),
            'with_images': sum(1 for q in self.questions if q.images),
            'with_all_options': sum(1 for q in self.questions if len(q.options) == 4),
            'errors_count': len(self.errors)
        }
        return stats


def main():
    """主函数 - 示例用法"""
    import sys

    # 默认 PDF 路径
    default_pdf = find_default_pdf()

    if len(sys.argv) > 1:
        pdf_path = sys.argv[1]
    else:
        pdf_path = default_pdf

    if not pdf_path or not os.path.exists(pdf_path):
        print(f"错误：找不到 PDF 文件 {pdf_path}")
        sys.exit(1)

    # 创建解析器
    parser = PDFQuestionParser(
        pdf_path=pdf_path,
        output_dir="data",
        image_dir="images"
    )

    # 解析
    questions = parser.parse()

    # 保存
    parser.save_to_json()

    # 统计
    stats = parser.get_statistics()
    print("\n=== 解析统计 ===")
    print(f"总题目数：{stats['total_questions']}")
    print(f"含图片题目：{stats['with_images']}")
    print(f"选项完整题目：{stats['with_all_options']}")
    print(f"异常数量：{stats['errors_count']}")


if __name__ == "__main__":
    main()
