"""
全自动导入四步管线 — 统一下载入口
=================================
四个步骤各自独立，每步一个 Python 文件，通过 business/api/ 统一暴露。

    from business.upload.auto_import import (
        classify_ontology_elements,     # Step 1: 本体要素识别与分类（两次 LLM 调用）
        build_templates_and_check_graph,# Step 2: 级联链关联 + 异常链接 + 边属性填充 + 图查重
        fill_entity_attributes,         # Step 3: 属性填写
        review_import_and_audit,        # Step 4: 审查 + 导入 + 审计
    )
"""
from business.upload.auto_import.step1_classify import classify_ontology_elements          # noqa: F401
from business.upload.auto_import.step2_template import build_templates_and_check_graph      # noqa: F401
from business.upload.auto_import.step3_attributes import fill_entity_attributes              # noqa: F401
from business.upload.auto_import.step4_review import review_import_and_audit                  # noqa: F401
from business.upload.auto_import.pipeline import (                                            # noqa: F401
    agentic_import_pipeline,
    agentic_import_pipeline_sse,
    AutoImportContext,
)
