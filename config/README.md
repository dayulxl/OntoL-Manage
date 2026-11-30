# config/ — 统一配置目录

所有项目配置集中在此目录，不散落各处。

## 目录结构

```
config/
├── .env               # 环境变量（密钥/连接/日志级别）— 不提交 git
├── .env.example       # 环境变量模板 — 提交 git，不含真实密钥
├── settings.py        # Pydantic Settings 类 — 字段定义 + 默认值
├── models.yaml        # LLM 模型注册表 — 7 种模型类型（LLM/Embedding/Vision...）
├── mcp_servers.json   # MCP 服务器列表 — 可选，不存在时跳过
└── README.md          # 本文件
```

## 各文件说明

### .env — 环境变量

运行时配置，通过 `pydantic-settings` 自动加载。**包含真实 API Key，已在 `.gitignore` 中排除，不可提交 git。**

| 变量 | 说明 | 示例 |
|------|------|------|
| `DEBUG` | 调试模式开关 | `true` / `false` |
| `CORS_ORIGINS` | 跨域白名单 | `["*"]` |
| `ANTHROPIC_API_KEY` | Claude API 密钥 | `sk-ant-...` |
| `OPENAI_API_KEY` | OpenAI API 密钥 | `sk-...` |
| `CUSTOM_LLM_BASE_URL` | 自定义 LLM 地址（内网部署填内网地址） | `http://192.168.1.100:8080/v1` |
| `CUSTOM_LLM_API_KEY` | 自定义 LLM 密钥 | `sk-...` |
| `HARNESS_API_KEY` | `/v1/*` 图接口独立密钥；未配置时只接受有效 Bearer JWT | 自行生成的随机密钥 |
| `RATE_LIMIT_PER_MINUTE` | `/api/*`、`/v1/*` 每来源 IP 的 60 秒请求上限；非正数关闭 | `60` |
| `REDIS_URI` | 共享限流与缓存；不可用时限流仅在单进程内有效 | `redis://127.0.0.1:6379/0` |
| `NEO4J_URI` | Memgraph Bolt 连接地址 | `bolt://127.0.0.1:7687` |
| `NEO4J_USER` | 图数据库用户名 | |
| `NEO4J_PASSWORD` | 图数据库密码 | |
| `LOG_LEVEL` | 日志级别 | `INFO` / `DEBUG` / `WARNING` |

> **内网部署注意**：`CUSTOM_LLM_BASE_URL` 必须指向内网 LLM 服务（llama.cpp / vLLM / OLLAMA），外网 API 不可用。

### .env.example — 环境变量模板

`.env` 的副本，**不含真实密钥**，提交 git 供新成员参考。部署时复制为 `.env` 并填入真实值：

```bash
cp config/.env.example config/.env
# 然后编辑 config/.env，填入真实密钥和地址
```

### settings.py — Pydantic 配置类

定义所有配置字段的名称、类型、默认值。通过 `get_settings()` 全局单例获取。

```python
from config.settings import get_settings

settings = get_settings()
settings.debug          # → True
settings.neo4j_uri      # → "bolt://127.0.0.1:7687"
settings.log_level      # → "INFO"
```

**新增配置项**：在 `Settings` 类中加字段即可，Pydantic 自动从 `.env` 读取同名环境变量。

### models.yaml — 模型注册表

7 种模型类型的注册定义：

| 类型 | 用途 | 提供商 |
|------|------|--------|
| `llm` | 大语言模型 | anthropic / openai / custom / llama_cpp |
| `embedding` | 向量化模型 | openai / anthropic / custom / llama_cpp |
| `reranker` | 重排序模型 | custom |
| `tts` | 文字转语音 | openai |
| `stt` | 语音转文字 | openai |
| `vision` | 多模态视觉 | anthropic / openai |
| `image` | 图片生成 | openai |

每个提供商支持多个具体模型，各自可配置 `temperature` / `max_tokens` / `top_p` 等参数。

### mcp_servers.json — MCP 服务器列表

MCP (Model Context Protocol) 多服务器连接定义。格式：

```json
{
  "servers": {
    "my-server": {
      "transport": "sse",
      "url": "http://localhost:3001/sse",
      "enabled": true
    }
  }
}
```

文件不存在时自动跳过，不报错。

## 规则

- ✅ 所有配置项放此目录，禁止在其他目录另行建配置
- ✅ `config/.env` 在 `.gitignore` 中，禁止提交真实密钥
- ✅ `.env.example` / `.py` / `.yaml` / `.json`（不含密钥）正常提交
- ✅ 新增配置项优先用 `.env` 环境变量 + `settings.py` 字段，其次用独立 yaml/json 文件
- ✅ 数据库路径统一通过 `from config.settings import get_db_path` 获取，各模块不得硬编码
