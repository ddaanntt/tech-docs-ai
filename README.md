# Tech-Docs-AI 🤖📚

基于 MiMo 大模型的**技术文档智能问答系统**。自动抓取、索引技术文档，提供精准的 RAG 检索增强问答。

## 核心特性

- 🔍 **智能文档抓取** — 支持 MDN、官方文档、GitHub Wiki 等多源抓取
- 📐 **语义分块** — 基于文档结构的智能切片，保留上下文完整性
- 🧠 **向量检索** — FAISS/ChromaDB 双引擎，支持混合检索（语义 + 关键词）
- 🤖 **MiMo 深度推理** — 利用 MiMo-V2.5-Pro 的长上下文能力处理复杂技术问答
- 💬 **多轮对话** — 上下文感知的连续问答，支持引用溯源
- 📊 **用量监控** — Token 消耗追踪、缓存命中率统计
- 🐳 **一键部署** — Docker Compose 开箱即用

## 架构

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│  Web UI      │────▶│  API Server  │────▶│  MiMo API    │
│  (Next.js)   │     │  (FastAPI)   │     │  (推理引擎)   │
└──────────────┘     └──────┬───────┘     └──────────────┘
                            │
                     ┌──────┴───────┐
                     │  RAG Engine  │
                     │  ┌─────────┐ │
                     │  │ Retriever│ │
                     │  └────┬────┘ │
                     │  ┌────┴────┐ │
                     │  │ Vector  │ │
                     │  │  Store  │ │
                     │  └────┬────┘ │
                     │  ┌────┴────┐ │
                     │  │ Chunker │ │
                     │  └────┬────┘ │
                     │  ┌────┴────┐ │
                     │  │ Crawler │ │
                     │  └─────────┘ │
                     └──────────────┘
```

## 快速开始

### 环境要求

- Python 3.11+
- Node.js 20+（前端）
- MiMo API Key

### 安装

```bash
# 克隆项目
git clone https://github.com/ddaanntt/tech-docs-ai.git
cd tech-docs-ai

# 后端依赖
cd backend
pip install -r requirements.txt

# 前端依赖
cd ../frontend
npm install

# 配置环境变量
cp .env.example .env
# 编辑 .env 填入 MIMO_API_KEY
```

### 运行

```bash
# 启动后端
cd backend && uvicorn main:app --host 0.0.0.0 --port 8000

# 启动前端
cd frontend && npm run dev

# 或者 Docker 一键启动
docker-compose up -d
```

### 抓取文档并建立索引

```bash
# 抓取指定文档源
python -m crawler.run --source mdn --topic "javascript/Promise" --depth 3

# 批量抓取
python -m crawler.run --config sources.yaml

# 建立向量索引
python -m indexer.build --input ./data/raw --output ./data/vectors
```

## 技术栈

| 层级 | 技术 | 说明 |
|------|------|------|
| 前端 | Next.js 14 + TailwindCSS | 流式响应 UI |
| 后端 | FastAPI + WebSocket | 异步高并发 |
| 爬虫 | Scrapy + BeautifulSoup | 多源文档抓取 |
| 分块 | LangChain TextSplitter | 语义感知切片 |
| 向量 | FAISS + ChromaDB | 双引擎混合检索 |
| 推理 | MiMo-V2.5-Pro | 长上下文深度推理 |
| 存储 | SQLite + Redis | 元数据 + 缓存 |
| 部署 | Docker Compose | 一键容器化 |

## Token 消耗预估

| 场景 | 单次 Token | 日均次数 | 月消耗 |
|------|-----------|---------|--------|
| 文档索引（embedding） | ~2,000 | 500 | 30M |
| 单轮问答 | ~5,000 | 100 | 15M |
| 多轮对话 | ~15,000 | 50 | 22.5M |
| 复杂分析 | ~50,000 | 10 | 15M |
| **合计** | | | **~82.5M/月** |

## 项目结构

```
tech-docs-ai/
├── backend/
│   ├── main.py              # FastAPI 入口
│   ├── api/
│   │   ├── chat.py          # 对话 API
│   │   ├── docs.py          # 文档管理 API
│   │   └── stats.py         # 用量统计 API
│   ├── core/
│   │   ├── rag_engine.py    # RAG 核心引擎
│   │   ├── retriever.py     # 混合检索器
│   │   ├── reranker.py      # 重排序模型
│   │   └── prompt.py        # Prompt 模板管理
│   ├── crawler/
│   │   ├── base.py          # 爬虫基类
│   │   ├── mdn.py           # MDN 文档爬虫
│   │   ├── github.py        # GitHub Wiki 爬虫
│   │   └── run.py           # 爬虫入口
│   ├── indexer/
│   │   ├── chunker.py       # 语义分块器
│   │   ├── embedder.py      # Embedding 生成
│   │   ├── vector_store.py  # 向量存储
│   │   └── build.py         # 索引构建入口
│   ├── models/
│   │   ├── mimo_client.py   # MiMo API 客户端
│   │   └── token_tracker.py # Token 用量追踪
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── app/             # Next.js App Router
│   │   ├── components/      # UI 组件
│   │   └── lib/             # 工具函数
│   └── package.json
├── docker-compose.yml
├── Dockerfile.backend
├── Dockerfile.frontend
└── sources.yaml             # 文档源配置
```

## Roadmap

- [x] 核心 RAG 管线
- [x] MiMo API 集成
- [x] MDN 文档爬虫
- [ ] GitHub Wiki 爬虫
- [ ] 多语言支持（中/英/日）
- [ ] 对话历史持久化
- [ ] 知识图谱可视化
- [ ] API Rate Limiting
- [ ] 生产级部署方案

## License

MIT
