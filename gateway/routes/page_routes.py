"""
页面路由
-------
Jinja2 模板渲染和静态文件服务。（模板文件位于 webAPP/templates/）
"""
import json as _json
import asyncio
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, FileResponse, RedirectResponse
from jinja2 import Environment, FileSystemLoader

from gateway.middleware.auth import get_active_request_identity, request_context

router = APIRouter(tags=["Pages"])

# 测试/开发工具目录
_TESTS_DIR = str(Path(__file__).parent.parent.parent / "tests")

_TPL_DIR = str(Path(__file__).parent.parent.parent / "webAPP" / "templates")
_SCENE_TEST_TPL_DIR = Path(_TPL_DIR) / "pages" / "scene_chat_test_pages"

_env = Environment(loader=FileSystemLoader(_TPL_DIR), autoescape=True)

# url_for 作为全局函数注入 (在模板中用 {{ url_for('static', path='...') }})
def _url_for_wrapper(endpoint: str, **kwargs):
    return f"/{endpoint}?{'&'.join(f'{k}={v}' for k,v in kwargs.items())}"
_env.globals["url_for"] = _url_for_wrapper
# 全产品唯一版本号（来自 config/.env APP_VERSION），模板中 {{ app_version }} 引用
from config.settings import get_settings
_env.globals["app_version"] = get_settings().app_version
# 版本发布日期（config/.env APP_VERSION_DATE），模板中 {{ app_version_date }} 引用（版本号下方展示）
_env.globals["app_version_date"] = get_settings().app_version_date


# ==== 渲染 ====

def _render(template_name: str, context: dict) -> HTMLResponse:
    """渲染 Jinja2 模板。"""
    tpl = _env.get_template(template_name)
    request = context.get("request")
    if request and hasattr(request, "url_for"):
        context["url_for"] = request.url_for
    return HTMLResponse(tpl.render(**context))


# =========================================================================
# 路由
# =========================================================================

@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    ctx = request_context.get()
    return _render("pages/quality_dashboard.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/quality", response_class=HTMLResponse)
async def quality_page(request: Request):
    ctx = request_context.get()
    return _render("pages/quality_dashboard.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/api_chat", response_class=HTMLResponse)
async def chat_page(request: Request):
    ctx = request_context.get()

    model_groups: list[dict] = await _build_model_groups_from_db()

    # 默认选中第一个模型
    default_model = ""
    for g in model_groups:
        if g["models"]:
            default_model = g["models"][0]["id"]
            break

    return _render("pages/chat.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
        "model_groups": model_groups,
        "default_model": default_model,
    })


@router.get("/ontology-cockpit", response_class=HTMLResponse)
async def ontology_cockpit_page(request: Request):
    ctx = request_context.get()
    return _render("pages/ontology_cockpit.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/governance", response_class=HTMLResponse)
async def governance_page(request: Request):
    """本体治理控制台。"""
    ctx = request_context.get()
    return _render("pages/governance.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/digital-twin", response_class=HTMLResponse)
async def digital_twin_page(request: Request):
    """数字孪生生产态势页面。"""
    ctx = request_context.get()
    return _render("pages/digital_twin.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


async def _build_model_groups_from_db() -> list[dict]:
    """从 business/llm_manage/llm_service 获取 LLM 配置分组。"""
    from business.llm_manage.llm_service import list_active_llm_configs
    from infrastructure.db.db_driver import get_driver

    types_rows = get_driver().fetchall_sync(
        "SELECT * FROM ontol_llm_type_config WHERE delete_flag='0' ORDER BY create_time"
    )

    configs = list_active_llm_configs()

    type_map = {t["id"]: {"label": t["name"], "models": []} for t in types_rows}
    for c in configs:
        tid = c.get("llm_type_config_id", "")
        if tid in type_map:
            type_map[tid]["models"].append({
                "id": c["id"],
                "name": c["name"],
                "is_default": c.get("is_default") == "1",
            })

    groups = [v for v in type_map.values() if v["models"]]
    # 所有调用方都取首个模型作为默认选项，因此预设模型所在分类必须排在首位。
    groups.sort(key=lambda group: 0 if any(model["is_default"] for model in group["models"]) else 1)
    return groups


@router.get("/workflow/{name}", response_class=HTMLResponse)
async def workflow_detail(request: Request, name: str):
    ctx = request_context.get()
    return _render("pages/workflow.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
        "workflow": {"name": name, "status": "active", "node_count": 0},
    })


