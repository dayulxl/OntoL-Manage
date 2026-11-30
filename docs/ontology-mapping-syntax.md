# 本体字段映射语法规范

字段级本体映射规则的数据结构定义。用于描述源表字段到目标表字段的转换/校验/映射关系。

## 语法结构

```
源表: <source_table>  字段: <source_fields>  <count>  目标表: <target_table>  <target_desc>  字段: <target_fields>
```

| 区段 | 示例 | 说明 |
|------|------|------|
| 源表 | `用电条件表` | M_ENTITY 节点的 name |
| 字段 | `ELEC_VOLTAGE, ELEC_RATED_POWER` | 字段 code，逗号分隔；`*` 通配符 |
| count | `8` | 源字段数量（校验用） |
| 目标表 | `用电条件表` | 可与源表相同（自约束） |
| target_desc | `额定电压、额定功率` | 业务含义描述 |
| 字段 | `-` 或 `EXPLOSION_HAZARD_LEVEL` | `-`=仅值校验，否则为目标表字段 |

## 4 种映射类型

| 类型 | 判定 | 示例 |
|------|------|------|
| `cross_table` | 源表≠目标表，目标字段≠`-` | ELEC_EQUIP_TAG → EQUIP_TAG |
| `value_map` | 源表≠目标表，含枚举值域 | ELEC_LOAD_LEVEL (一级/二级/三级) → MEDIA_FIRE_RISK_CLASS |
| `self_constraint` | 源表=目标表，目标字段=`-` | ELEC_VOLTAGE > 0 自校验 |
| `self_cross` | 源表=目标表，目标字段≠`-` | ELEC_INSTALL_* → EXPLOSION_HAZARD_LEVEL |

---

## DSL 公式

> **DSL 语法权威数据源**：[business/ontoL_languages_dsl/README.md](../business/ontoL_languages_dsl/README.md)。

### 核心约束

**M_RULE 节点自身没有业务字段。** M_RULE 只有 `name/code/precondition/func/description` 等元数据属性。字段映射规则校验的是**上游 M_ENTITY 的业务属性**。

| 图元素 | 推理时 `$.` 上下文 | 有业务字段？ |
|--------|-------------------|:--:|
| 边 (M_ENTITY → M_RULE) precondition | 源实体（用电条件表） | ✅ |
| M_RULE 节点 precondition/func | 规则自身 | ❌ |

因此 DSL 根据"写在哪儿"分两种写法：

| 写在 | 语法 | 原因 |
|------|------|------|
| **边** precondition | `$.has("KEY")` / `$.attr("KEY").contains("v1,v2")` | `$.` = 源实体，有业务字段 |
| **M_RULE 节点** precondition/func | `$n(源实体名).attr("KEY") > N` | M_RULE 无业务字段，必须显式查源实体 |

### 边 precondition（`$.` 语法）

边上 `$.` 的上下文就是源实体节点：

| DSL | 说明 |
|-----|------|
| `$.has("KEY")` | 字段是否存在 |
| `$.attr("KEY").contains("v1,v2,v3")` | 值是否在枚举中（OR） |
| `$.attr("KEY") > N` | 数值比较 |
| `$.not_().has("KEY")` | 字段不存在才通过 |
| `A AND B` / `A OR B` | AND 优先级高于 OR |

### M_RULE 节点 precondition（`$n()` 语法，查上游实体）

M_RULE 无业务属性，必须用 `$n(源实体名)` 显式查询上游实体：

| DSL | 说明 |
|-----|------|
| `$n(源实体名).attr("KEY") > N` | 数值比较 |
| `$n(源实体名).attr("KEY") < N` | 小于比较 |
| `$n(源实体名).attr("KEY") = "值"` | 等值比较 |
| `$n(源实体名).attr("KEY") != ""` | 非空检查 |
| `A AND B` / `A OR B` | AND 优先级高于 OR |

> **`$n()` 链不支持 `.contains()` 和 `.has()`**（这两个方法只在 `$.` 链上可用）。枚举校验需拆成 `= "值1" OR = "值2"`。

---

## 5 条规则 — DSL 公式参考

### 规则 1：cross_table — 设备位号 → EQUIP_TAG

```
源表: 用电条件表  字段: ELEC_SEQ_NO, ELEC_UNIT_NO, ELEC_EQUIP_TAG  3  目标表: EQUIP_TAG  用电设备位号  字段: EQUIP_TAG
```

| 位置 | DSL |
|------|-----|
| 边 | `$.has("ELEC_SEQ_NO") AND $.has("ELEC_UNIT_NO") AND $.has("ELEC_EQUIP_TAG")` |
| 节点 | `$n(用电条件表).attr("ELEC_EQUIP_TAG") != ""` |

### 规则 2：value_map — 负荷等级 → 火灾分类

