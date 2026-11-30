# FormModal — 通用表单弹窗

> 所有页面的新增/修改弹出表单统一使用本组件。  
> JSON 声明式配置，jQuery + CSS 变量，内置校验引擎，双主题自适应。

## 快速开始

```html
<!-- 页面头部引入 CSS -->
<link rel="stylesheet" href="/static/components/formModal/formModal.css?v={{ app_version }}">

<!-- 页面底部引入 JS（jQuery 之后） -->
<script src="/static/components/formModal/formModal.js?v={{ app_version }}"></script>
```

**最简单调用**：

```javascript
FormModal.open({
    title: '新增项目',
    url: '/api/v1/projects',
    fields: [
        { key: 'name', label: '名称', required: true },
        { key: 'code', label: '编码' }
    ],
    rules: {
        name: { required: true, message: '名称不能为空' }
    },
    onSuccess: function() { doList(); }  // 保存后刷新列表
});
```

---

## 参数速查

| 参数 | 类型 | 默认值 | 说明 |
|------|------|:--:|------|
| `title` | `string` | — | 弹窗标题 |
| `url` | `string` | — | 提交地址（与 `onSubmit` 二选一） |
| `method` | `string` | `POST` | 新增用 POST；编辑模式自动改 `PUT url/id` |
| `fields` | `Array` | — | 字段定义 |
| `rules` | `Object` | — | 校验规则 |
| `data` | `Object` | — | 预填数据。有 `id` 字段 → 编辑模式，无 → 新增模式 |
| `width` | `number` | `520` | 弹窗最大宽度 (px) |
| `onSubmit` | `Function` | — | 自定义提交 `function(data, isEdit)`，可返回 Promise |
| `onSuccess` | `Function` | — | url 模式成功回调 `function(response, data, isEdit)` |
| `onError` | `Function` | — | url 模式失败回调 `function(xhr, data, isEdit)` |
| `onClose` | `Function` | — | 弹窗关闭回调 |

---

## fields 字段类型

| type | 说明 | 额外属性 |
|------|------|----------|
| `text` | 单行输入框（默认） | `placeholder`, `maxlength`, `readonly` |
| `textarea` | 多行文本 | `rows`, `placeholder` |
| `select` | 下拉框 | `options: [{value, label}]` |
| `password` | 密码框 | `placeholder` |
| `number` | 数字输入 | `min`, `max`, `step`, `placeholder` |
| `switch` | 开关按钮 | — |
| `readonly` | 只读文字展示 | `value` |
| `hidden` | 隐藏域 | `value` |

每个字段通用属性：`key`（必填）、`label`、`required`、`value`

```javascript
fields: [
    { key: 'name',  label: '名称',  type: 'text',     placeholder: '输入名称', required: true },
    { key: 'desc',  label: '描述',  type: 'textarea', rows: 3 },
    { key: 'type',  label: '类型',  type: 'select',   options: [{value:'A',label:'类型A'},{value:'B',label:'类型B'}] },
    { key: 'count', label: '数量',  type: 'number',   min: 0, max: 9999 },
    { key: 'enable',label: '启用',  type: 'switch' },
    { key: 'extra', label: '备注',  type: 'readonly', value: '系统自动生成' },
    { key: '_token',                 type: 'hidden',   value: 'csrf...' }
]
```

---

## rules 校验规则

| 规则 | 适用类型 | 说明 |
|------|---------|------|
| `required` | 全部 | `true` = 必填 |
| `minlength` | text/textarea/password | 最小字符数 |
| `maxlength` | text/textarea/password | 最大字符数 |
| `min` | number | 最小值 |
| `max` | number | 最大值 |
| `pattern` | text | 正则匹配 |
| `validate` | 全部 | 自定义校验 `function(val, allData)` → `true` 或错误字符串 |
| `message` | — | 校验失败提示文案 |

```javascript
rules: {
    name: { required: true, minlength: 2, maxlength: 50, message: '名称 2~50 字' },
    url:  { pattern: /^(bolt|https?|jdbc)/, message: '须以 bolt/http/jdbc 开头' },
    port: { min: 1, max: 65535, message: '端口 1~65535' },
    data: { validate: function(val) { try { JSON.parse(val); return true; } catch(e) { return 'JSON 格式错误'; } } }
}
```

---

## 两种调用方式

### ① URL 模式（推荐 — 组件内部 AJAX）

```javascript
FormModal.open({
    title: '新增数据源',
    url: '/api/v1/datamanage/datasources',  // POST 新增 / PUT 编辑
    fields: [
        { key: 'name', label: '名称', required: true },
        { key: 'url_path', label: '连接地址' }
    ],
    rules: { name: { required: true, message: '名称不能为空' } },
    onSuccess: function(resp) { console.log('成功', resp); },
    onError:   function(xhr)  { alert('请求失败'); }
});
```

### ② 自定义模式

```javascript
FormModal.open({
    title: '特殊操作',
    fields: [ ... ],
    onSubmit: function(data, isEdit) {
        // 自定义提交逻辑
        return $.ajax({
            url: '/api/v1/special',
            method: 'POST',
            data: JSON.stringify(data)
        });
    }
});
```

---

## 新增 vs 编辑

同一个弹窗、同一组 fields 配置，靠 `data` 里有无 `id` 判断：

| 场景 | data | 按钮文字 | 请求方式 |
|------|------|:--:|:--:|
| 新增 | `{ name: '' }` | **保存** | `POST /api/...` |
| 编辑 | `{ id: 1, name: 'x' }` | **更新** | `PUT /api/.../id` |

```javascript
// 编辑 — 从 API 取数据
dmGet('/datasources/' + id).then(function(data) {
    FormModal.open({
        title: '编辑数据源',
        url: '/api/v1/datamanage/datasources',
        fields: dsFields,
        data: data,   // 有 id → 编辑模式
        onSuccess: refreshList
    });
});
```

---

## 行为规范（强制）

| 规则 | 说明 |
|------|------|
| 不可点击蒙层关闭 | 弹窗不绑蒙层 click 事件 |
| 必须有取消按钮 | 底部始终有「取消」（或「关闭」）按钮 |
| Escape 键可以关闭 | 键盘操作，辅助无障碍 |
| 提交时防重复 | 按钮进入 loading 态，禁止二次点击 |
| 校验失败聚焦 | 自动聚焦第一个报错字段 |
| 打开时聚焦 | 自动聚焦第一个可输入字段 |
| 不滚动穿透 | `position: fixed` 遮罩，body 无额外处理 |

---

## 项目规范的 CSS 变量

组件全部使用项目 CSS 变量，自动适配黑夜/白天主题：

| 变量 | 用途 |
|------|------|
| `--bg-modal` | 弹窗背景 |
| `--bg-input` | 输入框背景 |
| `--bg-card` | 按钮背景 |
| `--bg-sidebar` | — |
| `--text` | 正文颜色 |
| `--text-dim` | 次要文字 |
| `--accent` | 主题色 |
| `--border` | 边框 |
| `--primary-glow` | — |

---

## 禁止事项

- ❌ 在弹窗中点击蒙层关闭
- ❌ 不提供取消/关闭按钮
- ❌ 新增和编辑各写一套弹窗代码
- ❌ 内联手写弹窗 HTML/校验逻辑（已有本组件）
- ❌ 硬编码颜色值（必须用 CSS 变量）
