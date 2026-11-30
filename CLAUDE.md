# CLAUDE.md

LangChain/LangGraph 集群化智能服务平台 — FastAPI + LangGraph + Memgraph 知识图谱推理。

## 启动 / 重启服务

```bash
# 必须用 uvicorn 直接启动，python -m gateway.app 不工作（app.py 中 uvicorn.run 已注释掉）
bash windows重启脚本.sh
```

脚本内容：kill 旧进程 → 清 pycache → 启动 gateway.app（`reload=True`）。

> **⚠️ 已知问题**：`windows重启脚本.sh` 用 `python -m gateway.app` 无法启动服务，因为 `gateway/app.py` 底部 `uvicorn.run` 已注释（L156-163）。脚本需改为 `uvicorn gateway.app:app --host 0.0.0.0 --port 8000`。**当前手动重启命令**：
> ```bash
> pkill -9 -f "uvicorn"; sleep 2; "$HOME/AppData/Local/pypoetry/Cache/virtualenvs/langgraph-cluster-9zMcaQV9-py3.14/Scripts/uvicorn.exe" gateway.app:app --host 0.0.0.0 --port 8000 &
> ```

> **注意**：Windows 上 uvicorn reload 不可靠，改 Python 代码后必须重启，不能等 auto-reload。

- **Python 环境**：Poetry 虚拟环境 `langgraph-cluster-9zMcaQV9-py3.14`，Python 3.14.7（2026-08 重建）
- **Poetry**：`C:\Users\84578\AppData\Local\Programs\Python\Python314\Scripts\poetry.exe`（2.4.1，未加入 PATH）
- **工作目录**：`d:\OntoL-Admin-Platform`
- **配置文件**：`config/.env`（通过 `pydantic-settings` 自动加载）
- **不允许**使用 `poetry run`（bash 环境中 `poetry` 不在 PATH），必须使用虚拟环境中的 Python 解释器
- **装依赖用清华镜像**（PyPI 官方源 `files.pythonhosted.org` 直连不稳，易超时）：
  ```bash
  <venv>/Scripts/python.exe -m pip install <包名> -i https://pypi.tuna.tsinghua.edu.cn/simple
  ```

### Docker 构建与部署

**构建镜像**（Dockerfile 已优化：Python 3.14 + 清华镜像源 + 补 COPY business/webAPP/config/.dockerignore）：

```bash
docker build -f deployments/docker/Dockerfile -t ontol:latest .
```

**导出镜像到 `D:\image`**（⚠️ 必须用 PowerShell。Git Bash 里 `docker save -o "D:/image/..."` 的路径会被 Docker Desktop 误解析，文件不落到真实 `D:\image`）：

```powershell
docker save -o "D:\image\ontol-latest.tar" ontol:latest
```

**导入镜像**：`docker load -i D:\image\ontol-latest.tar`

**启动容器**（场景 A：应用容器跨容器边界连宿主机 Memgraph + Redis）：

```bash
docker run -d --name ontol-app -p 8000:8000 \
  -e NEO4J_URI=bolt://host.docker.internal:7687 \
  -e REDIS_URI=redis://host.docker.internal:6379/0 \
  ontol:latest
```

> **依赖镜像**：`memgraph/memgraph-mage`（图数据库，宿主机 7687）+ `redis:7-alpine`（缓存，6379）。`host.docker.internal` 是 Docker Desktop 指向宿主机的特殊 DNS；Linux 上需加 `--add-host=host.docker.internal:host-gateway`。

### 启动后验证

| 确认项 | 状态 | 说明 |
|--------|------|------|
| Uvicorn 监听 | `http://0.0.0.0:8000` | `reload=True`，自动监听文件变更 |
| 图数据库驱动初始化 | 日志输出 | 失败时降级（ontology API 不可用） |
| SQLite 初始化 | 日志输出（ontol.db + ontol_sys.db 双库） | |
| ChromaDB 初始化 | 日志输出（ontol_ontology_knowledge + ontol_episodic_memory） | |
| 模型配置 | 从 `config/.env` 加载 | DeepSeek 作为默认 LLM (OpenAI 兼容) |

### 访问地址

| 页面 | URL | 说明 |
|------|-----|------|
| 首页 | http://localhost:8000/ | 数据质量分析仪表板 — 全维度质量评分 + FrappeCharts 图表 |
| 登录 | http://localhost:8000/login | 用户登录页（独立模板，不含导航栏） |
| AI 对话 | http://localhost:8000/api_chat | 多轮对话，左侧历史列表，支持场景绑定 + 提示词选择 |
| 场景配置 | http://localhost:8000/prompt-manager | 🆕 场景列表（默认入口，含增删改查）+ 创建/修改场景三步向导（?step=1/2/3&scene_id=）— ① 选择实体（域/类类目树 + 实体清单 + 已选摘要三栏）② 配置提示词（当前场景的提示词 + 推演配置）③ 填写场景信息（名称/编码/描述 + 发布）。新建与修改走同一套向导，区别只在 URL 是否带 scene_id |
| 沙盘推演 | http://localhost:8000/sandbox-wargame | ReactFlow 图编辑 + 推理机推演 + 副本管理弹窗（点进入跳转副本页） |
| 沙盘推演副本 | http://localhost:8000/sandbox-wargame-copy-forward-chain | 🆕 独立副本页（?id=），副本下拉切换 + 重置/重新克隆/再次推理/副本对比差异 + TypeFilterCard |
| 态势推演 | http://localhost:8000/sandbox-wargame-situation | 🆕 完全独立复刻沙盘推演，前后端+数据库全隔离，左侧兵力面板 |
| 态势推演副本 | http://localhost:8000/sandbox-wargame-situation-copy-forward-chain | 🆕 独立副本页（?id=），situation 专用 API + 📊兵力态势按钮 |
| 本体语义 | http://localhost:8000/ontology-template | 左树右详情，本体模型/字段管理（数据源 `ontol_model`） |
| 语义转换 | http://localhost:8000/semantic-translation | 🆕 左分类树右翻译映射，语义分类+翻译映射管理（3 张表） |
| 业务语义 | http://localhost:8000/domain-model | 左树右详情，业务领域模板/字段管理（下拉框选本体模板→`ontol_model_id` 外键）+ 🆕 特征本体区块（挂载行为/规则等本体到实体） |
| 本体建模 | 目录 — 含 2 个子菜单 | 世界建模 `/ontology` 知识图谱可视化+节点历史+数据模式切换（全量/原始/副本）+ 右侧 AI 对话面板（SSE 流式 Agent 直接修改原始图数据）+ 📋 执行动作（AI 修改日志）；视图模式 `/view-model` 三栏式本体建模界面（左模型目录树 M1-M8+ME/MT + 中间 ER图 Tab 模型图/结构化编辑/YAML + 右元素详情统计卡片/引用关系 + 底部校验评审） |
| 文件上传 | http://localhost:8000/upload | 上传 + AI 解析(含属性填值) + 图数据库导入 + 场景关联 + 📊 手动上传日志 |
| 词典 | http://localhost:8000/dictionary | 词典管理 — 左字典域 / 右词条 |
| 维度管理 | http://localhost:8000/dictionary | 关系类型/实体标签词典 |
| 推理机设置 | http://localhost:8000/reasoner-world | 外部推理引擎配置 |
| 情报展示 | http://localhost:8000/intelligence | Entity 节点详情 |
| 数据管理 | http://localhost:8000/datamanage | 数据源/API/内置接口/日志管理（卡片式） |
| 编码设置 | http://localhost:8000/code-config | 🆕 编码规则配置（前缀+数字/时间/序号），AlpineGrid 通用列表 + 预览 |
| 推理机控制台 | http://localhost:8000/reasoning | 选起点节点、配推理规则、语法校验、看实时执行日志 |
| LLM 配置 | http://localhost:8000/llm-config | LLM 模型配置 CRUD（类型+配置），为 /api_chat 和 /upload 提供统一模型接口 |
| 审核记录 | http://localhost:8000/audit-log | ontol_audit_log 审核流水查询 + 冲突实体审批（同意导入/拒绝），统计卡片 + 筛选 + 详情弹窗 + 分页 + 审批按钮 |
| 更新记录 | http://localhost:8000/update-log | 🆕 5 个子页面（模型修改/副本调整/管道修改/管道画布变更/自动调整）— AlpineGrid 列表 + 变更明细子表，数据源 ontol_*_change_log/_detail 8 张表 |
| 本体治理 | http://localhost:8000/governance | 🆕 本体发布中心 — 发布不可变快照（DRAFT→APPROVED→PUBLISHED→DEPRECATED）+ 三合一质量门禁（元数据/已发布规则/全量图实例）+ 影响分析 + 声明式规则版本 + 推理证据链，数据源 ontol_ontology_release / ontol_governance_rule / ontol_inference_run / ontol_inference_proof（4 张表） |
| 自动调整 | http://localhost:8000/update-log/auto-adjust | 🆕 AI 自动修改日志 — 复用 model-change-logs 表 + AlpineGrid 列表 + 点击展开变更明细 |
| 用户管理 | http://localhost:8000/sys/users | 系统用户 CRUD + 分配角色/部门 + 重置密码 |
| 角色管理 | http://localhost:8000/sys/roles | 角色 CRUD + 分配权限/菜单/场景 |
| 权限管理 | http://localhost:8000/sys/permissions | 权限 CRUD + 按模块分组筛选 |
| 菜单管理 | http://localhost:8000/sys/menus | 菜单树 CRUD + 展开折叠 |
| 部门管理 | http://localhost:8000/sys/depts | 部门树 CRUD（含负责人/层级/排序） |
| 角色组管理 | http://localhost:8000/sys/role-groups | 角色组 CRUD + 分配角色 |
| 操作日志 | http://localhost:8000/sys/oper-logs | 操作日志只读查询（操作人/模块/IP/耗时）+ 详情弹窗 |
| 登录日志 | http://localhost:8000/sys/login-logs | 登录日志只读查询（用户名/IP/浏览器/OS/状态） |
| 运行日志中心 | http://localhost:8000/runtime-logs | 🆕 系统管理子菜单；查看智能体步骤、聊天历史与推理机运行日志，需 `runtime-log:view` |
| 数据管道编排 | http://localhost:8000/task-flow | 🆕 ReactFlow 编排画布（?id= 关联管道）— 12 种节点拖拽 + 连线 + 属性面板 + ▶运行 + 📊日志 |
| 数据管道 | http://localhost:8000/data-pipeline | 🆕 二维表拖拽排序看板 — Alpine.js + HTML5 原生拖拽，sort_order 浮点插值 |
| 项目管理 | http://localhost:8000/project-manage | 🆕 项目管理（表 ontol_project_management，code 唯一） |
| DSL 测试 | http://localhost:8000/dsl-test | 🆕 DSL 语言测试页面（推理机调试专用） |
| API 测试 | http://localhost:8000/test-api | 🆕 API 接口测试页面 — 预设 40+ 接口下拉 + token 自动注入

## 项目结构

```
├── gateway/                # FastAPI 网关 (app.py 入口)
│   ├── routes/             #   路由层
│   │   ├── chat_routes.py          # 对话 SSE API + 动态提示词 (prompt_id)
│   │   ├── ontology_routes.py      # 图 DB CRUD + 场景/提示词 CRUD + 文件导入 + 副本对比差异(cope_diff/cope_diff_apply)
│   │   ├── sys_routes.py           # 🆕 系统管理 API：登录认证 + RBAC 全部 CRUD (54 个端点)
│   │   ├── langgraph_routes.py     # LangGraph 工作流 API
│   │   ├── datamanage_routes.py    # 数据源/动态API/内置代码/日志 管理
│   │   ├── reasoning_routes.py     # 🆕 图推理机 SSE 流式接口
│   │   ├── quality_routes.py       # 🆕 数据质量分析 API
│   │   ├── pipeline_routes.py        # 🆕 数据管道 CRUD API (6 端点) + 拖拽排序
│   │   ├── pipeline_flow_routes.py    # 🆕 数据管道编排 API (8 端点) — 画布CRUD(保存时写画布变更日志) + 执行(执行后写数据变更日志) + 配置 + 日志
│   │   ├── project_routes.py         # 🆕 项目管理 CRUD API (5 端点) — ontol_project_management
│   │   ├── alpine_routes.py          # 🆕 Alpine 通用组件 API (3 端点) — GET 列表/详情 + POST 保存/删除，表名路由
│   │   ├── governance_routes.py      # 🆕 本体治理 API (15 端点) — 发布快照生命周期 + 质量门禁(元数据/规则/图实例) + 影响分析 + 治理规则版本 + 推理证据链；独立 Bearer JWT 校验 governance:view/edit/approve
│   │   ├── runtime_log_routes.py     # 🆕 运行日志查询 API — 列表/汇总/场景/详情，独立 Bearer JWT 校验 runtime-log:view
│   │   └── page_routes.py          # Jinja2 页面渲染 (51 条页面路由 / 50 个模板，含 8 个 /sys/ RBAC 管理页 + 数据管道 + 项目管理 + 更新记录 + 本体治理)
│   ├── middleware/          #   中间件 (auth / logging / rate_limiter)
│   └── templates/          #   [遗留] Jinja2 模板 (14 个页面，未使用，待清理)
├── orchestrator/           # 业务流程编排
├── business/               # 业务逻辑层 (路由只调用此处, 不能在路由写业务)
│   ├── alpine/                        # 🆕 Alpine 通用组件后端 — alpineService.py（表注册 + CRUD + 分页/搜索/排序）
│   ├── governance/                  # 🆕 本体治理业务域 — 发布中心 / 质量门禁 / 受控规则 / 推理证据
│   │   ├── __init__.py              #   统一出口: 发布快照 / 质量门禁 / 规则 / 影响分析 / 推理证据（21 个公开能力）
│   │   ├── governance_service.py    #   治理服务 — ontol_ontology_release / ontol_governance_rule / ontol_inference_run / ontol_inference_proof
│   │   └── GOVERNANCE_PRODUCT_SPEC.md #  治理产品与设计规范（生命周期/权限/快照脱敏/规则白名单）
│   ├── api/                         # 历史兼容聚合层；新增模块交互不再使用
│   │   └── __init__.py             #   仅保留存量兼容，不作为统一入口
│   ├── domain_model/                 # 🆕 业务领域模板 + 实体特征本体业务域
│   │   ├── domain_service.py       #   领域模型服务 — ontol_domain_model/attr CRUD + 继承链
│   │   ├── feature_model.py        #   实体特征本体服务 — ontol_feature_model/attr CRUD（给实体挂载行为/规则等本体）
│   │   ├── semantic_service.py     #   语义转换服务
│   │   └── graph_validate.py       #   图校验
│   ├── tool/                        # 🆕 通用工具集 (纯工具, 无业务代码, 跨域复用)
│   │   ├── snowflake.py             #   SnowflakeGenerator — 64位雪花ID生成 (图节点 int64，全链路 snowflake_id)
│   │   ├── uuid_gen.py              #   统一 new_id() — 32位十六进制 UUID (SQLite 主键)
│   │   └── excel_handler.py         #   通用 Excel 读写 (样式/冻结/筛选下拉/StreamingResponse)
│   ├── ontology/                    # 🆕 本体类型加载器 (共享基础设施) + ChromaDB 知识库索引
│   │   ├── __init__.py             #   load_ontology_types + get_inherited_fields + … + syncNode + searchOntology（ChromaDB 本体知识库）
│   │   ├── onto_index_service.py   #   🆕 本体知识库索引 — syncNode/deleteNode/indexNodes/rebuildIndex/searchOntology
│   │   └── template_service.py     #   模板服务层：build_model_tree / get_ontology_fields / get_domain_fields / get_merged_field_codes
│   ├── dataPipeline/                 # 🆕 数据管道业务域
│   │   ├── PIPELINE_FLOW_SPEC.md       #   数据管道编排画布架构与规范（6 key 通用输出 + handler 契约 + JSON 数据管道）
│   │   ├── __init__.py                 #   出口: pipeline CRUD + flow/execution/config/node_type 全量
│   │   ├── pipelineService.py          #   服务层: ontol_task 表 CRUD + sort_order 浮点插值更新
│   │   ├── pipelineFlowService.py      #   画布编排服务: ontol_task_flow/nodes/edges 表 CRUD + 配置拆分/合并
│   │   ├── pipelineExecutionService.py #   DAG 执行引擎: 拓扑排序 + 校验 + 12 handler + 6 key 通用输出 + JSON 流转
│   │   ├── pipelineNodeTypeService.py  #   节点类型定义服务: ontol_task_node_type 表只读查询（12 种种子）
│   │   └── pipelineNodeConfigService.py #  节点配置服务: ontol_task_node_config 表 CRUD（数据源/SQL/字段映射）
│   ├── reasoning/                  # 图推理机业务域
│   │   ├── REASONING_ENGINE_LOGIC.md #   推理引擎规范（本体对象合法性 + 关系合法性校验）
│   │   ├── REASONING_LOGIC.md        #   推理逻辑开发文档
│   │   ├── engine.py               #   编排器：三步流水线 Step 0→1→2，薄层调度
│   │   ├── step0_check.py          #   Step 0: 种子本体对象合法性校验（不合法则全停）
│   │   ├── step1_clone.py          #   Step 1: 克隆 · 建边 · 继承（三模块合一）
│   │   ├── step2_reason.py         #   Step 2: 边中心 BFS — 边计算 + 级联阻断 + edge_card
│   │   ├── rules.py                #   核心：规则定义/前置条件校验/置信度传播（纯 Python 类/字典）
│   │   ├── graph_ops.py            #   核心：底层图操作 (查邻居、克隆、建边、属性合并/condition写入、遍历、BFS级联阻断、副本空间查询、update_edge_props 边属性写入)
│   │   └── forward_reason/          #   🆕 图寻路引擎
│   │       └── forward_target_chain_reason/  #  四步流水线: step0寻路→step1公理校验→step2克隆→step3推理
│   │           ├── engine_sandbox_wargame.py # PathFinder(5种寻路) + walk_edge_chain_by_mode + re_infer_cope
│   │           ├── engine_api_chat.py        # Chat Agent 入口 filter_engine（过滤→推理）
│   │           ├── step0_find_path.py        # filterPath + filterPathByLambda 路径过滤优选
│   │           ├── step1_check.py            # 公理校验 — 所有路径节点继承冲突检查
│   │           ├── step2_clone.py            # 边中心克隆 — 收集端点→克隆节点→逐边建副本边
│   │           ├── step3_reason.py           # 裂变遍历推理 — precondition/db_dynamic_source/execution/递归下游 + 级联阻断 + edge_card
│   │           ├── special_onto_handler.py   # 🆕 特殊本体策略模式 — execution时按ont_type路由handler
│   │           ├── reasoning_msg_templates.py # impact消息模板（impactOneself/impactedBy/级联阻断消息）
│   │           ├── SPECIAL_ONTO_LOGIC.md     # 🆕 推理机整体逻辑中文文档（12章）
│   │           └── REASONING_LOGIC.md        # 固定边链推理机英文逻辑文档
│   ├── prompts/                     # 🆕 跨域共享提示词 — LLM 知识注入统一入口
│   │   ├── __init__.py              #   统一 re-export: 12 个共享提示词片段
│   │   └── common/
│   │       ├── cascade.py           #   级联链结构 + 边校验建模
│   │       ├── nodes.py             #   节点关键属性
│   │       ├── prefixes.py          #   符号语言前缀 + 边属性规范
│   │       ├── dsl/                 #   🆕 DSL 语法统一目录
│   │       │   ├── __init__.py         #   re-export: ONTOLOGY_DSL_SPEC
│   │       │   └── generation_dsl.py   #   DSL 语法速查 (从 ontoL_languages_dsl/README.md 提取)
│   │       ├── generation_onto/     #   🆕 本体生成提示词包（6 文件）
│   │       │   ├── __init__.py         #   统一出口: ONTOLOGY_GENERATION_SPEC / RELATION_SPEC / INTEGRATION_SPEC / FULL / MODIFY_SPEC
│   │       │   ├── generation_onto.py  #   ① 节点生成规范
│   │       │   ├── generation_relation.py # ② 关系生成规范 — 关系=condition判断成立, precondition校验合法
│   │       │   ├── generation_Integration.py # ③ 本体组装规范
│   │       │   ├── generation_modify.py   #   本体修改规范 (最小修改原则)
│   │       │   └── generation.py      #   合体版 (onto + relation + integration)
│   │       └── llm_graph/           #   🆕 LLM 图建模提示词（3 文件：__init__ + edge_logic_spec + graph_status_spec）
│   │           ├── __init__.py         #   re-export: EDGE_LOGIC_SPEC + GRAPH_STATUS_SPEC + CHAT_DEFAULT_PROMPT（后者定义在 capabilities/prompts/api_chat_default_prompt.py）
│   │           ├── edge_logic_spec.py  #   边校验逻辑规范 — condition 判断关系是否成立
│   │           └── graph_status_spec.py #  NEW/EXISTING/CONFLICT 图导入状态
│   ├── security/                   # 🆕 安全认证业务域
│   │   ├── __init__.py             #   出口: authenticate / verify_token / create_token / load_permissions
│   │   ├── auth_service.py         #   JWT 签发/验证、登录校验、权限加载(内存缓存+DB)、密码哈希
│   │   └── sys_service.py          #   🆕 RBAC 业务服务层: 用户/角色/权限/菜单/部门/角色组/日志 CRUD + 校验
│   ├── ontoL_languages_dsl/       # 🆕 DSL 统一入口层
│   │   ├── lang_classifier.py        #   语言识别 + 路由 (9 种 → 对应执行器)
│   │   ├── logic_expr.py             #   🆕 拆词器+协调器 — 第一步入口: AND/OR 递归拆分 → classify → 路由求值
│   │   ├── execute.py                #   DSL 链式解析 + $ 链式求值 (_evalCurrentNodeSync)（不走 Cypher）
│   │   ├── simple_expr.py            #   单条原子求值 (hasProperty / contains / key>N)
│   │   ├── _msg.py                   #   🆕 语义消息生成 (表达式 → 中文描述)
│   │   ├── syntax_validator.py       #   🆕 语法校验器
│   │   └── other_languages/         #   7 种符号语言 converter
│   ├── chat/                       # 🆕 对话元数据管理 (ontol_char 表 CRUD)
│   │   └── chat_service.py           #   对话列表/创建/更新/删除 — DB 查列表，消息仍存浏览器
│   ├── runtime_log/                # 🆕 通用运行日志域 — 采集、脱敏、查询和运行分析
│   │   ├── runtime_log_service.py    #   ontol_runtime_run / ontol_runtime_log 生命周期与查询
│   │   └── RUNTIME_LOG_ARCHITECTURE.md # 领域边界、API 和数据安全规范
│   ├── upload/                      # 🆕 文件上传 & AI 实体解析业务域
│   │   ├── auto_import/               #   全自动导入四步管线（含冲突检测+审批）
│   │   │   ├── __init__.py            #     统一下载入口
│   │   │   ├── pipeline.py            #     管线编排器: batch + SSE 双模式（含冲突实体→审核表写入）
│   │   │   ├── step1_classify.py       #     Step 1: 本体要素识别与分类（两次 LLM）+ 图查重 + ont_type 冲突检测
│   │   │   ├── step2_template.py       #     Step 2: LLM图谱构建(核心流转链条) + 代码异常补边/边属性填充/图查重
│   │   │   ├── step3_attributes.py     #     Step 3: 属性填写 + 业务模板生成(写入ontol_domain_model)
│   │   │   └── step4_review.py         #     Step 4: 审查+导入+审计 — review_import_and_audit(...)
│   │   ├── prompts/                   #   🆕 LLM 提示词 — 按步骤拆分 (8 个文件)
│   │   │   ├── __init__.py            #     统一 re-export
│   │   │   ├── common.py              #     共享: 11 种 M_* / 11 种 R_* 类型定义 + fmt_field / fmt_ontology_types
│   │   │   ├── step1_entity_classify.py      #   Step 1a: 智能文档结构化分析师 — 实体分类 (注入 ONTOLOGY_GENERATION_SPEC + ONTOLOGY_DSL_SPEC)
│   │   │   ├── step1_relation_extract.py     #   Step 1b: Relation Ontology — 关系提取 (注入 ONTOLOGY_RELATION_SPEC + ONTOLOGY_DSL_SPEC)
│   │   │   ├── step2_graph_construction.py   #   Step 2:  图谱构建核心逻辑 — 流转链条拼接 (注入 4 合一)
│   │   │   ├── step3_fill_values.py          #   Step 3a: 属性值填写 (注入 ONTOLOGY_DSL_SPEC + ONTOLOGY_GENERATION_SPEC)
│   │   │   ├── step3_domain_template.py      #   Step 3b: 领域数据架构师 — 业务模板&字段生成 (注入 ONTOLOGY_GENERATION_SPEC)
│   │   │   ├── step4_review.py              #   Step 4:  最终审查
│   │   │   └── legacy.py                    #   遗留提示词 (兼容旧接口)
│   │   ├── parser.py                #   文件文本提取 + JSON 解析 + 两阶段解析管线
│   │   ├── validation.py            #   模板匹配 + 继承链缺失字段计算
│   │   ├── import_service.py        #   snowflake_id 分配→创建节点→创建关系→场景绑定 + source_type/source_desc 数据来源标注
│   │   ├── excel_service.py           #   Excel 批量导入导出 (模型+字段, 对象构建不写SQL)
│   ├── quality/                      # 🆕 数据质量分析业务域
│   │   └── analyzer.py            #   五维度质量分析 (完整性/一致性/唯一性/时效性/覆盖率)
│   ├── audit/                       # 🆕 审核记录业务域
│   │   ├── __init__.py             #   出口：submit_audit / record_audit_result / approve_pending_import / reject_pending_import ...
│   │   └── audit_service.py        #   ontol_audit_log 表 CRUD + Pydantic 模型 + 冲突实体审批(审批通过→导入图)
│   ├── updateLog/                    # 🆕 更新记录业务域 — 4 模块变更日志 (AI 通过 chat_modify_onto_agent 的 log_model_change 工具调用写入)
│   │   ├── __init__.py             #   统一出口: modelChange / copeChange / pipelineChange / pipelineCanvasChange
│   │   ├── modelChangeService.py   #   模型修改日志: log CRUD + 变更明细写入(新旧值对比)
│   │   ├── copeChangeService.py    #   副本调整日志: log CRUD + 变更明细写入(节点名+字段名)
│   │   ├── pipelineChangeService.py #  管道数据变更日志: insert_pipeline_change() — 由 run_flow 路由异步调用，记录 DAG 各节点数据操作写入 ontol_pipeline_change_log/_detail
│   │   └── pipelineCanvasChangeService.py # 🆕 管道画布变更日志: insert_pipeline_canvas_change() — 由 save_flow 路由异步调用，记录画布节点/连线增删改写入 ontol_pipeline_canvas_change_log/_detail 
│   ├── llm_manage/                  # 🆕 LLM 调用统一入口 — 全系统大模型唯一出口
│   │   ├── llm_service.py          #   消费者端：list_active_llm_configs() / get_llm(config_id,**params) / invoke_llm()
│   │   └── llm_config_service.py   #   管理端：CRUD + resolve_api_key() AES 解密
│   ├── route_planning/             # 航路规划域 (graph / state / nodes / agent)
│   ├── sandbox_wargame/            # 🆕 沙盘推演域 — 副本配置 & 初始节点关系
│   ├── project/                     # 🆕 项目管理域 — ontol_project_management 表 CRUD
│   ├── i18n/                        # 🆕 国际化后端服务
│   ├── memory/                       # 🆕 AI 记忆管理 — episodic_index.py（情景记忆 ChromaDB + SQLite）
│   ├── scene_catalog.py            # 🆕 场景实体目录 — 域→类目录 + 类下实体清单 + 已选实体读写（/prompt-manager 第 ① 步）
│   └── strike_decision/            # 打击决策域 (graph / state / nodes / agent)
├── capabilities/           # 能力层
│   ├── agents/                      # 🆕 对话 Agent（api_chat_agent / chat_modify_onto_agent / sandbox_chat_agent，按页面路由）
│   ├── memory/graph_memory.py      # Memgraph 图记忆 (Cypher 兼容)
│   ├── graph_reasoner/             # 图推理引擎
│   │   ├── core/                   #   推理核心
│   │   ├── actions/                #   推理动作
│   │   ├── translators/            #   本体查询翻译器
│   │   └── versioning/             #   版本管理
│   ├── tools/                      # 工具集 (registry)
│   ├── models/                     # 模型配置
│   │   ├── factory.py               #   ModelFactory — 多类型/多提供商创建
│   │   ├── resolver.py              #   LLM 共享解析器 (DB 配置 → factory)
│   │   ├── interfaces.py            #   ModelInterface 抽象协议
│   │   └── models.yaml              #   模型注册表 (7 种类型) — 实际文件在 config/models.yaml
│   ├── prompts/                    # 提示词 (agents / chains)
│   └── chains/                     # 链式调用
├── config/                  # 🆕 统一配置目录
│   ├── .env                       #   环境变量（已 gitignore）
│   ├── .env.example               #   环境变量模板（版本控制）
│   ├── settings.py                #   Pydantic Settings 类（字段定义 + 默认值）
│   ├── models.yaml                #   LLM/Embedding/Vision 等模型注册表
│   └── mcp_servers.json           #   MCP 服务器列表（可选）
├── common/                 # 共享设施
│   ├── contracts/state_schema.py   # 状态基类契约
│   ├── exceptions/base.py          # 统一异常定义
│   └── utils/                       # 工具函数
│       ├── __init__.py               #   setup_utf8_encoding() 系统编码统一 UTF-8
│       └── logger.py                 #   structlog 结构化日志
├── infrastructure/         # 基础设施
│   ├── db/                        # 关系型数据库 (SQLite / MySQL / Oracle)
│       ├── db_driver.py            # DatabaseDriver 抽象协议 + get_driver() 工厂 (切换数据库只需改配置)
│       ├── drivers/                # 数据库驱动实现 (每个驱动独立实现 DatabaseDriver)
│       │   ├── sqlite_driver.py    #   SQLiteDriver
│       │   ├── mysql_driver.py     #   MySQLDriver (将来)
│       │   └── oracle_driver.py    #   OracleDriver — oracledb thin 模式
│       ├── base_repo.py            # 对象↔SQL 双向映射层 — insert/update/delete/list/search/upsert
│       ├── ontology_repo.py        # 本体模型数据访问层 — 树形查询 + 批量导入模型/字段 (调用 base_repo)
│       ├── user_repo.py            # 🆕 用户认证数据访问层 — 查用户/权限/密码 (同步 SQLite 读)
│       ├── sys_repo.py             # 🆕 RBAC 数据访问层 — 14 张系统表完整 CRUD + 关联表操作
│       ├── ontol_db.py              # 🆕 图数据库通用查询接口 — queryByName(节点+边)/queryNodes(条件)/findNodeByXxx
│       ├── wargame_repo.py         # 🆕 沙盘推演数据访问层 — ontol_cope_config + ontol_cope_version_relation + list/get/update/delete
│       ├── scene_repo.py           # 🆕 场景数据访问层 — ontol_scene_node（场景↔图节点）+ 场景列表（含 entity_count）+ 场景存在性校验
│       ├── sqlite_db.py            # SQLite 自动建表 + seed_default_data() 手动种子入口 (规范: DB_seed_sqlite_data.md)
│       ├── ontol.db                # 本体业务数据库（业务表）
│       └── ontol_sys.db           # 系统管理数据库（RBAC 14 张表）
│   ├── graph/                      # 图数据库 (Memgraph)
│       └── neo4j.py                # Memgraph 驱动 (memgraph://→bolt:// 连接池)
│   ├── chromadb/                   # 🆕 向量数据库 (ChromaDB)
│       ├── chroma_client.py         #   PersistentClient 单例 + get_collection
│       ├── default_db.py            #   默认 Collection 初始化 — ontol_ontology_knowledge + ontol_episodic_memory
│       └── data/                    #   向量持久化目录
│       ├── sqlite_db.py            # SQLite 自动建表 + seed_default_data() 手动种子入口 (规范: DB_seed_sqlite_data.md)
│       ├── base_repo.py            # 对象↔SQL 双向映射层
│       ├── ontology_repo.py        # 本体模型数据访问层 — 树形查询 + 批量导入
│       ├── ontol.db                # 本体业务数据库（业务表）
│       └── ontol_sys.db           # 系统管理数据库（RBAC 14 张表）
├── webAPP/                 # 前端资源 (运行时加载)
│   ├── templates/                  # Jinja2 模板 (活跃)
│   │   ├── pages/                  #   页面模板 (17 个)
│   │   │   ├── reasoning_ui.html   #     🆕 推理机控制台
│   │   │   ├── quality_dashboard.html  #  🆕 首页数据质量仪表板
│   │   │   ├── audit_log.html      #     🆕 审核记录
│   │   │   ├── update_log_model.html   #  🆕 更新记录—模型修改 (AlpineGrid)
│   │   │   ├── update_log_cope.html    #  🆕 更新记录—副本调整 (AlpineGrid)
│   │   │   ├── update_log_pipeline.html # 🆕 更新记录—管道修改 (AlpineGrid)
│   │   │   ├── update_log_pipeline_canvas.html # 🆕 更新记录—管道画布变更 (AlpineGrid)
│   │   │   ├── update_log_auto_adjust.html  # 🆕 更新记录—自动调整 (AlpineGrid)
│   │   │   ├── prompt_manager.html #     场景配置（场景列表 + 三步向导）
│   │   │   ├── chat.html           #     AI 对话
│   │   │   ├── sandbox_wargame.html#     沙盘推演
│   │   │   ├── sys_users.html       #     🆕 用户管理 (RBAC)
│   │   │   ├── sys_roles.html       #     🆕 角色管理 (RBAC)
│   │   │   ├── sys_permissions.html #     🆕 权限管理 (RBAC)
│   │   │   ├── sys_menus.html       #     🆕 菜单管理 (树形)
│   │   │   ├── sys_depts.html       #     🆕 部门管理 (树形)
│   │   │   ├── sys_role_groups.html #     🆕 角色组管理 (RBAC)
│   │   │   ├── sys_oper_logs.html   #     🆕 操作日志 (只读)
│   │   │   ├── sys_login_logs.html  #     🆕 登录日志 (只读)
│   │   │   ├── task_manager.html     #     🆕 数据管道 (二维表拖拽排序看板，Alpine.js)
│   │   │   ├── semantic_translation.html # 🆕 语义转换 (左分类树右映射列表)
│   │   │   ├── governance.html      #     🆕 本体治理 (发布/审批/门禁/影响/规则/证据)
│   │   │   └── ...                 #     (共 50 个页面模板)
│   │   └── components/navbar.html  #   导航栏组件
│   ├── sys/                          # 🆕 系统管理 JS 资源 (通过 /static/sys/ 访问)
│   │   └── sys.js                     #   RBAC 体系通用 JS 接口 (命名空间 Sys)
│   ├── tool/                          # 🆕 前端 JS 工具集 (通过 /static/tool/ 访问)
│   │   └── fieldLabelService.js       #   字段标签服务 — code→中文名映射 + localStorage 缓存
│   ├── templates/
│   │   ├── js/                         # 🆕 沙盘推演前端 JS 分层（6 文件，按依赖顺序加载）
│   │   │   ├── graph.js                 #   🆕 GraphCRUD — 图 CRUD 统一 API 客户端（所有 ReactFlow 页面加载）
│   │   │   ├── wargame_api.js          #   L1 基础设施：API 封装 / 类型缓存 / 格式转换
│   │   │   ├── wargame_store.js        #   L3 全局状态：跨文件共享变量 + mapState/actions
│   │   │   ├── wargame_graph.js        #   L2 图引擎：BFS 下游展开 / 有向图布局 / 唯一渲染出口
│   │   │   ├── wargame_core.js         #   L2 副本领域（共享）：副本生命周期 / 推理编排 / CRUD / 推演管理弹窗
│   │   │   ├── wargame_ui.js           #   L4 UI 渲染：侧边栏 5 态 / 上下文选择器 / 节点边 CRUD
│   │   │   ├── situation_cope_api.js     #   🆕 态势专用：COPE_API 指向 /situation-cope-versions
│   │   │   ├── situation_cope_core.js    #   🆕 态势专用：enterCopeMode 跳转 situation-copy-forward-chain
│   │   │   ├── situation_cope_graph.js   #   🆕 态势专用：_doExpand 展开下游 + BFS + 布局
│   │   │   ├── sandbox_wargame.js      #   L4 React 入口：mount / 事件回调 / CDN 轮询
│   │   │   ├── sandbox-wargame-copy-forward-chain.js #   🆕 L4 副本页入口：副本下拉切换 + reset/reason/align/ontoFilter（独立）
│   │   │   ├── update_log_model.js      #   🆕 更新记录—模型修改 (AlpineGrid + 明细子表)
│   │   │   ├── update_log_cope.js       #   🆕 更新记录—副本调整 (AlpineGrid + 明细子表)
│   │   │   ├── update_log_pipeline.js   #   🆕 更新记录—管道修改 (AlpineGrid + 明细子表)
│   │   │   ├── update_log_pipeline_canvas.js # 🆕 更新记录—管道画布变更 (AlpineGrid + 明细子表)
│   │   │   ├── update_log_auto_adjust.js # 🆕 更新记录—自动调整 (AlpineGrid + 明细子表)
│   │   │   ├── prompt_manager.js    #     🆕 场景配置页（场景列表 + 三步向导，IIFE + 事件委托）
│   │   │   └── governance.js        #     🆕 本体治理页交互 (JWT 注入 + 五区渲染 + 游标加载更多)
│   │   └── components/               # 🆕 前端工具框架 (静态资源，通过 /static/components/ 访问)
│   │       ├── navbar.html            #   导航栏组件 (Jinja2 include)
│   │       ├── graph_sidebar.html     #   图编辑器侧边栏组件 (Jinja2 include)
│   │       ├── chat_right_panel.html   #   🆕 通用右侧 AI 对话面板（Jinja2 include，参数化标题+欢迎语+模型下拉）
│   │       ├── grid/                  #   Grid.js 表格组件 (gridjs.umd.js + grid.css 双模主题)
│   │       ├── i18n/                   #   🆕 国际化词汇表 (zh.html / en.html / i18n_vocab.html)
│   │       ├── treeview/              #   js-treeview 树形导航 (js+css)
│   │       ├── treeSidebar/           #   🆕 通用左侧树组件（js-treeview 封装，jQuery 渲染完整 sidebar）
│   │       ├── typeFilterCard/        #   🆕 通用卡片筛选组件 — TypeFilter 本体筛选 + M_TYPE_COLORS + createOntoFilter + renderColorLegend（共享函数，三页共用）
│   │       ├── chatRightPanel/         #   🆕 通用右侧 AI 对话面板 CSS
│   │       ├── alpine/                #   🆕 Alpine.js 通用组件 (alpineGrid.js + alpineForm.js + alpineGrid.css + alpinejs.min.js)
│   │       ├── picocss/               #   Pico.css 轻量 CSS 框架
│   │       ├── FrappeCharts/          #   Frappe Charts 图表库
│   │       └── reactFlow/             #   ReactFlow v11 图编辑器 (React+ReactDOM+CSS, 152KB)
│   └── static/
│       ├── js/graph_sidebar.js       #   🆕 GraphSidebar — 节点/边详情渲染 + 边 CRUD 统一入口（全系统唯一）
│       └── js/graph-layout.js        #   有向图布局引擎
├── WEB_ARCHITECTURE.md       # 🆕 前端架构文档 — 页面分类 / 数据流 / 加载顺序 / 组件清单
├── WEB_JS_STANDARDS.md       # 🆕 JS 共享组件开发规范 — GraphSidebar 契约 / ID 精度 / 检查清单
├── tests/                  # 测试 (pytest, asyncio)
├── deployments/            # Docker & K8s 部署配置
├── scripts/                # 运维脚本
│   ├── seed_production.py    # Memgraph 图种子数据 (规范: DB_seed_graph_data.md)
│   ├── seed_domain_models.py # SQLite 领域模板种子
│   └── export_graph_seed.py  # 🆕 图种子导出工具 — 从当前 Memgraph 导出为 seed_production.py
├── DB_seed_graph_data.md   # 🆕 图数据库种子数据规范
├── DB_seed_sqlite_data.md  # 🆕 SQLite 种子数据规范
└── DB_SCHEMA.md            # 数据库表结构规范
```

