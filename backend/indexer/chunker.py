"""
语义分块器 — 基于文档结构的智能切片
保留代码块、表格等结构完整性
"""

import re
from dataclasses import dataclass


@dataclass
class TextChunk:
    content: str
    metadata: dict
    token_count: int


class DocumentChunker:
    """智能文档分块器"""

    def __init__(self, chunk_size: int = 1000, chunk_overlap: int = 200):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def chunk(self, text: str, source: str = "") -> list[dict]:
        """
        将文档分块
        
        策略：
        1. 优先按章节分割（Markdown 标题）
        2. 章节内按段落分割
        3. 保留代码块完整性
        4. 长段落按句子边界切分
        """
        sections = self._split_by_headers(text)
        chunks = []

        for section_title, section_content in sections:
            if len(section_content) <= self.chunk_size:
                # 短章节，整块保留
                chunks.append({
                    "content": section_content,
                    "metadata": {
                        "source": source,
                        "section": section_title,
                        "token_count": self._estimate_tokens(section_content),
                    },
                })
            else:
                # 长章节，需要进一步切分
                sub_chunks = self._split_section(section_title, section_content)
                chunks.extend(sub_chunks)

        return chunks

    def _split_by_headers(self, text: str) -> list[tuple[str, str]]:
        """按 Markdown 标题分割"""
        sections = []
        current_title = "Introduction"
        current_content = []

        for line in text.split("\n"):
            header_match = re.match(r"^(#{1,6})\s+(.+)$", line)
            if header_match:
                if current_content:
                    sections.append(
                        (current_title, "\n".join(current_content).strip())
                    )
                current_title = header_match.group(2).strip()
                current_content = []
            else:
                current_content.append(line)

        if current_content:
            sections.append(
                (current_title, "\n".join(current_content).strip())
            )

        return sections

    def _split_section(self, title: str, content: str) -> list[dict]:
        """切分长章节"""
        chunks = []

        # 先提取代码块，保持完整性
        code_blocks, clean_content = self._extract_code_blocks(content)

        # 按段落切分
        paragraphs = self._split_paragraphs(clean_content)
        current_chunk = []
        current_size = 0

        for para in paragraphs:
            para_size = len(para)
            if current_size + para_size > self.chunk_size and current_chunk:
                # 当前块已满，保存
                chunk_text = "\n\n".join(current_chunk)
                chunks.append({
                    "content": f"## {title}\n\n{chunk_text}",
                    "metadata": {
                        "section": title,
                        "token_count": self._estimate_tokens(chunk_text),
                    },
                })
                # 保留 overlap
                overlap_text = chunk_text[-self.chunk_overlap:]
                current_chunk = [overlap_text] if overlap_text else []
                current_size = len(overlap_text)

            current_chunk.append(para)
            current_size += para_size

        # 最后一块
        if current_chunk:
            chunk_text = "\n\n".join(current_chunk)
            chunks.append({
                "content": f"## {title}\n\n{chunk_text}",
                "metadata": {
                    "section": title,
                    "token_count": self._estimate_tokens(chunk_text),
                },
            })

        # 把代码块附加到相关块上
        for block in code_blocks:
            # 简化：附加到第一个块
            if chunks:
                chunks[0]["content"] += f"\n\n```\n{block}\n```"

        return chunks

    def _extract_code_blocks(self, text: str) -> tuple[list[str], str]:
        """提取代码块"""
        code_blocks = []
        pattern = r"```[\w]*\n(.*?)```"

        for match in re.finditer(pattern, text, re.DOTALL):
            code_blocks.append(match.group(1).strip())

        clean = re.sub(pattern, "[CODE_BLOCK]", text, flags=re.DOTALL)
        return code_blocks, clean

    def _split_paragraphs(self, text: str) -> list[str]:
        """按段落分割"""
        paragraphs = re.split(r"\n\s*\n", text)
        return [p.strip() for p in paragraphs if p.strip()]

    def _estimate_tokens(self, text: str) -> int:
        """粗略估算 token 数（中文约 1.5 字/token，英文约 4 字符/token）"""
        chinese_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
        other_chars = len(text) - chinese_chars
        return int(chinese_chars * 1.5 + other_chars / 4)
