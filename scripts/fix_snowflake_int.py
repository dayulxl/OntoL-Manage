"""修复 Memgraph 中所有 snowflake_id 为 int 类型"""
import sys; sys.path.insert(0, "d:/OntoL-Admin-Platform")
from config.settings import get_settings; from neo4j import GraphDatabase

s = get_settings()
drv = GraphDatabase.driver(s.neo4j_uri, auth=(s.neo4j_user, s.neo4j_password))
with drv.session() as session:
    # 节点
    rows = list(session.run("MATCH (n) RETURN toString(n.snowflake_id) AS s"))
    for r in rows:
        v = int(r["s"])
        session.run(f"MATCH (n) WHERE toString(n.snowflake_id)=\"{v}\" SET n.snowflake_id = {v}")
    print(f"节点: {len(rows)} 已修复")

    # 边
    erows = list(session.run("MATCH ()-[e]->() RETURN toString(e.snowflake_id) AS s"))
    for r in erows:
        v = int(r["s"])
        session.run(f"MATCH ()-[e]->() WHERE toString(e.snowflake_id)=\"{v}\" SET e.snowflake_id = {v}")
    print(f"边: {len(erows)} 已修复")

    # 验证
    nc = session.run("MATCH (n) RETURN count(n)").single().value()
    ec = session.run("MATCH ()-[e]->() RETURN count(e)").single().value()
    ok = session.run("MATCH (n) WHERE n.snowflake_id = $sf RETURN n.name", sf=869266704004419584).single()
    print(f"节点={nc} 边={ec} int_ok={ok is not None}")
drv.close()
print("done")
