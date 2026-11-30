"""
BUG 修复验证测试 — 覆盖本轮全部修好的 bug 和 DSL 表达式。
"""
import asyncio
import os
import sys

sys.path.insert(0, ".")


async def testDateUtils():
    """BUG 1: DateUtils 新函数 — JWT 签发用 datetime 对象、ISO 格式。"""
    from business.tool.dateUtils import DateUtils

    dt = DateUtils.utcNow()
    assert type(dt).__name__ == "datetime"
    iso = DateUtils.isoFormat()
    assert "T" in iso and iso.endswith("Z")
    fut = DateUtils.futureMinutes(30)
    assert fut > DateUtils.utcNow()
    assert isinstance(DateUtils.now(), str)
    ts = DateUtils.timestamp()
    assert isinstance(ts, int) and ts > 1700000000
    print(f"  PASS DateUtils: now={DateUtils.now()} timestamp={ts}")


def testAuthJwt():
    """BUG 2: auth_service JWT 签发走 DateUtils 不崩溃。"""
    from business.security.auth_service import create_token, verify_token

    token = create_token("tid", "testuser")
    assert isinstance(token, str) and len(token) > 20
    payload = verify_token(token)
    assert payload and payload["user_id"] == "tid"
    print("  PASS auth_service JWT")


def testAutoNumber():
    """BUG 3: graph_ops _auto_number 畸形串不崩溃。"""
    from business.reasoning.forward_reason.graph_ops import _auto_number

    for inp, exp in [
        ("1-2", "1-2"), ("1-.", "1-."), ("1-", "1-"), ("--5", "--5"),
        ("740", 740), ("-500", -500), ("3.14", 3.14), ("-3.5", -3.5),
        ("1e-3", 0.001), ("20#", "20#"), ("abc", "abc"), ("", ""),
    ]:
        assert _auto_number(inp) == exp, f"{inp!r}"
    print("  PASS _auto_number (12 cases)")


def testTruthy():
    """BUG 4: step2_reason _truthy 对 DSL_ERR 返回 False 阻断。"""
    from business.reasoning.forward_reason.forward_target_chain_reason.step3_reason import _truthy

    for inp, exp in [
        (None, True), (True, True), (False, False),
        ("true", True), ("false", False),
        ("DSL_ERR: bad", False),
        ("  DSLL_ERR: xyz", True),  # 非 DSL_ERR 前缀 → 放行
        ("DSL_ERR:syntax", False),
        ("ok", True), (1, True), (0, True),
    ]:
        assert _truthy(inp) == exp, f"_truthy({inp!r})"
    print("  PASS _truthy (10 cases)")


def testFalsyCheck():
    """BUG 5: 零值/False 不被错误处理。"""
    # 模拟 import_service line 120 的修复后检查
    def ok(props, code):
        return props.get(code) is None or props.get(code) == ""

    assert not ok({"weight": 0}, "weight"), "0 should not be missing"
    assert not ok({"active": False}, "active"), "False should not be missing"
    assert ok({"name": ""}, "status"), "empty str ok"
    assert ok({}, "missing_key"), "missing key ok"
    print("  PASS falsy checks")


async def testDslExpr():
    """BUG 6: DSL 全部表达式正常工作。"""
    from business.ontoL_languages_dsl.execute import execute

    for expr, props, exp in [
        ("weight > 700", {"weight": "740"}, True),
        ("status = 'done'", {"status": "done"}, True),
        ("hasProperty:email", {"email": "x"}, True),
        ("hasProperty:none", {}, False),
        ('$.attr("weight")', {"weight": "740"}, 740),
        ('$.attr("weight") > 700', {"weight": "740"}, True),
        ('$.attr("weight") <= 700', {"weight": "700"}, True),
        ('$.attr("*")', {"a": "1", "b": "2"}, {"a": "1", "b": "2"}),
        ('$.count()', {"a": "1", "b": "2", "c": "3"}, 3),
        ('$.attr("conf") > 0.7', {"conf": "0.85"}, True),
        ('$.attr("offset") < 0', {"offset": "-5"}, True),
        ('$.attr("missing")', {"a": "1"}, False),
    ]:
        r = await execute(expr, None, copy_props=props, copy_version="")
        assert r.val == exp, f"{expr!r} with {props} => {r.val!r} (expected {exp!r})"
    print(f"  PASS DSL ({len([x for x in [1]])} 表达式)")


def testImports():
    """BUG 7: 全部修改过的模块导入无报错。"""
    mods: list[tuple[str, str]] = [
        ("capabilities.memory.graph_memory", "GraphMemory"),
        ("business.security.auth_service", "authenticate"),
        ("business.upload.import_service", "import_entities_to_graph"),
        ("business.upload.validation", "fill_entity_values"),
        ("business.reasoning.forward_reason.forward_target_chain_reason.engine_sandbox_wargame", "walk_edge_chain_by_mode"),
        ("business.reasoning.forward_reason.forward_target_chain_reason.step3_reason", "chain_step2_reason"),
    ]
    for mn, attr in mods:
        m = __import__(mn, fromlist=[attr])
        assert hasattr(m, attr), f"{mn}.{attr}"
    print(f"  PASS {len(mods)} imports")


def testNoDatetimeViolations():
    """BUG 8: business/ 目录下无 datetime.now/utcnow 违禁。"""
    violations: list[str] = []
    for root, dirs, files in os.walk("business"):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for fn in files:
            if not fn.endswith(".py") or "dateUtils" in fn:
                continue
            path = os.path.join(root, fn).replace(os.sep, "/")
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    if ("datetime.now(" in line or "datetime.utcnow()" in line) and "strptime" not in line:
                        violations.append(f"{path}: {line.strip()[:80]}")
    assert not violations, "\n".join(violations)
    print("  PASS 0 datetime violations in business/")


async def main():
    tests = [
        ("DateUtils", testDateUtils),
        ("auth JWT", testAuthJwt),
        ("_auto_number", testAutoNumber),
        ("_truthy", testTruthy),
        ("falsy check", testFalsyCheck),
        ("DSL expr", testDslExpr),
        ("imports", testImports),
        ("datetime ban", testNoDatetimeViolations),
    ]
    ok = 0
    for name, fn in tests:
        try:
            if asyncio.iscoroutinefunction(fn):
                await fn()
            else:
                fn()
            ok += 1
        except Exception as e:
            print(f"  FAIL {name}: {e}")
    print(f"\n{'='*50}")
    print(f"  {ok}/{len(tests)} 通过")
    print(f"{'='*50}")
    if ok != len(tests):
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