> **注意**：`gateway/templates/` 为遗留目录（14 个旧模板），`page_routes.py` 实际加载 `webAPP/templates/`（17 个活跃模板）。两个目录的页面不完全重叠，部分旧页面（如 workflow、data_ingestion）仅存在于遗留目录，可能已不可用。

## 关键技术栈

- **Web**: FastAPI + Uvicorn + Jinja2
- **AI 编排**: LangChain 0.3 + LangGraph 0.3
- **LLM**: Anthropic/OpenAI/DeepSeek（通过 config/models.yaml 配置）
- **数据库**: Memgraph/Neo4j (知识图谱) + SQLite 双库（ontol.db=本体业务表 + ontol_sys.db=系统管理表 14 张，**严格物理隔离：业务库不含 ontol_sys_* 表**）
- **SQLite 双库架构**（强制）:
  - `ontol.db` — 本体业务表 via `get_driver()`（不含系统表）
  - `ontol_sys.db` — 系统管理表（RBAC 14 张） via `get_sys_driver()`
  - 配置: `config/settings.py` → `sqlite_db_path` + `sqlite_sys_db_path`
  - 冷启动: `_ensure_sys_db()` 直接在 ontol_sys.db 独立建表（不依赖 ontol.db）
  - 种子: `seed_default_data()` 业务表→`_conn._exec()`(ontol.db)，系统表→`_sys_conn._exec()`(ontol_sys.db)
- **SQLite 表结构**:
  > **三层体系**：`ontol_model`(SQLite)=本体模板，定义通用技术字段骨架（name/code/ont_type…）；`ontol_domain_model`(SQLite)=业务实例模板，定义该类业务实例的通用业务字段（如"火力发电厂"的装机容量/燃料类型）；Memgraph 图节点=具体业务实例数据，由本体字段+业务字段合并而成。全自动导入时 LLM 输出 `domain_type`(分类名) + `domain_code`(国标编码)，不能跟 `ont_type` 一样。

  > **全系统唯一表目录见 [DB_SCHEMA.md](DB_SCHEMA.md)**，71 张表完整字段定义、编号、统计均以此文档为准。
- **数据主键约定**: 所有表的 `id` 由后端 `uuid.uuid4().hex` 自动生成（32 位 hex），前端表单禁止展示 id 输入框，列表不展示原始 id；`code`/`name` 等仅作业务语义字段
- **表命名规范**: SQLite 中所有本体语义相关的配置/元数据表必须以 `ontol_` 为前缀
- **Python 命名规范**（全系统统一，驼峰式）：
  - **目录/包名**：`lowerCamelCase`（小驼峰），如 `domainModel/`、`dateUtils.py`。不允许下划线。URL 路径用中划线 `domain-model`
  - **类名**：`PascalCase`（大驼峰），如 `DateUtils`、`BaseRepository`
  - **方法/函数名**：`lowerCamelCase`（小驼峰），如 `getById()`、`listDomains()`
- **注释规范**（强制）：每个函数定义前写 docstring 说明功能/参数/返回值，每个变量定义前写行注释说明用途，每个循环前写注释说明遍历目标，特殊设计模式（正则/降级/Fork/不可变等）前写注释说明为什么这样设计。禁止无注释的裸函数/变量/循环。
- **DSL 解析规范**（强制）：DSL 字符串解析优先用正则表达式，能用正则就不用逐字符扫描循环。正则优于状态机，状态机优于裸循环。
- **时间获取统一入口**（强制）：全系统所有时间获取必须走 `business.tool.dateUtils.DateUtils`，禁止各模块自行 `import datetime` 写 `_now()`。
  - **创建数据时**：`create_time` 和 `update_time` 均写 `DateUtils.now()`
  - **修改数据时**：`update_time` 写 `DateUtils.now()`（`create_time` 不变）
  - **图数据库**：节点的 `create_time`/`update_time` 用 `DateUtils.timestamp()`（Unix int64）
  - **编码生成**：用 `DateUtils.compact()`
  - **禁止**：`datetime.utcnow()`、`datetime.now()`、`strftime()` 直接出现在非 `dateUtils.py` 文件中
- **节点/边属性分组展示规范**（强制）：`/ontology`、`/view-model` 和 `/sandbox-wargame` 右侧栏展示节点/边属性时，按三层分组显示（参见 [docs/property-layer-spec.md](docs/property-layer-spec.md)）：
  - **BasicProps**（基础属性，只读始终展开）：id / name / code / type / 时间 — 硬编码常量 `GraphSidebar.NODE_BASIC_KEYS` / `EDGE_BASIC_KEYS`
  - **ontoProps**（本体属性，只读默认折叠）：`ontol_model_attr` (attr_mapping='00') 继承字段 — 动态获取 `GraphSidebar.getOntoKeys(modelId)`
  - **DynamicProps**（动态属性，可编辑始终展开）：用户自定义 / 推理产出 / 剩余全部 — `GraphSidebar.renderDynamicProps()`
  - **分组函数**: `GraphSidebar.classifyProps(flatProps, basicKeys, ontoKeySet)` → `{basicProps, ontoProps, dynamicProps}`
  - **渲染函数**: `renderNodeBasic()` / `renderEdgeBasic()` / `renderOntoProps()` / `renderDynamicProps()` / `collectDynamicProps()`
  - **实现**：集中在 `webAPP/static/js/graph_sidebar.js`，三个页面只调 API，不各自写分组逻辑
  - **字段标签显示**（code→中文名转换）：侧边栏渲染属性时自动调用 `GraphSidebar.label(code)` 将字段 code 转为中文名显示
    - 数据来源：[webAPP/tool/fieldLabelService.js](webAPP/tool/fieldLabelService.js) — `FieldLabels.getName(code)`，页面加载时自动从 localStorage 缓存加载，过期后调 `GET /api/v1/field-labels` 刷新
    - 优先级：本体表 `ontol_model_attr.name`（有中文名）> 领域表 `ontol_domain_attr.name` > 兜底返回 code 本身
    - 显示格式：`中文名 (code)`，如 `项目号 (DOC_PROJECT_NO)`；无中文名时仅显示 code
    - 三个页面的节点/边渲染异步块中均需 `await FieldLabels.ready` 确保数据就绪
    - `graph_sidebar.js` 的 `renderOntoProps()` 和 `renderDynamicProps()` 通过 `_labelHtml(code)` 统一输出已转义的标签 HTML
- **边 CRUD 统一入口（强制）** 🆕：所有 ReactFlow 页面的边增删改查**必须通过 `GraphSidebar`**，禁止各页面自行定义。共享方法：
  - `GraphSidebar.saveEdgeProps(edgeId)` — 保存边属性（update），自动处理类型变更（delete+create）+ copy_version 注入
  - `GraphSidebar.deleteEdge(edgeId, afterDeleteEdge)` — 删除边（delete），含 confirm 弹窗
  - `GraphSidebar.createEdge(afterCreateEdge)` — 创建边（create），从老式表单 `#edgeSource/#edgeTarget/#edgeType/#edgePropsContainer` 读取
  - `GraphSidebar.insertNodeOnEdge(afterInsertNode)` — 边上插入节点（创建中间节点 + 上下端连线 + 删除原边）
  - `GraphSidebar.switchToInsertNode()` — 切换到边上插节点模式
  - `GraphSidebar.collectDynamicProps()` — 收集 `#dynamicPropsContainer` + `#ontoPropsContainer` 中所有属性
- **图 API 客户端统一入口（强制）** 🆕：所有页面节点/边的 HTTP CRUD 必须通过 `window.GraphCRUD`（定义在 [graph.js](webAPP/templates/js/graph.js)）：`updateNode/deleteNode/createNode/updateEdge/deleteEdge/createEdge`
- **`_edgeRefresh` 页面协议（强制）** 🆕：每个 ReactFlow 页面**必须**定义 `function _edgeRefresh()`，作为 GraphSidebar 边操作后的统一刷新回调。ontology/view_model/chat 页面：`if (_lastNeighborId) { loadNeighborhood(_lastNeighborId); } else { loadAndRender(); }`；沙盘页面：`_refreshGraph();`
- **雪花 ID onclick 精度保护（强制）** 🆕：HTML `onclick` 中传递 snowflake_id **必须用单引号包裹为字符串**（`onclick="fn('869266768265351168')"`），禁止裸数字（JS Number 精度丢失导致 `869266768265351168` → `869266768265351200`）
- **共享组件优先，禁止回退到内联**（强制）：已抽象为通用共享组件/函数的代码，修改时只改共享文件，不允许回退为各页面内联代码。
  - 前端共享组件：`graph.js`（GraphCRUD）、`graph_sidebar.js`（GraphSidebar）、`fieldLabelService.js`、`sys/sys.js`、`navbar.html`、`typeFilterCard.js`（含 `createOntoFilter` / `loadFromNodes` / `renderColorLegend` / `M_TYPE_COLORS`）等，改一处全站生效
  - 后端共享模块：`business/tool/`、`business/domainModel/`、`business/ontology/` 等，改一处全系统生效
  - **禁止**：因为调试困难就把共享函数 inline 到各页面，这会制造三份副本，后续每次改都要改三遍
