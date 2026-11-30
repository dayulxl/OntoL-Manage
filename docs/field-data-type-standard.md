# 字段数据类型编码规范（强制）

`ontol_model_attr` 和 `ontol_domain_attr` 两张表的 `attr_data_type` 列统一使用以下 6 种数字编码。

## 编码表

| 编码 | 类型 | 说明 |
|------|------|------|
| `00` | TEXT | 文本/字符串 — 对应旧值 VARCHAR/STRING/TEXT/CHAR |
| `01` | INT | 整数 — 对应旧值 INTEGER/INT/BIGINT/SMALLINT/TINYINT |
| `02` | FLOAT | 浮点数 — 对应旧值 FLOAT/DOUBLE/DECIMAL/NUMBER/REAL |
| `03` | DATE | 日期 |
| `04` | DATETIME | 日期时间 — 对应旧值 TIMESTAMP |
| `05` | JSON | JSON 对象/数组 — 对应旧值 JSON |

**默认值**：`00`（TEXT），新建字段时未选类型则自动填充。

## 常量定义

```
文件：business/dynamic_constant/data_type_const.py
作用：全系统唯一入口，前后端一致
```

### 后端

| 常量/函数 | 说明 |
|-----------|------|
| `DATA_TYPE_DEFAULT = "00"` | 默认类型 |
| `DATA_TYPE_LABEL_CN` | `{"00":"文本","01":"整数",...}` 编码→中文 |
| `DATA_TYPE_CODES` | frozenset，6 个合法编码 |
| `DATA_TYPE_TO_PYTHON` | 编码→Python type/校验哨兵 |
| `get_complete_type_map()` | 合并新旧别名（graph_validate 容错用） |

```python
from business.dynamic_constant import DATA_TYPE_DEFAULT

# 新建字段默认值
data.get("data_type", DATA_TYPE_DEFAULT)
```

### 前端

```
入口：base.html → window._ontol.loadAllConstants()
API：GET /api/v1/data-type-constants → {default, attr_data_type, codes, status_labels}
```

3 个字段模板页面（ontology_template.html ×2 + domain_model.html）不再硬编码，统一通过 `var DATA_TYPE_LABEL = window._ontol.dataTypeLabels` 引用。

## 校验引擎兼容

`graph_validate.py` 的 `_TYPE_MAP` 同时接受新旧两种编码，确保存量旧数据不会因校验失败而阻断：

| 旧值 | 等价新编码 |
|------|:----------:|
| VARCHAR / STRING / TEXT / CHAR | `00` |
| INTEGER / INT / BIGINT / SMALLINT / TINYINT | `01` |
| FLOAT / DOUBLE / DECIMAL / NUMBER / REAL | `02` |
| DATE | `03` |
| DATETIME / TIMESTAMP | `04` |
| JSON | `05` |

## 前端下拉框

新建/编辑字段时，数据类型 `<select>` 固定为 6 个选项：

```
00 — 文本   01 — 整数   02 — 浮点数
03 — 日期   04 — 日期时间   05 — JSON
```

表格和详情页通过 `DATA_TYPE_LABEL[attr_data_type]` 映射显示中文标签。

## 禁止事项

- **禁止**在前端页面中硬编码 `DATA_TYPE_LABEL` 映射
- **禁止**在后端各模块各自定义类型常量，必须引用 `business/dynamic_constant/`
- **禁止**新增第 7 种编码不更新本规范

---

# 推理机状态编码规范

> 自 2026-07-21 起，cope_version_status 和 inference_state 合并为 6 种统一编码，全系统统一入口 `business/dynamic_constant/status_const.py`。

## 统一状态编码

cope_version_status（副本生命周期）和 inference_state（节点推理生命周期）合并为 6 种统一编码，全系统统一入口。

| 编码 | 中文标签 | cope 语义 | inference 语义 |
|:----:|----------|-----------|----------------|
| `00` | 待处理 | 副本刚创建待处理 | 节点已克隆等待推理 |
| `01` | 推理中 | 推理正在进行中 | — |
| `02` | 已推理 | — | 该节点所有推理步骤通过 |
| `03` | 已删除 | 副本已软删除 | — |
| `04` | 阻断 | — | precondition 失败 / 置信度不足 / Strong 阻断 |
| `05` | 推理完成 | 所有节点推理完毕 | — |

**默认值**：`00`（待处理/待推理）

### 常量

```python
from business.dynamic_constant import (
    # 统一常量（推荐使用）
    STATUS_PENDING,   # "00"
    STATUS_RUNNING,   # "01"
    STATUS_DONE,      # "02"
    STATUS_DELETED,   # "03"
    STATUS_BLOCKED,   # "04"
    STATUS_COMPLETED, # "05"
    STATUS_DEFAULT,   # "00" = STATUS_PENDING
    STATUS_LABEL_CN,  # {"00":"待处理", "01":"推理中", "02":"已推理", "03":"已删除", "04":"阻断", "05":"推理完成"}
    STATUS_CODES,     # frozenset({"00","01","02","03","04","05"})
    # 兼容旧别名（指向统一常量）
    COPE_STATUS_DEFAULT,       # → STATUS_DEFAULT
    COPE_STATUS_LABEL_CN,      # → STATUS_LABEL_CN
    INFERENCE_STATE_PENDING,    # → STATUS_PENDING
    INFERENCE_STATE_DONE,       # → STATUS_DONE
    INFERENCE_STATE_BLOCKED,    # → STATUS_BLOCKED
    INFERENCE_STATE_DEFAULT,    # → STATUS_DEFAULT
)
```

## 禁止事项

- **禁止**在推理机代码中硬编码 `"00"` `"01"` `"02"` `"03"` `"04"` `"05"`，必须引用 `status_const.py`
- **禁止**新增第 7 种状态不更新本规范
