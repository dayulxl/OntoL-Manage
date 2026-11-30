# DB_seed_sqlite_data — SQLite 种子数据规范

> **定位**: 定义 SQLite 双库（ontol.db + ontol_sys.db）种子数据的表结构、字段约定和写入机制。种子数据入口为 `infrastructure/db/sqlite_db.py::seed_default_data()`，手动调用、幂等可重复执行。

**版本**: 1.0.0 | **更新**: 2026-07-21

**主题**: 9 通用字段 + 双库分库 + 本体模型(21条) + 模型属性(20条) + RBAC 6 角色 + 11 权限 + 5 角色组 + 菜单(系统库实测 44 条) + 7 部门 + 1 管理员

---

## 1. 三层业务数据体系中的位置

```
┌─ SQLite ontol_model (本体模板) ──── 种子数据在 sqlite_db.py::seed_default_data()  ← 本文档
├─ SQLite ontol_domain_model (业务模板) ── 种子数据在 scripts/seed_domain_models.py
└─ Memgraph 图数据库 (业务实例) ─────── 种子数据在 scripts/seed_production.py
```

SQLite 种子数据是三层体系的**最顶层——本体模板定义**，包括：
- **本体模型** `ontol_model`：M_*/R_* 类型定义（树形结构）
- **模型属性** `ontol_model_attr`：M_ROOT/R_ROOT 基底字段（子类通过 `ontol_parent_id` 继承）
- **系统管理** `ontol_sys.*`：RBAC 角色/权限/菜单/部门/用户

---

## 2. 双库架构

种子数据按业务域分写入两个独立 SQLite 文件：

| 数据库 | 路径配置 | 表 | 说明 |
|--------|----------|-----|------|
| `ontol.db` | `settings.sqlite_db_path` | `ontol_model`, `ontol_model_attr`, `ontol_model_scene`, `ontol_scene_prompt`, … (22 张) | 本体业务表 |
| `ontol_sys.db` | `settings.sqlite_sys_db_path` | `ontol_sys_role`, `ontol_sys_permission`, `ontol_sys_menu`, `ontol_sys_dept`, `ontol_sys_user`, … (14 张) | 系统管理表 |

**写入规则**：`ontol_model` / `ontol_model_attr` → `ontol.db`；RBAC 全部表 → `ontol_sys.db`。

---

## 3. 通用字段（9 字段强制）

所有种子表必须包含以下 9 个通用字段（部分表按需省略个别字段）：

| 字段 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `id` | TEXT PK | UUID | 后端 `uuid.uuid4().hex[:16]` 自动生成，种子数据用固定字符串 |
| `name` | TEXT | `''` | 名称 |
| `code` | TEXT | `''` | 编码 |
| `create_time` | TEXT | `datetime('now')` | 创建时间，**统一**走 `DateUtils.now()` |
| `create_user` | TEXT | `''` | 创建人 |
| `update_time` | TEXT | `''` | 更新时间 |
| `update_user` | TEXT | `''` | 更新人 |
| `delete_flag` | TEXT | `'0'` | 逻辑删除：`0`=未删除, `1`=已删除 |
| `is_system` | TEXT | `'0'` | 系统预设：`0`=自定义, `1`=系统预设🔒 |

> **种子数据**：所有种子记录的 `is_system` 必须为 `'1'`，表示系统预设受保护不可删改。

---

## 4. 本体模型域（ontol.db 业务表）

### 4.1 `ontol_model` — 本体模型定义

树形结构，`ontol_parent_id` 建立父子关系。

**种子数据**：22 条（11 M_* + 1 R_ROOT + 11 R_* 子类）

#### 实体本体（10 条，ontol_type='01'）

