# ARCHITECTURE.md — 架构约束

> **定位**: 本文档定义全局性架构规则与跨层约束。各层的实现细节、编码规范、接口契约见各自模块文档（如 DSL 模块见 [DSL_ARCHITECTURE.md](business/ontoL_languages_dsl/DSL_ARCHITECTURE.md)）。

**版本**: 6.4.5 | **更新**: 2026-10-14

**主题**: 场景与 MCP 边界 + 图接口保护 + 系统字段编码契约

---

## 1. 架构总览与硬性约束

### 1.1 五层模型

```
                    common/contracts/
               (GraphExtension + GraphStateBase)
                  ↗                    ↖
       (协议校验) │                      │ (继承实现)
                 │                      │
gateway/ ──► orchestrator/          business/
                │    │                  │
                │    └──► REGISTRY ────►│  (显式注册)
                │                       │
                ▼                       ▼
         capabilities/ ◄───────────────┘
                │
                ▼
        infrastructure/
```

**隔离核心**: 对 LangGraph 工作流，`common/contracts/GraphExtension` 是 `orchestrator` 与业务图的交集；对业务模块协作，调用方只依赖目标模块 `__init__.py` 管理的内部交互接口。两类边界分别适用，不可混用。

### 1.1a 三层业务数据体系

```
┌─ SQLite ontol_model (本体模板 — 通用技术字段) ───────────────────────┐
│  M_ROOT (实体根)   → ontoL_ont_type/ontoL_precondition/...            │
│  M_ENTITY (实体)   → 继承 M_ROOT 的系统预设字段                        │
│  M_BEHAVIOR (行为) → 继承 M_ROOT + ontoL_cost 等预设字段              │
│  R_ROOT (关系根)   → ontoL_condition/ontoL_execution/...             │
│  R_CONTAINS 等     → 继承 R_ROOT 的系统预设边属性                      │
├──────────────────────────────────────────────────────────────────────┤
│ SQLite ontol_domain_model (业务实例模板 — 通用业务字段)                │
│  火力发电厂  code=GB_T_4754-4411                                      │
│  ├─ 装机容量   VARCHAR   (ontol_domain_attr)         │
│  ├─ 燃料类型   VARCHAR                                                  │
│  └─ …            通过 ontol_model_id 继承预设字段，另有业务自定义字段   │
├──────────────────────────────────────────────────────────────────────┤
│ Memgraph 图数据库 (真正的业务对象 — 具体业务实例)                       │
│  Node: 华能XX火电厂                                                    │
│    name = "华能XX火电厂"     ont_type = M_ENTITY                        │
│    装机容量 = "2000MW"       燃料类型 = "煤炭"                          │
│    ontoL_verification_state = "0"   ontoL_source_type = "0"          │
│    ontoL_source_desc = ""                                            │
│                                                                       │
│  Edge: 华能XX火电厂 → 燃料供应链 (R_DEPENDS_ON)                        │
│    type = "R_DEPENDS_ON"                                                │
└───────────────────────────────────────────────────────────────────────┘

全自动导入数据流:
  文本文件 → LLM分类(ont_type + domain_type + domain_code)
  → resolve_domain_for_ont_type (匹配/创建业务实例模板)
  → LLM字段提取 (按本体字段+业务字段模板填写值)
  → sync_domain_fields_from_extraction (新字段→ontol_domain_attr)
  → import_to_graph (业务实例→Memgraph)
```

系统字段以 `ontoL_` 编码前缀识别。`M_ROOT`/`R_ROOT` 的预设字段继承到领域实体、特征本体后仍是系统字段；用户与 LLM 新增的自定义字段不得使用该前缀。同名无前缀字段不作为系统字段的兼容读取路径。完整产品规则见 [业务实体与特征本体规范](docs/domain-feature-ontology-standard.md)。

### 1.1b 本体资产基线与推理副本边界

```
SQLite 领域实体树                SQLite 特征本体树
ontol_domain_model               ontol_feature_model
M_ENTITY                         仅非 M_ENTITY
        │                                  │
        └────────── 生成本体 ──────────────┘
                           │
                           ▼
Memgraph 原始本体基线（copy_version 为空）
  实体: source_id = domain_model.id
  特征: source_id = feature_model.id
  同名允许并存，资产 source_id 才是增量生成身份键
                           │
                    推理机克隆
                           ▼
Memgraph 推理副本（copy_version 非空）
  source_id + copy_version 追溯原始节点/边
```

- “生成本体”必须串行执行：按原始资产 `source_id` 增量更新已生成节点/边，缺失时才创建；不得查询、匹配或改写副本。领域实体使用全量加载器，特征本体与字段通过服务层分页迭代至末页；只有读取完整资产集合后才清理失效的生成边。`template_id` 仅保留兼容映射，不能作为无溯源历史节点的自动认领条件。
- 原始边仅能连接两端 `copy_version` 为空的节点；推理副本不得被生成、场景选择和原始图编辑流程读取或写入。
- 原始节点的 `source_id` 为 SQLite 本体资产 UUID，原始边的 `source_id` 为稳定的资产关系键；副本节点/边的 `source_id` 始终为原始图元素的正整数 `snowflake_id`。资产或字段每次保存使其 `version` 单调加 1，原始图同步该版本。历史空溯源数据只能经可审计迁移回填，禁止按名称或 `template_id` 静默接管。
- `snowflake_id`、`source_id`、`copy_version` 是图定位和副本隔离使用的内部键。对应的预设属性使用 `ontoL_snowflake_id`、`ontoL_source_id`、`ontoL_copy_version` 等完整编码；图生成和副本复用时必须以实际图元素 ID 同步系统属性。推理规则、DSL、沙盘和图检索只按完整编码读取预设属性。
- 领域实体的父级链接由 `domain_parent_id + domain_parent_relation_type` 共同定义。后者必须显式为 `R_SUBCLASS_OF` 或 `R_CONTAINS`，没有默认推断；继承边方向为子→父，包含边方向为父→子。变更父级时必须同时提交关系类型。
- 本体资产记录属于持久化数据。启动、读取、页面刷新与图生成不允许重置、补齐或修改已有资产内容。旧表结构升级仅在全部历史关系值已合法时原样复制记录并校验数量；异常数据只能经明确的数据维护命令处理。
- `version` 是服务端管理字段：创建固定为 `1`，任何资产或字段写入在数据库端基于当前值原子递增；请求体、导入数据和 upsert 均不得指定或回写该值。
- 原始节点不由“生成本体”删除。资产的父子关系、实体归属或关系类型变更时，必须按原始边的稳定 `source_id` 重建或删除失效的**原始边**；不得删除节点，不得触碰副本节点或副本边。
- 场景实体选择只读取原始空间中 `M_ENTITY` 的领域实体实例。特征本体可用于绑定与过滤，但不属于场景实体集合。
- `/domain-model` 的左树只展示领域实体的 TBox/ABox 层级，特征本体只在实体关系图中作为下游节点出现。URL `tree_id` 控制左树及实体关系图的实体上下文；页面内当前选中资产 ID 控制右侧检查器。点击画布特征卡片更新右侧选中 ID 并重新请求详情，不改写 `tree_id`；编辑后重读详情并刷新关系图。
- 特征本体字段由 `gateway/routes/ontology_routes.py` 调用 `business/domain_model/feature_model.py`，持久化到 `ontol_feature_attr`。`POST /api/v1/feature-models` 在一次事务中创建本体、继承字段及 `custom_fields`；`PUT /api/v1/feature-models/{feature_id}/save` 在一次事务中保存基本信息和变化字段。驱动的 `execute_transaction_sync()` 保证整体提交或回滚，单字段 `/nodes` API 继续提供独立 CRUD。
- 字段配置分 `ontol_model_attr`、`ontol_domain_attr`、`ontol_feature_attr` 三层，分别由本体模板、实体资产、特征资产页面维护。三层共同支持类型、长度、小数位、必填、唯一、默认值、格式、说明和检查规则；本体模板表的检查规则列由启动迁移按需补齐。合同校验字段只写入两个指定特征资产，不自动复制到本体模板或领域实体。
- 页面卡片弹窗与右侧检查器提供完整字段配置；`ontoL_` 系统字段默认折叠且仅允许修改默认值。`idx_oaa_feature_code_active` 只约束未软删除记录的 `(feature_model_id, code)`，服务层写前检查用于提示，索引负责并发唯一性。写入成功后重读当前右侧详情并刷新关系图；用户名称等文本不得拼入内联 JavaScript，按钮事件通过资产或字段 ID 绑定。
- 单进程服务以 `business.domain_model.domain_service` 的异步锁串行化生成；扩展为多进程/多实例部署前，必须使用跨进程协调机制。协调元数据不属于业务本体图；若技术实现临时存入 Memgraph，必须带专用标签并被所有公共图读取、Schema 统计和质量扫描排除，且不得污染业务节点计数或图渲染。

### 1.1c 首页本体质量预检与正式发布门禁边界

```
浏览器首页 /、/quality
  └─► GET /api/v1/quality/report
        ├─► quality_routes._require_governance_view()
        │     └─ Bearer JWT + governance:view
        └─► quality.analyzer.analyze_all()
              ├─ ontol_model / ontol_model_attr      → 有效字段与继承覆盖
              ├─ ontol_model_scene / scene_prompt    → 关联一致性
              ├─ ontol_data_his                      → 业务变更时效性
              └─ 模型编码、字段编码                  → 唯一性与基础覆盖率
                    │
                    └─► QualityReport（评分、问题组、阻断数、详情表）
```

- 首页报告的 `quality_gate.scope` 固定为 `dashboard_precheck`。它是实时资产健康检查，不能作为发布审批或版本准入凭证。
- 预检中的孤儿属性与孤儿提示词为阻断项；存在阻断项时评分上限为 `59`，返回 `quality_gate.status=blocked` 与准确的 `blocking_count`，避免平均分掩盖数据完整性风险。
- 预检字段统计遵循本体继承规则：子模型同 `code` 字段覆盖父模型字段；`detail_tables` 的既有 `attr_count`、`system_attrs`、`custom_attrs`、`context` 字段必须兼容保留。
- 正式发布只使用 `/api/v1/governance/quality-gate`。该接口在不可变发布快照、已发布治理规则及全量图实例三个范围内执行校验，两类报告不得混用。

### 1.1d 图接口与本体检索边界

`/api/*` 和 `/v1/*` 请求先按来源 IP 限流，再进入鉴权。`/v1/*` 的路由依赖接受独立 `HARNESS_API_KEY` 或有效且账号启用的 Bearer JWT；默认不接受匿名请求。Redis 提供共享滑动窗口；连接不可用时限流降级为单进程内存状态。具体请求顺序、错误响应和配置见 [本体检索与图接口架构](docs/rag-and-graph-api-architecture.md)。

ChromaDB 的 `ontol_ontology_knowledge` 是 Memgraph 原始节点的可重建检索索引，`snowflake_id` 是回查图详情的键。当前 `searchOntology()` 可做向量检索，但 `/v1/search`、`/v1/fuzzy-search` 和现有 Agent 图搜索仍直接查询 Memgraph；节点 CRUD 也尚未自动更新 Chroma。图数据变更后须手动重建索引。SQLite 双库和 Chroma 数据随 Git 提交及离线 Docker 应用镜像交付；Memgraph、Redis 和密钥由目标环境提供。

### 1.2 项目目录结构

