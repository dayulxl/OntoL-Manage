# 场景定制化页面架构

## 1. 目标与边界

定制化页面是面向正式业务对话的场景专属 UI，不是对话测试控制台。

- 一个有效场景对应一个独立 HTML 页面。
- 页面文件与场景 ID 绑定，而非通过数据库保存多套页面配置或在一个模板中切换布局。
- 各场景页面可以由 AI 编程或人工独立调整；公共对话能力和主题同步保持复用。
- 独立内容页使用受限的 `/api/v1/public/scene-chat/chat` SSE 入口，内部复用现有对话处理逻辑。
- 运行日志由通用后台能力异步采集并在“系统管理 -> 运行日志中心”查看；场景页面不承载日志列表、步骤面板或日志入口。

本能力不使用 `ontol_scene_chat_page`、`ontol_scene_chat_page_prompt` 或 `test_page_id`。

## 2. 文件与数据归属

| 资产 | 位置或来源 | 职责 |
|---|---|---|
| 场景元数据 | `ontol_model_scene` | 场景 ID、名称、编码、描述及有效状态 |
| 页面脚手架 | `business/scene_chat_test/page_scaffold.py` | 为新场景创建默认页面；不会覆盖已有文件 |
| 场景页面 | `webAPP/templates/pages/scene_chat_test_pages/{scene_id}.html` | 独立 HTML 文档和 Jinja 场景变量 |
| 壳页 | `webAPP/templates/pages/scene_chat_test_index.html` | 左侧场景选择、URL 同步、右侧 iframe 容器 |
| 壳页交互 | `webAPP/templates/js/scene_chat_test_index.js` | 加载场景、切换 iframe、维护 `?tree_id=` |
| 主题同步 | `webAPP/templates/js/scene_chat_test_theme.js` | 从 `ontol_session.user.theme` 读取主题；默认白色，保留已保存的深色偏好 |
| 对话交互 | `webAPP/templates/js/scene_custom_chat.js` | 流式请求、消息渲染、快捷任务、客户端计时和清空会话时取消请求 |
| 消息渲染 | `webAPP/templates/js/chat_message_renderer.js` | `/api_chat` 与场景页面共用的 Markdown 安全渲染和代码复制 |
| 合同数据代理 | `business/aisupport/` + `gateway/routes/aisupport_routes.py` | 同源转发用户信息与合同结构化数据，不由浏览器直连外部服务 |
| 运行日志 | `business/runtime_log/` + `/runtime-logs` | 后端采集与后台查看，不属于场景页面资产 |

页面文件是独立资产，不是数据库记录。删除场景不会删除同名 HTML，以避免误删已定制的页面；需要清理时由维护者显式确认并处理文件。

公开 URL 中只有 `tree_id` 表示当前场景。`id` 不参与场景定位，保留给其他业务参数使用；
`/scene-chat-test` 及其子路径不是兼容入口，不提供路由、重定向或别名。

## 3. 路由和渲染链路

```text
场景管理 / 定制化页面
  -> GET /scene-chat-custom?tree_id={scene_id}
     -> get_active_request_identity(): Bearer Token 优先，其次 Cookie
     -> 无有效启用账号：303 /login?redirect={同源原路径和查询参数}
  -> scene_chat_test_index.html
       -> GET /api/v1/scenes                 加载可见场景
       -> GET /scene-chat-custom/page?tree_id={scene_id}（对外免登录）
          -> 校验有效场景和同名 HTML 文件
          -> {scene_id}.html                 在右侧 iframe 内渲染
             -> POST /api/v1/public/scene-chat/chat (SSE)  传入 scene_ids=[scene_id]
```

## 3.1 合同智审页面 URL 上下文

合同智审专属页面可接收以下附加查询参数。它们不参与场景路由，页面通过 `URLSearchParams` 解析后冻结并保存为 `window.val`：

| 参数 | 业务含义 | 页面使用时机 |
|---|---|---|
| `id` | 合同 ID | 作为合同业务上下文保留 |
| `requestid` | 流程 ID | 点击“校验合同内容”时查询合同结构化数据 |
| `loginid` | 登录账号 | 作为用户业务上下文保留 |
| `workcode` | 工号 | 页面刷新时查询用户姓名和部门并显示问候 |

```text
页面刷新
  -> GET /api/v1/public/contract-assistant/user-info?workcode={workcode}
  -> “你好，{姓名}。所属部门：{部门}。”

点击“校验合同内容”
  -> POST /api/v1/public/contract-assistant/validate?requestid={requestid}
  -> 服务端查询合同结构化数据并核对 REQUESTID
  -> 独立副本中将字段和 requestid 注入“合同与合规风险”种子节点
  -> 以 02 全链路模式推演并展示校验结果
```

