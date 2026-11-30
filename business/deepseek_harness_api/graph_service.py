"""DeepSeek harness 对外接口 — 图工具服务（搜图 / 展开 / 推理）。

封装 /api_chat Agent 的 4 个图工具为对外接口，供外部 DeepSeek harness 直连调用：
  1. search        — 精准搜图
  2. fuzzy_search  — 模糊搜图
  3. expand        — 下游展开
  4. reason        — 过滤 → 推理（核心，走 filter_engine）

解耦设计：本模块自包含，仅依赖 capabilities/business 层公开入口，
不 import 现有路由内部函数，与 chat_routes / ontology_routes 零耦合。
"""
from __future__ import annotations

import json

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    """搜图请求 — 精准/模糊共用。"""

    keyword: str = Field(..., description="搜索关键词")


class ExpandRequest(BaseModel):
    """下游展开请求。"""

    node_id: int = Field(..., description="起始节点 snowflake_id")


class ReasonRequest(BaseModel):
    """推理请求 — 过滤 → 推理（对应 call_reasoner 工具的入参，去掉 chat_id 依赖）。"""

    nodes_json: str = Field("", description="节点 JSON 数组")
    edges_json: str = Field("", description="边 JSON 数组")
    confidence_threshold: float = Field(0.5, description="置信度阈值 0~1")
    node_name: str = Field("", description="节点 name 过滤子串")
    node_props_json: str = Field("", description="节点属性过滤 JSON，如 {\"ont_type\":\"M_ENTITY\"}")
    edge_type: str = Field("", description="边类型过滤，如 R_TRIGGERS")
    edge_props_json: str = Field("", description="边属性过滤 JSON")
    node_conditions_json: str = Field("", description="节点结构化条件 [{\"field\",\"op\",\"value\"}]")
    edge_conditions_json: str = Field("", description="边结构化条件")
    pick_mode: str = Field("", description="路径优选 03=最小代价 / 04=最大价值")
    init_node_props_json: str = Field("", description="初始节点属性覆盖 JSON，无值不赋")
    copy_version: str = Field("", description="副本空间 id，空则 filter_engine 内部自动生成")


