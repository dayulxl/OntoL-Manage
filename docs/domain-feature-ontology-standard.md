# 业务实体与特征本体规范

## 职责边界

- `ontol_domain_model` 是业务实体树。每个节点都是 `M_ENTITY`，用 `domain_parent_id` 组织页面层级，并以必填的 `domain_parent_relation_type` 标注该父级链接是字段继承（`R_SUBCLASS_OF`）还是业务包含（`R_CONTAINS`）；不允许缺失值或运行期默认推断。
- `ontol_feature_model` 是某一业务实体的下游特征本体，用 `ontol_domain_model_id` 绑定所属实体，用 `feature_parent_id` 表示特征本体之间的下游关系。
- 特征本体只允许非实体类型，例如 `M_BEHAVIOR`、`M_RULE`、`M_EXCEPTION`、`M_SCENE`、`M_QUALITY`、`M_ACTOR`。

## 不变量

1. `ontol_feature_model.ontol_model_id` 必须指向有效的具体非实体节点本体；`M_ENTITY`、`M_ROOT`、关系类型及不存在的类型均无效。前端选项过滤不代替服务端校验。
2. 业务实体不能以特征本体形式存在。实体树维护单父级层级；仅 `R_SUBCLASS_OF` 可继承父实体字段，`R_CONTAINS` 表示组成关系且不继承字段。
3. 特征本体用于绑定和过滤实体节点，只承载实体的行为、属性与动作，不作为独立业务实体参与推理实体树。
4. 实体与特征本体都可配置字段、`ontoL_db_dynamic_source` 和 `ontoL_api_dynamic_source`；迁移实体时必须保留自定义字段和动态来源。

5. `domain_parent_relation_type` 必须是精确枚举值，空值、前后空格或其他关系值均无效。变更 `domain_parent_id` 时，写入请求必须同时显式提供该字段。
6. `/ontology-template` 的系统预设字段编码以 `ontoL_` 为固定前缀，例如 `ontoL_snowflake_id`。本体模板、领域实体和特征本体继承时保留完整字段编码；生成图节点或边时，预设字段使用该编码，自定义字段使用用户定义的编码。`ontoL_` 前缀表示系统预设字段，不是一个独立字段编码。
7. 页面手动创建和 Excel 导入的自定义字段编码不得以 `ontoL_` 开头；前端即时提示，服务端必须拒绝。已有预设字段的名称、编码和类型不可通过自定义字段入口修改。
8. 推理机和 DSL 按完整编码访问系统字段。DSL 属性名精确匹配，例如 `$.attr("ontoL_execution_val")`；不将无前缀编码作为系统字段的别名。图引擎用于定位节点的内部键（如 `snowflake_id`）仍按图基础设施契约保留，同时预设字段为 `ontoL_snowflake_id`。
9. 系统字段的判定以字段编码是否以 `ontoL_` 开头为准，不因字段出现在业务模板、特征模板、图节点或图边上而改变。从 `M_ROOT`、`R_ROOT` 及其子类继承的预设字段仍是系统字段；同名无前缀字段不能自动视为系统字段，也不能作为系统字段的兼容别名。
10. 图生成、文件导入、数据管道、推理副本及沙盘推演写入预设属性时使用完整编码，例如 `ontoL_verification_state`、`ontoL_source_type`、`ontoL_condition`。图基础设施仍可使用 `snowflake_id`、`source_id`、`copy_version` 等内部定位键；存在对应预设字段时，其 `ontoL_` 属性须与实际内部值同步，尤其是更新已有图元素或复用已有副本边时。
11. `/ontology-template`、`/domain-model`、`/ontology`、`/view-model` 与沙盘页面统一按编码前缀展示和保护系统字段。字段种子数据及存量有效的 `attr_is_system='1'` 记录必须带前缀；已软删除的旧记录不参与当前字段判断。手工创建和 LLM 新增的业务字段不得占用该命名空间。
12. 系统内置提示词、Agent 默认上下文、DSL 语法参考、图操作示例和代码注释须使用同一字段编码。给模型展示的系统字段必须写完整 `ontoL_` 名称；`func:` 等语言标记、日志参数名和 `snowflake_id` 等图定位键不按字段编码规则改名。