```
d:/langchain/                        # 项目根（Git 仓库根）
├── gateway/                          # API 网关层
│   ├── __init__.py
│   ├── app.py                        # FastAPI 应用入口
│   ├── GATEWAY.md                    # 网关层约束文档
│   ├── routes/                       # 路由定义
│   │   ├── __init__.py
│   │   ├── chat_routes.py             # 对话 SSE 流式 API（7步管道 + 动态提示词）
│   │   ├── langgraph_routes.py         # LangGraph 工作流 API
│   │   ├── page_routes.py              # Jinja2 页面路由 (51 条)
│   │   ├── ontology_routes.py          # 本体建模 + 场景 + 提示词 + 对话 + 图 CRUD + 副本管理
│   │   ├── datamanage_routes.py        # 数据源/动态API/内置代码/日志 管理
│   │   ├── task_routes.py              # 🆕 任务管理 CRUD API
│   │   ├── task_flow_routes.py           # 🆕 任务编排 API — GET/POST /task-flows/{task_id}
│   │   ├── project_routes.py           # 🆕 项目管理 CRUD API
│   │   ├── reasoning_routes.py         # 🆕 图推理机 SSE 流式接口
│   │   ├── quality_routes.py           # 🆕 本体质量预检 API（独立 JWT + governance:view 鉴权）
│   │   ├── governance_routes.py        # 🆕 本体治理 API (15 端点) — 发布快照/质量门禁/影响分析/受控规则/推理证据
│   │   ├── runtime_log_routes.py       # 🆕 运行日志查询 API — 运行/步骤/汇总/场景筛选，独立 JWT + runtime-log:view 鉴权
│   │   ├── mcp_routes.py               # 🆕 MCP 管理 API — 服务、发现、工具授权、审计，独立 JWT + mcp:* 鉴权
│   │   └── sys_routes.py               # 🆕 系统管理 API (54 端点)
│   ├── middleware/                   # 中间件
│   │   ├── __init__.py
│   │   ├── auth.py                   # /api/* JWT 鉴权；/v1/* 密钥校验位于 openai_routes.py
│   │   ├── logging.py                # 请求日志
│   │   └── rate_limiter.py           # /api/* 和 /v1/* 来源 IP 限流（Redis / 进程内降级）
│   ├── templates/                    # ⚠️ 遗留模板目录（14 页，page_routes.py 不使用）
│   │   ├── base.html
│   │   ├── components/navbar.html
│   │   └── pages/                    # chat/sandbox_wargame/upload/ontology/...
│   └── static/                       # 遗留静态资源
│       ├── css/main.css
│       ├── js-treeview.css
│       └── js-treeview.js
│
├── webAPP/                           # Web 前端（运行时 Jinja2 模板 + 静态资源）
│   ├── templates/                    # Jinja2 模板（page_routes.py 实际加载）
│   │   ├── components/
│   │   │   ├── navbar.html            # 导航栏组件（动态菜单加载，支持 dropdown）
│   │   │   ├── graph_sidebar.html     # 图编辑器侧边栏组件 (Jinja2 include)
│   │   │   ├── typeFilterCard/         # TypeFilterCard 组件（CSS + JS，含本体筛选 + 颜色图例共享函数）
│   │   │   ├── chatRightPanel/         # 🆕 通用右侧 AI 对话面板 CSS
│   │   │   ├── chat_right_panel.html   # 🆕 通用右侧 AI 对话面板 HTML（Jinja2 include，参数化标题+欢迎语+模型下拉）
│   │   │   ├── treeview/              # js-treeview 树导航
│   │   │   ├── treeSidebar/           # 🆕 通用左侧树组件
│   │   │   ├── grid/                  # Grid.js 表格组件 (gridjs.umd.js + grid.css 双模主题)
│   │   │   ├── i18n/                   # 🆕 国际化词汇表 (zh.html / en.html / i18n_vocab.html)
│   │   │   ├── alpine/               # 🆕 Alpine.js 通用组件 (alpineGrid.js + alpineForm.js + alpineGrid.css + alpinejs.min.js)
│   │   │   ├── picocss/              # Pico.css 轻量 CSS 框架
│   │   │   ├── FrappeCharts/          # Frappe Charts 图表库
│   │   │   ├── reactFlow/             # ReactFlow v11 图编辑器
│   │   │   └── jquery/               # jQuery
│   │   └── pages/                    # 业务页面（53 个模板）
│   │       ├── login.html              # 🆕 系统登录页 (独立模板，不含导航栏)
│   │       ├── chat.html              # AI 对话
│   │       ├── scene_type.html        # 场景配置默认页（左分类树 + 右侧场景列表）
│   │       ├── prompt_manager.html    # 单场景创建/修改三步向导
│   │       ├── ontology.html          # 原型模式（/ontology，本体建模子菜单，图可视化+CRUD）
│   │       ├── ontology_template.html # 本体语义（树形字段管理）
│   │       ├── domain_model.html      # 🆕 业务语义-领域（/domain-model，ontol_domain_attr 专属表）
│   │       ├── view_model.html        # 🆕 视图模式（/view-model，本体建模子菜单，ReactFlow 只读）
│   │       ├── sandbox_wargame.html   # 沙盘推演（ReactFlow+推理机+TypeFilterCard+图例+副本管理）
│   │       ├── sandbox_wargame_copy_forward_chain.html # 🆕 沙盘推演副本页（/sandbox-wargame-copy-forward-chain，?id= 副本模式，独立JS）
│   │       ├── upload.html            # 文件上传+AI解析+图导入
│   │       ├── datamanage.html        # 数据管理（卡片式）
│   │       ├── metadata.html          # 元数据管理
│   │       ├── dictionary.html        # 维度管理
│   │       ├── dynamic_api_manager.html  # 🆕 动态接口管理（/dynamic-api-manager，jQuery + 独立JS）
│   │       ├── llm_config.html        # LLM 模型配置
│   │       ├── reasoning_ui.html      # 🆕 推理机控制台
│   │       ├── runtime_logs.html       # 🆕 运行日志中心（系统管理）
│   │       ├── sys_users.html         # 🆕 用户管理 (RBAC)
│   │       ├── sys_roles.html         # 🆕 角色管理 (RBAC)
│   │       ├── sys_permissions.html   # 🆕 权限管理
│   │       ├── sys_menus.html         # 🆕 菜单管理 (树形)
│   │       ├── sys_depts.html         # 🆕 部门管理 (树形)
│   │       ├── sys_role_groups.html   # 🆕 角色组管理
│   │       ├── sys_oper_logs.html     # 🆕 操作日志 (只读)
│   │       ├── sys_login_logs.html    # 🆕 登录日志 (只读)
│   │       └── governance.html        # 🆕 本体治理（/governance，发布+门禁+影响+规则+证据五区工作台）
│   ├── sys/                              # 🆕 系统管理 JS 资源 (命名空间 Sys)
│   │   └── sys.js                        #   RBAC 体系通用 JS 接口 (Auth/Menu/User/Role/Perm/Dept/Log/Can)
│   ├── tool/                             # 前端工具框架 (js-treeview / Alpine / Pico / FrappeCharts)
│   │   ├── treeview/
│   │   ├── alpine/
│   │   ├── picocss/
│   │   └── FrappeCharts/
│   └── static/
│       └── js/
│           ├── graph_sidebar.js        # 🆕 共享侧边栏 JS（GraphSidebar — 本体字段缓存+边属性+分组渲染）
│           └── graph-layout.js        # 有向图布局引擎
│
├── orchestrator/                     # LangGraph 编排层（核心调度引擎）
│   ├── __init__.py
│   ├── ORCHESTRATOR.md
│   ├── graphs/
│   │   ├── __init__.py
│   │   └── base.py                   # BaseWorkflowGraph 抽象基类（实现 GraphExtension）
│   ├── state/
│   │   ├── __init__.py
│   │   ├── schema.py                 # GraphState TypedDict
│   │   └── manager.py                # StateManager (Postgres checkpoint)
│   ├── router/
│   │   ├── __init__.py
│   │   └── conditional_router.py     # ConditionalRouter
│   └── engine/
│       ├── __init__.py
│       ├── executor.py               # GraphExecutor (工作流注册·调度)
│       └── checkpoint.py             # PostgresSaver 工厂
│
├── capabilities/                     # LangChain 能力层（可复用 AI 单元）
│   ├── __init__.py
│   ├── CAPABILITIES.md
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── AGENTS.md
│   │   ├── base.py                   # BaseAgent 抽象类 (ReAct)
│   │   ├── api_chat_agent.py         # /api_chat Agent（搜图+过滤+推理，原图数据）
│   │   ├── chat_modify_onto_agent.py # /ontology Agent（直接改原始图）
│   │   └── sandbox_chat_agent.py     # /sandbox-wargame-copy-forward-chain Agent（副本空间）
│   ├── chains/
│   │   ├── __init__.py
│   │   └── CHAINS.md
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── TOOLS.md
│   │   ├── registry.py               # ToolRegistry（类级单例，MCP 兼容）
│   │   └── registry.py               # ToolRegistry（类级单例，MCP 兼容）
│   ├── prompts/
│   │   ├── __init__.py
│   │   ├── PROMPTS.md
│   │   ├── registry.py               # PromptRegistry（文件加载 + 热更新）
│   │   ├── agents/                   # Agent 提示词 (.txt)
│   │   │   ├── coding.txt
│   │   │   ├── master.txt
│   │   │   ├── research.txt
│   │   │   ├── route_planning.txt
│   │   │   └── strike_decision.txt
│   │   └── chains/                   # Chain 模板 (.txt)
│   │       ├── rag.txt
│   │       └── summary.txt
│   ├── memory/
│   │   ├── __init__.py
│   │   ├── MEMORY.md
│   │   └── graph_memory.py           # GraphMemory（Memgraph/Neo4j 知识图谱）
│   ├── models/
│   │   ├── __init__.py
│   │   ├── MODELS.md
│   │   ├── interfaces.py             # ModelInterface 抽象
│   │   ├── factory.py                # ModelFactory（按类型+名称路由）
│   │   └── models.yaml               # 模型配置
│   └── graph_reasoner/              # 图推理引擎 — 推理机协调者
│       ├── GRAPH_REASONER.md
│       ├── core/                     # 推理核心（待实现）
│       ├── actions/                  # 推理动作（待实现）
│       ├── translators/              # 本体查询翻译器（待实现）
│       └── versioning/               # 版本管理（待实现）
│
├── business/                         # 业务域层
│   ├── __init__.py
│   ├── BUSINESS.md
│   ├── governance/                   # 🆕 本体治理业务域 — 发布基线 / 质量门禁 / 受控规则 / 推理证据
│   │   ├── __init__.py               #   统一出口：21 个公开能力（发布·门禁·规则·影响·证据）
│   │   ├── governance_service.py     #   治理服务：快照冻结与校验和、门禁三合一、规则白名单解释器、证据链
│   │   └── GOVERNANCE_PRODUCT_SPEC.md #  治理产品与设计规范
│   ├── mcp/                          # 🆕 MCP 域 — 服务管理、协议会话、工具适配与凭据加密
│   │   ├── management_service.py      #   服务登记/发现/工具授权/归档审计/安全校验
│   │   ├── client.py                  #   多服务连接与 Agent 单次运行生命周期
│   │   ├── session.py                 #   SSE / Streamable HTTP / Stdio 会话及超时重试
│   │   ├── tools.py                   #   MCP → LangChain 工具适配、名前缀与授权过滤
│   │   └── crypto.py                  #   请求头与环境变量凭据加密
│   ├── api/                         # 历史兼容聚合层；不作为新增模块交互入口
│   │   └── __init__.py
│   ├── dynamic_constant/             # 🆕 动态常量层 — 系统运行时不变的配置常量集中管理
│   │   ├── __init__.py               #   统一 re-export
│   │   ├── attr_data_type_const.py     #   字段数据类型编码常量（全系统唯一入口）
│   │   ├── source_data_status_const.py  #   数据原始状态编码常量（操控原始数据，4 种编码）
│   │   ├── copy_data_status_const.py    #   数据副本状态编码常量（推理机专用，7 种编码）
│   │   ├── audit_status_const.py        #   审核状态编码常量（5 种：00=待审核/01=已通过/02=已驳回/03=已撤回/04=已取消）
│   │   └── audit_subject_const.py    #   审核主体编码常量（5 种：00=人工/01=自动/02=人机协同/03=众包/04=专家）
│   ├── master_agent.py               # MasterAgent — 跨域总调度
│   ├── prompts/
│   │   └── master.txt                # master agent 提示词
│   ├── upload/                      # 🆕 文件上传 & AI 实体解析业务域
│   │   ├── auto_import/               #   Agentic本体构建四步管线
│   │   │   ├── __init__.py            #     统一入口
│   │   │   ├── pipeline.py            #     管线编排: batch + SSE 双模式
│   │   │   ├── step1_classify.py       #     Step 1: 本体要素识别(两次LLM: 实体分类 + 关系提取)
│   │   │   ├── step2_template.py       #     Step 2: LLM图谱构建(流转链条) + 代码异常补边/边属性填充/图查重
│   │   │   ├── step3_attributes.py     #     Step 3: 属性填写 + 业务模板生成(write ontol_domain_model)
│   │   │   └── step4_review.py         #     Step 4: 审查+导入+审计 (LLM审查→MERGE→审计日志)
│   │   ├── prompts/                    #   🆕 LLM 提示词 — 按步骤拆分 (8 files)
│   │   │   ├── common.py              #     共享: 11种M_*/11种R_*类型定义
│   │   │   ├── step1_entity_classify.py      #   Step 1a: 智能文档结构化分析师
│   │   │   ├── step1_relation_extract.py     #   Step 1b: Relation Ontology
│   │   │   ├── step2_graph_construction.py   #   Step 2:  图谱构建核心逻辑
│   │   │   ├── step3_fill_values.py          #   Step 3a: 属性填写(只用OntoL_languages_dsl)
│   │   │   ├── step3_domain_template.py      #   Step 3b: 领域数据架构师
│   │   │   ├── step4_review.py              #   Step 4:  最终审查
│   │   │   └── legacy.py                    #   遗留(兼容旧接口)
│   │   ├── parser.py                  #   文件文本提取 + JSON解析
│   │   ├── validation.py              #   字段值补全 + 模板匹配
│   │   └── import_service.py          #   雪花ID映射 + 删空字段 + Memgraph写入 + 场景绑定
│   │   ├── excel_service.py           #   Excel 批量导入导出
│   ├── ontoL_languages_dsl/          # 🆕 自研 DSL 表达式语言 (只有 $ 前缀的叫DSL)
│   │   ├── lang_classifier.py          #   对外入口: execute() → classify → _DISPATCH 字典路由
│   │   ├── execute.py                  #   DSL 引擎: $n/$e/$. 链式解析 + 图查询 + _applyTerminalOps
│   │   ├── simple_expr.py              #   简单表达式(兜底: 无前缀即键值比较, 不是DSL)
│   │   ├── core/                       #   splitter(函数一) + aggregator(函数三) + builder + compiler + context
│   │   ├── utils/                      #   compare(类型转换+比较) + parser(选择器解析) + semantic(中文语义)
│   │   ├── ast/                        #   AST: nodes/visitor/optimizer
│   │   ├── engine/                     #   引擎: executor
│   │   ├── models/                     #   模型: Node/Relationship/PropertyRef
│   │   ├── other_languages/            #   符号语言 converter (不是DSL)
│   │   ├── DSL_ARCHITECTURE.md         #   架构约束规范 → 详见 [DSL_ARCHITECTURE.md](business/ontoL_languages_dsl/DSL_ARCHITECTURE.md)
│   │   └── DSL_LOGIC.md                #   执行逻辑文档
│   ├── prompts/                       # 🆕 跨域共享提示词 — LLM 知识注入统一入口
│   │   ├── __init__.py                #   统一 re-export: 12 个共享提示词片段
│   │   └── common/
│   │       ├── cascade.py             #   级联链结构 + 边校验建模
│   │       ├── nodes.py               #   节点关键属性
│   │       ├── prefixes.py            #   符号语言前缀 + 边属性规范
│   │       ├── dsl/                   #   🆕 DSL 语法统一目录
│   │       │   ├── __init__.py         #     re-export: ONTOLOGY_DSL_SPEC
│   │       │   └── generation_dsl.py   #     DSL 语法速查 (从 ontoL_languages_dsl/README.md 提取)
│   │       ├── generation_onto/       #   🆕 本体生成提示词包（6 文件）
│   │       │   ├── __init__.py         #     统一出口: 5 个 SPEC
│   │       │   ├── generation_onto.py  #     ① 节点生成规范
│   │       │   ├── generation_relation.py # ② 关系生成规范 — 关系=condition判断成立, precondition校验合法
│   │       │   ├── generation_Integration.py # ③ 本体组装规范
│   │       │   ├── generation_modify.py   #   本体修改规范 (最小修改原则)
│   │       │   └── generation.py       #     合体版 (onto + relation + integration)
│   │       └── llm_graph/             #   🆕 LLM 图建模提示词（3 文件：__init__ + edge_logic_spec + graph_status_spec）
│   │           ├── __init__.py         #     re-export: EDGE_LOGIC_SPEC + GRAPH_STATUS_SPEC + CHAT_DEFAULT_PROMPT（后者定义在 capabilities/prompts/api_chat_default_prompt.py）
│   │           ├── edge_logic_spec.py  #     边校验逻辑 — condition 判断关系是否成立
│   │           └── graph_status_spec.py #    NEW/EXISTING/CONFLICT 图导入状态
│   ├── domain_model/                 # 🆕 业务领域模板 通用 CRUD
│   │   ├── __init__.py               #   出口: list_domains/create_domain/create_domain_field...
│   │   ├── domain_service.py         #   ontol_domain_model + ontol_domain_attr CRUD
│   │   └── feature_model.py          #   实体特征本体服务 — ontol_feature_model + ontol_feature_attr CRUD
│   ├── route_planning/               # 航路规划域
│   │   ├── __init__.py
│   │   ├── graph.py                  # RoutePlanningGraph
│   │   ├── state.py                  # RoutePlanningState
│   │   ├── nodes.py                  # 域节点实现
│   │   ├── agent.py                  # RoutePlanningAgent (ReAct)
│   │   ├── prompts/agent.txt         # 域专用提示词
│   │   └── tools/__init__.py
│   ├── strike_decision/              # 打击决策域
│   │   ├── __init__.py
│   │   ├── graph.py                  # StrikeDecisionGraph
│   │   ├── state.py                  # StrikeDecisionState
│   │   ├── nodes.py                  # 域节点实现
│   │   ├── agent.py                  # StrikeDecisionAgent (ReAct)
│   │   ├── prompts/agent.txt         # 域专用提示词
│   │   └── tools/__init__.py
│   ├── reasoning/                    # 🆕 图推理机业务域（三步流水线：校验→克隆→推理）
│   │   ├── __init__.py               #   公共 API：forward_all_chain_reason_by_node, forward_target_chain_reason
│   │   ├── REASONING_ENGINE_LOGIC.md #   推理引擎规范（本体对象合法性 + 关系合法性校验）
│   │   ├── REASONING_LOGIC.md        #   推理逻辑开发文档
│   │   ├── engine.py                 #   编排器：三步流水线调度 + _init_inference 初始化
│   │   ├── step0_check.py            #   Step 0: 种子本体对象合法性校验 — 不合法则全停
│   │   ├── step1_clone.py            #   Step 1: 克隆·建边·继承（爬祖先+下游→clone_node/clone_edge→属性继承）
│   │   ├── step2_reason.py           #   Step 2: 逐节点推理 — 本体对象合法性 + 关系合法性
│   │   ├── rules.py                  #   规则定义/前置条件校验/置信度传播
│   │   ├── graph_ops.py              #   底层图原子操作（查/克隆/建边/属性合并/遍历/Cypher）
│   │   └── forward_reason/           #   🆕 图寻路引擎 — 四步流水线
│   │       └── forward_target_chain_reason/
│   │           ├── engine_sandbox_wargame.py # PathFinder(5种寻路) + walk_edge_chain_by_mode + re_infer_cope
│   │           ├── engine_api_chat.py        # Chat Agent 入口 filter_engine（过滤→推理）
│   │           ├── step0_find_path.py        # filterPath + filterPathByLambda 路径过滤优选
│   │           ├── step1_check.py            # 公理校验 — 继承冲突检查
│   │           ├── step2_clone.py            # 边中心克隆 — 收集端点→克隆节点→逐边建副本边
│   │           ├── step3_reason.py           # 裂变遍历推理 — precondition/db_dynamic_source/execution/递归下游 + 级联阻断 + edge_card
│   │           ├── special_onto_handler.py   # 🆕 特殊本体策略模式 — execution按ont_type路由handler
│   │           ├── reasoning_msg_templates.py # impact消息模板
│   │           ├── SPECIAL_ONTO_LOGIC.md     # 🆕 推理机整体逻辑中文文档（12章）
│   │           └── REASONING_LOGIC.md        # 固定边链推理机英文逻辑文档
│   ├── audit/                        # 🆕 审核记录业务域
│   │   ├── __init__.py               #   出口：submit_audit / record_audit_result / query_by_node ...
│   │   └── audit_service.py          #   ontol_audit_log 表 CRUD + Pydantic 模型 + 便捷函数
│   ├── updateLog/                     # 🆕 更新记录业务域 — 4 模块变更日志（8 张表）
│   │   ├── __init__.py                #   统一出口: insert_model_change / insert_cope_change / insert_pipeline_change / insert_pipeline_canvas_change
│   │   ├── modelChangeService.py      #   模型修改日志: insert_model_change() → ontol_model_change_log/_detail
│   │   ├── copeChangeService.py       #   副本调整日志: insert_cope_change() → ontol_cope_change_log/_detail
│   │   ├── pipelineChangeService.py   #   管道数据变更日志: insert_pipeline_change() → ontol_pipeline_change_log/_detail — 由 run_flow 异步调用
│   │   └── pipelineCanvasChangeService.py # 管道画布变更日志: insert_pipeline_canvas_change() → ontol_pipeline_canvas_change_log/_detail — 由 save_flow 异步调用
│   ├── runtime_log/                   # 🆕 通用运行日志域 — 运行生命周期、事件脱敏、列表/汇总/详情查询
│   │   ├── runtime_log_service.py      #   ontol_runtime_run / ontol_runtime_log 服务
│   │   └── RUNTIME_LOG_ARCHITECTURE.md #   采集边界、权限与数据安全规范
│   ├── security/                     # 🆕 安全认证业务域
│   │   ├── __init__.py               #   出口: authenticate / verify_token / create_token / load_permissions
│   │   ├── auth_service.py           #   JWT 签发/验证 + 登录校验 + 权限加载 + 密码哈希
│   │   └── sys_service.py            #   🆕 RBAC 业务服务层: 用户/角色/权限/菜单/部门/角色组/日志 CRUD
│   ├── chat/                         # 🆕 对话元数据管理
│   │   ├── __init__.py
│   │   └── chat_service.py           # ontol_char 表 CRUD + ContextVar (副本ID/对话ID)
│   ├── task/                           # 🆕 任务编排业务域（10 张表，12 节点类型，DAG 执行引擎）
│   │   ├── TASK_FLOW_SPEC.md           #   任务编排架构与规范（6 key 通用输出 + handler 契约 + JSON 数据管道）
│   │   ├── __init__.py                 #   出口: CRUD + load_flow / save_flow_full + listNodeTypes / getConfig + runFlow
│   │   ├── task_service.py             #   ontol_task 表 CRUD + sort_order 浮点插值
│   │   ├── task_flow_service.py        #   ontol_task_flow/nodes/edges 表 CRUD + 配置拆分/合并
│   │   ├── task_execution_service.py   #   DAG 执行引擎: 拓扑排序 + 校验 + 12 handler + 6 key 通用输出 wrapper
│   │   ├── task_node_type_service.py   #   ontol_task_node_type 表只读查询（12 种系统预设）
│   │   └── task_node_config_service.py #   ontol_task_node_config 表 CRUD
│   ├── project/                        # 🆕 项目管理业务域
│   │   ├── __init__.py
│   │   └── project_service.py        # ontol_project_management 表 CRUD
│   ├── sandbox_wargame/                # 🆕 沙盘推演业务域
│   │   ├── __init__.py
│   │   └── wargame_service.py        # 副本配置 & 初始节点关系 & ensure_cope_version & cope_align 双向同步
│   ├── ontology/                     # 🆕 本体类型加载 & 模板服务
│   │   ├── __init__.py               #   本体类型缓存 + 继承链遍历 + 关系名映射 (load_ontology_types/get_inherited_fields + 领域模板版 + get_relation_name_map/translate_edge_type)
│   │   └── template_service.py       #   模板服务层：build_model_tree / get_ontology_fields / get_domain_fields / get_merged_field_codes / resolve_domain_for_ont_type / sync_domain_fields_from_extraction（UI页不合并，LLM管道合并）
│   ├── llm_manage/                     # 🆕 LLM 调用统一入口 — 全系统大模型唯一出口
│   │   ├── llm_service.py              #   消费者端：list_active_llm_configs() / get_llm(config_id,**params) / invoke_llm()
│   │   └── llm_config_service.py       #   管理端：CRUD + resolve_api_key() AES 解密
│   └── ontoL_languages_dsl/          # 🆕 DSL 表达式语言 (只有 $ 前缀的叫DSL)
│       ├── lang_classifier.py          #   对外入口: execute → classify → _DISPATCH 字典路由
│       ├── execute.py                  #   DSL 引擎: $n/$e/$. 链式解析 + 图查询 + _applyTerminalOps
│       ├── simple_expr.py              #   简单表达式 — 没有前缀就是键值比较 (不是DSL)
│       ├── core/                       #   splitter(函数一) + aggregator(函数三) + builder + compiler + context
│       ├── utils/                      #   compare + parser + semantic + helpers
│       ├── ast/                        #   AST中间表示: nodes/visitor/optimizer
│       ├── engine/                     #   executor
│       ├── models/                     #   Node/Relationship/PropertyRef
│       ├── other_languages/            #   符号语言converter (不是DSL): rdfs/owl2/swrl/shacl/rule/func
│       └── syntax_validator.py
│
├── config/                            # 🆕 统一配置目录
│   ├── .env                           #   环境变量（敏感信息，gitignore）
│   ├── .env.example                   #   环境变量模板（版本控制）
│   ├── settings.py                    #   Pydantic Settings 类（字段定义 + 默认值）
│   ├── models.yaml                    #   LLM/Embedding/Vision 等 7 种模型注册表
│   ├── mcp_servers.json               #   MCP 服务器列表（可选）
│   └── README.md                      #   配置目录说明
├── config-setting.conf                 # 🆕 系统数据库配置（启动动态加载，不随项目切换）
│
├── infrastructure/                   # 基础设施层
│   ├── __init__.py
│   ├── INFRASTRUCTURE.md
│   ├── db/                            # 关系型数据库 (SQLite / MySQL / Oracle)
│   │   ├── __init__.py
│   │   ├── db_driver.py              # 🆕 DatabaseDriver ABC + get_driver() 工厂 — 切换数据库只需改配置
│   │   ├── base_repo.py              # 通用 Repository 基类 — 注入 DatabaseDriver
│   │   ├── drivers/                   # 🆕 数据库驱动实现
│   │   │   ├── __init__.py
│   │   │   ├── sqlite_driver.py      #   SQLiteDriver(DatabaseDriver)
│   │   │   ├── mysql_driver.py       #   MySQLDriver(DatabaseDriver) — 将来
│   │   │   └── oracle_driver.py      #   OracleDriver(DatabaseDriver) — thin 模式
│   │   ├── sqlite_db.py              # SQLite 后端：自动建表 + 种子数据 (规范: DB_seed_sqlite_data.md)
│   │   ├── current_project_datainfo.py # 🆕 项目数据源内存缓存 + getDbConfig() 统一入口
│   │   ├── ontology_repo.py          # 领域实现: 树形查询 + 批量导入 + 同步读函数
│   │   ├── user_repo.py              # 🆕 用户认证数据访问
│   │   ├── sys_repo.py               # 🆕 RBAC 数据访问: 14 张表 CRUD + 关联表
│   │   ├── wargame_repo.py           # 沙盘推演数据访问
│   │   ├── datamanage_repo.py        # 数据管理数据访问
│   │   └── ontol.db                  # 本体模型数据库文件
│   ├── graph/                         # 图数据库 (Memgraph/Neo4j)
│   │   ├── neo4j.py                  # Memgraph 驱动 (memgraph://→bolt:// 连接池)
│   │   ├── base_graph_repo.py        # 对象→Cypher 转换器
│   │   └── ontology_graph_repo.py    # 领域实现: Label映射 + 关系类型常量 + 图遍历 + 原始图分页扫描(scan_raw_nodes_batch，发布门禁用)
│   ├── chromadb/                       # 🆕 向量数据库 (ChromaDB)
│   │   ├── chroma_client.py           #   PersistentClient 单例 + get_collection
│   │   ├── default_db.py              #   默认 Collection — ontol_ontology_knowledge / ontol_episodic_memory
│   │   └── data/                      #   向量数据持久化目录
│   ├── cache/
│   │   ├── __init__.py
│   │   └── redis.py                  # 🆕 统一 Redis 接口 — 有 Redis 加速，无 Redis 自动降级
│   └── config/
│       ├── __init__.py
│       └── dynamic.py                # DynamicConfig（Redis 热更新）
│
├── common/                           # 共享层
│   ├── __init__.py
│   ├── COMMON.md
│   ├── contracts/
│   │   ├── __init__.py
│   │   ├── graph_extension.py        # GraphExtension Protocol
│   │   └── state_schema.py           # GraphStateBase TypedDict
│   ├── models/
│   │   ├── __init__.py
│   │   └── schemas.py                # RunRequest, RunResponse, StreamEvent 等
│   ├── exceptions/
│   │   ├── __init__.py
│   │   └── base.py                   # 异常层次（1 基类 + 9 子类）
│   └── utils/
│       ├── __init__.py
│       └── logger.py                 # structlog 结构化日志
│
├── tests/                            # 测试
│   ├── __init__.py
│   └── TESTS.md
│
├── deployments/                      # Docker & K8s 部署配置
│   ├── DEPLOYMENTS.md
│   └── k8s/                          # 9 个 K8s YAML
│
├── scripts/                          # 运维脚本
│   ├── seed_production.py            # Memgraph 图种子数据 (规范: DB_seed_graph_data.md)
│   ├── seed_domain_models.py         # SQLite 领域模板种子
│   ├── export_graph_seed.py          # 🆕 图种子导出工具 — 从当前 Memgraph 导出为 seed_production.py
│   └── ...
├── DB_seed_graph_data.md             # 🆕 图数据库种子数据规范
├── DB_seed_sqlite_data.md            # 🆕 SQLite 种子数据规范
├── DB_SCHEMA.md                      # 数据库表结构规范
├── pyproject.toml                    # Poetry 项目配置
├── ARCHITECTURE.md                   # 本文档（全局架构约束）
├── CLAUDE.md                         # 项目指令 + 关键功能 + 设计原则
└── README.md                         # 项目说明
```

