# 用户-角色-权限体系

**定位**: 系统认证 & RBAC 权限模块说明文档  
**数据表**: `ontol_sys.db` 中 6 张核心表  
**粒度**: 按钮级权限控制

---

## 1. 数据模型

```
┌──────────────┐     ┌──────────────────┐     ┌──────────────┐
│ ontol_sys_user│────→│ontol_sys_user_role│←────│ontol_sys_role│
│              │ 1:N │                  │ N:1 │              │
│ id           │     │ user_id          │     │ id           │
│ username     │     │ role_id          │     │ code         │
│ password     │     └──────────────────┘     │ name         │
│ email        │                              └──────┬───────┘
│ phone        │                                     │
│ status       │                              ┌──────┴───────────┐
│ theme        │                              │ontol_sys_role_perm│
│ lang         │                              │                  │
└──────────────┘                              │ role_id          │
                                              │ permission_id    │
                                              └──────┬───────────┘
                                                     │
                                              ┌──────┴───────────┐
                                              │ontol_sys_permission
                                              │                  │
                                              │ id               │
                                              │ code             │
                                              │ name             │
                                              └──────────────────┘
```

### 1.1 角色（6 种）

| code | 名称 | 状态 | 层级 |
|------|------|:--:|------|
| `SUPER_ADMIN` | 超级管理员 | 启用 | 最高 |
| `ADMIN` | 系统管理员 | 启用 | ↓ |
| `MANAGER` | 组织管理员(部门领导) | 启用 | ↓ |
| `EMPLOYEE` | 普通员工 | 启用 | ↓ |
| `AUDITOR` | 审计员 | 启用 | |
| `GUEST` | 访客 | **禁用** | 独立 |

层级链: `SUPER_ADMIN > ADMIN > MANAGER > EMPLOYEE`

### 1.2 权限（8 种）

| code | 名称 | 模块 |
|------|------|------|
| `user:add` | 创建用户 | 用户管理 |
| `user:edit` | 编辑用户 | 用户管理 |
| `user:delete` | 删除用户 | 用户管理 |
| `role:view` | 查看角色 | 角色管理 |
| `role:assign` | 分配角色 | 角色管理 |
| `org:view` | 查看组织 | 组织管理 |
| `log:view` | 查看日志 | 日志 |
| `data:export` | 数据导出 | 数据 |

---

## 2. 登录流程

```
POST /api/v1/sys/auth/login { username, password }
       │
       ├─ user_repo.find_user_by_username()     → 查用户
       ├─ verify_password()                     → 验证密码
       ├─ user_repo.get_user_role_codes()       → 查角色 codes
       ├─ user_repo.get_user_permission_codes() → 查权限 codes
       ├─ create_token()                        → 签发 JWT
       └─ return { token, user }
```

### 2.1 返回值结构

```json
{
    "token": "eyJhbGciOiJIUzI1NiIs...",
    "user": {
        "id": "U001",
        "username": "admin",
        "email": "admin@ontol.local",
        "phone": null,
        "org_id": null,
        "status": 1,
        "is_system": true,
        "theme": "00",
        "lang": "zh_CN",
        "roles": ["SUPER_ADMIN"],
        "permissions": ["user:add", "user:edit", ...],
        "create_time": "2026-07-15T06:41:41Z"
    }
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | string | UUID 或固定 ID |
| `username` | string | 用户名 |
| `email` | string\|null | 邮箱 |
| `phone` | string\|null | 手机号 |
| `org_id` | string\|null | 组织 ID |
| `status` | number | `1`=启用, `0`=禁用 |
| `is_system` | boolean | 是否系统预设 |
| `theme` | string | `00`=黑夜, `01`=白天 |
| `lang` | string | `zh_CN` / `en_US` |
| `roles` | string[] | 角色 code 列表 |
| `permissions` | string[] | 权限 code 列表 |
| `create_time` | string | ISO 8601 格式 |

### 2.2 JWT Payload

```json
{
    "sub": "U001",
    "name": "admin",
    "iat": "2026-07-26T07:20:41Z",
    "exp": "2026-07-27T07:20:41Z"
}
```

- 算法: HS256
- 默认过期: 8 小时
- 密钥: `config/.env` 中 `JWT_SECRET`

---

## 3. 鉴权中间件

`gateway/middleware/auth.py` — 每个 `/api/` 请求自动拦截：

```
请求 → 白名单? → 放行(anonymous)
    → 提取 Authorization: Bearer <token>
    → verify_token() → 失败 → 401
    → load_permissions() → Redis 缓存 10min / 降级查 DB
    → 注入 request_context { user_id, username, permissions }
    → 下游路由
