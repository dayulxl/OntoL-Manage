# i18n — 国际化词汇表

**类型**: 项目内部共享前端词汇数据

## 三类词汇

| 类别 | 变量名 | 中文 | 英文 | 说明 |
|------|--------|------|------|------|
| ① 页面静态数据 | `i18n_static` | `static_zh.html` | `static_en.html` | UI 标签、按钮、分页、提示等通用页面文案 |
| ② 节点数据转化 | `i18n_node` | `node_zh.html` | `node_en.html` | M_* 7 种节点类型、节点属性、推理状态(00~10) |
| ③ 关系数据转换 | `i18n_edge` | `edge_zh.html` | `edge_en.html` | R_* 12 种边类型、边属性、关系术语 |

## 使用

一次性加载三类：

```html
{% include "components/i18n/i18n_vocab.html" %}

<!-- 页面静态 -->
<button>{{ i18n_static.save }}</button>

<!-- 节点类型 -->
<span>{{ i18n_node.M_ENTITY }}</span>
<span>{{ i18n_node.precondition }}</span>

<!-- 关系类型 -->
<span>{{ i18n_edge.R_CONTAINS }}</span>
<span>{{ i18n_edge.condition }}</span>
```

也可单独加载某一类：

```html
{% include "components/i18n/static_zh.html" %}
{% include "components/i18n/node_zh.html" %}
{% include "components/i18n/edge_zh.html" %}
```

## 规范

- 键值统一用英文 key（如 `save` / `M_ENTITY` / `R_CONTAINS`）
- 值按语言分别维护（zh / en 两文件同步）
- 新增词汇时对应 *_zh.html 和 *_en.html 同步添加
