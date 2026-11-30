# 数据库二维表结构规范

> **全系统唯一表目录**。所有数据库表的结构、编号、字段定义以此文档为权威来源。

---

## AI 速查目录

> 给 AI 编程时速查：表名、所属库、章节定位、一句话用途。

### ontol.db（业务库，58 张表）

| 表名 | 域 | 用途 |
|------|:--:|------|
| `ontol_model` | A | 本体模型/关系类型定义（M_* / R_* 树） [§1] |
| `ontol_model_attr` | A | 模型属性字段（attr_mapping='00'=本体字段） [§2] |
| `ontol_model_scene` | A | 推演场景配置 [§3] |
| `ontol_scene_prompt` | A | 场景关联的提示词 [§4] |
| `ontol_scene_category` | A | 场景分类树 [§4.3] |
| `ontol_scene_category_assignment` | A | 场景↔分类多对多分配 [§4.4] |
| `ontol_domain_model` | B | 业务实例模板（树形，parent_id） [§5] |
| `ontol_domain_attr` | B | 业务领域字段定义 [§6] |
| `ontol_feature_model` | B | 实体特征本体表 [§7] |
| `ontol_feature_attr` | B | 实体特征本体字段表 [§8] |
| `ontol_semantic_mapping_type` | C | 语义分类树 [§9] |
| `ontol_semantic_mapping` | C | 语义翻译 key-value 映射 [§10] |
| `ontol_scene_semantic_relation` | C | 场景-语义分类关联 [§11] |
| `ontol_dictionary_type` | D | 字典分类树 [§12] |
| `ontol_scene_dictionary` | D | 词典词条 [§13] |
| `ontol_scene_dictionary_relation` | D | 场景-词典关联 [§14] |
| `ontol_datasource_type` | E | 数据源类型（mysql/memgraph/SQLite/Oracle） [§15] |
| `ontol_datasource` | E | 数据源连接配置（url_path/username/password） [§16] |
| `ontol_datasource_log` | E | 数据源同步日志 [§17] |
| `ontol_mcp_server` | E | MCP 服务注册、连接策略与凭据密文 |
| `ontol_mcp_tool` | E | MCP 工具发现目录与单工具授权状态 |
| `ontol_mcp_audit_log` | E | MCP 连通性、发现和授权操作审计 |
| `ontol_llm_type_config` | F | LLM 协议类型（OpenAI/Anthropic 等） [§18] |
| `ontol_llm_config` | F | LLM 模型实例（url/key/model） [§19] |
| `ontol_audit_log` | G | 审核流水 + 冲突实体审批 [§20] |
| `ontol_upload_log` | H | 文件上传 4 步监管日志 [§21] |
| `ontol_char` | I | AI 对话主表 [§22] |
| `ontol_char_scene_relation` | I | 对话-场景多对多 [§23] |
| `ontol_chat_cope_version_relation` | I | 对话-推演副本 [§24] |
| `ontol_cope_config` | J | 推演副本配置 [§25] |
| `ontol_cope_version_relation` | J | 副本初始节点绑定 [§26] |
| `ontol_situation_cope_config` | J | 态势推演副本配置 [§27a] |
| `ontol_situation_cope_version_relation` | J | 态势推演副本初始节点关联 [§27b] |
| `ontol_chat_situation_cope_version_relation` | I | 对话↔态势推演副本绑定 [§27c] |
| `ontol_dynamic_api_type` | K | 接口分类 [§27] |
| `ontol_dynamic_api` | K | 动态接口定义 [§28] |
| `ontol_project_management` | L | 项目管理（含 biz_data_path/graph_data_path） [§29] |
| `ontol_project_role_relation` | L | 项目-角色绑定 [§29.2] |
| `ontol_code_config` | P | 编码规则配置（前缀+数字/时间/序号） [§56] |
| `ontol_code_config_relation` | P | 编码-领域模板绑定 [§57] |
| `ontol_long_term_facts` | R | 长期记忆 — 用户特征/偏好/上下文事实 [§58] |
| `ontol_episodic_memories` | R | 情景记忆 — 对话事件摘要/会话记忆 [§59] |
| `ontol_task` | N | 任务（二维表拖拽排序看板） [§44] |
| `ontol_scheduled_jobs` | N | 定时调度配置 [§45] |
| `ontol_task_flow` | N | 任务画布编排 [§46] |
| `ontol_task_nodes` | N | 画布节点实例 [§47] |
| `ontol_task_edges` | N | 画布连线实例 [§48] |
| `ontol_task_execution` | N | DAG 执行实例 [§49] |
| `ontol_task_node_execution` | N | 节点执行日志 [§50] |
| `ontol_task_node_type` | N | 12 种节点类型种子 [§51] |
| `ontol_task_node_config` | N | 节点配置（数据源/SQL/映射） [§52] |
| `ontol_data_his` | O | 图节点/边变更历史 [§54] |
| `ontol_node_scene_relation` | O | Memgraph 节点-场景 [§55] |
| `ontol_ontology_release` | S | 本体发布不可变快照、审批状态与门禁证书 [§68] |
| `ontol_governance_rule` | S | 受控声明式治理规则版本与测试回执 [§69] |
| `ontol_inference_run` | S | 推理运行元数据与绑定的发布基线 [§70] |
| `ontol_inference_proof` | S | 按运行序号保存的推理证据事件 [§71] |
| `ontol_runtime_run` | T | 通用对话运行主记录（场景/会话/耗时/状态） [§72] |
| `ontol_runtime_log` | T | 智能体、会话、推理机步骤事件 [§73] |

### ontol_sys.db（系统库，14 张表）

| 表名 | 用途 |
|------|------|
| `ontol_sys_user` | 用户（含 theme/lang/password） [§30] |
| `ontol_sys_role` | 6 角色 SUPER_ADMIN/ADMIN/MANAGER/EMPLOYEE/AUDITOR/GUEST [§31] |
| `ontol_sys_permission` | 权限 resource:action 格式 [§32] |
| `ontol_sys_menu` | 导航菜单树（parent_id 自引用） [§33] |
| `ontol_sys_dept` | 部门/组织树 [§34] |
| `ontol_sys_role_group` | 角色组 [§35] |
| `ontol_sys_user_role` | 用户-角色多对多 [§36] |
| `ontol_sys_user_dept` | 用户-部门多对多（含 is_primary） [§37] |
| `ontol_sys_role_permission` | 角色-权限多对多 [§38] |
| `ontol_sys_role_menu` | 角色-菜单多对多 [§39] |
| `ontol_sys_role_scene_relation` | 角色-场景 [§40] |
| `ontol_sys_role_group_relation` | 角色组-角色 [§41] |
| `ontol_sys_oper_log` | 操作日志（含耗时/IP） [§42] |
| `ontol_sys_login_log` | 登录日志（含 UA/OS） [§43] |

### 常用查询（写代码直接复制）

```sql
-- 用户全量信息
SELECT * FROM ontol_sys_user WHERE name='admin' AND delete_flag='0';
-- 用户角色 codes
SELECT r.code FROM ontol_sys_role r INNER JOIN ontol_sys_user_role ur ON r.id=ur.role_id AND ur.delete_flag='0' WHERE ur.user_id='U001' AND r.delete_flag='0';
-- 用户权限 codes
SELECT DISTINCT p.code FROM ontol_sys_permission p INNER JOIN ontol_sys_role_permission rp ON p.id=rp.permission_id AND rp.delete_flag='0' INNER JOIN ontol_sys_user_role ur ON rp.role_id=ur.role_id AND ur.delete_flag='0' WHERE ur.user_id='U001';
-- 本体模型树（含字段数）
SELECT m.*, (SELECT COUNT(*) FROM ontol_model_attr a WHERE a.ontol_model_id=m.id AND a.attr_mapping='00' AND a.delete_flag='0') AS field_count FROM ontol_model m WHERE m.delete_flag='0';
-- 数据源按类型筛选
SELECT ds.*, dt.name AS type_name FROM ontol_datasource ds LEFT JOIN ontol_datasource_type dt ON ds.ontol_datasource_type_id=dt.id WHERE ds.delete_flag='0';
```

### 字段名防坑速查

| 场景 | 易错点 |
|------|------|
| 本体字段 | `ontol_model_attr.attr_mapping='00'`=本体字段 |
| 业务字段归属 | `ontol_domain_attr.ontol_domain_model_id`（非 `domain_model_id`） |
| 数据源连接 | `ontol_datasource.url_path`（连接地址）/ `password`（非 password_cipher） |
| 任务节点 | `ontol_task_nodes.flow_id`(画布) + `node_type_id`(类型FK) |
| 逻辑删除 | 全表 `delete_flag='0'` 未删 / `'1'` 已删 |
| 系统预设 | 全表 `is_system='1'` 不可编辑删除 |
| 创建人 | `create_user`（非 create_id） |
| SQLite 时间 | TEXT `YYYY-MM-DD HH:MM:SS` |
| Memgraph 时间 | INT64 Unix 时间戳 |

---

## 三文档分工

| 文档 | 职责 | 表结构 |
|------|------|:--:|
| **DB_SCHEMA.md**（本文档） | 全系统唯一表目录，71 张表完整字段定义 | ✅ 唯一权威来源 |
| **ARCHITECTURE.md** | 系统架构和规范 | ❌ 不写表结构明细，引用本文档 |
| **sqlite_db.py** | DDL 执行层，CREATE TABLE 语句 | ❌ 不重复定义，表变更须同步本文档 |

**提交前强制检查**：

| 操作 | 必须同步 |
|------|---------|
| 新增表 | ① 本文档加表 + 编号 ② `sqlite_db.py` 写 DDL ③ ARCHITECTURE.md 更新表统计引用 |
| 加列/改列 | ① 本文档更新字段定义 ② `sqlite_db.py` 写 ALTER TABLE |
| 删表 | ① 本文档标记已删除 ② `sqlite_db.py` 写 DROP |

> **全系统 SQLite 双库架构，严格物理隔离**：
> - `ontol.db` — 本体业务表（DDL 在 `create_sqlite_db()`）+ 种子数据通过 `_conn._exec()` 写入
> - `ontol_sys.db` — 系统管理表（DDL 在 `_ensure_sys_db()`，独立建表）+ 种子数据通过 `_sys_conn._exec()` 写入
> - **业务库不包含任何 `ontol_sys_*` 表**，系统库独立自包含
>
> 所有表名均以 `ontol_` 为前缀，主键 `id` 由后端 `uuid.uuid4().hex[:16]` 自动生成。
>
> **⚠️ 本文档只记录表结构和字段常量。** 种子数据见 `infrastructure/db/sqlite_db.py` 的 `seed_default_data()`。

---

## 一、字段类型与长度规范（强制）

### 1.1 9 通用字段

> ⚠️ **核心约束**：所有 SQLite 表（`ontol_*`）在建表时 **必须** 包含以下 9 个通用字段。如果建表语句缺少任一字段，`sqlite_db.py` 启动迁移自动补上。

| 字段 | 类型 | 长度 | 约束 | 说明 |
|------|------|:--:|------|------|
| `id` | TEXT | 32 | PRIMARY KEY, NOT NULL | UUID，由后端 `business.tool.uuid_gen.new_id()`（`uuid.uuid4().hex`，32 位 hex）自动生成 |
| `name` | TEXT | 50 | NOT NULL, DEFAULT `''` | 名称 |
| `code` | TEXT | 50 | NOT NULL | 编码，本表唯一 |
| `create_time` | TEXT | 32 | NOT NULL, DEFAULT `(datetime('now'))` | 记录创建时间 |
| `create_user` | TEXT | 32 | NOT NULL, DEFAULT `''` | 记录创建人标识 |
| `update_time` | TEXT | 32 | NOT NULL, DEFAULT `''` | 记录最后更新时间 |
| `update_user` | TEXT | 32 | NOT NULL, DEFAULT `''` | 记录最后更新人标识 |
| `delete_flag` | TEXT | 4 | NOT NULL, DEFAULT `'0'` | 逻辑删除标志（0-未删除，1-已删除） |
| `is_system` | TEXT | 4 | NOT NULL, DEFAULT `'0'` | `'0'`-自定义，`'1'`-系统预设🔒 |

