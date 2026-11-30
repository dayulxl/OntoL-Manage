"""
任务流程执行引擎 — DAG 拓扑排序 + 逐节点 JSON 传递 + 执行记录
========================================================================
对标 Apache Airflow / Prefect：DAG → 拓扑排序 → 逐层串行 → 节点 handler。
节点间数据流转走 JSON（上游 outputSchema → 下游 inputSchema 字段匹配）。

依赖：
  - ontol_task_flow / nodes / edges：画布结构
  - ontol_task_node_config：每个节点的运行时配置（数据源ID/SQL/字段映射）
  - ontol_task_execution / ontol_task_node_execution：执行日志
  - business/ontoL_languages_dsl/simple_expr：filter/router 条件评估
  - business/llm_manage/llm_service：agent 节点 LLM 调用
  - business/reasoning/graph_ops：sink 节点写入 Memgraph
  - business/upload/import_service：sink 节点导入图
"""
import json
import sqlite3 as _sqlite3
from typing import Any

from business.tool.dateUtils import DateUtils
from business.tool.uuid_gen import new_id
from infrastructure.db.base_repo import BaseRepository
from infrastructure.db.db_driver import get_driver as _gd

_EXE = BaseRepository(_gd(), "ontol_task_execution", pk="id", soft_delete=False, auto_timestamps=False)
_NXE = BaseRepository(_gd(), "ontol_task_node_execution", pk="id", soft_delete=False, auto_timestamps=False)
_NCFG = BaseRepository(_gd(), "ontol_task_node_config", pk="id", soft_delete=True, auto_timestamps=False)
_DS = BaseRepository(_gd(), "ontol_datasource", pk="id", soft_delete=False, auto_timestamps=False)


# ═══════════════════════════════════════════════════════════════════
# Utils
# ═══════════════════════════════════════════════════════════════════

def _ts() -> str:
    return DateUtils.now()

def _j(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False)

def _lj(s: str) -> Any:
    try: return json.loads(s) if s else {}
    except (json.JSONDecodeError, TypeError): return s


# ═══════════════════════════════════════════════════════════════════
# DAG Topo Sort (Kahn Algorithm)
# ═══════════════════════════════════════════════════════════════════

def _topsort(nodes: list[dict], edges: list[dict]) -> list[str]:
    """Kahn 拓扑排序 — 返回 node_id 执行顺序。"""
    nids = {n["node_id"] for n in nodes}
    indeg: dict[str, int] = {nid: 0 for nid in nids}
    adj: dict[str, list[str]] = {nid: [] for nid in nids}
    for e in edges:
        s = e["source_node_id"]; t = e["target_node_id"]
        if s in adj and t in indeg:
            adj[s].append(t); indeg[t] += 1
    q = [nid for nid, d in indeg.items() if d == 0]
    order: list[str] = []
    while q:
        cur = q.pop(0); order.append(cur)
        for nxt in adj.get(cur, []):
            indeg[nxt] -= 1
            if indeg[nxt] == 0: q.append(nxt)
    # 环内节点追加
    for nid, d in indeg.items():
        if d > 0: order.append(nid)
    return order


# ═══════════════════════════════════════════════════════════════════
# Main Entry
# ═══════════════════════════════════════════════════════════════════

