# WebAPP 前端架构文档

> **适用范围**: `webAPP/` 目录下所有前端代码。新增页面/组件时必须遵守。
> **更新日期**: 2026-10-12

---

## 1. 总体架构

```
webAPP/
├── templates/
│   ├── base.html                              # 🌍 全局基模板 — 所有非 iframe 独立页继承
│   │   ├── CSS: main.css / main-light.css     #    黑白主题双模
│   │   ├── JS:  jQuery / FieldLabels / _ontol #    全局命名空间
│   │   └── 全局 fetch 拦截 → Bearer token 注入
│   │
│   ├── pages/                                 # 📄 页面模板 (53 个)
│   │   ├── quality_dashboard.html             #   首页本体数据治理质量工作台（预检，不替代发布门禁）
│   │   ├── chat.html                          #   AI 对话 (SSE)
│   │   ├── scene_type.html                    #   场景配置默认分类页（左树 + 右侧列表）
│   │   ├── prompt_manager.html                #   单场景创建/修改三步向导
│   │   ├── scene_chat_test_index.html         #   定制化页面壳：场景选择 + iframe
│   │   ├── scene_chat_test_pages/{scene_id}.html # 场景专属正式对话页面（iframe 独立文档，不继承 base.html）
│   │   ├── ontology.html                      #   本体建模 (ReactFlow)
│   │   ├── view_model.html                    #   视图模式 (只读)
│   │   ├── chat_modify_onto.html              #   对话调整 (ReactFlow + AI)
│   │   ├── sandbox_wargame.html               #   沙盘推演 (ReactFlow)
│   │   ├── sandbox_wargame_copy_forward_chain.html  # 副本推演 (独立页)
│   │   ├── reasoning_ui.html                  #   推理机控制台
│   │   ├── runtime_logs.html                   #   运行日志中心（系统管理）
│   │   ├── upload.html                        #   文件上传
│   │   ├── code_config.html                   #   编码设置 (AlpineGrid + AlpineForm)
│   │   ├── ...                                #   管理等 (15+ 页)
│   │
│   ├── components/                            # 🧩 第三方库 / 共享 UI 组件
│   │   ├── navbar.html                        #   导航栏 (Jinja2 include)
│   │   ├── graph_sidebar.html                 #   图编辑器侧边栏 (Jinja2 include)
│   │   ├── chat_right_panel.html              #   右侧 AI 对话面板 (Jinja2 include)
│   │   ├── jquery/                            #   jQuery 3.x
│   │   ├── alpine/                            #   Alpine.js + AlpineGrid + AlpineForm
│   │   ├── reactFlow/                         #   ReactFlow v11 (React+ReactDOM)
│   │   ├── treeview/                          #   js-treeview 树形导航
│   │   ├── treeSidebar/                       #   通用左侧树组件
│   │   ├── typeFilterCard/                    #   本体分类筛选卡片
│   │   ├── grid/                              #   Grid.js 表格
│   │   ├── i18n/                              #   国际化词汇表
│   │   ├── FrappeCharts/                      #   Frappe Charts 图表
│   │   ├── picocss/                           #   Pico.css 样式框架
│   │   └── chatRightPanel/                    #   AI 面板 CSS
│   │
│   └── js/                                    # 📜 页面独立 JS (每页 ≤1 个文件)
│       ├── graph.js                           #   🌍 GraphCRUD — 图 CRUD 统一 API 客户端
│       ├── wargame_api.js                     #   L1: API 封装 / 类型缓存 / 格式转换
│       ├── wargame_graph.js                   #   L2: BFS 下游展开 / 有向图布局 / 渲染出口
│       ├── wargame_core.js                    #   L2: 副本生命周期 / 推理编排 / CRUD 弹窗
│       ├── wargame_store.js                   #   L3: 全局状态 / mapState / actions
│       ├── wargame_ui.js                      #   L4: 侧边栏 5 态 / 工具栏 / CRUD UI
│       ├── sandbox_wargame.js                 #   L4: 沙盘推演 React 入口
│       ├── sandbox-wargame-copy-forward-chain.js  # L4: 副本推演 React 入口
│       ├── task_flow.js                       #   数据管道编排 (ReactFlow)
│       ├── chat.js                            #   AI 对话 JS
│       ├── chat_message_renderer.js           #   共享 Markdown 消息渲染器
│       ├── prompt_manager.js                  #   场景配置 JS (IIFE + 事件委托 data-pm-action)
│       ├── scene_type.js                      #   场景分类树、分页场景表与分类分配
│       ├── scene_chat_test_index.js            #   场景选择、URL 参数与 iframe 切换
│       ├── scene_chat_test_theme.js            #   iframe 黑白主题同步
│       ├── scene_custom_chat.js                #   场景专属 SSE 对话行为
│       └── governance.js                      #   本体治理 JS (JWT 注入 + 发布/门禁/影响/规则/证据五区)
│
├── static/
│   ├── css/
│   │   ├── main.css                           # 🌙 黑夜主题基础 CSS
│   │   └── main-light.css                     # ☀️ 白天主题 CSS (默认)
│   └── js/
│       ├── navbar.js                          #   横向导航、二级下拉、项目/主题/退出交互
│       ├── graph_sidebar.js                   # 🌍 GraphSidebar — 节点/边详情 + 边 CRUD 共享
│       └── graph-layout.js                    #   有向图布局引擎
│
├── sys/                                       # 🔐 系统管理 JS (RBAC)
│   └── sys.js                                 #   Sys.* 命名空间
│
└── tool/                                      # 🛠 前端 JS 工具
    └── fieldLabelService.js                   #   FieldLabels — code→中文名映射
```

