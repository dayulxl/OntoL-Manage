# 通用运行日志架构

## 1. 目标

运行日志中心统一保存和分析 AI 运行过程，覆盖三类事件：

| 分类 | `category` | 记录内容 |
|---|---|---|
| 智能体步骤 | `agent` | 工具调用、工具返回和 Agent 错误 |
| 会话历史 | `chat` | 用户消息、助手最终回复和会话终态 |
| 推理机 | `reasoner` | 推理请求、SSE 步骤、推理结果和终态 |

它是面向运维、问题追踪和运行分析的通用能力，不等同于系统操作日志、登录日志、数据管道日志、更新记录或本体治理推理证据。

## 2. 边界与归属

```text
场景定制化页面 / AI 对话页       推理机控制台
          |                         |
          +----> chat_routes.py     +----> reasoning_routes.py
                        |                       |
                        +---- 采集适配调用 -----+
                                             |
                                 business/runtime_log/
                                 - 运行生命周期
                                 - 事件序列与脱敏
                                 - 查询、汇总、场景筛选
                                             |
                       ontol_runtime_run + ontol_runtime_log
                                             |
                  runtime_log_routes.py -> /runtime-logs 管理页面
```

- **采集方**只在 SSE 生命周期中调用日志服务，不能自行写 SQL、复制脱敏逻辑或拼装查询条件。
- **日志域**不依赖场景页面 DOM、具体 Agent 实现或推理机内部算法；它只接收稳定的运行与事件契约。
- **展示方**只有 `/runtime-logs`。定制化页面、AI 对话页和推理机控制台不嵌入历史日志面板。
- **治理证据链**仍由 `business/governance` 保存。它服务发布、规则和证据追溯，不能替代运行日志中心。

## 3. 数据模型

| 表 | 粒度 | 关键字段 | 用途 |
|---|---|---|---|
| `ontol_runtime_run` | 一次请求/推理运行 | `scene_id`、`chat_id`、`page_path`、`status`、`duration_ms` | 汇总、筛选和会话上下文 |
| `ontol_runtime_log` | 一条有序事件 | `run_id`、`category`、`event_type`、`status`、`sequence_no`、`payload_json` | 还原执行链路和查看详情 |

一个 `run` 可以包含多个类别的 `log`。详情查询按 `sequence_no, create_time` 还原发生顺序；列表按最新事件倒序展示。完整字段定义以 [DB_SCHEMA.md](../../DB_SCHEMA.md) 第 72、73 节为准。

## 4. 采集契约

### 4.1 对话入口

`gateway/routes/chat_routes.py` 在 `/api/v1/chat` 的 SSE 生成器中：

1. `start_run()` 创建运行及 `chat.user_message`。
   运行主记录保存 `login_user`、`org_department` 快照。公开场景聊天接口优先记录请求体中同名的可选字段；未提供时才使用有效系统身份。字段仅作为显示信息，不作为鉴权依据。
2. `record_stream_event()` 仅转换既有 Agent SSE 的 `tool_call`、`tool_result`、`error`；当工具为 `call_reasoner` 时，将返回的推理步骤展开为 `reasoner` 事件。
3. `finish_run()` 落最终回答、终态和耗时；客户端取消写入 `CANCELLED`。

### 4.2 推理机独立入口

`gateway/routes/reasoning_routes.py` 的 `/api/v1/reasoning/run` 和 `/api/v1/reasoning/walk-edge-chain` 在推理流实际被消费后：

1. `start_reasoner_run()` 创建没有伪造会话消息的 `reasoner` 运行。
2. 每个推理 SSE 事件调用 `record_reasoner_event()`。
3. `finish_reasoner_run()` 写入成功、失败或取消终态和耗时。

日志写入失败不得中断用户的对话或推理 SSE；采集方可忽略日志异常，但业务异常仍必须按原接口返回，不能被日志吞掉。

## 5. 查询、权限和页面

| API | 用途 |
|---|---|
| `GET /api/v1/runtime-logs` | 分页查询，支持场景、类别、状态、会话和运行 ID 过滤 |
| `GET /api/v1/runtime-logs/summary` | 运行次数、成功率、平均耗时和分类计数 |
| `GET /api/v1/runtime-logs/scenes` | 场景筛选选项 |
| `GET /api/v1/runtime-logs/{run_id}` | 一次运行的完整事件链路 |

所有 API 均要求 Bearer JWT 和 `runtime-log:view` 权限，`SUPER_ADMIN` 通过 `*` 获得访问权。日志含有经脱敏的聊天正文和工具数据，禁止向未授权用户提供。

页面位于 **系统管理 -> 运行日志中心**，路由为 `/runtime-logs`。它提供：场景/状态/会话筛选、三类日志标签、运行分析指标、分页列表和完整详情。详情中的消息与 JSON 数据必须按文本转义渲染，不能以 HTML 注入页面。

## 6. 数据安全与容量

- 写入前递归脱敏 `api_key`、`authorization`、`token`、`secret`、`password`、`cookie` 等字段和值。
- 限制对象深度、集合项数、文本和 JSON 长度；超限数据写入安全预览，不保存原始超长内容。
- 保留策略、归档和物理清理属于后续运维能力；当前查询一律使用 `delete_flag='0'`。
- 新增采集源时必须复用 `runtime_log_service`，并补充分类、顺序、脱敏和取消场景测试。

## 7. 变更检查

1. 对话和推理入口都能创建运行并写入正确类别。
2. 详情事件按序展示；`call_reasoner` 的子步骤不能排到后续工具事件之后。
3. 无 Token 返回 `401`，无 `runtime-log:view` 返回 `403`。
4. 定制化场景页面没有运行日志面板、菜单或 `/runtime-logs` 链接。
5. 验证 `payload_json`、用户消息和错误消息中没有未脱敏凭据。
