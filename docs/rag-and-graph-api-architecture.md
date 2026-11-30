# 本体检索与图接口架构

本文记录当前实现。图推理与本体资产规则仍以 [ARCHITECTURE.md](../ARCHITECTURE.md) 为准。

## 数据与调用路径

```text
Memgraph 原始节点 (copy_version 为空，带 snowflake_id)
  -> business.ontology.onto_index_service.rebuildIndex()
  -> ChromaDB ontol_ontology_knowledge
  -> business.ontology.searchOntology(keyword)
  -> [{snowflake_id, name, ont_type, distance, similarity, ...}]
  -> 调用方按 snowflake_id 查询 Memgraph 详情

HTTP /v1/search、/v1/fuzzy-search、/v1/expand、/v1/reason
  -> 来源 IP 限流 -> 图接口密钥或有效 Bearer JWT -> DeepseekHarnessService
  -> 现有 Agent 图工具 / 图推理能力 -> Memgraph
```

`/v1/search` 和 `/v1/fuzzy-search` 当前复用 Agent 的 Memgraph 查询工具，**没有调用 ChromaDB**。`searchOntology()` 是可用的 Python 检索能力；现有 Agent 工具也尚未将它接入模糊查询流程。图节点 CRUD 目前没有自动调用 `syncNode()` / `deleteNode()`；图数据变化后须执行全量重建，避免索引过期。不要把已建索引等同于端到端 Agent RAG 已接通。

## 索引生命周期

| 环节 | 当前行为 |
|------|----------|
| 数据源 | Memgraph 原始节点；过滤推理副本和无 `snowflake_id` 的节点 |
| 向量文本 | `name` 重复一次，加上 `synonym`、`queryVariant`、`code`、`description`、`ont_type` |
| 索引 ID | `snowflake_id` 转字符串；元数据保留原始 ID 和名称等字段 |
| 单节点操作 | `syncNode()` upsert、`deleteNode()` 删除；失败记录日志，不自动重试 |
| 全量重建 | 按 `snowflake_id` 每页读取 500 个节点，在临时 collection 中分批写入并核对数量，随后将旧 collection 改名备份、临时 collection 改为正式名称，最后删除备份 |
| 失败 | 图读取或临时 collection 写入失败时，正式 collection 不被改写；切换阶段会尝试恢复旧名称 |
| 检索 | `searchOntology()` 调用 Chroma 向量查询；查询失败记录日志并返回空列表 |

Chroma 默认 embedding 为本地缓存的 `all-MiniLM-L6-v2`。首次执行索引写入或文本检索可能需要下载模型。collection 改名是分步操作，并非跨进程原子事务；多实例同时重建或在切换瞬间创建同名 collection 尚无协调机制。当前重建命令：

```powershell
<venv>\Scripts\python.exe -m scripts.rebuild_ontology_index
```

命令打印 `indexed`、`collection_count` 和样本 `search_results`。这三个值只验证当前索引及一次查询，不表示 Agent 已接入 Chroma。

## 入口安全与限流

`gateway/app.py` 的请求顺序是日志中间件、限流中间件、认证中间件、路由。限流先于 `/api/*` 的 JWT 鉴权，因此无效或缺失令牌的请求也计数。`/v1/*` 在路由依赖中校验独立 `X-Ontol-API-Key`（`HARNESS_API_KEY`）或有效且账号仍启用的系统 Bearer JWT；未配置密钥时只能使用 Bearer JWT。页面 Cookie 不作为 `/v1` 的凭证。

限流覆盖 `/api/*` 和 `/v1/*`，按来源 IP 计算每分钟滑动窗口；`/api/v1/health` 与 `/api/v1/ready` 豁免。Redis 可用时通过 Lua 脚本原子计数，Redis 不可用时使用单进程内存计数，超限返回 HTTP 429 和 `Retry-After: 60`。内存降级不能跨进程或跨容器共享配额；多实例部署需要可用的共享 Redis。配置项为 `RATE_LIMIT_PER_MINUTE`，设置为 0 或负数会关闭该限流器。

## 数据交付边界

- Git 跟踪 `ontol.db`、`ontol_sys.db`、`chroma.sqlite3` 和 Chroma 向量段文件；提交前对 SQLite WAL 做检查点并执行 `PRAGMA quick_check`。`*-wal`、`*-shm`、`.coverage` 不作为交付数据。
- `scripts/package-docker-image.ps1` 每次重建镜像。`scripts/snapshot-local-data.py` 对三个 SQLite 主库做一致性备份，并复制 Chroma 其他文件及上传文件；离线 Dockerfile 将这些快照覆盖到应用镜像。Docker 数据以打包时的工作区为准。
- Memgraph、Redis 及其数据不在应用镜像内；`config/.env` 和密钥也不在镜像内。运行期新增 SQLite/Chroma 数据若需跨容器重建保留，应挂载持久化目录。
- Docker 镜像目前不包含 Chroma 默认 embedding 模型的用户缓存。目标机完全离线时，首次文本向量检索可能因模型缺失而失败；离线检索交付需单独解决模型缓存的打包与路径配置。
