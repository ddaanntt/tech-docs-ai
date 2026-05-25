"""
文档爬虫基类 — 支持多源技术文档抓取
"""

import asyncio
import hashlib
import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)


@dataclass
class CrawledDocument:
    """抓取到的文档"""
    url: str
    title: str
    content: str           # Markdown 格式
    sections: list[dict]   # [{title, content, level}]
    metadata: dict = field(default_factory=dict)
    content_hash: str = ""

    def __post_init__(self):
        if not self.content_hash:
            self.content_hash = hashlib.sha256(
                self.content.encode()
            ).hexdigest()[:16]


class BaseCrawler(ABC):
    """爬虫基类"""

    def __init__(self, rate_limit: float = 1.0, max_concurrent: int = 5):
        self.rate_limit = rate_limit  # 请求间隔（秒）
        self.max_concurrent = max_concurrent
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=30.0,
                headers={"User-Agent": "TechDocsAI/0.1"},
                follow_redirects=True,
            )
        return self._client

    @abstractmethod
    async def crawl(self, url: str, depth: int = 2) -> list[CrawledDocument]:
        """抓取文档，返回文档列表"""
        ...

    @abstractmethod
    def parse_content(self, html: str, url: str) -> CrawledDocument:
        """解析 HTML 为结构化文档"""
        ...

    async def fetch(self, url: str) -> str:
        """带限流的 HTTP GET"""
        async with self._semaphore:
            client = await self._get_client()
            try:
                resp = await client.get(url)
                resp.raise_for_status()
                await asyncio.sleep(self.rate_limit)
                return resp.text
            except httpx.HTTPError as e:
                logger.warning(f"Failed to fetch {url}: {e}")
                return ""

    def extract_sections(self, markdown: str) -> list[dict]:
        """从 Markdown 中提取章节结构"""
        sections = []
        current = {"title": "Introduction", "content": "", "level": 0}

        for line in markdown.split("\n"):
            heading_match = re.match(r"^(#{1,6})\s+(.+)$", line)
            if heading_match:
                if current["content"].strip():
                    sections.append(current)
                level = len(heading_match.group(1))
                current = {
                    "title": heading_match.group(2).strip(),
                    "content": "",
                    "level": level,
                }
            else:
                current["content"] += line + "\n"

        if current["content"].strip():
            sections.append(current)

        return sections

    async def close(self):
        if self._client:
            await self._client.aclose()


class MDNCrawler(BaseCrawler):
    """MDN Web Docs 爬虫"""

    BASE_URL = "https://developer.mozilla.org"
    API_URL = "https://developer.mozilla.org/api/v1"

    async def crawl(self, url: str, depth: int = 2) -> list[CrawledDocument]:
        """抓取 MDN 文档树"""
        documents = []
        queue = [(url, 0)]
        visited = set()

        while queue:
            current_url, current_depth = queue.pop(0)
            if current_url in visited or current_depth > depth:
                continue
            visited.add(current_url)

            html = await self.fetch(current_url)
            if not html:
                continue

            doc = self.parse_content(html, current_url)
            if doc:
                documents.append(doc)
                logger.info(f"Crawled: {doc.title} ({len(doc.content)} chars)")

                # 提取子页面链接
                if current_depth < depth:
                    links = self._extract_mdn_links(html, current_url)
                    for link in links:
                        if link not in visited:
                            queue.append((link, current_depth + 1))

        return documents

    def parse_content(self, html: str, url: str) -> CrawledDocument | None:
        """解析 MDN 页面"""
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")

        # 提取主内容
        article = soup.find("article") or soup.find("main")
        if not article:
            return None

        title = soup.find("h1")
        title_text = title.get_text(strip=True) if title else "Untitled"

        # 转换为 Markdown（简化版）
        content = self._html_to_markdown(article)
        sections = self.extract_sections(content)

        return CrawledDocument(
            url=url,
            title=title_text,
            content=content,
            sections=sections,
            metadata={"source": "mdn", "language": "en"},
        )

    def _extract_mdn_links(self, html: str, base_url: str) -> list[str]:
        """提取 MDN 文档内的链接"""
        from bs4 import BeautifulSoup
        from urllib.parse import urljoin

        soup = BeautifulSoup(html, "html.parser")
        links = []
        for a in soup.find_all("a", href=True):
            href = urljoin(base_url, a["href"])
            if "/docs/" in href and href.startswith(self.BASE_URL):
                links.append(href)
        return links[:20]  # 限制每页最多 20 个子链接

    def _html_to_markdown(self, element) -> str:
        """HTML 转 Markdown（简化实现）"""
        import html2text

        converter = html2text.HTML2Text()
        converter.ignore_links = False
        converter.ignore_images = True
        converter.body_width = 0
        return converter.handle(str(element))


class GitHubWikiCrawler(BaseCrawler):
    """GitHub Wiki 爬虫"""

    async def crawl(self, url: str, depth: int = 1) -> list[CrawledDocument]:
        """抓取 GitHub Wiki 页面"""
        # 解析 repo 路径
        parts = url.rstrip("/").split("/")
        if "github.com" not in url:
            logger.error(f"Invalid GitHub URL: {url}")
            return []

        # 构建 wiki API URL
        owner_repo = "/".join(parts[3:5])
        wiki_url = f"https://github.com/{owner_repo}/wiki"

        html = await self.fetch(wiki_url)
        if not html:
            return []

        # 解析 wiki 页面列表
        pages = self._extract_wiki_pages(html, owner_repo)
        documents = []

        for page_url in pages[:50]:  # 限制 50 页
            page_html = await self.fetch(page_url)
            if page_html:
                doc = self.parse_content(page_html, page_url)
                if doc:
                    documents.append(doc)

        return documents

    def parse_content(self, html: str, url: str) -> CrawledDocument | None:
        """解析 GitHub Wiki 页面"""
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")

        content_div = soup.find("div", {"class": "markdown-body"}) or soup.find("article")
        if not content_div:
            return None

        title = soup.find("h1") or soup.find("strong", {"itemprop": "name"})
        title_text = title.get_text(strip=True) if title else "Untitled"

        import html2text
        converter = html2text.HTML2Text()
        converter.body_width = 0
        content = converter.handle(str(content_div))
        sections = self.extract_sections(content)

        return CrawledDocument(
            url=url,
            title=title_text,
            content=content,
            sections=sections,
            metadata={"source": "github_wiki"},
        )

    def _extract_wiki_pages(self, html: str, owner_repo: str) -> list[str]:
        """提取 Wiki 页面链接"""
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")
        links = []
        for a in soup.select("a.wiki-page-link"):
            href = a.get("href", "")
            if href:
                links.append(f"https://github.com{href}")
        return links