| `id` | `code` | `ontol_parent_id` | `name` | `ontol_data_type` | `ontol_model_desc` |
|------|--------|-------------------|--------|-------------------|--------------------|
| `M_ROOT` | `M_ROOT` | `None` | 基本本体 | M0 | 所有本体模型的根节点 |
| `M_ENTITY` | `M_ENTITY` | `M_ROOT` | 实体 | M1 | 可独立存在的物理或逻辑实体 |
| `M_BEHAVIOR` | `M_BEHAVIOR` | `M_ROOT` | 行为 | M2 | 实体可执行的动作或操作 |
| `M_RULE` | `M_RULE` | `M_ROOT` | 规则 | M3 | 约束、推理规则与业务逻辑 |
| `M_SCENE` | `M_SCENE` | `M_ROOT` | 场景 | M4 | 实体行为发生的时空上下文 |
| `M_ACTOR` | `M_ACTOR` | `M_ROOT` | 行为主体 | M5 | 具有自主决策能力的智能体/行为主体 |
| `M_EXCEPTION` | `M_EXCEPTION` | `M_ROOT` | 异常补偿 | M6 | 异常处理与补偿回滚机制 |
| `M_QUALITY` | `M_QUALITY` | `M_ROOT` | 质量约束 | M7 | 数据质量校验约束与度量 |
| `M_EVENT` | `M_EVENT` | `M_ROOT` | 事件 | ME | 本体中发生的状态变化事件 |
| `M_TEMPLATE` | `M_TEMPLATE` | `M_ROOT` | 模板 | MT | 可复用的本体模板定义 |

#### 关系本体（12 条，ontol_type='02'）

| `id` | `code` | `ontol_parent_id` | `name` | `ontol_data_type` | 分组 | `ontol_model_desc` |
|------|--------|-------------------|--------|-------------------|:--:|------|
| `R_ROOT` | `R_ROOT` | `None` | 基本关系-边 | R0 | — | 所有关系类型（边）的根节点 |
| `R_CONTAINS` | `R_CONTAINS` | `R_ROOT` | 包含/归属 | BS1 | BS | 搭骨架：表示层级与组成关系 |
| `R_TRIGGERS` | `R_TRIGGERS` | `R_ROOT` | 触发/流转 | BS2 | BS | 连流程：表示因果与先后顺序 |
| `R_GOVERNS` | `R_GOVERNS` | `R_ROOT` | 约束/管辖 | BS3 | BS | 挂标准：表示规则对行为的限制 |
| `R_RAISES` | `R_RAISES` | `R_ROOT` | 引发/抛出 | BS4 | BS | 标风险：表示正常行为导致异常的映射 |
| `R_INSTANTIATES` | `R_INSTANTIATES` | `R_ROOT` | 实例化/套用 | BS5 | BS | 套模板：抽象模板与具体场景的映射 |
| `R_SUBCLASS_OF` | `R_SUBCLASS_OF` | `R_ROOT` | 父子/继承 | BS6 | BS | 子→父，继承父类全部属性，子类可扩展+覆盖 |
| `R_SUPERCLASS_OF` | `R_SUPERCLASS_OF` | `R_ROOT` | 超类/派生 | BS7 | BS | 父→子，超类指向子类，R_SUBCLASS_OF的逆关系 |
| `R_CALLS` | `R_CALLS` | `R_ROOT` | 调用 | TC1 | TC | 底层调用：代码或函数调用关系 |
| `R_DEPENDS_ON` | `R_DEPENDS_ON` | `R_ROOT` | 依赖 | TC2 | TC | 技术依赖：模块/文件/微服务之间的引用关系 |
| `R_GENERATES` | `R_GENERATES` | `R_ROOT` | 预期构建 | AI1 | AI | 预期构建：业务场景与大模型预期的逻辑路径 |
| `R_PRODUCES` | `R_PRODUCES` | `R_ROOT` | 事实记录 | AI2 | AI | 事实记录：业务场景与系统真实执行链路路径 |
| `R_VERIFIED_BY` | `R_VERIFIED_BY` | `R_ROOT` | 验证/差距分析 | AI3 | AI | 闭环验证：比对预期逻辑与执行事实的差异 |

**三大分组**：

| 分组 | 缩写 | 包含关系 | 语义 |
|------|------|----------|------|
| 基础结构 | **BS** | R_CONTAINS, R_TRIGGERS, R_GOVERNS, R_RAISES, R_INSTANTIATES, R_SUBCLASS_OF, R_SUPERCLASS_OF | 概念/流程级别的静态结构关系 |
| 技术耦合 | **TC** | R_CALLS, R_DEPENDS_ON | 系统/组件级别的运行时依赖关系 |
| 动作影响 | **AI** | R_GENERATES, R_PRODUCES, R_VERIFIED_BY | 动作执行后产生的结果/验证关系 |

**种子行格式**（每行写入 `ontol.db`）：
```python
(id, code, ontol_parent_id, name, ontol_data_type, ontol_model_status, ontol_model_desc, create_id, create_time)
# ontol_model_status = "0"（启用）, create_id = "system"
```