---

## 2. 页面分类

### 2.1 ReactFlow 图编辑页面 (4 页)

| 页面 | URL | 图引擎 | 侧边栏 | 数据范围 |
|------|-----|--------|--------|----------|
| 本体建模 | `/ontology` | ReactFlow | graph_sidebar.js + AI 面板 + 执行动作面板 | **三模切换**（全量/原始/副本，工具栏互斥按钮） |
| 视图模式 | `/view-model` | ReactFlow | graph_sidebar.js | **原始数据** (`base_only=true`) |
| 沙盘推演 | `/sandbox-wargame` | ReactFlow | graph_sidebar.js | 原版 ⇄ 副本切换 |
| 副本推演 | `/sandbox-wargame-copy-forward-chain` | ReactFlow | graph_sidebar.js | **副本数据** (`copy_version=id`) |

**共享 JS 层级** (沙盘两页):

```
graph.js            🌍 GraphCRUD / GraphLineage (所有页面)
wargame_api.js      L1: API 封装 / 缓存 / toFlowNode / edgesToFlow
wargame_graph.js    L2: BFS 展开 / _flushRender / loadAndRender
wargame_core.js     L2: 副本 CRUD / 推理编排 / 弹窗
wargame_store.js    L3: 全局状态 / 版本管理 / 标签映射
wargame_ui.js       L4: 侧边栏 5 态 / saveNodeProps / createEdge(旧表单)
```

### 2.2 管理类页面 (Alpine.js 双驱动)

| 页面 | 表格组件 | 表单组件 |
|------|----------|----------|
| 用户/角色/权限/菜单/部门 | Grid.js (存量) → 逐步迁移 | AlpineForm |
| 语义转换 | AlpineGrid | AlpineForm |
| 编码设置 | AlpineGrid | AlpineForm |
| 数据管道 | AlpineGrid / 原生拖拽 | AlpineForm |
| 本体治理 `/governance` | 原生 table/list（审阅型五区工作台，非 CRUD 列表） | 原生 form + JSON textarea（规则定义/夹具） |
| 运行日志中心 `/runtime-logs` | 原生分页表格 + 详情时间线 | 无编辑表单，仅查询 |

### 2.3 AI 对话页面