- **配置目录规范**: 所有配置文件集中在根目录 `config/` 下 — `.env`（环境变量，gitignore）、`.env.example`（模板）、`settings.py`（Pydantic Settings 字段定义）、`models.yaml`（LLM 注册表）、`mcp_servers.json`（MCP 服务器列表）。**任何代码读取配置项（数据库路径/连接参数/API Key/日志级别...）必须通过 `config/settings.py` 统一入口，禁止各模块自行读取环境变量或硬编码路径**
- **产品版本号规范（强制）** 🆕：全产品唯一版本号 `APP_VERSION` 存在于 `config/.env`，配套 `APP_VERSION_DATE`（年-月-日）成对维护。模板通过 `_env.globals["app_version"]` / `_env.globals["app_version_date"]` 注入，所有静态资源统一用 `?v={{ app_version }}`，**禁止**手写 `?v=2` 等固定数字。界面展示：导航栏品牌区（`.brand-meta`）与登录页底部（`.login-version`）**版本号在上、年月日在下一行**。发版时改 `.env` 两行 + 更新 `PRODUCT_VERSION.md`（历史记录）+ 更新 `ARCHITECTURE.md` 头部元数据。详见 [PRODUCT_VERSION.md](PRODUCT_VERSION.md)。
- **前端按钮布局规范**: 新增按钮放在内容区顶部，必须有可见按钮不含快捷键；编辑/删除按钮：列表行右侧/卡片右上角
- **前端新增/编辑同页规范（强制）**: 新增和编辑**必须共用同一个弹窗/页面**，通过有 ID 还是无 ID 判断模式：有 ID → 编辑模式（查数据预填→更新），无 ID → 新建模式（空数据→插入）。禁止为编辑单独写一套弹窗或逻辑
- **树节点页面 URL 规范（强制）**: 所有「左侧树 + 点击节点加载右侧详情」的页面，点击树节点必须把节点主键写入 URL `?tree_id=xxx`（`history.replaceState` 不刷新）；URL 带 `tree_id` 时页面加载自动**展开祖先 + 选中节点 + 右侧展示详情**（即进入节点详情模式）。通用组件 `treeSidebar.js` 传 `urlParam: 'tree_id'` 自动实现；手写树（js-treeview 或自定义）需自己实现「点击写参数 + 初始化读参数恢复」
- **前端自适应规范**: 所有页面必须遵守 [webAPP/WEB_STANDARDS.md](webAPP/WEB_STANDARDS.md) — 4 级响应式断点 (1400/1000/640) + 6 种布局模式 + CSS 变量体系 + 黑白主题双模 + 最小触控尺寸 + 字体缩放标准 + 弹窗规范（强制：所有弹窗/弹出页只能通过点击弹窗内的**关闭按钮**（X 或「取消」）关闭，**禁止点击蒙层/遮罩关闭**）
- **前端架构文档** 🆕：[webAPP/WEB_ARCHITECTURE.md](webAPP/WEB_ARCHITECTURE.md) — 页面分类 / 数据流 / 加载顺序 / GraphSidebar 契约
- **JS 共享组件规范** 🆕：[webAPP/WEB_JS_STANDARDS.md](webAPP/WEB_JS_STANDARDS.md) — 边 CRUD 契约 / ID 精度保护 / 命名规范 / 检查清单
- **前端工具框架规范**: 所有前端工具框架（JS 库/CSS 主题/第三方组件）必须放在 `webAPP/templates/components/<工具名>/` 下（如 `webAPP/templates/components/treeview/`），通过 `app.mount("/static/components", ...)` 统一挂载，模板中 `url_for('static-components', path='工具名/文件名')` 引用。挂载顺序 `/static/components` 必须在 `/static` 之前
- **组件 & 插件引入规范**: 新增任何第三方组件/插件必须遵守 [docs/component-plugin-standard.md](docs/component-plugin-standard.md) — 核心原则：零构建（不引入 npm/webpack）、纯 Python 优先、自包含独立目录、信创环境兼容（Linux aarch64/loongarch64）。前端组件走 `webAPP/templates/components/`，后端依赖走 Poetry
- **前端 Sys 命名空间规范**: 系统管理通用 JS 接口位于 `webAPP/sys/sys.js`，挂载 `/static/sys/sys.js`。全局命名空间 `Sys`，所有系统页面通过 `<script src="/static/sys/sys.js"></script>` 引用。模块: `Sys.Util` (工具) / `Sys.Auth` (认证) / `Sys.Menu` (菜单) / `Sys.User` (用户) / `Sys.Role` (角色) / `Sys.Perm` (权限) / `Sys.Dept` (部门) / `Sys.RoleGroup` (角色组) / `Sys.Log` (日志) / `Sys.Can` (权限检查)。禁止在各个页面中重复定义 API 调用逻辑，必须用 `Sys.*` 模块
- **前端全局通用代码集中规范（强制）**: 🆕 所有页面共用的 JS 全局变量/函数/常量，**必须**集中在 `webAPP/templates/base.html` 的 `window._ontol` 命名空间下，**禁止**散落在各页面中各自定义或各自 fetch。包括但不限于：全局常量映射（如字段类型编码→中文标签）、全局工具函数、全局状态。每个页面只写自己特有的逻辑，通用的一律走 `_ontol.*`。
  - **`_ontol.TypeFilter` 共享 API**（`typeFilterCard.js`，base.html 加载）:
    | API | 签名 | 用途 |
    |-----|------|------|
    | `M_TYPE_COLORS` | `{ M_ENTITY: '#f59e0b', ... }` (11 种) | 本体类型→颜色映射常量 |
    | `create(opts)` | → `TypeFilter` 实例 | 创建筛选面板（containerId/title/items/onChange） |
    | `loadFromNodes(filter, nodeData, modelsUrl?)` | → Promise | 从节点统计 ont_type→加载模型→setItems |
    | `createOntoFilter(opts)` | → `{filter, loadFromNodes}` | 一步创建本体筛选器（含 TypeFilter + loadFromNodes） |
    | `renderColorLegend(containerId, labelNames?)` | void | 从 LABEL_COLORS 渲染颜色图例下拉 |
- **节点颜色使用 `ont_type` 属性判定（强制）** 🆕：所有 ReactFlow 页面的节点颜色、CSS className、侧边栏分类、本体筛选等，**必须以 `ont_type` 属性（如 `M_SCENE`）为唯一来源**，禁止用 Memgraph 图数据库标签（`labels(n)`）判断节点类型/颜色。原因：① 标签可以是多个值（`['Entity','M_SCENE']`），无法判定；② `ont_type` 只有一个值且是唯一权威来源。`LABEL_COLORS` 的 key 必须为 M_* 格式，`toFlowNode` 直接取 `n.properties?.ont_type`。**禁止任何兜底逻辑**——数据层缺 `ont_type` 就去补数据，程序层不允许用 `labels[0]` / `LABEL_ONT_MAP` 偷偷掩盖。涉及文件：[`ontology-constants.js`](webAPP/static/js/ontology-constants.js)、[`wargame_api.js`](webAPP/templates/js/wargame_api.js)、[`graph-layout.js`](webAPP/static/js/graph-layout.js)、三个页面的 `toFlowNode`。
- **全链路命名以数据库为准（强制）**: 🆕 后端变量、API JSON key、前端变量**全链路必须与数据库列名/表名一致**，禁止三端各起一套名字。数据库是唯一标准——列名叫 `attr_data_type`，API 就返回 `attr_data_type`，后端 dict key 就叫 `attr_data_type`，前端变量就叫 `attr_data_type`。表名叫 `ontol_domain_attr`，对应的 JS 对象就叫 `ontol_domain_attr`。新增代码强制遵守，存量逐步整改。
- **前端 JS 拆分规范（强制）**: 🆕 每个页面内联 JS（超过 30 行）必须抽到独立 `.js` 文件，放 `webAPP/templates/js/` 下，文件名与 HTML 同名（`chat.html` → `chat.js`）。`gateway/app.py` 挂载 `/static/pages-js` → `webAPP/templates/js`，模板中 `<script src="/static/pages-js/chat.js">` 引用。纯原生 JS，零构建，页面独享不共享，禁止 JS 文件中内嵌 Jinja2 模板变量。详见 [docs/js-split-spec.md](docs/js-split-spec.md)。
- **jQuery DOM 操作规范（强制）**: 🆕 所有 DOM 操作**必须**使用 jQuery，禁止原生写法。库位于 `webAPP/templates/components/jquery/jquery.min.js`，引用 `<script src="/static/components/jquery/jquery.min.js"></script>`。查：`$('#id')` / `$('.cls')`。改：`$(el).text(x)` / `.html(x)` / `.css('k','v')` / `.addClass('c')` / `.removeClass('c')`。事件：`$(el).on('click', fn)`。请求：`$.ajax({url, method, data, success})`。新增页面强制遵守，存量逐步迁移。
- **HTML 属性值转义**: 动态内容嵌入 HTML 属性时必须用 `escHtml()` 转义 `&` `<` `>` `"`，防止含引号的字符串截断 `value="..."`
- **黑白主题双模规范（强制）**: 🆕 系统支持黑夜/白天双主题，CSS 变量统一管理。所有新增/修改页面必须遵守：
  - **CSS 变量入口**: 黑夜主题见 `webAPP/static/css/main.css`，白天主题见 `webAPP/static/css/main-light.css`
  - **可用变量**（12 个）:
    | 变量 | 黑夜 | 白天 | 用途 |
    |------|------|------|------|
    | `--primary` / `--accent` | `#00d4ff` 青蓝 | `#2563eb` 蓝 | 主题色 |
    | `--primary-glow` | `rgba(0,212,255,0.3)` | `rgba(37,99,235,0.2)` | 发光阴影 |
    | `--bg-deep` | `#04081a` | `#ffffff` | 最深背景 |
    | `--bg-mid` | `#080c20` | `#f1f5f9` | body 背景 |
    | `--bg-card` | `rgba(8,12,32,0.88)` | `rgba(255,255,255,0.98)` | 卡片/节点背景 |
    | `--bg-layout` | `rgba(8,12,32,0.96)` | `#f8fafc` | 页面布局背景 |
    | `--bg-modal` | `rgba(8,12,32,0.98)` | `#ffffff` | 弹窗背景 |
    | `--bg-toolbar` | `rgba(10,15,40,0.92)` | `#ffffff` | 工具栏背景 |
    | `--bg-input` | `rgba(10,15,40,0.8)` | `#ffffff` | 输入框背景 |
    | `--bg-sidebar` | `rgba(10,15,40,0.96)` | `#f1f5f9` | 侧边栏背景 |
    | `--text` / `--text-hard` | `#e8ecf4` | `#111827` | 正文颜色 |
    | `--text-dim` | `#8892b0` | `#64748b` | 次要文字 |
    | `--border` | `rgba(0,212,255,0.15)` | `rgba(148,163,184,0.35)` | 边框 |
    | `--border-glow` | `rgba(0,212,255,0.35)` | `rgba(37,99,235,0.35)` | 发光边框 |
  - **硬禁止**: **任何页面 CSS 中禁止出现硬编码的背景色/文字色**（`#060b20` / `#080c20` / `#e8ecf4` / `rgba(10,15,40,*)` 等），必须用上面的 CSS 变量
  - **特殊情况**: 品牌色/语义色（绿成功/红错误/黄警告/紫 accent2）允许硬编码；ReactFlow 节点边框色允许硬编码（半透明叠加在 `var(--bg-card)` 上不影响可读性）
  - **登录页例外**: `/login` 页面不参与主题切换（未登录无用户偏好），可保留独立样式
  - **JS 主题切换**: 通过 `<link id="themeCss" disabled>` 加载白天 CSS，`disabled=true` 为黑夜（默认）。读用户 `theme` 字段（`00`=黑夜 `01`=白天），写 `PUT /api/v1/sys/users/{id}` 持久化
  - **自查清单**（提交前检查）: `grep -rn "background.*#0[0-9a-f]" webAPP/templates/pages/` 无输出（品牌色/语义色除外）
- **JS 变量命名**: 对话/副本 ID 统一用 `chat_id`（前后端一致），前端模块变量用 `currentChatId`
- **配置**: Pydantic Settings (config/.env)
- **日志**: structlog

## 关键功能

### 系统认证 & 鉴权 🆕

**鉴权中间件** (`gateway/middleware/auth.py`)：
- 拦截所有 `/api/` 请求：从 `Authorization: Bearer <token>` 提取 JWT
- 调用 `business/security/auth_service.verify_token()` 验证签名+有效期
- 验证通过 → `auth_service.load_permissions()` 加载权限 code 列表（进程内内存缓存 60s + 直接查 DB，不依赖 Redis）
- 注入 `request_context`（ContextVar）：`{user_id, username, permissions, trace_id}`
- 失败 → 401 Unauthorized
- 白名单：登录页 `/login`、登录 API `/api/v1/sys/auth/login`、静态资源、健康检查
- 页面路由（非 API）不校验 token，以 anonymous 身份放行

**登录页** (`/login`)：独立模板（不含导航栏），用户名+密码 → `POST /api/v1/sys/auth/login` → JWT + 用户信息写入 localStorage

**JWT 认证服务** (`business/security/auth_service.py`)：
- `authenticate(username, password)` — 校验密码 → 签发 JWT（HS256，默认 8h 过期）
- `verify_token(token)` — 验证签名+有效期 → 返回 payload `{user_id, username}`
- `load_permissions(user_id)` — 查用户角色→权限 code 列表，进程内内存缓存 60s + 直接查 DB（不依赖 Redis，Redis 未启动菜单接口也不卡）
- `hash_password(password)` — SHA-256 加盐哈希
- `change_password(user_id, old, new)` — 校验原密码 → 更新

**导航栏用户区** (`webAPP/templates/components/navbar.html`)：
- 右侧显示当前登录用户名（从 `localStorage.ontol_user` 读取）
- 鼠标悬停弹出「退出登录」→ 确认后清空 token + 用户信息 → 跳转登录页 `/login`

**全局 fetch / XHR 拦截** (`webAPP/templates/base.html`)：
- 页面加载时替换 `window.fetch` + `window.XMLHttpRequest`，所有 `/api/` 请求自动注入 `Authorization: Bearer <token>`
- 一次配置，所有继承 `base.html` 的页面自动生效，无需每个页面单独传 token
- 如果页面自己传了 Authorization 头（如登录接口），全局拦截不会覆盖
- **401 统一跳登录页**：fetch + XHR 拦截检测到 `401`（登录接口 `/auth/login` 除外，避免登录页死循环）自动跳 `/login?redirect=<原页面>`，登录后跳回原页面

**用户数据访问** (`infrastructure/db/user_repo.py`)：同步 SQLite 读函数 — `find_user_by_username` / `find_user_by_id` / `get_user_permission_codes` / `update_user_password`

**系统管理数据访问** (`infrastructure/db/sys_repo.py`)：同步 SQLite CRUD — 14 张表全表查询/创建/更新/软删除 + 6 组关联表操作（用户-角色/用户-部门/角色-权限/角色-菜单/角色-场景/角色组-角色）

**系统管理业务服务** (`business/security/sys_service.py`)：纯数据变换 + 校验 — 密码自动哈希、code 唯一性校验、菜单/部门树构建、系统预设数据保护

**⚠️ 0-based 分页（强制）**：后端所有 `list_*` 函数的 `page` 参数从 0 开始（`offset = page * page_size`），前端调用列表 API 时**必须传 `page=0`**（不是 1）。传 `page=1` 会跳过第一页数据导致空列表。

#### 角色权限边界规范（强制）

系统中所有角色按以下权限边界执行，**新增角色、分配权限、前端按钮显隐、API 鉴权均须遵守本规范**。

**6 角色定义**：

| 角色 | 代码 | 状态 | 说明 |
|------|------|------|------|
| 超级管理员 | SUPER_ADMIN | 启用 | 平台级/基础设施级，拥有系统所有权限 |
| 系统管理员 | ADMIN | 启用 | 应用级/业务级，管理日常运营 |
| 组织管理员 | MANAGER | 启用 | 部门领导，管理本部门人员及业务审批 |
| 普通员工 | EMPLOYEE | 启用 | 执行日常业务操作 |
| 审计员 | AUDITOR | 启用 | 查看系统日志和操作记录 |
| 访客 | GUEST | 禁用 | 仅拥有只读权限 |

**SUPER_ADMIN vs ADMIN 权限边界**：

| 维度 | SUPER_ADMIN | ADMIN |
|:-----|:------------|:------|
| **权限定位** | 平台级/基础设施级 | 应用级/业务级 |
| **用户管理** | 可创建、修改、删除包括 ADMIN 在内的所有账号 | 可管理 MANAGER、EMPLOYEE 等下级角色，**不可操作 SUPER_ADMIN 账号** |
| **角色管理** | 可增删改所有角色，包括 ADMIN 角色本身的权限配置 | 可配置下级角色的菜单/权限，**不可修改 SUPER_ADMIN 角色** |
| **系统配置** | 可修改系统参数、字典、日志策略、备份策略等全局配置 | 可修改业务参数，**不可修改系统核心配置** |
| **数据范围** | 全平台所有数据，包括操作日志、登录日志、审计记录 | 全平台业务数据，**审计日志通常只读或受限** |
| **安全隔离** | 操作记录独立审计，通常需二次认证（如 MFA） | 受常规审计策略约束 |

**角色层级链**（上级可管下级，不可逆向）：

```
SUPER_ADMIN > ADMIN > MANAGER > EMPLOYEE
                 ADMIN > AUDITOR
                          GUEST (独立，禁用状态)
```

**权限粒度规范**：

所有权限 code 采用 `<resource>:<action>` 格式，按模块分组：

| 模块 | 资源 | 权限 code | 说明 |
|------|------|-----------|------|
| 用户管理 | user | `user:add` `user:edit` `user:delete` `user:view` | CRUD + 查看 |
| 角色管理 | role | `role:add` `role:edit` `role:delete` `role:view` `role:assign` | 含分配权限/菜单/场景 |
| 组织管理 | org | `org:add` `org:edit` `org:delete` `org:view` | 部门树管理 |
| 菜单管理 | menu | `menu:add` `menu:edit` `menu:delete` `menu:view` | 菜单树配置 |
| 系统配置 | sys | `sys:config:read` `sys:config:write` | 全局参数/字典/日志策略 |
| 审计日志 | audit | `audit:log:view` `audit:log:export` `audit:log:delete` | 操作日志+登录日志 |
| 数据导出 | data | `data:export` | 业务数据导出 |
| 本体模型 | ontology | `ontology:model:view` `ontology:model:edit` | 本体模板管理 |
| 场景管理 | scene | `scene:view` `scene:edit` | 推演场景管理 |
| 文件上传 | upload | `upload:file` `upload:parse` | 上传+AI解析 |
| LLM 配置 | llm | `llm:config:view` `llm:config:edit` | 模型配置管理 |
| 推理机 | reasoner | `reasoner:run` `reasoner:config` | 推理执行+配置 |
| 沙盘推演 | wargame | `wargame:view` `wargame:execute` | 推演查看+执行 |
| 数据管理 | datasource | `datasource:view` `datasource:edit` | 数据源配置管理 |
| 本体治理 | governance | `governance:view` `governance:edit` `governance:approve` | 🆕 发布快照查看 / 创建草稿与规则测试 / 审批发布与废弃 |

**默认权限分配矩阵**：

| 权限 code | SUPER_ADMIN | ADMIN | MANAGER | EMPLOYEE | AUDITOR | GUEST |
|-----------|:-----------:|:-----:|:-------:|:--------:|:-------:|:-----:|
| `user:add/edit/delete` | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| `user:view` | ✅ | ✅ | ✅(本部门) | ❌ | ✅ | ❌ |
| `role:add/edit/delete` | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| `role:view/assign` | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| `org:add/edit/delete` | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| `org:view` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| `menu:*` | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| `sys:config:write` | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| `sys:config:read` | ✅ | ✅ | ❌ | ❌ | ✅ | ❌ |
| `audit:log:view` | ✅ | ✅(只读) | ❌ | ❌ | ✅ | ❌ |
| `audit:log:delete` | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| `data:export` | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| `ontology:model:view` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| `ontology:model:edit` | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| `scene:view` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| `scene:edit` | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| `upload:*` | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| `llm:config:*` | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| `reasoner:*` | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| `wargame:*` | ✅ | ✅ | ✅ | ✅ | ❌ | ❌ |
| `datasource:*` | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| `governance:view` | ✅ | ❌(需显式授权) | ❌ | ❌ | ❌ | ❌ |
| `governance:edit/approve` | ✅ | ❌(需显式授权) | ❌ | ❌ | ❌ | ❌ |

**实施规则**：

1. **新功能上线**时，必须在权限粒度表中注册对应 permission code，并更新默认权限分配矩阵
2. **前端按钮/菜单显隐**：调 `Sys.Can.do('code')` 或 `Sys.Can.guard('code', '#selector')` 控制，不可硬编码角色判断
3. **API 鉴权**：路由层通过 `request_context.get()` 获取 `permissions`，禁止在路由里写死角色名判断
4. **角色 code 不可硬编码**：检查权限用 permission code（如 `user:add`），不用角色 code（如 `SUPER_ADMIN`）
5. **种子数据优先**：权限节点和分配矩阵的初始数据写入 `sqlite_db.py` 种子，确保首次部署可用。种子数据规范详见 [DB_seed_sqlite_data.md](DB_seed_sqlite_data.md) 和 [DB_seed_graph_data.md](DB_seed_graph_data.md)

### AI 对话 (/api_chat)
- **数据分工**：对话列表从 `GET /api/v1/chats` 实时查 SQLite 渲染 DOM（不存 localStorage），消息内容存浏览器 localStorage（`chat_msg_{id}`）
- 左侧历史对话列表 — 每次刷新从 DB 实时查询，按 `update_time` 降序
- 新建对话时 `POST /api/v1/chats` 写入 DB + 弹出场景多选弹窗 + 副本选择下拉
- 对话标题变化时 `PUT /api/v1/chats/{id}` 同步更新 DB
- 删除对话时 DB 软删除 + localStorage 清除消息 + 场景/副本绑定清除
- **副本自动绑定**：LLM 调用 `call_reasoner` → `ensure_cope_for_reasoning(chat_id)` 自动创建副本并绑定对话。副本名称 = 对话名称 + " - AI推理"。每次对话发送消息时从 DB 实时查绑定传给后端
- **对外连接**：右上角「🔗 对外连接」按钮，展示可分享 URL + SSE curl 示例
- LangChain ReAct Agent 用选中的提示词替代默认 `CHAT_DEFAULT_PROMPT` 驱动推理（12 工具）
- SSE 流式推理管道 + 工具调用卡片 + 推理结果右侧面板
- **推理语义字段（Agent 核心输出契约）**：推理机执行后通过五个字段承载全部推理语义——`description`、`impact_oneself`、`impacted_by`、`precondition_msg`、`execution_msg`
- **初始节点赋值**：`call_reasoner` 支持 `init_node_props_json`（JSON 属性名→属性值），推理机克隆种子节点后覆盖到种子副本节点再推理（`update_node_props` 过滤 None，无值不赋）

### 场景配置 (/prompt-manager) 🆕 场景列表 + 三步向导

**默认进来是场景列表页**（`/prompt-manager` 不带参数）——已建场景在这里查询和管理，不是一进来就进创建向导。

**URL 语义**由 `gateway/routes/page_routes.prompt_manager_page` 决定，只有 `step` 与 `scene_id` 两个参数：

| 参数 | 视图 |
|------|------|
| 无参数 | 场景列表（默认入口） |
| `?step=1` | **新建场景**：向导第 ① 步（选实体） |
| `?step=1&scene_id=x` | **修改场景**：同一套向导，从第 ① 步进入，已选实体按 `scene_id` 恢复 |
| `?step=2&scene_id=x` / `?step=3&scene_id=x` | 直接进入该场景的第 ②/③ 步 |
| `?scene_id=x`（不带 step） | 直接进入该场景的第 ② 步 |

**新建与修改共用同一套三步向导**，唯一区别是 URL 是否带 `scene_id`：不带 = 新建（第 ① 步点「下一步」时才创建草稿场景，名称默认「未命名场景」，到第 ③ 步再填写正式名称）；带 = 修改已有场景。向导内 URL 由 `history.replaceState` 同步，刷新/返回不丢现场。

**单场景原则（强制）**：向导始终只服务 URL 里那一个场景（`scene_id`），向导内**不提供**场景选择/切换 —— 第 ② 步只列当前场景的提示词（无场景目录侧栏），第 ③ 步只填当前场景的信息。场景的浏览、新建、删除一律在**场景列表页**（`/prompt-manager` 不带参数）完成。

| 视图 | 内容 |
|------|------|
| 场景列表（默认） | **查**：搜索框按名称/编码/描述前端过滤 + 列表显示已选实体数/启动状态/更新时间；**增**：「＋ 新建场景」→ 向导第 ① 步；**改**：「✏ 编辑」→ `?step=1&scene_id=xxx` 进入同一套向导；**删**：「🗑 删除」（软删，系统场景 `scene_is_system='1'` 不显示删除按钮）。点整行 = 进入该场景的第 ② 步 |
| ① 选择实体 | 三栏：左「本体类目树」（域→类，类色点由后端 color 下发）+ 中「实体清单」（搜索/全选当前/勾选）+ 右「已选实体摘要」（计数/移除/清空/实例规模/下一步） |
| ② 配置提示词 | **只服务 URL 里那一个场景**（无场景选择/切换）：当前场景名与启动状态 + 提示词卡片 + ⚙ 推演配置，按钮为「🧩 重选实体」「＋ 新建提示词」「下一步：填写场景信息」 |
| ③ 填写场景信息 | **可填写场景信息**（名称/编码/描述，按 ID 取回预填）+ 只读汇总（已选实体/推演节点/推理规则/当前状态）；由第 ② 步右上「下一步：填写场景信息」进入 → 「发布场景」按钮 = `PUT /api/v1/scenes/{id}` `{name, code, scene_desc, enabled:true}`（不传 `parent_scene_id`，父子关系保持不变） |

**层级映射（强制口径）**：域 = `ontol_domain_model` 顶级（`domain_level=0`）；类 = 域下子级模板（任意层级展平）；实体 = 该类对应的**图实例**（Memgraph 节点，`template_id` = 类的模板 ID）。

**域自身即类（强制）**：本体图按领域模板逐个生成节点，`domain_level=0` 的模板同样直接挂有实例。当域模板自身有实例时，它同时作为该类目下的一个「类」列出——只收后代模板会让这些节点在任何类目下都取不到（实测漏 8/29 个实体）。

**图属性口径（强制）**：图节点用 `template_id` 关联业务领域模板（实测线上 36/36 节点均带此属性，32 个命中 `ontol_domain_model.id`）。**不要**用 `domain_model_id` 写查询——该字段只出现在已过时的 `scripts/seed_production.py` 中，线上图一个都没有。

**新增接口**（`gateway/routes/ontology_routes.py`）：