def runFlow(taskId: str, triggerUserId: str = "") -> dict[str, Any]:
    """执行一次任务编排流程。

    Returns: execution dict {id, task_id, flow_id, status, start_time, node_executions: [...]}
    """
    from business.dataPipeline.pipelineFlowService import get_or_create_flow, get_flow_nodes, get_flow_edges, load_flow
    import traceback

    now = _ts()

    # ── 1. 初始化 execution ──
    flow = get_or_create_flow(taskId)
    dbNodes = get_flow_nodes(flow["id"])
    dbEdges = get_flow_edges(flow["id"])

    if not dbNodes:
        return _fail(taskId, flow["id"], "画布无节点，无法执行")

    # ── 1a. 校验：必须有且仅有一个开始节点 ──
    startNodes = [n for n in dbNodes if n["node_type"] == "start"]
    if len(startNodes) == 0:
        return _fail(taskId, flow["id"], "画布缺少开始节点，无法执行")
    if len(startNodes) > 1:
        return _fail(taskId, flow["id"], f"画布有 {len(startNodes)} 个开始节点，只能保留一个")

    # ── 1b. 从 start 节点 BFS 可达性 — 只执行 start 下游节点 ──
    adjMap: dict[str, list[str]] = {}
    for e in dbEdges:
        s = e["source_node_id"]; t = e["target_node_id"]
        adjMap.setdefault(s, []).append(t)
    reachable: set[str] = set()
    queue = [startNodes[0]["node_id"]]
    while queue:
        cur = queue.pop(0)
        if cur in reachable: continue
        reachable.add(cur)
        for nxt in adjMap.get(cur, []):
            if nxt not in reachable:
                queue.append(nxt)
    reachable.add(startNodes[0]["node_id"])

    executableNodes = [n for n in dbNodes if n["node_id"] in reachable]
    orphanNodes = [n for n in dbNodes if n["node_id"] not in reachable]
    executableEdges = [e for e in dbEdges if e["source_node_id"] in reachable and e["target_node_id"] in reachable]

    exeId = new_id()
    _EXE.execute_write_sync(
        "INSERT INTO ontol_task_execution (id,task_id,flow_id,trigger_user_id,start_time,status,error_message,created_at,updated_at) VALUES (?,?,?,?,?,0,'',?,?)",
        exeId, taskId, flow["id"], triggerUserId, now, now, now)

    # ── 2. 拓扑排序 — 只对可执行节点 ──
    order = _topsort(executableNodes, executableEdges)
    # node_id → db row map
    nMap: dict[str, dict] = {}
    for n in executableNodes:
        nid = n["node_id"]
        nd = _lj(n["node_data"])
        nMap[nid] = {"id": n["id"], "node_id": nid, "type": n["node_type"], "data": nd}

    # ── 3. 加载配置表 ──
    from business.dataPipeline.pipelineNodeConfigService import getConfigsBatch
    configs = getConfigsBatch([n["id"] for n in executableNodes])

    # ── 4. 逐节点执行 ──
    ctx: dict[str, dict] = {}  # node_id → 该节点完整 output（含 id/name/type/msg/status/result）
    nodeResults: list[dict] = []

    for nid in order:
        ni = nMap.get(nid)
        if not ni: continue

        nodeType = ni["type"]
        ndData = ni["data"]
        nodeLabel = ndData.get("label") or nodeType
        cfgRow = configs.get(ni["id"], {})
        cfg = cfgRow.get("config_data", {}) if cfgRow else {}
        if isinstance(cfg, str): cfg = _lj(cfg)

        # 收集上游 outputs → 合并为当前节点的 input
        upstreamNids = [e["source_node_id"] for e in executableEdges if e["target_node_id"] == nid]
        upstreamOutputs: list[dict] = []
        inputData: dict[str, Any] = {}
        for upNid in upstreamNids:
            if upNid in ctx:
                upOut = ctx[upNid]
                upstreamOutputs.append(upOut)
                # 合并上游的 result 到 input
                upResult = upOut.get("result", {})
                if isinstance(upResult, dict):
                    for k, v in upResult.items():
                        if k not in inputData: inputData[k] = v

        # 合并 ndData 中的 inputSchema 作为模板
        ischema = ndData.get("inputSchema") or {}
        if isinstance(ischema, dict) and not inputData:
            inputData = {"input": ndData.get("config") or cfg}

        # 创建节点执行记录 — status=1(执行中)
        nxeId = new_id()
        _NXE.execute_write_sync(
            "INSERT INTO ontol_task_node_execution (id,execution_id,node_id,status,input_data,output_data,start_time,created_at,updated_at) VALUES (?,?,?,1,?,?,?,?,?)",
            nxeId, exeId, ni["id"], _j(inputData), "{}", now, now, now)

        # ── 执行 handler → 包装 6 通用 key ──
        try:
            rawOutput = _dispatch(nodeType, ndData, inputData, cfg, ni["id"])
            # 统一 wrapper：每个 handler 只需返回 {msg, status, result}，引擎补 id/name/type
            output = {
                "id": nid,
                "name": nodeLabel,
                "type": nodeType,
                "msg": rawOutput.get("msg", ""),
                "status": rawOutput.get("status", 200),
                "result": rawOutput.get("result", {}),
                "_upstream": [u.get("id") for u in upstreamOutputs],  # 上游节点 ID 追踪
            }
            nodeStatus = 2  # 成功
            _NXE.execute_write_sync(
                "UPDATE ontol_task_node_execution SET status=2,output_data=?,end_time=?,updated_at=? WHERE id=?",
                _j(output), _ts(), _ts(), nxeId)
        except Exception as exc:
            tb = traceback.format_exc()
            output = {
                "id": nid,
                "name": nodeLabel,
                "type": nodeType,
                "msg": str(exc)[:500],
                "status": 500,
                "result": {"__error": str(exc), "__traceback": tb[:2000]},
                "_upstream": [],
            }
            nodeStatus = 3  # 失败
            _NXE.execute_write_sync(
                "UPDATE ontol_task_node_execution SET status=3,output_data=?,end_time=?,updated_at=? WHERE id=?",
                _j(output), _ts(), _ts(), nxeId)

        ctx[nid] = output
        nodeResults.append({
            "node_id": nid, "node_type": nodeType, "status": output["status"] == 200 and 2 or 3,
            "label": nodeLabel, "msg": output["msg"], "result": output["result"],
        })

    # ── 5. 收尾 ──
    failed = [r for r in nodeResults if r["status"] == 3]
    finalStatus = 2 if failed else 1
    finalError = "; ".join([r["result"].get("__error", "") for r in failed]) if failed else ""
    _EXE.execute_write_sync(
        "UPDATE ontol_task_execution SET status=?,end_time=?,error_message=?,updated_at=? WHERE id=?",
        finalStatus, _ts(), finalError[:2000], _ts(), exeId)

    return {
        "id": exeId, "task_id": taskId, "flow_id": flow["id"],
        "status": finalStatus, "start_time": now, "end_time": _ts(),
        "error_message": finalError[:2000],
        "node_executions": nodeResults,
    }


