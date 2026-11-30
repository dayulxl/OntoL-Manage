# Grid.js — 表格组件

**来源**: gridjs.io · MIT License  
**版本**: 本地自托管，零 CDN 依赖

## 文件

| 文件 | 说明 |
|------|------|
| `gridjs.umd.js` | 核心 JS（UMD 格式） |
| `grid.css` | 深色主题样式 |
| `mermaid.min.css` | 亮色主题样式 |

## 使用

```html
<link rel="stylesheet" href="/static/components/grid/grid.css">
<script src="/static/components/grid/gridjs.umd.js"></script>
```

```javascript
new gridjs.Grid({
    columns: ['名称', '编码', '状态'],
    data: [
        ['项目A', 'PROJ-001', '进行中'],
        ['项目B', 'PROJ-002', '已结项']
    ],
    search: true,
    sort: true,
    pagination: { limit: 10 }
}).render(document.getElementById('table'));
```

## 适用页面

- 系统管理页面（用户/角色/权限等列表）

## 禁止

- ❌ 不得引入 CDN 外部链接
- ❌ 不得修改库源码
