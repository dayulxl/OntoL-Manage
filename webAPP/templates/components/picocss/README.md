# Pico.css — 轻量 CSS 框架

**来源**: picocss.com · MIT License  
**版本**: 本地自托管，零 CDN 依赖

## 文件

| 文件 | 说明 |
|------|------|
| `pico.min.css` | 核心样式 |

## 使用

按需引入（不全局加载）：

```html
<link rel="stylesheet" href="/static/components/picocss/pico.min.css">
```

## 适用场景

- 临时需要快速美化表单/表格的小页面
- 不推荐与项目自定义样式混用（可能冲突）

## 注意

本项目主力使用自定义 CSS 变量体系（`--bg-*` / `--text` / `--accent`），Pico.css 仅作辅助，不要依赖它实现核心页面布局。