### 1.3 硬性约束（29 条，按主题分组）

#### ① 架构层（5 条）

| 规则 | 说明 |
|------|------|
| 向下依赖 | 上层可依赖下层，绝对禁止反向 import |
| 禁止跨层跳过 | `gateway/` 不得直接 import `capabilities/`；必须经过 `orchestrator/` |
| 禁止同层实现耦合 | 不得导入同层模块的实现文件；业务模块通过目标模块 `__init__.py` 接口协作，其他场景通过 `common/` 或抽象契约通信 |
| 接口隔离 | 层间通过抽象类或 TypedDict 通信，不得依赖具体实现 |
| 无状态 | Worker 进程不得在内存中持有业务状态，状态全部外置到 Postgres / Redis |

#### ② 数据与存储（8 条）

| 规则 | 说明 |
|------|------|
| 硬编码密钥禁止 | API Key、Token、密码等一律通过环境变量注入 |
| UTF-8 系统编码 | 入口强制 `sys.stdout/stderr` UTF-8；所有源文件 UTF-8 无 BOM |
| `ontol_` 表名前缀 | SQLite 中所有配置/元数据表名必须以 `ontol_` 为前缀 |
| `ontoL_` 系统字段前缀 | 本体模板、领域/特征继承字段及图属性的系统预设编码必须以 `ontoL_` 开头。页面按此前缀识别和保护；自定义字段不得占用。与 SQLite 表名前缀 `ontol_` 区分大小写 |
| id 技术主键 | `id` 是唯一技术标识符，前端不可修改。UUID `uuid.uuid4().hex` 自动生成（32 位 hex），统一入口 `business.tool.uuid_gen.new_id()`。程序技术关联一律用 `id`，`code`（业务编码）仅给业务人员阅读/展示，禁止当技术主键 |
| 图节点/边 `snowflake_id` | Memgraph 节点和边的 `snowflake_id` 属性为 64 位 Snowflake int64，全局唯一。全链路查询走 `WHERE n.snowflake_id = $sf`，禁止 `id()` |
| 副本追溯 | 副本节点/边通过 `source_id`（原始 snowflake_id）+ `copy_version` 定位：`WHERE n.copy_version=$cv AND toString(n.source_id)=toString($sid)` |
| 图节点变更同步 ChromaDB | 目标契约是新增/修改节点调用 `syncNode()`、删除节点调用 `deleteNode()`；现有图 CRUD 尚未接入，当前需执行全量重建，不能假定索引实时更新 |

#### ③ 数据访问（3 条）

