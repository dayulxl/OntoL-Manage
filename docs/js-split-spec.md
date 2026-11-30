# 前端 JS 拆分规范（强制）

每个 `webAPP/templates/pages/` 下的 `.html` 页面，内联 JS 必须抽到 `webAPP/templates/js/` 下的同名 `.js` 文件，纯原生 JS，零构建。

## 目录结构

```
webAPP/templates/
├── pages/                          # HTML 页面
│   ├── chat.html
│   ├── sandbox_wargame.html
│   ├── ...
│   └── login.html
├── js/                             # 🆕 页面独立 JS 文件
│   ├── chat.js
│   ├── sandbox_wargame.js
│   └── ...
└── components/                     # 第三方库
    └── jquery/jquery.min.js
```

## 规则

1. **文件名** — JS 与 HTML 同名（`chat.html` → `chat.js`）
2. **零构建** — 纯原生 JS，不引入 npm/webpack/vite/TypeScript
3. **引用方式** — `<script src="/static/pages-js/chat.js"></script>`
4. **挂载** — `gateway/app.py` 已挂载 `/static/pages-js` → `webAPP/templates/js`
5. **页面独享** — 每个页面一个 JS 文件，不共享。共用的抽到 `webAPP/static/js/` 或 `webAPP/tool/`
6. **禁止 Jinja2 变量** — JS 文件不可包含 `{{ }}` 模板语法，需要的数据从 DOM `data-*` 或 API 获取

## 引入方式

```html
<!-- ✅ 正确 — 页面私有 JS -->
<script src="js/chat.js"></script>

<!-- ✅ 正确 — 全局共享 JS -->
<script src="/static/js/graph_sidebar.js"></script>
```

```html
<!-- ❌ 禁止 — 内联大段 JS（超过 30 行） -->
<script>
  // 500 行业务逻辑...
</script>
```

## 迁移步骤

1. 在 `webAPP/templates/pages/` 下新建 `js/` 目录
2. 新建 `js/<page>.js`，把 HTML 中内联 `<script>` 标签内容（不含 `<script>` 标签本身）完整搬过去
3. HTML 中删除内联 `<script>`，替换为 `<script src="js/<page>.js"></script>`
4. 确保 Jinja2 模板变量（`{{ var }}`）不进入 JS 文件——需要时改为 DOM `data-*` 属性传递
5. `gateway/app.py` 无需额外挂载——`webAPP/templates/` 已挂载为 `WebAPP` 组件（由 `page_routes.py` 的 Jinja2 模板引擎直接引用文件系统路径，不走 StaticFiles）

> **注意**：由于 `page_routes.py` 使用 Jinja2 的 `FileSystemLoader` 查找 `webAPP/templates/`，JS 文件放在该目录下的 `js/` 子目录中，模板中 `src="js/chat.js"` 作为相对路径即可被浏览器正常加载。浏览器请求 `/js/chat.js` 时由前端服务器静态文件中间件响应。

## 禁止

- ❌ 引入 npm / webpack / vite / babel / TypeScript
- ❌ JS 文件里内嵌 `{{ }}` Jinja2 变量
- ❌ 一个 JS 文件被多个 HTML 共享（共用逻辑放 `webAPP/static/js/`）
- ❌ JS 文件放在 `webAPP/templates/js/` 以外
