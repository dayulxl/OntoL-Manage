"""重建所有数据，snowflake_id 强制 int"""
import sys; sys.path.insert(0, "d:/OntoL-Admin-Platform")
from config.settings import get_settings; from neo4j import GraphDatabase

s = get_settings()
drv = GraphDatabase.driver(s.neo4j_uri, auth=(s.neo4j_user, s.neo4j_password))
with drv.session() as session:
    nodes = list(session.run("MATCH (n) RETURN n"))
    edges = list(session.run("MATCH ()-[e]->() RETURN e"))
    print(f"读取: {len(nodes)}节点 {len(edges)}边")

    session.run("MATCH (n) DETACH DELETE n")

    for nrec in nodes:
        n = nrec["n"]
        props = dict(n.items())
        sf = int(props.pop("snowflake_id", 0))
        label = list(n.labels)[0] if n.labels else "Entity"
        session.run(f"CREATE (n:`{label}`) SET n = $p SET n.snowflake_id = {sf}", p=props)

    for erec in edges:
        e = erec["e"]
        props = dict(e.items())
        esf = int(props.pop("snowflake_id", 0))
        src_sf = e.start_node.get("snowflake_id")
        tgt_sf = e.end_node.get("snowflake_id")
        rtype = e.type.replace("`", "")
        session.run(
            f"MATCH (a),(b) WHERE a.snowflake_id = {src_sf} AND b.snowflake_id = {tgt_sf} "
            f"CREATE (a)-[r:`{rtype}`]->(b) SET r = $p SET r.snowflake_id = {esf}", p=props)

    nc = session.run("MATCH (n) RETURN count(n)").single().value()
    ec = session.run("MATCH ()-[e]->() RETURN count(e)").single().value()
    ok = session.run("MATCH (n) WHERE n.snowflake_id = $sf RETURN n.name", sf=869266704054751233).single()
    print(f"重建完成: 节点={nc} 边={ec} 目标节点={'OK' if ok else 'NOT FOUND'}")
drv.close()