| 规则 | 说明 |
|------|------|
| 图操作走 reasoning 模块接口 | 所有 Memgraph 访问必须通过 `business.reasoning` 管理的图能力；禁止业务层直接 `from infrastructure.graph.neo4j import get_driver` 或 `session.run()` |
| LLM 统一入口 | 全系统大模型由 `/llm-config` 页面管理，调用方通过 `business.llm_manage` 模块接口获取能力，禁止直连 models.yaml / .env / resolver |
| 批量双端确认 | Memgraph + SQLite 双端操作前后必须分别查询对比一致后再提交；任一端异常回滚 |

#### ④ 编码风格（3 条）

| 规则 | 说明 |
|------|------|
| 异常统一 | 所有业务异常继承 `common.exceptions.base.AppException` |
| DSL 正则优先 | DSL 字符串解析优先用正则表达式。正则 > 状态机 > 裸循环 |
| 注释全覆盖 | 每个函数/变量/循环/特殊设计模式前面写注释。禁止无注释的裸函数/变量/循环。详见 CLAUDE.md「编码规范 §E1」 |
| 变量语义解耦 | **每个变量只绑定一个业务对象，禁止一个变量在不同循环轮次通过赋值切换为不同身份**（如 `copy_sf = target_sf`、`current = current.next`）。源和目标各用独立变量，变量语义不变。详见 CLAUDE.md「§E13」 |

#### ⑤ 前端（9 条）

| 规则 | 说明 |
|------|------|
| 新业务入 business/ | 新增业务工作流必须放在 `business/<domain>/` 下 |
| 不依赖 Docker | 开发环境优先本地服务 |
| 新增按钮在顶部 | 内容区域顶部 |
| 编辑/删除在行右 | 列表行右侧；卡片右上角 |
| 操作按钮必须可见 | 所有 CRUD 操作必须有可见页面按钮 |
| HTML 属性值转义 | 动态内容嵌入 HTML 属性时用 `escHtml()` 转义 |
| Grid.js HTML 必须包裹 | Grid.js v6 formatter 返回 HTML 必须用 `gridjs.html()` 包裹，否则原样转义。`row.id` 是 Grid.js 内部 UUID 不可用，取数据 ID 用 `row.cells[0].data`。详见 CLAUDE.md「§E9」 |
| Grid.js 数据传副本 | Grid.js 内部排序/分页会**原地修改**传入的 data 数组，必须传 `data.slice()` 副本 |
| Sys 列表 API 0-based 分页 | 后端 `offset = page * page_size`，前端调用 `/sys/*` 列表 API 必须传 `page=0`，传 `page=1` 导致空列表 |

#### ⑥ 后端路由（2 条）🆕

| 规则 | 说明 |
|------|------|
| 静态段在动态段前 | FastAPI 注册 `/all`/`/tree`/`/my` 等静态路由必须放在 `/{id}` 参数路由**之前**，否则 `all` 被当成 `id` 值匹配 → 404 |
| uvicorn reload 不可靠 | Windows 上改 Python 代码后按 8000 端口定位 PID 并手动重启；禁止按进程名批量终止 |

#### ⑦ 执行原则（1 条）

| 规则 | 说明 |
|------|------|
| 本体字段宽容执行 | 有字段就校验，没有就默认放行，不阻断不报错不抛异常。详见 CLAUDE.md「设计原则」 |

> **编码级规范的权威来源是 CLAUDE.md**。ARCHITECTURE.md 仅列架构级硬性约束。详细编码规范（Python 命名、DateUtils、DB 列命名、禁止事后补救、循环嵌套≤3层、新增优于替换、写前/写后检查清单、本体缓存刷新、黑白双主题、属性分组展示、共享组件优先、前端 Sys 命名空间等）见 CLAUDE.md「编码规范」。

### 1.4 层级职责边界

| 层 | 目录 | 允许做的事 | 不允许做的事 |
|----|------|-----------|-------------|
| 网关 | `gateway/` | HTTP 路由、中间件、请求校验、SSE 流封装、Jinja2 模板渲染、静态文件服务 | 持有 LLM 实例、直接操作数据库、包含业务逻辑 |
| 编排 | `orchestrator/` | 图定义/编译/执行、状态管理、条件路由、checkpoint 持久化 | 直接构造 Prompt、定义 Tool 实现、管理连接池 |
| 业务 | `business/` | 定义域专用图/状态/节点、编排域业务流程、通过模块接口提供 Python 能力（禁止内部 HTTP） | 跨域导入实现文件、导入 `gateway/`、模块间走 HTTP |
| 动态常量 | `business/dynamic_constant/` | 🆕 系统运行时不变的配置常量集中管理，全系统唯一入口，前后端通过 API 共用。如字段数据类型编码（`00`=TEXT / `01`=INT / ...），统一状态编码（`00`待处理/`01`推理中/`02`合法通过/`03`已删除/`04`阻断/停止/`05`推理完成/`06`待触发/`07`触发中/`08`已触发），见 [docs/field-data-type-standard.md](docs/field-data-type-standard.md) | 业务逻辑、数据库操作、各模块自行定义常量 |
| 能力 | `capabilities/` | Agent 定义、Chain 构建、Tool 实现、记忆存取、模型适配 | 处理 HTTP 请求、管理图状态、管理数据库连接 |
| 基础设施 | `infrastructure/db/` | 对象↔SQL 双向映射、连接池、Repository | 包含 AI 逻辑、业务判断 |
| 图数据库 | `infrastructure/graph/` | 对象→Cypher 转换、图遍历、Label/关系映射 | 包含业务标签、理解本体语义逻辑 |
| 向量数据库 | `infrastructure/chromadb/` | PersistentClient 单例、Collection 管理、向量索引维护 | 包含业务逻辑、直接访问图数据库 |
| 共享 | `common/` | 配置读取、Pydantic Schema、异常类、工具函数 | 依赖任何上层或同层模块 |


### 1.5 批量数据双端确认规范

> ⚠️ 图数据库（Memgraph）和元数据库（SQLite）是两套独立存储，批量操作涉及双端数据时容易出现数据不一致。

