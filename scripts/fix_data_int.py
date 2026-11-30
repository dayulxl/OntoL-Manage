import sys; sys.path.insert(0,"d:/OntoL-Admin-Platform")
from config.settings import get_settings; from neo4j import GraphDatabase

s=get_settings()
drv=GraphDatabase.driver(s.neo4j_uri,auth=(s.neo4j_user,s.neo4j_password))
with drv.session() as sess:
    nodes=list(sess.run("MATCH (n) RETURN n"))
    edges=list(sess.run("MATCH ()-[e]->() RETURN e"))
    sess.run("MATCH (n) DETACH DELETE n")
    for rec in nodes:
        n=rec["n"];p=dict(n.items());sf=int(p.pop("snowflake_id",0))
        lbl=list(n.labels)[0] if n.labels else "Entity"
        sess.run("CREATE (n:`"+lbl+"`) SET n = $p",p=p)
    print(f"nodes: {len(nodes)} rebuilt")
    for rec in edges:
        e=rec["e"];p=dict(e.items());esf=int(p.pop("snowflake_id",0))
        rt=e.type.replace("`","")
        src=e.start_node.get("snowflake_id");tgt=e.end_node.get("snowflake_id")
        sess.run("MATCH (a {snowflake_id: $src}), (b {snowflake_id: $tgt}) CREATE (a)-[r:`"+rt+"`]->(b) SET r = $p",src=src,tgt=tgt,p=p)
    print(f"edges: {len(edges)} rebuilt")
    r=sess.run("MATCH (n) WHERE n.snowflake_id=$sf RETURN n.name",sf=869266704054751233).single()
    print("target:",r["n.name"] if r else "NOT FOUND")
    print(f"total: nodes={sess.run('MATCH (n) RETURN count(n)').single().value()} edges={sess.run('MATCH ()-[e]->() RETURN count(e)').single().value()}")
drv.close()