- `/chat`: SSE 流式 + 工具调用卡片 + 场景/提示词绑定
- `/chat` 与场景定制化页面都加载 `chat_message_renderer.js`：消息先 HTML 转义，再渲染标题、列表、引用、代码块、链接和表格；代码块支持复制。禁止页面各自复制 Markdown 转换逻辑。
- `/ontology`: 独立系统提示词 + 右侧 AI 对话面板
- `/scene-chat-custom?tree_id={scene_id}`: 左侧场景选择与右侧 iframe 壳页。iframe 加载
  `/scene-chat-custom/page?tree_id={scene_id}`，再渲染
  `pages/scene_chat_test_pages/{scene_id}.html`。每个场景只有一个独立文件，详见
  `business/scene_chat_test/SCENE_CUSTOM_PAGE_ARCHITECTURE.md`。
  场景页面不继承 `base.html`，必须自行加载主题样式、认证头处理和页面专属脚本；在 `<head>` 中加载浅色覆盖样式及一次主题脚本，默认首屏为白色，已保存的深色偏好仍生效。
  `scene_custom_chat.js` 从提交时开始按秒更新助手消息状态（思考中、生成中），在请求结束或失败时停止计时；合同校验的前置查询也计入客户端总用时。新对话会取消进行中的请求，并用会话版本阻止旧异步结果回写。
  壳页 `/scene-chat-custom` 要求有效的 `ontol_access_token` HttpOnly Cookie；未登录、Cookie 过期或账号停用时，服务端以 303 跳转 `/login`，并只保留同源的原始路径和查询参数作为回跳地址。内容页 `/scene-chat-custom/page?tree_id={scene_id}` 免系统登录，可通过外部流程链接直接打开。登录页不得接受外站 `redirect`。
  运行日志由后端统一采集，场景页不展示日志面板、不提供运行日志菜单或跳转。
  合同智审场景会在内容页读取 `id`、`requestid`、`loginid`、`workcode` 并保存为只读的 `window.val`；免登录内容页经同源 `/api/v1/public/contract-assistant/*` 查询用户信息和合同结构化信息，浏览器不得直接请求外部 AISupport 域名。原有 `/api/v1/aisupport/*` 仍要求有效系统账号。URL 参数只用于业务定位，不提供访问授权；部署方须按外部流程的数据公开范围控制入口。
  `tree_id` 是唯一的场景选择参数；`id` 不参与场景定位。旧 `/scene-chat-test` 不提供前端链接、路由别名或重定向。
  导航栏菜单从 `/api/v1/sys/menus` 读取且请求禁用缓存。桌面端为顶部横向一级菜单，二级项在所属菜单下拉展示；宽度不超过 1600px 时导航独占一行，打开的子菜单进入布局流，不覆盖后续项。菜单支持悬停、点击和 Esc 关闭；菜单文本作为文本节点插入，链接只接受站内绝对路径。项目切换成功后同时保存新 Bearer Token；服务端同步更新 HttpOnly 页面 Cookie。

  `AuthMiddleware` 对 `/api/*` 默认要求 Bearer JWT，并校验账号启用状态；管理 API 还要通过服务端权限检查。前端菜单仅用于导航，不能代替接口授权。写操作使用即时权限，避免角色调整后的缓存窗口继续授权。

### 2.3a 左侧树 URL 状态规范（强制）

- 任一页面只要使用左侧树形组件，点击任意树节点后必须用 `URLSearchParams` 将节点主键写入当前 URL 的 `tree_id`；不得手工拼接查询字符串，且必须保留其他业务参数。
- `tree_id` 是左侧树节点选中态的唯一 URL 契约。页面初始化、刷新、`popstate`（浏览器前进/后退）都必须据此恢复树的展开/选中状态，并重新请求该节点对应的详情、列表或工作区数据。
- 禁止以 `id` 作为树节点参数或回退参数；也不得以 DOM 选中态、内存变量或 `localStorage` 作为 URL 状态缺失时的替代来源。页面首次无 `tree_id` 时可以按页面自身规则选择默认节点，但选中后必须立即同步 URL。
- 使用通用 `treeSidebar.js` 时必须启用其 `urlParam` 能力；自定义树也必须实现上述等价行为。

### 2.4 场景配置页面

- `/prompt-manager`: **唯一场景配置 URL**。无 `step`、无 `scene_id` 时由 `page_routes.py` 渲染 `scene_type.html`；该页左侧为分类树，右侧按分类、关键词和 50 条分页展示场景，支持分类维护、分配和非系统场景删除。
- `scene_type.html` 不是 `/scene-type` 路由；它是 `/prompt-manager` 默认状态选用的模板。`?step=1[&scene_id=x]`、`?step=2&scene_id=x`、`?step=3&scene_id=x` 均渲染 `prompt_manager.html`，三步向导只服务 URL 指定的一个场景。
- `scene_type.js` 与 `prompt_manager.js` 都采用 IIFE 和事件委托。动态敏感按钮使用 `data-perm`；后端同时独立校验 `scene:view`、`scene:edit`、`scene:delete`，前端隐藏不是授权边界。
- 列表用原生 jQuery 渲染而非 AlpineGrid：分类树、分页表和单场景向导不适配 AlpineGrid 的通用 CRUD 弹窗语义；改动此域时保持两个页面脚本职责分离。