**操作流程**：操作前查双端 → 对比一致 → 先写 Memgraph 再写 SQLite → 任一失败回滚 → 操作后再次对比。详见 [ARCHITECTURE.md §1.5](ARCHITECTURE.md#15-批量数据双端确认规范-)。

---

## 2. 层间契约 (Interface Contracts)

### 2.1 GraphExtension 协议（产品→业务）

```python
class GraphExtension(Protocol):
    graph_name: str
    async def initialize(self) -> None: ...
    async def run(self, input_data: dict, config: Optional[dict] = None) -> dict: ...
    async def stream(self, input_data: dict, config: Optional[dict] = None) -> AsyncIterator[dict]: ...
    async def get_state(self, thread_id: str) -> Optional[dict]: ...
    async def close(self) -> None: ...
```

### 2.2 数据流契约

```
gateway/ (HTTP/SSE)
  → orchestrator/ (GraphExecutor)
    → business/ (域图)
      → capabilities/ (Agent/Chain/Tool)
        → infrastructure/ (DB/Cache)
```

### 2.3 场景分类、配置向导与提示词数据流

```
【场景配置菜单默认入口：分类浏览与分配】
GET /prompt-manager（无 scene_id、无 step）
  → scene_type.html + scene_type.js
  → GET /api/v1/scene-categories/tree                 → ontol_scene_category
  → GET /api/v1/scenes?page=&page_size=&category_id=  → 场景分页列表
  → PUT /api/v1/scenes/{id}/categories                → 原子替换分类分配
  → DELETE /api/v1/scene-categories/{id}              → 软删分类及活动分配
  → DELETE /api/v1/scenes/{id}?soft=true              → 软删场景及活动分类分配

分类树只组织和筛选场景；一个场景可分配多个分类。分类删除前必须无活动子分类。
分类读取需要 `scene:view`，维护分类和分配需要 `scene:edit`，删除非系统场景需要
`scene:delete`。这些接口独立校验 Bearer JWT，不依赖当前未启用的全局认证中间件。

【创建/修改场景：三步向导 · 单场景】
GET /prompt-manager?step=1[&scene_id=x] → prompt_manager.html
  ?step=1[&scene_id=x]   ① 选择实体   → GET /api/v1/scene-catalog/tree（域→类目录）
                                       → GET /api/v1/scene-catalog/entities?class_id=（图实例）
                                       → PUT /api/v1/scenes/{id}/entities（落 ontol_scene_node）
  ?step=2&scene_id=x     ② 配置提示词 → GET /scenes/{id}/prompts + GET /scenes/{id}/runtime-config
  ?step=3&scene_id=x     ③ 填写场景信息 → PUT /api/v1/scenes/{id} {name, code, scene_desc, enabled}

向导 URL 只有 step / scene_id 两个参数（gateway/routes/page_routes.prompt_manager_page）。
**单场景原则**：向导始终只服务 URL 里那一个场景 —— 向导内不做场景选择/切换，
第 ② 步只列当前场景的提示词；分类浏览、新建和删除从默认分类页进入。

prompt_manager.html → POST /api/v1/scenes/{id}/prompts → SQLite ontol_scene_prompt 表
chat.html → 选择场景+提示词 → POST /api/v1/chat {prompt_id}
  → chat_routes.py 从 DB 加载 prompt_content
  → api_chat_agent.py 用 custom_prompt 增强 SYSTEM_PROMPT
  → LangChain ReAct Agent 按 5 步推理管道执行：
      第1步 本体节点检索 → 第2步 语义路由判断 → 第3步 大模型交叉验证 →
      第4步 推理语义解读（以 message + precondition_msg + execution_msg 为核心）→ 第5步 结果输出
```

### 2.3a 场景定制化页面路由与菜单契约

```text
场景管理 -> 定制化页面（ontol_sys_menu.id=47）
  -> /scene-chat-custom?tree_id={scene_id}
  -> scene_chat_test_index.html
  -> /scene-chat-custom/page?tree_id={scene_id}（iframe）
  -> pages/scene_chat_test_pages/{scene_id}.html
```

- `tree_id` 是定制化页面唯一的场景定位参数；`id` 不参与场景定位，可由其他业务使用。
- `/scene-chat-custom` 是需登录的后台壳页；`/scene-chat-custom/page?tree_id={scene_id}` 是可由外部流程直接打开的免登录内容页，`tree_id` 必填。内容页仅渲染有效场景对应的独立 HTML；缺少参数返回 422，无效场景或页面文件不存在返回 404。
- 主应用和独立场景页默认加载白色主题；已保存的 `ontol_session.user.theme='00'` 深色偏好继续生效。独立页在 `<head>` 中先加载 `main.css`、`main-light.css`，再运行一次 `scene_chat_test_theme.js`，避免首屏深色闪烁；跨 iframe 的后续主题变更通过 `storage` 事件同步。
- 场景页的运行状态由客户端随请求生命周期更新：提交后计时、首个 SSE 内容到达后切换生成状态、结束或失败时停止；合同智审的前置查询包含在客户端总用时内。新对话取消旧请求并隔离旧结果，此用时不表示模型内部推理耗时。
- **左侧树 URL 规范（强制）**：任何页面只要包含左侧树形组件，点击树节点时必须将该节点主键写入 URL 的 `tree_id` 参数；不得使用 `id` 或仅保存 DOM、内存、`localStorage` 选中态。初始化、刷新和浏览器前进/后退时必须从 `tree_id` 恢复选中节点并重新加载对应内容；写入时保留 URL 的其他业务参数。

### 2.3a.1 合同智审场景的外部数据接入

合同智审页面 `45559cd3259c4060b84c2500d26e1144` 在独立 iframe 页面中读取 URL 上下文，使用 `window.val` 保存
`id`（合同 ID）、`requestid`（流程 ID）、`loginid`（登录账号）和 `workcode`（工号）。这些参数仅作为场景上下文，页面刷新时不修改 URL。

只有后台壳页 `/scene-chat-custom` 要求系统登录：登录接口签发路径为 `/` 的 `ontol_access_token` HttpOnly JWT Cookie；壳页校验 Cookie、JWT 和当前账号状态，校验失败时以 303 跳转 `/login`，并通过仅允许站内绝对路径的 `redirect` 参数保留原路径与查询参数。独立内容页 `/scene-chat-custom/page?tree_id={scene_id}` 免系统登录，允许外部流程链接直接打开。

壳页和原有 `/api/v1/aisupport/*` 代理使用 `gateway.middleware.auth.get_active_request_identity(request)`：优先读取 `Authorization: Bearer`，未提供时读取 `ontol_access_token` Cookie，并在 JWT 验证后确认账号仍存在且为启用状态。登录页只接受同源站内绝对路径作为回跳地址；`POST /api/v1/sys/auth/logout` 成功后清除服务端 Cookie，前端再清理本地会话。内容页使用的 `/api/v1/public/contract-assistant/*` 数据代理和 `/api/v1/public/scene-chat/chat` 对话入口允许匿名请求；业务 ID 只用于定位数据，不作为访问授权，部署时须按外部流程的数据公开范围控制入口。

全局 `AuthMiddleware` 已启用：`/api/*` 默认要求 Bearer JWT，并实时确认用户账号仍有效；`/api/v1/public/contract-assistant/*` 和 `/api/v1/public/scene-chat/chat` 是场景专用匿名例外，`/login`、静态资源及健康检查等路径也位于白名单。`/api/v1/sys/*` 由中间件按操作和权限裁决，管理类写操作（项目、Alpine 配置表、数据源、数据管道、LLM 配置、语义映射和词典）仅允许超级管理员；普通用户仅可修改自身偏好和当前项目。写请求重新读取权限，避免角色撤销后仍使用进程内旧缓存。项目切换同时续签响应 Token 和页面 HttpOnly Cookie。其他业务 API 目前仅由全局层执行身份校验，具体操作授权仍需逐域审计，不能将“已登录”视为“已授权”。

```text
场景页面刷新
  -> GET /api/v1/public/contract-assistant/user-info?workcode={workcode}
  -> AISupport 测试环境 /api/aisupport/userInfo
  -> 聊天区展示用户问候

点击“校验合同内容”
  -> GET /api/v1/public/contract-assistant/contract-structure?requestid={requestid}
  -> AISupport 测试环境 /api/aisupport/contractStructureData
  -> 在场景对话上下文中展示结构化字段并发起 /api/v1/public/scene-chat/chat（SSE）
  -> 场景 Agent 按已绑定的提示词和推理工具返回校验说明
```

- 外部 AISupport 调用只能由 `business.aisupport` 封装，路由 `gateway/routes/aisupport_routes.py` 只负责输入校验、调用和错误转换；前端不得直连测试环境域名。
- `AISUPPORT_BASE_URL` 由 `config.settings` 管理，默认测试环境为 `https://cmstest.etransfar.com`；HTTP 客户端禁用继承代理环境变量，避免本地代理影响外部接口访问。
- 外部接口返回的 `status=false` 是业务未命中，不等同于网关网络失败；页面应保留返回的 `msg` 供用户判断流程 ID 是否有效。

### 2.3a.2 对话 Markdown 渲染契约

所有 Web 对话页面的模型消息统一使用 `webAPP/templates/js/chat_message_renderer.js` 提供的
`window.ChatMessageRenderer.render(text)`。组件先将输入当作不可信文本进行 HTML 转义，再生成受限的
Markdown 结构；它是唯一允许将模型消息写入 `innerHTML` 的入口。

- 消费页面必须先加载渲染器，再加载页面聊天脚本；消息容器使用 `ai-markdown` class。
- 不允许页面自行复制 Markdown 正则解析、各自注入样式，或将模型输出、用户输入、外部接口字段直接写入 `innerHTML`。
- 组件的支持范围为标题、强调、列表、引用、代码、HTTP(S) 链接与表格；新增 Markdown 语法应扩展共享组件并同步所有消费者。
- `/scene-chat-test` 不是兼容入口：不得添加别名、重定向或前端链接。内容页缺少 `tree_id` 时由参数校验拒绝请求。
- `ontol_sys_menu` 中场景管理下的旧路径记录在系统库初始化时收敛为一个 `/scene-chat-custom` 菜单，关联角色菜单授权迁移到规范记录，重复项软删除。
- 导航栏从 `/api/v1/sys/menus` 动态读取菜单并禁用缓存，顶部横向展示一级菜单，二级菜单在对应一级项下拉展示；不采用覆盖工作区的整页菜单。宽度不足时导航换行、下拉内容进入布局流，避免遮挡后续导航项；路径变更后必须以服务端菜单数据为准。结构在 `webAPP/templates/components/navbar.html`，行为在 `webAPP/static/js/navbar.js`。

### 2.3b 推理机→Agent 语义输出契约 🆕

推理机执行完毕后，通过以下属性将推理语义传递给 Chat Agent：

| 字段 | 触发时机 | 承载的语义 | Agent 的职责 |
|------|----------|-----------|-------------|
| `ontoL_description` | 节点/边创建时写入 | **节点/边的说明描述**：这是什么、用途是什么 | 首先阅读，理解基本信息 |
| `ontoL_precondition_msg` / `ontoL_condition_msg` | 推理机校验后自动写入 | **节点/边的合法性校验结果**：校验了什么、为什么通过/不通过 | 判断节点/边是否合法 |
| `ontoL_execution_msg` | 推理机执行后自动写入 | **execution 的执行返回信息**：做了什么操作、产生了什么结果 | 据此产出最终结论 |
| `ontoL_impact_oneself` | 推理机逐步骤累加写入 | **自身行为**：自检结果、执行结果 | 理解节点自身做了什么 |
| `ontoL_impacted_by` | 推理机逐步骤累加写入 | **受到上游影响**：命中了哪些规则、执行结果、级联阻断详情 | 理解节点受谁影响 |

Agent 的 SYSTEM_PROMPT 强制要求 LLM 用 `execute_cypher` 查询推理链上所有节点的这四个字段、直接引用原文、不可用自己的话替代或猜测。

### 2.4 图推理机数据流 🆕

**核心职责**：校验本体对象和关系的合法性。全部操作在副本空间（沙盒）执行。

#### 2.4a 模块职责边界（强制）

```
大模型：建关系 + PathFinder 过滤路径
   ↓
推理机：调用 DSL 翻译器拿结果 → 根据结果修改数据状态或跳过
   ↓
DSL：独立语言翻译器，解析语法 + 编译 Cypher + 执行，跟推理机无耦合
```

三个模块各管各的，解耦关系如下：

| 模块 | 职责 | 不负责 |
|------|------|--------|
| **大模型** | 建关系、PathFinder 过滤路径 | 不判断节点/边是否合法、不执行 DSL |
| **推理机** | 调用 DSL 拿结果 → 修改数据状态或跳过 | 不解析 DSL 语法、不编译 Cypher、不区分边类型 |
| **DSL** | 独立的语言翻译器：解析语法 → 编译 Cypher → 执行 | 不管理数据状态、不依赖推理机 |

**关键原则**：
- 推理机只是 DSL 的一个调用方（通过 `lang_classifier.execute()`），不是 DSL 的上层或内部编排器
- DSL 不依赖推理机，可被 ChatAgent、upload 管道等任何模块调用
- 数据状态（inference_state / copy_state 等）是推理机自己的事，由 graph_ops 直接操作 Cypher，不走 DSL
- 边类型统一裸 `R_*`，推理机不按前缀过滤路由

**边类型体系**：所有边统一使用裸 `R_*` 格式（10 种标准关系），推理机不按前缀过滤。

```
reasoning_ui.html → POST /api/v1/infer-on-nodes
  → reasoning_routes.py → business/reasoning/engine.py (编排)
    ├─ step0_check.py  种子本体对象合法性校验：不合法则全停，一个节点都不克隆
    ├─ step1_clone.py  克隆·建边·继承：爬祖先链+下游链(≤7层) → 批量 clone_node/clone_edge → 属性继承
    └─ step2_reason.py 边中心 BFS 推理：Gate 0(09跳过) → ①源pretreat→exec → ③边condition→成立才继续 → ⑤目标pretreat→exec → edge_card
  → 推理语义写入 → ontoL_description / ontoL_precondition_msg / ontoL_execution_msg / ontoL_impacted_by（参见 §2.3b）
  → SSE 流式推送实时日志 → sandbox_wargame / reasoning_ui
```

**两类合法性校验**：

| 校验对象 | 校验内容 | DSL 来源 | 校验失败后果 |
|---------|---------|---------|------------|
| **本体对象**（节点） | 节点自身是否合法 | 节点的 `ontoL_precondition` 属性 | 不合法 → 级联阻断下游(04) + 不执行 execution，卡片照产 |
| **关系**（边） | 关系是否成立 | 边的 `ontoL_condition` 属性 | 未写/true → 成立；显式 false → 不成立，不产卡片 |

**precondition 级联阻断**：节点 precondition 不通过 → 级联阻断自身+下游 5 个，设 copy_state=04（阻断/停止）。**阻断也继续推理**：即使节点被阻断，推理机继续遍历出边、产 edge_card。仅 09（公理不合法）直接跳过不产卡片。M_EXCEPTION 保持 04 阻断态。

**权限原则**：P1 一切推理在副本空间 / P2 图数据库即状态 / P3 节点只管自己 / P4 Precondition 级联阻断 / P5 阻断也继续推理 / P6 宽容执行 / P7 内存优先统一刷 DB。

完整规范见 [business/reasoning/REASONING_ENGINE_LOGIC.md](business/reasoning/REASONING_ENGINE_LOGIC.md)。

#### 固定边链推理的动态 SQL 数据流

固定边链推理（沙盘推演/对话入口）由 `business/reasoning/forward_reason/forward_target_chain_reason` 编排：Step 2 克隆副本并预查询多实例数据，Step 3 在副本当前属性上执行 `precondition → db_dynamic_source → execution`。推理机通过 `business.reasoning.forward_reason.graph_ops` 调用 `business.datamanage.datasource_executor`，后者根据 `/datamanage` 的 `db_code` 配置选择 SQLite、MySQL 或 Oracle 驱动；`db_name` 是目标数据库名，不是表名。查询结果只写副本节点，不修改原始节点。

```text
节点 ontoL_db_dynamic_source + 节点属性
  → graph_ops._query_dynamic_source
  → datasource_executor.execute_datasource_query（显式 query）
    或 execute_datasource_primary_query（Primary 简写）
  → 数据源 SQL 查询 → 结果行 → 副本节点动态属性
```

SQL 配置须有 `db_source.db_code`，取数方式二选一：复杂查询使用 `db_source.query`（`:字段名` 从当前节点属性绑定）；整行查询省略 `query`，在节点 `Primary` 属性中提供 JSON 对象，如 `{"table":"entity","id":123}`，`table` 为表名，其余键值为等值条件。`query` 与 `Primary` 不能同时配置。存在 `props` 时只按 `{节点属性名: 结果列名}` 映射；省略 `props` 时将结果列写入同名动态属性；显式空对象表示不写入结果列。两种方式均保护推理机内部字段。查询结果同时记录于 `ontoL_db_dynamic_source_val`。

`multi_instance.multi=true` 时，Step 2 优先预查询并按行克隆；`follow=true` 会将实例数传给下游并按序连接副本。种子属性在克隆后才赋值或预查询失败时，Step 2 先保留单副本，Step 3 用副本当前属性重查并可在运行时裂变。首次完整推理可复用已映射的预查询行；再次推理重新查询。空结果或查询错误按固定边链的宽容规则保留单节点并记录原因。详细流程见 [固定边链推理逻辑](business/reasoning/forward_reason/forward_target_chain_reason/REASONING_LOGIC.md) 与 [特殊本体推理逻辑](business/reasoning/forward_reason/forward_target_chain_reason/SPECIAL_ONTO_LOGIC.md)。

#### 推理机正确性准则（强制）

- **推理机产出数据不对时，优先修改推理机代码或图数据**，禁止大模型绕过推理机自己写分析来 cover
- **修改图数据必须事先确认**：改节点/边的 precondition、condition、execution 等配置前，必须先向用户说明要改什么、为什么改，确认后再执行
- 推理机的逻辑必须修到对为止，不能靠大模型手写分析来替代

### 2.4b 通用运行日志数据流

运行日志中心记录运行过程，不参与 Agent 决策、推理规则计算或图数据写入。采集适配位于入口路由，持久化、脱敏和查询全部由独立业务域负责。

```text
/api/v1/chat (SSE)                  /api/v1/reasoning/* (SSE)
        |                                      |
        +---------- chat_routes / reasoning_routes ----------+
                                 |
                       business/runtime_log
                   start / event / finish 生命周期
                                 |
        ontol_runtime_run (一次运行) <- 1:N -> ontol_runtime_log (步骤事件)
                                 |
              runtime_log_routes -> /runtime-logs（系统管理）
```

| 层次 | 职责 | 禁止事项 |
|---|---|---|
| 采集入口 | 将已有 SSE 事件映射为 `agent`、`chat`、`reasoner` 三类事件 | 直接写 SQL、复制脱敏规则、影响主业务 SSE |
| `business/runtime_log` | 运行生命周期、事件顺序、脱敏、分页和汇总 | 依赖特定场景页面、Agent 或推理算法实现 |
| 管理页面 | 以场景/状态/会话/类别查看运行和详情 | 嵌入定制化场景页面或作为业务交互控制台 |

查询 API 使用独立 `runtime-log:view` 权限，因为日志详情可能含经脱敏的消息和工具参数。推理治理证据继续归属 `business/governance`，不能与通用运行日志混用。完整约定见 [business/runtime_log/RUNTIME_LOG_ARCHITECTURE.md](business/runtime_log/RUNTIME_LOG_ARCHITECTURE.md)。

### 2.4c MCP 服务管理与 Agent 工具注入契约

MCP 是 Agent 的可选外部工具能力，不替换原有工具，也不改变没有 MCP 配置或权限用户的既有对话行为。

```text
/mcp-manage
  -> /api/v1/mcp/* (独立 Bearer JWT + mcp:view/edit/stdio)
  -> business/mcp/management_service
  -> infrastructure/db/mcp_repo
  -> ontol_mcp_server / ontol_mcp_tool / ontol_mcp_audit_log

/api/v1/chat
  -> 校验 mcp:execute
  -> create_agent_tool_client(原生 Agent 工具)
  -> 已启用服务 + 已完成发现 + 已显式授权工具
  -> MCPClient / SessionManager
  -> ReAct Agent（原生工具 + MCP 工具）
  -> finally 关闭 MCP 会话与 Stdio 子进程
```

| 边界 | 规则 |
|---|---|
| 服务登记 | 支持 `sse`、`streamable_http`、`stdio`；远程地址仅允许 HTTP/HTTPS，生产默认拒绝私网、回环和 URL 内凭据。 |
| 工具授权 | 服务首次成功发现前不得注入 Agent；新发现工具默认禁用，必须单工具显式授权。 |
| 命名隔离 | 管理服务强制工具名前缀；与原生 Agent 或其他 MCP 服务同名的工具不得覆盖既有工具。 |
| 权限 | `mcp:view` 查看目录和审计，`mcp:edit` 维护服务与工具授权，`mcp:execute` 允许 Agent 调用，`mcp:stdio` 单独控制主机命令型服务。 |
| 凭据与审计 | 请求头和环境变量以 `MCP_ENCRYPTION_KEY` 加密；归档服务保留操作审计，展示与日志必须脱敏。 |
| 生命周期 | 单次 Agent 流完成、异常或客户端断开时都必须释放 MCP 连接；失败连接不得阻塞原生 Agent。 |

MCP 管理业务逻辑只能位于 `business/mcp/`；路由不得直接写 SQL 或建立协议会话。Agent 只通过 `create_agent_tool_client()` 取得已筛选工具，禁止直接读取管理表或绕过授权策略。

### 2.5 全自动导入四步管线 🆕

> **详细规范见 CLAUDE.md「文件上传 & 导入 (/upload)」章节。** 本节仅列架构级数据流。

```
upload.html → POST /api/v1/upload/auto-import (SSE 四步全流程)
  Step 1 step1_classify.py   → 1a LLM 实体分类 + 1b LLM 关系提取 → 代码去重 + 图查重(标记 new/existing/conflict)
                     → ont_type 冲突 → ontol_audit_log(状态 00) → 人工审批 → 同意后导入
  Step 2 step2_template.py   → LLM 图谱构建(流转链条) + 异常补边 + 边属性 (Step 1 已标记则跳过查重)
  Step 3 step3_attributes.py  → 3a LLM 属性填写 + 3b LLM 业务模板生成
  Step 4 step4_review.py     → LLM 审查 → Snowflake ID → MERGE 图 → 审计日志
```

**核心流转链条**：`M_ENTITY→R_CONTAINS→M_SCENE→R_GOVERNS→M_ACTOR→R_VERIFIED_BY→M_QUALITY→R_GOVERNS→M_RULE→R_TRIGGERS→M_BEHAVIOR→R_PRODUCES→M_ENTITY`

**字段查询分层**：UI 配置页用单表查；LLM 管道用 `get_merged_fields()` 合并全量。不可混用。

### 2.6 LLM 自动操作安全边界（强制）🆕

全自动导入中，LLM/模型自动新增/修改数据时必须遵守以下边界，
**禁止触碰系统预设和本体模型**：

| 允许 LLM 修改 | 禁止 LLM 修改 |
|:---|:---|
| `ontol_domain_model` 业务领域节点模板 | `ontol_model` 本体模板表 |
| `ontol_domain_attr` 领域字段（`attr_is_system='0'`） | `ontol_model_attr` 本体字段（`attr_mapping='00'`） |
| | `attr_is_system='1'` 系统预设字段（任何表） |
| | `is_system='1'` 系统预设记录（任何表） |

**关键约束**：

1. **LLM 直接新增的业务字段不是系统预设**：`insert_domain_model` 写入 `is_system='0'`；
   `sync_domain_fields_from_extraction` 新增的领域字段写入 `ontol_domain_attr`，使用 `attr_is_system='0'` 且编码不得以 `ontoL_` 开头。业务模板从本体模板继承的预设字段仍使用 `ontoL_` 编码和系统标记，不属于 LLM 直接新增字段
2. 禁止通过 `attr_is_system='1'` 或 `is_system='1'` 标记任何自动生成的数据
3. 删除操作必须校验 `attr_is_system!='1'` / `is_system!='1'`，拒绝删除系统预设
4. 系统预设数据通过 `infrastructure/db/sqlite_db.seed_default_data()` 手动触发写入（INSERT OR IGNORE 幂等），不在启动时自动执行
5. 所有 37 张表的 `is_system` / `attr_is_system` 字段 **DEFAULT '0'**（非系统预设）

### 2.7 LLM 统一入口规范（强制）🆕

> 全系统大模型调用由 `business/llm_manage/llm_service.py` 统一管理（`get_llm()` / `invoke_llm()` / `list_active_llm_configs()`）。禁止直连 models.yaml / .env / resolver。详细 API 和调用示例见 CLAUDE.md「LLM 配置 (/llm-config)」章节。

---

## 3. 数据流约束

### 3.1 请求生命周期

```
HTTP Request → logging → rate limiter → auth middleware → route handler
  → orchestrator (GraphExecutor) → business (domain graph)
  → capabilities (agent/chain) → infrastructure (DB/cache)
  → Response (JSON/SSE/HTML)
```

### 3.2 状态流约束

- 所有持久化状态通过 Postgres (checkpoint) + Redis (会话缓存) + Memgraph (知识图谱) 外置
- Worker 进程无状态，可任意扩缩
- LangGraph checkpoint 线程安全，支持并发读取（写操作按 thread_id 序列化）

### 3.3 模块内部交互接口约束

产品内部模块以 Python 函数协作，不走 HTTP。每个业务模块的 `__init__.py` 是其内部交互接口唯一管理入口：

```text
调用模块 -> from business.<domain> import <capability>
         -> business/<domain>/__init__.py
         -> 模块内部 service / engine / repository
```

- 调用方不得导入目标模块的 `*_service.py`、repository、engine、`internal/`、私有函数或基础设施对象。
- `gateway/routes/` 只负责 HTTP/SSE 适配，不能充当模块间通道或承载业务实现。
- `business/api/` 只保留存量兼容，不作为新增模块交互入口。

详细的接口、数据归属、兼容升级和迁移要求见 [业务模块内部交互接口规范](docs/module-interface-standard.md)。

---

## 3a. 数据库抽象层（强制）🆕

> **定位**：在 `infrastructure/db/` 层建立统一的数据库抽象接口，切换 SQLite/MySQL/Oracle 只需替换 backend 实现类，业务 Repo 零改动。

### 3a.1 分层职责

| 层级 | 目录 | 职责 |
|------|------|------|
| **抽象接口** | `infrastructure/db/db_driver.py` | 定义 `DatabaseDriver` 抽象类 — execute / fetchone / fetchall / transaction (async + sync) |
| **具体实现** | `infrastructure/db/drivers/sqlite_driver.py` | 实现 `DatabaseDriver`，封装 sqlite3 方言差异 |
| **具体实现** | `infrastructure/db/drivers/mysql_driver.py` (将来) | 实现 `DatabaseDriver`，封装 pymysql 连接池 |
| **具体实现** | `infrastructure/db/drivers/oracle_driver.py` | 实现 `DatabaseDriver`，封装 oracledb thin 模式（`?`→`:N` 占位符转换） |
| **业务 Repo** | `infrastructure/db/base_repo.py` | 注入 `DatabaseDriver`，提供通用 CRUD 模板 |
| **业务 Repo** | `infrastructure/db/ontology_repo.py` / `sys_repo.py` / `user_repo.py` | 继承或聚合 Repo，写领域 SQL，不直接 import 具体 DB 驱动 |

### 3a.2 目录结构

```
infrastructure/db/
├── db_driver.py              # DatabaseDriver ABC + get_driver() 工厂
├── base_repo.py              # BaseRepository（注入 driver）
├── drivers/
│   ├── __init__.py
│   ├── sqlite_driver.py      # SQLiteDriver(DatabaseDriver)
│   ├── mysql_driver.py       # MySQLDriver(DatabaseDriver) — 将来
│   └── oracle_driver.py      # OracleDriver(DatabaseDriver) — oracledb thin
└── ...
```

### 3a.3 关键约束

| # | 约束 | 说明 |
|---|------|------|
| ① | 抽象层放在 `infrastructure/db/`，不要放到 `common/` | `common/` 只放配置、Schema、异常、工具函数，禁止依赖任何上层或同层模块（§1.4） |
| ② | 业务层通过抽象接口调用，禁止直接 import 具体实现 | `ontology_repo.py` 应当 `from infrastructure.db.db_driver import DatabaseDriver`，而不是 `import sqlite3` 或 `import asyncpg` |
| ③ | 切换数据库时只需替换具体实现，业务 Repo 零改动 | `config/.env` 中改 `DB_TYPE=mysql` + 连接参数 → 工厂自动注入 `MySQLBackend` |
| ④ | 禁止在抽象层写业务逻辑 | `infrastructure/db/` 只允许做：对象映射、连接池、事务管理、SQL 生成。任何业务判断属于 `business/` 层（§1.4） |

### 3a.4 抽象接口设计

**db_driver.py**：

```python
class DatabaseDriver(ABC):
    """数据库驱动抽象协议。切换数据库只需替换实现类，业务 Repo 零改动。"""

    @abstractmethod
    async def execute(self, sql: str, params: tuple = ()) -> Any: ...
    @abstractmethod
    async def fetchone(self, sql: str, params: tuple = ()) -> Optional[dict]: ...
    @abstractmethod
    async def fetchall(self, sql: str, params: tuple = ()) -> list[dict]: ...
    @abstractmethod
    async def transaction(self) -> AsyncIterator["DatabaseDriver"]: ...
    @abstractmethod
    async def close(self) -> None: ...
    # 同步接口
    @abstractmethod
    def execute_sync(self, sql: str, params: tuple = ()) -> Any: ...
    @abstractmethod
    def fetchone_sync(self, sql: str, params: tuple = ()) -> Optional[dict]: ...
    @abstractmethod
    def fetchall_sync(self, sql: str, params: tuple = ()) -> list[dict]: ...
```

**base_repo.py**（注入 driver，不 import 具体驱动）：

```python
from infrastructure.db.db_driver import DatabaseDriver

class BaseRepository:
    def __init__(self, driver: DatabaseDriver):
        self._driver = driver  # 注入而非硬编码 sqlite3.connect

    async def select_one(self, sql: str, params: tuple = ()) -> Optional[dict]:
        return await self._driver.fetchone(sql, params)
```

> ⚠️ **列名引号规范**：`insert_sync` / `update_sync` / `upsert_sync` 及其 async 版本共 7 个方法，拼接 SQL 时所有列名必须用 `"col"` 双引号包裹，防止 `order`、`check` 等 SQLite 保留字导致语法错误。

**工厂函数**（配置驱动，一键切换）：

```python
def get_driver() -> DatabaseDriver:
    settings = get_settings()
    if settings.db_type == "sqlite":
        from infrastructure.db.drivers.sqlite_driver import SQLiteDriver
        return SQLiteDriver(settings.sqlite_db_path)
    elif settings.db_type == "mysql":
        from infrastructure.db.drivers.mysql_driver import MySQLDriver
        return MySQLDriver(host=settings.mysql_host, ...)
    elif settings.db_type == "oracle":
        from infrastructure.db.drivers.oracle_driver import OracleDriver
        return OracleDriver(host=settings.oracle_host, port=settings.oracle_port,
                            service_name=settings.oracle_service_name, ...)
```

### 3a.5 切换数据库工作量对比

| 场景 | 改动量 |
|------|--------|
| 未加 Backend 抽象前 | 改 20+ 个文件的 `sqlite3.connect()` → 所有业务 Repo 连带崩溃风险 |
| 加 Driver 抽象后 | ① 新增 1 个 `drivers/mysql_driver.py` ② 改 `config/.env` 一行 `DB_TYPE=mysql` → 零业务代码改动 |

---

### 3a.6 双库物理隔离（强制）🆕

`ontol.db`（业务库）与 `ontol_sys.db`（系统库）严格物理隔离：

| 维度 | ontol.db | ontol_sys.db |
|------|----------|--------------|
| **表范围** | 本体模型、场景、LLM、副本、审核等业务表 | RBAC 14 张表（用户/角色/权限/菜单/部门/日志） |
| **DDL 创建** | `create_sqlite_db()` → `_conn._exec()` | `_ensure_sys_db()` → 直接 `CREATE TABLE IF NOT EXISTS`（不依赖 ontol.db） |
| **种子写入** | `seed_default_data()` → `_conn._exec()` | `_conn._exec()` → `_sys_conn._exec()` |
| **驱动获取** | `get_driver()` | `get_sys_driver()` |
| **禁止** | 出现任何 `ontol_sys_*` 表 | 出现业务表 |

**约束**：
- 业务库 DDL 和种子数据中不出现任何 `ontol_sys_*` 表
- `_MIGRATE_TABLES`（自动补列迁移）仅覆盖业务表
- 系统库首次启动自包含建表，不依赖业务库结构

---

## 4. 错误处理约束

### 4.1 异常层次

```
AppException (必继承)
├── ValidationError         → HTTP 400
├── AuthenticationError     → HTTP 401
├── AuthorizationError      → HTTP 403
├── NotFoundError           → HTTP 404
├── RateLimitError          → HTTP 429
├── WorkflowError           → HTTP 500
├── ModelError              → HTTP 502
├── InfrastructureError     → HTTP 503
├── ConfigurationError      → HTTP 500
└── ReasonerError           → HTTP 502 (自动降级)
```

### 4.2 各层异常使用规则

| 层 | 抛出 | 捕获 |
|----|------|------|
| gateway | 不抛业务异常（转换 HTTPException） | 捕获所有 AppException → HTTPException |
| orchestrator | WorkflowError | 捕获 capabilities 层的异常 → WorkflowError |
| capabilities | ModelError | 捕获 infrastructure 层异常 → ModelError |
| infrastructure | InfrastructureError | 不捕获上层异常 |
| common | 定义异常类（不抛出也不捕获） | — |

### 4.3 宽容执行 (Tolerant Execution v1.0)

> `obj.get("field")` 不抛异常、缺字段默认放行、前端 `undefined` 用 `?.`。详见 CLAUDE.md「设计原则 — 宽容执行」。

---

## 5. 配置约束

### 5.1 配置来源优先级

```
Redis 动态配置  >  环境变量  >  .env 文件  >  Settings 默认值
```

### 5.2 环境变量命名

- 所有配置项使用 `UPPER_SNAKE_CASE`
- 数据库 URI: `POSTGRES_URI`, `REDIS_URI`
- API Key: `<PROVIDER>_API_KEY` (如 `ANTHROPIC_API_KEY`)
- 不得在代码中硬编码任何连接字符串或凭据

### 5.3 配置读取入口

- **静态配置**: 唯一入口 `config/settings.py::get_settings()`
- **数据库路径**: 统一通过 `get_settings().sqlite_db_path`，禁止各模块硬编码路径
- **动态配置**: 唯一入口 `infrastructure/config/dynamic.py::DynamicConfig`

### 5.4 `.env` 配置项全表

| 变量 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| **应用** | | | |
| `APP_VERSION` | str | `0.0.0` | 产品版本号 |
| `DEBUG` | bool | `false` | 调试模式 |
| `CORS_ORIGINS` | list[str] | `["*"]` | CORS 允许来源 |
| **鉴权** | | | |
| `JWT_SECRET` | str | `ontol-dev-secret-...` | JWT 签名密钥 |
| `JWT_EXPIRE_MINUTES` | int | `480` | JWT 过期时间（分钟），默认 8h |
| `HARNESS_API_KEY` | str | 未配置 | `/v1/*` 独立接口密钥；未配置时仅允许有效 Bearer JWT |
| **Redis** | | | |
| `REDIS_URI` | str | `redis://localhost:6379/0` | Redis 连接 URL |
| `REDIS_PASSWORD` | str | `""` | Redis 密码（优先级高于 URI 中的密码） |
| `REDIS_DB` | int | `0` | Redis 数据库编号 |
| **限流** | | | |
| `RATE_LIMIT_PER_MINUTE` | int | `60` | `/api/*` 和 `/v1/*` 每来源 IP 的 60 秒滑动窗口上限；非正数关闭 |
| **数据库** | | | |
| `DB_TYPE` | str | `sqlite` | 数据库类型：`sqlite` / `mysql` / `oracle` |
| `SQLITE_DB_PATH` | str | `infrastructure/db/ontol.db` | 本数据库文件路径（业务表） |
| `SQLITE_SYS_DB_PATH` | str | `infrastructure/db/ontol_sys.db` | 系统数据库文件路径（RBAC 14 张表） |
| `MYSQL_HOST` | str | `localhost` | MySQL 主机 |
| `MYSQL_PORT` | int | `3306` | MySQL 端口 |
| `MYSQL_USER` | str | `root` | MySQL 用户名 |
| `MYSQL_PASSWORD` | str | `""` | MySQL 密码 |
| `MYSQL_DATABASE` | str | `ontol` | MySQL 数据库名 |
| `ORACLE_HOST` | str | `localhost` | Oracle 主机 |
| `ORACLE_PORT` | int | `1521` | Oracle 端口 |
| `ORACLE_USER` | str | `""` | Oracle 用户名 |
| `ORACLE_PASSWORD` | str | `""` | Oracle 密码 |
| `ORACLE_SERVICE_NAME` | str | `""` | Oracle 服务名（优先） |
| `ORACLE_SID` | str | `""` | Oracle SID（service_name 为空时用） |
| **Memgraph（图数据库）** | | | |
| `NEO4J_URI` | str | `bolt://127.0.0.1:7687` | Memgraph Bolt 连接地址 |
| `NEO4J_USER` | str | `neo4j` | Memgraph 用户名 |
| `NEO4J_PASSWORD` | str | `12345678` | Memgraph 密码 |
| **LLM 模型** | | | |
| `ANTHROPIC_API_KEY` | str | — | Anthropic API Key（敏感） |
| `OPENAI_API_KEY` | str | — | OpenAI API Key（敏感） |
| `CUSTOM_LLM_BASE_URL` | str | — | 自定义 LLM Base URL（DeepSeek 等 OpenAI 兼容） |
| `CUSTOM_LLM_API_KEY` | str | — | 自定义 LLM API Key |
| **日志** | | | |
| `LOG_LEVEL` | str | `INFO` | 日志级别 |
| **MCP 管理** | | | |
| `MCP_ENCRYPTION_KEY` | str | — | MCP 请求头和 Stdio 环境变量的独立加密密钥；生产必须设置 |
| `MCP_ALLOW_PRIVATE_NETWORK` | bool | `false` | 是否允许远程 MCP 连接私网或回环地址；仅开发联调时显式开启 |
| `MCP_STDIO_ALLOWED_COMMANDS` | list[str] | `[]` | Stdio MCP 可执行命令精确白名单；空列表即拒绝全部 |
| `MCP_STDIO_ALLOWED_WORKDIRS` | list[str] | `[]` | Stdio MCP 工作目录精确白名单；填写工作目录时必须命中 |

> **数据库连接分层**：
> - **系统库** (`SQLITE_SYS_DB_PATH`) — 全局鉴权/RBAC，不随项目切换，走 `.env`
> - **业务库** (`SQLITE_DB_PATH`) — 默认路径，运行时由项目数据源覆盖，走 `getDbConfig()`
> - **图数据库** (`NEO4J_*`) — 默认连接，运行时由项目数据源覆盖，走 `getDbConfig()`

---

## 6. 模块约束文档索引

| 模块 | 文档 | 说明 |
|------|------|------|
| gateway | [gateway/GATEWAY.md](gateway/GATEWAY.md) | HTTP API 规范、中间件约束、路由设计 |
| orchestrator | [orchestrator/ORCHESTRATOR.md](orchestrator/ORCHESTRATOR.md) | 图构建/执行约束、状态管理规范 |
| business | [business/BUSINESS.md](business/BUSINESS.md) | 业务域组织规范、MasterAgent 调度规则 |
| business/governance | [GOVERNANCE_PRODUCT_SPEC.md](business/governance/GOVERNANCE_PRODUCT_SPEC.md) | 🆕 本体治理规范：发布生命周期、门禁白名单、快照脱敏、规则版本与推理证据 |
| capabilities | [capabilities/CAPABILITIES.md](capabilities/CAPABILITIES.md) | 能力层总览、跨子模块约束 |
| capabilities/agents | [capabilities/agents/AGENTS.md](capabilities/agents/AGENTS.md) | Agent 实现约束、ReAct 规范 |
| capabilities/prompts | [capabilities/prompts/PROMPTS.md](capabilities/prompts/PROMPTS.md) | Prompt 管理规范、模板语法 |
| capabilities/graph_reasoner | [capabilities/graph_reasoner/GRAPH_REASONER.md](capabilities/graph_reasoner/GRAPH_REASONER.md) | 图推理引擎约束 |
| common | [common/COMMON.md](common/COMMON.md) | 公共代码约束、配置与异常规范 |
| database | [DB_SCHEMA.md](DB_SCHEMA.md) | 🆕 全系统唯一表目录（71 张表完整字段定义） |
| infrastructure | [infrastructure/INFRASTRUCTURE.md](infrastructure/INFRASTRUCTURE.md) | 基础设施约束、连接池规范 |
| tests | [tests/TESTS.md](tests/TESTS.md) | 测试策略与覆盖要求 |

---

## 7. 技术栈约束

| 组件 | 版本/方案 | 约束 |
|------|----------|------|
| Python | 3.14 | 必须 |
| FastAPI | latest | 异步优先，SSE 用 StreamingResponse |
| LangChain | 0.3 | 能力层统一入口 |
| LangGraph | 0.3 | 编排层统一入口 |
| Pydantic | v2 | 配置与数据校验 |
| Memgraph | Neo4j 兼容 | 图存储，Bolt 协议连接 |
| SQLite | 通过 DatabaseDriver 抽象层访问 | 本体模型 + 场景元数据 — `config/.env` 设 `DB_TYPE=mysql`/`oracle` 即可切换 |
| ChromaDB | 1.x | 向量数据库 — `ontol_ontology_knowledge`(本体索引) + `ontol_episodic_memory`(情景记忆) 双 collection |
| Redis | 可选 | 权限缓存、API 共享限流；不可用时限流仅在单进程内有效；Celery broker |
| Jinja2 | FastAPI 集成 | 服务端模板渲染 |
| structlog | latest | 结构化日志 |

---

## 8. 数据库表

> **全系统唯一表目录见 [DB_SCHEMA.md](DB_SCHEMA.md)**。ARCHITECTURE.md 不重复列表，仅说明架构约束。

### 8.1 SQLite + ChromaDB — 71 张表 + 3 个向量库 (三库分离)

| 库 | 数量 | 说明 |
|----|:--:|------|
| `ontol.db` | 49 | 本体模型、业务领域、场景、对话、副本、LLM、项目管理、编码设置、AI 记忆、任务编排、本体治理等业务表 |
| `ontol_sys.db` | 14 | RBAC 系统管理表（用户/角色/权限/菜单/部门/日志） |
| ChromaDB | 2 个 collection | 本地持久化的 `ontol_ontology_knowledge`(本体向量索引) + `ontol_episodic_memory`(情景记忆)；当前无远程 IP 切换实现 |

表编号 1~71，完整字段定义见 [DB_SCHEMA.md §二](DB_SCHEMA.md#二所有表结构)。分类统计见 [DB_SCHEMA.md §三](DB_SCHEMA.md#三表分类统计)。

**非标准表**（INTEGER 自增主键，无 9 通用字段）：ontol_datasource(16), ontol_scheduled_jobs(45), ontol_task_flow(46), ontol_task_nodes(47), ontol_task_edges(48), ontol_task_execution(49), ontol_task_node_execution(50)。

**新增表**：ontol_project_role_relation(29.2) — 项目-角色绑定；ontol_data_his(54), ontol_node_scene_relation(55)；本体治理 4 张 — ontol_ontology_release(68) / ontol_governance_rule(69) / ontol_inference_run(70) / ontol_inference_proof(71)，均为 append-only 审计表（`snapshot_*` 与 `definition_*` 由数据库触发器禁止改删），不参与 ontol_* 通用 9 字段迁移，时间/操作人用 `created_at`/`created_by` 系列列名。

### 8.2 Memgraph (图数据库)

### 8.2 Memgraph (图数据库)

**ID 体系（强制）**：

| 层 | 类型 | 规则 |
|----|:--:|------|
| Memgraph | **int** | 存 int64 |
| Python | **int** | 读写用 int，`$sf` int 参数 |
| Python → 前端 | **string** | `str(node["snowflake_id"])` 或 SnowflakeEncoder |
| 前端 JS | **string** | 禁止 `Number()` |
| 前端 → 后端 | **string** | 后端 `int(value)` 转回 int |
- **边属性**：仅支持标量类型（string/int/bool），不支持嵌套 JSON/Map

---

## 9. 前端 UI & 自适应规范

> 📄 完整的 Web 前端规范已迁移至 [webAPP/WEB_STANDARDS.md](webAPP/WEB_STANDARDS.md)，包括 CSS 变量体系、黑白主题双模、响应式断点、字体字号、HTML 模板规范、JS 代码规范、第三方组件引入、版本号规范、命名全链路一致、检查清单等。

---

## 10. 变更历史

> 完整版本历史见 [PRODUCT_VERSION.md](PRODUCT_VERSION.md)。

### 6.4.5 (2026-10-14) — 系统字段编码契约

- `ontoL_` 是系统预设字段的唯一判定前缀；`M_ROOT`、`R_ROOT` 及子类字段继承到业务模板后仍是系统字段，自定义字段不得占用此前缀。
- 图生成、导入、推理、DSL、沙盘、页面及内置提示词上下文使用完整字段编码；图定位用的 `snowflake_id` 等内部键与对应 `ontoL_` 属性并存且保持一致，无前缀同名字段不作为兼容别名。
- 产品细则见 [业务实体与特征本体规范](docs/domain-feature-ontology-standard.md)，DSL 属性引用约束见 [DSL 架构](business/ontoL_languages_dsl/DSL_ARCHITECTURE.md)。

### 6.4.4 (2026-10-13) — 图接口保护与本体检索索引

- `/v1/*` 独立密钥或有效 Bearer JWT；`/api/*` 和 `/v1/*` 按来源 IP 限流，Redis 不可用时进程内降级。
- 本体索引从 Memgraph 分页读取，在 Chroma 临时 collection 中完成写入后切换；重建脚本验证索引数量和样本检索。
- SQLite 双库、Chroma SQLite 和向量段文件随 Git 与离线 Docker 应用镜像交付；当前 Agent 及图 CRUD 尚未接入 Chroma 自动检索/同步，详见 [本体检索与图接口架构](docs/rag-and-graph-api-architecture.md)。

### 6.3.0 (2026-10-01) — 本体治理模块 + 治理链路缺陷修复 + 表数同步

- **新增本体治理模块**：页面 `/governance`（页面路由 `page_routes.py`）+ [gateway/routes/governance_routes.py](gateway/routes/governance_routes.py)（15 端点）+ [business/governance/](business/governance/)（`__init__.py` 21 个公开能力 + `governance_service.py`）+ 4 张表（ontol_ontology_release / ontol_governance_rule / ontol_inference_run / ontol_inference_proof）。治理 API 一律独立校验 Bearer JWT + 权限 `governance:view`/`governance:edit`/`governance:approve`，菜单 45 默认只授 SUPER_ADMIN。
- **发布生命周期**：`DRAFT→APPROVED→PUBLISHED→DEPRECATED`，同一时刻仅一个 `PUBLISHED`。创建草稿即冻结规范化快照 + SHA-256；快照与规则定义由触发器禁止改删；发布必经质量门禁，并把快照校验和、规则集校验和、原始图指纹、门禁引擎版本写入该版本的门禁证书。
- **质量门禁三合一**：① 快照元数据（模型/字段编码唯一、模型是否有字段）② 已发布声明式规则（白名单 `model_codes_unique`/`attribute_codes_unique`/`every_model_has_attributes`）③ 全量原始图实例（本体映射 + 必填字段 + 图指纹）。图不可达 / 超出校验上限 / 未知 ont_type 均判阻断；写入 `PUBLISHED` 前再次扫描图且指纹必须一致。
- **推理证据链**：推理机 `/run` 与 `/walk-edge-chain` 接入证据落库 —— SSE 每个事件按运行内单调序号写 `ontol_inference_proof`，客户端断开标记 `CANCELLED`、异常标记 `FAILED`；请求参数与证据递归脱敏，按 `sequence_no` 游标分页。
- **影响分析**：以最新已发布快照为基线做模型/字段 Diff，只扫描已注册引用键（`ontol_model_id`/`model_code` 等）命中的语义映射、画布节点与节点配置，结果稳定排序 + 游标分页，未覆盖范围在 `coverage.excluded` 明确声明。
- **修复**：① 快照脱敏对结构化 JSON 列按文本截断 2000 字符 → 规则定义 JSON 非法、门禁 500，改为按对象递归脱敏后重序列化，定义不可解析时显式判阻断 ② 图门禁用 Memgraph 原生 `id(n)` 分页（违反 §C6 ID 体系）→ 改 `coalesce(snowflake_id,-1)`，并抽出 `ontology_graph_repo.scan_raw_nodes_batch()`，业务层不再直连 `get_driver()` ③ 证据写入与终态落库吞异常（违反 E1）→ 改为回滚后抛出，错误分支删除重复写入 ④ 路由与推理机绕过模块入口直连 `governance_service` → 统一走 `business.governance` ⑤ 页面「重新计算」把 MouseEvent 当 cursor 传后端 → 422 ⑥ 规则夹具 `input.snapshot = null` 通过校验后执行崩溃（AttributeError → 500）⑦ 治理异常继承 `ValueError`（违反 COMMON.md §4.2 MUST）→ 改继承 `AppException`（409/404）。
- **文档同步**：CLAUDE.md / AGENTS.md 补治理页面 · 路由 · 权限粒度表 · 权限分配矩阵 · 目录树 · 功能章节；DB_SCHEMA.md 补 4 张表（§68~§71，总计 67→71）；ARCHITECTURE.md 表数 59→71、目录树与模块文档索引；PRODUCT_VERSION.md + `config/.env`/`.env.example` 版本 6.2.0→6.3.0。

### 6.2.0 (2026-08-31) — view-model 大模型建议/推演轨迹 + 沙盘/态势布局统一 + 父子布局 bug 修复

- **大模型建议**：view-model 底部新增「💡 大模型建议」按钮，点击收集当前图数据概要（节点/边总数、类型分布、节点清单）→ `POST /api/v1/chat`（`tool_mode='chat_only'`）→ SSE 流式建议弹窗。后端 `page_routes.view_model_page` 增加 `model_groups`/`default_model`。
- **推演轨迹**：view-model 点击节点 → 清空其他节点、只保留当前节点，沿下游出边 BFS 展开轨迹（`loadNeighborhood` + `_applyTrajectoryLayout` 分层布局），URL 加 `?node_id=<雪花ID>`（节点模式）。
- **沙盘/态势布局统一**：`sandbox-wargame` / `sandbox-wargame-situation` 首屏默认布局统一为 level 分列 + 父子对齐（`_applyLevelLayout`，与 /ontology 一致）。
- **父子布局 bug 修复**：`_applyLevelLayout` 的 `roots.forEach` 中 `String(rootId)` 误将节点对象转成 `"[object Object]"`，导致 `childrenMap` 查空、父子关系丢失、所有节点当叶子堆叠。改为 `String(rootId.id)`。
- **关闭默认排序**：`loadAndRender` 移除 `nodeData.sort(...)`（level+name 排序），保持后端数据原始顺序。

### 6.1.0 (2026-08-31) — view-model 三栏式本体建模界面

- **三栏布局重构**：`/view-model` 从 ReactFlow 图编辑页改造为三栏式领域建模界面（Header + 左模型目录树 240px + 中间画布 + 右属性面板 300px + 底部校验/评审状态栏），页面名称「视图模式」不变。
- **左模型目录树**：`GET /ontology-models/tree?exclude_relations=true`，实体本体按产品标准数字升序 M1-M8 + ME/MT（共 10 类），点击按 `ont_type` 过滤中间图。
- **中间画布 Tab**：模型图（复用 ReactFlow 查询图）/ 结构化编辑（表格可改 name）/ YAML（节点边序列化文本）。
- **右元素详情**：当前元素名称/描述 + 统计卡片（属性/行为/查询/Mapping）+ 「被引用于」入边引用 chips（复用 GraphSidebar 属性详情）。
- **底部状态栏**：校验扫描（DSL `$.attr("X")` 引用字段存在性）+ AI修复/提交评审占位按钮（评审流程后续接入）。
- **功能裁剪**：移除原工具栏的增删改查/搜索/场景管理入口，查询图仅保留 ReactFlow 展示 + 节点点击详情。

### 6.0.0 (2026-08-31) — 动态接口（dynamic-api）执行规范修复

- **body 格式修复**：`graph_ops.py::_query_dynamic_source` 的 dynamic-api 分支，`api_params` 由 `str(dict)`（Python repr 单引号，非 JSON）改为 `json.dumps(api_params, ensure_ascii=False)`，修复服务端按 `application/json` 解析失败返回 422。
- **响应格式归一**：`dynamic_api_executor.py::_parse_json_rows` 支持 `{"code":200,"data":[...]}` 包裹格式，自动提取 `data` 字段为行列表（裸数组 `[...]` 兼容不变），保持和其他接口数据格式一致。
- **中文占位符**：`graph_ops.py::_PARAM_RE` 正则加中文范围 `一-鿿`，`:商品名称` 等中文占位符从当前节点同名属性取值替换（英文 `:PJID` 兼容不变）。

### 5.4.5 (2026-08-29) — 主键体系固化 + 树 URL 参数 + 拆 JS 改 jQuery + 特征本体字段完整继承

- **主键体系（F3 强制）**：`id`=uuid 主键（二维表）、`snowflake_id`=雪花ID（图）、`code`=业务编码（仅给业务人员，禁止当技术主键）。`ontol_datasource_type` 的 id 从编码（DB_ORACLE 等）改为 uuid + `code` 字段；`current_project_datainfo.py` 改用 id 判断。
- **树节点 URL 参数**：所有带左侧树形组件的页面，点击任意树节点都必须写入 `?tree_id=节点主键`；无论节点用于加载详情、筛选列表或切换工作区，刷新、复制链接和浏览器前进/后退均从该参数恢复状态。`treeSidebar.js` 组件加 `urlParam` 通用能力（点击写参数 + 初始化自动 `selectById`），且必须保留其他业务查询参数；禁止以 `id`、DOM 选中态或本地存储替代。
- **拆 JS + 改 jQuery**：`dictionary`、`ontology_template` 两页内联 JS 拆到独立 `.js` 文件（`dictionary.js`/`ontology_template.js`），原生 DOM 全部改 jQuery。
- **特征本体字段完整继承**：`sync_feature_preset_fields` 补齐 `attr_default_value`/`attr_is_system` 等完整字段；预设字段默认值可编辑（`update_domain_field` 仅放行 `default`）、切换本体模板提示清空重继承。
- **弹窗规范固化**：所有弹窗只能点关闭按钮（X/取消）关闭，禁止点蒙层关闭。
- **字段新增**：`ontol_feature_model.relation_type`（关系类型，R_* 下拉）、`ontol_dynamic_api.content_type`（数据格式 00=json/01=form-urlencoded/02=multipart/03=text）。

### 5.4.4 (2026-08-13) — 节点局部更新修复 + 撤销自制拖拽存库

- **关键修复**：`PUT /ontology/nodes/{id}` 路由不再自动计算 `removed_keys`（旧属性对比新属性），改为只接收前端显式传 `remove_keys`。修复了页面保存节点时只传 `name` 导致 `ont_type`/`code`/`side` 等全部字段被删除的严重 bug。
- **`NodeUpdate` 模型扩展**：新增 `remove_keys: Optional[list[str]]` 字段，前端需要删除属性时显式传入。
- **撤销自制 `_onNodeDragStop`**：系统没有拖拽自动保存到后端的操作，所有写操作必须通过按钮点击+用户确认。已从 `graph_sidebar.js` 和三页面中删除。

### 5.4.3 (2026-08-13) — CRUD 不整体刷新画布 + 雪花ID精度保护

- **CRUD 画布更新原则**：增删改节点/边 → `_setNodes/_setEdges` 函数式更新只动局部；搜索/过滤/重置 → `loadAndRender` 全量刷新。`saveNodeProps` / `createNode` / `createEdge` / `deleteFromCanvas` 全部遵循。
- **雪花 ID onclick 精度保护**：`saveNodeProps` onclick 中 `n.id` 加单引号包裹为字符串，防止 18 位 Snowflake ID 在 JS 中丢失精度（`874958759397658624` →  `874958759397658600`）。
- **`setupGraphState` 支持函数式更新**：`_setNodes(fn)` / `_setEdges(fn)` 支持 React 函数式 setState，同时同步 `_nodesCache`。
- **ontology.js 初始加载走 `_setNodes`**：修复 `_getNodes()` 返回空数组问题，`_nodesCache` 在初始加载时也被填充。
- **注释规范化**：`saveNodeProps` / `createNode` / `createEdge` 新增函数 docstring、变量注释、if/for 注释。

### 5.4.2 (2026-08-13) — JS 拆分规范化 + 数据模式全局化 + CRUD 统一

- **JS 拆分规范化**：ontology / chat-modify-onto / view-model 三页面内联 JS 全部提取到独立 `.js` 文件（`ontology.js`/`chat_modify_onto.js`/`view_model.js`），HTML 模板只留 `<script src="...">` 引用
- **数据模式全局化**：三页面均支持 `searchtype=base|all|copy` URL 参数，默认 `base`（仅原始数据），`dataModeBar.html` 共享按钮组件
- **CRUD 共享统一**：`addEdgeSidebar()` → `GraphSidebar.prepareAddEdgeSidebar()`，`deleteSelected()` → `GraphSidebar.deleteFromCanvas()`，`_addEdgeNodes` → `graph_sidebar.js` 全局变量
- **E1 禁止吞异常**：CLAUDE.md 规范重构，E1 改为"禁止吞异常吞日志"，前端需 `alert()` 弹窗、后端需 `log.error` 或抛异常，旧 E3a 删除
- **画布全局状态规范**：`graph.js` 声明 `GraphCanvas` 为唯一写入口 + `_nodesCache/_edgesCache` 唯一数据源，页面只读 `_getNodes/_getEdges`
- **deleteSelected 重复 if 修复**：三页面的 `if (selectedNode) {` 重复行导致括号不平衡，已修正
- **view_model 双 return 修复**：删除死代码冗余 `return`

### 5.4.1 (2026-08-12) — 态势推演成熟化 + 全链路无edge_type + 画布删除优化

- **ForcePanel 兵力态势共享组件**：`webAPP/templates/components/forcePanel/`，红方/蓝方兵力面板，按 ont_type 过滤 M_ENTITY，支持经纬度、分组统计，可关闭可折叠
- **全链路模式支持无 edge_type**：`cope_mode="02"` 不传 edge_type 时，`fullChainPath` 默认全量下游 BFS，不限制边类型
- **推理诊断修复**：`walk_edge_chain_by_mode` 寻路为空时诊断信息 `get_node/get_outgoing_inference_edges` 参数 int 化
- **画布删除不刷新全页**：3 页面（ontology/chat-modify-onto/view-model）`deleteSelected` → `GraphSidebar.deleteFromCanvas`，直接操作 ReactFlow state 移除节点+关联边
- **节点编辑保存**：`GraphSidebar.renderNodeDetail` 默认显示 💾保存/🗑删除 按钮，`saveNodeProps` 共享收集表单字段、调 API、同步画布
- **关系类型全部改下拉**：ontology/view-model/chat-modify-onto 三页面 + GraphSidebar 边详情编辑，统一用 `<select>` 下拉，数据从 `schemaData.relationship_types` 动态获取中文名
- **创建节点过滤系统字段**：3 页面过滤 `snowflake_id / source_id / copy_version / id / create_time / update_time`
- **上传页属性值内联编辑**：实体卡片和关系行的属性值点击即可编辑，blur/Enter 保存，同步 JSON 编辑器和数据模型
- **DB 文档更新**：DB_SCHEMA.md 新增 3 张态势表（27a/27b/27c），模块统计同步更新
- **代码规范强化**：CLAUDE.md 新增 `ont_type` 唯一来源规范（禁止 `labels[0]` / `LABEL_ONT_MAP` 兜底）+ 画布全局状态管理规范（`GraphCanvas` 唯一写入口）

### 5.4.0 (2026-08-11) — 态势推演完全独立模块 + 雪花ID自动生成

- **态势推演独立模块**：`/sandbox-wargame-situation` + `/sandbox-wargame-situation-copy-forward-chain`，前后端+数据库全隔离
  - 前端：独立 HTML + JS + 3 个共享层副本（`situation_cope_api.js` / `_core.js` / `_graph.js`），`COPE_API` 指向 `/api/v1/situation-cope-versions`
  - 后端：`situation_service.py` + `situation_repo.py` + 独立路由组
  - 数据库：3 张独立表 `ontol_situation_cope_config` / `_version_relation` / `ontol_chat_situation_cope_version_relation`
  - 原则：态势改自己的 JS，冲突时覆盖函数，不碰共享代码
- **雪花 ID 自动生成**：`create_edge` 未传 snowflake_id 时调用 `new_snowflake_id()` 自动生成 int64
- **`new_snowflake_id()` 通用函数**：`business/tool/snowflake.py` 新增单 ID 生成函数
- **菜单更新**：沙盘推演改为父级下拉，子项：沙盘推演（原版）+ 态势推演（新）

### 5.3.3 (2026-08-11) — 节点颜色以 ont_type 为唯一来源 + 关系类型下拉查 DB + 推理引擎 3 处防御修复

- **节点颜色以 `ont_type` 为唯一来源（强制）**：所有 ReactFlow 页面的节点颜色、CSS className、侧边栏分类、本体筛选，必须以 `properties.ont_type` 为唯一来源，**禁止用 Memgraph 图数据库标签判断**。`LABEL_COLORS` key 改为 M_* 格式。禁止任何兜底逻辑——数据层缺 `ont_type` 就去补数据，程序层不准用 label 掩盖。
- **关系类型下拉从 DB 查**：`graph_memory.get_schema()` 从 `ontol_model` 表查 `R_%` 类型补齐到 `relationship_types`
- **推理引擎 3 处修复**：① `expand_downstream` 补 `e.copy_version` 过滤（副本边泄漏导致引擎克隆失败）；② `filter_engine` / `walk_edge_chain` 克隆前先 `clear_cope_nodes`（已有副本不再跳过）；③ `clone_node` 拒绝克隆已有 `copy_version` 的节点（防副本污染扩散）
- **engine API 接口分工明确**：`walk_edge_chain_by_mode`（全流程，清旧+克隆+推理）/ `re_infer_cope`（再次推理，不克隆）/ `reclone_by_cope_mode`（重新克隆，不推理）
- **edge_card 响应规范文档**：`business/reasoning/forward_reason/forward_target_chain_reason/EDGE_CARD_SPEC.md` — 格式/字段/三种形态/状态编码/推理管线 6 步
- **`get_driver` / `get_sys_driver` 注释**：`get_driver` → 业务库 `ontol.db`；`get_sys_driver` → 测试用 `ontol_sys.db`

### 5.0.1 (2026-07-31) — 对话调整 AI 修改标准化 + DDL/文档全面同步

- **AI 修改流程标准化**：chat_modify_onto_agent 新增 `log_model_change` 工具（调用 `business.updateLog.insert_model_change()` → `ontol_model_change_log` + `_detail`）
- **System Prompt 升级**：L0~L8 铁律（改前查规范→聊天确认→执行→验证→记日志），Python 后端 prompt + 前端 JS `CHAT_MODIFY_SYSTEM` 双同步
- **并发安全修复**：`_current_user_id` 从 `global` 变量改为 `ContextVar`，`chat_routes.py` 从 `request_context.username` 注入
- **执行动作 sheet 页**：右侧边栏 `executionLog` 模式，工具栏 📋 执行动作按钮，Alpine API 读日志列表+点击展开明细（字段/旧值/新值）
- **自动调整菜单**：`/update-log/auto-adjust` — 种子菜单 id=39 + 页面 + JS，复用 `model-change-logs` 表
- **Bug 修复**：`alpineService.py` soft-delete 表 + `search_keys` 时 `WHERE` 子句缺失 → 500；4 个 update-log 页面补缺失 `alpineForm.js`；`ontol_char_scene_relation` DDL `create_user` → `create_id` 修复
- **DDL 全面同步**：`sqlite_db.py` 67 表全部与 DB 列级一致（+10 缺失表 DDL，14 张系统表刷新，旧紧凑格式→多行格式）
- **DB_SCHEMA.md 列级同步**：67 表全部与 DB 一致（+311 缺列，-12 已删旧列）

### 5.0.0 (2026-07-30) — 边 CRUD 全系统统一 + 前端架构文档化

- **边 CRUD 统一入口**：`GraphSidebar` 新增 6 个共享方法 — `saveEdgeProps`(update) / `deleteEdge`(delete) / `createEdge`(create) / `insertNodeOnEdge` / `switchToInsertNode` / `collectDynamicProps`。4 页删除 20 个重复函数
- **GraphCRUD 统一客户端**：`webAPP/templates/js/graph.js` → `window.GraphCRUD` 全系统唯一图 API 客户端
- **`_edgeRefresh` 页面协议**：每个 ReactFlow 页面必须定义统一命名回调
- **雪花 ID onclick 精度保护**：HTML onclick 中 snowflake_id 必须用单引号包裹（裸数字精度丢失 `869266768265351168` → `869266768265351200`）
- **`EDGE_BASIC_KEYS`** 修复重复 `source_id`
- **`graph_memory.create_edge`** snowflake_id 字面量 int 写入 Cypher，防止 Memgraph 参数化存 string
- **新文档**：[WEB_ARCHITECTURE.md](webAPP/WEB_ARCHITECTURE.md)（前端架构 — 页面分类/数据流/加载顺序/组件清单）+ [WEB_JS_STANDARDS.md](webAPP/WEB_JS_STANDARDS.md)（JS 组件规范 — GraphSidebar 契约/ID 精度/命名规范/检查清单）
- **CLAUDE.md** 新增 § 边 CRUD / GraphCRUD / _edgeRefresh / 精度保护

### 4.9.18 (2026-07-30) — GraphCRUD + 单事务规范 + snowflake_id int 固化

- **GraphCRUD 全系统统一**：`window.GraphCRUD = { createNode, updateNode, deleteNode, createEdge, updateEdge, deleteEdge }` 挂载到 `graph.js`，`base.html` 全局加载。ontology / chat-modify-onto / view-model / sandbox-wargame 四个页面全部替换为 `GraphCRUD.*`，禁止各页面手写 `api('/nodes/...')` 增删改
- **单事务强制**：所有 CRUD 操作 → 单条 Cypher、单次 `session.run()`、原子提交。MATCH → SET/REMOVE/CREATE/DELETE → RETURN 经一条语句完成
- **snowflake_id 主键保护**：`graph_memory.update_node` 强制 `pop("snowflake_id")` + `pop("id")`，前端无法覆盖主键
- **还原脚本修正**：字面量 int `SET n.snowflake_id = {int_value}` 写入，`toInteger()` 不可靠，不再使用
- **Chat 推理链路**：Chat Agent 三种路由（`/api_chat`/`/sandbox-wargame-copy-forward-chain`/`/chat-modify-onto`）按 `referer` URL 分发，分别走 `api_chat_agent/sandbox_chat_agent/chat_modify_onto_agent`
- **推理边卡片格式**：`edge_card` → `{source, relation, target, status, blocked_by}`，`status="02"`=通过/`"04"`=阻断，全编码统一为 `copy_data_status_const`，前端 `ReasonerCards` 共享渲染

### 4.9.17 (2026-07-29) — snowflake_id 字符串存储 + 页面数据隔离

- **C6 升级**：snowflake_id 写入 Memgraph 必须 `str()`，Cypher 必须 `$sf_str` 字符串参数
- **禁止 element_id**：所有 `.py` / `.js` 全链路清理 `element_id`，API id 全部来自 `snowflake_id`
- **页面数据隔离**：5 页面职责明确 — 3 个原始图页面 `base_only=true`，1 个副本页 `copy_version`，1 个双模式
- **Chat Agent 精简**：只负责推理+过滤+选最优路径，去掉领域模板/本体速查/副本操作