# ═══════════════════════════════════════════════════════════════════
# Router
# ═══════════════════════════════════════════════════════════════════

def _dispatch(nodeType: str, ndData: dict, inputs: dict, cfg: dict, dbNodeId: int) -> dict:
    """按节点类型路由到对应 handler。"""
    h = {
        "start":     _hStart,  "end":       _hEnd,
        "source":    _hSource, "sourceData": _hSource, "filter":    _hFilter,
        "transform": _hTransform, "join":   _hJoin,
        "aggregate": _hAggregate, "sink":   _hSink,
        "agent":     _hAgent,  "tool":      _hTool,
        "router":    _hRouter, "approve":   _hApprove,
    }
    fn = h.get(nodeType)
    if fn:
        return fn(ndData, inputs, cfg, dbNodeId)
    return {"passthrough": True, "input": inputs, "note": f"未识别的节点类型: {nodeType}"}


# ═══════════════════════════════════════════════════════════════════
# Handlers — each returns {msg, status, result}
# Engine wrapper adds id/name/type on top
# ═══════════════════════════════════════════════════════════════════

def _hStart(nd: dict, inp: dict, cfg: dict, nid: int) -> dict:
    return {"msg": "流程已启动", "status": 200, "result": {"trigger_at": _ts(), "params": cfg.get("trigger_params", {})}}


def _hEnd(nd: dict, inp: dict, cfg: dict, nid: int) -> dict:
    return {"msg": f"流程结束，{len(inp)} 个上游", "status": 200, "result": {"done": True, "upstream_count": len(inp), "summary": inp, "finished_at": _ts()}}


