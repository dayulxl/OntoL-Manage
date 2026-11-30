"""从 D:\Memgraph\hs_bg_data 还原图数据库（先清空再导入）"""
import asyncio, json, os
from config.settings import get_settings
from infrastructure.graph.neo4j import create_driver, get_driver
from business.tool.snowflake import new_snowflake_id

BACKUP_DIR = r"D:\Memgraph\hs_bg_data"

async def restore():
    # 读取备份
    with open(os.path.join(BACKUP_DIR, "nodes.json"), "r", encoding="utf-8") as f:
        nodes = json.load(f)
    with open(os.path.join(BACKUP_DIR, "edges.json"), "r", encoding="utf-8") as f:
        edges = json.load(f)
    print(f"备份: {len(nodes)} 节点, {len(edges)} 边")

    s = get_settings()
    await create_driver(s.neo4j_uri, s.neo4j_user, s.neo4j_password)
    driver = await get_driver()
    async with driver.session() as session:
        # 清空图
        r = await session.run("MATCH (n) DETACH DELETE n RETURN count(n) AS cnt")
        deleted = (await r.single())["cnt"]
        print(f"已清空 {deleted} 个节点")

        # 还原节点（保留原始 snowflake_id）
        for nd in nodes:
            props = dict(nd.get("properties", {}))
            sf = nd.get("snowflake_id") or props.get("snowflake_id")
            if sf is not None:
                props["snowflake_id"] = int(sf)
            labels_str = ":".join(nd.get("labels", ["Entity"]))
            await session.run(f"CREATE (n:{labels_str}) SET n = $props", props=props)
        print(f"已还原 {len(nodes)} 个节点")

        # 还原边（保留原始 snowflake_id）
        edge_count = 0
        for ed in edges:
            src = ed.get("source_sf")
            tgt = ed.get("target_sf")
            if not src or not tgt: continue
            props = dict(ed.get("properties", {}))
            esf = ed.get("snowflake_id") or props.get("snowflake_id")
            if esf is not None:
                props["snowflake_id"] = int(esf)
            rel_type = ed.get("type", "R_CONTAINS").replace("`", "")
            await session.run(
                f"MATCH (a {{snowflake_id: $src}}), (b {{snowflake_id: $tgt}}) CREATE (a)-[r:`{rel_type}`]->(b) SET r = $props",
                src=int(src), tgt=int(tgt), props=props)
            edge_count += 1
        print(f"已还原 {edge_count} 条边")

    print("还原完成")

asyncio.run(restore())
