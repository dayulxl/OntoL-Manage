"""System field codes are namespaced in templates and graph properties."""

PREFIX = "ontoL_"

# These graph engine keys identify nodes or carry graph topology; template fields
# with the same suffix still have their own namespaced property.
GRAPH_ENGINE_KEYS = frozenset({
    "snowflake_id", "name", "ont_type", "copy_state", "copy_version",
    "source_id", "type", "domain", "template_id", "level", "version",
})


def field_value(props: dict, code: str, default=None):
    """Read a system field by its canonical namespaced code."""
    return props.get(code if code.startswith(PREFIX) else PREFIX + code, default)


def field_key(props: dict, code: str) -> str:
    """DSL property names are exact; callers must use the template code."""
    return code


def mirror_template_fields(props: dict, codes) -> None:
    """Mirror graph engine metadata into matching system fields."""
    for code in codes:
        if not code.startswith(PREFIX):
            continue
        plain = code[len(PREFIX):]
        if plain in GRAPH_ENGINE_KEYS and plain in props and (code not in props or props[code] in (None, "")):
            props[code] = props[plain]