def _hSource(nd: dict, inp: dict, cfg: dict, nid: int) -> dict:
    dsId = cfg.get("datasource_id", "")
    table = cfg.get("table_name", "")
    sql = cfg.get("query", "")
    params = cfg.get("params", {})
    limit = int(cfg.get("limit", 500))

    if not dsId:
        return {"msg": "未配置数据源 ID，请在节点属性面板选择一个数据源", "status": 400, "result": {}}

    # 安全校验：不允许分号分隔的多条 SQL
    if sql:
        import re as _re
        # 去掉字符串字面量内的内容再检查分号
        clean = _re.sub(r"'[^']*'", "''", sql)
        clean = _re.sub(r'"[^"]*"', '""', clean)
        if ";" in clean:
            return {"msg": "查询语句只允许单条 SQL，不支持分号分隔的多条语句", "status": 400, "result": {}}

    # 查询数据源 + 关联类型
    dsRows = _DS.execute_raw_sync(
        "SELECT ds.*, dt.name AS type_name FROM ontol_datasource ds "
        "LEFT JOIN ontol_datasource_type dt ON ds.ontol_datasource_type_id=dt.id "
        "WHERE ds.id=?", dsId)
    if not dsRows:
        return {"msg": f"数据源 {dsId} 不存在", "status": 404, "result": {}}

    ds = dsRows[0]; typeName = ds.get("type_name", "").strip().lower()
    usr = ds.get("username", "").strip(); pwd = ds.get("password", "").strip()
    # 从 url_path 获取连接地址
    url = ds.get("url_path", "").strip()
    # 从 config_extra JSON 解析额外连接参数
    cfgExtra = json.loads(ds.get("config_extra", "{}") or "{}")
    dbName = cfgExtra.get("database", "")

    if not sql:
        if not (table := table.strip()): return {"msg": "未配置表名或 SQL 查询语句", "status": 400, "result": {}}
        sql = f"SELECT * FROM {table}"
    if sql.upper().strip().startswith("SELECT") and "LIMIT" not in sql.upper():
        sql = f"{sql.rstrip(';').strip()} LIMIT {limit}"

    try:
        # SQLite
        if typeName in ("sqlite",):
            conn = _sqlite3.connect(url); conn.row_factory = _sqlite3.Row
            cur = conn.cursor(); cur.execute(sql, tuple(params.values()) if isinstance(params, dict) and params else ())
            rows = [dict(r) for r in cur.fetchall()]; conn.close()
            return {"msg": f"查询成功，返回 {len(rows)} 条", "status": 200, "result": {"data": rows, "count": len(rows), "source": dsId, "table": table or "custom SQL"}}
        # MySQL (url_path = host:port/db)
        if typeName in ("mysql",):
            import pymysql
            # 解析 url_path: host:port/database
            host = url; port = 3306; db = dbName
            if ":" in url: host, portStr = url.split(":", 1); port = int(portStr.split("/")[0]) if "/" in portStr else int(portStr)
            conn = pymysql.connect(host=host, port=port, user=usr, password=pwd, database=db, charset="utf8mb4"); cur = conn.cursor(pymysql.cursors.DictCursor)
            cur.execute(sql); rows = cur.fetchall(); conn.close()
            return {"msg": f"查询成功，返回 {len(rows)} 条", "status": 200, "result": {"data": rows, "count": len(rows), "source": dsId}}
        # Memgraph (Cypher via bolt)
        if typeName in ("memgraph",):
            from infrastructure.graph.neo4j import get_neo4j_driver
            mgDriver = get_neo4j_driver()
            with mgDriver.session() as sess:
                mgRows = sess.run(sql).data()
            return {"msg": f"Cypher 查询成功，返回 {len(mgRows)} 条", "status": 200, "result": {"data": mgRows, "count": len(mgRows), "source": dsId}}
        # HTTP
        if typeName in ("http", "rest", "api"):
            import urllib.request, base64
            reqUrl = url + ("?" if "?" not in url else "&") + "sql=" + urllib.parse.quote(sql)
            req = urllib.request.Request(reqUrl)
            if usr: req.add_header("Authorization", f"Basic {base64.b64encode(f'{usr}:{pwd}'.encode()).decode()}")
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = json.loads(resp.read().decode())
                data = body if isinstance(body, list) else (body.get("data") or body.get("rows") or [])
            return {"msg": f"查询成功，返回 {len(data)} 条", "status": 200, "result": {"data": data, "count": len(data), "source": dsId}}
        return {"msg": f"不支持的数据源类型: {typeName}", "status": 400, "result": {}}
    except ImportError:
        return {"msg": "pymysql 未安装", "status": 500, "result": {}}
    except Exception as e:
        return {"msg": f"数据源查询失败: {e}", "status": 504, "result": {}}


def _hFilter(nd: dict, inp: dict, cfg: dict, nid: int) -> dict:
    condition = cfg.get("condition") or nd.get("config", {}).get("condition", "")
    data = inp.get("data") or []
    if not isinstance(data, list): data = [data] if data else []

    if not condition:
        return {"msg": f"无过滤条件，{len(data)} 条全量通过", "status": 200, "result": {"filtered_data": data, "total": len(data), "matched": len(data)}}

    from business.ontoL_languages_dsl.simple_expr import evaluate as _dslEval
    matched = []
    for item in data:
        if isinstance(item, dict):
            try:
                if _dslEval(condition, item).val: matched.append(item)
            except: matched.append(item)
        else: matched.append(item)

    return {"msg": f"{len(data)} 条中匹配 {len(matched)} 条", "status": 200, "result": {"filtered_data": matched, "total": len(data), "matched": len(matched), "condition": condition}}


