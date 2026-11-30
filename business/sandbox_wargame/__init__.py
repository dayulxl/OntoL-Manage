"""
沙盘推演业务域 — 副本配置 & 节点关系
--------------------------------
供 ontology_routes、chat_routes、reasoning 引擎调用。

    from business.sandbox_wargame import (
        ensure_cope_version, save_cope_relation, get_cope_relation,
    )
"""

from business.sandbox_wargame.wargame_service import (
    ensure_cope_version,
    create_new_cope_version,
    ensure_cope_for_reasoning,
    save_cope_relation,
    replace_cope_relation,
    get_cope_relation,
    cope_align,
    cope_diff,
    cope_diff_apply,
)
