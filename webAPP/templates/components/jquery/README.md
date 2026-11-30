# jQuery — DOM 操作库

**来源**: jquery.com · MIT License  
**版本**: 本地自托管，零 CDN 依赖

## 文件

| 文件 | 说明 |
|------|------|
| `jquery.min.js` | 核心库 |

## 使用

已在 `base.html` 全局加载，所有页面无需额外引入：

```html
<!-- base.html 已包含 -->
<script src="/static/components/jquery/jquery.min.js"></script>
```

### 项目中强制使用 jQuery（DOM 操作规范）

| 操作 | ✅ jQuery | ❌ 禁止原生 |
|------|----------|------------|
| 查元素 | `$('#id')` / `$('.cls')` | `document.getElementById` |
| 改内容 | `$(el).text(x)` / `.html(x)` | `el.innerText` |
| 改样式 | `$(el).css('k','v')` | `el.style.k = 'v'` |
| 改类名 | `$(el).addClass('c')` / `.removeClass('c')` | `el.classList` |
| 事件 | `$(el).on('click', fn)` | `el.addEventListener` |
| 请求 | `$.ajax({url, method, data, success})` | `fetch()` (允许) |

## 禁止

- ❌ 不得引入 CDN 外部链接
- ❌ 不得升级不兼容的主版本（jQuery 2.x/3.x API 稳定）
