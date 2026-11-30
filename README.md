# OntoL Admin Platform

LangChain/LangGraph 集群化智能知识图谱推理平台 — FastAPI + Memgraph + SQLite + ChromaDB + 自研图推理引擎。

## 架构总览

```
        ┌─────────────────────────────────┐
        │     浏览器 / API 客户端           │
        └──────────────┬──────────────────┘
                       │
        ┌──────────────▼──────────────────┐
        │  API 网关层 (gateway/)           │
        │  FastAPI + Jinja2 + SSE Stream   │
        └──────┬───────────────┬──────────┘
               │               │
    ┌──────────▼──────┐  ┌─────▼─────────────────┐
    │ Chat Agent      │  │ Upload Pipeline        │
    │ (ReAct + 10工具) │  │ (四步管线→Memgraph)     │
    └──┬──┬──┬───┬────┘  └───────────────────────┘
       │  │  │   │
       ▼  ▼  ▼   ▼
    ┌──────┐ ┌──────────┐ ┌──────────┐ ┌──────────────┐
    │Memgraph│ │ SQLite   │ │DeepSeek  │ │ 图推理引擎     │
    │图数据库 │ │ 本体+系统 │ │ LLM API  │ │ BFS 边中心推理 │
    └──────┘ └──────────┘ └──────────┘ └──────────────┘
```

## 快速开始

### 环境

