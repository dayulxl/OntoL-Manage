"""
动态接口 SQLite 数据访问层
--------------------------
ontol_dynamic_api 的数据访问。所有方法使用 sync DatabaseDriver，遵循 Row→dict 返回约定。
"""
from typing import Optional

from infrastructure.db.db_driver import get_driver


def get_dynamic_api_by_code(code: str) -> Optional[dict]:
    """按 api_source.api_code 获取未删除的动态接口配置。"""
    if not code:
        return None
    # 查询动态接口配置（未软删除，按 code 精确匹配）
    rows = get_driver().fetchall_sync(
        "SELECT * FROM ontol_dynamic_api WHERE code=? AND delete_flag='0' LIMIT 1",
        (code,),
    )
    return rows[0] if rows else None