def _hTransform(nd: dict, inp: dict, cfg: dict, nid: int) -> dict:
    mapping = cfg.get("mapping") or nd.get("config", {}).get("mapping") or {}
    data = inp.get("data") or inp.get("filtered_data") or []
    if not isinstance(data, list): data = [data] if data else []
    if not mapping:
        return {"msg": f"无映射，{len(data)} 条原样传递", "status": 200, "result": {"transformed_data": data, "mapped": len(data)}}

    from business.ontoL_languages_dsl.simple_expr import evaluate as _dslEval
    result = []
    for item in data:
        if not isinstance(item, dict): result.append(item); continue
        newItem = {}
        for oldK, newK in mapping.items():
            val = item.get(oldK)
            if isinstance(newK, str) and newK.startswith("$."):
                try: v = _dslEval(newK, item).val; newItem[oldK] = v if v is not None else val
                except: newItem[oldK] = val
            elif isinstance(newK, str): newItem[newK] = val
        result.append(newItem)
    return {"msg": f"字段映射完成，处理 {len(result)} 条", "status": 200, "result": {"transformed_data": result, "mapped": len(result), "mapping": mapping}}


def _hJoin(nd: dict, inp: dict, cfg: dict, nid: int) -> dict:
    allData = []
    for _, v in inp.items():
        if isinstance(v, dict):
            arr = v.get("data") or v.get("filtered_data") or v.get("transformed_data") or []
            if isinstance(arr, list): allData.extend(arr)
    return {"msg": f"合并完成，{len(inp)} 路上游共 {len(allData)} 条", "status": 200, "result": {"merged_data": allData, "source_count": len(inp), "total_records": len(allData)}}


def _hAggregate(nd: dict, inp: dict, cfg: dict, nid: int) -> dict:
    data = inp.get("data") or inp.get("filtered_data") or inp.get("merged_data") or []
    groupBy = cfg.get("group_by", ""); metric = cfg.get("metric", "count"); field = cfg.get("field", "")
    if not data: return {"msg": "无数据可聚合", "status": 200, "result": {"aggregated": []}}

    if groupBy and field and isinstance(data, list) and data and isinstance(data[0], dict):
        groups: dict[str, list] = {}
        for item in data: groups.setdefault(str(item.get(groupBy, "__none__")), []).append(item)
        result = []
        for gk, gitems in groups.items():
            vals = [it.get(field, 0) for it in gitems]
            try: nv = [float(v) for v in vals]
            except: nv = []
            rec = {"group": gk, "count": len(gitems)}
            if metric == "sum" and nv: rec["sum"] = sum(nv)
            elif metric == "avg" and nv: rec["avg"] = round(sum(nv) / len(nv), 2)
            elif metric == "max" and nv: rec["max"] = max(nv)
            elif metric == "min" and nv: rec["min"] = min(nv)
            result.append(rec)
        return {"msg": f"聚合完成，{len(result)} 个分组", "status": 200, "result": {"aggregated": result}}
    # 无分组
    count = len(data); res = {"count": count}
    try:
        # 聚合计算：将指定字段转为 float 后按 metric 聚合
        nv = [float(item.get(field, 0) if isinstance(item, dict) else 0) for item in data]
        if metric == "sum": res["sum"] = sum(nv)
        elif metric == "avg": res["avg"] = round(sum(nv) / len(nv), 2) if nv else 0
        elif metric == "max": res["max"] = max(nv)
        elif metric == "min": res["min"] = min(nv)
    except (ValueError, TypeError) as e:
        return {"msg": f"聚合计算失败: {e}", "status": 400, "result": {"aggregated": [res]}}
    return {"msg": f"聚合完成，{count} 条", "status": 200, "result": {"aggregated": [res]}}


