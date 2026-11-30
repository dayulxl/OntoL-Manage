# 路由层编写规范

## 🚫 两条红线（强制）

| 红线 | 说明 |
|------|------|
| **不允许写 SQL** | 路由函数内不得出现 `sqlite3`、`conn.execute`、`SELECT`、`INSERT`、`UPDATE`、`DELETE`、`_query_scene`、`_execute_scene` 等任何数据库操作 |
| **不允许写业务** | 路由函数内不得出现业务规则判断、数据转换、LLM 调用、文件解析等任何业务逻辑 |

> 路由只做四件事：**参数解析 → 鉴权上下文传递 → 调模块交互接口 → 格式化响应**。模块接口规则见 [module-interface-standard.md](module-interface-standard.md)。

---

## 调用链

```
路由层 gateway/routes/  →  business/<domain>/__init__.py  →  模块内部实现  →  基础设施 infrastructure/
══════════════════════     ══════════════════════════════     ════════════════     ════════════════════════════
  只做:                      只做:                        只做:
  · 参数解析 (Pydantic)      · 数据变换 (dict→tree)      · SQL 生成 + 执行
  · 调用模块接口             · 业务规则判断              · Row→dict 返回
  · HTTP 响应格式化          · 流程编排                  · 连接管理 (pool/conn)
  · HTTPException 转换       · 调用 repo 取数据           · 参数化查询防注入
```

## 路由层规则

### 必须遵守

| 规则 | 说明 |
|------|------|
| 路由职责单一 | 只做 HTTP 适配：参数、上下文、模块调用和响应映射 |
| 禁止写 SQL | 不出现 sqlite3、conn.execute、SELECT/INSERT/UPDATE/DELETE |
| 禁止调 LLM | 不出现 ChatOpenAI、invoke_llm 等 |
| 禁止文件解析 | 不出现 docx、antiword 等 |
| 禁止业务判断 | 不出现 if/else 业务规则 |
| 辅助函数仅限 HTTP 适配 | 不得承载业务规则、数据处理或流程编排 |

### 标准模板

```python
# ✅ 正确 — 只做参数、调用和格式化
@router.get("/models/{model_id}/fields")
async def get_fields(model_id: str):
    from business.ontology import get_ontology_fields
    try:
        return get_ontology_fields(model_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
```

```python
# ❌ 禁止 — 路由里写 SQL / 业务逻辑
@router.get("/models")
async def list_models():
    conn = sqlite3.connect("ontol.db")           # 不行！SQL 在路由层
    rows = conn.execute("SELECT * FROM ...")      # 不行！
    return [dict(r) for r in rows]                # 不行！数据转换在路由层
```

## Service 层规则

| 规则 | 说明 |
|------|------|
| 禁止写 SQL | sqlite3.connect / conn.execute / 拼接 SQL |
| 禁止调 HTTP | 不出现 httpx / requests / urllib |
| 通过归属模块访问数据 | 本模块持久化操作委托给 `infrastructure/`；跨模块数据通过目标模块接口获取 |
| 纯 Python 数据变换 | dict→tree、列表排序/过滤、格式转换 |

## Repo 层规则

| 规则 | 说明 |
|------|------|
| 只做 SQL 执行 | 生成参数化 SQL → 执行 → Row→dict 返回 |
| 禁止业务判断 | 不出现业务相关的 if/else |
| 禁止调 LLM | |
| 禁止抛 HTTPException | 那是路由层的职责 |

## 文件命名

| 层 | 位置 | 命名 |
|----|------|------|
| 路由 | `gateway/routes/` | `<domain>_routes.py` |
| 服务 | `business/<domain>/` | `<domain>_service.py` |
| 仓库 | `infrastructure/db/` | `<domain>_repo.py` |
