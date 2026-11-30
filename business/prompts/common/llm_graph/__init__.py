"""llm-graph — LLM 图建模提示词组合

阻断逻辑、导入状态、Agent 默认提示词的统一出口。
DSL 语法统一使用 dsl/ 目录下的 ONTOLOGY_DSL_SPEC。
Python 不给目录名用连字符，但这里用相对导入避开。
"""

from .edge_logic_spec import EDGE_LOGIC_SPEC
from .graph_status_spec import GRAPH_STATUS_SPEC
from capabilities.prompts.api_chat_default_prompt import CHAT_DEFAULT_PROMPT

__all__ = [
    "EDGE_LOGIC_SPEC",
    "GRAPH_STATUS_SPEC",
    "CHAT_DEFAULT_PROMPT",
]