**场景列表**：`GET /api/v1/scenes` 额外返回 `entity_count`（该场景已选实体数，相关子查询一次取回，列表页不做 N+1 请求）。

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/v1/scene-catalog/tree` | 域→类 两层目录 + 每类实例数（实体清单懒加载，首屏不塞上万实例） |
| `GET` | `/api/v1/scene-catalog/entities?class_id=&keyword=` | 按类列实体清单（`base_only`，排除副本节点） |
| `GET` | `/api/v1/scenes/{id}/entities` | 读已选实体 + 解析展示信息（从第 2 步返回时恢复清单） |
| `PUT` | `/api/v1/scenes/{id}/entities` | 原子替换已选实体集合 |

**新增模块**：`business/scene_catalog.py`（目录组装 + 实体清单 + 已选读写）、`infrastructure/db/scene_repo.py`（`ontol_scene_node` 数据访问）、`business/dynamic_constant/onto_color_const.py`（本体类型标识色，与前端 `M_TYPE_COLORS` 同源）；`GraphMemory` 新增 `count_base_nodes_by_template()` 与 `list_nodes(template_id=...)`。

**存储复用（强制）**：已选实体落 `ontol_scene_node`（第 2 步推演节点范围用同一张表，两者是同一份数据，任一入口均为**原子替换**）。

**前端**：`webAPP/templates/pages/prompt_manager.html`（向导壳）+ `webAPP/templates/js/prompt_manager.js`（IIFE 封装，jQuery + 事件委托 `data-pm-action`，无内联 onclick）。弹窗仅通过关闭按钮关闭，禁止点击蒙层关闭。

**其余沿用**：提示词 CRUD `GET/POST /api/v1/scenes/{id}/prompts` + `GET/PUT/DELETE /api/v1/prompts/{id}`；系统场景（`scene_is_system='1'`）受保护不可删/改。

### 沙盘推演 (/sandbox-wargame + /sandbox-wargame-copy-forward-chain) 🆕 双页拆分

**原版页** `/sandbox-wargame`：图编辑 + 推理推演 + 副本管理弹窗。
- **默认布局统一** 🆕：首屏（`sandbox_wargame.js` 的 useEffect）+ `loadAndRender`（`wargame_graph.js`）均走 `_applyLevelLayout`（level 分列 + 父子对齐，父节点取子节点 y 中间值，与 /ontology 一致）
- 工具栏两行：编辑器按钮 + 🎨 图例 | ▶ 新建推演 + 📋 副本管理 + 置信度
- `newCopeCard()` 创建副本 → `enterCopeMode()` 跳转 `/sandbox-wargame-copy-forward-chain?id=xxx`

**副本页** `/sandbox-wargame-copy-forward-chain` 🆕：独立页面，完全复刻原版 UI + 独立 JS。
- 工具栏一行：编辑器 + 刷新（`_refreshGraph()`） + 图例（副本页去掉搜索/重置按钮，刷新统一走 `_refreshGraph()`）
	- 工具栏二行靠左：`当前副本` + 下拉框（`refreshCopeSwitcher`） + `▶ 推演` + `🔄 再次推理` + `🔄 重新克隆` + 置信度 + `🔍 对比差异`
- 副本模式始终激活（`copeModeId` 从 `?id=` 提取），隐藏本体筛选 + 图例
- 左侧 TypeFilterCard 面板 + 图例在副本模式隐藏
- **graph.js 全局图引擎** 🆕：所有 ReactFlow 页面（5 个）加载 `graph.js`，提供 `window._clearCanvas()` — React flushSync 强制同步清空画布，禁止 setTimeout/requestAnimationFrame 介入画布渲染。`_flushRender` 统一画布渲染入口，所有渲染路径走 `_clearCanvas` 先清空再写。**全系统渲染管线移除所有 setTimeout。**
- **graph.js 全局状态所有权（强制）** 🆕：`_nodesCache` / `_edgesCache` 为画布节点/边唯一数据源，`GraphCanvas` 为全局唯一写入口。页面只能通过 `setupGraphState(setNodes, setEdges)` 初始化 + `_getNodes()/_getEdges()` 读取，**禁止页面直接写 `_setNodes/_setEdges` 或操作缓存**。需要定制全局行为时，拷贝共享文件到自己页面独立维护（如态势模式拷贝 `situation_cope_api.js` / `_core.js` / `_graph.js`），**禁止修改共享文件**。
- **节点点击两段式** 🆕：第一下=设初始节点 + 展开下游 10 层，后续点击=只换目标节点不重扩初始（清空按钮可重置初始节点）
- JS 分层：6 个共享（`graph.js` + `wargame_api/store/graph/core/ui.js`）+ 2 个独立（`sandbox_wargame.js` / `sandbox-wargame-copy-forward-chain.js`）
- `wargame_core.js`（原 `wargame_cope.js` 重命名）— 共享：入口/退出/推理/CRUD 弹窗
	- `sandbox-wargame-copy-forward-chain.js` — 独立：`resetCopeNodes`/`clearCopeNodes`/`reReason`/`copeDiff`/`refreshCopeSwitcher`/`switchCope`/`ontoFilter`
	- **对比差异** 🆕：工具栏第二行「🔍 对比差异」按钮 → `copeDiff()` → 弹窗展示副本 vs 原始节点/边属性差异（新增/修改/删除/仅副本），勾选差异项 → `✅ 应用到原始数据` → 更新原始图属性。差异应用后调 `insert_cope_change()` 写入 (ontol_cope_change_log/_detail) 更新日志。
	  - 后端：`cope_diff()` 遍历副本节点/边逐属性对比 `_diffProps`/`_diffOneNode`/`_diffOneEdge`；`cope_diff_apply()` 将选中差异写入原始图 `_applyNodeDiffItem`/`_applyEdgeDiffItem`
	  - API：`GET /cope-versions/{id}/diff` → 差异数据；`POST /cope-versions/{id}/diff-apply` → 应用选中差异。路由层做 sf 字符串→int 转换。
  - 前端：`_fetchDownstreamNeighbors()` 和 `searchNodes()` 在 `copeModeId` 非空时自动拼 `&copy_version=<copeModeId>`
- **画布刷新统一入口** 🆕：所有 CRUD 操作（创建/修改/删除节点/边 + 拖拽连线 + 清除搜索）后统一调 `_refreshGraph()` → 副本模式走 `loadCopeGraph(copeId)`，邻域模式走 `loadNeighborhood(_lastNeighborId)`，否则走 `loadAndRender()`。定义在 `wargame_ui.js:10`，8 个调用点全走此函数，禁止内联三目判断。
- **节点局部更新原则（强制）** 🆕：`PUT /ontology/nodes/{id}` 只按 `properties` 合并更新，不自动对比旧属性删除未传字段。前端只需传要改的字段，其余不动。需要删除字段时显式传 `remove_keys`。
- **CRUD 画布局部更新原则（强制）** 🆕：ontology/view-model 两页面的增删改节点/边 → `_setNodes/_setEdges` 函数式更新只动被修改的局部，**禁止调 `loadAndRender` 全量刷新**。只有搜索/本体分类过滤/重置/页面初始化才可以全量刷新。涉及函数：`saveNodeProps` / `createNode` / `createEdge` / `deleteFromCanvas`。
- **本体分类筛选** 🆕：非副本页面左侧 TypeFilterCard 本体分类筛选（`createOntoFilter`） + 工具栏 🎨 颜色图例（`renderColorLegend`），共用 `typeFilterCard.js` 共享函数。副本模式（`?id=`）下 `enterCopeMode` 隐藏两者（`$('#typeFilterPanel, #colorLegend').hide()`），`exitCopeMode` 恢复显示（`.show()`）。`loadData()` 和 `loadAndRender()` 支持 `ontType` 参数传递 ont_type 过滤。

### 本体语义 (/ontology-template)
- 独立页面 `ontology_template.html`，数据源 `ontol_model` + `ontol_model_attr`
- 左侧 **js-treeview** 树形导航，后端 `build_model_tree(table="ontol_model")` 构建
- 点击树节点名 → 右侧加载模型详情（基本信息 + 预置字段表格 + 自定义字段表格）
- 字段分为「系统预设」（`attr_is_system='1'`，🔒不可删改）和「自定义字段」
- **示例值字段** 🆕：`ontol_model_attr` 新增 `attr_example_value`（示例值说明），字段列表展示「示例值说明」列（排在「默认值」前）。原 `attr_default_value` 内容已迁移到 `attr_example_value` 并清空默认值（迁移在 `create_sqlite_db` + `seed_default_data` 幂等执行）
- 前端表格禁编辑 + 后端 PUT/DELETE 403 保护
- 工具栏：📂全部展开 / 📁全部折叠 / 🔍搜索过滤
- 静态资源：`webAPP/templates/components/treeview/` 下，通过 `/static/components/treeview/` 访问
- **继承字段 API**：`GET /api/v1/ontology-models/{model_id}/inherited-fields` — 传入模型 ID，返回该模型 + 所有上级的完整字段列表（下级覆盖上级）

### 业务语义 (/domain-model)
- 独立页面 `domain_model.html`，数据源 `ontol_domain_model` + `ontol_domain_attr`
- 左侧 **js-treeview** 树形导航，后端 `build_model_tree(table="ontol_domain_model")` 构建
- 新建/编辑表单中「本体模板」为 `<select>` 下拉框，数据来自 `/api/v1/ontology-models/tree`（ontol_model 表），选中的本体模型 ID 写入 `ontol_domain_model.ontol_model_id` 外键（数据库默认值 `M_ENTITY` 实体类型）。🆕 下拉框只显示本体节点类型（`M_*`），过滤关系类型（`R_*`）——前端传 `exclude_relations=true`，后端 SQL `code NOT LIKE 'R_%'` 过滤
- **预设字段从本体模板继承** 🆕：新建领域模板时 `create_domain` 自动调 `sync_preset_fields_from_ontology()`，新建特征本体时 `create_feature` 自动调 `sync_feature_preset_fields()`，把本体模板（`ontol_model_id`）的继承字段（沿 `ontol_parent_id` 上溯，如 M_ROOT→M_ENTITY 共 42 个 / M_BEHAVIOR 47 个）分别写入 `ontol_domain_attr`/`ontol_feature_attr` 作为预设字段（领域 `attr_is_system='1'`）。**只在新建时继承，修改（update）不重新继承**。前端详情按 `f.is_system`（数据库 `attr_is_system`）划分「预置字段/自定义字段」；种子初始化时 `seed_default_data()` 也会遍历领域模型补全。语义：**从本体模板继承的字段 = 预设字段，领域模型自己添加的 = 自定义字段**。🆕 预设字段（继承字段）的「默认值」可点击编辑（`update_domain_field` 仅放行 `default`，其余属性锁定）。🆕 新建时选择本体模板后前端预览「名称/编码/默认值」三列（**显示精简、数据完整入库**），默认值可直接改（`preset_defaults` 覆盖）；编辑时切换本体模板弹 confirm，确认后 `update_domain` 清空旧预设字段（`resync_preset_fields`）重新继承新模板字段
- **继承字段 API**：`GET /api/v1/domain-models/{domain_id}/inherited-fields` — 传入领域模板 ID，沿 `domain_parent_id` 上溯返回完整字段列表（下级覆盖上级）
- **字段标签 API**：`GET /api/v1/field-labels` — 返回全量本体字段 + 领域字段的 code→name 映射（`{ontoLabels, domainLabels}`），供前端侧边栏将字段 code 转为中文名显示
- **动态 SQL 字段** 🆕：`ontol_domain_model` + `ontol_feature_model` 均新增 `db_dynamic_source`（动态 SQL 数据源，TEXT）。领域/特征模板可配置动态 SQL/JSON 数据源，语义对齐推理机节点的 `db_dynamic_source` 裂变配置。前端表单（领域模型新建/编辑 + 特征本体新建/编辑）均提供「动态 SQL」textarea 输入框
- **特征本体区块** 🆕：右侧详情最下方「特征本体」区块，给当前实体（领域模型）挂载其他本体（行为本体 M_BEHAVIOR / 规则本体 M_RULE 等），操作 `ontol_feature_model`（实体特征本体）+ `ontol_feature_attr`（实体特征本体字段）。创建表单含**名称/编码/本体类型/动态SQL/属性**（属性动态添加）；特征本体支持**嵌套**（`feature_parent_id`，子特征本体内联渲染成树）；字段可动态增删；🆕 支持**编辑**（✎ 按钮 → 内联编辑表单改名称/编码/描述/动态SQL）+ 展开详情展示**描述/动态SQL**。API：`GET /api/v1/feature-models?domain_model_id=`（按领域过滤）+ `/nodes` 子路径 + `PUT /feature-models/{id}`（编辑）。前端 JS 已拆分到 `domain_model.js`
- **实体本体类型体系（10 种）** 🆕：实体本体 `M_ENTITY` 作为根实体，可挂靠 **9 种特征本体（子本体）**——事件 `M_EVENT`、场景 `M_SCENE`、异常补偿 `M_EXCEPTION`、模板 `M_TEMPLATE`、行为 `M_BEHAVIOR`、行为主体 `M_ACTOR`、规则 `M_RULE`、规则主体 `M_RULER`、质量约束 `M_QUALITY`。**全局图视角只查实体本体 M_ENTITY**，点击实体后展开其下游特征本体（R_CONTAINS 关联），其他实体随之隐藏。
- **一键生成本体** 🆕：`/domain-model` 实体关系图工具栏「生成本体」→ `POST /api/v1/domain-models/generate-ontology`。流程：① 串行读取领域实体模板与特征本体模板 ② 按原始资产 `source_id` 增量更新已存在图节点/边，未生成时才创建，绝不删除原始节点 ③ 原始节点 `source_id` 分别为 `ontol_domain_model.id` / `ontol_feature_model.id`，原始边使用稳定资产关系键，`template_id` 仅保留兼容映射，显示名允许重复 ④ 属性为继承字段与默认值，已存在节点保持雪花 ID，服务端原子递增资产版本并写入图节点，外部输入不得设置 `version` ⑤ 实体层级用 `R_SUBCLASS_OF`，实体到特征用配置的关系类型连接；解绑或改向时仅删除失效原始边 ⑥ 建边只连接原始端点，副本空间绝不参与匹配、更新或删除。业务逻辑在 `business/domain_model/domain_service.py::generate_ontology_graph()`。

### 本体建模 (/ontology) — 导航栏下拉含 2 个子菜单：世界建模 `/ontology` · 视图模式 `/view-model`

#### 视图模式 (/view-model) — 三栏式本体建模界面 🆕
- **三栏布局**：Header（标题+刷新+当前阶段/运行记录）+ 左模型目录树 240px + 中间画布 + 右属性面板 300px + 底部校验评审栏
- **左模型目录树**：`GET /ontology-models/tree?exclude_relations=true`，实体本体数字升序 M1-M8 + ME/MT（共 10 类），点击按 `ont_type` 过滤中间图
- **中间 Tab**：模型图（ReactFlow 查询图，只读展示 + 点击节点看详情）/ 结构化编辑（表格改 name）/ YAML（节点边序列化）
- **右元素详情**：当前元素名称/描述 + 统计卡片（属性/行为/查询/Mapping）+ 「被引用于」入边引用 chips + GraphSidebar 属性详情
- **底部状态栏**：校验扫描（DSL `$.attr` 引用字段存在性）+「💡 大模型建议」+ AI修复/提交评审占位按钮
- **大模型建议** 🆕：底部「💡 大模型建议」按钮 → 收集当前图数据概要（节点/边总数、类型分布、节点清单）→ `POST /api/v1/chat`（`tool_mode='chat_only'`）→ SSE 流式建议弹窗。后端 `view_model_page` 注入 `model_groups`/`default_model`（LLM 配置分组）
- **推演轨迹** 🆕：点击节点 → 清空其他节点、只保留当前节点，沿下游出边 BFS 展开轨迹（`loadNeighborhood` + `_applyTrajectoryLayout` 分层布局），URL 加 `?node_id=<雪花ID>` 进入节点模式

#### 世界建模 (/ontology)
- ReactFlow 图可视化 + 侧边栏节点/关系 CRUD + 边上插入节点
- **只查实体本体** 🆕：`GET /ontology/nodes` 在 `base_only=true` 且未指定 `ont_type` 时后端默认 `ont_type=M_ENTITY`，全图页面（/ontology /view-model 沙盘）原始图节点列表默认只显示实体本体，其余类型作为子本体经点击展开。
- **两段式点击 + 查询卡片** 🆕：点击实体 → 右侧「节点详情」+ 左上角「查询卡片」同现同消，被点击实体居中（`setCenter`），其余实体消失、只展开该实体的下游特征本体（R_CONTAINS）；查询卡片含「类图谱」（展开方式树形/时间轴/辐射/因果链 + 可视节点 + 展开深度 + 搜索/重置/刷新）和「实体图谱」（血缘关系 `GraphLineage.load`）两个页签。
- **节点模式 + URL 参数** 🆕：点击节点进入节点模式，URL 加 `?node_id=雪花ID`（`history.replaceState`）；点「清除」→ 去掉 `node_id` 整页跳转恢复最原始状态（`/view-model` 同样支持）。点空白只取消选中不退出，退出统一走「清除」按钮。
- **节点模式创建下游本体** 🆕：节点模式（`_lastNeighborId` 非空）下点「＋ 节点」，创建的本体自动挂当前节点下游（`GraphCRUD.createEdge(父, 新节点, 'R_CONTAINS')`）；全局模式下创建锁定为实体本体 `M_ENTITY`（下拉框禁用）
- **挂靠子本体** 🆕：`POST /api/v1/ontology/nodes/{id}/attach`（body `{ont_type,name}`，实体→R_CONTAINS→子本体）、`GET /api/v1/ontology/nodes/{id}/children`（列出子本体，ont_type≠M_ENTITY）。业务逻辑在 `business/domain_model/domain_service.py::attach_child_ontology()`。
- **节点可视化** 🆕：矩形节点（120×32、标签内嵌）+ 语义形状（M_BEHAVIOR/M_EVENT/M_EXCEPTION=菱形、M_ACTOR/M_QUALITY=椭圆、其余=圆角矩形）+ 正交连线（`smoothstep`→`step`）+ level 分层布局（L0 左→L2 右，父子垂直对齐）。
- **数据模式切换** 🆕：工具栏右侧 3 个互斥按钮 — 📊 全量（默认，含原始+副本）/ 📄 原始（`base_only=true`）/ 📋 副本（`copy_only=true`，仅 copy_version 非空）。后端 `list_nodes` / `list_all_edges` 新增 `copy_only` 参数
- 节点创建/更新/删除 + 关系创建/删除 → 自动写 `ontol_data_his` + 递增图节点 `version` 版本号
- 点击节点侧边栏显示「📜 历史版本」— 点击每条可弹窗查看变更前后对比
- **边属性**：创建关系时自动预填标准边属性（condition/execution/description等），支持动态增删自定义属性
- 点击画布上的边 → 查看/编辑边属性（`PUT /ontology/edges/{edge_id}`），仅显示有值的属性；可切换到「边上插入节点」模式
- 关系类型为自由输入框（非下拉）

### AI 对话调整（/ontology 工具栏）🆕
- 复用 `/ontology` 的 ReactFlow 图编辑 + 右侧 AI 对话面板（工具栏「💬 AI 对话」按钮开关），共用 `/api/v1/ontology/*` API + `/api/v1/chat` SSE
- **执行动作 modifier**（`capabilities/agents/chat_modify_onto_agent.py`）：
  - 4 工具：`search_knowledge_graph` / `execute_cypher` / `get_ontology_knowledge` / `log_model_change`
  - `log_model_change` — 每次成功修改后调用 `business.updateLog.insert_model_change()` 写入 `ontol_model_change_log` + `ontol_model_change_detail`
  - `_current_user_id` 使用 `ContextVar`（并发安全），由 `chat_routes.py` 从 `request_context.username` 注入
- **独立系统提示词**（`CHAT_MODIFY_SYSTEM` / `CHAT_MODIFY_ONTO_DEFAULT_PROMPT`，自包含不共享 `/api_chat`）— L0~L8 铁律：
  - **L0** 改前查标准（`get_ontology_knowledge("generation")`）
  - **L1** 先查后改（`execute_cypher(MATCH)` 确认存在）
  - **L2** 修改原始图，不走副本（`execute_cypher` SET/CREATE/DELETE）
  - **L3** 先列再改（列出"当前值"→告知"改为"）
  - **L4** 聊天确认（列出完整修改计划，等用户明确同意后再执行）
  - **L5** 谨慎删除，先确认
  - **L6** 改后验证（`execute_cypher(MATCH)` 验证结果）
  - **L7** 改后记日志（`log_model_change` — name/change_type/description/details 逐字段记录）
  - **L8** 少废话直接执行
- **工作流（严格按顺序）**：查规范 → 查当前值 → 列修改计划 → 等用户确认 → 执行 → 验证 → 记日志
- **右侧 AI 对话面板**：默认打开（`class="chat-panel open"`），`$('#chatPanel').toggleClass('open')` 开关
  - **SSE 流式**：`POST /api/v1/chat`（`tool_mode: 'agent'`），ReAct Agent 全工具，后端 yield `{type: "content"/"tool_call"/"tool_result"/"done"/"error"}`
  - **前端 SSE 解析**：`readChatSSE()` — 流式文本增量拼接到消息气泡，工具调用插入独立卡片（args → 🔧 / result → ✅），`done` 事件收尾
  - **模型加载**：`$(function() { loadChatModels(); })` — 页面加载时自动调 `/api/v1/ontology/llm-configs` 填充下拉
  - **UI**：消息气泡（用户蓝/助手绿）+ 工具调用卡片 + 打字指示器动画 + textarea Enter 发送
- **📋 执行动作 sheet 页（右侧边栏）** 🆕：
  - 工具栏按钮：橙色主题 `showExecutionLog()` → `sidebarMode = 'executionLog'`
  - `renderExecutionLog()`：调 `GET /api/v1/alpine/model-change-logs` 获取日志列表（卡片式，变更类型徽标）
  - 点击卡片展开明细：`GET /api/v1/alpine/model-change-details?search={log_id}&search_keys=log_id` → 四列表格（字段/旧值/新值/变更类型）
  - 刷新按钮 `🔄 刷新` → 重新调 `renderExecutionLog()`
  - CSS：复用 `chg-badge` / `chg-added` / `chg-modified` / `chg-removed` 品牌语义色徽标样式

### 文件上传 & 导入 (/upload)

- 支持 **多格式文件解析**：`.txt` / `.docx`（python-docx 提取段落+表格）/ `.doc`（antiword CLI 提取）/ `.pdf`（PyPDF2）
- **Agentic 本体构建四步管线**（位于 `business/upload/auto_import/`，由 `business/upload/__init__.py` 管理模块内部交互入口）：

```
Step 1: 本体要素识别与分类     step1_classify.py   → 1a LLM: 实体分类(智能文档结构化分析师) + 1b LLM: 关系提取(Relation Ontology)
                                                    → 代码去重: 实体按 name / 关系按三元组
Step 2: 图谱构建 + 边属性       step2_template.py   → LLM: 按核心流转链条(实体→场景→行为主体→质量→规则→行为→实体)拼接
                                                    → 代码: 异常无R_RAISES则自动补边 → 填边属性默认值
                                                    → 图查重: MATCH不带copy_version, 标记新增/修改
Step 3: 属性填写 + 业务模板     step3_attributes.py  → 3a LLM: 按ont_type注入字段模板→填写属性值(precondition/func用DSL, 一行)
                                                    → 3b LLM: 领域数据架构师→从实体抽象ontol_domain_model模板+字段→写入SQLite
Step 4: 最终审查 + 入库         step4_review.py     → LLM审查(遗漏/分类/关键属性/异常覆盖) → Snowflake ID → MERGE图 → 审计日志
```

- **核心流转链条**（Step 2 LLM 图谱构建用，每实体独立一套）：
  - `M_ENTITY` → R_CONTAINS → `M_SCENE` → R_GOVERNS → `M_ACTOR` → R_VERIFIED_BY → `M_QUALITY` → R_GOVERNS → `M_RULE` → R_TRIGGERS → `M_BEHAVIOR` → R_PRODUCES → `M_ENTITY` (闭环)
  - M_EXCEPTION 不参与主链，通过 R_RAISES 挂载到 M_RULE/M_BEHAVIOR/M_QUALITY 旁路，文档未提及不补
  - ⚠️ **每个 M_ENTITY 独立一套链**：同文档多个实体时，为每个实体分别建 Scene/Actor/Quality/Rule/Behavior，链内可扩展多个同类本体，但不跨实体共用
  - 📄 完整规范见 [docs/ontology-cascade-chain.md](docs/ontology-cascade-chain.md)
  - 📄 本体生成规范见 [docs/ontology-generation-spec.md](docs/ontology-generation-spec.md) — 逐环节提取，有就抽没有跳过
  - 📄 边校验建模见 [docs/edge-validation-modeling.md](docs/edge-validation-modeling.md) — 边=if条件，节点=数据
  - **action 标记**：每个实体/关系标注 `"new"`（新增，可直接入库）或 `"modified"`（修改已有，需走 `ontol_audit_log` 审批流程）
  - **增量补链**：图中已有节点/边原样保留，只补缺失环节。修改数据不入库，写入审核表待人工审批
  - **共享提示词架构**（`business/prompts/common/`）：全量 LLM 知识注入统一入口，Chat Agent 和 upload 管道共用。三步法：`ONTOLOGY_GENERATION_SPEC`(节点)→`ONTOLOGY_RELATION_SPEC`(边)→`ONTOLOGY_INTEGRATION_SPEC`(组装)。合体版：`ONTOLOGY_GENERATION_FULL`。DSL 语法：`ONTOLOGY_DSL_SPEC`。修改规范：`ONTOLOGY_MODIFY_SPEC`(最小修改原则)。

- **本体粒度原则**（Step 1a 强制）：拆出来的本体要足够细，每个 M_BEHAVIOR 的 precondition/func 必须能用一行 DSL 表达式写完。需要复杂逻辑→拆分本体
- **SSE 流式日志**：每条 LLM 推断推送前端，按步标注标题前缀：
  - Step 1: `"要素识别和分类: "` — 实体X → ont_type，理由
  - Step 2: `"自动补边: "` / `"边属性填充: "` / `"修改节点: "` / `"新增节点: "`
  - Step 3: `"属性填写: "` — 实体X 填写 N 个属性，🎯标注关键属性；`"业务模板: "`
  - Step 4: `"审查通过及入库: "` — 节点X已入库，审计ID=…
- **提示词函数**（`business/upload/prompts/`，按步骤拆分）：
  - `build_entity_classify_prompt()` — Step 1a: 智能文档结构化分析师，11 种 M_* 本体
  - `build_relation_extract_prompt()` — Step 1b: Relation Ontology，12 种 R_* 关系
  - `build_graph_construction_prompt()` — Step 2: 核心流转链条拼接
  - `build_fill_values_prompt(ont_type, fields)` — Step 3a: 属性值填写（只用 OntoL_languages_dsl）
  - `build_domain_template_prompt()` — Step 3b: 领域数据架构师，抽象业务模板+字段
  - `build_review_prompt(original_text, entities, relationships)` — Step 4: 最终审查
- **DSL 语言规范**（从 `business/ontoL_languages_dsl/dsl_prompt.py` 注入到 Step 3 提示词 + 上传页 AI 编辑对话框）：
  - `$n()` 节点管理器 / `$e()` 边管理器 / `$r()` 关系别名 / `$` 当前节点 / `$()` 全量节点入口
  - `.filter()` / `.not_()` / `.next_n()` / `.next_n(*)`不限类型 / `.next_r()` / `.prev_n()` / `.prev_n(*)`不限类型 / `.prev_r()` / `.attr()` / `.count()` / `.limit()` / `.order_by()` / `.sum()` / `.avg()` / `.max()` / `.min()` / `.distinct()` / `.collect()` / `.unwind()`
  - `.next_n()` 沿**出边**找下游节点；`.prev_n()` 沿**入边**找上游节点（反义）。边上下文里 `$.next_n()` 取边目标节点、`$.prev_n()` 取边源节点
  - `$n(#ID)` 返回单个对象；`$n(name)` 和 `$n([prop=v])` 返回数组
  - `precondition` / `func` **只能写一行简单表达式**，不能加 `.execute()`（推理机自动执行），不能写复杂逻辑（需拆本体）
  - 简单表达式: `$.attr(key) > N` / `hasProperty:key`（需要当前节点上下文）
  - 引号规范: DSL 不用引号，JSON 用双引号，选择器内数字自动识别
- **节点关键属性**：M_BEHAVIOR 必填 `precondition`（DSL前置条件）+ `cost`（资源消耗JSON数组）；M_ENTITY 自主扩展静态属性（功率/容量/规格等）
- **关系类型**：13 种 R_* 固定类型（12 种子类型 + R_ROOT）。所有边类型统一参与推理，不按前缀路由
- **Step 3 只增改不删**：已有图节点属性原样保留，LLM只补空字段或修正错误值
- **Step 3 业务模板生成**：LLM 从已填属性的实体中抽象 ontol_domain_model 模板+字段 → 调用 `business.domain_model` 通用服务写入 → `/domain-model` 页面可见
- **Step 4 审计日志**：逐节点/边调 `business/audit.submit_audit()`，llm_raw_output 存实际 Cypher，batch_id=copy_version 统一批次
- **API 端点**：`POST /api/v1/upload/parse`(Step1 分类 + Step3 属性填值，返回 `log_id`) | `/validate-entities`(Step3) | `/import-entities`(Step4，可传 `log_id` 逐条更新导入进度) | `/auto-import`(SSE全流程) | `/auto-import-batch`(Batch全流程)
- **上传日志 API**：`GET /api/v1/upload-logs`(列表) | `GET /api/v1/upload-logs/{log_id}`(详情) | `DELETE /api/v1/upload-logs/{log_id}`(软删除)
- **上传日志表** `ontol_upload_log`（ontol.db 业务表）：4 步监管（upload/parse/fill/import），每步 `step_*_status`(pending/running/ok/failed) + `step_*_duration_ms` + `step_*_msg`，`import_progress` JSON 逐条进度 `{stage, done, total}`，`parse_snapshot` 全量快照
- **日志写入钩子**：`/upload/parse` 入口自动创建监管日志 → 解析完成写 step_parse → 填值完成写 step_fill；`/upload/import-entities` 入口更新 step_import + 逐节点/边更新 import_progress
- **前端**：上传页工具栏 `📊 手动上传日志` 按钮 → 弹窗展示日志列表（4 步进度条+产出统计+每 2s 自动刷新），上传/全自动导入完成后自动弹出日志弹窗

#### LLM 自动操作安全边界（强制）

全自动导入中，LLM/模型自动新增/修改数据时必须遵守以下边界，**禁止触碰系统预设和本体模型**：

| 允许 LLM 操作 | 禁止 LLM 操作 |
|:---|:---|
| `ontol_domain_model` 业务实例模板 | `ontol_model` 本体模板表 |
| `ontol_domain_attr` 领域字段（`attr_is_system='0'`） | `ontol_model_attr` 本体字段（`attr_mapping='00'`） |
| | `attr_is_system='1'` 系统预设字段（任何表） |
| | `is_system='1'` 系统预设记录（任何表） |

**关键约束**：
1. **模型自动新增的数据都不是系统预设**：`insert_domain_model` 写入 `is_system='0'`；领域字段写入 `ontol_domain_attr` 专用表，`attr_is_system='0'`；`sync_domain_fields_from_extraction` 产出的字段均为 `is_system='0'`
2. 禁止通过 `attr_is_system='1'` 或 `is_system='1'` 标记任何自动生成的数据
3. 删除操作必须校验 `attr_is_system!='1'` / `is_system!='1'`，拒绝删除系统预设
4. 系统预设数据通过 `infrastructure/db/sqlite_db.seed_default_data()` 手动触发写入（业务表→ontol.db，系统表→ontol_sys.db）（INSERT OR IGNORE 幂等），不在启动时自动执行

### 数据质量首页 (/) 🆕

首页数据质量仪表板，综合评估系统数据健康度。纯原生 JS + FrappeCharts，无框架依赖。

**核心模块**：
- `business/quality/analyzer.py` — 五维度质量分析引擎（~400 行）
- `gateway/routes/quality_routes.py` — `GET /api/v1/quality/report` 返回结构化报告
- `webAPP/templates/pages/quality_dashboard.html` — 首页仪表板 UI（纯原生 JS）

**五大评估维度**：

| 维度 | 分析内容 | 数据源 |
|------|----------|--------|
| 完整性 | 模型属性覆盖率、必填字段默认值缺失 | ontol_model + ontol_model_attr |
| 一致性 | 外键孤儿引用（场景↔提示词，属性↔模型） | 多表 JOIN 检查 |
| 唯一性 | 重复名称/编码检测 | 各表 GROUP BY HAVING |
| 时效性 | 各表最近更新时间，超 30 天未更新比例 | 各表 update_time/cteate_time |
| 覆盖率 | 子系统数据填充度（模型/属性/场景/提示词/LLM/数据源） | 全表扫描计数 |

**仪表板 UI**：
- SVG 环形评分动画 + 五维度 KPI 卡片（点击跳转）
- FrappeCharts 图表：柱状图（维度评分）、饼图（模型类型分布）、折线图（变更趋势）
- 问题清单（error/warning/info 三级着色）
- 可折叠详情表格：模型属性概览、场景提示词覆盖、缺失属性模型、最近变更
- 🔄 刷新按钮 + 立即渲染（先占位再异步加载，避免白屏）

### 本体治理 (/governance) 🆕

本体发布中心：把本体模型、字段、业务语义、场景规则和编排配置当作可审计的语义资产，管理发布基线、质量门禁、受控规则、影响分析和推理证据。**不执行**用户提交的 Python/DSL/任意表达式，只跑白名单声明式检查。

- **页面**：`governance.html` + `governance.js`（拆分 JS，`/static/pages-js/governance.js`）
- **数据源**：`ontol_ontology_release`(68) / `ontol_governance_rule`(69) / `ontol_inference_run`(70) / `ontol_inference_proof`(71)，均为 append-only；快照与规则定义由数据库触发器禁止改删
- **API（15 端点，前缀 `/api/v1/governance`）**：`GET/POST /releases` · `GET /releases/{id}`（含冻结快照）· `POST /releases/{id}/approve|publish|deprecate` · `GET /impact` · `GET /quality-gate` · `GET/POST /rules` · `POST /rules/{id}/test|approve|publish` · `GET /inference-runs` · `GET /inference-runs/{id}/proof`
- **独立鉴权**：每个端点自行校验 Bearer JWT + 权限 `governance:view` / `governance:edit` / `governance:approve`（不依赖 AuthMiddleware）；审计主体固定取 JWT 用户 ID，**不接受**请求体提交的操作人
- **发布生命周期**：`DRAFT → APPROVED → PUBLISHED → DEPRECATED`，同一时刻仅一个 `PUBLISHED`；创建草稿即冻结规范化快照 + SHA-256，快照不可修改
- **质量门禁三合一**：① 快照元数据（模型/字段编码唯一、模型是否有字段）② 已发布声明式规则 ③ 全量原始图实例（本体映射 + 必填字段 + 图指纹）。图不可达 / 超校验上限 / 未知 `ont_type` 一律阻断；写入 `PUBLISHED` 前复扫图且指纹必须一致
- **受控规则**：白名单检查 `model_codes_unique` / `attribute_codes_unique` / `every_model_has_attributes`；定义与夹具总长 ≤30KB，测试回执与内容校验和 + 引擎版本绑定，未测试/失败/内容不匹配不能发布
- **推理证据链**：推理机 `/api/v1/reasoning/run`、`/walk-edge-chain` 每个 SSE 事件按运行内单调序号写 `ontol_inference_proof`，终态 `SUCCEEDED`/`FAILED`/`CANCELLED`；请求参数与证据递归脱敏，按 `sequence_no` 游标分页
- **影响分析**：基线为最新已发布快照，只扫描已注册引用键（`ontol_model_id`/`model_code`/`domain_model_id`/`field_id` 等）命中的语义映射、画布节点、节点配置；未覆盖范围在 `coverage.excluded` 明确声明，不得宣称"无影响"
- **权限**：**默认只授 SUPER_ADMIN**（菜单 id 45，`_ensure_sys_db()` 幂等写入），其他角色需显式授权；`SUPER_ADMIN` 因持有 `*` 可直接访问
- **规范文档**：[GOVERNANCE_PRODUCT_SPEC.md](business/governance/GOVERNANCE_PRODUCT_SPEC.md)

### LLM 配置 (/llm-config) 🆕

统一提供 LLM 模型接口，供 `/api_chat` 和 `/upload` 两个页面共用。

**架构**：
```
/llm-config (UI) → ontol_llm_config 表 → business/llm_manage/llm_service.py
                          │                        ↑
                          │   ① list_active_llm_configs() — 获取所有启用配置（页面下拉框）
                          │   ② get_llm(config_id)        — 获取 LangChain LLM 实例（业务模块调用）
                          │
              /api_chat ──────┼── /upload  （所有页面只传 config_id，Key/URL/Model 由 service 内部解析）
```

**核心模块**：
- `business/llm_manage/llm_service.py` — LLM 能力实现；对其他模块提供的能力由 `business/llm_manage/__init__.py` 管理，三个通用函数：
  - `list_active_llm_configs()` → 获取所有启用 LLM 配置列表（不含 Key 明文）
  - `get_llm(config_id, temperature=None, max_tokens=None, top_p=None, timeout=None)` → 获取 ChatOpenAI 实例，**参数传了就生效，不传走默认**
  - `invoke_llm(messages, config_id, system_prompt=None, temperature=None, ...)` → 一键 async 调用返回文本
- `business/llm_manage/llm_config_service.py` — LLM 配置 CRUD（Key AES 加解密）
- `capabilities/models/resolver.py` — [DEPRECATED] 已由 llm_service 替代，仅保留兼容旧引用

**调用方式（内部 Python 调用，不走 HTTP）**：
```python
from business.llm_manage import get_llm, invoke_llm

# 方式1：获取实例
llm = get_llm("xxx", temperature=0.3, max_tokens=4096)  # 参数传了就生效
llm = get_llm()                                           # 什么都不传走默认
response = await llm.ainvoke([HumanMessage(content="...")])

# 方式2：一键调用
text = await invoke_llm(
    [HumanMessage(content="翻译")],
    system_prompt="你是翻译专家",
    temperature=0.3,
)
```

**参数规范**：所有 LLM 参数（`temperature`/`max_tokens`/`top_p`/`timeout`）默认为 `None`，传了就覆盖默认值（temperature=0, max_tokens=8192）。

**已接入模块**：
- `gateway/routes/chat_routes.py` — /api_chat SSE 对话
- `capabilities/agents/api_chat_agent.py` — ReAct Agent 创建（/api_chat 默认路由）
- `business/upload/parser.py` `_run_parse_pipeline()` — Step1 AI 解析
- `business/upload/validation.py` `fill_entity_values()` — Step2 LLM 字段值补全
- `gateway/routes/page_routes.py` `_build_model_groups_from_db()` — 页面模型下拉框

**API**：
- `GET/POST/PUT/DELETE /api/v1/llm-type-configs` — LLM 类型配置（provider 协议）
- `GET/POST/PUT/DELETE /api/v1/llm-configs` — LLM 模型实例配置（url/key/model）

**⚠️ 命名注意事项**：`BaseRepository` 中的方法名 `list` 会覆盖 Python 内置 `list` 类型，导致 `list[str]` 类型标注报错 `TypeError: 'function' object is not subscriptable`。该类中已使用 `list_rows` 替代 `list`。新增方法时避免与内置函数重名。

### 数据管理 (/datamanage)
- 左侧标签切换：数据源 / 动态API / 内置接口 / 接口日志
- 卡片式列表（响应式 grid） + 新增卡片入口
- 点击卡片弹出居中编辑弹窗

#### 动态接口（dynamic-api）执行规范（强制）🆕

`db_dynamic_source` 配置里 `dynamic-api` 分支走 HTTP 驱动（`business/datamanage/dynamic_api_executor.py`），推理机查询时须遵守：

**body 格式（强制）**：`api_params` 若是 dict，**必须用 `json.dumps(api_params, ensure_ascii=False)` 序列化成合法 JSON 字符串**，禁止 `str(dict)`——Python repr 用单引号、不是合法 JSON，服务端按 `application/json` 解析失败返回 422。逻辑在 `graph_ops.py::_query_dynamic_source`。

**响应格式（强制）**：接口响应两种格式都支持，`_parse_json_rows()` 自动归一化为行列表（保持和其他接口数据格式一致）：
| 格式 | 示例 | 处理 |
|------|------|------|
| 裸数组 | `[{...},{...}]` | 直接返回 |
| 包裹格式 | `{"code":200,"data":[{...}]}` | 提取 `data` 字段 |

**参数占位符（强制）**：`_PARAM_RE` 支持**中英文参数名**（中文范围 `一-鿿`），`:商品名称` 等中文占位符从当前节点同名属性取值替换（取不到默认 `"undefined"`）。正则定义在 `graph_ops.py`，英文参数名（如 `:PJID`）兼容不变。

**宽容处理**：查询返回空（0 行）**不报错**，推理机写 `impact_oneself` 说明「未查询到数据」；只有 SQL/HTTP 报错才记 `impact_oneself`「SQL报错」并跳过裂变。原始数据（非副本）的节点/边不写 `copy_*` 字段。

### 图推理机 (/reasoning) 🆕

自研图推理引擎。三条模块职责边界（强制）：
- **大模型**：建关系 + PathFinder 过滤路径
- **推理机**：调用 DSL 翻译器拿结果 → 根据结果修改数据状态或跳过
- **DSL**：独立语言翻译器，跟推理机无耦合

**核心流程**：大模型选路径 → **以边（路径）为中心克隆**（逐边克隆源节点+目标节点+边）→ 推理 → SSE 推送 edge_card

**克隆逻辑**（step2_clone）：遍历路径中每条边 → 源节点不在副本空间则克隆 → 目标节点不在副本空间则克隆 → 克隆边。确保所有边和节点在副本空间就绪。

**两类合法性校验**：

| 校验对象 | 校验内容 | DSL 来源 | 校验失败后果 |
|---------|---------|---------|------------|
| **本体对象**（节点） | 本体对象是否合法 | 节点的 `precondition` | 不合法 → 阻断/停止(04) + 传导下游 |
| **关系**（边） | 关系是否成立 | 边的 `condition` | 未写/true → 成立；显式 false → 不成立，不产卡片 |

**边类型体系**：

Memgraph 边原生类型 `type(r)` 统一使用裸 `R_*` 格式（10 种标准关系）。

边属性：`precondition`（前置校验 DSL）、`execution`（执行动作 DSL）、`validationType`（Strong/Weak）、`ruleId`、`description` 等。


**⚠️ 原始数据禁止 copy_version（强制）**：原始图数据（非副本）的节点和边**绝对不能**带 `copy_version` 属性。`copy_version` 仅供推理机内部使用（Step 1 克隆时自动注入），写入原图的节点和边不能有这个属性。

**⚠️ 原始数据禁止 copy_state / copy_version（强制）** 🆕：`copy_state`（副本推理状态）和 `copy_version` 都是副本空间专用。原始图节点/边禁止写入这两个字段。仅“生成本体”的原始资产基线允许写 `source_id`：原始节点存 SQLite 本体资产 ID，原始边存稳定资产关系键；副本节点/边仍存原始图元素 `snowflake_id` 作为 `source_id`，并且必须带非空 `copy_version`。上传/导入管线（`import_service.py`）只写原始数据，禁止注入副本字段。历史教训：`import_service.py` 曾给 M_EXCEPTION 节点写 `copy_state="04"` 污染原始图，已删除——M_EXCEPTION 的阻断状态在克隆阶段 `_init_inference` 才设置

**原始图页面数据隔离（强制）** 🆕：`/ontology`、`/view-model` 两个页面**只负责原始数据，不负责副本数据**。所有图查询必须过滤 `copy_version IS NULL OR copy_version = ''`，禁止返回副本空间节点/边。

**副本页面数据隔离（强制）** 🆕：`/sandbox-wargame-copy-forward-chain` 页面**只负责副本数据**，所有查询操作走 `copy_version=copeModeId` 过滤，只返回该副本空间的节点和边。

| 页面 | 职责 | 查询过滤 |
|------|------|------|
| `/ontology` | 原始数据 | `base_only=true` |
| `/view-model` | 原始数据 | `base_only=true` |
| `/sandbox-wargame-copy-forward-chain` | 副本数据 | `copy_version={copeModeId}` |
| `/sandbox-wargame` | 两种模式 | 普通模式=`base_only`；副本模式=`copy_version` |

**GraphMemory 查询方法的 base_only/copy_version 过滤**：

| 方法 | 参数 | 空串行为 |
|------|------|----------|
| `list_nodes(base_only)` | `base_only=True` → `n.copy_version IS NULL OR n.copy_version = ''` | — |
| `search_nodes(base_only, copy_version)` | `base_only=True` → 同上；`copy_version="X"` → `n.copy_version = $cv` | 搜全量不过滤 |
| `list_all_edges(base_only)` | `base_only=True` → 两端节点均无 copy_version | — |
| `get_neighborhood(copy_version)` | `copy_version=""` → 邻居无 copy_version（默认过滤副本） | 默认过滤 |
| `get_downstream_neighborhood(copy_version)` | 同上 | 默认过滤 |

> 原始图页面**所有读写操作**（节点/边 CRUD、搜索、邻域展开）均走 `base_only=true` 或默认 `copy_version=""` 排除副本数据。副本数据由 `/sandbox-wargame-copy-forward-chain` 页面通过 `copy_version` 参数独立管理。

**副本节点/边追溯**：所有副本节点存 `source_id`（原始节点 `snowflake_id`），副本边存 `source_id`（原始边 `snowflake_id`）。所有定位通过图数据库查询 `MATCH (n) WHERE n.copy_version=$cv AND n.source_id=$sid`，不依赖内存映射表。

**推理状态字段** (`inference_state`)：每个副本节点有一个推理状态属性，9 种取值：`00`=待校验（`clone_node()` 创建时 + 每次推理前批量重置），`01`=推理中，`02`=合法通过（所有步骤通过），`04`=阻断/停止（precondition 失败 / 置信度不足 / Strong 强校验 / Step 0 不合法 / **M_EXCEPTION 导入默认此状态**），`05`=推理完成，`06`=待触发（M_EXCEPTION 被上游事件唤醒时置此状态），`07`=触发中，`08`=已触发。常量定义见 [business/dynamic_constant/status_const.py](business/dynamic_constant/status_const.py)。详细规范见 [REASONING_ENGINE_LOGIC.md](business/reasoning/REASONING_ENGINE_LOGIC.md)。

**不合法处理（两条独立规则，互不越界）**：

| 规则 | 场景 | 处理 |
|------|------|------|
| ① 当前对象校验后不合法 → 传导下游 | 本体对象/关系 precondition 不通过 | `_cascade_inference_state` 传导下游：普通节点→`04`，M_EXCEPTION→`06`。不做反向校验 |
| 进来就是不合法 → 直接跳过 | `inference_state == "09"` | Gate 0：`continue`，不产卡片（公理推理不合法） |

**校验结果处理**：

| 校验环节 | 后果 | 产卡片 |
|---------|------|:---:|
| 节点 precondition 不通过 | 级联阻断(04) + 跳过 execution | ✅ |
| 边 condition 不成立 | 不产卡片 | ❌ |
| Step 0 不合法 | **全停**，一个节点都不克隆 | ❌ |
| 09 公理不合法 | **Gate 0 跳过**，不处理 | ❌ |

完整规范见 [REASONING_ENGINE_LOGIC.md](business/reasoning/REASONING_ENGINE_LOGIC.md)。
**权限原则（推理机强制）**：
- **P1** 一切推理在副本空间，禁止触碰原始节点。step0_check 查原始时仅内存执行
- **P2** 图数据库即状态，不维护内存映射/缓存
- **P3** 节点只管自己，不预判下游状态。下游由自己的 precondition 独立判断
- **P4** 单向传导，不做反向追溯，不追加上游信息
- **P5** 宽容执行，属性缺失/DSL 失败不抛异常
- **P7** 内存优先，统一刷 DB — impact_oneself / impacted_by 必须先写内存（`_addImpact`），节点处理完后统一 `_flushImpactFields` 刷 DB。禁止分步直接 `update_node_props` 写 impact 字段

**M_EXCEPTION 异常节点**：导入时设 `04`（阻断/停止），推理初始化时保持 `04`，不参与推理。

**特殊本体类型执行逻辑** 🆕：
- **策略模式**：每种特殊本体类型对应一个 `SpecialOntoHandler`，推理机执行 `execution` 时先查 `SpecialOntoRegistry`，命中则走 `handler.execute()`，未命中走默认 DSL。
- **文件**：[special_onto_handler.py](business/reasoning/forward_reason/forward_target_chain_reason/special_onto_handler.py) — 基类 + `ExecuteResult` + `SpecialOntoRegistry` 类级单例 + 内置 `ExceptionHandler`。
- **接入点**：`step3_reason.py` 的 `_execWithRetry`（所有 DSL 执行的统一入口）顶部先查 registry。
- **内置处理器**：
  | 处理器 | ont_type | 行为 |
  |--------|----------|------|
  | DefaultHandler | `__default__` | 跑普通 DSL（跟没注册一样） |
  | ExceptionHandler | M_EXCEPTION | 导入默认阻断(04)，等上游事件触发后执行补偿逻辑 |
- **扩展方式**：继承 `SpecialOntoHandler` + 覆写 `execute()` + `SpecialOntoRegistry.register()`，不改推理机代码。
- **详细文档**：[SPECIAL_ONTO_LOGIC.md](business/reasoning/forward_reason/forward_target_chain_reason/SPECIAL_ONTO_LOGIC.md) — 推理机整体逻辑中文文档（12 章）。

```
engine.py (编排器 — 薄层调度，不管理任何内存映射)
    │
    ├─ Step 0 (step0_check.py)  种子本体对象合法性校验：先查副本种子 → 没有再查原始种子
    │     └─ 不合法 → return (Step 1-2 全跳过，一个节点都不克隆)
    │
    ├─ Step 1 (step1_clone.py)  克隆 · 建边 · 继承（三大模块）
    │     ├─ 副本种子节点已存在? → 跳过克隆，直接进 Step 2
    │     ├─ 不存在 ─→ ① 爬祖先链 + 下游链 (最多7层) → 批量 clone_node
    │     │          ② 副本空间建边 (clone_edge，写 source_id=原始边 snowflake_id)
    │     │          ③ 属性继承 (祖先为基底 → 逐层被子类覆盖)
    │     └─ 写入 ontol_cope_version_relation (init_note_id/name + target_note_id/name)
    │
    └─ Step 2 (step2_reason.py)  边中心 BFS 推理
          ├─ 推理初始化：非 M_EXCEPTION → 重置为 `00`；M_EXCEPTION → 保持 `04`
          ├─ BFS 分层调度（step2_reason 主函数）：
          │     ├─ 种子入队 → while queue: 当前层全部算完 → 目标入队 → 下一层
          │     ├─ 节点不做去重（同一节点可被多条路径计算）
          │     └─ 边做去重（visited_edges set，同一条边只算一次）
          ├─ Gate 0: 公理不合法检查（`09`→continue，不产卡片）
          ├─ Gate 1: 置信度计算（节点 confidence × 链置信度）
          ├─ recurse 裂变遍历（chain_step2_reason 内联）：
          │     ① precondition → 不通过/DSL报错 → 级联阻断(04)+跳过execution
          │     ② db_dynamic_source 裂变 → SQL报错/空数据 → 宽容不裂变（impact_oneself 说明）
          │     ③ execution（仅 precondition 通过时执行）
          │     ④ 递归下游：建副本边 → 递归目标节点（重新走①~③）
          └─ 🎯 每跳产 edge_card：{source, relation, target}
               │
          SSE 推送实时日志 ──► webAPP/templates/pages/reasoning_ui.html
```

**推理边卡片格式** 🆕：`edge_card` 返回 `{source, relation, target, status, blocked_by}` 三段式结构。`status`: `"02"`=通过 / `"04"`=阻断（同 copy_data_status_const）。完整格式见 [REASON_CARD_INFO.md](REASON_CARD_INFO.md)。前端共享渲染引擎 `ReasonerCards` 位于 `webAPP/tool/reasonerCards.js`，chat 页和沙盘页统一引用。

**copy_version 强制校验**：引擎入口 (`engine.py`) 和公共 API (`__init__.py`) 均对空 `copy_version` 执行 `raise ValueError` 硬拒绝。

**一切数据以图数据库为准**，不维护内存映射。Step 2 一边推理一边动态克隆。

**完整逻辑文档**：[business/reasoning/REASONING_ENGINE_LOGIC.md](business/reasoning/REASONING_ENGINE_LOGIC.md)。

**架构分层**：

| 层 | 模块 | 职责 |
|----|------|------|
| Gateway | `reasoning_routes.py` | 接收 HTTP 请求，参数校验，SSE 推流 |
| UI | `webAPP/templates/pages/reasoning_ui.html` | 选起点节点、配规则、看实时执行日志 |
| 业务 | `business/reasoning/` | 三步流水线：校验→克隆/建边/继承→推理 |
| 转换 | `business/ontoL_languages_dsl/` | 9 种语言统一入口 (lang_classifier) + Python 侧执行 |
| 基础设施 | `infrastructure/db/neo4j.py` | Memgraph 驱动，Bolt 协议连接池 |
| 图操作 | `graph_ops.py` | 原子 DB 操作：查/克隆/建边/属性合并/遍历/副本空间查询 |

**推理机控制台页面** (`webAPP/templates/pages/reasoning_ui.html`)：
- 起点节点选择器（按 code/name/ont_type 搜索）
- 规则配置面板（勾选启用的规则、设置推理深度、置信度阈值）
- SSE 实时日志流（节点遍历路径、规则命中/未命中、写回结果）
- 推理结果展示（受影响的节点/边列表）

**转换层** (`business/ontoL_languages_dsl/other_languages/`)：将 7 种符号语言规则统一转为 Cypher。统一入口 `lang_classifier.py` 自动识别语言并路由。

| # | 语言 | 前缀 | 转换器 |
|---|------|------|--------|
| 1 | RDFS | `rdfs:` | `other_languages/rdfs_converter.py` |
| 2 | OWL2 DL | `owl2:` | `other_languages/owl2_converter.py` |
| 3 | SWRL | `swrl:` | `other_languages/swrl_converter.py` |
| 4 | SHACL | `sh:` | `other_languages/shacl_converter.py` |
| 5 | 规则设定 | `rule:` | `other_languages/rule_converter.py` |
| 6 | 动态函数 | `func:` | `other_languages/func_converter.py` |
| 7 | Cypher 原生 | `cypher:` | `lang_classifier.py` → `graph_ops.run_cypher()` |
| 语法校验 | — | `syntax_validator.py` — 纯静态正则校验，调用 `POST /api/v1/reasoning/dsl-validate` |
| 8 | DSL 链式 | `$n/$e/$r/$` | `execute.py` (Python 侧取值比较，不走 Cypher) |
| 9 | 简单表达式 | 不含 `$` | `simple_expr.py` (直接从节点属性 JSON 取值比较) |

**推理机符号语言计算规范**（强制）：

Step 2（推理）校验每个副本节点/边时，按需执行 DSL 表达式：

1. **precondition DSL 执行**：`precondition` 属性 → 路由到对应执行器 → 结果写入 `precondition_val` + `precondition_msg`（合法性校验结果）
2. **func DSL 执行**：`func` 属性 → 路由到对应执行器 → 结果写入 `execution_val` + `execution_msg`（行为执行结果，不参与合法性判断）
3. **节点已预置字段**：`precondition` / `precondition_val` / `precondition_msg` / `execution` / `execution_val` / `execution_msg` / `impacted_by`。**边已预置字段**：`condition` / `condition_val` / `condition_msg` / `execution` / `execution_val` / `execution_msg` / `impacted_by`

所有执行结果写入副本节点/边，不修改原始节点/边。

### DSL 执行结果三字段规范（强制）🆕

**所有 DSL 表达式执行后，必须写回三个字段。`xxx` 存函数体、`xxx_val` 存程序返回值、`xxx_msg` 存中文返回值。**

| 属性 | 含义 | 来源 | 示例 |
|------|------|------|------|
| `xxx` | 函数 | 用户/LLM 定义 | `num > 1` |
| `xxx_msg` | 中文返回值 | DSL 执行器 `.msg` | `num不大于1，校验不通过` |
| `xxx_val` | 程序运算值 | DSL 执行器 `.val` | `false` |

**适用属性**：

| 作用域 | 函数 | 中文返回值 | 程序运算值 |
|--------|------|------------|------------|
| 节点 | `precondition` | `precondition_msg` | `precondition_val` |
| 节点 | `execution` | `execution_msg` | `execution_val` |
| 边 | `condition` | `condition_msg` | `condition_val` |
| 边 | `execution` | `execution_msg` | `execution_val` |

**DSL 消息规范**：`xxx_msg` 只写中文描述（如"num不大于1，校验不通过"），禁止重复函数体（函数已在 `xxx` 属性中）。

**写入纪律**：
- 推理引擎 `step3_reason.py` 必须用 `_fmtVal()` 格式化 `xxx_val`（不吞 `False`），禁止 `str(x or "")` 写法

### DSL 类型强制规范（强制）🆕

**图节点/边的属性值全部以字符串存储在 Memgraph 中，但比较运算需要数值类型。所有属性读取必须自动将纯数字字符串转为 int/float。**

| 转换层 | 位置 | 函数 | 说明 |
|--------|------|------|------|
| 图操作层 | `graph_ops.py` | `_auto_props()` | **所有**返回 props 的函数出口统一转换，包括 `get_node`/`search_nodes`/`get_relationships`/`get_outgoing_inference_edges`/`get_clone_*` 等 |
| 简单表达式 | `simple_expr.py` | `evaluate()` | `key > N` 比较时用 `float(a)` 转换 |
| DSL 链式 | `execute.py` | `_auto_number()` | `.attr("key")` 取属性值后转换；`_compare()` 比较前尝试 `float()` 转换 |
| 过滤 | `execute.py` | `_safe_num_cmp()` | `.filter("[prop>N]")` 比较时 `float()` 转换 |

**转换规则**：
```python
"740"     → 740      (int)
"3.14"    → 3.14     (float)
"-500"    → -500     (int)
"-3.5"    → -3.5     (float)
"1e-3"    → 0.001    (float, 科学计数法)
"20#"     → "20#"    (str, 含非数字字符)
"abc"     → "abc"    (str, 非数字)
```

**为什么需要三层都转换**：每一层都有独立调用路径。
- `graph_ops._auto_props()` → 图查询结果直接返回给推理机 Step 2，推理机用 `copy_props.get("weight")` 拿值
- `execute._auto_number()` → DSL 表达式 `$n("#690").attr("weight")` 取属性值
- `execute._compare()` / `simple_expr.evaluate()` → 安全兜底，避免上游转换失败导致 `"740" > 700` 抛 TypeError 被静默吞为 False

**自查清单**（新增图操作函数时）：
1. 函数返回的 props dict 是否经过 `_auto_props()`？
2. 新增的比较运算是否支持 `float()` 兜底？

**⚠️ 状态编码比较陷阱（强制）**：状态编码（`copy_state` / `copy_data_status` / `inference_state` 等，值如 `"04"` / `"02"`）语义上是**编码而非数值**，但同样是纯数字字符串，会被 `_auto_props()` 转成 int（`"04"` → `4`）。**跟字符串常量比较时必须 `str().zfill(2)` 补前导零**，否则 `str(4) == "4"`（丢前导零）导致 `"4" != "04"` 恒为 False。历史教训：`step3_reason.py` 的 Gate 0 判断 `copy_state == INFERENCE_STATE_BLOCKED` 曾因类型不匹配失效，导致被级联阻断的节点被误推演为「通过」。正确写法：`str(props.get("copy_state")).zfill(2) == INFERENCE_STATE_BLOCKED`。

### DSL 设计原理

**DSL 学习 jQuery 的链式语法原理——每个方法返回对象本身（`this`），链无限延续。**

```javascript
// JQ 原理：每次都返回 this，所以链不断
$(".foo").filter("[x=1]").first().attr("name").set("y", 2)
```

> **以 JQ 链式原理为主**：JQ 使用 Sizzle + CSS 选择器管理 DOM；ontoL DSL 使用 JQ 的链式语法 + Cypher 语法选择 JSON 对象（图节点/边）进行管理，并扩展了图数据专用方法（`next_n`、`filter`、`attr`、`set` 等）。设计/解析/方法语义一律以 JQ 源码原理为基准。

### DSL 三对象体系（强制）🆕

| 对象 | 来源 | 用途 | 示例 |
|------|------|------|------|
| `reasonObj` | 推理机传入 | 当前节点/边 JSON 操作 | `reasonObj.attr("num").next_n("R_xxx")` |
| `$currentObj` | 链当前值（隐式） | 每步产出自动成为下一步输入 | 无需显式引用 |
| `$` | 副本全局入口 | `$.filter()` 全局搜索副本空间 | `$.filter("[name='飞机1']")` |

**规则**：
- **`$` 只用于全局搜索**：`$.filter("[cond]")` 是 `$` 的唯一入口，永远全局搜索副本空间节点，不判断当前上下文
- **`reasonObj` 用于当前对象**：`reasonObj.attr()` / `reasonObj.has()` / `reasonObj.next_n()` 等操作推理机传入的当前 JSON
- **`$currentObj` 隐式**：链上每步结果自动传递，不显式写出
- **兼容**：`$.attr("key")` / `$.next_n()` 旧写法仍映射到 `reasonObj`，但 `$.filter()` 始终全局搜索
- **选择器值必须引号**：`$.filter("[name='飞机1']")` 正确，`$.filter("[name=飞机1]")` 报错（JQ 规则）

### $ 链式语法规范（强制）🆕

**所有 precondition / func / 边校验 DSL 必须使用链式语法。** 新增方法 `set` / 算术运算 / 全局 `filter` 见下。

| 语法 | 说明 | 示例 |
|------|------|------|
| `$.filter("[cond]")` | **全局搜索**副本节点 | `$.filter("[name='飞机1']")` |
| `$.attr("key").contains("v1,v2,...")` | 属性值包含任一关键词（逗号分隔 OR） | `$.attr("medium_name").contains("氯,盐水,海水")` |
| `$.attr("key") > N` | 属性值大于 N | `$.attr("OP_TEMP_MAX") > 60` |
| `$.attr("key") < N` / `>= N` / `<= N` / `= val` / `!= val` | 数值比较 | `$.attr("cost") != 0` |
| `$.has("key")` | 属性是否存在 | `$.has("email")` |
| `$.set("key", val)` | 写属性到 DB，返回当前对象 | `$.filter("[name='飞机1']").limit(1).set("num", 5)` |
| `- N` / `+ N` / `* N` / `/ N` | 链尾算术（N=数字或`$`表达式，递归求值） | `$.attr("num") - 1` |

**AND / OR 组合**（空格包围，AND 优先级高于 OR）：
```
$.attr("medium_name").contains("氯,Cl⁻,盐水,海水") AND $.attr("OP_TEMP_MAX") > 60
```

**分隔符规范**：只认纯大写 ` AND ` / ` OR ` 和纯小写 ` and ` / ` or `，混合大小写不识别。

**链上阻断**：任何一步返回 `False` → 函数阻断，后续方法全跳过。

**执行管道**：
```
logic_expr.evaluate()     ← 第一步：拆词 + 协调
  normalize() → 按 AND/OR 递归拆分
  _dispatchAtom() → classify → 路由
    "simple"       → simple_expr.evaluate()
    "dsl_chained"  → _evalCurrentNodeSync()
  OR 短路真 / AND 短路假 → True/False
```

### 图导入状态常量（强制）🆕

全自动导入管线中，实体经 Memgraph 查重后标记 `_graph_status`：

| 常量 | 值 | 含义 |
|------|------|------|
| `GRAPH_STATUS_NEW` | `"new"` | 图中无 → 新增 |
| `GRAPH_STATUS_EXISTING` | `"existing"` | 图中有且 ont_type 一致 → 修改 |
| `GRAPH_STATUS_CONFLICT` | `"conflict"` | 图中有但 ont_type 不一致 → 写 audit_log 阻断 |

定义于 `business/dynamic_constant/graph_status_const.py`，全系统统一引用，**禁止在业务代码中硬编码 `"new"` `"existing"` `"conflict"` 字符串**。

### 推理机代理

Chat Agent 通过内部 Python 函数调用 `business/chat/chat_service.run_chat_reasoning()` → `business/reasoning/run_reasoning()` 执行图推理，不再依赖外部 KG 服务器。

- `POST /api/v1/infer-on-nodes` → 内部推理引擎 `/infer-on-nodes-id-fc`，NDJSON 响应自动解析为结构化 messages
- **副本节点追溯**：副本节点通过 `source_id`（原始节点 snowflake_id）+ `copy_version` 属性双重定位，全局唯一。查询：`MATCH (n) WHERE n.copy_version=$cv AND toString(n.source_id)=toString($sid)`
- **图节点/边 ID 体系**：Memgraph 中所有节点和边统一使用 `snowflake_id`（Snowflake int64，全局唯一）作为业务 ID。副本节点/边通过 `source_id` 追溯原始数据。导入时每条节点和边自动分配 `snowflake_id`。全链路查询走 `WHERE n.snowflake_id = $sf`，不再依赖原生 `id(n)`/`id(r)`
- **推理机→Agent 语义输出契约**：推理机执行结果通过五个字段传递给 Chat Agent——`description`（节点/边说明描述）、`impact_oneself`（自身行为：自检/执行日志）、`impacted_by`（受到上游影响：命中规则/执行结果/下游不合法传导影响）、`precondition_msg`（本体对象/关系的合法性校验结果）、`execution_msg`（func 执行函数的返回信息）。Agent 的 SYSTEM_PROMPT 强制要求 LLM 查询这些字段、直接引用原文、据此合成最终结论

#### Chat Agent 副本优先规则（强制）

Chat Agent 的工具操作图数据库时必须遵守副本优先原则：

| 工具 | 副本优先规则 |
|------|------------|
| `search_knowledge_graph` | 🆕 底层改为调用 `infrastructure.db.ontol_db.queryByName()`，同时搜 name/synonym/queryVariant |
| `fuzzy_search_graph` | 🆕 同 `search_knowledge_graph`，额外返回匹配节点间的关联边 |
| `traverse_graph` | 同上 |
| `modify_copy_node` | **只改副本**，禁止改原图。副本无数据 → 自动先调 `run_chat_reasoning()` 推理生成副本链 → 再修改。推理后仍找不到该节点 → 提示切换副本 |
| `execute_cypher` | System Prompt 指令 LLM 只能对副本空间执行 SET/MERGE，禁止直接写原始节点 |

**推理机两个接口语义**：
- **推理（首次）**：副本无数据时，`call_reasoner` → `run_chat_reasoning()` → `run_reasoning()` → Step 0/1/2 全流程
- **重推理（再次）**：副本已有数据时，`call_reasoner` → 跳过 Step 0/1，仅执行 Step 2（推理）。用户修改副本节点属性后调重推理

### 推演副本管理 🆕
- **配置表**: `ontol_cope_config` — 副本主键 id + 副本名称 name + 状态 cope_version_status(00待处理/01推理中/03已删除/05推理完成，统一 9 种状态编码见 status_const.py) + 推演模式 cope_mode(`00`=最短 `01`=最优(权重) `02`=全链路 `03`=最小代价 `04`=最大价值，默认 `02`) + 推理最高深度 max_depth(INT，1~20，默认10) + 置信度 confidence(0~1.00，默认0) + 描述 description（删除为物理删除，同时清理关联表+图节点）
- **节点关系表**: `ontol_cope_version_relation` — ontol_cope_config_id + 初始节点 init_note_id（多个逗号分隔）+ 初始节点名称 init_note_name（多个逗号分隔）+ 目标节点 target_note_id（长文本）+ 目标节点名称 target_note_name（长文本）
- **对话绑定表**: `ontol_chat_cope_version_relation` — id + chat_id + cope_version_id（对话↔副本多对一绑定）
- **配置 CRUD API**: `GET/POST/PUT/DELETE /api/v1/cope-versions` + `GET /api/v1/cope-versions/{id}`（单条） + `GET /api/v1/cope-versions/{id}/graph`（副本图数据） + `POST /api/v1/cope-versions/{id}/align`（🆕 推演对齐） + `DELETE /api/v1/cope-versions/{id}/nodes`（单独清理副本节点，兼容保留）
- [FIX] `DELETE /cope-versions/{cope_id}` 删除副本时同步物理删除 Memgraph 中所有 `copy_version={cope_id}` 的节点和边
- **节点关系 API**: `GET /api/v1/cope-versions/{id}/relation`（查初始节点） + `PUT /api/v1/cope-versions/{id}/relation`（设初始节点，前端编辑用 upsert）
- **对话-副本绑定 API**: `POST /api/v1/chat-cope-versions/bind`（先删旧再绑新） + `GET /api/v1/chat-cope-versions/{chat_id}` + `DELETE /api/v1/chat-cope-versions/{id}`
- **推理机写回**: 引擎接任务时调 `replace_cope_relation` — 物理 DELETE + 重新 INSERT（非追加），无副本 ID 拒绝执行
- **边规则阻断**: 边 condition 不成立（显式 false）→ 不产卡片，不阻断下游
- **推理机职责**: 只负责调用 DSL 并拿结果，不编译、不转换、不类型校验
- **业务模块**: `business/sandbox_wargame/` — 纯编排，调 `infrastructure/db/wargame_repo.py` 执行 SQL
- **图数据查询逻辑**: status=00 → 查无 copy_version 属性的原始节点；status≠00 → 查 copy_version={id} 的副本节点
- **沙盘推演副本模式**: `?id={cope_id}` 进入推演模式，工具栏显示推演名称+初始节点，置信度输入框同步副本 confidence 值
- **推理结果展示**: NDJSON → 拆分为 messages 数组 → 按 `═══ Step` 分组 → 再按 `【第N步】` 拆卡片，工具栏下方横向排列
- **推演对齐** 🆕: 副本模式下工具栏第二行「📐 推演对齐」按钮 → `POST /cope-versions/{cope_id}/align` → `business/sandbox_wargame/wargame_service.py` cope_align() → 双向同步：副本节点有 source_id → 双向同步属性（cope↔orig）；无 source_id → 原始图创建节点/边并回写 source_id。写入原始图时强制移除 `copy_version`
- **重置按钮**: 推演模式下显「🔄 重置」，根据 source_id 查原节点属性覆盖副本节点
- **节点隔离**: 推演模式下创建的节点/关系自动注入 `copy_version={id}` 属性
- **AI 对话绑定**: 新建对话时可选推演副本，未选则自动创建 + 写入关联表

**三种推演模式** 🆕：

| cope_mode | 模式 | 寻路方法 | 输入 | 流程 |
|-----------|------|----------|------|------|
| `00` | 最短路径 | `PathFinder.shortestPath(start, end)` | 初始节点 + 目标节点 | Memgraph BFS 最短路径 → 公理校验 → 克隆 → 链推理 |
| `01` | 最优模式 | `PathFinder.weightedPath(start, end)` | 初始节点 + 目标节点 | 枚举路径按边 `weight_value` 求和排序 → 选最优 → 克隆 → 链推理 |
| `02` | 全链路模式 | `PathFinder.fullChainPath(start, edgeType)` | 初始节点 + 初始边类型 | ① 初始边类型一跳找下游 → ② BFS 层级展开所有出边（不限类型）→ ③ 收集全部节点+边 → 不推理，仅收集边链返回 |
| `03` | 最小代价 | `PathFinder.minCostPath(start, end, lambda)` | 初始节点 + 目标节点 + 边属性名 | 枚举路径按自定义 Lambda（如 `cost` 属性）求和 → 分数越低越好（成本、风险、距离） |
| `04` | 最大价值 | `PathFinder.maxValuePath(start, end, lambda)` | 初始节点 + 目标节点 + 边属性名 | 枚举路径按自定义 Lambda（如 `priority` 属性）求和 → 分数越高越好（价值、可靠性、重要性） |

- **全链路 BFS** (`fullChainPath`)：队列结构对齐 `step2_reason`（`queue → level → enqueued → queue`），最多 `_MAX_SEARCH_DEPTH`（20）层，上限 500 节点
- **雪花 ID 全链路 `str`** 🆕：所有 PathFinder 方法的 `snowflake_id` 参数统一为 `str` 类型（不兼容 `int`）。前端 `parseInt` 会丢失 >2^53 精度，全链路已改为 `String()` 传参
- **权重字段** 🆕：`weight_value`（边权重值）定义在 `ontol_domain_attr` 表（关联 `DM_R_ROOT`），数据类型 `DOUBLE`。最优模式（01）按此字段求和排序选最优路径
- **自定义 Lambda 打分** 🆕：`minCostPath` / `maxValuePath` 接收 `Callable[[dict], float]` 参数，从每条边的属性 dict 中提取分值。默认属性名：`cost`（最小代价）、`priority`（最大价值）
- **副本节点独立 ID** 🆕：`clone_node()` 克隆时通过 `SnowflakeGenerator(worker_id=1, datacenter_id=1).next_id()` 分配独立 snowflake_id，副本节点不再与原始节点同 ID。`source_id` 存原始节点 snowflake_id 用于追溯
- **副本边独立 ID** 🆕：`clone_edge()` 同样强制分配独立 snowflake_id（不复用原始边 ID），原始边 snowflake_id 只进 `source_id` 追溯。克隆属性完全复制，仅 snowflake_id 转换 + copy_version/source_id/copy_state 注入。节点与边的克隆逻辑完全一致（先克隆节点 → 再绑定边）
- **副本页面 CRUD 隔离** 🆕：副本页（`/sandbox-wargame-copy-forward-chain`、`/sandbox-wargame-situation-copy-forward-chain`）**只操作副本数据**，增删改查均通过唯一 snowflake_id 命中副本元素，禁止触碰原始数据。卡片点击/编辑查询走 `GET /ontology/edges/{id}?copy_version={copeModeId}` / `GET /ontology/nodes/{id}?copy_version={copeModeId}`
- **副本图 API 字段命名规范（强制）** 🆕：普通副本页（`/cope-versions/{id}/graph`）和态势副本页（`/situation-cope-versions/{id}/graph`）返回的图数据**字段名必须完全一致**，前端 `_buildEdgeList`/`_buildNodeMap` 统一读取。节点：`id`/`labels`/`properties`；边：`edge_id`/`source_id`/`target_id`/`type`/`properties`。**禁止**边返回 `id` 字段（前端只认 `edge_id`，返回 `id` 会导致 `eid="undefined"` → ReactFlow 边 ID 撞一起 → 画布渲染串位）。历史教训：态势副本 API 曾返回 `id` 而非 `edge_id`，导致边渲染错乱
- **副本污染防护** 🆕：`clear_cope_nodes` 按 `MATCH n.copy_version=$cv DETACH DELETE` 删除。因 `clone_node` 已分配独立 ID，不存在原始节点被误删风险
- **副本多实例复制** 🆕：节点 `db_dynamic_source` 可内嵌 `multi_instance` 配置（`{"multi":"true","follow":"true"}`）。`multi:true` → 查询返回 N 行 → 克隆 N 个副本实例（一行一个，各自独立 snowflake_id，source_id 同指向原始节点）；`follow:true` → 下游节点同比例复制（复制上游实例数，级联传播）；边一一对应（src[i]→tgt[i]）。缺省 `multi:false` 取第一行克隆 1 个副本（跟原来一样）。核心函数：`parse_multi_instance`（解析配置）/ `clone_node_multi`（查询按行数克隆）/ `clone_node_replicate`（复制份数）/ `get_clones_by_source_id`（多实例追溯）
- **前端副本数据无缓存** 🆕：去掉全局变量 `copeModeData`，改为 `_hasCopyNodes`（仅标记副本是否有已克隆节点）。所有读取副本配置的地方统一用 `fetchCopeMeta(copeId)` 实时从 DB 查询

### 字段数据类型编码规范（强制）

`ontol_model_attr` 和 `ontol_domain_attr` 的 `attr_data_type` 列统一使用 6 种数字编码。详细规范见 [docs/field-data-type-standard.md](docs/field-data-type-standard.md)。

| 编码 | 类型 | 说明 |
|------|------|------|
| `00` | TEXT | 文本/字符串 |
| `01` | INT | 整数 |
| `02` | FLOAT | 浮点数 |
| `03` | DATE | 日期 |
| `04` | DATETIME | 日期时间 |
| `05` | JSON | JSON 对象/数组 |

- **后端常量入口**：[business/dynamic_constant/data_type_const.py](business/dynamic_constant/data_type_const.py) — 全系统唯一数据源，`DATA_TYPE_DEFAULT = "00"`；[business/dynamic_constant/status_const.py](business/dynamic_constant/status_const.py) — 统一 9 种状态编码（`00`待处理/`01`推理中/`02`已推理/`03`已删除/`04`阻断/`05`推理完成/`06`待触发/`07`触发中/`08`已触发），cope_version_status 和 inference_state 共用；[business/dynamic_constant/audit_status_const.py](business/dynamic_constant/audit_status_const.py) — 审核状态编码（`00`待审核/`01`已通过/`02`已驳回/`03`已撤回/`04`已取消）；[business/dynamic_constant/audit_subject_const.py](business/dynamic_constant/audit_subject_const.py) — 审核主体编码（`00`人工/`01`自动/`02`人机协同/`03`众包/`04`专家）
- **前端常量入口**：`base.html` → `window._ontol.loadAllConstants()` → `GET /api/v1/data-type-constants` → `dataTypeLabels` + `statusLabels` + `auditStatusLabels` + `auditSubjectLabels`
- **禁止**前端页面硬编码 `DATA_TYPE_LABEL` / `STATUS_MAP` 映射；禁止后端各模块各自定义类型/状态常量；禁止推理机代码中硬编码 `"00"`~`"05"` 状态值

### 边关系类型体系（强制）

系统中 Memgraph 图边的 `type` 字段只能是以下 12 种，**全系统唯一，不可新增**。由 `ontol_model` 中 `ontol_type='02'` 的关系子树定义，全部继承自 R_ROOT（基本关系-边基底，含 17 个标准边属性）。

```
R_ROOT                         → 基本关系-边（基底，拥有 17 个标准边属性）
├─ R_CONTAINS       (BS1)     → 包含/归属          — A 包含 B，B 是 A 的一部分
├─ R_TRIGGERS       (BS2)     → 触发/流转          — A 触发 B，事件驱动因果
├─ R_GOVERNS        (BS3)     → 约束/管辖          — A 约束 B，规则/策略管辖
├─ R_RAISES         (BS4)     → 引发/抛出          — A 引发 B，异常/告警抛出
├─ R_INSTANTIATES   (BS5)     → 实例化/套用        — A 实例化 B，模板/类→具体对象
├─ R_SUBCLASS_OF    (BS6)     → 父子/继承          — 子→父，继承父类属性，同名覆盖
├─ R_SUPERCLASS_OF  (BS7)     → 超类/派生          — 父→子，超类指向子类，R_SUBCLASS_OF 逆关系
├─ R_CALLS           (TC1)    → 调用               — A 调用 B，函数/接口调用
├─ R_DEPENDS_ON      (TC2)    → 依赖               — A 依赖 B，存在性/数据依赖
├─ R_GENERATES       (AI1)    → 生成               — A 生成 B，产生新实体
├─ R_PRODUCES        (AI2)    → 产生               — A 产生 B，产出结果/副产品
└─ R_VERIFIED_BY     (AI3)    → 验证/差距分析       — A 被 B 验证，校验/审核/对比
```

**三大分组**：

| 分组 | 缩写 | 类型 | 语义 | 典型场景 |
|------|------|------|------|----------|
| 基础结构 | **BS** | R_CONTAINS, R_TRIGGERS, R_GOVERNS, R_RAISES, R_INSTANTIATES, R_SUBCLASS_OF, R_SUPERCLASS_OF | 概念/流程级别的静态结构关系 | 组成结构、事件驱动、规则约束、异常抛出、模板套用、父子继承、超类派生 |
| 技术耦合 | **TC** | R_CALLS, R_DEPENDS_ON | 系统/组件级别的运行时依赖关系 | 函数调用、资源依赖 |
| 动作影响 | **AI** | R_GENERATES, R_PRODUCES, R_VERIFIED_BY | 动作执行后产生的结果/验证关系 | 生成实体、产出结果、验证校验 |

**LLM 生成关系时按本体拆解级联顺序选型**（`实体 → 场景 → 行为对象 → 数据质量 → 规则 → 行为 → 实体`，异常贯穿全程）：

> **每实体独立一套（强制）**：每个 M_ENTITY 独立拥有自己的完整级联链——M_SCENE/M_ACTOR/M_QUALITY/M_RULE/M_BEHAVIOR 都是该实体专属的，不同实体之间不共用任何一个环节。LLM 每识别到一个独立实体，就为它建一套独立的链。

| 起点 → 终点 | 使用关系 | 含义 |
|------------|----------|------|
| 实体 → 场景 | `R_CONTAINS` | 实体存在于场景中 |
| 场景 → 行为对象 | `R_CONTAINS` | 场景包含行为参与者 |
| 行为对象 → 数据质量 | `R_VERIFIED_BY` | 行为对象由质量指标验证 |
| 数据质量 → 规则 | `R_GOVERNS` | 规则约束数据质量标准 |
| 规则 → 行为 | `R_GOVERNS` | 规则管辖行为 |
| 行为 → 实体 | `R_PRODUCES` / `R_GENERATES` | 行为产出/生成实体结果 |
| 行为 → 行为 | `R_TRIGGERS` | 前一行为触发后一行为（流程流转） |
| 异常 → 任意 | `R_RAISES` | 异常由任意环节引发 |
| 任意 → 异常 | `R_RAISES` | 任意环节抛出异常 |
| 实体 → 实体 | `R_CONTAINS` | 实体包含子实体（组成关系） |
| 实体 → 实体 | `R_INSTANTIATES` | 实体是另一实体的实例化（模板→具体） |
| 实体/行为 → 外部 | `R_CALLS` | 调用外部接口/函数 |
| 实体/行为 → 外部 | `R_DEPENDS_ON` | 依赖外部资源/数据 |
| 任意 → 任意 | `R_VERIFIED_BY` | 验证/审核/差距分析 |

**注**：全自动导入 Step 4 中 LLM 产出的关系 `type` 值直接作为 Memgraph 原生边类型，不再用 `RELATES` 包裹。


| 格式 | 说明 |
|------|------|
| `R_*`（裸值）| 所有边统一使用裸 R_* 格式，推理机不区分 |
| 7 种符号语言前缀 | DSL 语法前缀（rdfs/owl2/swrl/sh/rule/func/cypher），推理机不按此前缀路由 |

> **所有边均参与推理**。前缀仅作人工标注参考，不影响引擎行为。

### 本体前缀规范

所有本体语义体系中的编码前缀（共 9 种），用于区分不同作用域的属性和关系类型。

| 序号 | 作用域 | 名称 | 编码前缀 | 格式示例 | 备注 |
|------|--------|------|----------|----------|------|
| 1 | 对象属性 | RDFS 语言 | `rdfs:` | `rdfs:subClassOf` | 也支持 RDFS 核心常量，不写前缀 |
| 2 | 对象属性 | OWL2 DL 语言 | `owl2:` | `owl2:equivalentClass` | OWL2 DL 语言为主 |
| 3 | 对象属性 | SWRL 语言 | `swrl:` | `swrl:Entity(?x) ^ hasProp(?x,?v) -> Result(?x)` | SWRL 语法 |
| 4 | 对象属性 | SHACL 语言 | `sh:` | `sh:minCount 1` | SHACL 语法 |
| 5 | 对象属性 | 规则设定 | `rule:` | `rule:forwardChain` / `rule:backwardChain` | 默认前链推理 |
| 6 | 对象属性 | 自定义动态函数 | `func:` | `{"id":"图ID","execution":"函数名"}` | 不对接大模型，用 JSON 调用函数实现 |
| 7 | 图数据操作 | Cypher 查询语言 | `cypher:` | `cypher: MATCH (n:Person {name: 'Alice'}) RETURN n` | Memgraph 原生支持 openCypher 标准，用于图数据模式匹配、节点/关系的 CRUD 及图遍历 |

**边属性规范 (Memgraph Key-Value)**：边属性仅支持标量类型，不支持嵌套 JSON/Map。标准边属性定义（7 项）：

| 字段 | 类型 | 必填 | 说明 |
|------|------|:--:|------|
| `condition` | string | | 关系成立条件：未写/true=成立，false=不成立 |
| `ruleId` | string | | 规则本体ID |
| `func` | string | | 动态函数编码 |
| `id` | string | | 目标本体 |
| `description` | string | | 解释说明（大模型生成的自然语言） |
| `synonym` | string | | 同义词，用于语义匹配 |
| `queryVariant` | string | | 错意词/变体词，用于容错查询 |

**推理流程**（2026-07-31）：大模型根据初始节点+目标节点 → PathFinder 过滤路径 → 推理机（调用 DSL 翻译器拿结果 → 根据结果修改数据状态或跳过）→ 产出 edge_card。所有边类型统一参与，不按前缀路由。

**本体拆解规范（级联顺序）**：LLM 解析文本时按 `实体(M_ENTITY) → 场景(M_SCENE) → 行为对象(M_ACTOR) → 数据质量(M_QUALITY) → 规则(M_RULE) → 行为(M_BEHAVIOR) → 实体` 闭环拆解，文本中有就抽没有跳过，异常(M_EXCEPTION)贯穿全程。**每个 M_ENTITY 独立一套链，不跨实体共用。**关系类型选型见上方「边关系类型体系」映射表。

## 编码规范

编码规范按主题分为 7 大类：**架构分层** / **数据库** / **图数据库** / **模块间调用** / **代码质量** / **命名与格式** / **提交前**。每类包含若干强制规则。

### A. 架构分层

#### A1. 系统编码（强制）

- **项目默认字符编码集 = UTF-8 无 BOM**：全项目所有源码/文档文件（`.py` / `.html` / `.js` / `.css` / `.yaml` / `.json` / `.md` 等）一律 UTF-8 编码、**不含 BOM**。新增文件必须遵守，禁止 GBK/GB2312/带 BOM 的 UTF-8
- **系统统一 UTF-8**：应用入口 `gateway/app.py` 强制 `sys.stdout/stderr` 为 UTF-8（调用 `common/utils/__init__.py::setup_utf8_encoding()`）
- **数据库**：SQLite `PRAGMA encoding='UTF-8'`；Memgraph 属性值 UTF-8 存储
- **API 响应**：`Content-Type` 必须带 `charset=utf-8`

#### A2. 五层架构（强制）

> 📄 详细规范：[docs/routing-standard.md](docs/routing-standard.md)

**路由器（`gateway/routes/`）只做路由，禁止写业务代码。**

| 层 | 目录 | 允许 | 禁止 |
|----|------|------|------|
| 路由层 | `gateway/routes/` | HTTP 请求解析、参数校验（Pydantic）、调用业务层、格式化 HTTP 响应 | **任何业务逻辑**：数据库查询、Cypher/LLM 调用、文件解析、数据转换、复杂计算、业务规则判断 |
| 业务层 | `business/<domain>/` | 业务规则、流程编排、领域逻辑、推理引擎 | 直接操作 HTTP 请求/响应对象 |
| 工具层 | `business/tool/` | 纯工具函数：算法、编码器、生成器、格式转换。无状态、无业务判断、可跨域引用 | 写 SQL、调用 LLM、做业务判断 |
| 能力层 | `capabilities/` | 可复用的技术能力：Agent、Memory、工具集、模型、提示词、链 | 业务规则判断 |
| 基础设施 | `infrastructure/` | 数据库驱动、连接池、底层 Repository | 业务逻辑 |

**跨层约束**：
- `gateway/` 不得直接 import `capabilities/`，必须经过 `orchestrator/`（ARCHITECTURE.md 强制规则）
- Worker 进程无状态，状态全部外置到 Postgres / Redis
- 所有业务异常继承 `common.exceptions.base.AppException`（见 [ARCHITECTURE.md §4.1](ARCHITECTURE.md#4-错误处理约束)）

**路由层标准模板**（只做参数、调用和格式化）：

```python
# ✅ 正确
@router.get("/ontology-models/{model_id}/inherited-fields")
async def get_model_inherited_fields(model_id: str):
    from business.ontology import get_ontology_fields
    try:
        return get_ontology_fields(model_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
```

**迁移检查清单**（新增 service 或改代码时必须自查）：

| # | 检查项 | 通过标准 |
|---|--------|----------|
| 1 | Service 文件无 SQL | `grep -n "sqlite3\|\.execute\|connect(\|SELECT\|INSERT\|UPDATE\|DELETE" <service_file>` 无输出 |
| 2 | 路由文件无业务调用 | `grep -n "load_ontology\|get_inherited\|_get_\|\.connect\|sqlite3" <route_file>` 无输出 |
| 3 | 路由职责单一 | 只含 HTTP 适配和模块接口调用，不含业务流程 |
| 4 | 所有 SQL 在 repo | SQL 字符串仅出现在 `infrastructure/db/` 目录下 |
| 5 | 无 `conn.execute` 在 service | service 层不使用 cursor/connection 对象 |

**迁移纪律**：发现违反分层规范的代码，发现一处迁移一处，禁止新增违规，禁止累积。

### B. 数据库

#### B1. DatabaseDriver 抽象层（强制）

**所有数据库操作必须通过 `DatabaseDriver` 抽象层，禁止任何文件直接 `import sqlite3` 或 `sqlite3.connect()`。**

> 📄 详细设计见 [ARCHITECTURE.md §3a](ARCHITECTURE.md#3a-数据库抽象层强制)

**自查命令**：
```bash
grep -rn "import sqlite3\|sqlite3.connect\|from sqlite3" business/ gateway/ capabilities/ --include="*.py"
# 结果必须为空！
```

#### B2. base_repo 双层职责（强制）

**base_repo.py = 对象↔SQL 双向映射层**。所有 SQL 语句的生成和结果解析必须经过此层。

| 方向 | 输入 | 输出 | 方法（async） | 方法（sync） |
|------|------|------|---------------|---------------|
| **↓ 写入** | dict / Pydantic 对象 | 参数化 SQL + params | `insert(data)` `update(pk,data)` `delete(pk)` `upsert(data)` | `insert_sync(data)` `update_sync(pk,data)` `delete_sync(pk)` `upsert_sync(data)` |
| **↑ 读取** | 查询结果 (Row) | dict | `get_by_id(pk)` `list_rows(where)` `count()` | `get_by_id_sync(pk)` `list_rows_sync(where)` `count_sync()` |

**调用链**: `routes/ → business/ (构建对象) → ontology_repo (领域逻辑) → base_repo (对象↔SQL 映射+执行)`

### C. 图数据库

#### C1. 图能力模块接口（强制）

任何需要执行 Cypher 或访问 Memgraph 的代码（Agent 工具、Service、路由、转换器等），必须调用 `business.reasoning` 在 `__init__.py` 管理的图能力；`graph_ops.py` 是该模块内部实现，禁止跨模块直接导入或绕过。

| 场景 | ✅ 正确 | ❌ 禁止 |
|------|---------|---------|
| 查图 | `from business.reasoning import search_nodes` | `driver.session().run("MATCH ...")` |
| 执行 Cypher | `from business.reasoning import run_cypher` | `get_driver() → session.run() → consume()` |
| 图遍历 | `traverse_neighbors(node_id, depth)` | 手写 `OPTIONAL MATCH path = ...` |
| 图写入 | `clone_node / clone_edge / update_node_props / update_edge_props` | 手写 `CREATE (n:Label)` |
| 副本搜索 | `search_nodes("name", copy_version="xxx")` 仅搜副本空间 | 手动 `MATCH WHERE n.copy_version` |

**检查清单**：任何文件（`graph_ops.py` 自身除外）中不应出现 `session.run` / `get_driver()` 直接调用。

#### C2. 图数据库时间戳（强制）

**Memgraph 中所有节点和边的 `create_time` 和 `update_time` 属性，必须使用 Unix 时间戳（int64）。**

| ✅ 正确 | ❌ 错误 |
|---------|---------|
| `n.create_time = 1699887600` | `n.create_time = "2026-07-14 12:00:00"` |

#### C3. 图数据写入三层管线（强制）

**所有 Memgraph 节点/边的写入必须走正规三层管线，禁止直接用 Cypher 裸写。**

三层体系（参见 §1.1a）：

```
① ontol_model (本体模板)        → /ontology-template — 定义 M_*/R_* 类型及通用技术字段
② ontol_domain_model (业务模板)  → /domain-model — 定义具体业务类型的业务字段
③ Memgraph 图数据库 (业务实例)   → /upload 全自动导入管线 — Step1~4 写入图
```

| 场景 | ✅ 正确做法 | ❌ 禁止 |
|------|------------|---------|
| 新增节点/边到图 | 通过 /upload 上传文件 → AI 解析 → 审查导入 | `MATCH CREATE SET` 直接写 Cypher |
| 新增节点类型 | 先在 /ontology-template 定义 ontol_model + 字段 | 不定义模型直接 Cypher CREATE |
| 新增业务字段 | 先在 /domain-model 定义 ontol_domain_model + ontol_domain_attr | 直接 SET 裸属性 |
| CLI 运维脚本 | 通过 `scripts/seed_production.py` 调用 `graph_ops.py` | 自写裸 Cypher |

**违规处理**：发现裸 Cypher 写入的节点/边 → 物理删除 → 走正规管线重新写入。

#### C4. Memgraph openCypher 语法约束（强制）

**Memgraph 的 openCypher 是 Neo4j Cypher 的子集，以下语法不可用。** 完整规范见 [docs/memgraph-syntax-constraints.md](docs/memgraph-syntax-constraints.md)。

| ❌ 禁止 | ✅ 正确 | 说明 |
|---------|---------|------|
| `WHERE n.snowflake_id = $sf` | 支持参数化 | snowflake_id 属性支持 `$param` 参数化，性能优秀 |
| `WHERE n.snowflake_id IN $list` | 支持参数化列表 | snowflake_id 属性支持 `$param` IN 列表 |
| 字符串值用双引号 `"` | 字符串值用单引号 `'...'` | openCypher 中 `"`=属性名，`'`=字符串 |
| `CREATE (n) {5+ props}` | CREATE 最小属性 → 逐条 SET | 长属性 Map 触发 `extraneous input ','` |
| 值的内部单引号不转义 | `'it''s'` → 两个单引号 | 单引号转义为双单引号 |

