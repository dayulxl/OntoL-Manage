# DB_seed_graph_data — 图数据库种子数据规范

> **定位**: 定义 Memgraph 图数据库种子数据的文件格式、字段约定和导入机制。种子数据文件位于 `scripts/seed_production.py`，提供系统的图数据初始化能力。

**版本**: 1.2.0 | **更新**: 2026-07-23

**主题**: 节点 Label 映射 + 必填字段 + 关系类型体系 + 级联链边序 + 时间戳规范 + 导入机制

---

## 1. 三层业务数据体系中的位置

```
┌─ SQLite ontol_model (本体模板) ──── 种子数据在 sqlite_db.py::seed_default_data()
├─ SQLite ontol_domain_model (业务模板) ── 种子数据在 scripts/seed_domain_models.py
└─ Memgraph 图数据库 (业务实例) ─────── 种子数据在 scripts/seed_production.py  ← 本文档
```

图种子数据是三层数据体系的**最底层——具体业务实例**，按本体级联链构建：
`M_ENTITY → M_SCENE → M_ACTOR → M_QUALITY → M_RULE → M_BEHAVIOR → M_ENTITY (闭环)`
异常 `M_EXCEPTION` + `R_RAISES` 贯穿全程。

---

## 2. 文件结构

```
scripts/
├── seed_production.py      ← 图种子数据主文件（节点 + 边定义 + 导入逻辑）
├── seed_domain_models.py   ← SQLite 领域模板种子（不属本文档范围）
└── ...
```

`seed_production.py` 包含三个核心部分：

| 部分 | 变量名 | 类型 | 说明 |
|------|--------|------|------|
| 时间戳 | `NOW` | `int` | Unix 时间戳，所有节点 `create_time`/`update_time` 共用 |
| 节点定义 | `NODES` | `list[dict]` | 图节点数据，每条 dict 为一个节点 |
| 边定义 | `EDGES` | `list[tuple]` | 图边数据，每条 tuple 为 `(源name, 目标name, 边类型, 属性dict)` |
| 导入函数 | `main()` | `async` | 连接驱动 → 批量建节点 → 按 name 映射 ID → 批量建边 |

---

## 3. 节点规范

### 3.1 节点 Label 映射

节点的 `label` 字段决定 Memgraph 中的 Label，与 `ont_type` 严格对应：

| `ont_type` | `label` (Memgraph Label) | 说明 |
|------------|--------------------------|------|
| `M_ENTITY` | `Entity` | 实体 — 物理对象/概念对象 |
| `M_BEHAVIOR` | `Behavior` | 行为 — 动作/流程节点 |
| `M_RULE` | `Rule` | 规则 — 约束/判定逻辑 |
| `M_SCENE` | `Scene` | 场景 — 发生环境/上下文 |
| `M_ACTOR` | `Actor` | 行为对象 — 行为发起/参与者 |
| `M_QUALITY` | `Quality` | 数据质量 — 校验/度量节点 |
| `M_EXCEPTION` | `Exception` | 异常 — 告警/异常事件 |
| `M_EVENT` | `Event` | 事件 — 时间驱动节点 |
| `M_TEMPLATE` | `Template` | 模板 — 可实例化的模板 |

> **来源**: `infrastructure/graph/ontology_graph_repo.py::TYPE_TO_LABEL`

### 3.2 节点必填字段

每个节点 dict 必须包含以下 5 个基础字段：

| 字段 | 类型 | 必填 | 说明 |
|------|------|:--:|------|
| `label` | `str` | ✅ | Memgraph Label，取值见 §3.1 |
| `name` | `str` | ✅ | 节点名称，用于边引用的唯一键（种子数据导入期间） |
| `code` | `str` | ✅ | 节点编码，唯一标识 |
| `ont_type` | `str` | ✅ | 本体类型，如 `M_ENTITY`、`M_BEHAVIOR` |
| `source_type` | `str` | ✅ | 数据来源：`"0"`=大模型生成，`"1"`=数据抽取。默认 `"0"` |
| `source_desc` | `str` | | 来源描述，大模型类型等 |

### 3.3 按 ont_type 的推荐字段