---

## 3. 核心共享组件

### 3.1 GraphSidebar (`static/js/graph_sidebar.js`)

**全系统唯一侧边栏引擎**，5 个 ReactFlow 页面共用。

**节点详情**:
- `renderNodeDetail(node, opts)` — 三标签页 (业务属性 / 本体属性 / 历史)
- `renderNodeBasic()` / `renderOntoProps()` / `renderDynamicProps()`
- `classifyProps(props, basicKeys, ontoKeySet)` → `{basicProps, ontoProps, dynamicProps}`

**边详情 + 边 CRUD (全系统唯一入口)**:
- `renderEdgeDetail(edge, srcName, tgtName, opts)` — 渲染边属性 + 操作按钮
- `saveEdgeProps(edgeId, copeVersionId, afterSave)` — 保存边属性 (update)
- `deleteEdge(edgeId, afterDeleteEdge)` — 删除边 (delete)
- `createEdge(afterCreateEdge)` — 创建边 (create, 老式表单)
- `insertNodeOnEdge(afterInsertNode)` — 边上插入节点
- `switchToInsertNode()` — 切换到边上插节点模式
- `collectDynamicProps()` — 收集动态+本体属性 (edit/update 共用)
- `addDynamicRow()` — 动态属性行 UI

**调用方式**:
```js
// 页面传给 renderSidebar:
GraphSidebar.renderEdgeDetail(e, srcName, tgtName, {
    afterSaveEdge: '_edgeRefresh();',      // 保存后刷新
    afterDeleteEdge: '_edgeRefresh();',    // 删除后刷新
    readOnly: false                         // 只读模式 (view_model)
});

// 老式表单按钮:
<button onclick="GraphSidebar.createEdge(_edgeRefresh)">创建</button>
<button onclick="GraphSidebar.insertNodeOnEdge(_edgeRefresh)">插入</button>
```

### 3.2 GraphCRUD (`templates/js/graph.js`)

**全系统唯一图 API 客户端**。所有页面的节点/边 CRUD 均走此对象。

| 方法 | HTTP | 说明 |
|------|------|------|
| `updateNode(sf, props)` | PUT `/nodes/{sf}` | 更新节点属性 |
| `deleteNode(sf)` | DELETE `/nodes/{sf}` | 删除节点 |
| `createNode(label, props)` | POST `/nodes` | 创建节点 |
| `updateEdge(sf, props)` | PUT `/edges/{sf}` | 更新边属性 |
| `deleteEdge(sf)` | DELETE `/edges/{sf}` | 删除边 |
| `createEdge(src, tgt, type, props)` | POST `/edges` | 创建边 |

### 3.3 FieldLabels (`tool/fieldLabelService.js`)

code → 中文名映射。`FieldLabels.ready` Promise 确保数据就绪后 `FieldLabels.getName(code)` 查询。

### 3.4 _ontol 全局命名空间 (`base.html`)

`window._ontol` — 全局常量 + 工具 + TypeFilter 共享 API。

### 3.5 Sys 命名空间 (`sys/sys.js`)

`Sys.Auth` / `Sys.User` / `Sys.Role` / `Sys.Perm` / `Sys.Dept` / `Sys.Menu` / `Sys.Log` / `Sys.Can`

### 3.6 TypeFilter (`components/typeFilterCard/`)

`_ontol.TypeFilter.create(opts)` / `loadFromNodes()` / `createOntoFilter()` / `renderColorLegend()`

---

## 4. 数据流

### 4.1 图页面数据加载

```
页面加载
  └─► loadData(ontType)                     [wargame_api.js / 页面内联]
        ├─► GET /api/v1/ontology/nodes      → nodes[]
        ├─► GET /api/v1/ontology/schema     → schema
        └─► GET /api/v1/ontology/edges      → edges[]
              │
              ├─► toFlowNode(n)             → ReactFlow nodes
              └─► edgesToFlow(edges)        → ReactFlow edges
                    │
                    └─► _flushRender()       → _clearCanvas() → _setNodes() / _setEdges()
```