# _build_model_tree_for_view 已迁移至 business.ontology.template_service.build_model_tree
from business.ontology.template_service import build_model_tree as _build_model_tree_for_view


@router.get("/ontology-template", response_class=HTMLResponse)
async def ontology_template_page(request: Request):
    ctx = request_context.get()
    tree = _build_model_tree_for_view(
        table="ontol_model", parent_col="ontol_parent_id",
        desc_col="ontol_model_desc", attr_mapping="00",
        extra_cols="ontol_data_type AS type_code, NULL AS synonym",
    )
    ontology_tree_json = _json.dumps(tree, ensure_ascii=False, default=str)
    return _render("pages/ontology_template.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
        "ontology_tree_json": ontology_tree_json,
    })


# [FEAT] 本体语义页 — 左侧树查 ontol_domain_model，右侧字段 attr_mapping='01'
@router.get("/domain-model", response_class=HTMLResponse)
async def domain_model_page(request: Request):
    ctx = request_context.get()
    tree = _build_model_tree_for_view(
        table="ontol_domain_model", parent_col="domain_parent_id",
        desc_col="domain_description", attr_mapping="01",
        extra_cols="domain_level AS type_code, domain_synonym AS synonym, query_variant, ontol_model_id, db_dynamic_source, domain_parent_relation_type",
        default_expanded=False,
    )
    ontology_tree_json = _json.dumps(tree, ensure_ascii=False, default=str)
    return _render("pages/domain_model.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
        "ontology_tree_json": ontology_tree_json,
    })


@router.get("/semantic-translation", response_class=HTMLResponse)
async def semantic_translation_page(request: Request):
    """语义转换页面 — 左分类树(JS AJAX加载) + 右翻译映射列表。"""
    ctx = request_context.get()
    return _render("pages/semantic_translation.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/ontology", response_class=HTMLResponse)
async def ontology_page(request: Request):
    ctx = request_context.get()
    # 右侧 AI 对话面板的模型下拉框
    model_groups: list[dict] = await _build_model_groups_from_db()
    default_model = ""
    for g in model_groups:
        if g["models"]:
            default_model = g["models"][0]["id"]
            break
    return _render("pages/ontology.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
        "model_groups": model_groups,
        "default_model": default_model,
    })


@router.get("/sandbox", response_class=HTMLResponse)
async def sandbox_page(request: Request):
    ctx = request_context.get()
    return _render("pages/sandbox.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/sandbox-wargame", response_class=HTMLResponse)
async def sandbox_wargame_page(request: Request):
    ctx = request_context.get()
    return _render("pages/sandbox_wargame.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/sandbox-wargame-situation", response_class=HTMLResponse)
async def sandbox_wargame_situation_page(request: Request):
    """态势模式 — 完整复刻 /sandbox-wargame，独立模板和 JS。"""
    ctx = request_context.get()
    from business.prompts.custom import SANDBOX_WARGAME_CHAT_DEFAULT_PROMPT
    model_groups: list[dict] = await _build_model_groups_from_db()
    default_model = ""
    for g in model_groups:
        if g["models"]:
            default_model = g["models"][0]["id"]
            break
    return _render("pages/sandbox_wargame_situation.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
        "model_groups": model_groups,
        "default_model": default_model,
        "sandbox_chat_prompt": SANDBOX_WARGAME_CHAT_DEFAULT_PROMPT,
    })