### 4.2 `ontol_model_attr` — 模型属性字段

**种子数据**：27 条，分别挂载到 `M_ROOT`（14 条）和 `R_ROOT`（15 条）。

#### M_ROOT 基底字段（14 条）

| `id` | `code` | `attr_data_type` | `attr_example_value` | `attr_order` | `attr_desc` |
|------|--------|------------------|----------------------|:----------:|-------------|
| `M_ROOT_VERIF_STATE` | `verification_state` | VARCHAR | — | 32 | 验证状态：0待验证/1已验证 |
| `M_ROOT_DESCRIPTION` | `description` | TEXT | — | 13 | 节点文字描述，导入/创建时填写 |
| `M_ROOT_PRECONDITION_VAL` | `precondition_val` | TEXT | — | 33 | 触发前执行的函数/表达式值 |
| `M_ROOT_FUNC_VAL` | `execution_val` | TEXT | — | 34 | 执行函数的结果值 |
| `M_ROOT_LLM_MESSAGE` | `llm_message` | TEXT | — | 35 | 大模型推理时自动写入的分析结论 |
| `M_ROOT_PRECONDITION_MSG` | `precondition_msg` | TEXT | — | 36 | precondition 符号语言执行后的返回信息 |
| `M_ROOT_FUNC_MSG` | `execution_msg` | TEXT | — | 37 | execution 执行后的输出文本 |
| `M_ROOT_RULE_IMPACT` | `impacted_by` | TEXT | — | 38 | 推理规则对节点产生的影响描述 |
| `M_ROOT_DB_SOURCE` | `db_dynamic_source` | VARCHAR(100) | — | 43 | 节点数据来源的数据库标识，标注数据存储于哪个库/表 |
| `M_ROOT_DB_SOURCE_VAL` | `db_dynamic_source_val` | TEXT | — | 44 | db_dynamic_source 动态数据来源查询返回值的存储字段，克隆时执行查询后写入 |
| `M_ROOT_DS_NODE_CNT` | `ds_node_cnt` | INT | `0` | 39 | 本节点被阻断时同时级联阻断下游 N 个节点，0=不级联 |
| `M_ROOT_ORDER` | `order` | INT | `0` | 40 | 排序序号 |
| `M_ROOT_RELATIONSHIP` | `relationship` | VARCHAR(200) | — | 41 | 推理机克隆时沿该边类型爬祖先继承属性，如 owl2:subClassOf |
| `M_ROOT_TEMPLATE_ID` | `template_id` | VARCHAR(50) | — | 45 | 关联的业务领域模板或特征本体模板ID（ontol_domain_model / ontol_feature_model 的 id） |

> **`db_dynamic_source` 字段格式**（JSON 字符串）：节点动态数据来源配置，三段结构：
> - `db_source`：数据源（`db_code`/`db_name`/`query`）
> - `props`：查询结果列名 → 节点属性映射
> - `multi_instance`：副本多实例（`multi:true` 查询返回 N 行克隆 N 个副本；`follow:true` 下游同比例复制级联）

```json
{ "db_source": { "db_code": "example_datasource", "db_name": "example_db", "query": "SELECT * FROM entity WHERE id = :id" }, "props": { "name": "name" }, "multi_instance": { "multi": "true", "follow": "true" } }
```

> **继承机制**：M_ENTITY / M_BEHAVIOR / M_SCENE / M_ACTOR 不独立定义字段，全部从 M_ROOT 沿 `ontol_parent_id` 继承 37 个字段。

#### R_ROOT 基线字段（15 条）