### 1.2 字段类型默认长度

所有表字段未单独标注长度时，按此规范执行：

| 类型 | 默认长度 | 说明 |
|------|:--:|------|
| `TEXT` — ID 类 | 32 | UUID hex、外键 ID、用户标识 |
| `TEXT` — 名称类 | 50 | name、code、标题、文件名 |
| `TEXT` — 标识/编码类 | 4 | 状态码、标志位（`00`~`05`、`'0'`/`'1'`） |
| `TEXT` — 通用文本 | 50 | 描述、备注、简短文本 |
| `TEXT` — 长文本 | — | JSON 数据、提示词内容、错误信息、URL |
| `TEXT` — 时间类 | 32 | `datetime('now')` / ISO 时间戳 |
| `INTEGER` | 8 | 整型数值 |
| `REAL` | 8,4 | 浮点数（精度 4 位） |

---

## 二、所有表结构

### A. 本体模型域（6 张表）

#### 1. `ontol_model` — 本体模型/边定义

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID 主键 |
| `ontol_parent_id` | TEXT | 32 | | — | 父模型 ID（树形结构） |
| `name` | TEXT | 50 | ✅ | — | 模型名 |
| `code` | TEXT | 50 | | — | 编码 |
| `ontol_data_type` | TEXT | 4 | ✅ | — | 本体类型：M_*（01实体）/ R_*（02关系） |
| `ontol_model_type` | TEXT | 50 | | — | 英文简写（唯一索引） |
| `ontol_model_status` | TEXT | 4 | ✅ | `'0'` | 状态 |
| `ontol_model_desc` | TEXT | 50 | | — | 描述 |
| 9 通用字段 | — | — | — | — | — |
| `create_id` | TEXT | 32 | 创建人 ID |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `ontol_model_is_system` | TEXT | 2 | 本体模型是否为系统预设 |
| `ontol_type` | TEXT | 32 | 本体类型编码 (M_*/R_*) |
| `update_id` | TEXT | 32 | 更新人 ID |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

**外键**：`ontol_parent_id → ontol_model(id) ON DELETE CASCADE`

#### 2. `ontol_model_attr` — 模型属性字段

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID 主键 |
| `ontol_model_id` | TEXT | 32 | ✅ | — | 所属模型 ID |
| `name` | TEXT | 50 | ✅ | — | 字段中文名 |
| `code` | TEXT | 50 | ✅ | — | 字段编码 |
| `attr_data_type` | TEXT | 4 | ✅ | `00` | 字段值类型编码 |
| `attr_length` | TEXT | 8 | | — | 长度 |
| `attr_digit` | TEXT | 8 | | — | 精度 |
| `attr_is_only` | TEXT | 4 | ✅ | `'0'` | 是否唯一 |
| `attr_cascade_colum` | TEXT | 50 | | — | 级联列 |
| `attr_data_source_flag` | TEXT | 4 | | — | 数据源标志 |
| `attr_data_source` | TEXT | 50 | | — | 数据源 |
| `attr_required` | TEXT | 4 | ✅ | `'0'` | 必填：`0`=否, `1`=是 |
| `attr_default_value` | TEXT | 50 | | — | 默认值 |
| `attr_example_value` | TEXT | 50 | | — | 示例值说明 |
| `attr_is_system` | TEXT | 4 | ✅ | `'0'` | 系统预设字段：`0`=自定义, `1`=系统预设🔒 |
| `attr_order` | INTEGER | 8 | ✅ | `0` | 排序 |
| `attr_desc` | TEXT | 50 | | — | 字段描述 |
| `attr_mapping` | TEXT | 4 | ✅ | `'00'` | 映射类型：`00`=本体模板表, `01`=业务领域模板表 |
| `attr_format` | TEXT | 4 | ✅ | `'0'` | 数据格式 |
| `ds_node_cnt` | INT | 8 | | `0` | 不合法传导下游节点数，0=仅自身 |
| `check` | TEXT | — | | `''` | 字段检查规则 |
| `check_val` | TEXT | — | | `''` | 字段检查返回值 |
| `check_msg` | TEXT | — | | `''` | 字段检查返回内容 |
| 9 通用字段(部分) | — | — | — | — | — |
| `create_id` | TEXT | 32 | 创建人 ID |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

**外键**：`ontol_model_id → ontol_model(id) ON DELETE CASCADE`

**M_ROOT/R_ROOT 种子字段速查**（M_ROOT 的字段子模型自动继承）：

| code | 归属 | 类型 | 长度 | order | 说明 |
|------|:--:|:--:|:--:|:--:|------|

#### 3. `ontol_model_scene` — 推演场景

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID 主键 |
| `name` | TEXT | 50 | ✅ | — | 场景名 |
| `code` | TEXT | 50 | | — | 编码 |
| `scene_desc` | TEXT | 50 | | — | 描述 |
| `parent_scene_id` | TEXT | 32 | | — | 父场景 ID |
| `scene_is_system` | TEXT | 4 | ✅ | `'0'` | 系统预设：`0`=自定义, `1`=系统预设 |
| 9 通用字段 | — | — | — | — | — |
| `create_id` | TEXT | 32 | 创建人 ID |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

**外键**：`parent_scene_id → ontol_model_scene(id) ON DELETE SET NULL`

> **定制化页面文件映射**：`ontol_model_scene.id` 同时作为定制化页面文件名，页面位于
> `webAPP/templates/pages/scene_chat_test_pages/{scene_id}.html`，通过
> `/scene-chat-custom?tree_id={scene_id}` 访问。该能力不新增数据库表，也不使用
> `ontol_scene_chat_page` 或 `ontol_scene_chat_page_prompt`；页面布局属于与场景记录解耦的文件资产。
> 创建场景时会创建缺失文件，删除场景不会自动删除该文件，文件清理由维护者显式执行。

#### 4. `ontol_scene_prompt` — 场景提示词

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID 主键 |
| `scene_id` | TEXT | 32 | ✅ | — | 场景 ID |
| `name` | TEXT | 50 | ✅ | — | 提示词名 |
| `prompt_content` | TEXT | — | ✅ | — | 提示词内容（长文本） |
| `prompt_desc` | TEXT | 50 | | — | 描述 |
| `prompt_description` | TEXT | 50 | | — | 描述（别名） |
| 9 通用字段 | — | — | — | — | — |
| `create_id` | TEXT | 32 | 创建人 ID |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

**外键**：`scene_id → ontol_model_scene(id) ON DELETE CASCADE`

#### 4.1 `ontol_scene_node` — 场景↔图节点关联（场景实体选择）

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID 主键 |
| `scene_id` | TEXT | 32 | ✅ | — | 场景 ID → `ontol_model_scene.id` |
| `node_id` | TEXT | 32 | ✅ | — | 图节点 `snowflake_id`（Memgraph 节点，按字符串存储） |
| `create_time` | TEXT | 32 | ✅ | `datetime('now')` | 创建时间 |
| `delete_flag` | TEXT | 2 | ✅ | `'0'` | 软删除 (0=正常, 1=已删除) |

**唯一约束**：`UNIQUE(scene_id, node_id)`

> **双语义共用（强制）**：该表既是「创建本体场景」第 1 步**已选实体**的落库位置，也是第 2 步**推演节点范围**的存储位置——两者是同一份数据。
> `/api/v1/scenes/{id}/runtime-config` 与 `/api/v1/scenes/{id}/entities` 均为**原子替换**（先 DELETE 再 INSERT），
> 因此任一入口保存都会覆盖整份节点集合，不会产生残留。

#### 4.2 `ontol_scene_reasoning_rule` — 场景专属推理规则

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID 主键 |
| `scene_id` | TEXT | 32 | ✅ | — | 场景 ID → `ontol_model_scene.id` |
| `rule_name` | TEXT | 50 | ✅ | — | 推理规则名称 |
| `create_time` | TEXT | 32 | ✅ | `datetime('now')` | 创建时间 |
| `delete_flag` | TEXT | 2 | ✅ | `'0'` | 软删除 (0=正常, 1=已删除) |

**唯一约束**：`UNIQUE(scene_id, rule_name)`
**外键**：`scene_id → ontol_model_scene(id) ON DELETE CASCADE`

> 上述两张表在库中已存在并被 `/api/v1/scenes/{id}/runtime-config` 使用，此前未登记于本文档，现补录（编号顺延为 4.1 / 4.2，不打乱既有 §1–§71 编号）。

#### 4.3 `ontol_scene_category` — 场景分类树

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|------|------|:--:|--------|------|
| `id` | TEXT | ✅ | — | UUID 主键 |
| `name` | TEXT | ✅ | `''` | 分类名称 |
| `code` | TEXT | ✅ | `''` | 分类编码 |
| `parent_id` | TEXT | ✅ | `''` | 父分类 ID；空串表示顶级分类 |
| `category_desc` | TEXT | ✅ | `''` | 分类说明 |
| `sort_order` | INTEGER | ✅ | `0` | 同级排序值 |
| `create_time` / `update_time` | TEXT | ✅ | `datetime('now')` / `''` | 创建、更新时间 |
| `delete_flag` | TEXT | ✅ | `'0'` | 软删除标记 |

**索引**：`idx_scene_category_parent(parent_id, sort_order)`。

> `parent_id` 为应用层维护的树关系，DDL 不声明 SQLite 外键。删除分类前必须不存在活动子分类；删除时会在同一事务内软删除其活动分类分配。

#### 4.4 `ontol_scene_category_assignment` — 场景↔分类分配

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|------|------|:--:|--------|------|
| `id` | TEXT | ✅ | — | UUID 主键 |
| `scene_id` | TEXT | ✅ | — | `ontol_model_scene.id` 的逻辑关联 |
| `category_id` | TEXT | ✅ | — | `ontol_scene_category.id` 的逻辑关联 |
| `create_time` / `update_time` | TEXT | ✅ | `datetime('now')` / `''` | 创建、更新时间 |
| `delete_flag` | TEXT | ✅ | `'0'` | 软删除标记 |

**唯一约束**：`UNIQUE(scene_id, category_id)`。
**索引**：`idx_scene_category_assignment_scene(scene_id, delete_flag)`、`idx_scene_category_assignment_category(category_id, delete_flag)`。

> 一个场景可对应多个活动分类。保存分配使用单事务“先软删当前活动分配，再恢复或新增目标分配”；软删场景时也会在同一事务中软删其活动分配，避免悬挂关联。

### B. 业务领域域（4 张表）