**Cypher 构造原则**：字符串值内部含双引号（如 DSL `$.attr("KEY")`）时，Cypher 必须用单引号包裹整个值。Python 构造示例：
```python
dsl = '$.attr("MEDIA_NAME").contains("氯,盐水") AND $.attr("OP_TEMP_MAX") >= 60'
cypher = f"MATCH (n) WHERE n.snowflake_id = {sf} SET n.precondition = '{dsl}'"
# ✅ 产出: SET n.precondition = '$.attr("MEDIA_NAME").contains("氯,盐水") AND $.attr("OP_TEMP_MAX") >= 60'

#### C6. 图数据库 ID 体系（强制）🆕

**后端内部流转全 int，只有 JSON 序列化/反序列化边界转 string。**

```
后端内部：SnowflakeGenerator → int → Memgraph 存储(int) → graph_ops/graph_memory(int) → 业务层(int)
                                                                                          │
                                                                        JSON 序列化边界：str(id)
                                                                                          │
                                                                        前端 JS：string ──┼── JSON 反序列化边界：int(str)
                                                                                          │
                                                                        后端内部：int ←────┘
```

| 位置 | 类型 | 规则 |
|------|:--:|------|
| SnowflakeGenerator | **int** | 不转 |
| Memgraph 存储 | **int** | `SET n.snowflake_id = 870038639420248064` |
| Python 后端（全程） | **int** | 函数参数/返回值/内部变量全是 int |
| JSON 序列化（给前端） | **string** | `"id": str(node["snowflake_id"])` |
| JSON 反序列化（前端回传） | **int** | 后端路由层 `int(value)` 转回 int 再传给业务层 |
| 前端 JS | **string** | 禁止 `Number()` / `parseInt()` |

**后端内部 int 的约束**：
- 所有函数签名：`node_sf: int`、`edge_sf: int`；副本追溯的 `source_id: int`。生成本体的原始资产 `source_id` 是字符串资产 ID/关系键。
- 所有 Cypher 参数：`$sf` 传 int
- 所有返回值：`snowflake_id` 字段为 int
- **只有** `gateway/routes/` 路由层和 SnowflakeEncoder 做 int ↔ string 转换

**禁止 `id(n)` / `id(r)` / `element_id`**（Neo4j 原生 ID）。

| ✅ | ❌ |
|----|----|
| `WHERE n.snowflake_id = $sf`（int） | `WHERE id(n) = $nid` |
| `props["snowflake_id"] = SnowflakeGenerator().next_id()` | `props["snowflake_id"] = str(...)` |
| 路由层：`node_id = int(node_id_str)` | 直接把 string 传给 graph_ops |
| API 返回：`str(node["snowflake_id"])` | `node.element_id` |

#### C7. ChromaDB 向量检索规范（强制）🆕

**ChromaDB 负责图数据元素的向量索引和用户模糊联想检索。**

当用户问一个很模糊的问题时（如 "那个处理电力数据的东西叫什么来着"），AI **必须先**走 ChromaDB 模糊搜索，搜到匹配元素后再去二维表查详情，**禁止**直接走 SQLite/Memgraph 精准查询查不到就放弃。

**两层检索流程**：

```
用户模糊提问
  └─► ① ChromaDB 向量检索 → 模糊匹配图节点/业务模板/历史对话
      └─► ② 拿 ChromaDB 返回的 id/name/code → SQLite / Memgraph 查完整详情
          └─► ③ 组装详情返回给用户
