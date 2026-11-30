# CRUD 函数命名规范（强制 — 全项目统一）

**所有业务域的 service 层增删改查函数必须使用以下 5 个动词，不可自造。**
前端 `Sys.Grid` 封装自动适配此约定，只需传一个 `url`。

---

## 1. 标准命名

| 动词 | 函数签名 | HTTP | URL | 返回 |
|------|------|:--:|------|------|
| `list` | `list_xxx(keyword="", page=1, page_size=20) -> dict` | GET | `/{resource}` | `{rows, total, page, page_size}` |
| `get` | `get_xxx(id: str) -> dict` | GET | `/{resource}/{id}` | 完整记录，不存在抛 `ValueError` |
| `create` | `create_xxx(data: dict) -> dict` | POST | `/{resource}` | 完整记录 |
| `update` | `update_xxx(id: str, data: dict) -> dict` | PUT | `/{resource}/{id}` | 完整记录 |
| `delete` | `delete_xxx(id: str) -> bool` | DELETE | `/{resource}/{id}` | `True` |

## 2. 示例

```python
# ✅ 正确 — 全项目所有业务域统一
def list_roles(keyword="", page=1, page_size=20) -> dict
def get_role(role_id: str) -> dict
def create_role(data: dict) -> dict
def update_role(role_id: str, data: dict) -> dict
def delete_role(role_id: str) -> bool
```

## 3. 禁止

```python
# ❌ 禁止 — 不一致的动词
def query_xxx()          # query      → list
def find_xxx_by_id(id)   # find       → get
def add_xxx(data)        # add        → create
def modify_xxx(id, d)    # modify     → update
def remove_xxx(id)       # remove     → delete
def save_xxx(data)       # save       → create/update 不区分
```

## 4. 前端自动适配

```javascript
// Sys.Grid 只需传一个 url，CRUD 自动映射
Sys.Grid.init({
    url: '/api/v1/sys/roles',
    container: '#grid',
    columns: [...],
    formFields: [...],
});

// 内部自动：
//   GET    /api/v1/sys/roles?page=0&page_size=20   → list_roles()
//   GET    /api/v1/sys/roles/{id}                   → get_role()
//   POST   /api/v1/sys/roles                        → create_role()
//   PUT    /api/v1/sys/roles/{id}                   → update_role()
//   DELETE /api/v1/sys/roles/{id}                   → delete_role()
```
