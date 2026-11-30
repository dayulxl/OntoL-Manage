"""
RBAC 体系编码常量 — 权限类型 (perm_type) + 菜单类型 (menu_type) 统一用这一套。

编码：
    action = 按钮/操作级 — 控制页面内按钮显隐
    menu   = 菜单/页面级 — 控制导航可见性 + 可点击菜单路由

使用：
    from business.dynamic_constant.rbac_const import (
        RBAC_TYPE_DEFAULT, RBAC_TYPE_LABEL_CN,
        RBAC_TYPE_ACTION, RBAC_TYPE_MENU,
    )

对应库表：
    ontol_sys_permission.perm_type — action / menu
    ontol_sys_menu.menu_type        — action(目录-无路由) / menu(菜单-有路由)
"""

RBAC_TYPE_DEFAULT: str = "action"
RBAC_TYPE_ACTION:  str = "action"  # 按钮/操作
RBAC_TYPE_MENU:    str = "menu"    # 菜单/页面

RBAC_TYPE_LABEL_CN: dict[str, str] = {
    "action": "按钮",
    "menu":   "菜单",
}

# 全部合法编码
RBAC_TYPE_CODES: frozenset = frozenset(RBAC_TYPE_LABEL_CN.keys())


def get_label_cn(code: str) -> str:
    """编码 → 中文标签。"""
    if not code: return RBAC_TYPE_LABEL_CN[RBAC_TYPE_MENU]
    return RBAC_TYPE_LABEL_CN.get(code, code)


def is_valid(code: str) -> bool:
    """编码是否合法。空值默认合法（视为 menu）。"""
    return not code or code in RBAC_TYPE_CODES