“合同与合规风险”属于 `M_EXCEPTION`，本场景仅在本次副本中激活该初始节点；其他异常节点仍保留推理机默认阻断规则。路径遍历完成不等于合同检查通过，校验字段没有产出结果时页面明确显示待校验状态。

同源代理在服务端访问 `https://cmstest.etransfar.com` 的 `/api/aisupport/userInfo` 和
`/api/aisupport/contractStructureData`。接口返回 `status=false` 时，页面展示其 `msg`，不会将其误报为网络不可用。
合同页使用的 `/api/v1/public/contract-assistant/*` 接口允许匿名调用；原有 `/api/v1/aisupport/*` 接口仍要求有效系统登录主体。
URL 中的工号和流程 ID 是业务定位参数，不提供访问授权；部署方需按外部流程的数据公开范围控制入口。

提交消息后，共享对话脚本立即在助手消息上显示每秒更新的“思考中 · N 秒”；合同校验任务的计时包含合同结构查询。收到首个内容事件后改为“生成中 · N 秒”，流结束后保留“用时 · N 秒”。对话请求失败时停止计时并保留中断状态；合同前置查询失败时显示通知并移除空助手消息。这里的用时是浏览器从提交到结束的总历时，不代表模型内部的思考时长。点击新对话会取消当前请求、立即恢复输入，并阻止旧请求及旧用户信息查询结果回写新会话。

`gateway/routes/page_routes.py` 是页面路由唯一入口：

| 路由 | 响应 | 规则 |
|---|---|---|
| `GET /scene-chat-custom?tree_id={scene_id}` | 壳页 | 必须携带有效系统账号的 `ontol_access_token` HttpOnly Cookie；未登录、账号停用或 Cookie 过期时 303 跳转到登录页并保留原 URL。可不带 `tree_id` 进入；脚本选中第一个已有页面文件的场景 |
| `GET /scene-chat-custom/page?tree_id={scene_id}` | 独立场景 HTML | 对外免系统登录；场景不存在、已软删除或同名文件不存在时返回 404 |

页面文件名只能使用场景 ID。路由会拒绝含路径分隔符的 ID，脚手架只接受 `[A-Za-z0-9_-]{1,64}`，避免路径穿越和模板名注入。

### 3.2 登录态与同源代理边界

`gateway.middleware.auth.get_active_request_identity(request)` 用于后台场景壳页和原有 AISupport 代理：它优先解析 `Authorization: Bearer`，否则读取 `ontol_access_token` HttpOnly Cookie，验证 JWT 后再确认账号存在且状态为启用。独立内容页不检查系统登录；其专用匿名对话接口只允许一个存在且有独立页面的场景，不接受指定推演副本。

登录成功后，`POST /api/v1/sys/auth/login` 写入路径为 `/`、`HttpOnly`、`SameSite=Lax` 的访问 Cookie；HTTPS 请求同时设置 `Secure`。登录页的 `redirect` 参数只允许当前站点的绝对路径，防止外部回跳。退出登录必须调用 `POST /api/v1/sys/auth/logout` 成功删除 Cookie 后，再清理浏览器本地会话。

本节只定义独立场景内容页、后台壳页和相关 API 的访问边界；其他 API 仍按各自鉴权规则处理。

菜单位于 `ontol_sys_menu`：系统菜单 `id=47` 的路径固定为 `/scene-chat-custom`。系统库初始化会把
场景管理下遗留的旧路径菜单收敛为一个规范菜单，合并其角色菜单关联并软删除重复项；这是持久化数据收敛，
不向浏览器暴露旧路由。

## 4. 场景生命周期

1. 场景配置页调用 `POST /api/v1/scenes` 创建场景。
2. `gateway/routes/ontology_routes.py` 写入 `ontol_model_scene` 后调用 `ensure_scene_test_page(scene_id)`。
3. 脚手架仅在 `{scene_id}.html` 不存在时写入默认页面；已有定制页面绝不覆盖。
4. 文件创建失败时，创建接口删除刚写入的场景记录并返回错误，保证新场景不会缺少页面。
5. 场景改名、改编码或改描述不改文件名，因为文件名的稳定键始终是 `id`。
6. 场景删除后，同名页面文件保留，防止删除正式定制 UI；人工复用该 ID 前必须核对并显式处理已有文件。

## 5. 场景页面开发契约

每个 `{scene_id}.html` 可以独立演进布局和业务文案，但必须保持下列集成契约：

