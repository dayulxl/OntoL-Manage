# WebAPP JS 共享组件开发规范

> **适用范围**: `webAPP/templates/js/`、`webAPP/static/js/`、`webAPP/tool/`、`webAPP/sys/` 下的共享 JS 文件。
> **更新日期**: 2026-10-11

---

## 1. 核心原则

**共享优先，禁止回退到内联。** 已抽象为通用共享组件/函数的代码，修改时只改共享文件，不允许回退为各页面内联代码。

---

## 2. 共享组件清单

### 2.1 全局级 (所有页面可用)

| 文件 | 命名空间 | 职责 |
|------|----------|------|
| `templates/js/graph.js` | `window.GraphCRUD` | 图 CRUD 统一 API 客户端 |
| `templates/js/chat_message_renderer.js` | `window.ChatMessageRenderer` | 对话消息的安全 Markdown 渲染与代码复制 |
| `static/js/graph_sidebar.js` | `window.GraphSidebar` | 节点/边详情渲染 + **边 CRUD 唯一入口** |
| `tool/fieldLabelService.js` | `window.FieldLabels` | code → 中文名映射 |
| `sys/sys.js` | `window.Sys` | RBAC 通用 JS 接口 |

### 2.1a ChatMessageRenderer - 对话 Markdown 唯一入口

所有 AI 对话页必须共用 `templates/js/chat_message_renderer.js`，不引入各页面私有的 Markdown 解析器。

```html
<script src="/static/pages-js/chat_message_renderer.js?v={{ app_version }}"></script>
<script src="/static/pages-js/your_chat.js?v={{ app_version }}"></script>
```

```javascript
// 仅组件渲染结果允许写入消息 HTML；输入可以来自模型、用户或外部接口，均按不可信文本处理。
$messageContent.html(window.ChatMessageRenderer.render(messageText));
```

| 规则 | 要求 |
|---|---|
| 加载顺序 | `chat_message_renderer.js` 必须早于所有调用 `render()` 的页面脚本 |
| 容器 | 消息内容节点使用 `ai-markdown` class，组件注入的统一样式负责排版、表格滚动和代码块 |
| 安全边界 | 禁止 `element.innerHTML = modelText`、`$(element).html(modelText)`，也禁止页面自行放行模型 HTML |
| 语法范围 | 标题、强调、列表、引用、分割线、代码、HTTP(S) 链接和表格；新增能力修改共享组件并补充验证 |
| 复制功能 | fenced code block 由组件提供复制按钮；页面不得重复绑定复制事件 |

### 2.2 页面级 (沙盘两页共享)

| 文件 | 层级 | 职责 |
|------|:--:|------|
| `js/wargame_api.js` | L1 | API 封装 / 本体类型缓存 / toFlowNode / edgesToFlow |
| `js/wargame_graph.js` | L2 | BFS 下游展开 / 有向图布局 / `_flushRender()` |
| `js/wargame_core.js` | L2 | 副本生命周期 / 推理编排 / CRUD 弹窗 |
| `js/wargame_store.js` | L3 | 全局状态 / mapState / actions |
| `js/wargame_ui.js` | L4 | 侧边栏 5 态 / 工具栏 / 节点 CRUD UI |

---

## 3. GraphSidebar — 边 CRUD 契约

`graph_sidebar.js` 是**全系统唯一**的边 CRUD 实现。所有 ReactFlow 页面的边增删改查必须通过此模块。

### 3.1 方法签名

```js
// 查看边详情
GraphSidebar.renderEdgeDetail(edge, srcName, tgtName, opts)
// opts: { afterSaveEdge, afterDeleteEdge, readOnly }

// 保存边属性 (update)
GraphSidebar.saveEdgeProps(edgeId, copeVersionId?, afterSave?)

// 删除边 (delete)
GraphSidebar.deleteEdge(edgeId, afterDeleteEdge?)

// 创建边 (create, 老式表单 — 从 #edgeSource/#edgeTarget/#edgeType 读取)
GraphSidebar.createEdge(afterCreateEdge?)

// 边上插入节点 (insert node on edge)
GraphSidebar.insertNodeOnEdge(afterInsertNode?)

// 切换到边上插节点模式
GraphSidebar.switchToInsertNode()

// 收集动态属性 (update 共用)
GraphSidebar.collectDynamicProps() → { key: value, ... }
```

### 3.2 页面协议

每个页面必须提供：

```js
/**
 * 页面级边操作刷新回调 — 全系统统一命名 _edgeRefresh。
 * GraphSidebar 的 CRUD 方法统一调此函数刷新画布。
 */
function _edgeRefresh() {
    // 根据页面类型选择刷新方式:
    // - ontology/view_model/chat: if (_lastNeighborId) { loadNeighborhood(_lastNeighborId); } else { loadAndRender(); }
    // - sandbox: _refreshGraph();
}
```

### 3.3 按钮约定

```html
<!-- 查看边详情时 (renderEdgeDetail 自动生成) -->
<button onclick="GraphSidebar.saveEdgeProps('869...').then(function(){_edgeRefresh();})">💾 保存</button>
<button onclick="GraphSidebar.deleteEdge('869...', function(){_edgeRefresh();})">删除</button>
<button onclick="GraphSidebar.switchToInsertNode()">边上插节点</button>

<!-- 老式创建边表单 (各页面硬编码) -->
<button onclick="GraphSidebar.createEdge(_edgeRefresh)">创建</button>
<button onclick="GraphSidebar.insertNodeOnEdge(_edgeRefresh)">插入</button>
```

