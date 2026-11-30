"""Export original Memgraph nodes and edges to JSON backup (excludes copy data)."""
import asyncio, json, os
from config.settings import get_settings
from infrastructure.graph.neo4j import create_driver, get_driver

BACKUP_DIR = r"D:\Memgraph\hs_bg_data"

async def export():
    s = get_settings()
    await create_driver(s.neo4j_uri, s.neo4j_user, s.neo4j_password)
    driver = await get_driver()
    os.makedirs(BACKUP_DIR, exist_ok=True)

    async with driver.session() as session:
        r = await session.run(
            "MATCH (n) WHERE n.copy_version IS NULL OR n.copy_version = '' "
            "RETURN n.snowflake_id AS sf, labels(n) AS labels, properties(n) AS props")
        nodes = []
        async for rec in r:
            nodes.append({"snowflake_id": rec["sf"], "labels": list(rec["labels"]), "properties": dict(rec["props"])})
        with open(os.path.join(BACKUP_DIR, "nodes.json"), "w", encoding="utf-8") as f:
            json.dump(nodes, f, ensure_ascii=False, indent=2, default=str)
        print(f"Exported {len(nodes)} nodes")

        r2 = await session.run(
            "MATCH (a)-[e]->(b) WHERE (e.copy_version IS NULL OR e.copy_version = '') "
            "RETURN e.snowflake_id AS sf, type(e) AS t, properties(e) AS props, a.snowflake_id AS src, b.snowflake_id AS tgt")
        edges = []
        async for rec in r2:
            edges.append({"snowflake_id": rec["sf"], "type": rec["t"], "properties": dict(rec["props"]),
                          "source_sf": rec["src"], "target_sf": rec["tgt"]})
        with open(os.path.join(BACKUP_DIR, "edges.json"), "w", encoding="utf-8") as f:
            json.dump(edges, f, ensure_ascii=False, indent=2, default=str)
        print(f"Exported {len(edges)} edges")

    print(f"Backup saved to {BACKUP_DIR}")

asyncio.run(export())
