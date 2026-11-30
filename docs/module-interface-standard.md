# 业务模块内部交互接口规范

**版本**: 1.0.0  
**生效日期**: 2026-09-27  
**适用范围**: `business/` 下的业务模块，以及调用它们的产品内部代码。

## 1. 定义

模块内部交互接口是产品内部模块之间的 Python 调用边界，不是 HTTP/API，也不对外暴露。

每个业务模块的 `__init__.py` 是该模块唯一的交互接口管理入口：其他模块只能从这里导入能力；模块内部实现可以独立调整。`business/api/` 只保留存量兼容，不作为新增模块的统一入口。

```text
调用模块
  -> from business.<module> import <capability>
  -> business/<module>/__init__.py
  -> service / engine / internal
  -> infrastructure repository / driver abstraction
```

外部 HTTP/SSE 是 `gateway/` 的功能，和模块内部交互无关。

## 2. 模块结构

```text
business/<module>/
├── __init__.py      # 内部交互接口唯一管理入口
├── contracts.py     # 可选：跨模块命令、结果、事件
├── service.py       # 业务规则与编排
└── internal/        # 可选：私有实现
```

持久化实现仍遵循 `infrastructure/` 的仓储与驱动规范；业务模块拥有数据访问规则，不将仓储实现作为跨模块接口。

`__init__.py` 集中声明可调用能力，并建议使用 `__all__`：

```python
from business.project.project_service import create_project, get_project

__all__ = ["create_project", "get_project"]
```

## 3. 调用规则

```python
# Correct: 经目标模块的内部交互接口调用
from business.project import create_project

# Incorrect: 直接依赖目标模块实现
from business.project.project_service import create_project
```

跨模块禁止导入或访问：

- `*_service.py`、`repository.py`、`*_repo.py`、`engine.py`、`graph_ops.py`、`internal/`。
- `_` 前缀私有函数、模块缓存、全局状态。
- 目标模块拥有的数据表、图数据、缓存 Key、文件路径和数据库 driver/session。
- 本产品的 HTTP 接口。

模块内部可调用自身实现和 `infrastructure/` 抽象；其他模块需要数据或能力时，必须调用归属模块的 `__init__.py` 接口。

跨模块编排归业务归属模块所有。例如上传模块需要本体和审核能力时，由上传模块调用 `business.ontology`、`business.audit` 的接口；路由层不得承担这些顺序和判断。

## 4. 契约与升级

- 接口必须明确参数、返回值、异常和重复调用语义。
- 跨模块写操作、异步任务和事件使用 Pydantic 模型或 `TypedDict` 定义稳定结构。
- 不返回数据库行、连接对象、FastAPI 对象或其他基础设施对象。
- 删除/重命名接口，改变参数、返回字段、错误语义或同步方式，均属于破坏性变更。
- 破坏性变更必须新增版本、提供兼容包装器，或在主版本升级中统一移除。

模块升级的验收标准是：调用方不依赖实现细节时，无需修改业务逻辑即可继续运行。

## 5. 路由与数据边界

- `gateway/routes/` 只做 HTTP/SSE 参数转换、鉴权上下文、模块调用和响应映射。
- 路由层不得编排业务流程、执行 SQL/Cypher、直接访问 repository 或持有 driver/session。
- 每张业务表、图数据子域、缓存 Key、向量 collection 和文件路径必须有唯一归属模块。
- 只有归属模块定义写入、删除、缓存失效、审计和迁移规则；其他模块只调用其接口。

## 6. 检查与迁移

新增或修改模块时确认：

- [ ] `__init__.py` 明确管理可供其他模块调用的能力。
- [ ] 跨模块 import 不进入目标模块的实现文件。
- [ ] 写接口的参数、结果、异常和幂等语义明确。
- [ ] 路由层不含业务实现或基础设施直连。
- [ ] 接口变更有契约测试；破坏性变更有兼容方案。

存量代码按以下顺序迁移：补齐模块 `__init__.py` 接口，替换跨模块内部导入，将路由业务逻辑迁回归属模块，最后删除兼容路径。