## 独立动态来源

`M_ROOT` 定义 `ontoL_api_dynamic_source`（接口配置）和 `ontoL_api_dynamic_source_val`（运行返回值），后代本体继承。接口编码引用动态接口管理中的 `ontol_dynamic_api.code`，运行时复用通用 HTTP 执行器。DB 与 API 的配置和返回值独立，两个来源同时配置时先执行 DB，后执行 API。DB 字段只接受 `db_source`，API 字段只接受 `api_source`。

```json
{
  "api_source": {"api_code": "example_datasource", "api_name": "example_db"},
  "props": {"name": "name"},
  "multi_instance": {"multi": "true", "follow": "true"}
}
```

省略 `api_source.api_params` 时，节点的 `api_sim` JSON 对象作为接口请求参数；显式 `api_params` 可以用 `:字段名` 引用当前节点属性，两者不能同时配置。`props` 省略时响应行同名字段写入节点，空对象表示不映射；完整响应写入 `ontoL_api_dynamic_source_val`。`multi_instance.multi=true` 时响应每行对应一个副本，`follow=true` 时下游跟随。DB 简写输入为 `db_sim`，不读取旧的 `Primary`。`db_sim`、`api_sim` 及 `ontoL_` 系统字段不能被响应字段映射覆盖。

动态接口响应必须是 JSON 数组，数组中的每项必须是 JSON 对象；空数组表示无数据，不生成多实例副本。格式错误由接口来源报错，不写入部分结果。

例如节点可另设 `api_sim` 为 `{"id":123}`，GET 接口会按查询参数发送，POST 接口会按其配置的内容类型发送请求体。DB 的 `db_sim` 为 `{"table":"entity","id":123}`，其中 `table` 是表名，其余键值是等值查询条件。

## 持久化与启动边界

- 本体资产是持久化数据。服务启动、页面读取、刷新页面和图谱生成均不得删除、重置、推断或修正 `ontol_domain_model` 的已有记录。
- 启动时仅允许进行不改变记录内容的结构升级：升级前必须验证所有已有关系值都属于两个允许枚举，升级中逐条原样复制并校验记录数。发现缺失或非法历史值时启动明确失败，等待受控的数据迁移命令处理。
- “重置数据”是显式运维动作，只能在收到明确命令后执行；它不属于服务重启、页面刷新或常规数据读取流程。

## 本体资产页面交互

- `/domain-model` 左侧树仅展示 `ontol_domain_model` 的 TBox/ABox 实体层级；特征本体不得作为左树节点展示。
- 实体关系图同时展示实体及其下游特征本体。特征本体以 `ontol_feature_model.id` 作为画布节点标识，画布展示不改变其不属于实体树的语义。
- 点击画布中的特征本体时，页面保持当前实体的 `tree_id` 与视图状态，在右侧检查器实时读取并展示该特征本体详情；不得把特征本体写入左树或场景实体选择集合。
- 左侧资产树和实体关系图以 URL 的 `tree_id` 作为当前实体上下文；右侧检查器以页面内当前选中的资产 ID 作为详情上下文。点击画布特征卡片只更新右侧选中 ID，并重新请求该特征本体及字段详情；右侧切换不得将特征 ID 写入 `tree_id`。返回或切换左树实体时，右侧选中状态应随之更新。
- 右侧特征本体详情提供“编辑”入口，复用特征本体及字段编辑能力；保存后必须重新读取详情并刷新实体关系图，避免展示旧名称或字段。

## 特征本体字段管理