| `id` | `code` | `attr_data_type` | `attr_example_value` | `attr_order` | `attr_desc` |
|------|--------|------------------|----------------------|:----------:|-------------|
| `R_ROOT_CONDITION` | `condition` | VARCHAR | — | 1 | 边的门控条件DSL:true通过 false跳过该边 |
| `R_ROOT_VERIF_STATE` | `verification_state` | VARCHAR | — | 18 | 验证状态 |
| `R_ROOT_CONFIDENCE` | `confidence` | DOUBLE | `0.8` | 19 | 百分数，默认0.8（80%） |
| `R_ROOT_CONDITION_VAL` | `condition_val` | TEXT | — | 20 | 边的条件DSL执行结果值 |
| `R_ROOT_FUNC_VAL` | `execution_val` | TEXT | — | 21 | 执行函数的结果值 |
| `R_ROOT_FUNC` | `execution` | VARCHAR | — | 22 | 执行动作 DSL 表达式 |
| `R_ROOT_FUNC_TIMEOUT_MS` | `execution_timeout_ms` | INT | `5000` | 23 | 动态函数执行超时(毫秒) |
| `R_ROOT_LLM_MESSAGE` | `llm_message` | TEXT | — | 24 | 大模型推理时自动写入的分析结论 |
| `R_ROOT_CONDITION_MSG` | `condition_msg` | TEXT | — | 25 | 边的条件DSL返回信息 |
| `R_ROOT_FUNC_MSG` | `execution_msg` | TEXT | — | 26 | execution 返回信息 |
| `R_ROOT_DESCRIPTION` | `description` | TEXT | — | 27 | 边的文字描述，导入/创建时填写 |
| `R_ROOT_RULE_IMPACT` | `impacted_by` | TEXT | — | 28 | 推理规则对边产生的影响描述 |
| `R_ROOT_ORDER` | `order` | INT | `0` | 29 | 排序序号 |
| `R_ROOT_RELATIONSHIP` | `relationship` | VARCHAR(200) | — | 30 | 推理机克隆时沿该边类型爬祖先继承属性，如 owl2:subClassOf |

> R_ROOT 的 11 个子类（R_CONTAINS 等）均沿 `ontol_parent_id` 从 R_ROOT 继承全部字段。

**种子行格式**：
```python
(id, ontol_model_id, name, code, attr_data_type, attr_length, attr_digit,
 attr_is_only, attr_cascade_colum, attr_data_source_flag, attr_data_source,
 attr_required, attr_default_value, attr_is_system, attr_order, attr_desc,
 create_id, create_time)
# attr_is_system = "1"（系统预设🔒）, attr_required = "0", attr_is_only = "0"
```

> **示例值迁移** 🆕：种子写入后 `seed_default_data()` 末尾 + `create_sqlite_db` 启动迁移均执行 `UPDATE ontol_model_attr SET attr_example_value = attr_default_value, attr_default_value = ''`，把原 `attr_default_value` 内容搬到 `attr_example_value`（示例值说明）并清空默认值。

---

## 5. 系统管理域（ontol_sys.db 系统表）

### 5.1 `ontol_sys_role` — RBAC 角色（6 条）

| `id` | `code` | `name` | `status` | `description` |
|------|--------|--------|:------:|---------------|
| 1 | SUPER_ADMIN | 超级管理员 | 1 | 拥有系统所有权限 |
| 2 | ADMIN | 系统管理员 | 1 | 负责系统日常维护和配置 |
| 3 | MANAGER | 组织管理员(部门领导) | 1 | 管理本部门人员及业务审批 |
| 4 | EMPLOYEE | 普通员工 | 1 | 执行日常业务操作 |
| 5 | AUDITOR | 审计员 | 1 | 查看系统日志和操作记录 |
| 6 | GUEST | 访客 | 0 | 仅拥有只读权限 |

**角色层级链**：`SUPER_ADMIN > ADMIN > MANAGER > EMPLOYEE`，`ADMIN > AUDITOR`，`GUEST` 独立。

### 5.2 `ontol_sys_permission` — RBAC 权限（11 条 = 种子 8 条 + 本体治理 3 条）

| `id` | `code` | `name` | `perm_type` | `module` | `description` |
|------|--------|--------|:----------:|----------|---------------|
| 1 | `user:add` | 新增用户 | 按钮 | 用户管理 | 允许创建新用户账号 |
| 2 | `user:edit` | 编辑用户 | 按钮 | 用户管理 | 允许修改用户基本信息 |
| 3 | `user:delete` | 删除用户 | 按钮 | 用户管理 | 允许删除用户账号 |
| 4 | `role:view` | 查看角色 | 菜单 | 角色管理 | 允许查看角色列表 |
| 5 | `role:assign` | 分配角色 | 按钮 | 角色管理 | 允许为用户分配角色 |
| 6 | `org:view` | 查看组织 | 菜单 | 组织管理 | 允许查看组织架构树 |
| 7 | `log:view` | 查看日志 | 菜单 | 系统监控 | 允许查看操作日志 |
| 8 | `data:export` | 数据导出 | 按钮 | 报表中心 | 允许导出业务数据 |
| 9 | `governance:view` | 查看本体治理 | 菜单 | 本体治理 | 查看发布、门禁、影响与证据 |
| 10 | `governance:edit` | 编辑本体治理 | 按钮 | 本体治理 | 创建发布草稿、规则及执行规则测试 |
| 11 | `governance:approve` | 审批本体治理 | 按钮 | 本体治理 | 审批、发布和废弃本体与规则版本 |

