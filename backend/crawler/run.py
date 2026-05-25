"""
爬虫入口 — 批量抓取文档
"""

import argparse
import asyncio
import logging
from pathlib import Path

import yaml

from crawler.base import MDNCrawler, GitHubWikiCrawler

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def run_crawler(source_type: str, url: str, depth: int, output_dir: str):
    """运行爬虫"""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    # 选择爬虫
    if source_type == "mdn":
        crawler = MDNCrawler()
    elif source_type == "github":
        crawler = GitHubWikiCrawler()
    else:
        logger.error(f"Unknown source type: {source_type}")
        return

    try:
        logger.info(f"Crawling {source_type}: {url} (depth={depth})")
        documents = await crawler.crawl(url, depth=depth)
        logger.info(f"Crawled {len(documents)} documents")

        # 保存文档
        for doc in documents:
            file_path = output_path / f"{doc.content_hash}.md"
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(f"# {doc.title}\n\n")
                f.write(f"Source: {doc.url}\n")
                f.write(f"Hash: {doc.content_hash}\n\n")
                f.write("---\n\n")
                f.write(doc.content)
            logger.info(f"  Saved: {doc.title} ({len(doc.content)} chars)")

        logger.info(f"All documents saved to {output_dir}")

    finally:
        await crawler.close()


async def run_from_config(config_path: str, output_dir: str):
    """从配置文件批量运行"""
    with open(config_path) as f:
        config = yaml.safe_load(f)

    for source in config.get("sources", []):
        source_type = source.get("type", "auto")
        url = source["url"]
        depth = source.get("depth", 2)
        source_output = Path(output_dir) / source.get("name", "unknown")
        await run_crawler(source_type, url, depth, str(source_output))


def main():
    parser = argparse.ArgumentParser(description="Run document crawler")
    parser.add_argument("--source", choices=["mdn", "github"], help="Source type")
    parser.add_argument("--url", help="Starting URL")
    parser.add_argument("--depth", type=int, default=2, help="Crawl depth")
    parser.add_argument("--output", default="./data/raw", help="Output directory")
    parser.add_argument("--config", help="Config file path (YAML)")
    args = parser.parse_args()

    if args.config:
        asyncio.run(run_from_config(args.config, args.output))
    elif args.source and args.url:
        asyncio.run(run_crawler(args.source, args.url, args.depth, args.output))
    else:
        parser.error("Either --config or --source + --url required")


if __name__ == "__main__":
    main()