```

**ChromaDB Collection 与数据源映射**（两个通用 Collection，将来可根据项目切换 IP 地址）：

| Collection | 索引数据源 | 向量化内容 | 用途 |
|------|------|------|------|
| `ontol_ontology_knowledge` | Memgraph 图节点 | `name + synonym + queryVariant + code + description` | 图节点模糊搜索 → snowflake_id → Memgraph 图推理 |
| `ontol_ontology_knowledge` | `ontol_domain_model` | `name + code + domain_description` | 业务模板语义匹配 |
| `ontol_ontology_knowledge` | `ontol_model` | `name + code + description` | 本体模型语义匹配 |
| `ontol_episodic_memory` | 对话摘要 | `summary + facts` | 跨会话模糊回忆 → ChromaDB → SQLite 详情 |

**实现规范**：

1. **图节点插入/更新 → ChromaDB 同步索引（强制）**：
   - 往 Memgraph 插入新节点后**必须**调用 `syncNode(snowflake_id, name, ont_type, ...)` 同步索引
   - 修改节点 name / synonym / queryVariant 后**必须**再次调用 `syncNode()` 覆盖旧索引
   - 删除节点后调用 `deleteNode(snowflake_id)` 清理索引
   - **索引内容映射**：
     | Memgraph 节点属性 | ChromaDB 索引用途 |
     |------|------|
     | `name` | 名称向量索引 → 关联 snowflake_id |
     | `synonym`（逗号分隔同义词） | 同义词向量索引 → 关联同一 snowflake_id |
     | `queryVariant`（逗号分隔错意词） | 错意词向量索引 → 关联同一 snowflake_id |
     | `code` + `description` | 辅助文本，提升召回精度 |
   - **调用方式**：`from business.ontology import syncNode, deleteNode`
2. **检索优先级**：模糊提问 → ChromaDB → 二维表/图数据库详情。直接精准查询（如 "查 code=T001"）不需要走 ChromaDB
3. **Agent 工具集成**：`search_knowledge_graph` / `execute_cypher` 工具内部先判断查询是否模糊，模糊则走 ChromaDB pipeline
4. **embedding 模型**：ChromaDB 默认使用 `all-MiniLM-L6-v2`（本地），后续可切换到 `config/models.yaml` 中的 embedding 模型
5. **数据清空**：ChromaDB 的 collection 可以 `delete(where={})` 全量重建（索引数据源全在 DB/图数据库中，不丢数据）

**业务层 Python 调用**：
```python
from business.ontology import syncNode, deleteNode, searchOntology

