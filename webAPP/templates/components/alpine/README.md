# Alpine.js — 轻量响应式框架

**来源**: alpinejs.dev · MIT License
**版本**: 本地自托管，零 CDN 依赖

## 文件

| 文件 | 说明 |
|------|------|
| `alpinejs.min.js` | 核心库（Alpine.js v3） |
| `alpineGrid.js` | 通用列表组件 — JSON 驱动，含分页/搜索/排序/操作按钮 |
| `alpineForm.js` | 通用表单组件 — JSON 驱动，内置前端校验 + 新增/编辑共用弹窗 |
| `alpineGrid.css` | 列表+表单样式 — CSS 变量驱动，自动跟随黑白主题 |

## 使用

```html
<!-- 基础库 -->
<script defer src="/static/components/alpine/alpinejs.min.js"></script>
<!-- 组件 -->
<link rel="stylesheet" href="/static/components/alpine/alpineGrid.css">
<script src="/static/components/alpine/alpineGrid.js"></script>
<script src="/static/components/alpine/alpineForm.js"></script>
```

```html
<!-- 列表 -->
<div id="myGrid"></div>
<script>
var grid = AlpineGrid.mount('#myGrid', {
  apiBase: '/api/v1/alpine/tasks',
  columns: [
    { key: 'name', label: '名称', sortable: true },
    { key: 'status', label: '状态', formatter: function(v) { return '<span>' + v + '</span>'; } },
  ],
  pagination: { pageSize: 20 },
  search: { placeholder: '搜索...', keys: ['name'] },
  actions: [
    { label: '✏', onClick: function(row) { form.open(row.id); } },
    { label: '🗑', onClick: function(row) { if(confirm('删除?')) del(row.id); }, class: 'danger' },
  ],
  toolbarButtons: [
    { label: '＋ 新建', class: 'accent', onClick: function() { form.open(); } },
  ],
});
</script>

<!-- 表单 -->
<div id="myForm"></div>
<script>
var form = AlpineForm.mount('#myForm', {
  apiBase: '/api/v1/alpine/tasks',
  fields: [
    { key: 'name', label: '名称', type: 'text', required: true,
      rules: [{ type: 'minLength', value: 2, msg: '至少 2 个字符' }] },
    { key: 'priority', label: '优先级', type: 'select',
      options: [{v:1,l:'P1'},{v:2,l:'P2'},{v:3,l:'P3'}] },
  ],
  title: { create: '新建任务', edit: '编辑任务' },
  onSaved: function(row) { grid.refresh(); },
});
</script>
```

## 扩展能力

### alpineGrid

| 扩展点 | 说明 |
|--------|------|
| `columns[].formatter(cellValue, row)` | 自定义列渲染 |
| `columns[].sortable` | 是否可排序 |
| `actions[].onClick(row)` | 行操作按钮回调 |
| `actions[].visible(row)` | 按钮条件显隐 |
| `hooks.beforeFetch(params)` | 请求前修改查询参数 |
| `hooks.afterFetch(rows)` | 请求后处理数据 |
| `hooks.onRowClick(row)` | 行点击回调 |
| `emptyTemplate()` | 自定义空状态 HTML |
| `.refresh()` | 外部调用重新拉数据 |
| `.fetch()` | 外部调用重置到第1页拉数据 |

### alpineForm

| 扩展点 | 说明 |
|--------|------|
| `fields[].type` | text / textarea / select / number / date / hidden |
| `fields[].rules[]` | 内置校验规则 |
| `fields[].validate(val, form)` | 自定义校验函数，返回 `''`=通过 |
| `fields[].visible(data)` | 字段条件显隐 |
| `fields[].options` | select 选项（数组或函数） |
| `hooks.beforeSubmit(data)` | 提交前可修改/阻断（返回 false） |
| `hooks.afterSubmit(resp)` | 提交后回调 |
| `onSaved(row)` | 保存成功后回调 |

### 内置校验规则

```js
{ key: 'name', rules: [
  { type: 'required', msg: '名称为必填' },
  { type: 'minLength', value: 2, msg: '至少 2 个字符' },
  { type: 'maxLength', value: 100, msg: '最多 100 个字符' },
  { type: 'min', value: 0, msg: '不能为负数' },
  { type: 'max', value: 9999, msg: '超过最大值' },
  { type: 'pattern', value: /^[a-zA-Z0-9_]+$/, msg: '仅允许字母数字下划线' },
  { type: 'custom', fn: function(v, form) { return v === form.code ? '名称与编码相同' : ''; } },
] }
```

## 后端 API

3 个通用端点（`/api/v1/alpine/{table}`）：

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/alpine/{table}?page=&page_size=&search=&search_keys=&order_by=&order_dir=` | 分页列表 |
| `GET` | `/alpine/{table}/{id}` | 单条（id=`_meta` 返回字段元信息） |
| `POST` | `/alpine/{table}` | 保存（body 含 `_mode`: create/update/delete） |

所有表需在 `business/alpine/alpineService.py` 的 `TABLE_REGISTRY` 中注册。

## 适用页面

- 语义转换 `/semantic-translation`
- 任意需要列表+表单的页面（替代 Grid.js）

## 禁止

- ❌ 不得用于大型 SPA 页面
- ❌ 复杂状态逻辑请拆到独立 JS 文件
