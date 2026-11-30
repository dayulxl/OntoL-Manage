"""根据 ontol_domain_model 和 ontol_domain_attr 生成 Memgraph 图节点。

遍历 4 个种子领域模板（DM_VESSEL / DM_ELECTRICAL / DM_EXPLOSION / DM_CONTROL），
每个模板创建一个 Memgraph 节点，属性填充该模板在 ontol_domain_attr 中定义的所有字段。
"""
import asyncio
import sqlite3
import sys
import os

# 将项目根目录加入 path，确保 business/infrastructure 可导入
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from business.tool.snowflake import SnowflakeGenerator
from business.tool.dateUtils import DateUtils
from business.reasoning.forward_reason.graph_ops import run_cypher
from infrastructure.graph.neo4j import create_driver, close_driver
from config.settings import get_settings

# ont_type → Memgraph label 映射（全系统唯一来源）
TYPE_TO_LABEL = {
    "M_ENTITY": "Entity",
    "M_BEHAVIOR": "Behavior",
    "M_RULE": "Rule",
    "M_SCENE": "Scene",
    "M_ACTOR": "Actor",
    "M_EXCEPTION": "Exception",
    "M_QUALITY": "Quality",
    "M_EVENT": "Event",
    "M_TEMPLATE": "Template",
    "M_ROOT": "Entity",
    "M_BASE_ONTOLOGY": "Entity",
}


def loadDomainModels(dbPath: str) -> list[dict]:
    """从 SQLite 中读取所有未删除的领域模板。"""
    conn = sqlite3.connect(dbPath)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM ontol_domain_model WHERE delete_flag='0'"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def loadDomainAttrs(dbPath: str) -> dict[str, list[dict]]:
    """读取所有领域字段，按 domain_model_id 分组。返回 {model_id: [attr_dict, ...]}。"""
    conn = sqlite3.connect(dbPath)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM ontol_domain_attr WHERE delete_flag='0' ORDER BY attr_order"
    ).fetchall()
    conn.close()
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        r = dict(row)
        modelId = r["domain_model_id"]
        grouped.setdefault(modelId, []).append(r)
    return grouped


def buildNodeProps(
    model: dict, attrs: list[dict], snowflake: SnowflakeGenerator,
) -> dict:
    """构建 Memgraph 节点属性字典。

    基础属性来自 domain_model 表，动态属性来自 domain_attr 表（code → default value 或空字符串）。
    """
    # 基础属性
    props: dict = {
        "name": model["name"],
        "code": model["code"],
        "ont_type": model["ontol_model_id"],        # M_ENTITY / M_SCENE
        "id": snowflake.next_id(),                    # Snowflake int64
        "domain_model_id": model["id"],               # 回链到 ontol_domain_model.id
        "domain_level": model.get("domain_level") or 0,
        "create_time": DateUtils.timestamp(),
        "update_time": DateUtils.timestamp(),
        "verification_state": "0",
    }

    # 动态属性 — 字段名(code) → 默认值 或 空字符串
    for attr in attrs:
        fieldCode = str(attr["code"] or "").strip()
        if not fieldCode:
            continue
        # 有默认值用默认值，否则空字符串
        defaultVal = attr.get("attr_default_value")
        props[fieldCode] = str(defaultVal) if defaultVal is not None else ""

    return props


async def main():
    dbPath = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "infrastructure", "db", "ontol.db")

    # 初始化图数据库驱动
    settings = get_settings()
    await create_driver(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password or "")
    print(f"图数据库已连接: {settings.neo4j_uri}")

    # 加载数据
    models = loadDomainModels(dbPath)
    attrsByModel = loadDomainAttrs(dbPath)
    # Snowflake 生成器（worker=1, datacenter=1，与全系统一致）
    snowflake = SnowflakeGenerator(worker_id=1, datacenter_id=1)

    print(f"共发现 {len(models)} 个领域模板")
    print("=" * 70)

    # 先清理已有领域模板节点（按 domain_model_id 匹配，避免重复）
    await run_cypher(
        "MATCH (n) WHERE n.domain_model_id IS NOT NULL DETACH DELETE n"
    )
    print("已清理旧领域模板节点")

    for model in models:
        modelId = model["id"]
        modelName = model["name"]
        modelCode = model["code"]
        ontType = model["ontol_model_id"]
        label = TYPE_TO_LABEL.get(ontType, "Entity")
        attrs = attrsByModel.get(modelId, [])

        # 构建节点属性
        props = buildNodeProps(model, attrs, snowflake)

        # 用 run_cypher 直接 MERGE（保留空字符串属性，merge_node 会过滤掉）
        cypher = (
            f"MERGE (n {{name: $name}}) "
            f"SET n += $props "
            f"SET n:{label}"
        )
        await run_cypher(cypher, {"name": modelName, "props": props})

        print(f"[OK] {modelId} | {modelName} ({modelCode})")
        print(f"   ont_type={ontType}  label={label}  fields={len(attrs)}")
        # 打印前 5 个字段名作为预览
        fieldCodes = [a["code"] for a in attrs[:5]]
        print(f"   fields preview: {', '.join(fieldCodes)}{'...' if len(attrs) > 5 else ''}")
        print()

    print("=" * 70)
    print("完成！4 个领域模板节点已写入 Memgraph。")

    # 关闭驱动
    await close_driver()


if __name__ == "__main__":
    asyncio.run(main())