```
源表: 用电条件表  字段: ELEC_LOAD_LEVEL  1  目标表: MEDIA_FIRE_RISK_CLASS  负荷等级 (一级/二级/三级)  字段: MEDIA_FIRE_RISK_CLASS
```

| 位置 | DSL |
|------|-----|
| 边 | `$.has("ELEC_LOAD_LEVEL")` |
| 节点 | `$n(用电条件表).attr("ELEC_LOAD_LEVEL") = "一级" OR $n(用电条件表).attr("ELEC_LOAD_LEVEL") = "二级" OR $n(用电条件表).attr("ELEC_LOAD_LEVEL") = "三级"` |

### 规则 3：self_constraint — 电气参数值域

```
源表: 用电条件表  字段: ELEC_VOLTAGE, ELEC_RATED_POWER, ELEC_SPEED 等  8  目标表: 用电条件表  额定电压、额定功率、相数  字段: -
```

| 位置 | DSL |
|------|-----|
| 边 | `$.has("ELEC_VOLTAGE") AND $.has("ELEC_RATED_POWER")` |
| 节点 | `$n(用电条件表).attr("ELEC_VOLTAGE") > 0 AND $n(用电条件表).attr("ELEC_RATED_POWER") > 0` |

### 规则 4：self_constraint — 运行模式互斥

```
源表: 用电条件表  字段: ELEC_RUN_*  3  目标表: 用电条件表  连续/间断/备用运行  字段: -
```

| 位置 | DSL |
|------|-----|
| 边 | `$.has("ELEC_RUN_CONTINUOUS") OR $.has("ELEC_RUN_INTERMITTENT") OR $.has("ELEC_RUN_STANDBY")` |
| 节点 | `$n(用电条件表).attr("ELEC_RUN_CONTINUOUS") = "是" OR $n(用电条件表).attr("ELEC_RUN_INTERMITTENT") = "是" OR $n(用电条件表).attr("ELEC_RUN_STANDBY") = "是"` |

### 规则 5：self_cross — 安装 → 爆炸危险等级

```
源表: 用电条件表  字段: ELEC_INSTALL_*  2  目标表: 用电条件表  安装方式、安装位置  字段: EXPLOSION_HAZARD_LEVEL
```

| 位置 | DSL |
|------|-----|
| 边 | `$.has("ELEC_INSTALL_TYPE") AND $.has("ELEC_INSTALL_LOC")` |
| 节点 | `$n(用电条件表).attr("ELEC_INSTALL_TYPE") != "" AND $n(用电条件表).attr("ELEC_INSTALL_LOC") != ""` |

---

## 数据结构 (JSON)

```json
{
  "source_table": "用电条件表",
  "source_fields": ["ELEC_SEQ_NO", "ELEC_UNIT_NO", "ELEC_EQUIP_TAG"],
  "source_field_count": 3,
  "target_table": "EQUIP_TAG",
  "target_desc": "用电设备位号",
  "target_fields": ["EQUIP_TAG"],
  "mapping_type": "cross_table"
}
```

## 图建模

```
[M_ENTITY: 用电条件表]
    |                                   边 precondition: $.has("ELEC_VOLTAGE") AND...
    | R_GOVERNS                        (边缘门控：字段存在性)
    v
[M_RULE: 规则名称]
    | precondition: $n(用电条件表).attr("ELEC_VOLTAGE") > 0   (节点：校验上游实体字段值)
    | func: ...
    | mapping_json: {...}
    |
    | R_GOVERNS                         (仅跨表映射类型)
    v
[M_ENTITY: 目标表]
```

### M_RULE 节点属性

| 属性 | 值 | 说明 |
|------|-----|------|
| name | 规则名称 | 唯一标识 |
| ont_type | `M_RULE` | 本体类型 |
| code | 规则编码 | 如 `ELEC_MAP_001` |
| description | target_desc | 业务描述 |
| precondition | DSL（`$n()` 语法） | 校验上游实体字段值 |
| func | DSL（`$n()` 语法） | 执行体（可选） |
| mapping_json | JSON 字符串 | 完整映射数据 |

### 边属性

| 属性 | 说明 |
|------|------|
| precondition | DSL（`$.` 语法）— 字段存在性门控 |
| description | 规则描述 |

## 通配符规范

| 通配符 | 展开后 |
|--------|--------|
| `ELEC_RUN_*` | ELEC_RUN_CONTINUOUS, ELEC_RUN_INTERMITTENT, ELEC_RUN_STANDBY |
| `ELEC_INSTALL_*` | ELEC_INSTALL_TYPE, ELEC_INSTALL_LOC |

> 通配符仅用于本体描述层的 source_fields 区段。写 DSL 时展开为具体字段名，`.has()` 和 `.attr()` 都不支持通配符。