- **Python 3.14** + Poetry 虚拟环境
- **Memgraph** 图数据库 (bolt://127.0.0.1:7687)
- **配置文件**: `config/.env`

### 启动

```bash
"$HOME/AppData/Local/pypoetry/Cache/virtualenvs/langgraph-cluster-9zMcaQV9-py3.14/Scripts/uvicorn.exe" gateway.app:app --host 0.0.0.0 --port 8000
```

访问 `http://localhost:8000/`

开发环境固定使用 8000 端口。重启时先按端口查询并终止监听 PID，不按 `uvicorn.exe` 进程名批量终止。当前 `windows重启脚本.sh` 含按进程名兜底终止逻辑，修正前不要用于规范化重启。

`/v1/search`、`/v1/fuzzy-search`、`/v1/expand`、`/v1/reason` 需要 `X-Ontol-API-Key`（服务端配置 `HARNESS_API_KEY`）或有效系统 Bearer JWT。`/api/*` 与 `/v1/*` 默认按来源 IP 每分钟限流 60 次；Redis 不可用时使用单进程内存计数。

导航栏为顶部横向一级菜单，子项在所属栏目下拉展示；窄屏允许导航换行。菜单从服务端动态加载，显示与否不代替 API 权限校验。后台壳页 `/scene-chat-custom` 使用 HttpOnly 登录 Cookie；独立内容页 `/scene-chat-custom/page?tree_id={scene_id}` 免登录，可由外部流程直接打开。应用默认白色主题，已保存的深色偏好继续生效。

## 页面导航

| 页面 | URL | 说明 |
|------|-----|------|
| 首页 | `/` | 本体数据治理质量工作台：结构完整性、关联一致性、唯一性、时效性与覆盖率预检；正式发布门禁见 `/governance` |
| AI 对话 | `/chat` | 多轮对话 + SSE 流式 + 场景绑定 |
| 本体语义 | `/ontology-template` | 本体模型/字段管理 |
| 本体资产 | `/domain-model` | 实体树、下游特征本体及字段管理；画布选中特征后在右侧查看和编辑 |
| 本体建模 | `/ontology` | ReactFlow 图编辑 + 场景管理 + AI 对话面板 |
| 视图模式 | `/view-model` | ReactFlow 只读图可视化 |
| 沙盘推演 | `/sandbox-wargame` | 图编辑 + 推理机推演 |
| 沙盘推演副本 | `/sandbox-wargame-copy-forward-chain` | 独立副本页 |
| 推理机控制台 | `/reasoning` | 选起点 + 配规则 + 实时日志 |
| 文件上传 | `/upload` | 上传 + AI 本体解析 + 图导入 |
| 数据管道 | `/data-pipeline` | 二维表拖拽排序看板 |
| 数据管道编排 | `/task-flow` | ReactFlow 编排画布 |
| MCP 管理 | `/mcp-manage` | 数据管理下的 MCP 服务登记、连通性测试、工具发现、显式授权与审计；Agent 仅调用已授权工具 |
| 系统管理 | `/sys/*` | 用户/角色/权限/菜单/部门/日志 |
| 运行日志中心 | `/runtime-logs` | 系统管理下的智能体步骤、聊天历史和推理机运行分析 |
| LLM 配置 | `/llm-config` | 模型配置 CRUD |
| 场景配置 | `/prompt-manager` | 默认分类树 + 分类过滤场景列表；`?step=1/2/3` 进入单场景三步向导（选择实体 / 配置提示词 / 填写场景信息） |
| 定制化页面 | `/scene-chat-custom?tree_id={scene_id}` | 场景专属正式对话页面；左侧选择场景，右侧 iframe 加载独立页面 |
| 场景独立内容页 | `/scene-chat-custom/page?tree_id={scene_id}` | 免登录访问；`tree_id` 必填，无效场景或缺少独立页面时返回 404 |

## 项目结构

```
project-root/
├── gateway/                # FastAPI 网关 (app.py 入口)
│   ├── routes/             # 路由层 (15 个路由文件)
│   └── middleware/         # 鉴权/日志/限流
├── business/               # 业务逻辑层
│   ├── reasoning/          # 图推理机引擎
│   │   ├── step0_check.py  #   Step 0: 种子校验
│   │   ├── step1_clone.py  #   Step 1: 克隆·建边·继承
│   │   ├── step2_reason.py #   Step 2: 边中心 BFS 推理
│   │   └── graph_ops.py    #   底层图操作
│   ├── upload/             # 文件上传 & AI 实体解析
│   ├── chat/               # 对话元数据管理
│   ├── mcp/                # MCP 服务管理、连接适配、工具授权与审计
│   ├── runtime_log/        # 通用运行日志：采集、脱敏、查询与汇总
│   ├── security/           # JWT 认证 + RBAC
│   ├── dataPipeline/       # 数据管道编排
│   ├── sandbox_wargame/    # 沙盘推演
│   ├── ontology/           # 本体类型加载器
│   ├── quality/            # 数据质量分析
│   ├── audit/              # 审核记录
│   ├── llm_manage/         # LLM 统一入口
│   ├── prompts/            # 跨域共享提示词
│   └── tool/               # 通用工具集
├── capabilities/           # 能力层
│   ├── agents/             # ChatAgent (ReAct + 10工具)
│   ├── memory/             # Memgraph 图记忆
│   └── models/             # 模型配置
├── infrastructure/         # 基础设施
│   ├── db/                 # SQLite 双库 (ontol.db + ontol_sys.db)
│   └── graph/              # Memgraph 驱动
├── webAPP/                 # 前端资源
│   ├── templates/          # Jinja2 模板 (25 个页面)
│   ├── tool/               # 前端工具集
│   └── static/             # 静态资源
├── config/                 # 统一配置 (.env + settings.py + models.yaml)
├── tests/                  # 测试
└── scripts/                # 运维脚本
```

## 核心特性

### 图推理机 (Reasoning Engine)

自研图推理引擎。**大模型**建关系 + PathFinder 过滤路径 → **推理机**调用 DSL 翻译器拿结果并修改数据状态 → **DSL** 作为独立语言翻译器执行。

**三步流水线**:

```
Step 0: 种子校验 → Step 1: 克隆·建边·继承 → Step 2: 边中心 BFS 推理
```

**Step 2 边中心推理** — 每条边独立计算六步:

```
① 源节点 precondition → ② 源节点 execution
③ 边 condition           → ④ 边 execution
⑤ 目标节点 precondition  → ⑥ 目标节点 execution
🎯 产出 edge_card: {source, relation, target}
```

- BFS 层级展开：先算完 1 级边，目标入队，再算 2 级边
- 边去重（同一条边只算一次），节点可被多条路径重复计算
- precondition 失败 / DSL 报错 → 级联阻断下游(04)

### 文件上传 & AI 本体解析

上传文档 → LLM 四步管线自动构建知识图谱：

```
Step 1: 实体识别+关系提取 → Step 2: 图谱构建+边属性
Step 3: 属性填写+业务模板  → Step 4: 审查入库+审计
```

支持 11 种 M_* 本体类型 + 12 种 R_* 关系类型。

### RBAC 权限体系

6 种角色 (SUPER_ADMIN/ADMIN/MANAGER/EMPLOYEE/AUDITOR/GUEST)，16 组权限 code，JWT 鉴权。

### 沙盘推演 & 副本空间

- ReactFlow 图编辑 + 推理推演
- 副本空间隔离 (copy_version)，推理不触碰原始数据
- 推演对齐：副本↔原始图双向同步

### 本体向量检索

`business.ontology.searchOntology()` 可从 ChromaDB 检索 Memgraph 原始节点，返回 `snowflake_id` 用于回查图详情。索引变更后执行 `python -m scripts.rebuild_ontology_index` 全量重建。当前 Agent 图搜索与 `/v1/fuzzy-search` 仍直接查 Memgraph，图 CRUD 尚未自动同步 Chroma；完整现状与限制见 [本体检索与图接口架构](docs/rag-and-graph-api-architecture.md)。

### 离线交付

执行 `scripts/package-docker-image.ps1` 会重新构建应用镜像，并将当前工作区的 `ontol.db`、`ontol_sys.db`、Chroma SQLite 与向量段文件、上传文件纳入桌面生成的时间戳 tar。Memgraph、Redis、密钥与 Chroma 默认 embedding 模型缓存不在应用镜像内，需由目标环境准备；模型缓存缺失时首次向量检索可能需要下载。

## 技术栈

| 组件 | 技术 |
|------|------|
| Web 框架 | FastAPI + Uvicorn + Jinja2 |
| AI 编排 | LangChain 0.3 + LangGraph 0.3 |
| LLM | DeepSeek / Anthropic / OpenAI |
| MCP | langchain-mcp-adapters + MCP SDK（SSE / Streamable HTTP / Stdio） |
| 图数据库 | Memgraph (Bolt协议, openCypher) |
| 关系型数据库 | SQLite 双库 (ontol.db + ontol_sys.db) |
| 向量数据库 | ChromaDB 本地持久化 |
| API 限流 | Redis 滑动窗口，故障时进程内降级 |
| 日志 | structlog |
| 前端 | ReactFlow + Alpine.js + jQuery + Grid.js + FrappeCharts |
| 部署 | Docker + Kubernetes |

## 文档

- **编码规范**: [CLAUDE.md](CLAUDE.md)
- **架构设计**: [ARCHITECTURE.md](ARCHITECTURE.md)
- **系统字段与本体资产规范**: [docs/domain-feature-ontology-standard.md](docs/domain-feature-ontology-standard.md)
- **本体检索与图接口架构**: [docs/rag-and-graph-api-architecture.md](docs/rag-and-graph-api-architecture.md)
- **本体治理规范**: [business/governance/GOVERNANCE_PRODUCT_SPEC.md](business/governance/GOVERNANCE_PRODUCT_SPEC.md)
- **业务模块内部接口规范**: [docs/module-interface-standard.md](docs/module-interface-standard.md)
- **表结构**: [DB_SCHEMA.md](DB_SCHEMA.md)
- **运行日志架构**: [business/runtime_log/RUNTIME_LOG_ARCHITECTURE.md](business/runtime_log/RUNTIME_LOG_ARCHITECTURE.md)
- **MCP 架构约束**: [ARCHITECTURE.md](ARCHITECTURE.md#24c-mcp-服务管理与-agent-工具注入契约)
- **场景定制化页面架构**: [business/scene_chat_test/SCENE_CUSTOM_PAGE_ARCHITECTURE.md](business/scene_chat_test/SCENE_CUSTOM_PAGE_ARCHITECTURE.md)
- **推理引擎逻辑**: [business/reasoning/REASONING_ENGINE_LOGIC.md](business/reasoning/REASONING_ENGINE_LOGIC.md)
- **固定边链动态数据源**: [business/reasoning/forward_reason/forward_target_chain_reason/REASONING_LOGIC.md](business/reasoning/forward_reason/forward_target_chain_reason/REASONING_LOGIC.md)
- **图种子数据**: [DB_seed_graph_data.md](DB_seed_graph_data.md)
- **SQLite 种子数据**: [DB_seed_sqlite_data.md](DB_seed_sqlite_data.md)
