"""
LLM 提示词 — 按步骤拆分
======================
所有外部 import 路径保持不变::

    from business.upload.prompts import build_entity_classify_prompt

文件结构::

    prompts/
    ├── __init__.py                    # 统一 re-export
    ├── common.py                      # 共享: 类型定义 + 格式化工具
    ├── step1_entity_classify.py       # Step 1a: 实体分类
    ├── step1_relation_extract.py      # Step 1b: 关系提取
    ├── step2_graph_construction.py    # Step 2:  图谱构建
    ├── step3_fill_values.py           # Step 3:  属性值填写
    ├── step4_review.py               # Step 4:  最终审查
    └── legacy.py                      # 遗留: 旧提示词 (兼容)
"""

# ── 共享工具 ──
from .common import (                   # noqa: F401
    fmt_field,
    ENTITY_ONTOLOGY_TYPES,
    RELATION_ONTOLOGY_TYPES,
    fmt_ontology_types,
)

# ── Step 1a: 实体分类 ──
from .step1_entity_classify import (    # noqa: F401
    build_entity_classify_prompt,
)

# ── Step 1b: 关系提取 ──
from .step1_relation_extract import (   # noqa: F401
    build_relation_extract_prompt,
)

# ── Step 2: 图谱构建 ──
from .step2_graph_construction import ( # noqa: F401
    build_graph_construction_prompt,
)

# ── Step 3: 属性填写 ──
from .step3_fill_values import (        # noqa: F401
    build_fill_values_prompt,
)

# ── Step 3b: 业务模板 & 字段生成 ──
from .step3_domain_template import (    # noqa: F401
    build_domain_template_prompt,
)

# ── Step 4: 最终审查 ──
from .step4_review import (            # noqa: F401
    build_review_prompt,
)

# ── 遗留 (兼容旧接口) ──
from .legacy import (                   # noqa: F401
    build_ontology_prompt,
    build_classify_prompt,
    build_extract_prompt,
    build_classify_ontology_prompt,
    build_relation_prompt,
)
