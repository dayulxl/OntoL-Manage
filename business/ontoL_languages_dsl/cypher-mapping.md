# OntoL_languages_dsl ↔ Cypher 映射表

## 节点选择器（$n）

| OntoL_languages_dsl | Cypher |
|-----------|--------|
| `$n("Person")` | `MATCH (n1:Person)` |
| `$n("#123")` | `MATCH (n1) WHERE id(n1) = 123` |
| `$n("#101", "#102", "#103")` | `MATCH (n1) WHERE id(n1) IN [101, 102, 103]` |
| `$n('[name="Alice"]')` | `MATCH (n1) WHERE n1.name = 'Alice'` |
| `$n('[name^="Al"]')` | `MATCH (n1) WHERE n1.name STARTS WITH 'Al'` |
| `$n('[name$="ce"]')` | `MATCH (n1) WHERE n1.name ENDS WITH 'ce'` |
| `$n('[name*="li"]')` | `MATCH (n1) WHERE n1.name CONTAINS 'li'` |
| `$n('[skills~="Python"]')` | `MATCH (n1) WHERE 'Python' IN n1.skills` |
| `$n('[email]')` | `MATCH (n1) WHERE n1.email IS NOT NULL` |

## 边选择器（$e）

| OntoL_languages_dsl | Cypher |
|-----------|--------|
| `$e("*")` | `MATCH ()-[e1]->()` |
| `$e("R_CONTAINS")` | `MATCH ()-[e1:R_CONTAINS]->()` |
| `$e("#456")` | `MATCH ()-[e1]->() WHERE id(e1) = 456` |
| `$e('[ontoL_confidence>0.8]')` | `MATCH ()-[e1]->() WHERE e1.ontoL_confidence > 0.8` |
| `$e("R_CONTAINS[required=true]")` | `MATCH ()-[e1:R_CONTAINS]->() WHERE e1.required = true` |

## 过滤与遍历

| OntoL_languages_dsl | Cypher |
|-----------|--------|
| `$n("Person").filter('[age>18]')` | `MATCH (n1:Person) WHERE n1.age > 18` |
| `$n("Person").not_('[type="Manager"]')` | `MATCH (n1:Person) WHERE NOT (n1.type = 'Manager')` |
| `$n("Person").next_n("FRIEND")` | `MATCH (n1:Person)-[:FRIEND]->(n2)` |
| `$n("Person").next_n("*")` | `MATCH (n1:Person)-[]->(n2)` |
| `$n("Person").next_r("WORKS_AT")` | `MATCH (n1:Person)-[r1:WORKS_AT]->()` |
| `$n("Person").prev_n("FRIEND")` | `MATCH (n1:Person)<-[:FRIEND]-(n2)` |
| `$n("Person").prev_n("*")` | `MATCH (n1:Person)<-[]-(n2)` |
| `$n("Person").prev_r("WORKS_AT")` | `MATCH (n1:Person)<-[r1:WORKS_AT]-()` |

## 写入

| OntoL_languages_dsl | Cypher |
|-----------|--------|
| `$n('<Person>', {'name': 'A'})` | `CREATE (n1:Person {name: 'A'})` |
| `$n('#old').remove()` | `MATCH (n1) WHERE id(n1)=old DETACH DELETE n1` |
| `$n('#old').detach()` | `MATCH (n1)-[r]-() WHERE id(n1)=old DELETE r` |
| `$n('#old').empty()` | `MATCH (n1) WHERE id(n1)=old SET n1 = {}` |

## 属性

| OntoL_languages_dsl | Cypher |
|-----------|--------|
| `$n("Person").attr("name")` | `RETURN n1.name` |
| `$n("Person").attr("*")` | `RETURN n1` |
| `$n("#123").attr("name", "Alice")` | `MATCH (n1) WHERE id(n1)=123 SET n1.name='Alice' RETURN n1` |

## 结果集

| OntoL_languages_dsl | Cypher |
|-----------|--------|
| `$n("Person").collect("name")` | `RETURN collect(n1.name)` |
| `$n("Person").unwind("skills")` | `UNWIND n1.skills AS skills` |
| `$n("Person").distinct("dept")` | `RETURN DISTINCT n1.dept` |
| `$n("Person").count()` | `RETURN count(n1)` |
| `$n("Person").order_by("name DESC")` | `ORDER BY n1.name DESC` |
| `$n("Person").limit(10)` | `LIMIT 10` |