#### 5. `ontol_domain_model` — 业务实例模板

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID 主键 |
| `name` | TEXT | 50 | ✅ | `''` | 模板名 |
| `code` | TEXT | 50 | ✅ | `''` | 业务编码（**唯一索引**） |
| `domain_parent_id` | TEXT | 32 | | — | 父模板 ID（树形结构；根实体为 `NULL`） |
| `domain_parent_relation_type` | TEXT | 32 | ✅ | — | 父级链接语义：必填且仅允许精确值 `R_SUBCLASS_OF`（字段继承）或 `R_CONTAINS`（业务包含）；无默认值，父级变更时必须同时显式写入；仅继承关系参与字段级联 |
| `domain_level` | INTEGER | 8 | ✅ | `0` | 层级 |
| `domain_description` | TEXT | 50 | | — | 描述 |
| `domain_synonym` | TEXT | 50 | | — | 同义词（匹配用，逗号分隔） |
| `query_variant` | TEXT | 50 | | — | 错意词/变体词（匹配用，逗号分隔） |
| `ontol_model_id` | TEXT | 32 | | `M_ENTITY` | 关联本体模型 ID（默认实体类型） |
| `db_dynamic_source` | TEXT | — | | — | 动态 SQL/JSON 数据源配置（对齐推理机 `db_dynamic_source` 裂变配置） |
| `version` | INTEGER | 8 | ✅ | `1` | 服务端资产数据版本；创建固定 `1`，模板本身或字段每次保存时按当前值原子递增，客户端/导入/upsert 不可写，生成原始图时同步到图节点 |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 6. `ontol_domain_attr` — 业务领域字段

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID 主键 |
| `domain_model_id` | TEXT | 32 | ✅ | — | 所属领域模板 ID |
| `name` | TEXT | 50 | ✅ | — | 字段中文名 |
| `code` | TEXT | 50 | ✅ | — | 字段编码 |
| `attr_data_type` | TEXT | 4 | ✅ | `00` | 数据类型编码 |
| `attr_length` | TEXT | 8 | | — | 长度 |
| `attr_digit` | TEXT | 8 | | — | 精度 |
| `attr_is_only` | TEXT | 4 | ✅ | `'0'` | 是否唯一 |
| `attr_cascade_colum` | TEXT | 50 | | — | 级联列 |
| `attr_data_source_flag` | TEXT | 4 | | — | 数据源标志 |
| `attr_data_source` | TEXT | 50 | | — | 数据源 |
| `attr_required` | TEXT | 4 | ✅ | `'0'` | 必填：`0`=否, `1`=是 |
| `attr_default_value` | TEXT | 50 | | — | 默认值 |
| `attr_is_system` | TEXT | 4 | ✅ | `'0'` | 系统预设字段 |
| `attr_order` | INTEGER | 8 | ✅ | `0` | 排序 |
| `attr_desc` | TEXT | 50 | | — | 字段描述 |
| `attr_format` | TEXT | 4 | ✅ | `'0'` | 数据格式示例 |
| `check` | TEXT | 50 | | — | 字段检查规则 |
| `check_val` | TEXT | 50 | | — | 字段检查返回值 |
| `check_msg` | TEXT | 50 | | — | 字段检查返回内容 |
| 9 通用字段(部分) | — | — | — | — | — |
| `create_id` | TEXT | 32 | 创建人 ID |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

**外键**：`domain_model_id → ontol_domain_model(id) ON DELETE CASCADE`

#### 7. `ontol_feature_model` — 实体下游非实体特征本体表

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID 主键 |
| `name` | TEXT | 50 | ✅ | `''` | 模板名 |
| `code` | TEXT | 50 | ✅ | `''` | 编码（**唯一索引**） |
| `feature_parent_id` | TEXT | 32 | | — | 父模板 ID（树形结构） |
| `feature_level` | INTEGER | 8 | ✅ | `0` | 层级 |
| `feature_description` | TEXT | 50 | | — | 描述 |
| `feature_synonym` | TEXT | 50 | | — | 同义词（匹配用） |
| `ontol_domain_model_id` | TEXT | 32 | | — | 关联领域模型 ID |
| `db_dynamic_source` | TEXT | — | | — | 动态 SQL/JSON 数据源配置（对齐推理机 `db_dynamic_source` 裂变配置） |
| `relation_type` | TEXT | 50 | | `''` | 关系类型（R_* 开头，下拉查询 R_* 关系类型） |
| `version` | INTEGER | 8 | ✅ | `1` | 服务端资产数据版本；创建固定 `1`，特征本体或字段每次保存时按当前值原子递增，客户端/导入/upsert 不可写，生成原始图时同步到图节点 |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `ontol_model_id` | TEXT | 32 | 关联本体模型 ID |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 8. `ontol_feature_attr` — 实体特征本体字段表

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID 主键 |
| `feature_model_id` | TEXT | 32 | ✅ | — | 所属特征本体模板 ID |
| `name` | TEXT | 50 | ✅ | — | 节点中文名 |
| `code` | TEXT | 50 | ✅ | — | 节点编码 |
| `order` | INTEGER | 8 | ✅ | `0` | 排序 |
| `ontol_model_id` | TEXT | 32 | | — | 领域模型类型 ID |
| 6 通用字段 | — | — | — | — | — |
| `attr_cascade_colum` | TEXT | 255 | 级联字段 |
| `attr_data_source` | TEXT | 255 | 数据来源 |
| `attr_data_source_flag` | TEXT | 4 | 数据来源标志 |
| `attr_data_type` | TEXT | 4 | 数据类型编码 (00=TEXT/01=INT/02=FLOAT/03=DATE/04=DATETIME/05=JSON) |
| `attr_default_value` | TEXT | 255 | 默认值 |
| `attr_desc` | TEXT | 255 | 字段描述 |
| `attr_digit` | TEXT | 4 | 小数位数 |
| `attr_format` | TEXT | 255 | 格式 |
| `attr_is_only` | TEXT | 4 | 是否唯一 |
| `attr_is_system` | TEXT | 4 | 系统预设字段 |
| `attr_length` | TEXT | 8 | 字段长度 |
| `attr_order` | TEXT | 8 | 字段排序 |
| `attr_required` | TEXT | 4 | 是否必填 |
| `check` | TEXT | 255 | 校验规则 |
| `check_msg` | TEXT | 255 | 校验消息 |
| `check_val` | TEXT | 255 | 校验值 |
| `create_id` | TEXT | 32 | 创建人 ID |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

**外键**：`feature_model_id → ontol_feature_model(id) ON DELETE CASCADE`

> **约束**：特征本体必须绑定非实体本体类型，不能使用 `M_ENTITY`。业务实体及其层级必须维护在 `ontol_domain_model` 的 `domain_parent_id` 树中；特征本体仅用于绑定、过滤实体的下游非实体本体，不参与业务实体树。

> **图数据映射**：生成原始图时，领域实体节点使用 `source_id = ontol_domain_model.id`，特征本体节点使用 `source_id = ontol_feature_model.id`；`template_id` 保留为兼容映射。`source_id` 是原始资产的增量同步键，不能以 `name` 作为图生成身份键。原始边使用稳定的资产关系键作为 `source_id`；资产关系解绑或重定向时只允许删除该原始边，原始节点必须保留。推理副本的唯一追溯键是 `source_id + copy_version`，但其 `source_id` 的值为原始图元素的 `snowflake_id`；原始图生成、场景实体选择均不得匹配或修改 `copy_version` 非空的数据。

---

### C. 语义转换域（3 张表）

#### 9. `ontol_semantic_mapping_type` — 语义分类表

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID 主键 |
| `name` | TEXT | 50 | ✅ | — | 语义分类名 |
| `code` | TEXT | 50 | | `''` | 编码，不可重复 |
| `ontol_semantic_mapping_content` | TEXT | 50 | | — | 分类说明 |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 10. `ontol_semantic_mapping` — 语义翻译映射表

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID 主键 |
| `scene_id` | TEXT | 32 | ✅ | — | 场景 ID |
| `name` | TEXT | 50 | ✅ | — | 翻译名 |
| `code` | TEXT | 50 | | `''` | 编码，不可重复 |
| `dictionary_type_id` | TEXT | 32 | | — | 词典类型 ID → ontol_semantic_mapping_type |
| `translation` | TEXT | 50 | | — | 翻译值 |
| `dictionary_content` | TEXT | 50 | | — | 翻译说明内容 |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

**外键**：`scene_id → ontol_model_scene(id) ON DELETE CASCADE`, `dictionary_type_id → ontol_semantic_mapping_type(id) ON DELETE SET NULL`

#### 11. `ontol_scene_semantic_relation` — 场景↔语义分类关联表

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID 主键 |
| `scene_id` | TEXT | 32 | ✅ | — | 场景 ID |
| `semantic_mapping_type_id` | TEXT | 32 | | — | 语义分类 ID → ontol_semantic_mapping_type |
| `name` | TEXT | 50 | ✅ | `''` | — |
| `code` | TEXT | 50 | ✅ | `''` | — |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

**外键**：`scene_id → ontol_model_scene(id) ON DELETE CASCADE`, `semantic_mapping_type_id → ontol_semantic_mapping_type(id) ON DELETE SET NULL`

---

### D. 字典域（3 张表）

#### 12. `ontol_dictionary_type` — 字典域 / 词条分类表

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID 主键 |
| `parent_id` | TEXT | 32 | | — | 父字典域 ID（树形结构） |
| `name` | TEXT | 50 | ✅ | — | 字典域名 |
| `dictionary_description` | TEXT | 50 | | — | 描述 |
| `is_system` | TEXT | 4 | ✅ | `'0'` | 系统预设 |
| `create_time` | TEXT | 32 | ✅ | `datetime('now')` | — |
| `delete_flag` | TEXT | 4 | ✅ | `'0'` | — |
| `create_user` | TEXT | 32 | 创建人 |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

**外键**：`parent_id → ontol_dictionary_type(id) ON DELETE SET NULL`

> 此表无 `code`/`create_user`/`update_time`/`update_user`。

#### 13. `ontol_scene_dictionary` — 词典词条

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID 主键 |
| `scene_id` | TEXT | 32 | ✅ | — | 场景 ID |
| `name` | TEXT | 50 | ✅ | — | 词条名 |
| `code` | TEXT | 50 | | — | 编码 |
| `dictionary_type_id` | TEXT | 32 | | — | 词典类型 ID |
| `dictionary_content` | TEXT | 50 | | — | 内容 |
| `translation` | TEXT | 50 | | — | 翻译 |
| 简化通用字段 | — | — | — | — | `create_time,delete_flag,is_system` |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

**外键**：`scene_id → ontol_model_scene(id)`, `dictionary_type_id → ontol_dictionary_type(id)`

#### 14. `ontol_scene_dictionary_relation` — 场景↔词典域名/分类关联

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `scene_id` | TEXT | 32 | ✅ | — | 场景 ID |
| `ontol_dictionary_type_id` | TEXT | 32 | | — | 字典域 ID |
| `name` | TEXT | 50 | ✅ | `''` | — |
| `code` | TEXT | 50 | ✅ | `''` | — |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `ontol_scene_dictionary_id` | TEXT | 32 | 关联词典词条 ID |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

**外键**：`scene_id → ontol_model_scene(id)`, `ontol_dictionary_type_id → ontol_dictionary_type(id) ON DELETE SET NULL`

---

### E. 数据源与 MCP 域（6 张表）

