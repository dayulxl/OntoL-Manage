# 侧边栏属性展示分组规范

> 版本 1.0 · 2026-07-19 · 适用页面：`/ontology` `/view-model` `/sandbox-wargame`

## 分组模型

侧边栏展示节点/边属性时，统一按三层分组渲染。**分组逻辑集中在 `graph_sidebar.js`，三个页面只调 API，不各自实现。**

```
┌──────────────────────────────────────────┐
│  BasicProps    基础属性    只读 · 始终展开  │  id / name / code / type / 时间 / 源→目标
├──────────────────────────────────────────┤
│  ontoProps     本体属性    只读 · 默认折叠  │  ontol_model_attr (attr_mapping='00') 继承字段
├──────────────────────────────────────────┤
│  DynamicProps  动态属性   可编辑 · 始终展开  │  用户自定义 / 推理产出 / 不在上两层的一切
└──────────────────────────────────────────┘
```

## 分组变量名

三个分组在 JS 中统一使用以下变量名：

| 变量名 | 含义 | 数据来源 | 可编辑 |
|--------|------|----------|:------:|
| `basicProps` | 基础属性 | 图 DB 内置 / 系统写入 | ❌ |
| `ontoProps` | 本体属性 | `GET /api/v1/ontology-models/{id}/inherited-fields` | ❌ |
| `dynamicProps` | 动态属性 | 用户添加 / 推理写入 / 不在上两层 | ✅ |

```js
// classifyProps() 返回格式
{
  basicProps:   { id, name, code, ... },       // key 名单固定
  ontoProps:    { precondition, func, ... },    // key 名单 = 本体继承链字段 code 集合
  dynamicProps: { 装机容量, 燃料类型, ... }       // 剩余全部
}
```

## 各层 key 集合定义

### BasicProps — key 名单硬编码在 `graph_sidebar.js`

```js
// 节点
const NODE_BASIC_KEYS = ['id', 'name', 'code', 'ont_type',
                         'create_time', 'update_time', 'graph_id', 'copy_version'];

// 边
const EDGE_BASIC_KEYS = ['id', 'type', 'source_id', 'target_id',
                         'create_time', 'update_time', 'graph_id', 'copy_version'];
```

基本展示不逐 key 列 `input`，用紧凑信息卡片渲染。

### ontoProps — key 名单从本体表动态取

```js
// 缓存结构: { "M_ENTITY": Set("precondition","execution","cost",...) }
const _ontoKeysCache = {};

async function getOntoKeys(modelId) {
  if (_ontoKeysCache[modelId]) return _ontoKeysCache[modelId];
  const resp = await fetch(`/api/v1/ontology-models/${modelId}/inherited-fields`);
  const fields = (await resp.json()).fields || [];
  _ontoKeysCache[modelId] = new Set(fields.map(f => f.code));
  return _ontoKeysCache[modelId];
}
```

节点传 `n.ont_type`（如 `M_ENTITY`），边传 `'R_ROOT'`。

### DynamicProps — 剩余属性

`dynamicProps = 全量 flatProps — basicProps.keys — ontoProps.keys`

## graph_sidebar.js 对外 API

```js
// ── 常量 ──
GraphSidebar.NODE_BASIC_KEYS    // string[]
GraphSidebar.EDGE_BASIC_KEYS    // string[]

// ── 分组（纯函数，无 DOM）──
GraphSidebar.classifyProps(flatProps, basicKeys, ontoKeySet)
  // → { basicProps: {}, ontoProps: {}, dynamicProps: {} }

// ── 渲染（有 DOM 副作用）──
GraphSidebar.renderBasicInfo(container, basicProps, mode)
  // mode='node': id/name/code/type/时间
  // mode='edge': id/源→目标/时间

GraphSidebar.renderOntoProps(container, ontoProps)
  // <details><summary>🔧 本体属性 (N项)</summary>...</details>

GraphSidebar.renderDynamicProps(container, dynamicProps, isEditable)
  // 可编辑表格 or 只读表格

// ── 收集编辑结果 ──
GraphSidebar.collectDynamicProps(container) → {}
  // 从 .prop-edit input 收集 key-value

// ── 兼容旧名（deprecated，过渡期保留）──
GraphSidebar.getTechKeys(modelId)  // → 同 getOntoKeys
```

## 页面调用模式

三个页面统一为以下模式，不再各自写分组逻辑：

```js
// renderSidebar() 中，点击节点时：
if (sidebarMode === 'view' && selectedNode) {
  const props = selectedNode.data?.props || {};
  const ontType = props.ont_type || '';
  const ontoKeys = await GraphSidebar.getOntoKeys(ontType);
  const { basicProps, ontoProps, dynamicProps } =
    GraphSidebar.classifyProps(props, GraphSidebar.NODE_BASIC_KEYS, ontoKeys);

  GraphSidebar.renderBasicInfo(s, basicProps, 'node');
  GraphSidebar.renderOntoProps(s, ontoProps);
  GraphSidebar.renderDynamicProps(s, dynamicProps, !!copeModeId);
}

// 点击边时：
if (sidebarMode === 'view-edge' && selectedEdge) {
  const props = selectedEdge.data?.props || {};  // 直接读 ReactFlow data，不走额外缓存
  const ontoKeys = await GraphSidebar.getOntoKeys('R_ROOT');
  const { basicProps, ontoProps, dynamicProps } =
    GraphSidebar.classifyProps(props, GraphSidebar.EDGE_BASIC_KEYS, ontoKeys);

  GraphSidebar.renderBasicInfo(s, basicProps, 'edge');
  GraphSidebar.renderOntoProps(s, ontoProps);
  GraphSidebar.renderDynamicProps(s, dynamicProps, !!copeModeId);
}
```

## 关键规则

1. **属性只属于一层** — `classifyProps` 按 basic → onto → dynamic 顺序分配，已分配的不进下一层
2. **BasicProps key 名单是固定常量** — 不随 ont_type 变化，且包含图数据库层面的元信息
3. **ontoProps key 名单从本体表动态查** — 不同 ont_type 的本体字段不同，走继承链合并
4. **边属性直接读 `e.data.props`** — 不维护 `_edgePropsCache`，不额外缓存。ReactFlow 的 `data` 就是权威数据源
5. **三个页面不各自写分组** — 分组逻辑只在 `graph_sidebar.js`
6. **渲染顺序固定** — Basic → onto → Dynamic，从上到下

## 旧代码清理清单

| 文件 | 删除项 |
|------|--------|
| `sandbox_wargame.html` | `_edgePropsCache`、`getEdgeProps()`、`setEdgeProps()`、内联 `STandARD_EDGE_PROPS` 使用 |
| `ontology.html` | 内联 `STandARD_EDGE_PROPS`（行 992） |
| `view_model.html` | 内联 `STandARD_EDGE_PROPS`（行 992） |
| `graph_sidebar.js` | `STandARD_EDGE_PROPS`、`STandARD_EDGE_KEYS`（改为从 `getOntoKeys('R_ROOT')` 动态取） |
