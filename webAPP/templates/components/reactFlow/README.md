# ReactFlow v11 — 图编辑器

**来源**: reactflow.dev · MIT License  
**版本**: v11，本地自托管，零 CDN 依赖

## 文件

| 文件 | 说明 |
|------|------|
| `react.production.min.js` | React 核心（生产版本） |
| `react-dom.production.min.js` | React DOM |
| `reactflow.min.js` | ReactFlow 核心（UMD） |
| `reactflow.min.css` | ReactFlow 样式 |

## 使用

```html
<link rel="stylesheet" href="/static/components/reactFlow/reactflow.min.css">
<script src="/static/components/reactFlow/react.production.min.js"></script>
<script src="/static/components/reactFlow/react-dom.production.min.js"></script>
<script src="/static/components/reactFlow/reactflow.min.js"></script>
```

```javascript
// 浏览器环境通过 window.ReactFlow 访问
const { ReactFlow, Controls, Background } = window.ReactFlow;
```

## 适用页面

- `/ontology` — 本体建模（原型模式）
- `/view-model` — 视图模式（只读）
- `/sandbox-wargame` — 沙盘推演
- `/task-flow` — 任务编排画布

## 禁止

- ❌ 不得引入 CDN 外部链接
- ❌ 不得升级不兼容的主版本（React v18 / ReactFlow v11 锁死）
