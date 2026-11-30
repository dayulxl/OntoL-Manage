"""本体类型（M_*）标识色常量。

场景「选择实体」页的类目树色点由后端下发（PRD 要求前端不自行配色），
色值与前端共享常量同源：

    前端：webAPP/templates/components/typeFilterCard/typeFilterCard.js
          → _ontol.TypeFilter.M_TYPE_COLORS

后端在此维护一份等价映射，供 /api/v1/scene-catalog/tree 下发 color 字段。
"""

# 本体类型 code → 十六进制颜色（与前端 M_TYPE_COLORS 保持一致）
ONTO_TYPE_COLORS: dict[str, str] = {
    "M_ENTITY": "#f59e0b",
    "M_BEHAVIOR": "#3b82f6",
    "M_RULE": "#8b5cf6",
    "M_SCENE": "#10b981",
    "M_ACTOR": "#ef4444",
    "M_EXCEPTION": "#f97316",
    "M_QUALITY": "#06b6d4",
    "M_EVENT": "#eab308",
    "M_TEMPLATE": "#6b7280",
    "M_RULER": "#d946ef",
}

# 兜底色 — 未登记的本体类型统一按实体色渲染，避免前端拿到空色值
ONTO_TYPE_COLOR_DEFAULT: str = ONTO_TYPE_COLORS["M_ENTITY"]


def getOntoTypeColor(ont_type: str | None) -> str:
    """按本体类型取标识色。

    参数:
        ont_type: 本体类型 code（如 M_ENTITY）；允许为空或 None。

    返回:
        十六进制颜色字符串；未登记类型返回 ONTO_TYPE_COLOR_DEFAULT。
    """
    # 归一化：去空格后查表，未命中走兜底色
    normalized_type = (ont_type or "").strip()
    return ONTO_TYPE_COLORS.get(normalized_type, ONTO_TYPE_COLOR_DEFAULT)