#### M_ENTITY (Entity)

```python
{"label":"Entity", "name":"圆管坯", "code":"E_BILLET",
 "ont_type":"M_ENTITY",
 # 继承自 M_ROOT 的通用字段（可选，按需填写）
 "precondition_val": False,
 # 实体专属静态属性（业务自定义）
 "material":"20#钢", "diameter":"200mm", "length":"3m",
 "create_time": NOW, "update_time": NOW}
```

#### M_BEHAVIOR (Behavior)

```python
{"label":"Behavior", "name":"钢坯加热", "code":"B_HEAT",
 "ont_type":"M_BEHAVIOR",
 "precondition": "$n(\"Entity\").filter(\"[material]\").attr(\"*\")",  # DSL 前置条件
 "execution": "FUNC_HEAT_CTL",                                              # 动态函数编码
 "cost": "[{\"name\":\"天然气\",\"amount\":120,\"unit\":\"m³\"}]",      # 资源消耗 JSON
 "duration_sec": 7200,                                                 # 执行时长
 "create_time": NOW, "update_time": NOW}
```

#### M_RULE (Rule)

```python
{"label":"Rule", "name":"加热温度控制", "code":"R_TEMP",
 "ont_type":"M_RULE",
 "precondition": "$n(\"Entity\").filter(\"[temperature>=1250]\").attr(\"*\")",  # DSL 前置条件
 "effect": "sh:maxValue 1280",          # 规则效果（符号语言标注）
 "confidence": 0.95,                     # 置信度（0.01~1.00）
 "priority": 1,                          # 优先级（数值越小越优先）
 "create_time": NOW, "update_time": NOW}
```

#### M_SCENE (Scene)

```python
{"label":"Scene", "name":"加热段", "code":"S_HEAT",
 "ont_type":"M_SCENE",
 # 场景专属属性
 "target_temp":"1280℃", "heat_time":"2h",
 "create_time": NOW, "update_time": NOW}
```

#### M_ACTOR (Actor)

```python
{"label":"Actor", "name":"炉区操作员", "code":"A_FURNACE",
 "ont_type":"M_ACTOR",
 "role":"加热操作", "shift":"A班",
 "create_time": NOW, "update_time": NOW}
```

#### M_QUALITY (Quality)

```python
{"label":"Quality", "name":"出炉温度检查", "code":"Q_TEMP",
 "ont_type":"M_QUALITY",
 "check_item":"钢坯温度", "standard":"1250±30℃",
 "create_time": NOW, "update_time": NOW}
```

#### M_EXCEPTION (Exception)

**三等级异常补偿体系**：种子数据预置三个标准等级节点，覆盖 ERROR / WARNING / INFO 三种场景。

| 等级 | severity | severity_level | 图标 | 行为 |
|------|----------|:---:|------|------|
| 严重 | `error` | 1 | 🔴 | 阻断提交，必须修正后方可保存 |
| 警告 | `warning` | 2 | 🟡 | 弹窗确认，填写豁免理由后可继续 |
| 提示 | `info` | 3 | 🔵 | 仅界面展示，不限制操作 |

**种子数据**（`seed_production.py`）：

```python
# ── 异常补偿 (M_EXCEPTION) — 三个标准等级 ──
{"label":"Exception", "name":"异常补偿-严重",  "code":"EXCEPTION_ERROR",   "ont_type":"M_EXCEPTION",
"severity":"error",   "severity_level":1,
 "description":"违反强制性工程标准或存在明确安全风险",
 "action":"阻断提交，必须修正后方可保存",
 "block_submission":True, "require_fix":True, "order":1,
 "create_time":NOW, "update_time":NOW},

{"label":"Exception", "name":"异常补偿-警告",  "code":"EXCEPTION_WARNING", "ont_type":"M_EXCEPTION",
"severity":"warning", "severity_level":2,
 "description":"存在工程不合理性或潜在风险，需人工判断",
 "action":"弹窗确认，填写豁免理由后可继续",
 "block_submission":False, "require_exemption_reason":True, "order":2,
 "create_time":NOW, "update_time":NOW},

{"label":"Exception", "name":"异常补偿-提示",  "code":"EXCEPTION_INFO",    "ont_type":"M_EXCEPTION",
"severity":"info",    "severity_level":3,
 "description":"辅助性工程提示信息",
 "action":"仅界面展示，不限制操作",
 "block_submission":False, "require_fix":False, "order":3,
 "create_time":NOW, "update_time":NOW},
```