#### 15. `ontol_datasource_type` — 数据源类型

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | — | 类型名 |
| `code` | TEXT | 50 | | `''` | 业务编码（DB_MYSQL/DS_MEMGRAPH/DS_SQLITE/DB_ORACLE） |
| `datasource_description` | TEXT | 50 | | — | 描述 |
| `is_system` | TEXT | 4 | ✅ | `'0'` | — |
| `create_time` | TEXT | 32 | ✅ | `datetime('now')` | — |
| `delete_flag` | TEXT | 4 | ✅ | `'0'` | — |
| `create_user` | TEXT | 32 | 创建人 |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 16. `ontol_datasource` — 数据源配置

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | INTEGER | 8 | ✅ | — | 自增主键（特殊：非 UUID） |
| `name` | TEXT | 50 | ✅ | — | 数据源名 |
| `code` | TEXT | 50 | ✅ | `''` | 编码，本表唯一 |
| `username` | TEXT | 50 | ✅ | `''` | 用户名 |
| `url_path` | TEXT | — | ✅ | `''` | 连接 URL/路径 |
| `password` | TEXT | — | ✅ | `''` | 密码 |
| `config_extra` | TEXT | — | ✅ | `'{}'` | 额外配置 JSON |
| `status` | INTEGER | 8 | ✅ | `1` | 状态 |
| `created_by` | TEXT | 32 | ✅ | `''` | 创建人 |
| `create_time` | TEXT | 32 | ✅ | `datetime('now')` | — |
| `ontol_datasource_type_id` | TEXT | 32 | | — | 类型 ID |
| `is_system` | TEXT | 4 | ✅ | `'0'` | — |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

> 主键 `id` 为 INTEGER 自增。

#### 17. `ontol_datasource_log` — 数据源同步日志

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `ontol_datasource_id` | TEXT | 32 | ✅ | — | 数据源 ID |
| `biz_id` | TEXT | 32 | ✅ | `''` | 业务 ID |
| `batch_no` | TEXT | 50 | | — | 批次号 |
| `create_time` | TEXT | 32 | ✅ | `datetime('now')` | — |
| `is_system` | TEXT | 4 | ✅ | `'0'` | — |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

---

