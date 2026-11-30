# js-treeview — 树形导航

**来源**: github.com/justinchmura/js-treeview · MIT License  
**版本**: 本地自托管，零 CDN 依赖

## 文件

| 文件 | 说明 |
|------|------|
| `js-treeview.js` | 核心 JS |
| `js-treeview.css` | 样式 |

## 使用

```html
<link rel="stylesheet" href="/static/components/treeview/js-treeview.css">
<script src="/static/components/treeview/js-treeview.js"></script>
```

```javascript
var tree = new TreeView({
    id: 'treeContainer',
    data: [
        { id: '1', name: '根节点', children: [
            { id: '2', name: '子节点' }
        ]}
    ],
    onClick: function(node) { console.log(node.id); }
});
tree.render();
```

## 适用页面

- `/ontology-template` — 本体语义
- `/domain-model` — 业务语义
- `/actor-model` — 行为主体

## 注意

项目中实际使用时通过 `treeSidebar` 组件封装，统一 API 和样式。