@router.get("/sandbox-wargame-situation-copy-forward-chain", response_class=HTMLResponse)
async def sandbox_wargame_situation_copy_forward_chain_page(request: Request):
    """态势模式副本页面 — 与 /sandbox-wargame-situation 对应的副本页。"""
    ctx = request_context.get()
    from business.prompts.custom import SANDBOX_WARGAME_CHAT_DEFAULT_PROMPT
    model_groups: list[dict] = await _build_model_groups_from_db()
    default_model = ""
    for g in model_groups:
        if g["models"]:
            default_model = g["models"][0]["id"]
            break
    return _render("pages/sandbox_wargame_situation_copy_forward_chain.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
        "model_groups": model_groups,
        "default_model": default_model,
        "sandbox_chat_prompt": SANDBOX_WARGAME_CHAT_DEFAULT_PROMPT,
    })


@router.get("/sandbox-wargame-copy-forward-chain", response_class=HTMLResponse)
async def sandbox_wargame_copy_forward_chain_page(request: Request):
    """沙盘推演副本页面 — 完全复刻 /sandbox-wargame，共用相同 JS 和 API + 右侧 Tab 面板。"""
    from business.prompts.custom import SANDBOX_WARGAME_CHAT_DEFAULT_PROMPT
    ctx = request_context.get()
    model_groups: list[dict] = await _build_model_groups_from_db()
    default_model = ""
    for g in model_groups:
        if g["models"]:
            default_model = g["models"][0]["id"]
            break
    return _render("pages/sandbox_wargame_copy_forward_chain.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
        "model_groups": model_groups,
        "default_model": default_model,
        "sandbox_chat_prompt": SANDBOX_WARGAME_CHAT_DEFAULT_PROMPT,
    })


@router.get("/view-model", response_class=HTMLResponse)
async def view_model_page(request: Request):
    ctx = request_context.get()
    # 底部「大模型建议」按钮的模型分组（复用 LLM 配置分组构建）
    model_groups: list[dict] = await _build_model_groups_from_db()
    default_model = ""
    for g in model_groups:
        if g["models"]:
            default_model = g["models"][0]["id"]
            break
    return _render("pages/view_model.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
        "model_groups": model_groups,
        "default_model": default_model,
    })


@router.get("/upload", response_class=HTMLResponse)
async def upload_page(request: Request):
    ctx = request_context.get()
    model_groups: list[dict] = await _build_model_groups_from_db()
    default_model = ""
    for g in model_groups:
        if g["models"]:
            default_model = g["models"][0]["id"]
            break
    return _render("pages/upload.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
        "model_groups": model_groups,
        "default_model": default_model,
    })


@router.get("/graph", response_class=HTMLResponse)
async def graph_page(request: Request):
    ctx = request_context.get()
    return _render("pages/graph.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/reasoner-world", response_class=HTMLResponse)