> 9~11 由 `_ensure_sys_db()` 幂等补写（兼容已初始化的系统库），默认只授予 SUPER_ADMIN（角色 1）；其他角色需显式授权。

**权限 code 格式**：`<resource>:<action>`

### 5.3 `ontol_sys_role_group` — 角色组（5 条）

| `id` | `name` | `code` | `role_ids` | `status` | `description` |
|------|--------|--------|------------|:------:|---------------|
| 1 | 管理层组 | management | `[1,2,3]` | 1 | 包含所有具有管理权限的角色 |
| 2 | 执行层组 | execution | `[4]` | 1 | 普通业务执行人员 |
| 3 | 运维安全组 | ops_security | `[1,2,5]` | 1 | 负责系统稳定与安全审计 |
| 4 | 临时项目组 | temp_project | `[3,4]` | 1 | 特定项目期间的临时权限组合 |
| 5 | 外部合作组 | external | `[6]` | 1 | 供外部合作伙伴使用的受限角色 |

### 5.4 `ontol_sys_menu` — 菜单（系统库实测 44 条；下表为种子 + `_ensure_sys_db()` 幂等补写项）

#### 导航栏根菜单（parent_id=0）

| `id` | `name` | `path` | `sort_order` | `icon` | `menu_type` |
|------|--------|--------|:----------:|--------|:----------:|
| 1 | 首页 | / | 1 | home | 菜单 |
| 2 | AI 对话 | /chat | 2 | message | 菜单 |
| 3 | 场景管理 | /prompt-manager | 3 | layout | 菜单 |
| 26 | 本体管理 | javascript:void(0) | 5 | book-open | 目录 |
| 7 | 本体建模 | javascript:void(0) | 6 | share | 目录 |
| 8 | 沙盘推演 | /sandbox-wargame | 8 | target | 菜单 |
| 9 | 文件上传 | /upload | 9 | upload | 菜单 |
| 10 | 数据管理 | javascript:void(0) | 10 | server | 目录 |
| 11 | 动态接口 | /dynamic-api-manager | 11 | code | 菜单 |
| 13 | 审核记录 | /audit-log | 13 | check-circle | 菜单 |
| 35 | 更新记录 | javascript:void(0) | 14 | history | 目录 |
| 14 | 系统管理 | /sys | 99 | setting | 目录 |
| 44 | 数字孪生 | /digital-twin | 7 | monitor | 菜单 |

#### 本体管理子菜单（parent_id=26）

| `id` | `name` | `path` | `sort_order` | `icon` |
|------|--------|--------|:----------:|--------|
| 5 | 本体规范 | /ontology-template | 1 | file-text |
| 6 | 本体资产 | /domain-model | 2 | briefcase |
| 45 | 本体治理 | /governance | 3 | shield-check |
| 31 | 语义词典 | /semantic-translation | 4 | globe |

#### 本体建模子菜单（parent_id=7）

| `id` | `name` | `path` | `sort_order` | `icon` |
|------|--------|--------|:----------:|--------|
| 32 | 世界建模 | /ontology | 1 | share |
| 25 | 视图模式 | /view-model | 3 | eye |

#### 数据管理子菜单（parent_id=10）

| `id` | `name` | `path` | `sort_order` | `icon` |
|------|--------|--------|:----------:|--------|
| 4 | 元数据管理 | /metadata | 1 | database |
| 30 | 数据源管理 | /datamanage | 2 | server |
| 24 | 数据管道 | /data-pipeline | 3 | list |

#### 系统管理子菜单（parent_id=14）

| `id` | `name` | `path` | `sort_order` | `icon` |
|------|--------|--------|:----------:|--------|
| 15 | 用户管理 | /sys/users | 1 | user |
| 16 | 角色管理 | /sys/roles | 2 | team |
| 17 | 部门管理 | /sys/depts | 3 | apartment |
| 19 | 权限管理 | /sys/permissions | 5 | shield |
| 20 | 菜单管理 | /sys/menus | 6 | menu |
| 21 | 角色组管理 | /sys/role-groups | 7 | group |
| 22 | 操作日志 | /sys/oper-logs | 8 | file-text |
| 23 | 登录日志 | /sys/login-logs | 9 | log-in |
| 28 | DSL测试 | /dsl-test | 10 | code |
| 29 | API测试 | /test-api | 11 | terminal |
| 12 | 模型管理 | /llm-config | 12 | cpu |

