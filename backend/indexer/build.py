"""
索引构建入口 — 批量处理文档并构建向量索引
"""

import argparse
import asyncio
import logging
from pathlib import Path

from indexer.chunker import DocumentChunker
from indexer.embedder import EmbeddingGenerator
from indexer.vector_store import VectorStore

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def build_index(
    input_path: str,
    output_path: str,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
    batch_size: int = 32,
):
    """构建向量索引"""
    input_dir = Path(input_path)
    if not input_dir.exists():
        logger.error(f"Input path does not exist: {input_path}")
        return

    # 初始化组件
    chunker = DocumentChunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    embedder = EmbeddingGenerator(model_name="local")
    store = VectorStore(path=output_path)

    await embedder.load()
    await store.load()

    # 读取并分块所有文档
    md_files = list(input_dir.glob("**/*.md"))
    logger.info(f"Found {len(md_files)} markdown files")

    all_chunks = []
    for md_file in md_files:
        try:
            with open(md_file, encoding="utf-8") as f:
                content = f.read()
            chunks = chunker.chunk(content, source=str(md_file))
            all_chunks.extend(chunks)
            logger.info(f"  {md_file.name}: {len(chunks)} chunks")
        except Exception as e:
            logger.warning(f"  Failed to process {md_file}: {e}")

    logger.info(f"Total chunks: {len(all_chunks)}")

    # 批量生成 embedding
    logger.info("Generating embeddings...")
    for i in range(0, len(all_chunks), batch_size):
        batch = all_chunks[i : i + batch_size]
        texts = [c["content"] for c in batch]
        embeddings = await embedder.embed_texts(texts)
        await store.add_documents(batch, embeddings)
        logger.info(f"  Processed {min(i + batch_size, len(all_chunks))}/{len(all_chunks)}")

    # 保存索引
    await store.save()
    logger.info(f"Index saved to {output_path}")
    logger.info(f"Total vectors: {store.count()}")


def main():
    parser = argparse.ArgumentParser(description="Build vector index from documents")
    parser.add_argument("--input", required=True, help="Input directory path")
    parser.add_argument("--output", required=True, help="Output vector store path")
    parser.add_argument("--chunk-size", type=int, default=1000)
    parser.add_argument("--chunk-overlap", type=int, default=200)
    parser.add_argument("--batch-size", type=int, default=32)
    args = parser.parse_args()

    asyncio.run(
        build_index(
            input_path=args.input,
            output_path=args.output,
            chunk_size=args.chunk_size,
            chunk_overlap=args.chunk_overlap,
            batch_size=args.batch_size,
        )
    )


if __name__ == "__main__":
    main()