- 字段配置分三层：`/ontology-template` 的本体模板字段写入 `ontol_model_attr`，`/domain-model` 的实体字段写入 `ontol_domain_attr`，特征本体字段写入 `ontol_feature_attr`。三张表的字段互不混存；继承预设字段时只允许在资产层修改默认值。
- 三层自定义字段均支持名称、编码、类型、长度、小数位、必填、唯一、默认值、数据格式、说明、检查规则、检查返回值及检查返回内容。特征本体的创建表单、右侧检查器和编辑弹窗应提供相同的核心配置能力；新增或修改后按各自所属资产重新读取回显。长度为正整数或留空，小数位为非负整数或留空。
- `ontoL_` 前缀字段属于系统字段，在详情及编辑器中默认折叠；名称、编码、类型和删除操作受保护，仅允许按业务规则修改默认值。自定义字段的编码必须在同一特征本体的有效字段中唯一；软删除字段不占用编码，服务端需以数据库唯一约束保证并发写入也不产生重复编码。
- 新建特征本体与其继承、自定义字段，以及编辑弹窗保存本体基本信息与多个字段时，分别作为一次数据库事务提交。任一步失败则整体回滚，成功后才关闭编辑器、重读右侧详情并刷新关系图；失败时保留编辑内容供修正。
- 字段增删改查 API 按所属特征本体 ID 校验字段归属。单字段直接操作成功后也应重新读取右侧详情；同一特征下有效字段的 `(feature_model_id, code)` 使用条件唯一索引保护，软删除记录不占用编码。服务端写前校验提供可读错误，数据库约束处理并发竞争。
- 字段名称、说明等用户输入只作为文本渲染；交互事件通过事件委托和字段 ID 绑定，不得拼入内联 JavaScript。新增、修改和删除后的右侧详情必须重新读取，且不改变 URL 中的实体 `tree_id`。

### 合同校验字段

- `合同与合规风险`（`RISK_CONTRACT_COMPLIANCE`）和其下游 `合同附件对比`（`CONTRACT_COMPARISON`）各自独立持有以下 18 个自定义字段。它们属于 `ontol_feature_attr` 元数据，不会自动创建 PostgreSQL 业务表列；两个节点的字段值也不会互相同步。`requestid` 是合同与流程共用的请求标识，在两个资产上均标记为必填、唯一。
- 文本统一使用系统字段类型 `00`（文本）。长度为 16 或 64 的字段在 `attr_length` 中记录对应数字；七个说明字段长度留空，表示不设置长度上限。日期时间使用类型 `04`，`attr_format=YYYY-MM-DD HH:mm:ss`，按北京时间 `Asia/Shanghai` 解释。此格式不携带时区偏移；跨时区交换数据时必须另行约定转换规则。
- `attr_required=1` 表示必填；状态字段默认值均为 `PENDING`，`validation_user` 默认空字符串。默认值是字段模板元数据，不等于数据库列的 `NOT NULL` 或 `DEFAULT` 约束。

| 字段编码 | 类型 | 长度 | 必填 | 默认值 |
| --- | --- | --- | --- | --- |
| `requestid` | 文本 | 64 | 是 | 空 |
| `check_amount_case_status` | 文本 | 16 | 是 | `PENDING` |
| `check_amount_case_details` | 文本 | 无上限 | 否 | 空 |
| `check_payment_ratio_status` | 文本 | 16 | 是 | `PENDING` |
| `check_payment_ratio_details` | 文本 | 无上限 | 否 | 空 |
| `check_tax_caliber_status` | 文本 | 16 | 是 | `PENDING` |
| `check_tax_caliber_details` | 文本 | 无上限 | 否 | 空 |
| `check_date_chain_status` | 文本 | 16 | 是 | `PENDING` |
| `check_date_chain_details` | 文本 | 无上限 | 否 | 空 |
| `check_party_consistency_status` | 文本 | 16 | 是 | `PENDING` |
| `check_party_consistency_details` | 文本 | 无上限 | 否 | 空 |
| `check_penalty_cap_status` | 文本 | 16 | 是 | `PENDING` |
| `check_penalty_cap_details` | 文本 | 无上限 | 否 | 空 |
| `check_clause_presence_status` | 文本 | 16 | 是 | `PENDING` |
| `check_clause_presence_details` | 文本 | 无上限 | 否 | 空 |
| `validation_status` | 文本 | 16 | 是 | `PENDING` |
| `validation_time` | 日期时间 | 无上限 | 否 | 空 |
| `validation_user` | 文本 | 64 | 是 | 空字符串 |

