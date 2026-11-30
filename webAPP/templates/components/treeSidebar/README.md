# treeSidebar — 通用左侧树组件

**类型**: 项目内部共享组件（基于 js-treeview 封装）  
**文件**: `treeSidebar.js` + `treeSidebar.css`

## 功能

封装 js-treeview 为完整的侧边栏树形导航，支持：
- 树节点渲染（含层级缩进、展开折叠）
- 点击选中高亮
- 搜索过滤
- 全部展开/折叠
- 自定义图标

## 使用

```html
<link rel="stylesheet" href="/static/components/treeview/js-treeview.css">
<link rel="stylesheet" href="/static/components/treeSidebar/treeSidebar.css?v={{ app_version }}">
<script src="/static/components/treeview/js-treeview.js"></script>
<script src="/static/components/treeSidebar/treeSidebar.js?v={{ app_version }}"></script>
```

```javascript
// 渲染左侧树
TreeSidebar.render({
    container: '#sidebar',
    data: [
        { id: '1', name: '节点1', children: [...] }
    ],
    onClick: function(node) { loadDetail(node.id); }
});
```

## 适用页面

- `/ontology-template` — 本体语义（左树右详情）
- `/domain-model` — 业务语义
- `/actor-model` — 行为主体

## 规范

- CSS 全部使用项目 CSS 变量，双主题自适应
- 依赖 js-treeview 底层渲染
- 数据格式：`{ id, name, children? }`
