import sys; sys.path.insert(0,"d:/OntoL-Admin-Platform")
from config.settings import get_settings; from neo4j import GraphDatabase
s=get_settings();d=GraphDatabase.driver(s.neo4j_uri,auth=(s.neo4j_user,s.neo4j_password))
with d.session() as ses:
    nodes=[dict(x) for x in ses.run("MATCH (n) RETURN type(n.snowflake_id) AS t LIMIT 5")]
    edges=[dict(x) for x in ses.run("MATCH ()-[e]->() RETURN type(e.snowflake_id) AS t LIMIT 5")]
    print("nodes:", [x["t"] for x in nodes])
    print("edges:", [x["t"] for x in edges])
    ok=ses.run("MATCH (n) WHERE n.snowflake_id=$sf RETURN n.name",sf=869266704054751233).single()
    print("int query:", ok["n.name"] if ok else "NOT FOUND")
d.close()
