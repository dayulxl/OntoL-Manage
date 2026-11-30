# FrappeCharts — 图表库

**来源**: frappe.io/charts · MIT License  
**版本**: 本地自托管，零 CDN 依赖

## 文件

| 文件 | 说明 |
|------|------|
| `frappe-charts.min.js` | 核心 JS |
| `frappe-charts.min.css` | 样式 |

## 使用

```html
<link rel="stylesheet" href="/static/components/FrappeCharts/frappe-charts.min.css">
<script src="/static/components/FrappeCharts/frappe-charts.min.js"></script>
```

```javascript
new frappe.Chart('#chart', {
    data: { labels: ['A','B','C'], datasets: [{ values: [1,2,3] }] },
    type: 'bar',        // bar / line / pie / percentage / heatmap
    height: 200,
    colors: ['#00d4ff']
});
```

## 适用页面

- 数据质量仪表板 `/`

## 禁止

- ❌ 不得引入 CDN 外部链接
- ❌ 不得修改库源码（升级时直接替换文件）