class DeepseekHarnessService:
    """DeepSeek harness 图工具服务 — 封装 4 个图工具。"""

    @staticmethod
    def _parse_tool_result(raw: str) -> dict:
        """解析工具返回：JSON 字符串 → dict；纯文本（如「未找到」）→ {"message": raw}。

        图工具返回格式不一致：找到数据返回 JSON，未找到返回纯文本提示，
        这里统一转成 dict 作为接口响应。
        """
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {"message": raw}

    @staticmethod
    async def search(keyword: str) -> dict:
        """精准搜图 — 复用 search_knowledge_graph 工具。"""
        from capabilities.agents.api_chat_agent import search_knowledge_graph

        # 工具是 async StructuredTool，需用 ainvoke 调用（直接 () 触发 sync invocation 报错）
        return DeepseekHarnessService._parse_tool_result(await search_knowledge_graph.ainvoke({"keyword": keyword}))

    @staticmethod
    async def fuzzy_search(keyword: str) -> dict:
        """模糊搜图 — 复用 fuzzy_search_graph 工具。"""
        from capabilities.agents.api_chat_agent import fuzzy_search_graph

        return DeepseekHarnessService._parse_tool_result(await fuzzy_search_graph.ainvoke({"keyword": keyword}))

    @staticmethod
    async def expand(node_id: int) -> dict:
        """下游展开 — 复用 expand_downstream 工具。"""
        from capabilities.agents.api_chat_agent import expand_downstream

        # expand_downstream 工具内部无错误处理（图库不可用直接抛异常），
        # 接口层补降级：捕获异常返回友好错误，对齐 search/fuzzy_search 行为
        try:
            return DeepseekHarnessService._parse_tool_result(await expand_downstream.ainvoke({"node_id": node_id}))
        except Exception as e:
            return {"ok": False, "error": str(e)}

    @staticmethod
    def _build_conditions(specs_json: str):
        """构建 Lambda 过滤条件列表（与 call_reasoner 工具内部的 _build 逻辑一致）。"""
        if not specs_json:
            return None
        try:
            specs = json.loads(specs_json)
        except json.JSONDecodeError:
            raise ValueError("conditions JSON 解析失败")
        if not specs:
            return None
        fns = []
        # 遍历结构化条件，按 op 生成对应 Lambda 判断
        for s in specs:
            f, o, v = s.get("field", ""), s.get("op", "eq"), str(s.get("value", ""))
            if o == "ne":
                fns.append(lambda p, ff=f, vv=v: str(p.get(ff, "")) != vv)
            elif o == "gt":
                fns.append(lambda p, ff=f, vv=v: float(p.get(ff, 0) or 0) > float(vv))
            elif o == "gte":
                fns.append(lambda p, ff=f, vv=v: float(p.get(ff, 0) or 0) >= float(vv))
            elif o == "lt":
                fns.append(lambda p, ff=f, vv=v: float(p.get(ff, 0) or 0) < float(vv))
            elif o == "lte":
                fns.append(lambda p, ff=f, vv=v: float(p.get(ff, 0) or 0) <= float(vv))
            elif o == "contains":
                fns.append(lambda p, ff=f, vv=v: vv in str(p.get(ff, "")))
            elif o == "in":
                vs = [x.strip() for x in v.split(",")]
                fns.append(lambda p, ff=f, vs=vs: str(p.get(ff, "")) in vs)
            elif o == "exists":
                fns.append(lambda p, ff=f: p.get(ff) is not None)
            elif o == "not_exists":
                fns.append(lambda p, ff=f: p.get(ff) is None)
            else:
                fns.append(lambda p, ff=f, vv=v: str(p.get(ff, "")) == vv)
        return fns

    @staticmethod
    def _parse_json(raw: str, label: str):
        """解析 JSON 字符串：空返回 None，非法抛 ValueError。"""
        if not raw:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            raise ValueError(f"{label} 解析失败")

    async def reason(self, body: ReasonRequest) -> dict:
        """过滤 → 推理（核心）— 直接复用 filter_engine，copy_version 空则其内部自动生成。"""
        from business.reasoning.forward_reason.forward_target_chain_reason.engine_api_chat import filter_engine

        # ── 解析节点/边列表 ──
        try:
            nodes = json.loads(body.nodes_json) if body.nodes_json else []
            edges = json.loads(body.edges_json) if body.edges_json else []
        except json.JSONDecodeError as e:
            return {"ok": False, "error": f"nodes/edges JSON 解析失败: {e}"}
        if not nodes and not edges:
            return {"ok": False, "error": "nodes_json 和 edges_json 不能都为空"}

        # [FIX] snowflake_id 统一转 int：JSON 序列化会把 id 字段转字符串，内部推理 get_node 需要 int
        for n in nodes:
            if isinstance(n.get("snowflake_id"), str):
                n["snowflake_id"] = int(n["snowflake_id"])
        for e in edges:
            for k in ("snowflake_id", "source_snowflake_id", "target_snowflake_id"):
                if isinstance(e.get(k), str):
                    e[k] = int(e[k])

        # ── 解析过滤属性 + 结构化条件 ──
        try:
            node_props = self._parse_json(body.node_props_json, "node_props_json")
            edge_props = self._parse_json(body.edge_props_json, "edge_props_json")
            init_node_props = self._parse_json(body.init_node_props_json, "init_node_props_json")
            node_fns = self._build_conditions(body.node_conditions_json)
            edge_fns = self._build_conditions(body.edge_conditions_json)
        except ValueError as e:
            return {"ok": False, "error": str(e)}

        # ── 调用 filter_engine，流式收集推理事件 ──
        result = {"copy_version": "", "log": [], "nodes": [], "edge_cards": [], "error": None}
        try:
            async for event in filter_engine(
                pathResult={"nodes": nodes, "edges": edges},
                nodeName=body.node_name or None,
                nodeProps=node_props,
                edgeType=body.edge_type or None,
                edgeProps=edge_props,
                nodeFns=node_fns,
                edgeFns=edge_fns,
                pickMode=body.pick_mode,
                confidence_threshold=body.confidence_threshold,
                copy_version=body.copy_version,
                init_node_props=init_node_props,
            ):
                result["log"].append(event.message)
                if event.event == "done":
                    # done 事件的 data 里携带 filter_engine 实际使用的 copy_version
                    result["copy_version"] = event.data.get("copy_version", "") if event.data else body.copy_version
                elif event.event == "edge_card":
                    result["edge_cards"].append(event.data)
                elif event.event == "node_done":
                    result["nodes"].append(event.data)
                elif event.event == "error":
                    result["error"] = event.message
        except Exception as e:
            result["error"] = str(e)

        result["ok"] = result["error"] is None
        return result