- 使用 Jinja 上下文中的 `scene`、`model_groups`、`default_model` 和 `app_version`；不把场景 ID 写死到 JavaScript。
- 根元素提供 `data-scene-id="{{ scene.id }}"`，由 `scene_custom_chat.js` 作为 SSE 请求的场景绑定来源。
- 场景页面是独立文档，不继承 `base.html`；必须自行引入 `/static/css/main.css` 和
  `/static/css/main-light.css`，并在 `<head>` 中紧随主题样式加载一次 `scene_chat_test_theme.js`，保证首屏颜色与主应用一致。页面底部不得再次加载主题脚本。
- 使用默认对话脚本的页面必须在 `scene_custom_chat.js` 前加载 `chat_message_renderer.js`；消息内容经共享渲染器 HTML 转义后再转换 Markdown，禁止将模型原文直接写入 `innerHTML`。
- 如继续使用默认对话脚本，保留 `sceneCustomChatForm`、`sceneCustomChatHistory`、`sceneCustomChatInput`、`sceneCustomChatModel`、`sceneCustomChatSend`、`contractChatReset` 这些稳定 DOM ID，以及快捷任务的 `data-message`。
- SSE 请求体使用 `messages`、`model`、`scene_ids: [scene_id]` 和当前对话独有的 `chat_id`，发送到 `/api/v1/public/scene-chat/chat`；点击新对话时重新生成 `chat_id`。可选的 `login_user`、`org_department` 使用与运行日志接口相同的字段名，按调用方传入值记录；缺失时允许为空。
- 聊天记录区域必须可伸缩并占据剩余可用高度；消息行全宽，助手消息左对齐、用户消息右对齐，消息气泡不设最大宽度。
- 运行状态使用主题颜色变量，深浅主题下均需保持可读；异步合同查询和用户信息通知不得插入正在运行的助手消息之后。
- 禁止在页面中增加“测试结果”、提示词范围查看或其他测试控制台功能。
- 禁止在页面中增加智能体步骤、聊天历史或推理机运行日志的侧栏、抽屉、页签或跳转入口；这类信息只能在通用运行日志中心查看。

定制页面若不使用 `scene_custom_chat.js`，必须自行实现等价的匿名对话请求、SSE 解析、错误处理和上述请求契约。

## 6. 主题与 iframe

场景页面是同源 iframe，不能依赖父页面的 CSS 继承。`scene_chat_test_theme.js` 从
`localStorage` 的 `ontol_session.user.theme` 读取用户主题：缺少偏好时默认启用
`/static/css/main-light.css` 白色主题，值为 `00` 时保留 `main.css` 深色主题。主页面写入主题后，iframe 通过浏览器 `storage`
事件同步更新。

`/scene-chat-custom/page?tree_id={scene_id}` 是免登录内容页，必须提供有效的 `tree_id`；不带该参数的 `/scene-chat-custom/page` 返回参数错误。`/scene-chat-custom` 是后台壳页，仍需系统登录。

壳页由 `scene_chat_test_index.html` 控制高度和网格：左侧是可滚动场景选择，右侧 iframe 使用
`width: 100%`、`height: 100%` 填满壳页的剩余空间。独立页面自身必须以 `html, body` 和根对话
容器的 `height: 100%` 响应 iframe 可用高度。

## 7. 变更检查

修改定制化页面能力时至少检查：

1. `python -m py_compile business/scene_chat_test/page_scaffold.py gateway/routes/page_routes.py gateway/routes/ontology_routes.py`
2. `node --check webAPP/templates/js/scene_chat_test_index.js`
3. `node --check webAPP/templates/js/scene_chat_test_theme.js`
4. `node --check webAPP/templates/js/scene_custom_chat.js`
5. `node --check webAPP/templates/js/chat_message_renderer.js`
6. 打开 `/scene-chat-custom?tree_id={scene_id}`，确认 URL、iframe、黑白主题、快捷任务和 SSE 对话均正常。
7. 对合同智审页面补充 `requestid`、`loginid`、`workcode` 后，确认用户问候、合同结构化查询和校验提示均正常。
8. 执行 `pytest tests/test_scene_auth_boundaries.py -q`：确认壳页仍要求登录、内容页匿名可访问、公共对话只接受有效独立场景、原 AISupport 代理仍拒绝未认证请求。
9. 检查提交后秒数递增、首个内容到达后切换“生成中”、完成或失败后计时停止；合同结构查询期间也应计时。运行中点击新对话后，输入立即可用且旧响应不能回流。
10. 检查异步通知与运行中消息的顺序，以及深浅主题、窄屏宽度下的状态文字和消息布局。
