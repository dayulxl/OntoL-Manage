import sys; sys.path.insert(0,"d:/OntoL-Admin-Platform")
from config.settings import get_settings; from neo4j import GraphDatabase
s=get_settings()
drv=GraphDatabase.driver(s.neo4j_uri,auth=(s.neo4j_user,s.neo4j_password))
with drv.session() as sess:
    nodes=list(sess.run("MATCH (n) RETURN n"))
    edges=list(sess.run("MATCH ()-[e]->() RETURN e"))
    sess.run("MATCH (n) DETACH DELETE n")
    for nr in nodes:
        n=nr["n"];p=dict(n.items());sf_val=p.pop("snowflake_id",0)
        lbl=list(n.labels)[0] if n.labels else "Entity"
        sess.run("CREATE (n:`"+lbl+"`) SET n=$p SET n.snowflake_id=toInteger($sf)",p=p,sf=str(sf_val))
    for er in edges:
        e=er["e"];p=dict(e.items());esf_val=p.pop("snowflake_id",0)
        rt=e.type.replace("`","")
        src=e.start_node.get("snowflake_id");tgt=e.end_node.get("snowflake_id")
        sess.run("MATCH (a {snowflake_id: $src}), (b {snowflake_id: $tgt}) CREATE (a)-[r:`"+rt+"`]->(b) SET r=$p SET r.snowflake_id=toInteger($esf)",src=src,tgt=tgt,p=p,esf=str(esf_val))
    r=sess.run("MATCH (n) WHERE n.snowflake_id=$sf RETURN n.name",sf=869266704054751233).single()
    print("OK" if r else "FAIL",":", r["n.name"] if r else "")
drv.close()