def _hSink(nd: dict, inp: dict, cfg: dict, nid: int) -> dict:
    data = inp.get("data") or inp.get("filtered_data") or inp.get("transformed_data") or []
    if not data: return {"msg": "无数据可写入 Memgraph", "status": 200, "result": {"imported": 0}}

    ontType = cfg.get("ont_type", "M_ENTITY"); mode = cfg.get("mode", "merge")
    fieldMapping = cfg.get("field_mapping", {}); domainModelId = cfg.get("domain_model_id", "")
    created = 0; validationErrors = []
    try:
        from business.tool.dateUtils import DateUtils
        nowTs = DateUtils.timestamp()

        domainCode = ""
        if domainModelId:
            dm = _DS.execute_raw_sync(
                "SELECT code FROM ontol_domain_model WHERE id=? AND delete_flag='0' LIMIT 1",
                domainModelId)
            domainCode = dm[0]["code"] if dm else ""

        codeConfigId = ""
        if domainModelId:
            ccr = _DS.execute_raw_sync(
                "SELECT code_config_id FROM ontol_code_config_relation "
                "WHERE model_id=? AND code_config_relation_type='00' AND delete_flag='0' LIMIT 1",
                domainModelId)
            codeConfigId = ccr[0]["code_config_id"] if ccr else ""

        for row in data:
            if not isinstance(row, dict): continue
            name = row.get("name") or row.get("code") or str(row)
            props = {tgt: row.get(src, "") for src, tgt in fieldMapping.items()} if fieldMapping else {k: v for k, v in row.items() if v}
            props.setdefault("ont_type", ontType); props.setdefault("create_time", nowTs); props.setdefault("update_time", nowTs)
            props.setdefault("ontoL_source_type", "1"); props.setdefault("ontoL_source_desc", domainModelId or "task-flow")

            if domainCode and props:
                from business.domain_model.graph_validate import validate_props
                v = validate_props(ontType, domainCode, props)
                if not v["valid"]:
                    validationErrors.append({"row": name, "errors": v["errors"]})
                    continue

            if codeConfigId and not props.get("code"):
                try:
                    from business.codeConfig import generateOne
                    props["code"] = generateOne(codeConfigId)
                except ValueError:
                    pass
            if codeConfigId and not name:
                name = f"{domainCode}-{props.get('code', '')}"

            cypher = f"MERGE (n:`{ontType}` {{name: $name}}) SET n += $props" if mode == "merge" else f"CREATE (n:`{ontType}`) SET n = $props"
            try:
                from business.reasoning.forward_reason.graph_ops import run_cypher
                run_cypher(cypher, {"name": name, "props": props} if mode == "merge" else {"props": props})
                created += 1
            except Exception:
                pass
        msg = f"写入 Memgraph 成功，{created} 条"
        if validationErrors: msg += f"，{len(validationErrors)} 条校验失败"
        return {"msg": msg, "status": 200, "result": {"imported": created, "total": len(data) if isinstance(data, list) else 1, "ont_type": ontType, "domain_model_id": domainModelId, "validation_errors": validationErrors}}
    except Exception as e:
        return {"msg": f"写入失败: {e}", "status": 500, "result": {"imported": created}}


def _hAgent(nd: dict, inp: dict, cfg: dict, nid: int) -> dict:
    data = inp.get("data") or inp.get("filtered_data") or inp
    if isinstance(data, list): data = json.dumps(data[:20], ensure_ascii=False)
    elif isinstance(data, dict): data = json.dumps(data, ensure_ascii=False)
    data = str(data)[:3000]

    sysPrompt = cfg.get("system_prompt", "你是数据分析助手，请根据提供的数据进行分析。")
    temperature = float(cfg.get("temperature", 0))
    outputField = cfg.get("output_field", "response")
    try:
        from business.llm_manage.llm_service import invoke_llm as _llm
        from langchain.schema import HumanMessage
        import asyncio
        loop = asyncio.new_event_loop()
        result = loop.run_until_complete(_llm([HumanMessage(content=f"数据: {data}")], system_prompt=sysPrompt, temperature=temperature))
        loop.close()
        return {"msg": "LLM 分析完成", "status": 200, "result": {outputField: result, "model": cfg.get("llm_model", "default"), "data_size": len(data)}}
    except Exception as e:
        return {"msg": f"LLM 调用失败: {e}", "status": 504, "result": {}}


