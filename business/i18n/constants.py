"""国际化语言编码常量。

统一管理全系统可用的语言编码，前后端共用同一数据源。
"""

# ── 语言编码 ──
LANG_ZH_CN = "zh_CN"
LANG_EN_US = "en_US"

# ── 所有可用语言（元组，不可变） ──
_LOCALES = (LANG_ZH_CN, LANG_EN_US)

# ── 默认语言 ──
DEFAULT_LOCALE = LANG_ZH_CN

# ── 用户可选语言列表（前端下拉框 / API 返回用） ──
LANG_OPTIONS = [
    {"value": LANG_ZH_CN, "label": "中文"},
    {"value": LANG_EN_US, "label": "English"},
]