async def reasoner_world_page(request: Request):
    ctx = request_context.get()
    return _render("pages/reasoner_world.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })



@router.get("/dictionary", response_class=HTMLResponse)
async def dictionary_page(request: Request):
    ctx = request_context.get()
    return _render("pages/dictionary.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/reasoning", response_class=HTMLResponse)
async def reasoning_page(request: Request):
    ctx = request_context.get()
    return _render("pages/reasoning_ui.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/dsl-test")
async def dsl_test_page(request: Request):
    """DSL 语言测试页面 — 推理机调试专用。"""
    return _render("pages/dsl_test.html", {"request": request})


@router.get("/test-api", response_class=HTMLResponse)
async def api_test_page(request: Request):
    """API 接口测试页面。"""
    ctx = request_context.get()
    return _render("pages/api_test.html", {"request": request, "ctx": ctx})


@router.get("/data-ingestion", response_class=HTMLResponse)
async def data_ingestion_page(request: Request):
    ctx = request_context.get()
    return _render("pages/data_ingestion.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/datamanage", response_class=HTMLResponse)
async def datamanage_page(request: Request):
    ctx = request_context.get()
    return _render("pages/datamanage.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/mcp-manage", response_class=HTMLResponse)
async def mcp_manage_page(request: Request):
    """MCP 服务注册、发现与工具授权页面。"""
    ctx = request_context.get()
    return _render("pages/mcp_manage.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/code-config", response_class=HTMLResponse)
async def code_config_page(request: Request):
    """编码设置页面 — 编码规则配置管理。"""
    ctx = request_context.get()
    return _render("pages/code_config.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/intelligence", response_class=HTMLResponse)
async def intelligence_page(request: Request):
    ctx = request_context.get()
    return _render("pages/intelligence.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/llm-config", response_class=HTMLResponse)
async def llm_config_page(request: Request):
    ctx = request_context.get()
    return _render("pages/llm_config.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/prompt-manager", response_class=HTMLResponse)
async def prompt_manager_page(request: Request, scene_id: str = Query(default=""), step: str = Query(default="")):
    """场景配置页 — 场景列表 + 创建/修改场景三步向导。

    step:     留空 = 场景列表（默认入口，进来先看已建场景）
              1 选择实体 / 2 配置提示词 / 3 填写场景信息
    scene_id: 当前场景。带 scene_id = 修改已有场景；不带 = 新建场景（第 ① 步「下一步」时才建草稿）。
              带 scene_id 不带 step 时直接进入该场景的第 ② 步。
    """
    ctx = request_context.get()
    clean_scene_id = scene_id.strip()
    # 只接受空串与 1/2/3；非法值一律回到列表，避免 URL 乱传导致空白面板
    normalized_step = step if step in ("", "1", "2", "3") else ""
    # 菜单默认入口使用独立的分类/分配页；三步向导仅在新建或配置单个场景时进入。
    if not normalized_step and not clean_scene_id:
        return _render("pages/scene_type.html", {
            "request": request,
            "trace_id": ctx.get("trace_id", "-"),
            "user_id": ctx.get("user_id", "anonymous"),
        })
    if not normalized_step and clean_scene_id:
        normalized_step = "2"
    return _render("pages/prompt_manager.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
        "scene_id": clean_scene_id,
        "step": normalized_step,
    })


@router.get("/scene-chat-custom", response_class=HTMLResponse)
async def scene_chat_custom_page(request: Request, tree_id: str = Query(default="")):
    """定制化页面壳页；左侧切换场景，右侧加载对应的独立 HTML。"""
    login_redirect = await _scene_login_redirect(request)
    if login_redirect:
        return login_redirect
    return await _render_scene_chat_test_index(request, tree_id)


@router.get("/scene-chat-custom/page", response_class=HTMLResponse)
async def scene_chat_custom_content_page(request: Request, tree_id: str = Query(...)):
    """右侧内容入口：按场景 ID 渲染其唯一、独立维护的定制化 HTML。"""
    scene = await _get_scene_by_id(tree_id)
    if not scene:
        raise HTTPException(status_code=404, detail="场景不存在或已删除")
    template_name = _get_scene_test_template_name(tree_id)
    if not template_name:
        raise HTTPException(status_code=404, detail="该场景尚未创建独立测试页面")
    return await _render_scene_chat_test_page(request, template_name, scene)


async def _scene_login_redirect(request: Request) -> RedirectResponse | None:
    """校验场景页面登录 Cookie；失败时保留原访问地址并跳转登录页。"""
    if await get_active_request_identity(request):
        return None

    target = request.url.path
    if request.url.query:
        target = f"{target}?{request.url.query}"
    return RedirectResponse(url=f"/login?redirect={quote(target, safe='')}", status_code=303)


def _safe_login_redirect(value: str) -> str:
    """只允许登录后跳转到本站的绝对路径，拒绝开放重定向。"""
    if not value:
        return "/"
    decoded = unquote(value)
    if not decoded.startswith("/") or decoded.startswith(("//", "/\\")):
        return "/"
    parsed = urlsplit(decoded)
    if parsed.scheme or parsed.netloc:
        return "/"
    return value


async def _render_scene_chat_test_index(request: Request, scene_id: str = "") -> HTMLResponse:
    """加载模型配置并渲染场景测试选择入口。"""
    return await _render_scene_chat_test_page(request, "pages/scene_chat_test_index.html", None, scene_id)


