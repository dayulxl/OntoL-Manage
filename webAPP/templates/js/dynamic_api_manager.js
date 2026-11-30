// 动态接口页面逻辑 — 接口分类树 + 接口 CRUD（jQuery）
var API_TYPES_URL = '/api/v1/dynamic-api-types';
var APIS_URL = '/api/v1/dynamic-apis';

var typeData = [];
var activeType = null;
var apiCountMap = {};

// 请求封装 — 使用 fetch（base.html 全局拦截器自动注入 token，与 Sys.Util 一致）
async function apiGet(url) { var r = await fetch(url, { cache: 'no-cache' }); if (!r.ok) throw Error(await r.text()); return r.json(); }
async function apiPost(url, d) { var r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(d), cache: 'no-cache' }); if (!r.ok) throw Error(await r.text()); return r.json(); }
async function apiPut(url, d) { var r = await fetch(url, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(d), cache: 'no-cache' }); if (!r.ok) throw Error(await r.text()); return r.json(); }
async function apiDel(url) { var r = await fetch(url, { method: 'DELETE', cache: 'no-cache' }); if (!r.ok) throw Error(await r.text()); return r.json(); }
function esc(s) { return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }

async function init() {
    try { typeData = await apiGet(API_TYPES_URL); } catch (e) { console.error(e); }
    await refreshCounts();
    renderTypeTree();
    // URL 带 tree_id 参数 → 自动选中分类 + 加载接口
    var tid = (new URL(window.location)).searchParams.get('tree_id');
    if (tid && typeData.some(function (t) { return t.id === tid; })) {
        await selectType(tid);
    }
}
init();

async function refreshCounts() {
    apiCountMap = {};
    var all = await apiGet(APIS_URL);
    all.forEach(function (d) {
        var tid = d.dynamic_api_type_id;
        if (tid) { apiCountMap[tid] = (apiCountMap[tid] || 0) + 1; }
    });
}