#### 17.1 `ontol_mcp_server` — MCP 服务登记

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` / `name` | TEXT | 服务唯一标识；归档后可用同名记录恢复 |
| `transport` | TEXT | `sse` / `streamable_http` / `stdio` |
| `endpoint` / `command` / `args_json` | TEXT | 远程连接或受白名单约束的 Stdio 启动信息 |
| `headers_cipher` / `env_cipher` | TEXT | 由 `MCP_ENCRYPTION_KEY` 加密的凭据 |
| `enabled` / `status` | INTEGER / TEXT | 服务开关及健康状态；`deleted` 表示归档 |
| `discovery_completed` | INTEGER | 仅成功发现后工具才可能被 Agent 使用 |
| `deleted_at` / `deleted_by` | TEXT | 归档时间及操作者；不物理删除审计 |

#### 17.2 `ontol_mcp_tool` — MCP 工具发现目录

| 字段 | 类型 | 说明 |
|------|------|------|
| `server_id` / `name` | TEXT | 服务内工具唯一键 |
| `input_schema_json` / `annotations_json` | TEXT | MCP 服务声明的工具契约 |
| `enabled` | INTEGER | 默认 `0`；须显式授权后方可注入 Agent |

#### 17.3 `ontol_mcp_audit_log` — MCP 操作审计

| 字段 | 类型 | 说明 |
|------|------|------|
| `server_id` / `action` / `status` | TEXT | 服务、操作类型和结果 |
| `actor_id` / `actor_ip` | TEXT | 经 JWT 校验的操作者与请求来源 |
| `message` / `details_json` | TEXT | 已脱敏的结果与上下文；服务归档后仍保留 |

---

### F. LLM 配置域（2 张表）

#### 18. `ontol_llm_type_config` — LLM 类型配置

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | — | provider 名 |
| `llm_description` | TEXT | 50 | | — | 描述 |
| `is_system` | TEXT | 4 | ✅ | `'0'` | — |
| `create_time` | TEXT | 32 | ✅ | `datetime('now')` | — |
| `delete_flag` | TEXT | 4 | ✅ | `'0'` | — |
| `create_user` | TEXT | 32 | 创建人 |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 19. `ontol_llm_config` — LLM 模型实例配置

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `llm_type_config_id` | TEXT | 32 | | — | 类型 ID |
| `name` | TEXT | 50 | ✅ | — | 模型名 |
| `llm_model` | TEXT | 50 | | — | 模型标识 |
| `llm_url` | TEXT | — | | — | API URL（长文本） |
| `llm_key` | TEXT | — | | — | API Key AES 加密（长文本） |
| `llm_description` | TEXT | 50 | | — | 描述 |
| `temperature` | REAL | 8,4 | ✅ | `0` | 温度 |
| `max_tokens` | INTEGER | 8 | ✅ | `8192` | 最大 Token |
| `timeout` | INTEGER | 8 | ✅ | `120` | 超时秒数 |
| `create_time` | TEXT | 32 | ✅ | `datetime('now')` | — |
| `delete_flag` | TEXT | 4 | ✅ | `'0'` | — |
| `is_system` | TEXT | 4 | ✅ | `'0'` | — |
| `create_user` | TEXT | 32 | 创建人 |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

---

### G. 审计与日志域（1 张表）

#### 20. `ontol_audit_log` — 审核记录流水

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `node_id` | TEXT | 32 | ✅ | — | 节点 snowflake_id |
| `batch_id` | TEXT | 32 | ✅ | — | 批次 ID |
| `trigger_source` | TEXT | 50 | ✅ | `MANUAL` | 触发来源 |
| `prompt_template` | TEXT | — | | — | 提示词模板（长文本） |
| `audit_status` | TEXT | 4 | ✅ | `REVIEW` | 审核状态 |
| `llm_score` | REAL | 8,4 | | — | LLM 评分 |
| `fail_reason` | TEXT | 50 | | — | 失败原因 |
| `suggested_data` | TEXT | — | | — | 建议数据 JSON |
| `input_snapshot` | TEXT | — | | — | 输入快照 JSON |
| `llm_raw_output` | TEXT | — | | — | LLM 原始输出（长文本） |
| `token_usage` | TEXT | 50 | | — | Token 用量 |
| `model_version` | TEXT | 50 | | — | 模型版本 |
| `duration_ms` | INTEGER | 8 | | — | 耗时毫秒 |
| `reviewer_id` | TEXT | 32 | | — | 审核人 ID |
| `review_comment` | TEXT | 50 | | — | 审核备注 |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

---

### H. 上传日志域（1 张表）

#### 21. `ontol_upload_log` — 上传监管日志

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `filename` | TEXT | 50 | ✅ | `''` | 文件名 |
| `file_size` | INTEGER | 8 | ✅ | `0` | 文件大小 |
| `file_type` | TEXT | 50 | ✅ | `''` | 文件类型 |
| `parse_model_id` | TEXT | 32 | ✅ | `''` | 模型 ID |
| `current_step` | TEXT | 50 | ✅ | `uploaded` | 当前步骤 |
| `step_upload_status` | TEXT | 4 | ✅ | `pending` | Step1 上传状态 |
| `step_upload_msg` | TEXT | 50 | ✅ | `''` | Step1 消息 |
| `step_parse_status` | TEXT | 4 | ✅ | `pending` | Step2 解析状态 |
| `step_parse_duration_ms` | INTEGER | 8 | ✅ | `0` | Step2 耗时 |
| `step_parse_msg` | TEXT | 50 | ✅ | `''` | Step2 消息 |
| `step_fill_status` | TEXT | 4 | ✅ | `pending` | Step3 填值状态 |
| `step_fill_duration_ms` | INTEGER | 8 | ✅ | `0` | Step3 耗时 |
| `step_fill_msg` | TEXT | 50 | ✅ | `''` | Step3 消息 |
| `step_import_status` | TEXT | 4 | ✅ | `pending` | Step4 导入状态 |
| `step_import_duration_ms` | INTEGER | 8 | ✅ | `0` | Step4 耗时 |
| `step_import_msg` | TEXT | 50 | ✅ | `''` | Step4 消息 |
| `import_progress` | TEXT | — | ✅ | `'{}'` | 导入进度 JSON |
| `entity_count` | INTEGER | 8 | ✅ | `0` | 实体数 |
| `relationship_count` | INTEGER | 8 | ✅ | `0` | 关系数 |
| `nodes_created` | INTEGER | 8 | ✅ | `0` | 创建节点数 |
| `edges_created` | INTEGER | 8 | ✅ | `0` | 创建边数 |
| `filled_count` | INTEGER | 8 | ✅ | `0` | 填值数 |
| `chunks_total` | INTEGER | 8 | ✅ | `0` | 分块总数 |
| `chunks_success` | INTEGER | 8 | ✅ | `0` | 分块成功数 |
| `chunks_failed` | INTEGER | 8 | ✅ | `0` | 分块失败数 |
| `parse_snapshot` | TEXT | — | ✅ | `''` | 解析快照 JSON |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

---

### I. 对话域（3 张表）

#### 22. `ontol_char` — 对话主表

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | chat_id，对话唯一标识 |
| `name` | TEXT | 50 | ✅ | `''` | 对话名 |
| `code` | TEXT | 50 | ✅ | `''` | 编码 |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 23. `ontol_char_scene_relation` — 对话↔场景绑定

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `scene_id` | TEXT | 32 | | — | 场景 ID |
| `chat_id` | TEXT | 32 | 关联对话 ID → ontol_char.id |
| `create_id` | TEXT | 32 | 创建人 ID |
| `create_time` | TEXT | 32 | 创建时间 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |

> 运行时动态创建表，不在 DDL 中。

#### 24. `ontol_chat_cope_version_relation` — 对话↔副本绑定

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | — |
| `code` | TEXT | 50 | ✅ | `''` | — |
| `chat_id` | TEXT | 32 | ✅ | `''` | 对话 ID |
| `cope_version_id` | TEXT | 32 | ✅ | `''` | 副本 ID |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

---

### J. 推演副本域（2 张表）

#### 25. `ontol_cope_config` — 副本配置

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 副本名 |
| `code` | TEXT | 50 | ✅ | `''` | 编码 |
| `cope_version_status` | TEXT | 4 | ✅ | `00` | 状态编码，见 status_const.py |
| `cope_mode` | TEXT | 4 | ✅ | `02` | 推演模式：`00`=最短 `01`=最优(权重) `02`=全链路 `03`=最小代价 `04`=最大价值 |
| `max_depth` | INT | 4 | ✅ | `10` | 推理最高深度 (1~20) |
| `precondition` | TEXT | — | ✅ | `''` | 前置条件（前置属性 DSL，与推理机节点 precondition 同语义） |
| `weight_mode` | TEXT | 10 | ✅ | `highest` | 权重模式 highest/lowest（01 最优模式用） |
| `description` | TEXT | 50 | ✅ | `''` | 描述 |
| `confidence` | REAL | 8,4 | ✅ | `0.8` | 置信度阈值 |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 26. `ontol_cope_version_relation` — 副本初始节点关联

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `ontol_cope_config_id` | TEXT | 32 | ✅ | `''` | 副本 ID |
| `init_note_id` | TEXT | — | ✅ | `''` | 初始节点 ID（逗号分隔，长文本） |
| `init_note_name` | TEXT | — | ✅ | `''` | 初始节点名（逗号分隔，长文本） |
| `target_note_id` | TEXT | — | ✅ | `''` | 目标节点 ID（长文本，必填） |
| `target_note_name` | TEXT | — | ✅ | `''` | 目标节点名（长文本） |
| `init_rel_id` | TEXT | — | ✅ | `''` | 初始方向 ID（寻路起始边 snowflake_id） |
| `init_rel_name` | TEXT | — | ✅ | `''` | 初始方向名称（寻路起始边名称） |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

---

#### 27a. `ontol_situation_cope_config` — 态势推演副本配置

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 副本名 |
| `code` | TEXT | 50 | ✅ | `''` | 编码 |
| `cope_version_status` | TEXT | 4 | ✅ | `00` | 状态编码，见 status_const.py |
| `cope_mode` | TEXT | 4 | ✅ | `02` | 推演模式：`00`=最短 `01`=最优 `02`=全链路 `03`=最小代价 `04`=最大价值 |
| `max_depth` | INT | 4 | ✅ | `10` | 推理最高深度 (1~20) |
| `precondition` | TEXT | — | ✅ | `''` | 前置条件（前置属性 DSL，与推理机节点 precondition 同语义） |
| `weight_mode` | TEXT | 10 | ✅ | `highest` | 权重模式 highest/lowest（01 最优模式用） |
| `description` | TEXT | 50 | ✅ | `''` | 描述 |
| `confidence` | REAL | 8,4 | ✅ | `0.8` | 置信度阈值 |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 27b. `ontol_situation_cope_version_relation` — 态势推演副本初始节点关联

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `ontol_situation_cope_config_id` | TEXT | 32 | ✅ | `''` | 副本 ID |
| `init_note_id` | TEXT | — | ✅ | `''` | 初始节点 ID |
| `init_note_name` | TEXT | — | ✅ | `''` | 初始节点名 |
| `target_note_id` | TEXT | — | ✅ | `''` | 目标节点 ID |
| `target_note_name` | TEXT | — | ✅ | `''` | 目标节点名 |
| `init_rel_id` | TEXT | — | ✅ | `''` | 初始方向 ID |
| `init_rel_name` | TEXT | — | ✅ | `''` | 初始方向名称 |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 27c. `ontol_chat_situation_cope_version_relation` — 对话↔态势推演副本绑定

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 名称 |
| `code` | TEXT | 50 | ✅ | `''` | 编码 |
| `chat_id` | TEXT | 32 | ✅ | `''` | 对话 ID |
| `cope_version_id` | TEXT | 32 | ✅ | `''` | 副本版本 ID |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

---

### K. 动态接口域（2 张表）

#### 27. `ontol_dynamic_api_type` — 接口类型

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | — | 类型名 |
| `function_description` | TEXT | 50 | | — | 描述 |
| `is_system` | TEXT | 4 | ✅ | `'0'` | — |
| `create_time` | TEXT | 32 | ✅ | `datetime('now')` | — |
| `delete_flag` | TEXT | 4 | ✅ | `'0'` | — |
| `create_user` | TEXT | 32 | 创建人 |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 28. `ontol_dynamic_api` — 动态接口配置

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `dynamic_api_type_id` | TEXT | 32 | | — | 类型 ID |
| `code` | TEXT | 50 | ✅ | — | 编码 |
| `name` | TEXT | 50 | ✅ | `''` | 接口名 |
| `dynamic_api_classpath` | TEXT | — | | — | url地址 |
| `request_type` | TEXT | 2 | ✅ | `00` | 请求方式（00=GET 01=POST） |
| `content_type` | TEXT | 2 | ✅ | `00` | 数据格式（00=application/json 01=application/x-www-form-urlencoded 02=multipart/form-data 03=text/plain） |
| `dynamic_api_timeout_ms` | INTEGER | 8 | ✅ | `30000` | 超时毫秒 |
| `dynamic_api_max_retry` | INTEGER | 8 | ✅ | `0` | 最大重试 |
| `status` | INTEGER | 8 | ✅ | `1` | 状态 |
| `description` | TEXT | 50 | | — | 描述 |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

---

### L. 项目管理域（2 张表）

#### 29. `ontol_project_management` — 项目管理

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 项目名 |
| `code` | TEXT | 50 | ✅ | `''` | 项目编码（唯一） |
| `project_desc` | TEXT | 50 | ✅ | `''` | 项目描述 |
| `status` | TEXT | 4 | ✅ | `'0'` | 状态：`0`=开启, `1`=关闭, `2`=归档 |
| `biz_data_path` | TEXT | — | ✅ | `''` | 业务数据信息表路径 |
| `graph_data_path` | TEXT | — | ✅ | `''` | 本体信息表（图）路径 |
| `chromadb_path` | TEXT | — | ✅ | `''` | ChromaDB 向量数据库路径 |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 29.2 `ontol_project_role_relation` — 项目-角色绑定

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 绑定名称 |
| `code` | TEXT | 50 | ✅ | `''` | 绑定编码 |
| `project_id` | TEXT | 32 | ✅ | `''` | 项目 ID → `ontol_project_management.id` |
| `role_id` | TEXT | 32 | ✅ | `''` | 角色 ID → `ontol_sys_role.id`(ontol_sys.db) |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

> 唯一约束：同一项目下角色不可重复 (`project_id, role_id` 联合唯一)。

---

### M. 系统管理域（RBAC，14 张表，**仅存在于 ontol_sys.db**）

> ⚠️ `ontol.db` 中不包含系统管理表。DDL 由 `_ensure_sys_db()` 直接在 `ontol_sys.db` 创建，种子数据由 `seed_default_data()` 通过 `_sys_conn._exec()` 写入。

#### 30. `ontol_sys_user` — 用户表

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 用户名 |
| `code` | TEXT | 50 | ✅ | `''` | 编码 |
| `password` | TEXT | — | ✅ | `''` | 密码 SHA-256 加盐（长文本） |
| `email` | TEXT | 50 | ✅ | `''` | 邮箱 |
| `phone` | TEXT | 50 | ✅ | `''` | 手机 |
| `org_id` | TEXT | 32 | ✅ | `''` | 组织 ID |
| `status` | TEXT | 4 | ✅ | `'1'` | `1`=启用, `0`=禁用 |
| `theme` | TEXT | 4 | ✅ | `'00'` | `00`=黑夜, `01`=白天 |
| `lang` | TEXT | 8 | ✅ | `'zh_CN'` | 语言偏好 |
| `current_project` | TEXT | 32 | ✅ | `''` | 当前项目 ID |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 31. `ontol_sys_role` — 角色表

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 角色名 |
| `code` | TEXT | 50 | ✅ | `''` | 角色编码 |
| `description` | TEXT | 50 | ✅ | `''` | 描述 |
| `status` | TEXT | 4 | ✅ | `'1'` | `1`=启用, `0`=禁用 |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 32. `ontol_sys_permission` — 权限表

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 权限名 |
| `code` | TEXT | 50 | ✅ | `''` | `<resource>:<action>` |
| `perm_type` | TEXT | 50 | ✅ | `''` | `action`=按钮, `menu`=菜单 — 常量见 [rbac_const.py](../business/dynamic_constant/rbac_const.py) |
| `module` | TEXT | 50 | ✅ | `''` | 所属模块 |
| `description` | TEXT | 50 | ✅ | `''` | 描述 |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 33. `ontol_sys_menu` — 菜单表

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 菜单名 |
| `code` | TEXT | 50 | ✅ | `''` | 编码 |
| `path` | TEXT | — | ✅ | `''` | 路径（长文本） |
| `parent_id` | TEXT | 32 | ✅ | `''` | 父菜单 ID |
| `sort_order` | INTEGER | 8 | ✅ | `0` | 排序 |
| `icon` | TEXT | 50 | ✅ | `''` | 图标 |
| `menu_type` | TEXT | 50 | ✅ | `''` | `action`=目录, `menu`=菜单 — 常量见 [rbac_const.py](../business/dynamic_constant/rbac_const.py) |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

> **定制化页面菜单约束**：场景管理下的系统菜单 `id=47` 使用路径 `/scene-chat-custom`。场景选择参数为
> `tree_id`；`id` 不表示场景。系统库初始化会把同一父菜单下遗留的 `/scene-chat-test` 记录合并到规范菜单，
> 迁移角色菜单关联并软删除重复记录；旧路径不提供页面路由或重定向。

#### 34. `ontol_sys_dept` — 部门表

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 部门名 |
| `code` | TEXT | 50 | ✅ | `''` | 编码 |
| `parent_id` | TEXT | 32 | ✅ | `'0'` | 父部门 ID |
| `dept_level` | INTEGER | 8 | ✅ | `1` | 层级 |
| `leader` | TEXT | 50 | ✅ | `''` | 负责人 |
| `sort_order` | INTEGER | 8 | ✅ | `0` | 排序 |
| `status` | TEXT | 4 | ✅ | `'1'` | 状态 |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 35. `ontol_sys_role_group` — 角色组表

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 组名 |
| `code` | TEXT | 50 | ✅ | `''` | 编码 |
| `role_ids` | TEXT | — | ✅ | `''` | 角色 ID 列表（长文本） |
| `description` | TEXT | 50 | ✅ | `''` | 描述 |
| `status` | TEXT | 4 | ✅ | `'1'` | 状态 |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 36. `ontol_sys_user_role` — 用户-角色关联

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 关联名称 |
| `code` | TEXT | 50 | ✅ | `''` | 关联编码 |
| `user_id` | TEXT | 32 | ✅ | `''` | 用户 ID → `ontol_sys_user.id` |
| `role_id` | TEXT | 32 | ✅ | `''` | 角色 ID → `ontol_sys_role.id` |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 37. `ontol_sys_user_dept` — 用户-部门关联

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 关联名称 |
| `code` | TEXT | 50 | ✅ | `''` | 关联编码 |
| `user_id` | TEXT | 32 | ✅ | `''` | 用户 ID → `ontol_sys_user.id` |
| `org_id` | TEXT | 32 | ✅ | `''` | 部门/组织 ID |
| `is_primary` | TEXT | 4 | ✅ | `'0'` | `1`=主部门, `0`=兼岗 |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 38. `ontol_sys_role_permission` — 角色-权限关联

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 关联名称 |
| `code` | TEXT | 50 | ✅ | `''` | 关联编码 |
| `role_id` | TEXT | 32 | ✅ | `''` | 角色 ID → `ontol_sys_role.id` |
| `permission_id` | TEXT | 32 | ✅ | `''` | 权限 ID → `ontol_sys_permission.id` |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

> 角色权限分配控制按钮级操作权限。一个角色可配多个权限，一个权限可分配给多个角色。

#### 39. `ontol_sys_role_menu` — 角色-菜单关联

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 关联名称 |
| `code` | TEXT | 50 | ✅ | `''` | 关联编码 |
| `role_id` | TEXT | 32 | ✅ | `''` | 角色 ID → `ontol_sys_role.id` |
| `menu_id` | TEXT | 32 | ✅ | `''` | 菜单 ID → `ontol_sys_menu.id` |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

> 角色菜单分配控制导航栏可见菜单项。一个角色可配多个菜单，一个菜单可分配给多个角色。

#### 40. `ontol_sys_role_scene_relation` — 角色-场景关联

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 关联名称 |
| `code` | TEXT | 50 | ✅ | `''` | 关联编码 |
| `role_id` | TEXT | 32 | ✅ | `''` | 角色 ID → `ontol_sys_role.id` |
| `model_scene_id` | TEXT | 32 | ✅ | `''` | 场景 ID → `ontol_model_scene.id` |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 41. `ontol_sys_role_group_relation` — 角色-角色组关联

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 关联名称 |
| `code` | TEXT | 50 | ✅ | `''` | 关联编码 |
| `role_group_id` | TEXT | 32 | ✅ | `''` | 角色组 ID → `ontol_sys_role_group.id` |
| `role_id` | TEXT | 32 | ✅ | `''` | 角色 ID → `ontol_sys_role.id` |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 42. `ontol_sys_oper_log` — 操作日志

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 日志名称 |
| `code` | TEXT | 50 | ✅ | `''` | 日志编码 |
| `operator_id` | TEXT | 32 | ✅ | `''` | 操作人 ID |
| `operator_name` | TEXT | 50 | ✅ | `''` | 操作人姓名 |
| `module` | TEXT | 50 | ✅ | `''` | 操作模块 |
| `operation_type` | TEXT | 50 | ✅ | `''` | 操作类型（ADD/EDIT/DELETE/...） |
| `request_method` | TEXT | 8 | ✅ | `''` | HTTP 方法 |
| `request_url` | TEXT | — | ✅ | `''` | 请求 URL（长文本） |
| `request_params` | TEXT | — | | `null` | 请求参数（长文本） |
| `response_result` | TEXT | — | | `null` | 响应结果（长文本） |
| `cost_time` | INTEGER | 8 | ✅ | `0` | 耗时 (ms) |
| `status` | TEXT | 4 | ✅ | `'1'` | `1`=成功, `0`=失败 |
| `error_msg` | TEXT | 50 | | `null` | 错误信息 |
| `operate_time` | TEXT | 32 | ✅ | `datetime('now')` | 操作时间 |
| `operate_ip` | TEXT | 50 | ✅ | `''` | 操作 IP |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 43. `ontol_sys_login_log` — 登录日志

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 日志名称 |
| `code` | TEXT | 50 | ✅ | `''` | 日志编码 |
| `user_id` | TEXT | 32 | ✅ | `''` | 用户 ID |
| `username` | TEXT | 50 | ✅ | `''` | 用户名 |
| `login_time` | TEXT | 32 | ✅ | `datetime('now')` | 登录时间 |
| `login_ip` | TEXT | 50 | ✅ | `''` | 登录 IP |
| `login_location` | TEXT | 50 | ✅ | `''` | 登录地点 |
| `browser` | TEXT | 50 | ✅ | `''` | 浏览器 |
| `os` | TEXT | 50 | ✅ | `''` | 操作系统 |
| `status` | TEXT | 4 | ✅ | `'1'` | `1`=成功, `0`=失败 |
| `msg` | TEXT | 50 | ✅ | `''` | 状态消息 |
| `user_agent` | TEXT | — | ✅ | `''` | User-Agent 原文（长文本） |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

---

### N. 任务与编排域（7 张表）

#### 44. `ontol_task` — 任务管理

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 任务标题 |
| `code` | TEXT | 50 | ✅ | `''` | 编码 |
| `description` | TEXT | 50 | ✅ | `''` | 描述 |
| `status` | TEXT | 4 | ✅ | `TODO` | TODO / IN_PROGRESS / DONE |
| `priority` | INTEGER | 8 | ✅ | `3` | 优先级 1~5 |
| `sort_order` | REAL | 8,4 | ✅ | `0.0` | 拖拽排序权重（浮点插值） |
| `is_scheduled` | TEXT | 4 | ✅ | `'0'` | 定时开关 |
| `cron_expression` | TEXT | 50 | ✅ | `''` | Cron 表达式 |
| `schedule_params` | TEXT | — | ✅ | `''` | 调度参数 JSON |
| `schedule_timezone` | TEXT | 32 | ✅ | `Asia/Shanghai` | 时区 |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 45. `ontol_scheduled_jobs` — 定时调度

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | INTEGER | 8 | ✅ | — | 自增主键 |
| `ontol_task_id` | TEXT | 32 | ✅ | `''` | 关联任务 ID |
| `task_name` | TEXT | 50 | ✅ | — | Celery Task name |
| `task_description` | TEXT | 50 | ✅ | `''` | 描述 |
| `cron_expression` | TEXT | 50 | ✅ | — | Cron |
| `timezone` | TEXT | 32 | ✅ | `Asia/Shanghai` | 时区 |
| `business_params` | TEXT | — | ✅ | `'{}'` | 业务参数 JSON |
| `is_active` | INTEGER | 8 | ✅ | `1` | 是否启用 |
| `created_at` | TEXT | 32 | ✅ | `datetime('now')` | — |
| `updated_at` | TEXT | 32 | ✅ | `datetime('now')` | — |

> 非标准表：INTEGER 自增主键，无 9 通用字段。

#### 46. `ontol_task_flow` — 任务流程

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | INTEGER | 8 | ✅ | — | 自增主键 |
| `ontol_task_id` | TEXT | 32 | ✅ | — | 任务 ID |
| `flow_name` | TEXT | 50 | ✅ | — | 流程名 |
| `flow_key` | TEXT | 50 | ✅ | — | 流程编码 |
| `description` | TEXT | 50 | ✅ | `''` | 描述 |
| `viewport` | TEXT | — | ✅ | `'{}'` | 画布视口 JSON |
| `status` | INTEGER | 8 | ✅ | `0` | 0=草稿, 1=已发布, 2=已停用 |
| `created_by` | TEXT | 32 | ✅ | `''` | 创建人 |
| `created_at` | TEXT | 32 | ✅ | `datetime('now')` | — |
| `updated_at` | TEXT | 32 | ✅ | `datetime('now')` | — |
| `flow_type` | TEXT | 32 | 流程类型 |

> 非标准表：INTEGER 自增主键，无 9 通用字段。

#### 47. `ontol_task_nodes` — 任务节点

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | INTEGER | 8 | ✅ | — | 自增主键 |
| `flow_id` | INTEGER | 8 | ✅ | — | 流程 ID |
| `node_id` | TEXT | 50 | ✅ | — | ReactFlow node.id |
| `node_type` | TEXT | 50 | ✅ | `default` | 节点类型 |
| `flow_type` | TEXT | 50 | ✅ | `agent` | agent/data |
| `position_x` | REAL | 8,4 | ✅ | `0` | X 坐标 |
| `position_y` | REAL | 8,4 | ✅ | `0` | Y 坐标 |
| `label` | TEXT | 50 | ✅ | `''` | 标签 |
| `node_data` | TEXT | — | ✅ | `'{}'` | node.data JSON |
| `style_config` | TEXT | — | ✅ | `'{}'` | 样式 JSON |
| `is_active` | INTEGER | 8 | ✅ | `1` | 启用 |
| `created_at` | TEXT | 32 | ✅ | `datetime('now')` | — |
| `updated_at` | TEXT | 32 | ✅ | `datetime('now')` | — |

#### 48. `ontol_task_edges` — 任务连线

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | INTEGER | 8 | ✅ | — | 自增主键 |
| `flow_id` | INTEGER | 8 | ✅ | — | 流程 ID |
| `edge_id` | TEXT | 50 | ✅ | — | ReactFlow edge.id |
| `source_node_id` | TEXT | 50 | ✅ | — | 源节点 |
| `target_node_id` | TEXT | 50 | ✅ | — | 目标节点 |
| `source_handle` | TEXT | 50 | ✅ | `''` | 源连接点 |
| `target_handle` | TEXT | 50 | ✅ | `''` | 目标连接点 |
| `edge_type` | TEXT | 50 | ✅ | `default` | 连线类型 |
| `edge_data` | TEXT | — | ✅ | `'{}'` | edge.data JSON |
| `style_config` | TEXT | — | ✅ | `'{}'` | 样式 JSON |
| `created_at` | TEXT | 32 | ✅ | `datetime('now')` | — |
| `updated_at` | TEXT | 32 | ✅ | `datetime('now')` | — |

#### 49. `ontol_task_execution` — 任务执行实例

> 非标准表：INTEGER 自增主键，无 9 通用字段。每次流程运行时创建一条实例。

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | INTEGER | 8 | ✅ | — | 自增主键 |
| `task_id` | TEXT | 32 | ✅ | — | 所属任务 → ontol_task.id |
| `flow_id` | INTEGER | 8 | ✅ | — | 所属流程 → ontol_task_flow.id |
| `trigger_user_id` | TEXT | 32 | ✅ | `''` | 触发人ID → ontol_sys_user.id |
| `start_time` | TEXT | 32 | ✅ | `datetime('now')` | 开始时间 |
| `end_time` | TEXT | 32 | | — | 结束时间 |
| `status` | INTEGER | 8 | ✅ | `0` | 0=运行中, 1=成功, 2=失败 |
| `error_message` | TEXT | — | ✅ | `''` | 错误信息（失败时，长文本） |
| `created_at` | TEXT | 32 | ✅ | `datetime('now')` | — |
| `updated_at` | TEXT | 32 | ✅ | `datetime('now')` | — |

#### 50. `ontol_task_node_execution` — 节点执行记录

> 非标准表：INTEGER 自增主键，无 9 通用字段。每次执行实例中每个节点的运行记录。

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | INTEGER | 8 | ✅ | — | 自增主键 |
| `execution_id` | INTEGER | 8 | ✅ | — | 执行实例ID → ontol_task_execution.id |
| `node_id` | INTEGER | 8 | ✅ | — | 节点ID → ontol_task_nodes.id |
| `status` | INTEGER | 8 | ✅ | `0` | 0=待执行, 1=执行中, 2=成功, 3=失败 |
| `input_data` | TEXT | — | ✅ | `'{}'` | 节点输入 JSON |
| `output_data` | TEXT | — | ✅ | `'{}'` | 节点输出 JSON |
| `start_time` | TEXT | 32 | | — | 节点开始时间 |
| `end_time` | TEXT | 32 | | — | 节点结束时间 |
| `created_at` | TEXT | 32 | ✅ | `datetime('now')` | — |
| `updated_at` | TEXT | 32 | ✅ | `datetime('now')` | — |

#### 51. `ontol_task_node_type` — 任务节点类型定义

> 画布左侧面板节点类型元数据，系统预设不可删。节点间交互走 JSON（`input_schema` / `output_schema`）。

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `name` | TEXT | 50 | ✅ | `''` | 节点类型中文名 |
| `code` | TEXT | 50 | ✅ | `''` | 节点类型编码（unique） |
| `flow_type` | TEXT | 4 | ✅ | `''` | 编排分组: 00=流程控制 02=数据转换 04=智能体 |
| `group_label` | TEXT | 50 | ✅ | `''` | 分组中文标签 |
| `node_type_label` | TEXT | 50 | ✅ | `''` | 前端显示标签 |
| `node_type_desc` | TEXT | 50 | ✅ | `''` | 节点功能描述 |
| `color` | TEXT | 8 | ✅ | `'#64748b'` | 节点颜色 |
| `border_radius` | TEXT | 8 | ✅ | `'6px'` | 圆角 |
| `input_schema` | TEXT | — | ✅ | `'{}'` | 节点接收的 JSON Schema |
| `output_schema` | TEXT | — | ✅ | `'{}'` | 节点产出的 JSON Schema |
| `sort_order` | INTEGER | 8 | ✅ | `0` | 排序 |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 52. `ontol_task_node_config` — 任务节点运行时配置

> 画布节点的具体运行参数（数据源ID/查询SQL/字段映射），与 `node_data`（坐标+标签）物理分离。

| 字段 | 类型 | 长度 | 必填 | 默认值 | 说明 |
|------|------|:--:|:--:|--------|------|
| `id` | TEXT | 32 | ✅ | — | UUID |
| `flow_node_id` | INTEGER | 8 | ✅ | — | 画布节点ID → `ontol_task_nodes.id` |
| `config_type` | TEXT | 50 | ✅ | `''` | 配置类型: source/sink/filter/agent |
| `config_data` | TEXT | — | ✅ | `'{}'` | 运行时配置 JSON |
| 9 通用字段 | — | — | — | — | — |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

**config_data 按节点类型的 JSON 结构**：

| config_type | JSON 内容 |
|------|------|
| `sourceData` | `{"datasource_id":"1","table_name":"users","query":"SELECT * FROM t","params":{"limit":100}}` |
| `sink` | `{"ont_type":"M_ENTITY","mode":"merge","field_mapping":{"source_field":"domain_attr"}}` |
| `transform` | `{"mapping":{"旧字段":"新字段"}}` |
| `filter` | `{"condition":"$.attr(\"OP_TEMP_MAX\") > 60"}` |
| `tool` | `{"tool_name":"search_knowledge_graph","tool_args":{"keyword":"容器"}}` |
| `router` | `{"condition":"$.attr(...)>0.8","conditions":[{...}]}` |

**12 条种子（节点类型常量）**：

| code | 中文名 | flow_type | 分组 | 功能 |
|------|------|:--:|------|------|
| `start` | 开始 | `00` | 流程控制 | 流程起点 |
| `end` | 结束 | `01` | 流程控制 | 流程终点，汇总上游 |
| `source` | 数据源 | `02` | 数据转换 | 连接 dataSource 查询外部数据 |
| `filter` | 过滤 | `02` | 数据转换 | DSL 条件筛选数据 |
| `transform` | 转换/映射 | `02` | 数据转换 | 字段名映射 |
| `join` | 合并/Join | `02` | 数据转换 | 多路上游数据合并 |
| `sink` | 输出 | `02` | 数据转换 | 写入 Memgraph 图数据库 |
| `tool` | 工具调用 | `04` | 智能体 | 调用外部工具函数 |
| `router` | 条件路由 | `04` | 智能体 | DSL 条件分流 |

---

### P. 编码设置域（1 张表）

#### 56. `ontol_code_config` — 编码规则配置

| 字段 | 类型 | 长度 | 说明 |
|------|------|:--:|------|
| `id` | TEXT | 32 | UUID |
| `name` | TEXT | 200 | 规则名称 |
| `code` | TEXT | 100 | 规则编码（唯一） |
| `prefix` | TEXT | 100 | 前缀常量 |
| `suffix` | TEXT | 100 | 后缀常量 |
| `code_type` | TEXT | 2 | 编码类型：00=数字 01=时间 02=序号 |
| `date_format` | TEXT | 50 | 时间格式（code_type=01 时生效） |
| `seq_start` | INTEGER | — | 起始值，默认 1 |
| `seq_step` | INTEGER | — | 增量，默认 1 |
| `current_value` | INTEGER | — | 当前值（上次生成后的值），默认 0 |
| `num_digits` | INTEGER | — | 数字总占位（补零），默认 4 |
| `description` | TEXT | 500 | 说明描述 |
| `create_time` | TEXT | 32 | 创建时间 ISO |
| `create_user` | TEXT | 32 | 创建人 |
| `update_time` | TEXT | 32 | 更新时间 ISO |
| `update_user` | TEXT | 32 | 更新人 |
| `delete_flag` | TEXT | 2 | 软删除 |
| `is_system` | TEXT | 2 | 系统预设 |

**编码模式**：
- `00` 数字 — `{prefix}{seq}` 如 `PREFIX-0001`
- `01` 时间 — `{prefix}{date}` 如 `PREFIX-20260730`
- `02` 序号 — `{prefix}{seq}` 如 `PREFIX-001`
- prefix 留空 = 不使用常量

#### 57. `ontol_code_config_relation` — 编码-领域模板绑定

| 字段 | 类型 | 长度 | 说明 |
|------|------|:--:|------|
| `id` | TEXT | 32 | UUID |
| `name` | TEXT | 200 | 绑定名称 |
| `code_config_id` | TEXT | 32 | 编码规则 ID → ontol_code_config.id |
| `model_id` | TEXT | 32 | 领域模板 ID → ontol_domain_model.id |
| `code_config_relation_type` | TEXT | 2 | 关联类型：00=domain表 |
| `create_time` | TEXT | 32 | 创建时间 ISO |
| `create_user` | TEXT | 32 | 创建人 |
| `update_time` | TEXT | 32 | 更新时间 ISO |
| `update_user` | TEXT | 32 | 更新人 |
| `delete_flag` | TEXT | 2 | 软删除 |
| `is_system` | TEXT | 2 | 系统预设 |

---

### R. AI 记忆域（2 张表）

#### 58. `ontol_long_term_facts` — 长期记忆

| 字段 | 类型 | 长度 | 说明 |
|------|------|:--:|------|
| `id` | TEXT | 32 | UUID |
| `user_id` | TEXT | 32 | 关联用户 ID → ontol_sys_user.id |
| `fact_key` | TEXT | 100 | 事实键（如 favorite_language, current_project） |
| `fact_value` | TEXT | — | 事实值（如 Python, Agent记忆系统开发） |
| `confidence` | REAL | — | 置信度 0.00~1.00，默认 0.95 |
| `create_time` | TEXT | 32 | 创建时间 ISO |
| `create_user` | TEXT | 32 | 创建人 |
| `update_time` | TEXT | 32 | 更新时间 ISO |
| `update_user` | TEXT | 32 | 更新人 |
| `delete_flag` | TEXT | 2 | 软删除 |
| `is_system` | TEXT | 2 | 系统预设 |

**索引**：`(user_id, fact_key)` 复合索引

#### 59. `ontol_episodic_memories` — 情景记忆

| 字段 | 类型 | 长度 | 说明 |
|------|------|:--:|------|
| `id` | TEXT | 32 | UUID |
| `user_id` | TEXT | 32 | 关联用户 ID → ontol_sys_user.id |
| `session_id` | TEXT | 64 | 关联会话 ID |
| `summary` | TEXT | — | 事件摘要（如 "帮用户设计了 ChromaDB 的索引方案"） |
| `event_metadata` | TEXT | — | 附加信息 JSON（如 tokens_used, model） |
| `create_time` | TEXT | 32 | 创建时间 ISO |
| `create_user` | TEXT | 32 | 创建人 |
| `update_time` | TEXT | 32 | 更新时间 ISO |
| `update_user` | TEXT | 32 | 更新人 |
| `delete_flag` | TEXT | 2 | 软删除 |
| `is_system` | TEXT | 2 | 系统预设 |

**索引**：`(user_id, session_id)` 复合索引

---

### R. 更新记录表（6 张）

#### 60. `ontol_model_change_log` — 模型修改主表

| 字段 | 类型 | 长度 | 说明 |
|------|------|:--:|------|
| `id` | TEXT | 32 | UUID |
| `name` | TEXT | 255 | 变更批次名称 |
| `model_id` | TEXT | 32 | 关联模型 ID → ontol_model.id |
| `model_name` | TEXT | 255 | 模型名称（冗余） |
| `change_type` | TEXT | 4 | 变更类型：00=新增 01=修改 02=删除 |
| `description` | TEXT | — | 变更说明 |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |
| `delete_flag` | TEXT | 2 | 软删除 |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |

#### 61. `ontol_model_change_detail` — 模型修改明细

| 字段 | 类型 | 长度 | 说明 |
|------|------|:--:|------|
| `id` | TEXT | 32 | UUID |
| `log_id` | TEXT | 32 | 关联主表 ID → ontol_model_change_log.id |
| `field_name` | TEXT | 255 | 字段名 |
| `field_label` | TEXT | 255 | 字段中文标签 |
| `old_value` | TEXT | — | 旧值 |
| `new_value` | TEXT | — | 新值 |
| `change_kind` | TEXT | 10 | 变更类型：added / modified / removed |
| `sort_order` | INTEGER | — | 排序序号 |
| `create_time` | TEXT | 32 | 创建时间 |
| `delete_flag` | TEXT | 2 | 软删除 |
| `create_user` | TEXT | 32 | 创建人 |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 62. `ontol_cope_change_log` — 副本调整主表

| 字段 | 类型 | 长度 | 说明 |
|------|------|:--:|------|
| `id` | TEXT | 32 | UUID |
| `name` | TEXT | 255 | 变更批次名称 |
| `cope_id` | TEXT | 32 | 关联副本 ID → ontol_cope_config.id |
| `cope_name` | TEXT | 255 | 副本名称（冗余） |
| `change_type` | TEXT | 4 | 变更类型：00=新增 01=修改 02=删除 |
| `description` | TEXT | — | 变更说明 |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |
| `delete_flag` | TEXT | 2 | 软删除 |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |

#### 63. `ontol_cope_change_detail` — 副本调整明细

| 字段 | 类型 | 长度 | 说明 |
|------|------|:--:|------|
| `id` | TEXT | 32 | UUID |
| `log_id` | TEXT | 32 | 关联主表 ID → ontol_cope_change_log.id |
| `node_sf` | TEXT | 32 | 节点雪花 ID |
| `node_name` | TEXT | 255 | 节点名称（冗余） |
| `field_name` | TEXT | 255 | 字段名 |
| `old_value` | TEXT | — | 旧值 |
| `new_value` | TEXT | — | 新值 |
| `change_kind` | TEXT | 10 | 变更类型：added / modified / removed |
| `sort_order` | INTEGER | — | 排序序号 |
| `create_time` | TEXT | 32 | 创建时间 |
| `delete_flag` | TEXT | 2 | 软删除 |
| `create_user` | TEXT | 32 | 创建人 |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 64. `ontol_pipeline_change_log` — 管道修改主表

| 字段 | 类型 | 长度 | 说明 |
|------|------|:--:|------|
| `id` | TEXT | 32 | UUID |
| `name` | TEXT | 255 | 变更批次名称 |
| `pipeline_id` | TEXT | 32 | 关联管道 ID → ontol_task_flow.id |
| `pipeline_name` | TEXT | 255 | 管道名称（冗余） |
| `change_type` | TEXT | 4 | 变更类型：00=新增 01=修改 02=删除 |
| `description` | TEXT | — | 变更说明 |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |
| `delete_flag` | TEXT | 2 | 软删除 |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |

#### 65. `ontol_pipeline_change_detail` — 管道修改明细

| 字段 | 类型 | 长度 | 说明 |
|------|------|:--:|------|
| `id` | TEXT | 32 | UUID |
| `log_id` | TEXT | 32 | 关联主表 ID → ontol_pipeline_change_log.id |
| `field_name` | TEXT | 255 | 字段名 |
| `field_label` | TEXT | 255 | 字段中文标签 |
| `old_value` | TEXT | — | 旧值 |
| `new_value` | TEXT | — | 新值 |
| `change_kind` | TEXT | 10 | 变更类型：added / modified / removed |
| `sort_order` | INTEGER | — | 排序序号 |
| `create_time` | TEXT | 32 | 创建时间 |
| `delete_flag` | TEXT | 2 | 软删除 |
| `create_user` | TEXT | 32 | 创建人 |
| `is_system` | TEXT | 2 | 系统预设 (0=自定义, 1=系统预设) |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |

#### 66. `ontol_pipeline_canvas_change_log` — 管道画布变更主表

| 字段 | 类型 | 长度 | 说明 |
|------|------|:--:|------|
| `id` | TEXT | 32 | UUID |
| `name` | TEXT | 255 | 变更批次名称 |
| `pipeline_id` | TEXT | 32 | 关联管道 ID → ontol_task.id |
| `pipeline_name` | TEXT | 255 | 管道名称（冗余） |
| `change_type` | TEXT | 4 | 变更类型：00=新增 01=修改 02=删除 |
| `description` | TEXT | — | 变更说明 |
| `create_time` | TEXT | 32 | 创建时间 |
| `create_user` | TEXT | 32 | 创建人 |
| `update_time` | TEXT | 32 | 更新时间 |
| `update_user` | TEXT | 32 | 更新人 |
| `delete_flag` | TEXT | 2 | 软删除 |

#### 67. `ontol_pipeline_canvas_change_detail` — 管道画布变更明细

| 字段 | 类型 | 长度 | 说明 |
|------|------|:--:|------|
| `id` | TEXT | 32 | UUID |
| `log_id` | TEXT | 32 | 关联主表 ID → ontol_pipeline_canvas_change_log.id |
| `field_name` | TEXT | 255 | 字段名（node:xxx / edge:xxx） |
| `field_label` | TEXT | 255 | 字段中文标签 |
| `old_value` | TEXT | — | 旧值 |
| `new_value` | TEXT | — | 新值 |
| `change_kind` | TEXT | 10 | 变更类型：added / modified / removed |
| `sort_order` | INTEGER | — | 排序序号 |
| `create_time` | TEXT | 32 | 创建时间 |
| `delete_flag` | TEXT | 2 | 软删除 |

### S. 本体治理与可解释推理（4 张）

#### 68. `ontol_ontology_release` — 本体发布快照

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` / `version` | TEXT / INTEGER | 发布 ID 与单调递增版本号 |
| `status` | TEXT | `DRAFT` → `APPROVED` → `PUBLISHED` → `DEPRECATED`；同一时刻仅一个 `PUBLISHED` |
| `snapshot_json` / `snapshot_sha256` | TEXT | 本体、业务语义、场景和启用管道配置的规范化快照及 SHA-256 摘要；敏感字段只保存摘要，数据库触发器禁止修改或删除 |
| `created_*` / `approved_*` / `published_*` / `deprecated_*` | TEXT | 各状态的操作时间与操作人 |
| `gate_status` / `gate_checked_at` | TEXT | 发布门禁状态与检查时间 |
| `gate_snapshot_sha256` / `gate_rules_sha256` / `gate_graph_fingerprint` | TEXT | 门禁绑定的发布快照、规则集与原始图指纹 |
| `gate_engine_version` / `gate_report_json` | TEXT | 门禁解释器版本与脱敏结果报告 |