# ① 插入节点后 — 同步索引
syncNode(snowflake_id, "火力发电厂", "M_ENTITY",
         synonym="发电站,热电厂", queryVariant="火电,煤电厂")

# ② 更新节点名称后 — 再次同步（upsert 覆盖）
syncNode(snowflake_id, "火力发电厂二期", "M_ENTITY",
         synonym="发电站,热电厂二期", queryVariant="火电,煤电厂二期")

# ③ Agent 模糊搜索
results = searchOntology("那个烧煤发电的设施")  # → [{snowflake_id, name, similarity}]
# → 拿到 snowflake_id → execute_cypher 查详情
```

#### C8. AI 记忆架构规范（强制）🆕

**三层记忆体系**：短期对话轮次 → ChromaDB 模糊情景回忆 → SQLite 长期事实存储。

所有 AI 对话页面（`/api_chat`、`/ontology`、`/sandbox-wargame-copy-forward-chain`）共享此记忆架构。

**三层分工**：

| 层 | 存储 | 保留策略 | 检索方式 | 容量 |
|------|------|------|------|:--:|
| **短期记忆** | 浏览器 `_chatMsgs[]` | 保留最近 **10 轮**（20 条），超量自动丢弃 | 全量入 Agent 上下文 | 20 条 |
| **情景记忆** | ChromaDB `ontol_episodic_memory` + SQLite `ontol_episodic_memories` | 对话结束后 LLM 自动摘要写入，长期保留 | ChromaDB 向量模糊检索 → SQLite 详情 | 无限 |
| **长期事实** | SQLite `ontol_long_term_facts` | 对话期间 LLM 自动提取，upsert 覆盖 | `(user_id, fact_key)` 精确查 | 无限 |

**短期记忆流转规则**：

```
前端 _chatMsgs 数组:
  └─► 每次新消息 push 进入
  └─► 长度 > 20 (10 轮用户+助手) 时:
      └─► 丢弃的旧消息 → LLM 提取 3 件事:
          ① 情景摘要 → remember(summary, userId, sessionId) → ChromaDB + SQLite
          ② 长期事实 → ontol_long_term_facts (INSERT OR REPLACE)
          ③ 从 _chatMsgs 头部弹出 (shift)
```

**通用接口（Agent 调用）**：

```python
# ── 情景记忆 ──
from business.memory import remember, recall, recallFromSQLite

# 对话结束后写入（Agent 自动调用）
remember("讨论了火力发电厂数据模型，创建了5个M_ENTITY节点",
         userId="U001", sessionId="chat-xxx",
         eventMetadata={"tokens_used": 3500, "model": "deepseek"},
         facts={"preferred_domain": "电力系统", "last_worked_entity": "DM_VESSEL"})

# 用户跨会话模糊提问（Agent 优先走此路径）
events = recall("上次那个容器数据表我们讨论了什么", userId="U001")
# → [{session_id, summary, similarity, created_at}] → 用于上下文注入

# ── 本体知识库 ──
from business.ontology import syncNode, searchOntology

# 查图数据（模糊 → 精准两步走）
nodes = searchOntology("那个处理电力数据的东西")   # ChromaDB 向量检索
# → [{snowflake_id, name, similarity}] → execute_cypher 查详情
```

**消息拼装规范（每次发给大模型前执行）**：

```
后端 POST /api/v1/chat 收到 messages[]:
  └─► ① 取 userId / chat_id 从请求上下文
  └─► ② 查长期事实: SELECT * FROM ontol_long_term_facts WHERE user_id=? AND delete_flag='0'
      └─► 拼为 "当前用户已知信息: name=Python, preferred_domain=电力系统, last_worked_entity=DM_VESSEL..."
  └─► ③ 查情景记忆: recall(latestKeywords, userId=userId, nResults=5)
      └─► 拼为 "历史相关对话摘要: [1] 讨论了火力发电厂数据模型... [2] 创建了ChromaDB索引方案..."
  └─► ④ 组装最终消息列表（顺序固定）:
      [0] SystemMessage  = 系统提示词 + 长期事实摘要 + 情景记忆摘要
      [1] HumanMessage   = 用户最新提问
      [2..N]             = 短期记忆 (前端传来的 messages[]，最多 10 轮)
  └─► ⑤ 发给大模型 (LangChain ReAct Agent)
```

**发给大模型的完整消息结构**：

| 序号 | 角色 | 内容 | 来源 |
|:--:|------|------|------|
| 0 | `system` | 系统提示词 + **长期事实** + **情景记忆** | `SYSTEM_PROMPT` + SQLite `ontol_long_term_facts` + ChromaDB `recall()` |
| 1..N | `user` / `assistant` 交替 | 最近 10 轮对话 | 前端 `_chatMsgs[]`（浏览器 localStorage） |

> **前端职责**：只传最近 10 轮 `_chatMsgs`。超过 20 条时前端自动 shift() 旧消息，后端收到的是已截断的短期记忆。
> **后端职责**：拼提示词时注入长期事实 + 情景记忆。每次对话结束后 LLM 自动调 `remember()` 写入情景摘要、`INSERT OR REPLACE` 更新长期事实。

### D. 模块间调用

#### D1. 禁止内部 HTTP（强制）

**内部模块之间禁止走 HTTP，必须走 Python 函数调用。** 每个业务模块的 `__init__.py` 是该模块内部交互接口的唯一管理入口；外部 HTTP/API 是独立功能层，不参与模块内部调用。

```
调用模块 → business/<domain>/__init__.py (内部交互接口) → 模块内部实现
```

| 调用形式 | 判定 |
|----------|:--:|
| `from business.audit import submit_audit` | ✅ 模块内部交互接口 |
| `from business.audit.audit_service import ...` | ❌ 绕过模块接口 |
| `httpx.post("http://127.0.0.1:8000/api/v1/...")` | ❌ 内部走 HTTP |

完整规范见 [docs/module-interface-standard.md](docs/module-interface-standard.md)。

### E. 代码质量

#### E1. 错误透明，禁止碰运气兜底（强制）

**技术问题必须暴露给调用方并修复根因。日志只用于记录，不能替代抛错、失败响应或明确的失败状态；禁止用默认值、空结果、跳过步骤或返回成功来掩盖错误。**

| ❌ 禁止 | ✅ 正确 |
|---------|---------|
| `try: ... except: pass` / `except: return ""` | 不写 try，让异常直接抛出 |
| `except Exception: logger.error(...); return None/[]/{}` | 记录完整 traceback 后转换为明确异常并重新抛出 |
| 依赖失败后随机换实现、填默认值或跳过步骤并返回成功 | 校验前置条件，定位并修复根因；失败即返回失败 |
| 对所有异常无限重试 | 仅对已分类的暂时性异常有限重试；次数耗尽后抛出最后错误 |
| `.catch(function(){})` 前端空回调 | `.catch(function(e) { alert('操作失败: ' + e.message); })` |
| `.catch(e => {})` 箭头函数空体 | `console.error(e); alert('失败: ' + e.message);` |

```python
# ❌ 禁止：吞异常，出问题查不到原因
try:
    copy_version = ensure_cope_for_reasoning(chat_id)
