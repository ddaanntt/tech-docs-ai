"""
文档管理 API — 抓取、索引、管理文档源
"""

from pathlib import Path
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel

router = APIRouter()


class CrawlRequest(BaseModel):
    url: str
    source_type: str = "auto"  # auto | mdn | github | generic
    depth: int = 2


class IndexRequest(BaseModel):
    source_path: str = "./data/raw"
    output_path: str = "./data/vectors"
    chunk_size: int = 1000
    chunk_overlap: int = 200


@router.post("/crawl")
async def start_crawl(req: CrawlRequest, request: Request):
    """启动文档抓取任务"""
    from crawler.base import MDNCrawler, GitHubWikiCrawler

    # 自动检测源类型
    source_type = req.source_type
    if source_type == "auto":
        if "developer.mozilla.org" in req.url:
            source_type = "mdn"
        elif "github.com" in req.url:
            source_type = "github"
        else:
            raise HTTPException(400, "无法自动识别文档源，请指定 source_type")

    # 选择爬虫
    if source_type == "mdn":
        crawler = MDNCrawler()
    elif source_type == "github":
        crawler = GitHubWikiCrawler()
    else:
        raise HTTPException(400, f"不支持的源类型: {source_type}")

    try:
        documents = await crawler.crawl(req.url, depth=req.depth)

        # 保存抓取结果
        output_dir = Path("./data/raw")
        output_dir.mkdir(parents=True, exist_ok=True)

        saved = []
        for doc in documents:
            file_path = output_dir / f"{doc.content_hash}.md"
            with open(file_path, "w") as f:
                f.write(f"# {doc.title}\n\n")
                f.write(f"Source: {doc.url}\n\n")
                f.write(doc.content)
            saved.append({
                "title": doc.title,
                "url": doc.url,
                "hash": doc.content_hash,
                "size": len(doc.content),
            })

        return {
            "status": "completed",
            "documents_crawled": len(saved),
            "documents": saved,
        }
    finally:
        await crawler.close()


@router.post("/index")
async def build_index(req: IndexRequest, request: Request):
    """构建向量索引"""
    from indexer.chunker import DocumentChunker
    from indexer.vector_store import VectorStore

    source_path = Path(req.source_path)
    if not source_path.exists():
        raise HTTPException(404, f"源路径不存在: {req.source_path}")

    # 读取所有文档
    chunker = DocumentChunker(
        chunk_size=req.chunk_size,
        chunk_overlap=req.chunk_overlap,
    )

    all_chunks = []
    for md_file in source_path.glob("*.md"):
        with open(md_file) as f:
            content = f.read()
        chunks = chunker.chunk(content, source=str(md_file))
        all_chunks.extend(chunks)

    # 构建索引
    store = VectorStore(path=req.output_path)
    await store.load()

    import numpy as np
    # 实际应调用 embedding API
    embeddings = np.random.randn(len(all_chunks), 1536).astype(np.float32)
    await store.add_documents(all_chunks, embeddings)
    await store.save()

    return {
        "status": "indexed",
        "total_chunks": len(all_chunks),
        "vector_store_size": store.count(),
    }


@router.get("/sources")
async def list_sources():
    """列出已抓取的文档源"""
    raw_dir = Path("./data/raw")
    if not raw_dir.exists():
        return {"sources": []}

    sources = []
    for f in raw_dir.glob("*.md"):
        with open(f) as fp:
            first_line = fp.readline().strip()
        sources.append({
            "filename": f.name,
            "title": first_line.lstrip("# ").strip() if first_line.startswith("#") else f.stem,
            "size_bytes": f.stat().st_size,
        })

    return {"sources": sources, "count": len(sources)}