async def _render_scene_chat_test_page(
    request: Request, template_name: str, scene: dict | None, active_scene_id: str = ""
) -> HTMLResponse:
    """加载模型配置并渲染指定场景的独立测试页面。"""
    ctx = request_context.get()
    model_groups: list[dict] = await _build_model_groups_from_db()

    # 首个有效模型作为页面默认模型
    default_model = ""
    for model_group in model_groups:
        if model_group["models"]:
            default_model = model_group["models"][0]["id"]
            break

    return _render(template_name, {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
        "model_groups": model_groups,
        "default_model": default_model,
        "scene": scene,
        "active_scene_id": active_scene_id,
        "scene_test_page_ids_json": _json.dumps(_get_scene_test_page_ids()),
    })


async def _get_scene_by_id(scene_id: str) -> dict | None:
    """通过活动场景 ID 解析唯一的独立测试页面。"""
    from infrastructure.db.db_driver import get_driver
    rows = await asyncio.to_thread(
        get_driver().fetchall_sync,
        "SELECT id, name, code, scene_desc, enabled FROM ontol_model_scene "
        "WHERE id=? AND delete_flag='0'",
        (scene_id,),
    )
    return rows[0] if rows else None


def _get_scene_test_template_name(scene_id: str) -> str | None:
    """场景 ID 与测试 HTML 同名，页面通过文件隔离而非布局参数切换。"""
    if not scene_id or Path(scene_id).name != scene_id or any(char in scene_id for char in "/\\"):
        return None
    template_path = _SCENE_TEST_TPL_DIR / f"{scene_id}.html"
    if not template_path.is_file():
        return None
    return f"pages/scene_chat_test_pages/{scene_id}.html"


def _get_scene_test_page_ids() -> list[str]:
    """返回已落盘的独立测试页 ID，供入口和页内导航过滤无页面的场景。"""
    if not _SCENE_TEST_TPL_DIR.is_dir():
        return []
    return sorted(template_path.stem for template_path in _SCENE_TEST_TPL_DIR.glob("*.html"))


