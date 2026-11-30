import sys; sys.path.insert(0,"d:/OntoL-Admin-Platform")
from config.settings import get_settings; from neo4j import GraphDatabase
s=get_settings()
d=GraphDatabase.driver(s.neo4j_uri,auth=(s.neo4j_user,s.neo4j_password))
with d.session() as sess:
    # 读取所有现有数据的 snowflake_id + label + props
    nodes = list(sess.run("MATCH (n) RETURN n"))
    edges = list(sess.run("MATCH ()-[e]->() RETURN e"))
    print(f"read: {len(nodes)}n {len(edges)}e")
    sess.run("MATCH (n) DETACH DELETE n")
    # 重建节点 — 用 Cypher 字面量 int 直接拼到语句里
    for nr in nodes:
        n=nr["n"]; props=dict(n.items()); sf=int(props.pop("snowflake_id",0))
        lbl=list(n.labels)[0] if n.labels else "Entity"
        sess.run(f"CREATE (n:`{lbl}`) SET n=$p SET n.snowflake_id={sf}",p=props)
    # 重建边
    for er in edges:
        e=er["e"]; props=dict(e.items()); esf=int(props.pop("snowflake_id",0))
        rt=e.type.replace("`","")
        src=int(e.start_node.get("snowflake_id")); tgt=int(e.end_node.get("snowflake_id"))
        sess.run(f"MATCH (a),(b) WHERE a.snowflake_id={src} AND b.snowflake_id={tgt} CREATE (a)-[r:`{rt}`]->(b) SET r=$p SET r.snowflake_id={esf}",p=props)
    # 验证
    r=sess.run("MATCH (n) WHERE n.snowflake_id=$sf RETURN n.name",sf=869266704054751233).single()
    print("target:",r["n.name"] if r else "NOT FOUND")
    print(f"total: {sess.run('MATCH (n) RETURN count(n)').single().value()}n {sess.run('MATCH ()-[e]->() RETURN count(e)').single().value()}e")
d.close()