### 3.4 禁止事项

| ❌ 禁止 | ✅ 正确 |
|---------|---------|
| 各页面定义 `saveEdgeProps()` | 共享 `GraphSidebar.saveEdgeProps` |
| 各页面定义 `deleteEdgeConfirm()` | 共享 `GraphSidebar.deleteEdge` |
| 各页面定义 `switchToInsertNode()` | 共享 `GraphSidebar.switchToInsertNode` |
| 各页面定义 `createEdge()` (老式表单) | 共享 `GraphSidebar.createEdge` |
| 各页面定义 `insertNodeOnEdge()` | 共享 `GraphSidebar.insertNodeOnEdge` |
| `onclick="fn(869266768265351168)"` (裸数字) | `onclick="fn('869266768265351168')"` (必须引号!) |

---

## 4. 雪花 ID 精度保护 (强制)

`snowflake_id` 是 18 位 int64，超过 JavaScript `Number.MAX_SAFE_INTEGER` (≈9×10¹⁵)。

| 场景 | ✅ 正确 | ❌ 错误 |
|------|---------|---------|
| HTML onclick 传参 | `onclick="fn('869266768265351168')"` (字符串) | `onclick="fn(869266768265351168)"` (裸数字→精度丢失!) |
| API 响应 | SnowflakeEncoder 自动转 string | — |
| JS 变量 | 保持 string，不转 number | `Number(id)` / `parseInt(id)` |
| ReactFlow node.id | `String(n.id)` | 裸值 |

---

## 5. 函数命名规范

### 5.1 共享函数 (static/js/, tool/, sys/)

```js
// 驼峰式，命名空间.方法名
GraphSidebar.renderNodeDetail(node, opts)
GraphSidebar.saveEdgeProps(edgeId)
FieldLabels.getName(code)
Sys.Can.do('user:add')
GraphCRUD.updateEdge(sf, props)
```

### 5.2 页面全局函数

```js
// 驼峰式，动词开头
function loadAndRender(ontType)      // 加载并渲染
function loadNeighborhood(nodeId)    // 邻域展开
function _refreshGraph()            // 私有约定: _ 前缀 = 内部使用
function _edgeRefresh()             // 边操作后刷新回调 (统一命名)
function closeSidebar()             // 关闭侧边栏
```

### 5.3 页面全局变量

```js
// 驼峰式
var selectedNode = null;           // 当前选中节点
var selectedEdge = null;           // 当前选中边
var sidebarMode = 'view';          // 侧边栏模式: view|add|edge|view-edge|insert-node|sceneManager
var copeModeId = '';               // 副本模式 ID
var _lastNeighborId = null;        // 最后一次邻域查询节点 ID
var _addEdgeNodes = [];            // 创建边表单的候选节点列表
var ontologyTypes = [];            // 本体类型缓存
```

---

## 6. 数据属性收集规范

### 6.1 节点属性 (编辑模式)

```js
// 本体属性: #ontoPropsContainer → .onto-val[data-onto-key]
// 动态属性: #dynamicPropsContainer → .dyn-prop-row → .dyn-key + .dyn-val
// 使用 GraphSidebar.collectDynamicProps()
```

### 6.2 边属性 (编辑模式)

```js
// 同节点属性: collectDynamicProps() 同时收集 #dynamicPropsContainer + #ontoPropsContainer
// 边类型: #viewEdgeType (单独读取)
```

### 6.3 老式边属性 (创建边表单)

```js
// #edgePropsContainer → .edge-prop-row → .ep-key + .ep-val
// 由 GraphSidebar.createEdge() 自动读取
```

---

## 7. 错误处理

```js
// 所有 async 函数必须 try/catch
try {
    await GraphCRUD.updateEdge(edgeId, props);
} catch (e) {
    alert('保存失败: ' + e.message);
}

// GraphCRUD 内部已处理:
// - 非 2xx → reject(new Error(xhr.responseText || xhr.statusText))
// - 网络错误 → reject(new Error(statusText))
```

---

## 8. 新增页面检查清单

1. [ ] JS 超过 30 行 → 抽到 `templates/js/<page>.js`
2. [ ] JS 文件不含 Jinja2 `{{ }}` 模板语法
3. [ ] 所有 `onclick` 中的 snowflake_id 用单引号包裹 (字符串)
4. [ ] 定义了 `_edgeRefresh()` 函数 (如果用到边 CRUD)
5. [ ] 边操作走 `GraphSidebar.*`，不在页面定义 `saveEdgeProps`/`deleteEdgeConfirm`/`createEdge`/`insertNodeOnEdge`
6. [ ] 节点操作走 `GraphCRUD.*`
7. [ ] 无重复的共享函数定义 (`grep -rn "function " *.js | sort | uniq -d`)
8. [ ] 无裸 Cypher 查询 (全部走 GraphCRUD)
9. [ ] CSS 无硬编码背景色/文字色 (用 CSS 变量)