@router.get("/dynamic-api-manager", response_class=HTMLResponse)
async def dynamic_api_manager_page(request: Request):
    ctx = request_context.get()
    return _render("pages/dynamic_api_manager.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


# 审核记录页面 — 路由注册在 page_routes，业务逻辑在 business/audit/
@router.get("/profile", response_class=HTMLResponse)
async def profile_page(request: Request):
    ctx = request_context.get()
    return _render("pages/profile.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/audit-log", response_class=HTMLResponse)
async def audit_log_page(request: Request):
    ctx = request_context.get()
    return _render("pages/audit_log.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/update-log", response_class=HTMLResponse)
async def update_log_redirect(request: Request):
    """旧路径重定向 → /update-log/model。"""
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/update-log/model", status_code=302)


@router.get("/runtime-logs", response_class=HTMLResponse)
async def runtime_logs_page(request: Request):
    """通用运行日志中心：按场景查看智能体、会话和推理机日志。"""
    ctx = request_context.get()
    return _render("pages/runtime_logs.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/scene-type", response_class=HTMLResponse)
async def scene_type_page(request: Request):
    """场景分类与场景分配页。与场景配置三步向导独立。"""
    ctx = request_context.get()
    return _render("pages/scene_type.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/update-log/model", response_class=HTMLResponse)
async def update_log_model_page(request: Request):
    ctx = request_context.get()
    return _render("pages/update_log_model.html", {"request": request, "trace_id": ctx.get("trace_id", "-"), "user_id": ctx.get("user_id", "anonymous")})


@router.get("/update-log/cope", response_class=HTMLResponse)
async def update_log_cope_page(request: Request):
    ctx = request_context.get()
    return _render("pages/update_log_cope.html", {"request": request, "trace_id": ctx.get("trace_id", "-"), "user_id": ctx.get("user_id", "anonymous")})


@router.get("/update-log/pipeline-canvas", response_class=HTMLResponse)
async def update_log_pipeline_canvas_page(request: Request):
    ctx = request_context.get()
    return _render("pages/update_log_pipeline_canvas.html", {"request": request, "trace_id": ctx.get("trace_id", "-"), "user_id": ctx.get("user_id", "anonymous")})


@router.get("/update-log/pipeline", response_class=HTMLResponse)
async def update_log_pipeline_page(request: Request):
    ctx = request_context.get()
    return _render("pages/update_log_pipeline.html", {"request": request, "trace_id": ctx.get("trace_id", "-"), "user_id": ctx.get("user_id", "anonymous")})


@router.get("/update-log/auto-adjust", response_class=HTMLResponse)
async def update_log_auto_adjust_page(request: Request):
    ctx = request_context.get()
    return _render("pages/update_log_auto_adjust.html", {"request": request, "trace_id": ctx.get("trace_id", "-"), "user_id": ctx.get("user_id", "anonymous")})


# ═══════════════════════════════════════════════════════════════════════════════
# 系统管理页面
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/sys/users", response_class=HTMLResponse)
async def sys_users_page(request: Request):
    ctx = request_context.get()
    return _render("pages/sys_users.html", {
        "request": request, "trace_id": ctx.get("trace_id", "-"), "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/sys/roles", response_class=HTMLResponse)
async def sys_roles_page(request: Request):
    ctx = request_context.get()
    return _render("pages/sys_roles.html", {
        "request": request, "trace_id": ctx.get("trace_id", "-"), "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/sys/permissions", response_class=HTMLResponse)
async def sys_permissions_page(request: Request):
    ctx = request_context.get()
    return _render("pages/sys_permissions.html", {
        "request": request, "trace_id": ctx.get("trace_id", "-"), "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/sys/menus", response_class=HTMLResponse)
async def sys_menus_page(request: Request):
    ctx = request_context.get()
    return _render("pages/sys_menus.html", {
        "request": request, "trace_id": ctx.get("trace_id", "-"), "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/sys/depts", response_class=HTMLResponse)
async def sys_depts_page(request: Request):
    ctx = request_context.get()
    return _render("pages/sys_depts.html", {
        "request": request, "trace_id": ctx.get("trace_id", "-"), "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/sys/role-groups", response_class=HTMLResponse)
async def sys_role_groups_page(request: Request):
    ctx = request_context.get()
    return _render("pages/sys_role_groups.html", {
        "request": request, "trace_id": ctx.get("trace_id", "-"), "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/sys/oper-logs", response_class=HTMLResponse)
async def sys_oper_logs_page(request: Request):
    ctx = request_context.get()
    return _render("pages/sys_oper_logs.html", {
        "request": request, "trace_id": ctx.get("trace_id", "-"), "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/sys/login-logs", response_class=HTMLResponse)
async def sys_login_logs_page(request: Request):
    ctx = request_context.get()
    return _render("pages/sys_login_logs.html", {
        "request": request, "trace_id": ctx.get("trace_id", "-"), "user_id": ctx.get("user_id", "anonymous"),
    })


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, redirect: str = Query(default="")):
    ctx = request_context.get()
    return _render("pages/login.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
        "safe_login_redirect": _safe_login_redirect(redirect),
    })


# [FEAT] 数据管道 — 二维表拖拽排序看板
@router.get("/data-pipeline", response_class=HTMLResponse)
async def task_manager_page(request: Request):
    ctx = request_context.get()
    return _render("pages/task_manager.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


# [FEAT] 项目管理 — ontol_project_management 表 CRUD 管理页
@router.get("/project-manage", response_class=HTMLResponse)
async def project_manage_page(request: Request):
    ctx = request_context.get()
    return _render("pages/project_manage.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
    })


# [FEAT] 任务编排 — ReactFlow 流程设计器
@router.get("/task-flow", response_class=HTMLResponse)
async def task_flow_page(request: Request):
    ctx = request_context.get()
    task_id = request.query_params.get("id", "")
    return _render("pages/task_flow.html", {
        "request": request,
        "trace_id": ctx.get("trace_id", "-"),
        "user_id": ctx.get("user_id", "anonymous"),
        "task_id": task_id,
    })
