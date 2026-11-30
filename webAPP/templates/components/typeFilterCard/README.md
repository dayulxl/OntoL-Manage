# typeFilterCard — 本体类型筛选卡片

**类型**: 项目内部共享组件  
**文件**: `typeFilterCard.js` + `typeFilterCard.css`

## 功能

通用的本体分类筛选 + 颜色图例组件，三个图编辑页面共用。

## 使用

已在 `base.html` 全局加载：

```html
<script src="/static/components/typeFilterCard/typeFilterCard.js?v={{ app_version }}"></script>
```

### API

| API | 签名 | 用途 |
|------|------|------|
| `_ontol.TypeFilter.M_TYPE_COLORS` | `{ M_ENTITY: '#f59e0b', ... }` (11 种) | 本体类型 → 颜色映射 |
| `_ontol.TypeFilter.create(opts)` | → `TypeFilter` 实例 | 创建筛选面板 |
| `_ontol.TypeFilter.loadFromNodes(filter, nodeData, url?)` | → Promise | 从节点统计加载类型列表 |
| `_ontol.TypeFilter.createOntoFilter(opts)` | → `{filter, loadFromNodes}` | 一步创建筛选器 |
| `_ontol.TypeFilter.renderColorLegend(containerId, labelNames?)` | void | 渲染颜色图例下拉 |

### 示例

```javascript
// 一步创建本体类型筛选 + 颜色图例
var onto = _ontol.TypeFilter.createOntoFilter({
    containerId: 'filterPanel',
    title: '本体类型',
    onChange: function(activeTypes) {
        loadData({ ont_type: activeTypes.join(',') });
    }
});

// 从图节点数据加载统计
await onto.loadFromNodes(onto.filter, nodeList);

_ontol.TypeFilter.renderColorLegend('colorLegend');
```

## 适用页面

- `/ontology` — 本体建模原型模式
- `/sandbox-wargame` — 沙盘推演

## 规范

- 三页共用，修改此文件即可全局生效，不得在各页面内联
- CSS 全部使用项目 CSS 变量
- 新增本体类型时需同步更新 `M_TYPE_COLORS` 常量
