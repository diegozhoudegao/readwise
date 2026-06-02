# Readwise → Anki Flashcard Bot 设计文档

## 概述

一个单容器 Docker 应用，将 Readwise 中的读书高亮自动转换为 Anki 闪卡，支持 GPT-4o Mini 智能生成问答对。

## 技术栈

- **运行时:** Python 3.12 (alpine)
- **数据库:** SQLite (状态持久化)
- **Web 服务器:** Caddy (提供 Web UI + 反向代理)
- **前端:** HTMX (无框架 SPA)
- **LLM:** OpenAI GPT-4o Mini
- **Anki 集成:** Anki-Connect plugin (localhost:8765)

## 架构

```
┌──────────────────────────────────────────────────────┐
│  Docker Container                                    │
│                                                      │
│  Caddy (:8080)  ──►  HTMX Web UI (index.html)       │
│                   ◄──  API (app.py)                  │
│                                                      │
│  Python Worker                                       │
│    ├─ ReadwiseClient  → 拉取 highlights              │
│    ├─ LLMGenerator    → GPT-4o Mini生成问答          │
│    ├─ AnkiConnector  → 通过 Anki-Connect 写卡        │
│    ├─ Scheduler      → 每日定时 cron                 │
│    └─ SQLite         → state.db (去重/历史)          │
│                                                      │
│  state.db  (同步状态、卡片hash、操作日志)             │
└──────────────────────────────────────────────────────┘
         │
         ▼
  Anki Desktop (localhost:8765)
```

## 核心功能

### 1. Readwise 同步
- 调用 Readwise API 获取 highlights
- 支持分页，自动翻页获取所有未同步内容
- 记录同步进度 (last_synced_id)

### 2. 卡片生成 (GPT-4o Mini)
- 每个 highlight 生成 1-3 张问答卡片
- Prompt 模板: "Based on this highlight from {book_title}: '{highlight}'. Generate {n} Q&A flashcards that test understanding. Format: Q: ... A: ..."
- 去重: 计算 highlight 内容 hash，已存在则跳过

### 3. Anki-Connect 注入
- 默认 deck: `Readwise/{book_title}`
- 卡片模板: 正面 (问题) / 背面 (答案 + 原文来源)
- 字段: `Front`, `Back`, `Source`, `Book`, `Tags`

### 4. 定时同步
- 每日 UTC 0 点自动执行 (可通过环境变量配置)
- 也可以手动触发: `docker exec <container> python -m app sync`

### 5. Web UI
- Dashboard: 上次同步时间、总卡片数、同步状态
- 手动触发按钮
- 最近 20 条操作日志
- 配置: Readwise token, OpenAI key, Anki deck 前缀

## 数据模型

### state.db

```sql
CREATE TABLE sync_state (
    id INTEGER PRIMARY KEY,
    last_synced_highlight_id INTEGER,
    last_sync_time DATETIME,
    total_cards_created INTEGER DEFAULT 0
);

CREATE TABLE card_hashes (
    id INTEGER PRIMARY KEY,
    highlight_hash TEXT UNIQUE,
    anki_card_id INTEGER,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE operation_log (
    id INTEGER PRIMARY KEY,
    operation TEXT,
    book_title TEXT,
    cards_created INTEGER,
    status TEXT,
    error_message TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE config (
    key TEXT PRIMARY KEY,
    value TEXT
);
```

## 环境变量

| 变量 | 说明 | 必填 |
|------|------|------|
| READWISE_API_TOKEN | Readwise API token | 是 |
| OPENAI_API_KEY | OpenAI API key | 是 |
| ANKI_DECK_PREFIX | Deck 前缀，默认 `Readwise` | 否 |
| SYNC_CRON | Cron 表达式，默认 `0 0 * * *` | 否 |
| ANKI_CONNECT_URL | Anki-Connect URL，默认 `http://localhost:8765` | 否 |

## 文件结构

```
readwise-anki-bot/
├── Dockerfile
├── docker-compose.yml
├── app/
│   ├── __init__.py
│   ├── main.py              # Caddy + app 启动脚本
│   ├── api.py               # FastAPI routes (HTMX 渲染)
│   ├── readwise_client.py   # Readwise API
│   ├── card_generator.py    # GPT-4o Mini 生成逻辑
│   ├── anki_connector.py    # Anki-Connect 调用
│   ├── scheduler.py        # Cron 调度
│   ├── database.py          # SQLite 操作
│   └── models.py            # Pydantic models
├── web/
│   ├── index.html           # HTMX 单页应用
│   └── static/
│       └── style.css
├── state.db                 # SQLite 数据库 (volume 持久化)
├── requirements.txt
└── README.md
```

## 错误处理

- Readwise API 失败: 重试 3 次，指数退避
- LLM 生成失败: 跳过该 highlight，记录日志，继续处理下一个
- Anki-Connect 失败: 批量写入失败时单张重试，最终失败则记录但不阻塞其他卡片
- 网络超时: 统一 30 秒超时

## 安全考虑

- 所有敏感配置通过环境变量注入，不写入代码
- SQLite 数据库通过 volume 持久化，宿主机不可见
- Caddy 默认仅监听 localhost，对外不暴露端口 (需映射:8080)
