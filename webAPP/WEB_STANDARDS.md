# WebAPP 前端统一规范

> **适用范围**: `webAPP/` 目录下所有 HTML 模板、CSS、JS 文件。新增/修改时必须遵守。
> **更新日期**: 2026-10-12

---

## 目录

1. [目录结构](#1-目录结构)
2. [CSS 变量体系](#2-css-变量体系)
3. [黑白主题双模](#3-黑白主题双模)
4. [响应式布局](#4-响应式布局)
5. [字体与字号](#5-字体与字号)
6. [HTML 模板规范](#6-html-模板规范)
7. [JS 代码规范](#7-js-代码规范)
8. [第三方组件引入](#8-第三方组件引入)
9. [版本号规范](#9-版本号规范)
10. [命名全链路一致](#10-命名全链路一致)
11. [检查清单](#11-检查清单)

---

## 1. 目录结构

```
webAPP/
├── templates/
│   ├── base.html                        # 全局基模板（所有页面继承）
│   ├── pages/                           # HTML 页面（25+ 页）
│   │   ├── chat.html
│   │   ├── datamanage.html
│   │   ├── project_manage.html
│   │   └── ...
│   ├── components/                      # 第三方库 / 共享组件（自托管，零 CDN）
│   │   ├── navbar.html                  # 导航栏组件（Jinja2 include）
│   │   ├── graph_sidebar.html           # 图编辑器侧边栏
│   │   ├── chat_right_panel.html        # 右侧 AI 对话面板
│   │   ├── jquery/                      # jQuery
│   │   ├── alpine/                      # Alpine.js
│   │   ├── reactFlow/                   # ReactFlow v11
│   │   ├── treeview/                    # js-treeview
│   │   ├── treeSidebar/                 # 通用左侧树组件
│   │   ├── typeFilterCard/              # 本体分类筛选卡片
│   │   ├── grid/                        # Grid.js 表格
│   │   ├── i18n/                        # 国际化词汇表
│   │   ├── FrappeCharts/                # 图表库
│   │   ├── picocss/                     # Pico.css
│   │   └── chatRightPanel/             # AI 面板 CSS
│   └── js/                              # 页面独立 JS（每个页面 ≤1 个文件）
│       ├── chat.js
│       ├── wargame_api.js
│       ├── wargame_store.js
│       ├── wargame_graph.js
│       ├── wargame_core.js
│       ├── wargame_ui.js
│       ├── sandbox_wargame.js
│       └── sandbox-wargame-copy-forward-chain.js
├── static/
│   ├── css/
│   │   ├── main.css                     # 黑夜主题基础样式
│   │   └── main-light.css               # 白天主题（默认覆盖样式）
│   └── js/
│       ├── ontology-constants.js         # 全局常量
│       └── graph-layout.js              # 有向图布局引擎
├── sys/                                 # 系统管理 JS（/static/sys/sys.js）
│   └── sys.js                           # 命名空间 Sys.*
└── tool/                                # 前端工具 JS（/static/tool/）
    └── fieldLabelService.js             # 字段标签 code→中文名
```

### 1.1 关键约定

| 规则 | 说明 |
|------|------|
| **零构建** | 不引入 npm/webpack/vite，原始文件直接放 components/ 下 |
| **自托管** | 所有第三方库本地存放，零外网 CDN 依赖 |
| **JS 拆分** | 内联 JS 超过 30 行 → 抽到 `templates/js/<page>.js` |
| **页面独享** | 每个页面一个 JS 文件，不共享。共用的放 `static/js/` 或 `tool/` |
| **禁止 Jinja2 在 JS** | JS 文件不可包含 `{{ }}` 模板语法，数据从 DOM `data-*` 或 API 获取 |

---

## 2. CSS 变量体系

### 2.1 可用变量（16 个）

> **硬禁止**：任何页面 CSS 中禁止硬编码背景色/文字色，必须用以下 CSS 变量。

| 变量 | 黑夜（main.css） | 白天（main-light.css） | 用途 |
|:------|:------|:------|:------|
| `--primary` / `--accent` | `#00d4ff` 青蓝 | `#2563eb` 蓝 | 主题色 |
| `--primary-glow` | `rgba(0,212,255,0.3)` | `rgba(37,99,235,0.2)` | 发光阴影 |
| `--bg-deep` | `#04081a` | `#ffffff` | 最深背景 |
| `--bg-mid` | `#080c20` | `#f1f5f9` | body 背景 |
| `--bg-card` | `rgba(8,12,32,0.88)` | `rgba(255,255,255,0.98)` | 卡片/节点背景 |
| `--bg-layout` | `rgba(8,12,32,0.96)` | `#f8fafc` | 页面布局背景 |
| `--bg-modal` | `rgba(8,12,32,0.98)` | `#ffffff` | 弹窗背景 |
| `--bg-toolbar` | `rgba(10,15,40,0.92)` | `#ffffff` | 工具栏背景 |
| `--bg-input` | `rgba(10,15,40,0.8)` | `#ffffff` | 输入框背景 |
| `--bg-sidebar` | `rgba(10,15,40,0.96)` | `#f1f5f9` | 侧边栏背景 |
| `--text` / `--text-hard` | `#e8ecf4` | `#111827` | 正文颜色 |
| `--text-dim` | `#8892b0` | `#64748b` | 次要文字 |
| `--border` | `rgba(0,212,255,0.15)` | `rgba(148,163,184,0.35)` | 边框 |
| `--border-glow` | `rgba(0,212,255,0.35)` | `rgba(37,99,235,0.35)` | 发光边框 |

### 2.2 允许硬编码的情况

| 类型 | 颜色 | 示例 |
|------|------|------|
| 品牌色/主题色 | 无（用变量） | — |
| 语义色 | `#22c55e` 成功/绿, `#ef4444` 错误/红, `#f59e0b` 警告/黄, `#7c3aed` accent2/紫 | 状态标签、错误提示 |
| ReactFlow 节点边框色 | 半透明覆盖在 `var(--bg-card)` 上 | `#f59e0b` M_ENTITY 边框 |

### 2.3 自查命令

```bash
grep -rn "background.*#0[0-9a-f]" webAPP/templates/pages/ --include="*.html"
# 结果必须为空（品牌色/语义色除外）
```

---

## 3. 黑白主题双模

### 3.1 工作原理

```
黑夜        → main.css 始终加载
白天（默认） → main-light.css 通过 <link id="themeCss"> 加载
            → disabled=true  → 黑夜
            → disabled=false → 白天（覆盖黑夜变量）
```

### 3.2 使用方式

```html
<!-- base.html 已处理，页面无需额外引入 -->
<link rel="stylesheet" href="/static/css/main.css?v=...">
<link id="themeCss" rel="stylesheet" href="/static/css/main-light.css?v=...">
```

```javascript
// 切换主题
function toggleTheme() {
    var el = document.getElementById('themeCss');
    var isDark = el.disabled;
    el.disabled = !isDark; // false=白天生效, true=黑夜
    // 持久化: PUT /api/v1/sys/users/{id} body={theme: isDark?'01':'00'}
}
```

### 3.3 要求

| 规则 | 说明 |
|------|------|
| 所有页面必须兼容双主题 | 使用 CSS 变量，不硬编码颜色 |
| 用户偏好持久化 | `ontol_sys_user.theme` — `00`=黑夜, `01`=白天 |
| 默认主题 | 新用户和无偏好会话使用白天；已保存的主题继续生效 |
| 登录页例外 | `/login` 不参与主题切换（未登录无偏好） |

不继承 `base.html` 的场景独立页在 `<head>` 中依次加载 `main.css`、已启用的 `main-light.css` 和一次 `scene_chat_test_theme.js`。脚本读取 `ontol_session.user.theme`；值为 `00` 时在页面内容渲染前禁用浅色样式，避免首屏闪烁。页面底部不再重复加载主题脚本。

---

## 4. 响应式布局

### 4.1 断点标准（4 级）

| 断点 | 屏幕 | 布局 |
|:--:|------|------|
| `≥1400px` | 桌面大屏 | 4 列 / 侧栏展开 / 常规间距 |
| `1000-1400px` | 桌面小屏 | 3 列 / 侧栏可折叠 |
| `640-1000px` | 平板 | 2 列 / 侧栏隐藏或顶部 tabs |
| `<640px` | 手机 | 1 列 / 堆叠布局 / 放大触控区 |

### 4.2 媒体查询模板

```css
@media (max-width: 1400px) { /* 3列 / 侧栏收窄 */ }
@media (max-width: 1000px) { /* 2列 / 侧栏折叠 */ }
@media (max-width: 640px)  { /* 1列 / 全栈堆叠 */ }
```

### 4.3 布局模式

| 页面类型 | 布局方案 | 自适应策略 |
|---------|---------|-----------|
| **卡片列表** | `repeat(auto-fill, minmax(320px, 1fr))` grid | 自适应列数 |
| **表格列表** | `overflow-x: auto` 包裹 `<table>` | 小屏横向滚动 |
| **画布编辑器** | `flex` 侧栏 + flex:1 画布 | <1000 侧栏隐藏 |
| **左树右表** | `flex` 左 260px + 右 flex:1 | <1000 左侧折叠 |
| **居中卡片** | `max-width: 480px; margin: auto` | 小屏 `max-width: 100%` |
| **仪表板** | `grid` 多卡片 + KPI 行 `flex-wrap` | 自适应换行 |

### 4.4 组件尺寸约束

| 元素 | 最小尺寸 | 说明 |
|------|:--:|------|
| 按钮 | `padding` ≥ `0.3rem 0.7rem`, 高度 ≥ 32px | 移动端触控 |
| 输入框 | 高度 ≥ 34px, 字号 ≥ 16px | 防止 iOS 自动缩放 |
| 弹窗 | `width: 540px; max-width: 92vw; max-height: 85vh` | 不溢出 |
| 页面最小高度 | 随导航栏实际高度计算 | 导航栏最小 60px，窄屏或多项时可换行，禁止假设固定 60px |
| 桌面内边距 | `padding: 1.5rem 2rem` | |
| 平板内边距 | `padding: 1.2rem 1.5rem` | |
| 手机内边距 | `padding: 1rem` | |

### 4.5 组件 CSS 示例

**卡片**：
```css
.card-grid { display: grid; gap: 1rem; }
.card { min-height: 170px; padding: 1.3rem 1.4rem; }
@media (max-width: 640px) { .card { padding: 1rem; min-height: auto; } }
```

**表格**：
```css
.table-wrap { overflow-x: auto; border-radius: 8px; }
.table th, .table td { white-space: nowrap; }
```

**弹窗**：
```css
.modal { width: 540px; max-width: 92vw; max-height: 85vh; overflow-y: auto; }
@media (max-width: 640px) { .modal { width: auto; margin: 0.5rem; } }
```

**工具栏**：
```css
.toolbar { display: flex; gap: 0.6rem; flex-wrap: wrap; }
@media (max-width: 640px) {
  .toolbar input { flex: 1; min-width: 0; }
  .toolbar .btn { white-space: nowrap; }
}
```

### 4.6 功能页面覆盖

```css
/* 功能页面必须覆盖 base.html 的 container 限制 */
.container { max-width: none !important; margin: 0 !important; padding: 0 !important; }
footer { display: none; }
```

---

## 5. 字体与字号

### 5.1 全局字体

```css
body { font-family: Arial, sans-serif; }
```

| 约束 | 说明 |
|------|------|
| 全局字体 | `Arial, sans-serif` |
| 代码/等宽 | `"SF Mono", "Fira Code", monospace` |
| 禁止 | 各页面内联 `font-family` 覆盖全局字体 |

### 5.2 字号层级

| 层级 | 桌面 | 平板/手机 | 说明 |
|------|:--:|:--:|------|
| 页面标题 | `1.1rem` | 同 | |
| 卡片标题 | `0.95rem` | 同 | |
| 正文/描述 | `0.78rem` | 同 | |
| 表格单元格 | `0.8rem` | 同 | |
| 元信息/meta | `0.73rem` | 同 | |
| 按钮文字 | `0.72rem` | 同 | |
| 标签/徽章 | `0.7rem` | 同 | |
| 辅助/脚注 | `0.68rem` | 同 | |

> **原则**：移动端不缩小字号（均已足够小），只调整布局。

---

## 6. HTML 模板规范

### 6.1 页面结构

```html
{% extends "base.html" %}
{% block title %}页面标题 — OntoL{% endblock %}

{% block extra_head %}
<style>
    /* 页面私有样式 */
    /* 禁止硬编码颜色，使用 CSS 变量 */
</style>
{% endblock %}

{% block content %}
<div class="page-wrap">
    <!-- 页面内容 -->
</div>
{% endblock %}

{% block extra_scripts %}
<script src="/static/pages-js/页面名.js"></script>
<!-- 或内联 JS（≤30 行） -->
{% endblock %}
```

### 6.2 表单规范

| 规则 | 说明 |
|------|------|
| **新增/编辑同窗** | 新增和编辑共用同一个弹窗，通过有/无 ID 判断模式 |
| **ID 不展示** | 表单禁止展示 id 输入框，`id` 由后端 `uuid.uuid4().hex[:16]` 生成 |
| **必填标注** | 必填字段 label 后加 `<span style="color:#ef4444">*</span>` |

### 6.3 按钮布局

| 规则 | 说明 |
|------|------|
| 主要操作 | 放在内容区顶部工具栏 |
| 编辑/删除 | 列表行右侧或卡片右上角 |
| 无快捷键 | 按钮必须有可见文字，不含隐藏快捷键 |

### 6.4 HTML 属性转义

```javascript
// 动态内容嵌入 HTML 属性时转义 & < > "，防止截断
function escHtml(s) {
    s = '' + (s || '');
    return s.replace(/&/g,'&amp;').replace(/</g,'&lt;')
            .replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}
```

### 6.5 弹窗规范（强制）

| 规则 | 说明 |
|------|------|
| **禁止点击蒙层关闭** | 弹窗不允许点击背景遮罩/滑动关闭 |
| **必须有关闭按钮** | 弹窗内必须有一个明确的关闭按钮（× 或「取消」「关闭」） |
| **关闭方式唯一** | 仅通过点击关闭按钮关闭弹窗，不可通过点击外部区域关闭 |

**CSS 实现**：
```css
.mdl { display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.6); z-index: 2000; justify-content: center; align-items: center; }
.mdl.on { display: flex; }
```

**JS 实现**：
```javascript
// ❌ 禁止：点击蒙层关闭
modal.addEventListener('click', e => { if (e.target === modal) modal.remove(); });

// ✅ 正确：仅关闭按钮关闭
function closeMdl() { document.getElementById('pmMdl').classList.remove('on'); }
// 蒙层不绑 click 事件，或绑了也不处理关闭
```

**关闭按钮示例**：
```html
<div class="mdl-acts">
    <button class="btn" onclick="closeMdl()">取消</button>
    <button class="btn btn-pri" onclick="doSave()">保存</button>
</div>
```

> **注意**：Escape 键可以保留关闭（辅助无障碍），但这是键盘操作，不是滑动/点击蒙层。

```javascript
// 动态内容嵌入 HTML 属性时转义 & < > "，防止截断
function escHtml(s) {
    s = '' + (s || '');
    return s.replace(/&/g,'&amp;').replace(/</g,'&lt;')
            .replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}
```

---

## 7. JS 代码规范

### 7.1 全局命名空间 `_ontol`

```javascript
// base.html 已初始化，所有页面直接使用
window._ontol.getToken()       // 获取 JWT token
window._ontol.getUser()        // 获取当前用户
window._ontol.saveUser(patch)  // 更新用户信息
window._ontol.dataTypeLabels   // 字段类型编码→中文标签
window._ontol.statusLabels     // 状态编码→中文标签
window._ontol.loadAllConstants() // 从后端刷新常量
```

### 7.2 全局 fetch 拦截

```javascript
// base.html 已配置：所有 /api/ 请求自动注入 Authorization: Bearer <token>
// 页面无需手动传 token
// 如果页面自己传了 Authorization 头，全局拦截不会覆盖
```

### 7.3 Sys 命名空间

```javascript
// 系统管理通用 JS → /static/sys/sys.js
// 命名空间 Sys.*，所有 sys 页面引用 <script src="/static/sys/sys.js">

Sys.Util     // 工具函数
Sys.Auth     // 认证
Sys.Menu     // 菜单
Sys.User     // 用户
Sys.Role     // 角色
Sys.Perm     // 权限
Sys.Dept     // 部门
Sys.RoleGroup // 角色组
Sys.Log      // 日志
Sys.Can      // 权限检查 → Sys.Can.do('user:add') / Sys.Can.guard('user:add', '#btn')
```

### 7.4 jQuery DOM 操作（强制）

| 操作 | ✅ jQuery | ❌ 原生 |
|------|----------|--------|
| 查 | `$('#id')` / `$('.cls')` | `document.getElementById` |
| 改 | `$(el).text(x)` / `.html(x)` / `.css('k','v')` | `el.innerText = x` |
| 类 | `$(el).addClass('c')` / `.removeClass('c')` | `el.classList.add` |
| 事件 | `$(el).on('click', fn)` | `el.addEventListener` |
| 请求 | `$.ajax({url, method, data, success})` | `fetch()` |

### 7.5 变量与注释

| 规则 | 示例 |
|------|------|
| 变量命名 | `chat_id` 对话ID, `currentChatId` 当前对话模块变量 |
| 全局变量检查 | 声明前 grep 确认无同名：`grep -rn "^var \|^let \|^const " webAPP/templates/js/` |
| 函数检查 | 同名函数检查：`grep -rn "^function \|^async function " webAPP/templates/js/` |
| 注释 | 函数前 docstring，变量前行注释，循环前注释遍历目标 |

### 7.6 共享代码优先（强制）

已抽象的共享函数/组件，只改共享文件，禁止回退为各页面内联代码。

| 共享模块 | 位置 | 覆盖页面 |
|---------|------|---------|
| `GraphSidebar.*` | `webAPP/static/js/graph_sidebar.js` | ontology, view-model, sandbox-wargame |
| `FieldLabels.*` | `webAPP/tool/fieldLabelService.js` | 全局 |
| `TypeFilter` / `createOntoFilter` | `webAPP/templates/components/typeFilterCard/` | ontology, sandbox-wargame |
| `Sys.*` | `webAPP/sys/sys.js` | 所有 sys 页面 |

### 7.6a 对话 Markdown 统一渲染（强制）

AI 对话、场景对话及后续新增聊天页，统一使用
`webAPP/templates/js/chat_message_renderer.js` 暴露的 `window.ChatMessageRenderer.render(text)`。

```javascript
// 正确：共享组件先转义不可信输入，再输出受限 Markdown HTML。
$content.addClass('ai-markdown').html(window.ChatMessageRenderer.render(messageText));

// 禁止：模型、用户或外部接口返回值直接进入 HTML。
$content.html(messageText);
```

页面必须先加载 `chat_message_renderer.js`，再加载自己的聊天脚本。共享组件负责代码块复制、表格横向滚动和基础样式；各页面不得维护第二套 Markdown 正则、样式或复制事件。

### 7.7 按钮权限控制（强制）

**HTML 属性声明式，一行 JS 不用写。** `base.html` 已内置 `MutationObserver` 全自动扫描。

```html
<!-- 加 data-perm 即可，无权限自动隐藏 -->
<button data-perm="user:add" onclick="doAdd()">新增用户</button>
<button data-perm="user:edit" onclick="doEdit()">编辑</button>
<button data-perm="user:delete" onclick="doDel()">删除</button>
<a data-perm="data:export" href="/export">导出</a>
```

**运行原理**：
1. 页面加载 → `$(function() { _ontol.guardPerms(); })` 扫描所有 `[data-perm]`
2. `MutationObserver` 持续监听 — AJAX 返回、Grid.js 渲染、弹窗打开后动态插入的元素自动再扫描
3. `_ontol.canDo(code)` → 无权限 → `$(el).hide()`
4. SUPER_ADMIN 全部放行（不查 DB，不依赖 `permissions` 数组）

**规范**：

| 规则 | 说明 |
|------|------|
| 格式 | `resource:action`，如 `user:add` / `sys.roles:view` / `data:export` |
| 无控制 | 不写 `data-perm` → 所有角色可见 |
| 动态生效 | 无需在页面 JS 中重复调用 `guardPerms()`（MutationObserver 自动处理） |
| **禁止手写** | ❌ `if (_ontol.canDo('user:add')) { $('#btn').show(); }` — 用 `data-perm` 声明式即可 |

### 7.8 SUPER_ADMIN 特许规则

**超级管理员不受任何权限控制。** 这是在代码层面硬编码的特许规则，不依赖 `role_permission` 表。

> SUPER_ADMIN 角色 code = `"SUPER_ADMIN"`，存在用户 `roles` 数组中。

| 层 | 位置 | 规则 |
|------|------|------|
| 前端 | `base.html` `_ontol.canDo()` | `"SUPER_ADMIN" in roles` → 直接 `return true` |
| 前端 | `base.html` `_ontol.guardPerms()` | `canDo` 返回 true → 所有 `[data-perm]` 按钮不隐藏 |
| 后端 | `auth_service.authenticate()` | 登录时 `permissions = ["*"]` |
| 后端 | `auth_service.load_permissions()` | 鉴权中间件 `return ["*"]` |

**原则**：
1. 仅判断 `SUPER_ADMIN` 角色码，不查 `role_permission` 关联表
2. `permissions` 返回 `["*"]`，无需补种任何 DB 数据
3. 新加的页面/按钮/API 自动全通，零迁移成本

### 7.9 后端 CRUD 命名规范

> 详见 [docs/crud-naming-convention.md](../docs/crud-naming-convention.md)。

---

## 8. 第三方组件引入

> 详见 [docs/component-plugin-standard.md](../docs/component-plugin-standard.md)

| 规则 | 说明 |
|------|------|
| **路径** | `webAPP/templates/components/<组件名>/` |
| **挂载** | `app.mount("/static/components", ...)` 统一挂载 |
| **引用** | `url_for('static-components', path='组件名/文件名')` 或 `/static/components/...` |
| **零构建** | 不引入 npm/webpack，直接放原始文件 |
| **自包含** | 独立目录，不跨组件引用 |

### 8.1 组件开发原则（强制）

1. **配置即用，不让调用方多写函数** — 组件对外暴露简洁的配置式 API，调用方只传 JSON 配置，组件内部闭环：渲染、校验、提交、loading、关闭。调用方不写 if/else、不拼 HTML、不自建校验、不写补偿函数
2. **抽取通用函数，不写业务补偿** — 跨页面出现的工具函数（`escHtml` HTML 转义、AJAX 封装、格式化等）必须抽到公共模块，禁止各页面各自定义一遍。组件要足够丰富，让调用方"想补偿都找不到理由"
3. **内置常见场景** — 新增/编辑自动切换、提交 loading 态、校验失败聚焦、Esc 关闭等由组件内部消化，调用方一行不写
4. **字段驱动，非 HTML 驱动** — 调用方声明 `fields: [{key, label, type, ...}]`，组件自动渲染表单 DOM，禁止让调用方手写 `<input>` 标签
5. **校验内置** — 组件内置全部校验能力，调用方只声明规则，不写校验 if-else
6. **双主题透明** — CSS 全部使用项目变量，主题切换自动适配
7. **目录自包含** — 每个组件独立目录：`README.md` + JS + CSS

**示例** — 调用方视角：

```javascript
// ✅ 配置式（符合规范）— 3 个配置块搞定
FormModal.open({
    title: '新增数据源',
    url: '/api/v1/datasources',
    fields: [ ... ],
    rules: { ... },
    onSuccess: refreshList
});
```

**反例** — 调用方承担过多：

```javascript
// ❌ 调用方自己拼 HTML、写校验、处理 loading、绑事件
function showMyModal() {
    var html = '<div>...' + esc(data.name) + '...</div>';
    modal.innerHTML = html;
    document.getElementById('save').onclick = function() {
        var v = document.getElementById('name').value;
        if (!v) { alert('必填'); return; }
        this.innerHTML = '保存中...';
        fetch(...).then(...);
    };
}
```

### 8.2 已有组件

| 组件 | 目录 | 用途 |
|------|------|------|
| jQuery | `jquery/` | DOM 操作 |
| ReactFlow v11 | `reactFlow/` | 图编辑器 |
| Alpine.js | `alpine/` | 轻量响应式（task_manager/task_flow） |
| js-treeview | `treeview/` | 树形导航 |
| treeSidebar | `treeSidebar/` | 通用左侧树 |
| typeFilterCard | `typeFilterCard/` | 本体分类筛选 + 颜色图例 |
| Grid.js | `grid/` | 表格 |
| FrappeCharts | `FrappeCharts/` | 图表 |
| Pico.css | `picocss/` | 轻量 CSS 框架 |
| i18n | `i18n/` | 国际化词汇表 |
| chatRightPanel | `chatRightPanel/` | AI 对话面板 CSS |
| formModal | `formModal/` | 通用表单弹窗（JSON 驱动） |

---

## 9. 版本号规范

```python
# config/.env
APP_VERSION=4.9.13
```

```html
<!-- 所有静态资源引用带版本号 -->
<link rel="stylesheet" href="/static/css/main.css?v={{ app_version }}">
<script src="/static/components/typeFilterCard/typeFilterCard.js?v={{ app_version }}"></script>
```

> **禁止**手写 `?v=2` 等固定数字。发版时改 `.env` 一行即可。

---

## 10. 命名全链路一致

**全链路以数据库列名/表名为准（强制）。**

| 层 | 命名 | 示例 |
|------|------|------|
| SQLite 列名 | `snake_case` | `attr_data_type`, `create_user`, `ontol_domain_attr` |
| 后端 API JSON key | 同列名 | `attr_data_type`, `create_user` |
| 后端 dict key | 同列名 | `attr_data_type`, `create_user` |
| 前端 JS 变量/属性 | 同列名 | `attr_data_type`, `create_user` |

> **禁止**三端各起一套名字。数据库是唯一标准。

---

## 11. 检查清单

### 11.1 新建页面必查

| # | 检查项 | 标准 |
|---|--------|------|
| 1 | 继承 base.html | `{% extends "base.html" %}` |
| 2 | 全宽覆盖 | `.container { max-width: none !important }` |
| 3 | CSS 变量 | 无硬编码背景色/文字色 |
| 4 | 4 级断点 | `@media (max-width: 1400/1000/640px)` |
| 5 | 弹窗不溢出 | `max-width: 92vw; max-height: 85vh` |
| 6 | 触控尺寸 | 按钮高度 ≥ 32px, 输入框 ≥ 34px |
| 7 | 无硬编码宽度 | 用 `%`/`vw`/`flex`/`grid`，禁止 `width: 1200px` |
| 8 | jQuery 操作 DOM | 禁止 `document.getElementById` 等原生写法 |
| 9 | HTML 属性转义 | 动态内容用 `escHtml()` |
| 10 | 弹窗不可滑动关闭 | 禁止点击蒙层关闭，必须有关闭按钮 |
| 11 | 新增/编辑同窗 | 一个弹窗，通过 ID 判断模式 |
| 12 | ID 不展示 | 表单禁止 id 输入框 |
| 13 | JS 不内嵌 Jinja2 | JS 文件不含 `{{ }}` |
| 14 | 版本号引用 | 静态资源带 `?v={{ app_version }}` |
| 15 | 权限按钮 | 敏感操作按钮加 `data-perm="resource:action"` |
| 16 | 聊天消息 | 使用 `ChatMessageRenderer.render()`，不直接将不可信文本写入 `.html()` / `innerHTML` |

### 11.2 提交前自查

```bash
# 1. 无硬编码颜色
grep -rn "background.*#0[0-9a-f]" webAPP/templates/pages/ --include="*.html"

# 2. 无驼峰 SQLite 列名（仅检查 python 文件）
grep -rn "createTime\|updateTime\|createUser\|updateUser" business/ infrastructure/ gateway/ --include="*.py"

# 3. 无裸 fetch（应走 Sys.* 或 dmGet/dmPost 封装）
grep -rn "fetch(" webAPP/templates/pages/ --include="*.html"
```

---

## 12. 存量页面改造优先级

| 优先级 | 页面 | 状态 |
|--------|------|------|
| P0 | 任务管理 `/tasks` | ✅ 已符合 |
| P0 | 任务编排 `/task-flow` | ✅ 已符合 |
| P1 | 用户管理 `/sys/users` | 待改造 |
| P1 | 角色/权限/菜单/部门等 sys 页面 | 待改造 |
| P1 | AI 对话 `/chat` | 待改造 |
| P2 | 数据管理 `/datamanage` | 待改造 |
| P2 | 项目管理 `/project-manage` | 待改造 |
| P2 | 其他 | 逐页评估 |

---

## 13. 相关文档

| 文档 | 内容 |
|------|------|
| [ARCHITECTURE.md](../ARCHITECTURE.md) | 系统整体架构 |
| [docs/js-split-spec.md](../docs/js-split-spec.md) | JS 文件拆分规范 |
| [docs/component-plugin-standard.md](../docs/component-plugin-standard.md) | 组件引入规范 |
| [docs/field-data-type-standard.md](../docs/field-data-type-standard.md) | 字段类型编码 |
| [PRODUCT_VERSION.md](../PRODUCT_VERSION.md) | 产品版本历史 |