### 4.2 边保存数据流

```
用户点击 💾 保存
  └─► GraphSidebar.saveEdgeProps(edgeId)
        ├─ collectDynamicProps()            # 读取 #dynamicPropsContainer + #ontoPropsContainer
        ├─ 读取 #viewEdgeType → type
        ├─ 检测 copeModeId → copy_version
        ├─► GraphCRUD.updateEdge(edgeId, props)
        │     └─► PUT /ontology/edges/{edge_id}
        │           └─► graph_memory.update_edge(sf, props) → Cypher SET e += $p
        ├─ 类型变更?
        │     ├─► GraphCRUD.deleteEdge(edgeId)
        │     └─► GraphCRUD.createEdge(src, tgt, newType, props)
        └─► GraphSidebar.close()
              └─► _edgeRefresh()            # 各页面定义的刷新回调
```

### 4.3 ReactFlow onConnect 数据流

```
拖拽连线
  └─► onConnect(params)
        └─► GraphCRUD.createEdge(params.source, params.target, 'R_CONTAINS', props)
              └─► POST /ontology/edges
                    └─► graph_memory.create_edge(src, tgt, type, props) → Cypher CREATE (a)-[e]-(b)
```

### 4.4 ID 体系

| 层级 | snowflake_id 类型 | 说明 |
|------|:---:|------|
| Memgraph 存储 | int64 | `SET n.snowflake_id = 869266768147910656` |
| Python 后端 | int | 内部流转全 int |
| JSON 响应 | string | SnowflakeEncoder 自动转换 (>2^53 精度保护) |
| 前端 JS | string | **禁止** `Number()`/`parseInt()` |
| HTML onclick | **必须用引号包裹** | `onclick="fn('869...')"` — 裸数字会精度丢失! |

### 4.5 本体资产 URL 与实时查询规范

适用页面：`/domain-model`。

```
/domain-model?tree_id={资产ID}&view={entity-graph|attribute-graph}
```

- `tree_id` 是当前选中领域模型或实体资产的唯一查询条件；不得以 DOM 选中态、`localStorage` 或上次内存状态替代。
- `view` 是当前画布状态：`entity-graph` 为实体关系图，`attribute-graph` 为属性链路。两个状态都必须写入 URL，支持复制链接、页面刷新及浏览器前进/后退恢复。
- 页面刷新或 URL 状态变化后，必须按 URL 参数重新请求树、字段、实体关系和下游本体配置；不得回退展示旧响应或预置数据。
- 本页所有读取接口必须设置 `cache: 'no-store'` 和请求头 `Cache-Control: no-cache`。内存对象只可保存**当前请求**的渲染结果，不得作为下一次查询、刷新或状态恢复的数据源。
- `domain_parent_id` 表示实体树中的父级；其语义由 `domain_parent_relation_type` 决定：`R_SUBCLASS_OF` 才参与领域字段继承，`R_CONTAINS` 表示业务组成关系。`feature_parent_id` 只用于定位下游资产的父节点，不能被渲染为“继承”。
- 本体资产读取必须保持持久化语义：服务启动与页面读取只读取既有数据，不得自动重置、补齐或改写资产记录。结构升级只能原样保留已验证的记录；历史异常数据必须由明确的数据维护命令处理。
- 左树仅展示 `ontol_domain_model` 的 TBox/ABox 实体层级，特征本体不进入左树。实体关系图中的实体节点负责定位、写入 URL 与刷新详情；特征本体节点不写入 `tree_id`，点击后在右侧检查器读取其详情。特征本体详情可通过“编辑”按钮打开既有编辑窗口；合同、付款等实体仍沿用左侧工具栏“编辑”入口。
- 每次详情或关系图请求必须带版本标识；选择变更、视图切换或请求失败后，旧响应不得回写当前画面。读取失败时清空画面数据并保留 URL 查询条件，供用户重试或刷新。

### 4.6 首页本体质量预检数据流