**动态属性说明**：

| 属性 | 类型 | 说明 |
|------|------|------|
| `severity` | `str` | 等级标识：`error` / `warning` / `info` |
| `severity_level` | `int` | 数值等级：1=最高阻断 / 2=需确认 / 3=仅提示 |
| `action` | `str` | 触发后的处理动作（自然语言） |
| `block_submission` | `bool` | 是否阻断后续提交 |
| `require_fix` | `bool` | 是否必须修正（ERROR=True, WARNING=False, INFO=False） |
| `require_exemption_reason` | `bool` | 是否需要填写豁免理由（仅 WARNING=True） |
| `order` | `int` | 排序序号 |

---

## 4. 边规范

### 4.1 边格式

每条边定义为 `(源节点name, 目标节点name, 边类型, 属性dict)` 的 tuple：

```python
("圆管坯", "加热段", "R_CONTAINS",
 {
  "validationType": "Strong",
  "description": "圆管坯位于加热段"})
```

### 4.2 边类型格式 (Memgraph 原生 type(r))

边的 `type` 直接作为 Memgraph 边的原生类型，统一使用裸 `R_*` 格式（10 种标准关系）。

> **推理流程**（2026-07-31）：大模型根据初始+目标节点过滤路径 → 推理机（调用 DSL 翻译器拿结果 → 根据结果修改数据状态或跳过）。所有边类型统一参与。

### 4.3 10 种关系类型 (R_*)

全部定义在 `ontol_model` 中 `ontol_type='02'` 的关系子树：

```
R_ROOT (边基底，17 个标准属性)
├─ R_CONTAINS       (BS1)  → 包含/归属
├─ R_TRIGGERS       (BS2)  → 触发/流转
├─ R_GOVERNS        (BS3)  → 约束/管辖
├─ R_RAISES         (BS4)  → 引发/抛出
├─ R_INSTANTIATES   (BS5)  → 实例化/套用
├─ R_SUBCLASS_OF    (BS6)  → 父子/继承
├─ R_SUPERCLASS_OF  (BS7)  → 超类/派生
├─ R_CALLS           (TC1) → 调用
├─ R_DEPENDS_ON      (TC2) → 依赖
├─ R_GENERATES       (AI1) → 生成
├─ R_PRODUCES        (AI2) → 产生
└─ R_VERIFIED_BY     (AI3) → 验证/差距分析
```

### 4.4 级联链边序（必须遵守）

种子数据中的边必须按本体级联链顺序编排：

| 起点 → 终点 | 边类型 | 说明 |
|------------|--------|------|
| Entity → Scene | `R_CONTAINS` | 实体存在于场景 |
| Scene → Actor | `R_CONTAINS` | 场景包含行为参与者 |
| Actor → Quality | `R_VERIFIED_BY` | 行为对象由质量指标验证 |
| Quality → Rule | `R_GOVERNS` | 规则约束质量标准 |
| Rule → Behavior | `R_GOVERNS` | 规则管辖行为 |
| Behavior → Entity | `R_PRODUCES` | 行为产出实体结果 |
| Behavior → Behavior | `R_TRIGGERS` | 工序间流转触发 |
| 任意 → Exception | `R_RAISES` | 异常贯穿全程 |

### 4.5 边必填属性

每条边至少携带以下 3 个属性（继承自 R_ROOT 标准属性集）：

| 字段 | 类型 | 必填 | 说明 |
|------|------|:--:|------|
| `validationType` | `str` | ✅ | `Strong` 强校验阻断 / `Weak` 弱校验提醒 |
| `description` | `str` | ✅ | 边语义说明（自然语言） |

R_ROOT 的 13 个标准边属性全量：