function renderTypeTree() {
    var root = $('#typeTree');
    if (!typeData.length) { root.html('<div style="text-align:center;color:var(--text-dim);padding:2rem;">暂无分类，点击「＋ 新建」创建</div>'); return; }
    var h = '';
    typeData.forEach(function (t) {
        var isSys = t.is_system === '1';
        var isActive = activeType && activeType.id === t.id;
        var cnt = apiCountMap[t.id] || 0;
        // [FEAT] 树节点右侧悬停显示编辑/删除按钮，系统预设仅显示编辑
        var actions = '<span class="tree-actions">' +
            '<button title="编辑" onclick="event.stopPropagation();showTypeForm(\x27' + t.id + '\x27)">✏</button>' +
            (isSys ? '' : '<button class="del" title="删除" onclick="event.stopPropagation();deleteType(\x27' + t.id + '\x27,\x27' + esc(t.name).replace(/'/g, "\\'") + '\x27,' + cnt + ')">✕</button>') +
            '</span>';
        h += '<div class="api-tree-item' + (isActive ? ' active' : '') + '" onclick="selectType(\x27' + t.id + '\x27)">' +
            '<span class="label">' + esc(t.name) + '</span>' +
            (cnt > 0 ? '<span class="badge count">' + cnt + '</span>' : '') +
            (isSys ? '<span class="badge sys">预设</span>' : '') +
            actions +
            '</div>';
    });
    root.html(h);
}

async function selectType(typeId) {
    activeType = typeData.find(function (t) { return t.id === typeId; });
    renderTypeTree();
    await loadApis(typeId);
    // URL 加主键参数，刷新时自动选中分类
    var u = new URL(window.location);
    u.searchParams.set('tree_id', typeId);
    window.history.replaceState({}, '', u);
}

async function loadApis(typeId) {
    var body = $('#mainBody');
    var hdr = $('#mainHeader');
    try {
        var all = await apiGet(APIS_URL);
        var apis = all.filter(function (d) { return d.dynamic_api_type_id === typeId; });
        var title = activeType ? esc(activeType.name) : typeId;
        hdr.html('<h2>📖 ' + title + ' <span style="font-size:0.72rem;color:var(--text-dim);">(' + apis.length + ' 条)</span></h2>' +
            '<button class="btn btn-accent btn-sm" onclick="showApiForm()">＋ 新建接口</button>');

        if (!apis.length) { body.html('<div class="api-empty">该分类下尚无接口，点击右上角「＋ 新建接口」创建</div>'); return; }

        body.html('<table class="api-table"><thead><tr><th>编码</th><th>名称</th><th>url地址</th><th>请求方式</th><th>状态</th><th style="width:60px;">操作</th></tr></thead><tbody>' +
            apis.map(function (d) {
                return '<tr>' +
                    '<td><code>' + esc(d.code || '—') + '</code></td>' +
                    '<td>' + esc(d.name) + '</td>' +
                    '<td>' + esc(d.dynamic_api_classpath || '—') + '</td>' +
                    '<td>' + (d.request_type === '01' ? 'POST' : (d.request_type === '00' ? 'GET' : esc(d.request_type || '—'))) + '</td>' +
                    '<td>' + (d.status == 1 ? '✅' : '⛔') + '</td>' +
                    '<td><button class="btn btn-sm" onclick="showApiForm(\x27' + d.id + '\x27)">✏</button>' +
                    '<button class="btn btn-sm btn-danger" onclick="deleteApi(\x27' + d.id + '\x27)">✕</button></td></tr>';
            }).join('') + '</tbody></table>');
    } catch (e) { body.html('<div class="api-empty">加载失败: ' + esc(e.message) + '</div>'); }
}

// ── 接口分类 CRUD ──
function showTypeForm(typeId) {
    var isEdit = !!typeId;
    var ex = {};
    if (isEdit) { ex = typeData.find(function (t) { return t.id === typeId; }) || {}; }
    $('#modalBox').html(
        '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:0.4rem;"><h3 style="margin:0;">' + (isEdit ? '编辑接口分类' : '新建接口分类') + '</h3><button class="btn" onclick="closeModal()" title="关闭" style="border:none;background:none;color:var(--text-dim);font-size:1.2rem;padding:0;line-height:1;">✕</button></div>' +
        '<label>分类名称 <span style="color:#ef4444;">*</span></label>' +
        '<input id="type-name" value="' + esc(ex.name || '') + '" placeholder="分类名称" maxlength="200" />' +
        '<label>描述</label>' +
        '<input id="type-desc" value="' + esc(ex.function_description || '') + '" placeholder="分类描述" maxlength="500" />' +
        '<div class="btn-row">' +
        '<button class="btn btn-accent" onclick="' + (isEdit ? 'updateType(\x27' + typeId + '\x27)' : 'addType()') + '">💾 保存</button>' +
        '<button class="btn" onclick="closeModal()">取消</button>' +
        '</div>');
    $('#modalOverlay').css('display', 'flex');
}

async function addType() {
    var n = $('#type-name').val().trim();
    if (!n) { alert('请输入分类名称'); return; }
    try {
        await apiPost(API_TYPES_URL, { id: '', name: n, function_description: $('#type-desc').val().trim() || null, is_system: '0' });
        closeModal();
        typeData = await apiGet(API_TYPES_URL);
        renderTypeTree();
    } catch (e) { alert('创建失败: ' + e.message); }
}

async function updateType(id) {
    var n = $('#type-name').val().trim();
    if (!n) { alert('请输入分类名称'); return; }
    try {
        await apiPut(API_TYPES_URL + '/' + id, { name: n, function_description: $('#type-desc').val().trim() || null });
        closeModal();
        typeData = await apiGet(API_TYPES_URL);
        renderTypeTree();
        if (activeType && activeType.id === id) { activeType = typeData.find(function (t) { return t.id === id; }); await loadApis(id); }
    } catch (e) { alert('更新失败: ' + e.message); }
}

async function deleteType(id, name, childCount) {
    // [FEAT] 级联删除确认：提示该分类及下属所有接口将被删除
    childCount = childCount || 0;
    var msg = '确定删除接口分类 "' + name + '" 吗？';
    if (childCount > 0) {
        msg += '\n\n⚠️ 级联删除警告：该分类下有 ' + childCount + ' 个接口，删除分类后这些接口也会被同步删除。';
    }
    msg += '\n\n此操作不可恢复，确认继续？';
    if (!confirm(msg)) return;
    try {
        await apiDel(API_TYPES_URL + '/' + id + '?soft=true');
        typeData = await apiGet(API_TYPES_URL);
        if (activeType && activeType.id === id) { activeType = null; $('#mainBody').html('<div class="api-empty">← 请选择左侧分类</div>'); }
        await refreshCounts(); renderTypeTree();
    } catch (e) { alert('删除失败: ' + e.message); }
}

// ── 接口 CRUD ──
function showApiForm(apiId) {
    var isEdit = !!apiId;
    (async function () {
        var ex = {};
        if (isEdit) { try { ex = await apiGet(APIS_URL + '/' + apiId); } catch (e) { } }
        var typeOptions = typeData.map(function (t) { return '<option value="' + t.id + '"' + (ex.dynamic_api_type_id === t.id || (!isEdit && activeType && activeType.id === t.id) ? ' selected' : '') + '>' + esc(t.name) + '</option>'; }).join('');
        $('#modalBox').html(
            '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:0.4rem;"><h3 style="margin:0;">' + (isEdit ? '编辑接口' : '新建接口') + '</h3><button class="btn" onclick="closeModal()" title="关闭" style="border:none;background:none;color:var(--text-dim);font-size:1.2rem;padding:0;line-height:1;">✕</button></div>' +
            '<label>接口编码 <span style="color:#ef4444;">*</span></label>' +
            '<input id="api-code" value="' + esc(ex.code || '') + '" placeholder="唯一标识，与图本体接口对应" maxlength="100" />' +
            '<label>接口名称 <span style="color:#ef4444;">*</span></label>' +
            '<input id="api-name" value="' + esc(ex.name || '') + '" placeholder="接口名称" maxlength="100" />' +
            '<label>所属分类</label>' +
            '<select id="api-typeid"><option value="">— 无 —</option>' + typeOptions + '</select>' +
            '<label>url地址</label>' +
            '<input id="api-classpath" value="' + esc(ex.dynamic_api_classpath || '') + '" placeholder="com.example.Func" maxlength="255" />' +
            '<label>请求方式</label>' +
            '<select id="api-request-type">' +
            '<option value="00"' + (ex.request_type === '00' || !ex.request_type ? ' selected' : '') + '>00 - GET</option>' +
            '<option value="01"' + (ex.request_type === '01' ? ' selected' : '') + '>01 - POST</option>' +
            '</select>' +
            '<label>数据格式</label>' +
            '<select id="api-content-type">' +
            '<option value="00"' + (ex.content_type === '00' || !ex.content_type ? ' selected' : '') + '>00 - application/json</option>' +
            '<option value="01"' + (ex.content_type === '01' ? ' selected' : '') + '>01 - application/x-www-form-urlencoded</option>' +
            '<option value="02"' + (ex.content_type === '02' ? ' selected' : '') + '>02 - multipart/form-data</option>' +
            '<option value="03"' + (ex.content_type === '03' ? ' selected' : '') + '>03 - text/plain</option>' +
            '</select>' +
            '<label>超时(ms)</label>' +
            '<input id="api-timeout" type="number" value="' + esc(ex.dynamic_api_timeout_ms || '30000') + '" />' +
            '<label>最大重试</label>' +
            '<input id="api-retry" type="number" value="' + esc(ex.dynamic_api_max_retry || '0') + '" />' +
            '<label>状态</label>' +
            '<select id="api-status">' +
            '<option value="1"' + (ex.status == 1 ? ' selected' : '') + '>✅ 启用</option>' +
            '<option value="0"' + (ex.status == 0 ? ' selected' : '') + '>⛔ 禁用</option>' +
            '</select>' +
            '<label>描述</label>' +
            '<textarea id="api-desc" rows="3" placeholder="接口功能描述...">' + esc(ex.description || '') + '</textarea>' +
            '<div class="btn-row">' +
            '<button class="btn btn-accent" onclick="' + (isEdit ? 'updateApi(\x27' + apiId + '\x27)' : 'addApi()') + '">💾 保存</button>' +
            '<button class="btn" onclick="closeModal()">取消</button>' +
            '</div>');
        $('#modalOverlay').css('display', 'flex');
    })();
}

async function addApi() {
    var code = $('#api-code').val().trim();
    var name = $('#api-name').val().trim();
    if (!code) { alert('请输入接口编码'); return; }
    if (!name) { alert('请输入接口名称'); return; }
    try {
        await apiPost(APIS_URL, {
            id: '', code: code, name: name,
            dynamic_api_type_id: $('#api-typeid').val() || null,
            dynamic_api_classpath: $('#api-classpath').val().trim() || null,
            request_type: $('#api-request-type').val(),
            content_type: $('#api-content-type').val(),
            dynamic_api_timeout_ms: parseInt($('#api-timeout').val()) || 30000,
            dynamic_api_max_retry: parseInt($('#api-retry').val()) || 0,
            status: parseInt($('#api-status').val()),
            description: $('#api-desc').val().trim() || null
        });
        closeModal(); await refreshCounts(); renderTypeTree();
        if (activeType) await loadApis(activeType.id);
    } catch (e) { alert('创建失败: ' + e.message); }
}

async function updateApi(apiId) {
    var code = $('#api-code').val().trim();
    var name = $('#api-name').val().trim();
    if (!code) { alert('请输入接口编码'); return; }
    if (!name) { alert('请输入接口名称'); return; }
    try {
        await apiPut(APIS_URL + '/' + apiId, {
            code: code, name: name,
            dynamic_api_type_id: $('#api-typeid').val() || null,
            dynamic_api_classpath: $('#api-classpath').val().trim() || null,
            request_type: $('#api-request-type').val(),
            content_type: $('#api-content-type').val(),
            dynamic_api_timeout_ms: parseInt($('#api-timeout').val()) || 30000,
            dynamic_api_max_retry: parseInt($('#api-retry').val()) || 0,
            status: parseInt($('#api-status').val()),
            description: $('#api-desc').val().trim() || null
        });
        closeModal(); await refreshCounts(); renderTypeTree();
        if (activeType) await loadApis(activeType.id);
    } catch (e) { alert('更新失败: ' + e.message); }
}

async function deleteApi(apiId) {
    if (!confirm('确定删除该接口？')) return;
    try { await apiDel(APIS_URL + '/' + apiId + '?soft=true'); await refreshCounts(); renderTypeTree(); if (activeType) await loadApis(activeType.id); }
    catch (e) { alert('删除失败: ' + e.message); }
}

function closeModal() { $('#modalOverlay').css('display', 'none'); }