#### 69. `ontol_governance_rule` — 治理规则版本

| 字段 | 类型 | 说明 |
|------|------|------|
| `rule_key` / `version` | TEXT / INTEGER | 规则键与版本；联合唯一 |
| `definition_json` | TEXT | 受限的声明式元数据，不执行 DSL、SQL 或任意代码 |
| `test_cases_json` | TEXT | 有界输入与预期结果夹具；仅调用白名单声明式检查，不执行用户表达式 |
| `test_status` / `test_checksum` / `tested_at` | TEXT | 当前规则内容对应的测试回执，内容变更或失败均不能发布 |
| `test_engine_version` / `test_report_json` | TEXT | 测试解释器版本与脱敏用例结果 |
| `status` / `checksum` | TEXT | 草稿、审批、发布状态与定义摘要；定义和夹具版本不可修改或删除 |

#### 70. `ontol_inference_run` — 推理运行

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` / `engine` | TEXT | 运行 ID 与推理引擎 |
| `scene_id` / `copy_version` / `release_id` | TEXT | 场景、副本及发起时绑定的已发布本体版本 |
| `request_json` / `status` | TEXT | 已脱敏的请求快照与 `RUNNING/SUCCEEDED/FAILED/CANCELLED` 状态 |
| `event_count` / `started_at` / `finished_at` | INTEGER / TEXT | 证据事件数与运行时间窗 |

#### 71. `ontol_inference_proof` — 推理证据事件

| 字段 | 类型 | 说明 |
|------|------|------|
| `run_id` / `sequence_no` | TEXT / INTEGER | 所属运行与单运行内严格递增序号；联合唯一 |
| `step` / `event_type` / `message` | INTEGER / TEXT | SSE 推理步骤、事件类别与说明 |
| `evidence_json` | TEXT | 脱敏、长度受限的结构化证据载荷 |
| `created_at` | TEXT | 持久化时间 |

### T. 通用运行日志（2 张）

#### 72. `ontol_runtime_run` — 对话运行主记录

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | TEXT | 一次 `/api/v1/chat` 请求的运行 ID |
| `scene_id` / `chat_id` / `page_path` | TEXT | 场景、会话和发起页面；均允许为空以兼容通用对话 |
| `model_id` / `status` | TEXT | 模型配置与 `RUNNING/SUCCEEDED/FAILED` 状态 |
| `user_message` / `assistant_message` / `error_message` | TEXT | 经脱敏、长度受限的会话内容与异常摘要 |
| `started_at` / `ended_at` / `duration_ms` | TEXT / INTEGER | 运行时间窗与服务端单调时钟计算的耗时 |
| `login_user` / `org_department` | TEXT | 请求体同名字段或有效系统身份带出的登录用户与组织部门快照；仅作展示，不作为鉴权依据 |

#### 73. `ontol_runtime_log` — 运行步骤事件

| 字段 | 类型 | 说明 |
|------|------|------|
| `run_id` / `sequence_no` | TEXT / INTEGER | 所属运行与事件顺序 |
| `scene_id` / `chat_id` | TEXT | 用于跨场景、跨会话筛选的冗余关联键 |
| `category` | TEXT | `agent`、`chat`、`reasoner` 三类日志 |
| `event_type` / `status` / `message` | TEXT | 稳定事件名、执行结果与可读说明 |
| `payload_json` | TEXT | 已脱敏、深度和长度受限的结构化工具参数、结果或推理证据 |

---

### Q. 历史数据表（2 张，运行时动态创建）

#### 54. `ontol_data_his` — 图数据变更历史

| 字段 | 类型 | 长度 | 说明 |
|------|------|:--:|------|
| `id` | TEXT | 32 | UUID |
| `node_id` | TEXT | 32 | 节点 ID |
| `context` | TEXT | — | 变更上下文 JSON |
| `create_id` | TEXT | 32 | 创建人 ID |
| `create_time` | TEXT | 32 | 创建时间 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |

> 由 `ontology_routes.py` 运行时创建。

#### 55. `ontol_node_scene_relation` — 节点↔场景绑定

| 字段 | 类型 | 长度 | 说明 |
|------|------|:--:|------|
| `id` | TEXT | 32 | UUID |
| `scene_id` | TEXT | 32 | 场景 ID |
| `create_id` | TEXT | 32 | 创建人 ID |
| `create_time` | TEXT | 32 | 创建时间 |
| `delete_flag` | TEXT | 2 | 软删除 (0=正常, 1=已删除) |
| `scene_desc` | TEXT | — | 场景描述 |

> 由 `ontology_routes.py` 运行时创建。

---

## 三、表分类统计

| 分类 | 数量 | 表名 / 编号 |
|------|:--:|------|
| 本体模型 | 8 | ontol_model(1), ontol_model_attr(2), ontol_model_scene(3), ontol_scene_prompt(4), ontol_scene_node(4.1), ontol_scene_reasoning_rule(4.2), ontol_scene_category(4.3), ontol_scene_category_assignment(4.4) |
| 业务领域 | 4 | ontol_domain_model(5), ontol_domain_attr(6), ontol_feature_model(7), ontol_feature_attr(8) |
| 语义转换 | 3 | ontol_semantic_mapping_type(9), ontol_semantic_mapping(10), ontol_scene_semantic_relation(11) |
| 字典域 | 3 | ontol_dictionary_type(12), ontol_scene_dictionary(13), ontol_scene_dictionary_relation(14) |
| 数据源 | 3 | ontol_datasource_type(15), ontol_datasource(16), ontol_datasource_log(17) |
| LLM 配置 | 2 | ontol_llm_type_config(18), ontol_llm_config(19) |
| 审计 | 1 | ontol_audit_log(20) |
| 上传日志 | 1 | ontol_upload_log(21) |
| 对话 | 3 | ontol_char(22), ontol_char_scene_relation(23), ontol_chat_cope_version_relation(24) |
| 推演副本 | 5 | ontol_cope_config(25), ontol_cope_version_relation(26), ontol_situation_cope_config(27a), ontol_situation_cope_version_relation(27b), ontol_chat_situation_cope_version_relation(27c) |
| 动态接口 | 2 | ontol_dynamic_api_type(27), ontol_dynamic_api(28) |
| 项目管理 | 2 | ontol_project_management(29), ontol_project_role_relation(29.2) |
| RBAC | 14 | ontol_sys_user(30), ontol_sys_role(31), ontol_sys_permission(32), ontol_sys_menu(33), ontol_sys_dept(34), ontol_sys_role_group(35), ontol_sys_user_role(36), ontol_sys_user_dept(37), ontol_sys_role_permission(38), ontol_sys_role_menu(39), ontol_sys_role_scene_relation(40), ontol_sys_role_group_relation(41), ontol_sys_oper_log(42), ontol_sys_login_log(43) |
| 任务编排 | 9 | ontol_task(44), ontol_scheduled_jobs(45), ontol_task_flow(46), ontol_task_nodes(47), ontol_task_edges(48), ontol_task_execution(49), ontol_task_node_execution(50), ontol_task_node_type(51), ontol_task_node_config(52) |
| 历史 | 2 | ontol_data_his(53), ontol_node_scene_relation(54) |
| 编码设置 | 2 | ontol_code_config(55), ontol_code_config_relation(56) |
| AI 记忆 | 2 | ontol_long_term_facts(57), ontol_episodic_memories(58) |
| 更新记录 | 8 | ontol_model_change_log(60), ontol_model_change_detail(61), ontol_cope_change_log(62), ontol_cope_change_detail(63), ontol_pipeline_change_log(64), ontol_pipeline_change_detail(65), ontol_pipeline_canvas_change_log(66), ontol_pipeline_canvas_change_detail(67) |
| 本体治理 | 4 | ontol_ontology_release(68), ontol_governance_rule(69), ontol_inference_run(70), ontol_inference_proof(71) |
| 通用运行日志 | 2 | ontol_runtime_run(72), ontol_runtime_log(73) |
| **总计** | **77** | |

---

## 四、关键设计约束

| 约束 | 说明 |
|------|------|
| 权威来源 | **DB_SCHEMA.md 是全系统唯一表目录**，CLAUDE.md / ARCHITECTURE.md 引用表编号必须与此文档一致 |
| 三库分离 | `ontol.db`（业务表 55 张）+ `ontol_sys.db`（系统表 14 张）+ ChromaDB（向量检索） |
| 主键规范 | 表 `id` 为 UUID `uuid4().hex[:16]`（32 位），前端不可见；`code`/`name` 仅为业务语义 |
| 表名规范 | 所有表以 `ontol_` 为前缀 |
| 列名规范 | `snake_case`，禁止 `camelCase` |
| 长度规范 | 见 §1.2 默认长度表；所有字段必须有长度标注 |
| 9 通用字段 | 除 7 个非标准表外全部包含 |
| 非标准表 | ontol_datasource(16), ontol_scheduled_jobs(45), ontol_task_flow(46), ontol_task_nodes(47), ontol_task_edges(48), ontol_task_execution(49), ontol_task_node_execution(50) |
| 软删除 | 所有表 `delete_flag` 逻辑删除，**绝不**物理 DELETE |
| 可选表 | ontol_char_scene_relation(23) 和 ontol_node_scene_relation(52) 运行时动态创建 |

---

## 五、后端 CRUD 行为规范

### 5.1 数据库字段行为

| 操作 | 字段行为 |
|------|----------|
| **INSERT** | `id` 自动生成 UUID（32 位 hex）；`create_time` 取当前时间；`create_user` 从请求上下文注入；`delete_flag` 默认 `'0'` |
| **UPDATE** | `update_time` 自动刷新；`update_user` 从请求上下文注入；`id`/`create_time`/`create_user`/`code` 不可更新 |
| **DELETE** | 仅软删除：`UPDATE SET delete_flag = '1'`；**绝不**执行物理 `DELETE FROM` |
| **SELECT** | 所有查询必须追加 `WHERE delete_flag = '0'` |