except Exception:
    copy_version = ""   # ← 悄悄失败

# ✅ 正确：必须成功的操作，不写 try
copy_version = ensure_cope_for_reasoning(chat_id)
```

允许的例外必须满足以下全部条件：已在业务契约中声明为可选或可降级、结果显式标识为降级/缺失、调用方能据此处理；不得把技术故障伪装成正常结果。重试仅限网络超时等已分类的暂时性错误，必须有固定上限、退避策略和最终失败传播。

```javascript
// ❌ 禁止：吞异常
fetch(url).catch(function(){})

// ✅ 正确：弹窗报错
fetch(url).catch(function(e) { alert('操作失败: ' + e.message); })
```

#### E2. 注释规范（强制）

每个函数定义前写 docstring 说明功能/参数/返回值，每个变量定义前写行注释说明用途，每个循环前写注释说明遍历目标，特殊设计模式（正则/降级/Fork/不可变等）前写注释说明为什么这样设计。禁止无注释的裸函数/变量/循环。

#### E3. DSL 解析规范（强制）

DSL 字符串解析优先用正则表达式，能用正则就不用逐字符扫描循环。正则优于状态机，状态机优于裸循环。

**DSL 分层规范（强制）**：
- `lang_classifier.py` — 语言识别 + 路由分发，**禁止**包含 AND/OR 拆分逻辑和推理机相关代码
- `logic_expr.py` — AND/OR/复合逻辑表达式解析，**唯一**负责 AND/OR 归一化/拆分/合并（含 `asyncEvaluate`）
- `execute.py` — 单条 DSL 链式求值，走 graph_ops 异步执行
- 调用方通过 `lang_classifier.execute(expr, node_id, copy_props, copy_version)` 使用 DSL（推理机/ChatAgent/upload 等统一入口），不各自手写解析逻辑

#### E4. 显式校验，直面技术问题（强制）

**必填参数、配置、依赖和中间步骤缺失或失败时，必须明确失败；修复根因，禁止绕过后让功能看起来正常。**

| 场景 | ✅ 正确做法 | ❌ 禁止 |
|------|------------|---------|
| 必填参数为空 | 校验并返回明确错误 | 自动生成 UUID/随机值兜底 |
| 配置项或依赖缺失 | 抛出说明缺失项的异常 | 用硬编码默认值悄悄填充 |
| 接口或中间步骤失败 | 记录上下文并传播失败 | 跳过步骤、返回成功或空结果 |
| 函数/实现缺失 | 补齐实现并测试 | 删除调用或随机替换实现 |

#### E5. 不要事后补救（强制）

**在创建对象/节点的同时就把所有属性写全，禁止先建起来再循环打补丁。**

```python
# ❌ nodes.push({id, pos}) 然后 nodes.forEach(n => n.zIndex = 10)
# ✅ nodes.push({id, pos, zIndex: 10}) — 创建时一并写
```

#### E6. 循环嵌套 ≤ 3 层（强制）

**业务代码的循环/条件嵌套深度不得超过 3 层。超过 → 立即拆分函数。**

#### E7. 新增优于替换（强制）

**改代码/种子数据/配置时，优先新增（INSERT/append），不替换已有。**

| 场景 | ✅ | ❌ |
|------|----|----|
| 加种子数据 | `INSERT OR IGNORE` | 删掉旧 INSERT 换新 |
| 改表结构 | `ALTER TABLE ADD COLUMN` | `DROP TABLE` 重建 |

#### E8. 写代码前必须做的事

1. **完整阅读所有涉及文件** — 不是 grep 关键行，是 Read 完整文件内容
2. **理解关联函数** — 找清所有调用链、全局变量、CSS 类和 DOM ID 的依赖关系
3. **检查冲突** — 确认无函数重名、无变量重复声明、无 CSS/路由冲突：
   - **FastAPI 路由冲突**（强制）：注册 `/all` 等静态路径必须放在 `/{param}` 动态路径**之前**，否则 `all` 会被当成参数值匹配。**自查命令**：`grep -n "@router\.(get|post|put|delete)" routes/*.py | grep -E "/(all|tree|my)"` — 这些路由若在 `/{id}` 之后则顺序错误。同理 `/{param}` 后面的静态段会被参数吞掉。写新路由前 `grep -n "@router\.(get|post|put|delete)" routes/*.py` 看已有路由，合并到已有路由加参数（`?direction=downstream`）或把静态段放前面
   - **JS 函数重复**（强制）：跨文件写同名函数前 `grep -rn "^async function\|^function " webAPP/templates/js/ --include="*.js"` 确认名字唯一
   - **JS 全局变量重复**（强制）：声明全局变量前 `grep -rn "^var \|^let \|^const " webAPP/templates/js/ --include="*.js"` 确认无同名
   - **Python 方法重复**（强制）：`grep -n "def " <file>.py` 确认类内无同名方法

#### E9. Grid.js 表格使用规范（强制）🆕

系统管理页面（/sys/users、/sys/roles 等）使用 Grid.js v6 渲染表格，使用时必须遵守以下规则：

| 规则 | 说明 | ✅ 正确 | ❌ 禁止 |
|------|------|---------|---------|
| **HTML 必须 `gridjs.html()`** | formatter 返回的 HTML 必须用 `gridjs.html()` 包裹，否则被转义为纯文本 | `formatter(c){ return gridjs.html('<span>'+c+'</span>'); }` | `formatter(c){ return '<span>'+c+'</span>'; }` |
| **数据传 `.slice()` 副本** | Grid.js 内部排序/分页时会**原地修改**传入的 data 数组，必须传副本保护原始数据 | `data: _allRows.slice()` | `data: _allRows` |
| **`row.id` 不可用** | Grid.js formatter 的 `row.id` 是内部 UUID，不是数据字段。取数据字段用 `row.cells[N].data` | `row.cells[0].data`（取第 0 列即 id 列） | `row.id`（Grid.js 内部 UUID） |
| **`sort:false` 避免误触刷新** | 列表页通常不必排序，`sort:true` 会给每列 header 加按钮，点空白区域触发排序→表体重渲染 | `sort: false` | `sort: true`（除非确实需要排序） |
| **重渲染用 `innerHTML` 清容器** | 避免依赖 Grid.js 内部 `destroy()` API（版本可能不兼容），直接用原生 JS 清容器再渲染 | `container.innerHTML = ''; grid.render(container)` | `grid.destroy()` |
| **大列表关分页** | 数据量小于 500 条时设 `pagination: false`，避免分页内部状态机污染数据 | `pagination: false` | `pagination: { limit: 20 }`（数据量少时） |

**Grid.js 数据 ID 取法（强制）**：formatter 中取数据 `id` 字段，必须在 columns 首列定义 `{id:'id', hidden:true}`，然后在其他列的 formatter 中用 `row.cells[0].data` 取值。`row.id` 永远是 Grid.js 内部生成的 UUID，与数据无关。

#### E9a. AlpineGrid / AlpineForm 通用组件规范（强制）🆕

项目引入 jQuery + Alpine.js 双驱动的通用列表+表单组件，替代 Grid.js。组件位于 `webAPP/templates/components/alpine/`。

**加载顺序（强制）**：`jQuery → Alpine.js → alpineGrid.js → alpineForm.js`

**使用方式** — 全自动模式（只传表名）：
```js
// 列表：传 table + columns，自动生成 新建/编辑/删除 按钮
var grid = AlpineGrid.mount('#container', {
  table: 'semantic-mappings',               // → /api/v1/alpine/semantic-mappings
  columns: [{ key:'name', label:'名称', sortable:true }],
  formFields: [{ key:'name', label:'名称', type:'text', required:true }],  // 可选，不传则自动从表结构推导
});
// 表单：只传 table，自动 GET /_meta 推导字段+校验
var form = AlpineForm.mount('#overlay', { table: 'semantic-mappings' });
```

**后端表注册**：所有表需在 `business/alpine/alpineService.py` 的 `TABLE_REGISTRY` 中注册别名 → (实际表名, 主键, 软删除)。

**3 个通用 API**（`/api/v1/alpine/{table}`）：

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/alpine/{table}?page=&page_size=&search=&search_keys=&order_by=&order_dir=` | 分页列表 |
| `GET` | `/alpine/{table}/{id}` | 单条（id=`_meta` 返回表字段元信息） |
| `POST` | `/alpine/{table}` | 保存（body 含 `_mode`: create/update/delete） |

**AlpineForm 前端校验**：7 种内置规则 `required/minLength/maxLength/min/max/pattern/custom` + `field.validate(val, form)` 自定义函数。全自动模式下，NOT NULL 列自动标记 required，列名模式匹配推导 label/type/hidden。

**Grid.js 迁移纪律**：新增页面必须用 AlpineGrid，禁止新增 Grid.js 页面。存量 Grid.js 页面逐步迁移。

#### E10. 写代码后必须做的事

1. **检查括号/大括号平衡**
2. **检查函数定义次数** — 每个函数在文件中只定义一次，`grep -n "^async function\|^function " *.js | sort -t: -k2 | uniq -d` 返回必须为空
3. **检查全局变量** — 同一作用域不重复声明

#### E11. 推理机不正确 → 优先修改推理机或图数据（强制）

**推理机返回数据不对时，禁止大模型绕过推理机自己写分析来 cover。正确做法：**

1. 指出推理机哪段逻辑有问题（哪个 node/edge 的 inference_state / precondition / func 产出不对）
2. 优先修改推理机代码（`business/reasoning/`）或图数据（节点/边的属性配置）
3. **修改图数据必须事先确认**：改节点/边的 precondition、condition、execution 等配置前，必须先向用户说明要改什么、为什么改，确认后再执行
4. 改完再跑推理机验证，直到结果正确
5. **绝对不能**大模型手写一段分析来代替推理机结果——推理机的逻辑必须修到对为止

#### E12. 解耦优先、抽取共享、少加判断（强制）

**新增功能时，优先新建独立函数，不修改已有函数签名。禁止通过加 `if` 分支或 Boolean 参数来让一个函数做两件事。**

| 原则 | ✅ 正确 | ❌ 禁止 |
|------|---------|---------|
| **解耦** | 新建独立函数，各管各的 | 给已有函数加 `skip_xxx`/`is_xxx` 参数 |
| **抽取共享** | 相同逻辑抽出共享函数，调用方只传差异参数 | 两处 ctrl+c/ctrl+v 相同代码块 |
| **少加判断** | 新场景 = 新函数 | 新场景 = 在旧函数里加 `if` 分支 |

```python
# ❌ 禁止：给已有函数加 Boolean 参数
async def walk_edge_chain_by_mode(..., skip_clone: bool = False):
    if not skip_clone:
        await clear_cope_nodes(...)
    ...

# ✅ 正确：新建独立函数，复用底层原子操作
async def re_infer_cope(copy_version, init_node_id, confidence_threshold):
    """独立函数 — 只做推理，不管克隆"""
    copy_seed = await get_clone_by_source_id(...)
    await _init_inference(...)
    async for ev in chain_step2_reason(...):
        yield ev
```

```javascript
// ❌ 禁止：SSE 读取逻辑复制粘贴两份
// ✅ 正确：抽一个 _readReasoningSSE(url, body) → {edgeCards, logs}，两处调用
```

**自查**：新增代码前先问三个问题 —
1. 有没有已有函数可以复用？（不要重写一遍）
2. 有没有两段相似代码可以合并？（抽共享函数）
3. 是否在改已有函数签名？（应该新建函数）

#### E13. 变量解耦，禁止复用或切换身份（强制）

**每个变量从创建到销毁只绑定一个业务对象。不允许多个对象共用一个变量。**

| 原则 | ✅ 正确 | ❌ 禁止 |
|------|---------|---------|
| **一变量一对象** | 每个对象独立变量，语义从不变 | 一个变量反复赋值指向不同对象 |
| **源归源，目标归目标** | `src_sf`、`tgt_sf` 各管各的 | `copy_sf` 先当源，后被覆写为目标 |

```python
# ❌ 禁止：一个变量伺候两个对象
copy_sf = seed_copy_init_sf    # copy_sf = 源节点
for edge in edge_chain:
    node = await get_clone(copy_sf)    # 读的是 copy_sf
    # ...
    copy_sf = target_sf                # ← copy_sf 变成目标节点了！下一个循环读出来身份错乱

# ❌ 禁止：多对象复用同一个变量
cp = check_result["props"]      # cp 是源节点属性
# ...
cp = tgt_node_props             # ← cp 又被覆写成目标节点属性，前面 cp 的身份丢了

# ✅ 正确：每个对象独立变量，身份透明
src_sf = edge_info["source_sf"]
tgt_sf = edge_info["target_sf"]
src_props = (await get_clone(src_sf)).get("props", {})
tgt_props = (await get_clone(tgt_sf)).get("props", {})
# 变量名就是对象身份，不需要脑中跟踪"当前这个变量代表谁"

#### E14. 变量命名规范：禁止单字母、必须有意义、定义带注释（强制）

**变量名必须表达业务语义，禁止单字母/无意义缩写；每个变量定义前必须有行注释说明用途。**

| 原则 | ✅ 正确 | ❌ 禁止 |
|------|---------|---------|
| **禁止单字母变量** | `row`、`edge_info`、`src_props` | `r`、`e`、`v`、`c`、`d`、`a`、`a1`、`b1` |
| **变量名有明确意义** | `copy_props`、`target_sf` | `x`、`tmp`、`data` |
| **定义带注释** | `# 目标节点属性` + `tgt_props = ...` | 裸变量无注释 |

```python
# ❌ 禁止：单字母变量
for e in edges:        # e 是什么？边？异常？
    r = get(e)          # r 是什么？结果？行？

# ❌ 禁止：无意义变量名 + 无注释
tmp = await query()
x = tmp[0]

# ✅ 正确：有意义变量名 + 定义注释
# 遍历副本边链，逐边推理
for edge_info in edge_chain:
    # 单边推理结果（source/relation/target 三段式）
    edge_card = await _infer_single_edge(edge_info)
```

> **循环索引例外**：仅当循环体极短（≤3 行）且语义显而易见时，可用 `i`/`j` 作索引；否则一律用有意义名称（`for row in rows`、`for edge in edges`）。

### F. 命名与格式

#### F1. 表命名（强制）

SQLite 中所有本体语义相关的配置/元数据表必须以 `ontol_` 为前缀。

#### F2. 列命名（强制）

**所有表名和列名必须使用 `snake_case`（小写下划线），禁止 `camelCase`。** 详见 [docs/naming-convention.md](docs/naming-convention.md)。

| ✅ | ❌ |
|----|----|
| `create_time` | `createTime` |
| `cope_version_status` | `copeVersionStatus` |

#### F3. 主键体系（强制）

系统存在两套主键，**严禁混用**：

| 存储 | 主键 | 类型 | 说明 |
|------|------|------|------|
| SQLite 关系表 | `id` | uuid（32 位 hex） | 系统唯一技术主键，后端 `uuid.uuid4().hex` 生成 |
| 图数据库（Memgraph） | `snowflake_id` | int64 雪花ID | 节点/边的业务主键，流转细节见 C6 图数据库 ID 体系 |
| 业务语义字段 | `code` / `name` | string | 仅作业务标识，**禁止当主键** |

前端表单禁止展示 `id` 输入框。字段/记录 CRUD 一律用 `id`（主键）定位，**禁止用 `code`**（历史教训：`domain_model.js` 曾用 `f.code` 当 `id`，导致字段 CRUD 查不到记录）。

**用途分工**：`code`（编码）仅给业务人员阅读/展示；程序内技术关联（外键/查询/定位）**一律用 `id`**（表=uuid 主键，图=`snowflake_id` 雪花ID），**禁止用 `code` 做技术关联**。

#### F3a. SQLite 表通用字段（9 个，强制）

**所有 SQLite 表（`ontol_*`）建表时必须包含以下 9 个通用字段；缺任一字段由 `sqlite_db.py` 启动迁移自动补上。** 技术主键一律 UUID 32 位 hex。

| 字段 | 类型 | 长度 | 约束 | 说明 |
|------|------|:--:|------|------|
| `id` | TEXT | 32 | PRIMARY KEY, NOT NULL | UUID，统一走 `business.tool.uuid_gen.new_id()`（32 位 hex） |
| `name` | TEXT | 50 | NOT NULL, DEFAULT `''` | 名称 |
| `code` | TEXT | 50 | NOT NULL | 编码，本表唯一 |
| `create_time` | TEXT | 32 | NOT NULL, DEFAULT `(datetime('now'))` | 记录创建时间 |
| `create_user` | TEXT | 32 | NOT NULL, DEFAULT `''` | 记录创建人标识 |
| `update_time` | TEXT | 32 | NOT NULL, DEFAULT `''` | 记录最后更新时间 |
| `update_user` | TEXT | 32 | NOT NULL, DEFAULT `''` | 记录最后更新人标识 |
| `delete_flag` | TEXT | 4 | NOT NULL, DEFAULT `'0'` | 逻辑删除标志（0-未删除，1-已删除） |
| `is_system` | TEXT | 4 | NOT NULL, DEFAULT `'0'` | `'0'`-自定义，`'1'`-系统预设🔒 |

> 主键统一 `new_id()` 生成（见 F3）；时间字段统一 `DateUtils.now()` 写入（见 F5）。

#### F4. Python 命名规范（驼峰式）

- **目录/包名**：`lowerCamelCase`（小驼峰），如 `domainModel/`、`dateUtils.py`。不允许下划线。URL 路径用中划线 `domain-model`
- **类名**：`PascalCase`（大驼峰），如 `DateUtils`、`BaseRepository`
- **方法/函数名**：`lowerCamelCase`（小驼峰），如 `getById()`、`listDomains()`
- **Service 层 CRUD 函数名**：固定 5 个动词 `list_xxx` / `get_xxx` / `create_xxx` / `update_xxx` / `delete_xxx`（`snake_case`），详见 [docs/crud-naming-convention.md](docs/crud-naming-convention.md)

#### F5. 时间获取统一入口（强制）

全系统所有时间获取必须走 `business.tool.dateUtils.DateUtils`，禁止各模块自行 `import datetime`。

| 场景 | 方法 |
|------|------|
| SQLite 创建/修改 | `DateUtils.now()` |
| 图数据库节点/边 | `DateUtils.timestamp()` (Unix int64) |
| 编码生成 | `DateUtils.compact()` |

**禁止**：`datetime.utcnow()`、`datetime.now()`、`strftime()` 直接出现在非 `dateUtils.py` 文件中。

#### F6. JS 变量命名

对话/副本 ID 统一用 `chat_id`（前后端一致），前端模块变量用 `currentChatId`。

### G. 提交前

0. **先关服务** — `pkill -f "gateway.app" && pkill -f "uvicorn"`，等 2 秒确认进程退出
1. **检查 CLAUDE.md 是最新的** — 确认新增/修改的页面功能、API 路由、关键函数、数据规范都已写入文档
2. **更新 DB_SCHEMA.md** — 表结构有变更（ADD COLUMN / 改字段 / 加表）必须同步更新 [DB_SCHEMA.md](DB_SCHEMA.md)
3. **更新后再提交** — 文档与代码同步后，才能 `git add -A` + `git commit`
4. **commit message 要体现文档更新** — 如果 CLAUDE.md / DB_SCHEMA.md / DB_seed_graph_data.md / DB_seed_sqlite_data.md 被改了，message 里要提

### H. 其他维护规范

#### H1. 本体类型缓存刷新（强制）

**所有修改 `ontol_model` / `ontol_model_attr` / `ontol_domain_model` / `ontol_domain_attr` 的后端接口，必须在写入后清除对应缓存。**

| 操作 | 需清除的缓存 |
|------|:----------:|
| 新增/修改/删除 ontol_model 记录 | `clear_cache()` + `clear_domain_cache()` |
| 新增/修改/删除 ontol_model_attr 记录 | `clear_cache()` + `clear_domain_cache()` |
| 新增/修改/删除 ontol_domain_model 记录 | `clear_domain_cache()` |
| 新增/修改/删除 ontol_domain_attr 记录 | `clear_domain_cache()` |

#### H2. 发现冲突时的处理

- **必须提醒用户**，说明冲突的具体位置和性质
- **禁止擅自写补偿代码** — 用户必须知晓并决定

#### H3. 数据库表结构三文档分工（强制）

| 文档 | 职责 | 表结构 |
|------|------|:--:|
| **DB_SCHEMA.md** | 全系统唯一表目录，71 张表完整字段定义 | ✅ 唯一权威来源 |
| **ARCHITECTURE.md** | 系统架构和规范 | ❌ 不写表结构明细，引用 DB_SCHEMA.md |
| **sqlite_db.py** | DDL 执行层，CREATE TABLE / ALTER TABLE | ❌ 不重复定义，表变更须同步 DB_SCHEMA.md |

**所有 SQLite 表结构变更（加表/加列/改类型/改约束）必须同步更新 [DB_SCHEMA.md](DB_SCHEMA.md)。**

| 变更类型 | 同步动作 |
|----------|----------|
| `CREATE TABLE` 新增表 | ① DB_SCHEMA.md 加表 + 编号 ② sqlite_db.py 写 DDL ③ ARCHITECTURE.md 更新表统计引用 |
| `ALTER TABLE ADD COLUMN` | DB_SCHEMA.md 已有表中新增该字段行。**列名统一规范**：创建人统一用 `create_user`，更新人统一用 `update_user`（禁止 `create_id`/`update_id` 旧名） |
| 修改字段默认值/类型 | 更新对应字段的默认值/类型列 |
| 修改外键约束 | 更新字段说明中的外键信息 |
| `DROP TABLE` | DB_SCHEMA.md 标记已删除 + sqlite_db.py 写 DROP |

## 设计原则

### 宽容执行 (Tolerant Execution v1.0)

**图节点/边的动态属性读取必须宽容，不可因属性缺失而中断执行。**

> 适用范围仅限于图的动态属性（Memgraph 节点/边的 Key-Value 属性），不适用于函数参数。

| 场景 | 处理方式 |
|------|----------|
| 有这个字段 | 用它 |
| 没有这个字段 | 跳过，继续执行 |
| 有这个值 | 处理它 |
| 没有这个值 | 跳过，继续执行 |

**适用示例**：
- 推理机读节点属性 — `props.get("precondition")` 有则校验，没有则跳过整个校验块
- 图数据库查询 — 属性存在就返回，不存在就 `None`
- 前端渲染图节点详情 — 字段有值就展示，没值就隐藏
- LLM 实体解析 — 文本中提取到字段就填充，提取不到就留空
- 导入/导出 — 源数据有字段就映射，没有就跳过

**反模式**（禁止）：
- 已声明为可选的字段 → 用 `obj.get("field")` 或 `getattr(obj, "field", None)`；必填字段先做 Schema 校验
- 已声明为可选的属性缺失 → 返回明确的“未配置/未提供”状态；必填属性缺失 → 校验失败并传播错误
- 前端已声明为可选的展示字段缺失 → 可选链 `?.` 并明确显示“未提供”；必填数据缺失 → 显示失败状态

### 字段查询：UI配置 vs 大模型管道（强制）

**UI 配置页和大模型管道用不同的函数，不可混用：**

| 调用方 | 用哪个函数 | 合并？ | 说明 |
|--------|-----------|:------:|------|
| `/ontology-template` UI | `get_ontology_fields(model_id)` | ❌ | 仅查 ontol_model 本体字段 |
| `/domain-model` UI | `get_domain_fields(domain_id)` | ❌ | 仅查 ontol_domain_attr 领域字段 |
| 左侧树 | `build_model_tree(table=...)` | ❌ | 各页面只数自己表的 fieldCount |
| `/upload` LLM提取 | `get_merged_fields(entity)` | ✅ | 合并 ontol(继承链) + domain(级联) 全量字段，LLM需要所有字段 |
| `/upload` LLM同步 | `sync_domain_fields_from_extraction()` | — | 新字段写入领域表前排除 ontol 已有字段，不重复插入 |

**原则**：
- UI 配置页是给人管理字段用的，各管各的表，不需要看另一个表的字段
- 大模型管道需要全量字段模板来做提取和补全，所以合并两表字段
- 不要在 UI 页面的函数里合并 ontol 字段，不要在大模型管道里只查单表字段

**关键函数速查**（`business/ontology/template_service.py`）：

| 函数 | 用在哪 |
|------|--------|
| `get_ontology_fields(model_id)` | `/ontology-template` 右侧详情 |
| `get_ontology_field_codes(model_ids)` | `/ontology-template` 批量加载 |
| `get_domain_fields(domain_id)` | `/domain_model` 右侧详情 |
| `get_merged_field_codes(domain_ids)` | LLM管道—合并后仅返回code列表 |

**关键函数速查**（`business/upload/validation.py`）：

| 函数 | 用在哪 |
|------|--------|
| `get_merged_fields(entity)` | `/upload` Step1+Step2—合并全量字段模板 |

## 测试

```bash
/c/Users/84578/AppData/Local/pypoetry/Cache/virtualenvs/langgraph-cluster-9zMcaQV9-py3.14/Scripts/python.exe -m pytest tests/ -v
```