| # | 字段 | 说明 |
|---|------|------|
| 1 | `type(r)` | 边原生类型（10 种 R_* 标准关系，所有边统一参与推理） |
| 2 | `validationType` | 规则级别 (Strong/Weak) |
| 3 | `ruleId` | 规则本体 ID |
| 4 | `func` | 动态函数编码 |
| 5 | `id` | 目标本体 |
| 6 | `description` | 解释说明 |
| 7 | `synonym` | 同义词 |
| 8 | `queryVariant` | 错意词/变体词 |
| 9 | `verification_state` | 验证状态 |
| 10 | `source_type` | 数据来源：`"0"`=大模型生成，`"1"`=数据抽取 |
| 11 | `source_desc` | 来源描述（大模型类型等） |
| 12 | `confidence` | 置信度 (0.01~1.00) |
| 13 | `create_time` / `update_time` | 时间戳 (Unix int64) |

---

## 5. 时间戳规范

- **图数据库所有时间字段**使用 Unix 时间戳（int64），**禁止**字符串格式
- 种子数据中所有节点共用同一个 `NOW` 常量
- 时间戳获取：`business.tool.dateUtils.DateUtils.timestamp()`

```python
# ✅ 正确
NOW = 1752844800
"create_time": NOW

# ❌ 错误
"create_time": "2026-07-14 12:00:00"
```

---

## 6. 导入机制

### 6.1 执行方式

```bash
# 通过项目 Python 环境直接执行
$HOME/AppData/Local/pypoetry/Cache/virtualenvs/langgraph-cluster-AHI-zXgB-py3.14/Scripts/python.exe scripts/seed_production.py
```

### 6.2 导入流程

```
① async def main():
②   获取配置 (neo4j_uri/user/password)
③   创建驱动 → get_driver()
④   逐条 CREATE 节点 → 记录 {name: node_id} 映射字典
⑤   逐条 MATCH + CREATE 边 → 按 name 查找源/目标节点 ID
⑥   输出统计: N nodes, M edges
```

### 6.3 关键注意事项

- **节点按 name 唯一**：边定义中引用节点使用 `name` 字段，导入时通过内存映射 `{name: node_id}` 查找
- **非幂等**：当前实现使用 `CREATE`（非 `MERGE`），重复执行会产生重复节点
- **ID 映射在内存**：name→node_id 映射仅在单次导入过程中有效，进程结束后丢失
- **排列顺序**：NODES 必须在 EDGES 之前定义，且保证 EDGES 中引用的 name 在 NODES 中已存在

---

## 7. 设计约束

### 7.1 必须遵守

1. **节点按级联环分组**：每个工序 = 1 个完整的 Entity→Scene→Actor→Quality→Rule→Behavior→Entity 闭环，注释清晰标注
2. **边序严格**：级联环内边 + 工序间 R_TRIGGERS + 全程异常 R_RAISES，三类边分开注释
3. **name 唯一**：所有节点的 `name` 值在种子文件内全局唯一
4. **节点无 copy_version**：种子数据是原始图，不包含 `copy_version` 属性（副本节点由推理机动态创建）
5. **label 与 ont_type 一致**：`label` 必须与 `ont_type` 对应（见 §3.1 映射表）
6. **动态属性自由扩展**：除了 §3.2 的 5 个必填字段，其余属性可按业务需要自由添加

### 7.2 禁止

- ❌ 种子节点带 `copy_version` 属性
- ❌ `label` 用 `ont_type` 的值（如 `"label":"M_ENTITY"`）—— label 是纯英文单词
- ❌ 时间字段用字符串格式
- ❌ 边引用不存在的 name
- ❌ 边类型使用标记为 deprecated 的 `inference_edge` 格式

---

## 8. 变更历史

| 版本 | 日期 | 变更 |
|------|------|------|
| 1.2.0 | 2026-07-23 | 🆕 新增三个异常补偿标准等级节点 (EXCEPTION_ERROR / EXCEPTION_WARNING / EXCEPTION_INFO) |
| 1.0.0 | 2026-07-21 | 🆕 初始版本：节点/边规范、Label 映射、级联链边序、导入机制、设计约束 |