def _hTool(nd: dict, inp: dict, cfg: dict, nid: int) -> dict:
    toolName = cfg.get("tool_name", ""); toolArgs = cfg.get("tool_args", {})
    if not toolName: return {"msg": "未配置工具名称", "status": 400, "result": {}}

    # search_knowledge_graph
    if toolName == "search_knowledge_graph":
        try:
            from business.reasoning.forward_reason.graph_ops import search_nodes
            nodes = search_nodes(toolArgs.get("keyword", ""))
            return {"msg": f"搜索完成，找到 {len(nodes) if nodes else 0} 个节点", "status": 200, "result": {"data": nodes, "count": len(nodes) if nodes else 0, "tool": toolName}}
        except Exception as e:
            return {"msg": f"搜索失败: {e}", "status": 500, "result": {}}
    # execute_cypher
    if toolName == "execute_cypher":
        try:
            from business.reasoning.forward_reason.graph_ops import run_cypher
            cypher = toolArgs.get("cypher", "")
            rows = run_cypher(cypher, toolArgs.get("params", {})) if cypher else []
            return {"msg": f"执行完成，返回 {len(rows) if rows else 0} 条", "status": 200, "result": {"data": rows, "count": len(rows) if rows else 0, "tool": toolName}}
        except Exception as e:
            return {"msg": f"执行 Cypher 失败: {e}", "status": 500, "result": {}}
    return {"msg": f"工具 {toolName} 未注册", "status": 404, "result": {"tool": toolName}}


def _hRouter(nd: dict, inp: dict, cfg: dict, nid: int) -> dict:
    conditions = cfg.get("conditions") or []; dsl = cfg.get("condition", "")
    data = inp.get("data") or inp.get("filtered_data") or inp
    if conditions:
        for cond in conditions:
            k = cond.get("key", ""); op = cond.get("op", "="); v = cond.get("value")
            actual = data.get(k) if isinstance(data, dict) else data
            matched = False
            if op == ">" and str(actual) > str(v): matched = True
            elif op == ">=" and str(actual) >= str(v): matched = True
            elif op == "<" and str(actual) < str(v): matched = True
            elif op == "<=" and str(actual) <= str(v): matched = True
            elif op == "=" and str(actual) == str(v): matched = True
            elif op == "contains" and str(v) in str(actual): matched = True
            if matched:
                route = cond.get("route_to", "通过")
                return {"msg": f"路由到「{route}」", "status": 200, "result": {"route_to": route, "matched": cond}}
        return {"msg": "无匹配条件，走默认分支", "status": 200, "result": {"route_to": "default"}}
    if dsl:
        from business.ontoL_languages_dsl.simple_expr import evaluate as _dslEval
        try:
            r = _dslEval(dsl, data if isinstance(data, dict) else {"_": data})
            route = "通过" if r.val else "阻断"
            return {"msg": f"DSL 求值结果：{route}", "status": 200, "result": {"route_to": route, "condition": dsl, "matched": r.val}}
        except: return {"msg": "DSL 执行失败", "status": 500, "result": {"route_to": "default"}}
    return {"msg": "无路由条件，走默认", "status": 200, "result": {"route_to": "default"}}


def _hApprove(nd: dict, inp: dict, cfg: dict, nid: int) -> dict:
    return {"msg": "暂停等待人工审批", "status": 200, "result": {"approved": False, "pending": True, "approve_type": cfg.get("approve_type", ""), "context": inp}}


# ═══════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════

def _fail(taskId: str, flowId: int, msg: str) -> dict:
    now = _ts(); exeId = new_id()
    _EXE.execute_write_sync(
        "INSERT INTO ontol_task_execution (id,task_id,flow_id,trigger_user_id,start_time,status,error_message,created_at,updated_at) VALUES (?,?,?,?,?,2,?,?,?)",
        exeId, taskId, flowId, "", now, msg, now, now)
    return {"id": exeId, "task_id": taskId, "flow_id": flowId, "status": 2, "error_message": msg}


def getExecution(exeId: str) -> dict:
    rows = _EXE.execute_raw_sync("SELECT * FROM ontol_task_execution WHERE id=?", exeId)
    if not rows: return {}
    r = rows[0]
    nxeRows = _NXE.execute_raw_sync(
        "SELECT * FROM ontol_task_node_execution WHERE execution_id=? ORDER BY id", exeId)
    for nr in nxeRows:
        if nr.get("input_data"): nr["input_data"] = _lj(nr["input_data"])
        if nr.get("output_data"): nr["output_data"] = _lj(nr["output_data"])
    r["node_executions"] = nxeRows
    return r


def listExecutions(taskId: str) -> list[dict]:
    return _EXE.execute_raw_sync(
        "SELECT id,task_id,flow_id,status,start_time,end_time,error_message FROM ontol_task_execution WHERE task_id=? ORDER BY created_at DESC LIMIT 20", taskId)