- 现有图属性日期时间校验接受部分宽松格式，也不会自动进行北京时间转换；需要严格入库约束的调用方须显式校验和转换。

## 图数据与副本隔离

`POST /api/v1/domain-models/generate-ontology` 把领域实体树与特征本体模板编译为 Memgraph 的**原始本体基线**。该流程不是推理，也不写入推理副本空间。

| 图数据 | 来源 | 身份键 | `copy_version` | 场景实体选择 |
|---|---|---|---|---|
| 原始实体节点 | `ontol_domain_model` | `source_id = 领域模型 ID` | 不存在或空 | 仅 `M_ENTITY` 可选 |
| 原始特征节点 | `ontol_feature_model` | `source_id = 特征模型 ID` | 不存在或空 | 不可选 |
| 推理副本节点/边 | 推理机克隆原始图 | `source_id + copy_version` | 非空 | 不可选 |

- 显示名称不是图节点身份键；不同领域实体或特征本体允许同名，必须按各自的资产 `source_id` 分别生成。`template_id` 保留为兼容映射字段。
- 生成本体按原始资产 `source_id` 增量同步：已存在的原始节点/边更新，缺失的原始节点/边创建。它不删除原始图，也绝不匹配、更新或连接到副本。
- 原始节点的 `source_id` 是本体资产 ID（32 位 UUID 字符串）；副本节点/边的 `source_id` 是原始图元素的正整数 `snowflake_id`，并与非空 `copy_version` 配套使用。两种图空间的含义不同，任何读取或写入都必须先按 `copy_version` 判定所属空间。
- 领域实体或特征本体及其字段每次保存后，资产 `version` 单调加 1；`version` 是服务端维护字段，客户端、导入数据和 upsert 均不得指定该值。生成时图原始节点同步该版本。
- “生成本体”不删除原始节点。若实体父级、特征父级、特征所属实体或关系类型发生变化，必须用稳定的原始边 `source_id` 更新、重建或删除失效的**原始边**，避免图中保留已解除的关系；副本边绝不参与此过程。
- 场景配置仅列出 `ontol_domain_model.ontol_model_id = M_ENTITY` 的图实例。关系模板、特征本体和推理副本均不在可选范围。
- 特征本体可作为实体节点的绑定/过滤元数据，但不属于业务实体树，也不作为场景实体参与推理入口。
- 生成器必须完整遍历全部有效领域实体、特征本体及字段；特征本体和字段按固定排序分页迭代至末页，页面列表的默认上限不得截断生成输入。只有在完整资产集合读取成功后，才能按生成器标识清理不再被资产声明的原始边，避免把未读取的有效关系误判为失效。
- 历史原始图若缺少资产 UUID `source_id`，不得仅按名称或 `template_id` 静默认领，以免覆盖人工节点或关系；必须通过可审计的受控迁移补齐溯源后再增量生成。
- 生成协调锁、幂等标记等内部元数据不得作为无业务 `snowflake_id` 的普通节点进入业务图。若暂存于图中，所有公共图读取、Schema 统计和质量扫描必须排除它们。

## 示例

```text
业务实体树（ontol_domain_model）
项目 (M_ENTITY)
└─ 合同 (M_ENTITY)
   └─ 付款记录 (M_ENTITY)

项目的特征本体（ontol_feature_model）
风险/决策 (M_BEHAVIOR)
├─ 合同履约风险 (M_EXCEPTION)
└─ 付款风险 (M_EXCEPTION)
```

`合同` 和 `付款记录` 不属于“项目”的特征本体；它们是业务实体树中的实体节点。

实体画布的边方向固定为：`R_SUBCLASS_OF` 使用“子实体 → 父实体”，`R_CONTAINS` 使用“父实体 → 子实体”。移动实体时必须由用户显式选择两者之一，系统不得隐式改写为包含或继承。

在本体资产页中，`风险/决策` 是“项目”的特征本体：不出现在左侧实体树，但会出现在实体关系图中；点击该画布节点可在右侧检查器查看和编辑。