```

白名单: `/login`, `/static/*`, `/api/v1/sys/auth/login`, `/api/v1/data-type-constants`

---

## 4. 前端

### 4.1 存储

登录成功后，返回值整体存入 `localStorage`：

```
localStorage.ontol_session = JSON.stringify({ token, user })
```

### 4.2 读取

```javascript
// 全局可用（base.html 初始化）
window._ontol.getToken()        // → "eyJhbGciOi..."
window._ontol.getUser()         // → { id, username, roles, permissions, ... }
window._ontol.canDo('user:add') // → true/false
```

### 4.3 按钮级权限控制（强制）

**HTML 属性声明式控制，一行 JS 不用写。**

```html
<!-- 加 data-perm 即可，无权限自动隐藏 -->
<button data-perm="user:add" onclick="doAdd()">新增用户</button>
<button data-perm="user:edit" onclick="doEdit()">编辑</button>
<button data-perm="user:delete" onclick="doDel()">删除</button>
<a data-perm="data:export" href="/api/v1/export">导出</a>
```

**运行原理**：
- `base.html` 全局 `MutationObserver` 监听 DOM 变更
- 页面加载 + 每次动态插入元素 → 自动扫描 `[data-perm]`
- 调用 `_ontol.canDo(code)` → 无权限 → `$(el).hide()`
- SUPER_ADMIN 自动全部放行（不查 DB，不依赖 `permissions` 数组）

**规范**：

| 规则 | 说明 |
|------|------|
| 格式 | `resource:action`，如 `user:add` / `sys.roles:view` / `data:export` |
| 不控制 | 不写 `data-perm` → 所有角色可见 |
| 动态生效 | AJAX/Grid.js 动态插入的按钮也自动扫描（MutationObserver） |
| 禁止 JS 判断 | 禁止在页面 JS 中写 `if (_ontol.canDo(...))` — 用 `data-perm` 声明式即可 |

### 4.4 Token 自动注入

`base.html` 全局拦截 `fetch` + `XMLHttpRequest`，所有 `/api/` 请求自动带 `Authorization: Bearer <token>`。Grid.js、jQuery `$.ajax`、原生 `fetch` 全部覆盖，页面无需手动传 token。

---

## 5. 角色-权限边界

| 权限 | SUPER_ADMIN | ADMIN | MANAGER | EMPLOYEE | AUDITOR | GUEST |
|------|:--:|:--:|:--:|:--:|:--:|:--:|
| `user:add/edit/delete` | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| `user:view` | ✅ | ✅ | ✅(本部门) | ❌ | ✅ | ❌ |
| `role:view/assign` | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| `org:view` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| `log:view` | ✅ | ✅ | ❌ | ❌ | ✅ | ❌ |
| `data:export` | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |

### 5.1 SUPER_ADMIN 特许规则（强制）

**SUPER_ADMIN 不受任何权限控制。** 这是系统级硬编码规则。

判断依据：用户 `roles` 数组中包含 `"SUPER_ADMIN"`。
**不依赖**：`ontol_sys_role_permission` 表有无数据 — 即使该表为空，SUPER_ADMIN 仍拥有全部权限。

| 层 | 文件/位置 | 规则 |
|------|------|------|
| 前端按钮 | `base.html` → `_ontol.canDo()` | `"SUPER_ADMIN" in roles` → 直接 `return true`，所有 `[data-perm]` 不隐藏 |
| 前端菜单 | `base.html` → `MutationObserver` | 同上 `canDo`，自动放行 |
| 登录 | `auth_service.authenticate()` | `permissions = ["*"]` |
| API 鉴权 | `auth_service.load_permissions()` | 中间件 `return ["*"]`，不查 DB/Redis |

**原则**：

1. **后端直接返回 `["*"]`** — 不查 `role_permission` 表，避免"超级管理员没配权限导致空数组"
2. **前端 `canDo` 只认 code** — SUPER_ADMIN 自动放行，不依赖 `permissions` 数组内容
3. **不写补偿代码** — 如果发现 SUPER_ADMIN 权限不全，先检查上述 3 处逻辑，而不是在 `role_permission` 表里补数据

### 5.2 安全约束

1. **权限 code 判断，不硬编码角色名** — 用 `canDo('user:add')`，不用 `if role === 'SUPER_ADMIN'`
2. **SUPER_ADMIN 全放行** — `canDo()` 对 `roles` 含 `SUPER_ADMIN` 的用户直接返回 `true`
3. **权限变更后清除缓存** — `invalidate_permission_cache(user_id)` → Redis 缓存失效
4. **API 端不重复鉴权** — 中间件已注入 `permissions`，路由从 `request_context` 取
5. **前端权限仅 UI 控制** — 真正安全在 API 层（`permissions` 注入到 `request_context`），前端 `canDo` 是 UX 优化

---

## 6. 文件索引

| 文件 | 职责 |
|------|------|
| `business/security/auth_service.py` | 密码哈希、JWT 签发/验证、登录校验、权限缓存 |
| `business/security/sys_service.py` | RBAC 业务服务（用户/角色/权限 CRUD + 校验） |
| `infrastructure/db/user_repo.py` | 用户/角色/权限数据查询（sync，DB 直读） |
| `infrastructure/db/sys_repo.py` | RBAC 14 张表完整 CRUD |
| `gateway/middleware/auth.py` | JWT 鉴权中间件 → request_context 注入 |
| `gateway/routes/sys_routes.py` | `/api/v1/sys/auth/*` + RBAC CRUD 路由 |
| `webAPP/sys/sys.js` | 前端 Sys.* 命名空间 |
| `webAPP/templates/base.html` | `window._ontol` 全局 session API |
