# chatRightPanel — 通用右侧 AI 对话面板 CSS

**类型**: 项目内部共享样式  
**文件**: `chatRightPanel.css`

## 使用

```html
<link rel="stylesheet" href="/static/components/chatRightPanel/chatRightPanel.css?v={{ app_version }}">
```

配合 `chat_right_panel.html`（Jinja2 include）使用：

```html
{% include "components/chat_right_panel.html" %}
```

```javascript
// 开关面板
$('#chatPanel').toggleClass('open');
```

## 适用页面

- `/ontology` — 本体建模（ReactFlow + 右侧 AI 对话面板）

## 规范

- 全部使用 CSS 变量（`var(--bg-*)` / `var(--text)` / `var(--border)`）
- 双主题自动适配
- 面板默认宽度 380px，移动端全屏
