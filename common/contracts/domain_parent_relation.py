"""Shared contract for a domain entity's single parent link."""

DOMAIN_PARENT_RELATION_TYPES = frozenset({"R_SUBCLASS_OF", "R_CONTAINS"})


def validate_domain_parent_relation_type(value: object) -> str:
    """Validate the explicit relation semantics of a domain parent link."""
    if not isinstance(value, str) or not value:
        raise ValueError("domain_parent_relation_type 为必填字段")
    if value not in DOMAIN_PARENT_RELATION_TYPES:
        allowed = ", ".join(sorted(DOMAIN_PARENT_RELATION_TYPES))
        raise ValueError(f"domain_parent_relation_type 仅支持: {allowed}")
    return value