```
quality_dashboard.html（继承 base.html）
  └─► loadQualityData()
        └─► fetch('/api/v1/quality/report')
              ├─ base.html fetch 拦截器注入 Bearer token
              ├─ 200 → renderHero / renderKPIs / renderIssues / renderCharts
              ├─ 401 → 基础模板跳转 /login?redirect=...
              └─ 403 或其他异常 → 保留页面框架并呈现分析失败状态
```

- 页面显示的是 `dashboard_precheck`，标题和状态文案必须使用“本体质量预检”，不得显示为“发布通过”或正式质量门禁。
- `quality_gate.status=blocked` 时，首屏必须同时显示阻断状态与 `blocking_count`；维度问题数用于处置排序，不能替代阻断语义。
- 图表、资产统计和详情表均来自同一份质量报告。刷新操作只能重新拉取报告，不能在浏览器端重新计算评分或修改阻断结论。
- 正式发布质量门禁位于 `/governance`；首页不承载发布、审批或快照操作。

### 4.7 运行日志中心数据流

```text
runtime_logs.html（继承 base.html）
  ├─► GET /api/v1/runtime-logs/scenes      场景筛选
  ├─► GET /api/v1/runtime-logs/summary     指标统计
  ├─► GET /api/v1/runtime-logs             分页事件列表
  └─► GET /api/v1/runtime-logs/{run_id}    完整运行链路
```

- 页面只负责筛选、列表和详情展示；日志采集与脱敏不在浏览器实现。
- 请求由 `base.html` 统一注入 Bearer Token；缺少 `runtime-log:view` 时 API 返回 `403`，页面不得尝试以本地缓存绕过权限。
- 消息和 `payload_json` 作为不可信文本，使用 HTML 转义后展示；详情 JSON 使用折叠区，避免长工具参数破坏列表布局。
- 该页面位于“系统管理”，与场景定制化 iframe、聊天工作区和推理机控制台保持独立。

---

## 5. 加载顺序

### 5.1 所有页面 (base.html)

```
1. main.css / main-light.css                (主题 CSS)
2. _ontol 全局命名空间                      (会话、常量、工具)
3. 全局 fetch / XHR 拦截                    (Bearer token 注入)
4. Jinja2 导航组件                          (HTML 结构)
5. jQuery → navbar.js                       (横向菜单、项目/主题/退出)
6. FieldLabels 等共享脚本                   (字段标签与图工具)
7. 页面专属 CSS/JS
```

### 5.2 ReactFlow 页面

```
base.html 内容
  └─► ReactFlow CDN (React + ReactDOM + ReactFlow)
  └─► graph.js (GraphCRUD / GraphLineage)
  └─► graph_sidebar.js (GraphSidebar)
  └─► 页面层次 JS:
        wargame_api.js → wargame_graph.js → wargame_core.js → wargame_store.js → wargame_ui.js
        └─► sandbox_wargame.js 或 sandbox-wargame-copy-forward-chain.js
```

---

## 6. 页面间通信

| 机制 | 说明 |
|------|------|
| `window._ontol` | 全局常量/工具 (base.html) |
| `window.GraphCRUD` | 统一 API 客户端 (graph.js) |
| `window.GraphSidebar` | 侧边栏 + 边 CRUD (graph_sidebar.js) |
| `window.FieldLabels` | 字段标签服务 |
| 页面全局变量 | `selectedNode` / `selectedEdge` / `sidebarMode` / `copeModeId` 等 |
| localStorage | 聊天消息 / 用户偏好 (theme) |
| URL 参数 | `?id=` → copeModeId (副本页面) |
| URL 参数 | `/scene-chat-custom?tree_id={scene_id}` → 当前场景；iframe 内容为 `/scene-chat-custom/page?tree_id={scene_id}` |
| iframe URL 参数 | 合同智审内容页可附带 `id` / `requestid` / `loginid` / `workcode`；由页面保存至只读 `window.val`，不用于定位场景 |

---

## 7. 错误处理

- 所有 API 调用必须 `.catch()` 并 `alert()` 用户可读的错误信息
- GraphCRUD 自动 `reject(new Error(xhr.responseText))`
- 副本模式下禁止操作原始数据 (`base_only=true`)
- 原始数据页面禁止返回副本节点 (`copy_version IS NULL OR copy_version = ''`)