#### 更新记录子菜单（parent_id=35）

| `id` | `name` | `path` | `sort_order` | `icon` |
|------|--------|--------|:----------:|--------|
| 36 | 模型修改 | /update-log/model | 1 | file-text |
| 37 | 副本调整 | /update-log/cope | 2 | copy |
| 38 | 管道修改 | /update-log/pipeline | 3 | share |

### 5.5 `ontol_sys_dept` — 组织/部门（7 条）

| `id` | `name` | `parent_id` | `dept_level` | `leader` | `sort_order` | `status` |
|------|--------|:----------:|:----------:|----------|:----------:|:------:|
| 1 | 总公司 | 0 | 1 | 张三 | 1 | 1 |
| 2 | 研发中心 | 1 | 2 | 李四 | 1 | 1 |
| 3 | 市场部 | 1 | 2 | 王五 | 2 | 1 |
| 4 | 人力资源部 | 1 | 2 | 赵六 | 3 | 1 |
| 5 | 前端开发组 | 2 | 3 | 孙七 | 1 | 1 |
| 6 | 后端开发组 | 2 | 3 | 周八 | 2 | 1 |
| 7 | 华东销售区 | 3 | 3 | 吴九 | 1 | 1 |

### 5.6 `ontol_sys_user` — 管理员（1 条）

| `id` | `name` | `code` | `password` | `email` | `status` | `theme` |
|------|--------|--------|------------|---------|:------:|:------:|
| U001 | admin | admin | SHA-256 哈希(`admin123`) | admin@ontol.local | 1 | 00 |

---

## 6. 写入机制

### 6.1 入口

```python
# 手动调用（不随服务启动）
from infrastructure.db.sqlite_db import seed_default_data
seed_default_data()
```

### 6.2 幂等保障

所有 INSERT 使用 `INSERT OR IGNORE`，基于主键 `id` 去重。重复执行不会产生重复记录。

### 6.3 分库写入

```python
# ontol_model / ontol_model_attr → ontol.db
_conn._exec("INSERT OR IGNORE INTO ontol_model(...) VALUES(...)", row)

# RBAC 全部表 → ontol_sys.db
_sys_conn._exec("INSERT OR IGNORE INTO ontol_sys_role(...) VALUES(...)", row)
```

### 6.4 时间戳

种子数据的 `create_time` 统一用 `DateUtils.now()` 生成，所有种子记录共用同一个 `now` 变量：

```python
from business.tool.dateUtils import DateUtils
now = DateUtils.now()
```

---

## 7. 设计约束

### 7.1 必须遵守

1. **`INSERT OR IGNORE`，不准 `DELETE + INSERT`**：种子是新增，不替换已有数据
2. **`is_system='1'`**：所有种子记录标记为系统预设，前端/API 据此保护不可删改
3. **id 固定**：种子数据的 `id` 使用预定义固定字符串（如 `M_ROOT`、`1`），不随机生成
4. **双库分写**：`ontol_model` / `ontol_model_attr` → ontol.db；RBAC → ontol_sys.db
5. **时间统一**：所有种子记录 `create_time` 走 `DateUtils.now()`，禁止裸 `datetime.now()`
6. **不随启动自动执行**：`seed_default_data()` 需手动调用，不在 `create_sqlite_db()` 中自动触发

### 7.2 禁止

- ❌ 用 `REPLACE` / `DELETE + INSERT` 替代 `INSERT OR IGNORE`
- ❌ 种子数据标记为 `is_system='0'`（前端无法区分保护）
- ❌ 各模块自行 `import datetime` 生成时间
- ❌ RBAC 种子写入 ontol.db（必须走 ontol_sys.db）
- ❌ 新增 ont_type='02' 关系类型（11 种 R_* 是封闭集合，全系统不可新增）

---

## 8. 变更历史

| 版本 | 日期 | 变更 |
|------|------|------|
| 1.0.0 | 2026-07-21 | 🆕 初始版本：双库架构、21 条 ontol_model、20 条 ontol_model_attr、RBAC 6 角色 + 8 权限 + 5 角色组 + 25 菜单 + 7 部门 + 1 管理员 |
