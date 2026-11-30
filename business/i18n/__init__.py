"""国际化服务 — 词汇表加载与查询。"""
import json
from pathlib import Path

from business.i18n.constants import (
    LANG_ZH_CN,
    LANG_EN_US,
    LANG_OPTIONS,
    DEFAULT_LOCALE,
)

_DIR = Path(__file__).parent
_LOCALES = (LANG_ZH_CN, LANG_EN_US)
_vocab_cache: dict[str, dict[str, str]] = {}


def _load(locale: str) -> dict[str, str]:
    """加载指定语言的 JSON 词汇表（带缓存）。"""
    if locale not in _LOCALES:
        locale = DEFAULT_LOCALE
    if locale not in _vocab_cache:
        path = _DIR / f"{locale}.json"
        if not path.exists():
            return {}
        _vocab_cache[locale] = json.loads(path.read_text(encoding="utf-8"))
    return _vocab_cache[locale]


def get_vocab(locale: str = "") -> dict[str, str]:
    """获取指定语言的完整词汇表。locale 为空则用 zh_CN。"""
    return _load(locale or DEFAULT_LOCALE)


def translate(key: str, locale: str = "") -> str:
    """翻译单个 key。找不到则返回 key 本身。"""
    vocab = get_vocab(locale)
    return vocab.get(key, key)


def available_locales() -> list[str]:
    """返回可用的语言列表。"""
    return list(_LOCALES)


def default_locale() -> str:
    """返回默认语言。"""
    return DEFAULT_LOCALE
