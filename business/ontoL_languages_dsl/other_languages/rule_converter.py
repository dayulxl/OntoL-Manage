"""
Rule → Cypher 转换器
---------------------
推理方向设定 + 推理策略 → Cypher 遍历语句。

格式:
  rule:forwardChain   → 前链推理（默认）：从种子沿所有出边遍历
  rule:backwardChain  → 后链推理：从目标反推回种子

Cypher 产出:
  forwardChain  → MATCH path = (seed)-[r*]->(leaf)
  backwardChain → MATCH path = (seed)<-[r*]-(root)

所有边类型统一参与推理，不按前缀过滤。路径筛选由 PathFinder 完成。
"""

RULE_PREFIX = "rule:"
FORWARD_CHAIN = "forwardChain"
BACKWARD_CHAIN = "backwardChain"


def parse_direction(value: str) -> str:
    """从 rule:xxx 提取方向。"""
    return value.strip().replace(RULE_PREFIX, "")


def direction_from_edge(edge_props: dict) -> str:
    """
    从边的 ruleId 属性推断推理方向。
    默认 forwardChain。
    """
    rule_id = edge_props.get("ruleId", "")
    if not rule_id:
        return FORWARD_CHAIN
    return parse_direction(rule_id)


# ================================================================
# 前链推理 Cypher
# ================================================================

def forward_chain_cypher(seed_id: int, max_depth: int = 10) -> str:
    """
    从种子节点沿所有出边正向遍历，返回完整路径。
    所有边类型均参与遍历，不按前缀过滤。
    """
    return f"""
    MATCH path = (seed)-[r*..{max_depth}]->(target)
    WHERE seed.snowflake_id = {seed_id}
    RETURN nodes(path) AS chain, relationships(path) AS edges,
           length(path) AS depth
    ORDER BY depth
    """


# ================================================================
# 后链推理 Cypher
# ================================================================

def backward_chain_cypher(seed_id: int, max_depth: int = 10) -> str:
    """
    从种子节点反向查找所有指向它的边。
    所有边类型均参与，不按前缀过滤。
    """
    return f"""
    MATCH path = (source)-[r*..{max_depth}]->(target)
    WHERE target.snowflake_id = {seed_id}
    RETURN nodes(path) AS chain, relationships(path) AS edges,
           length(path) AS depth
    ORDER BY depth
    """


# ================================================================
# 综合遍历 Cypher
# ================================================================

def traverse_cypher(direction: str, seed_id: int, max_depth: int = 10) -> str:
    """根据方向返回对应的遍历 Cypher。"""
    if direction == BACKWARD_CHAIN:
        return backward_chain_cypher(seed_id, max_depth)
    return forward_chain_cypher(seed_id, max_depth)


def is_rule_expression(value: str) -> bool:
    """判断是否为规则表达式。"""
    return value.strip().startswith(RULE_PREFIX)
