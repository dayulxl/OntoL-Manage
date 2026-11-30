// ====================================================================
// API / 常量
// ====================================================================
// 本体语义页 — 数据源 ontol_model + ontol_model_attr
var API_BASE = '/api/v1/ontology-models';
var MODEL_STATUS_LABEL = {'0':'启用中','1':'已停用'};
var DATA_TYPE_LABEL = window._ontol.dataTypeLabels;  // 从 base.html 全局常量加载
var REQ_FLAG_LABEL = {'0':'不必填','1':'必填'};
var UNIQ_FLAG_LABEL = {'0':'否','1':'是'};

function escHtml(s) { return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function isPresetAttr(attr) { return String(attr.code || '').startsWith('ontoL_'); }

async function apiGet(url) { var r = await fetch(url); if (!r.ok) throw new Error((await r.json()).detail || r.statusText); return r.json(); }
async function apiPost(url, body) { var r = await fetch(url, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}); if (!r.ok) throw new Error((await r.json()).detail || r.statusText); return r.json(); }
async function apiPut(url, body) { var r = await fetch(url, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}); if (!r.ok) throw new Error((await r.json()).detail || r.statusText); return r.json(); }
async function apiDel(url) { var r = await fetch(url, {method:'DELETE'}); if (!r.ok) throw new Error((await r.json()).detail || r.statusText); return r.json(); }

// ====================================================================
// 全局状态
// ====================================================================
var activeModel = null;
var treeData = [];
var treeView = null; // TreeView 实例

// ====================================================================
// 左侧 — js-treeview 初始化
// ====================================================================

/** 给每个 leaf-content 追加徽标 */
function decorateTreeNodes() {
    var nodes = $('#sidebarTree .tree-leaf-content');
    for (var i = 0; i < nodes.length; i++) {
        var content = nodes.eq(i);
        if (content.find('.leaf-badges').length) continue;
        try {
            var item = JSON.parse(content.attr('data-item'));
            if (!item || !item.id) continue;
            var badges = $('<span>');
            badges.addClass('leaf-badges');
            // [FIX] 树节点徽标直接展示 ontol_data_type 原值，不再通过 MODEL_TYPE_LABEL 映射
            if (item.typeCode) {
                badges.append('<span class="leaf-badge type">' + escHtml(item.typeCode) + '</span>');
            }
            if (item.fieldCount > 0) {
                badges.append('<span class="leaf-badge count">' + item.fieldCount + '字段</span>');
            }
            content.append(badges);
        } catch(e) {}
    }
}

/** 点击任何 tree-leaf-content → 加载模型详情 */
function bindTreeClicks() {
    var nodes = $('#sidebarTree .tree-leaf-content');
    for (var i = 0; i < nodes.length; i++) {
        nodes.eq(i).on('click', function(e) {
            try {
                var item = JSON.parse($(this).attr('data-item'));
                if (item && item.id) {
                    selectTreeNode(this, item.id);
                }
            } catch(ex) {}
        });
    }
}

/** 选中树节点 + 加载详情 */
function selectTreeNode(contentEl, modelId) {
    // 清除旧选中
    var all = $('#sidebarTree .tree-leaf-content');
    for (var i = 0; i < all.length; i++) { all.eq(i).removeClass('selected'); }
    // contentEl 可能是原生 DOM（bindTreeClicks 传 this）或 jQuery 对象，统一 $() 包裹
    $(contentEl).addClass('selected');
    _loadModelDetail(modelId);
    // URL 加主键参数，刷新时自动展开树
    var u = new URL(window.location);
    u.searchParams.set('tree_id', modelId);
    window.history.replaceState({}, '', u);
}

/** 根据 model_id 自动展开树 + 选中节点 + 加载详情（URL 带主键参数刷新时用） */
function expandTreeToNode(modelId) {
    var contentEl = null;
    var all = $('#sidebarTree .tree-leaf-content');
    for (var i = 0; i < all.length; i++) {
        try {
            var item = JSON.parse(all.eq(i).attr('data-item'));
            if (item && item.id === modelId) { contentEl = all.eq(i); break; }
        } catch(_) {}
    }
    if (!contentEl.length) return;
    // 展开所有祖先节点（移除 .tree-child-leaves 的 hidden + 更新 .tree-expando）
    var leaf = contentEl.closest('.tree-leaf');
    var parent = leaf.length ? leaf.parent() : null;
    while (parent && parent.length) {
        if (parent.hasClass('tree-leaf')) {
            var childDiv = parent.children('.tree-child-leaves');
            if (childDiv.length) childDiv.removeClass('hidden');
            var expando = parent.children('.tree-leaf-content').find('.tree-expando');
            if (expando.length) { expando.text('-'); expando.addClass('expanded'); }
        }
        parent = parent.parent();
    }
    selectTreeNode(contentEl, modelId);
}

/** 返回按钮/面包屑用 — 通过模型对象回到模型详情视图 */
function selectModel(modelObj) {
    if (!modelObj || !modelObj.id) return;
    var modelId = modelObj.id;
    // 清除旧选中 + 高亮对应树节点
    var nodes = $('#sidebarTree .tree-leaf-content');
    for (var i = 0; i < nodes.length; i++) {
        nodes.eq(i).removeClass('selected');
        try {
            var item = JSON.parse(nodes.eq(i).attr('data-item'));
            if (item && item.id === modelId) {
                nodes.eq(i).addClass('selected');
            }
        } catch(_) {}
    }
    _loadModelDetail(modelId);
}

/** 点击树节点 → 查本体详情（ontol_model + ontol_model_attr） */
async function _loadModelDetail(modelId) {
    $('#emptyState').css('display', 'none');
    $('#detailContent').css('display', 'block');
    $('#detailContent').html('<div class="ot-loading"><div class="ot-spinner"></div>加载详情...</div>');
    $('#mainPanel').scrollTop(0);

    try {
        var model = await apiGet(API_BASE + '/' + encodeURIComponent(modelId) + '?with_attrs=true');
        activeModel = model;
        renderDetail(model);
    } catch(e) {
        var node = treeData.find(function(n) { return n.id === modelId; });
        if (node) renderDetail(node);
        else $('#detailContent').html('<div class="ot-error">加载失败: ' + escHtml(e.message) + '</div>');
    }
}

/** 搜索过滤 */
var _filterTimeout = null;
function filterTreeNodes(kw) {
    clearTimeout(_filterTimeout);
    _filterTimeout = setTimeout(function() { _doFilter(kw); }, 200);
}
function _doFilter(kw) {
    kw = (kw || '').trim().toLowerCase();
    var leaves = $('#sidebarTree .tree-leaf');
    for (var i = 0; i < leaves.length; i++) {
        var leaf = leaves.eq(i);
        var content = leaf.children('.tree-leaf-content');
        if (!content.length) continue;
        try {
            var item = JSON.parse(content.attr('data-item'));
            var name = (item.name || '').toLowerCase();
            var id = (item.id || '').toLowerCase();
            var match = !kw || name.indexOf(kw) >= 0 || id.indexOf(kw) >= 0;
            // 检查子节点
            var childLeaves = leaf.find('.tree-leaf');
            var childMatch = false;
            for (var j = 0; j < childLeaves.length; j++) {
                var cc = childLeaves.eq(j).children('.tree-leaf-content');
                if (!cc.length) continue;
                try {
                    var ci = JSON.parse(cc.attr('data-item'));
                    var cn = (ci.name || '').toLowerCase();
                    var ciid = (ci.id || '').toLowerCase();
                    if (!kw || cn.indexOf(kw) >= 0 || ciid.indexOf(kw) >= 0) childMatch = true;
                } catch(e) {}
            }
            leaf.css('display', (match || childMatch) ? '' : 'none');
            // 有匹配子节点则展开父节点
            if (childMatch && !match) {
                var childDiv = leaf.children('.tree-child-leaves');
                if (childDiv.length && childDiv.hasClass('hidden')) {
                    childDiv.removeClass('hidden');
                    var expando = content.find('.tree-expando');
                    if (expando.length) { expando.text('-'); expando.addClass('expanded'); }
                }
            }
        } catch(e) {}
    }
}

// ====================================================================
// 右侧 — 模型详情 (保持原样)
// ====================================================================

function resetSelection() {
    activeModel = null;
    $('#detailContent').css('display', 'none');
    $('#emptyState').css('display', 'flex');
    $('#mainPanel').scrollTop(0);
    var all = $('#sidebarTree .tree-leaf-content');
    for (var i = 0; i < all.length; i++) { all.eq(i).removeClass('selected'); }
}

function renderDetail(model) {
    var de = $('#detailContent');
    // [FIX] 展示 ontol_data_type 原值，不再通过 MODEL_TYPE_LABEL 映射为中文
    var typeLabel = model.ontol_data_type || '—';
    var statusLabel = MODEL_STATUS_LABEL[model.ontol_model_status] || model.ontol_model_status;
    var attrs = model.attributes || [];
    var presetAttrs = attrs.filter(isPresetAttr);
    var customAttrs = attrs.filter(function(a) { return !isPresetAttr(a); });

    function attrTable(list, readonly, mId) {
        if (list.length === 0) return '<p style="color:var(--text-dim);font-size:0.82rem;">无</p>';
        var checkboxCol = readonly ? '' : '<th style="width:32px;"><input type="checkbox" onchange="toggleAllAttrs(this,\'' + mId + '\')" title="全选/取消" style="margin:0;accent-color:#7c3aed;" /></th>';
        return '<table class="ot-prop-table"><thead><tr>' + checkboxCol + '<th style="width:130px;">编码</th><th style="width:200px;">名称</th><th style="width:60px;">类型</th><th style="width:55px;">长度</th><th style="width:48px;">必填</th><th style="width:48px;">唯一</th><th>示例值说明</th><th>默认值</th><th style="width:60px;">格式</th><th style="width:60px;">操作</th></tr></thead><tbody>' +
            list.map(function(a) {
                var cb = readonly ? '' : '<td onclick="event.stopPropagation()"><input type="checkbox" class="attr-check-' + mId + '" value="' + a.id + '" style="margin:0;accent-color:#7c3aed;" /></td>';
                return '<tr class="ot-attr-row" onclick="showAttrDetail(\'' + a.id + '\',\'' + mId + '\')" title="点击查看字段详情">' +
                    cb +
                    '<td><code>' + escHtml(a.code) + '</code></td>' +
                    '<td>' + escHtml(a.name) + '</td>' +
                    '<td>' + (DATA_TYPE_LABEL[a.attr_data_type]||a.attr_data_type) + '</td>' +
                    '<td>' + (a.attr_length||'—') + '</td>' +
                    '<td>' + (REQ_FLAG_LABEL[a.attr_required]||a.attr_required) + '</td>' +
                    '<td>' + (UNIQ_FLAG_LABEL[a.attr_is_only]||'—') + '</td>' +
                    '<td style="max-width:160px;overflow:hidden;text-overflow:ellipsis;" title="' + escHtml(a.attr_example_value||'') + '">' + escHtml(a.attr_example_value||'—') + '</td>' +
                    '<td style="max-width:160px;overflow:hidden;text-overflow:ellipsis;" title="' + escHtml(a.attr_default_value||'') + '">' + escHtml(a.attr_default_value||'—') + '</td>' +
                    '<td>' + escHtml(a.attr_format||'0') + '</td>' +
                    '<td onclick="event.stopPropagation()">' + (readonly
                        ? '<span style="font-size:0.65rem;color:var(--text-dim);opacity:0.5;" title="预置字段不可修改">🔒 系统预设</span>'
                        : '<button onclick="editAttr(\'' + a.id + '\')" style="font-size:0.65rem;padding:0.1rem 0.4rem;" title="编辑">✏</button> ' +
                          '<button onclick="moveAttr(\'' + a.id + '\',\'' + escHtml(a.name) + '\',\'' + escHtml(mId) + '\')" style="font-size:0.65rem;padding:0.1rem 0.4rem;border-color:#f59e0b;color:#f59e0b;" title="移动到其他本体">📦</button> ' +
                          '<button onclick="deleteAttr(\'' + a.id + '\',\'' + escHtml(a.name) + '\')" style="font-size:0.65rem;padding:0.1rem 0.4rem;border-color:#ef4444;color:#ef4444;" title="删除">✕</button>') +
                    '</td></tr>';
            }).join('') + '</tbody></table>';
    }

    de.html(
        '<div class="ot-detail-header">' +
            '<div class="breadcrumb"><a href="#" onclick="resetSelection();return false;">本体模型</a> / <span>' + typeLabel + '</span> / <span>' + escHtml(model.name) + '</span></div>' +
            '<div style="display:flex;align-items:center;gap:0.8rem;">' +
                '<h1 style="margin-bottom:0;">' + escHtml(model.name) + '</h1>' +
                '<span class="ot-tag">' + typeLabel + '</span>' +
                '<span class="ot-tag" style="color:' + (model.ontol_model_status==='0'?'#22c55e':'#ef4444') + ';">' + statusLabel + '</span>' +
            '</div>' +
            '<p class="desc">' + escHtml(model.ontol_model_desc || '暂无描述') + '</p>' +
            '<div class="meta-tags">' +
                '<span class="ot-tag">本体编码: ' + escHtml(model.code) + '</span>' +
                (model.ontol_parent_id ? '<span class="ot-tag">父级: ' + escHtml(model.ontol_parent_id) + '</span>' : '<span class="ot-tag" style="color:#f59e0b;">根节点</span>') +
                '<span class="ot-tag">' + attrs.length + ' 个字段</span>' +
                '<span class="ot-tag">创建: ' + (model.create_time||'').substring(0,10) + '</span>' +
                '<span class="ot-tag">更新: ' + (model.update_time||'').substring(0,10) + '</span>' +
            '</div>' +
            '<div class="ot-actions">' +
                '<button class="btn btn-accent" onclick="showCreateAttrForm(\'' + model.id + '\')">＋ 添加字段</button>' +
                '<button class="btn" onclick="showEditModelForm(\'' + model.id + '\')">✏ 编辑本体</button>' +
                '<button class="btn" onclick="showCreateChildForm(\'' + model.id + '\')">＋ 新建子本体</button>' +
                '<button class="btn" style="border-color:#ef4444;color:#ef4444;" onclick="deleteModelConfirm(\'' + model.id + '\',\'' + escHtml(model.name) + '\')">🗑 删除</button>' +
                '<button class="btn btn-accent" onclick="openExcelModal()" title="Excel批量管理字段">📥 Excel</button>' +
            '</div>' +
        '</div>' +
        '<div class="ot-section"><h3><span class="dot"></span> 预置字段 (' + presetAttrs.length + ')</h3>' + attrTable(presetAttrs, true, model.id) + '</div>' +
        '<div class="ot-section"><h3><span class="dot"></span> 自定义字段 (' + customAttrs.length + ')' +
            (customAttrs.length > 0 ? ' <button class="btn" onclick="batchDeleteAttrs(\'' + model.id + '\')" style="font-size:0.7rem;padding:0.15rem 0.5rem;margin-left:0.6rem;border-color:#ef4444;color:#ef4444;" title="删除选中字段">🗑 批量删除</button>' : '') +
        '</h3>' + attrTable(customAttrs, false, model.id) + '</div>');
}

// ====================================================================
// CRUD 操作
// ====================================================================

function showCreateChildForm(parentId, defaultType) {
    var de = $('#detailContent');
    var dt = defaultType || 'M1';
    de.html(
        '<div class="ot-detail-header"><div class="breadcrumb"><a href="#" onclick="selectModel(activeModel);return false;">← 返回</a></div><h1>新建子本体</h1><p class="desc">在 <b>' + escHtml(activeModel?.name||parentId) + '</b> 下创建</p></div>' +
        '<div style="max-width:500px;">' +
            '<label>本体编码 <span style="color:#ef4444;">*</span></label><input id="f-code" placeholder="唯一编码" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>名称 <span style="color:#ef4444;">*</span></label><input id="f-name" placeholder="本体名称" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>类型 <span style="color:#ef4444;">*</span></label><input id="f-type" placeholder="如 M_ENTITY, R_CONTAINS, BS1" value="' + escHtml(dt||'') + '" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>描述</label><input id="f-desc" placeholder="本体描述" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>状态</label><select id="f-status" style="width:100%;margin-bottom:1rem;"><option value="0">启用中</option><option value="1">已停用</option></select>' +
            '<div class="ot-actions"><button class="btn btn-accent" onclick="createChildModel(\'' + parentId + '\')">创建</button><button class="btn" onclick="selectModel(activeModel);return false;">取消</button></div>' +
        '</div>');
}

async function createChildModel(parentId) {
    var code = ($('#f-code')?.val()||'').trim();
    var name = ($('#f-name')?.val()||'').trim();
    if (!code || !name) { alert('请填写本体编码和名称'); return; }
    var data = {
        code: code, name: name,
        ontol_data_type: $('#f-type')?.val(),
        ontol_parent_id: parentId,
        ontol_model_status: $('#f-status')?.val(),
        ontol_model_desc: ($('#f-desc')?.val()||'').trim() || null,
        create_user: 'admin',
    };
    try {
        await apiPost(API_BASE, data);
        await refreshAfterChange();
    } catch(e) { alert('创建失败: ' + e.message); }
}

function showEditModelForm(modelId) {
    var model = treeData.find(function(n) { return n.id === modelId; }) || activeModel;
    if (!model) return;
    $('#detailContent').html(
        '<div class="ot-detail-header"><div class="breadcrumb"><a href="#" onclick="selectModel(activeModel);return false;">← 返回</a></div><h1>编辑本体</h1></div>' +
        '<div style="max-width:500px;">' +
            '<label>编码 <span style="color:#ef4444;">*</span></label><input id="f-code" value="' + escHtml(model.code||'') + '" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>名称</label><input id="f-name" value="' + escHtml(model.name||'') + '" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>类型</label><input id="f-type" value="' + escHtml(model.typeCode||'') + '" placeholder="如 M_ENTITY, R_CONTAINS, BS1" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>描述</label><input id="f-desc" value="' + escHtml(model.desc||'') + '" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>状态</label><select id="f-status" style="width:100%;margin-bottom:1rem;"><option value="0" ' + (model.ontol_model_status==='0'?'selected':'') + '>启用中</option><option value="1" ' + (model.ontol_model_status==='1'?'selected':'') + '>已停用</option></select>' +
            '<div class="ot-actions"><button class="btn btn-accent" onclick="saveEditModel(\'' + modelId + '\')">保存</button><button class="btn" onclick="selectModel(activeModel);return false;">取消</button></div>' +
        '</div>');
}

async function saveEditModel(modelId) {
    var data = {update_user:'admin'};
    var code = ($('#f-code')?.val()||'').trim(); if (code) data.code = code;
    var name = ($('#f-name')?.val()||'').trim(); if (name) data.name = name;
    data.ontol_data_type = $('#f-type')?.val();
    data.ontol_model_desc = ($('#f-desc')?.val()||'').trim() || null;
    data.ontol_model_status = $('#f-status')?.val();
    try { await apiPut(API_BASE + '/' + encodeURIComponent(modelId), data); await refreshAfterChange(); }
    catch(e) { alert('保存失败: ' + e.message); }
}

function deleteModelConfirm(modelId, name) {
    if (!confirm('确定删除本体 "' + name + '" (' + modelId + ') 吗？')) return;
    apiDel(API_BASE + '/' + encodeURIComponent(modelId) + '?soft=true').then(async function() {
        if (activeModel?.id === modelId) resetSelection();
        await refreshAfterChange();
    }).catch(function(e) { alert('删除失败: ' + e.message); });
}

function showCreateAttrForm(modelId) {
    $('#detailContent').html(
        '<div class="ot-detail-header"><div class="breadcrumb"><a href="#" onclick="selectModel(activeModel);return false;">← 返回</a></div><h1>添加字段</h1><p class="desc">为 <b>' + escHtml(activeModel?.name||modelId) + '</b> 添加自定义属性字段</p></div>' +
        '<div style="max-width:500px;">' +
            '<label>字段编码 <span style="color:#ef4444;">*</span></label><input id="a-code" placeholder="唯一编码" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>字段名称 <span style="color:#ef4444;">*</span></label><input id="a-name" placeholder="字段名称" style="width:100%;margin-bottom:0.6rem;" />' +
            '<div style="display:flex;gap:0.5rem;">' +
                '<div style="flex:1;"><label>数据类型</label><select id="a-dtype" style="width:100%;margin-bottom:0.6rem;"><option value="00">00 — 文本</option><option value="01">01 — 整数</option><option value="02">02 — 浮点数</option><option value="03">03 — 日期</option><option value="04">04 — 日期时间</option><option value="05">05 — JSON</option></select></div>' +
                '<div style="flex:1;"><label>长度</label><input id="a-len" placeholder="如 100" style="width:100%;margin-bottom:0.6rem;" /></div>' +
                '<div style="flex:1;"><label>小数位</label><input id="a-digit" placeholder="如 2" style="width:100%;margin-bottom:0.6rem;" /></div>' +
            '</div>' +
            '<div style="display:flex;gap:0.5rem;"><div style="flex:1;"><label>必填</label><select id="a-req" style="width:100%;margin-bottom:0.6rem;"><option value="0">否</option><option value="1">是</option></select></div><div style="flex:1;"><label>唯一</label><select id="a-uniq" style="width:100%;margin-bottom:0.6rem;"><option value="0">否</option><option value="1">是</option></select></div></div>' +
            '<label>示例值说明</label><input id="a-exampleval" placeholder="示例值说明" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>默认值</label><input id="a-defval" placeholder="默认值" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>数据格式</label><input id="a-format" placeholder="如 JSON, XML, CSV" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>字段描述</label><input id="a-desc" placeholder="字段用途" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>检查规则</label><input id="a-check" placeholder="字段检查规则（DSL 表达式）" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>检查返回值</label><input id="a-check-val" placeholder="字段检查返回值" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>检查返回内容</label><input id="a-check-msg" placeholder="字段检查返回内容" style="width:100%;margin-bottom:0.6rem;" />' +
            '<div class="ot-actions"><button class="btn btn-accent" onclick="createAttr(\'' + modelId + '\')">创建</button><button class="btn" onclick="selectModel(activeModel);return false;">取消</button></div>' +
        '</div>');
}

async function createAttr(modelId) {
    var code = ($('#a-code')?.val()||'').trim();
    var name = ($('#a-name')?.val()||'').trim();
    if (!code || !name) { alert('请填写字段编码和名称'); return; }
    if (code.startsWith('ontoL_')) { alert('ontoL_ 前缀保留给系统预设字段'); return; }
    var existingAttrs = activeModel?.attributes || [];
    if (existingAttrs.find(function(a) { return a.name === name; })) { alert('字段名已存在'); return; }
    if (existingAttrs.find(function(a) { return a.code === code; })) { alert('字段编码已存在'); return; }
    try {
        await apiPost(API_BASE + '/' + encodeURIComponent(modelId) + '/attrs', {
            id:'placeholder', ontol_model_id:modelId, name:name, code:code,
            attr_data_type: $('#a-dtype')?.val()||'00',
            attr_length: ($('#a-len')?.val()||'').trim()||null,
            attr_digit: ($('#a-digit')?.val()||'').trim()||null,
            attr_required: $('#a-req')?.val()||'0',
            attr_is_only: $('#a-uniq')?.val()||'0',
            attr_default_value: ($('#a-defval')?.val()||'').trim()||null,
            attr_example_value: ($('#a-exampleval')?.val()||'').trim()||null,
            attr_format: ($('#a-format')?.val()||'').trim()||'0',
            attr_desc: ($('#a-desc')?.val()||'').trim()||null,
            check: ($('#a-check')?.val()||'').trim()||null,
            check_val: ($('#a-check-val')?.val()||'').trim()||null,
            check_msg: ($('#a-check-msg')?.val()||'').trim()||null,
            attr_is_system:'0', create_user:'admin',
        });
        await refreshAfterChange();
    } catch(e) { alert('创建失败: ' + e.message); }
}

async function editAttr(attrId) {
    if (!activeModel) return;
    var attr = (activeModel.attributes || []).find(function(a) { return a.id === attrId; });
    if (!attr) {
        try { var m = await apiGet(API_BASE + '/' + encodeURIComponent(activeModel.id) + '?with_attrs=true'); attr = (m.attributes||[]).find(function(a) { return a.id === attrId; }); } catch(e) { alert('获取失败'); return; }
    }
    if (!attr) { alert('未找到字段'); return; }
    var mId = activeModel.id;
    $('#detailContent').html(
        '<div class="ot-detail-header"><div class="breadcrumb"><a href="#" onclick="selectModel(activeModel);return false;">← 返回模型</a> / <span>编辑字段</span> / <span>' + escHtml(attr.name) + '</span></div><h1>编辑字段</h1><p class="desc">所属: <b>' + escHtml(activeModel.name) + '</b></p></div>' +
        '<div style="max-width:560px;">' +
            '<label>名称</label><input id="ea-name" value="' + escHtml(attr.name||'') + '" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>编码</label><input id="ea-code" value="' + escHtml(attr.code||'') + '" style="width:100%;margin-bottom:0.6rem;" />' +
            '<div style="display:flex;gap:0.5rem;">' +
                '<div style="flex:1;"><label>类型</label><select id="ea-dtype" style="width:100%;margin-bottom:0.6rem;"><option value="00" ' + (attr.attr_data_type==='00'?'selected':'') + '>00 — 文本</option><option value="01" ' + (attr.attr_data_type==='01'?'selected':'') + '>01 — 整数</option><option value="02" ' + (attr.attr_data_type==='02'?'selected':'') + '>02 — 浮点数</option><option value="03" ' + (attr.attr_data_type==='03'?'selected':'') + '>03 — 日期</option><option value="04" ' + (attr.attr_data_type==='04'?'selected':'') + '>04 — 日期时间</option><option value="05" ' + (attr.attr_data_type==='05'?'selected':'') + '>05 — JSON</option></select></div>' +
                '<div style="flex:1;"><label>长度</label><input id="ea-len" value="' + escHtml(attr.attr_length||'') + '" style="width:100%;margin-bottom:0.6rem;" /></div>' +
                '<div style="flex:1;"><label>小数位</label><input id="ea-digit" value="' + escHtml(attr.attr_digit||'') + '" style="width:100%;margin-bottom:0.6rem;" /></div>' +
            '</div>' +
            '<div style="display:flex;gap:0.5rem;"><div style="flex:1;"><label>必填</label><select id="ea-req" style="width:100%;margin-bottom:0.6rem;"><option value="0" ' + (attr.attr_required==='0'?'selected':'') + '>否</option><option value="1" ' + (attr.attr_required==='1'?'selected':'') + '>是</option></select></div><div style="flex:1;"><label>唯一</label><select id="ea-uniq" style="width:100%;margin-bottom:0.6rem;"><option value="0" ' + (attr.attr_is_only==='0'?'selected':'') + '>否</option><option value="1" ' + (attr.attr_is_only==='1'?'selected':'') + '>是</option></select></div></div>' +
            '<label>示例值说明</label><textarea id="ea-exampleval" rows="2" style="width:100%;margin-bottom:0.6rem;">' + escHtml(attr.attr_example_value||'') + '</textarea>' +
            '<label>默认值</label><textarea id="ea-defval" rows="2" style="width:100%;margin-bottom:0.6rem;">' + escHtml(attr.attr_default_value||'') + '</textarea>' +
            '<label>数据格式</label><input id="ea-format" value="' + escHtml(attr.attr_format||'0') + '" placeholder="如 JSON, XML, CSV" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>描述</label><input id="ea-desc" value="' + escHtml(attr.attr_desc||'') + '" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>检查规则</label><input id="ea-check" value="' + escHtml(attr.check||'') + '" placeholder="字段检查规则（DSL 表达式）" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>检查返回值</label><input id="ea-check-val" value="' + escHtml(attr.check_val||'') + '" placeholder="字段检查返回值" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>检查返回内容</label><input id="ea-check-msg" value="' + escHtml(attr.check_msg||'') + '" placeholder="字段检查返回内容" style="width:100%;margin-bottom:0.6rem;" />' +
            '<div class="ot-actions"><button class="btn btn-accent" onclick="saveEditAttr(\'' + attrId + '\')">💾 保存</button><button class="btn" onclick="selectModel(activeModel)">取消</button>' +
                '<button class="btn" style="border-color:#ef4444;color:#ef4444;margin-left:auto;" onclick="deleteAttr(\'' + attrId + '\',\'' + escHtml(attr.name) + '\')">🗑 删除</button></div>' +
        '</div>');
    $('#mainPanel').scrollTop(0);
}

async function saveEditAttr(attrId) {
    var data = {};
    var name = ($('#ea-name')?.val()||'').trim(); if (name) data.name = name;
    var code = ($('#ea-code')?.val()||'').trim(); if (code) data.code = code;
    data.attr_data_type = $('#ea-dtype')?.val();
    data.attr_length = ($('#ea-len')?.val()||'').trim() || null;
    data.attr_digit = ($('#ea-digit')?.val()||'').trim() || null;
    data.attr_required = $('#ea-req')?.val();
    data.attr_is_only = $('#ea-uniq')?.val();
    data.attr_default_value = ($('#ea-defval')?.val()||'').trim() || null;
    data.attr_example_value = ($('#ea-exampleval')?.val()||'').trim() || null;
    data.attr_format = ($('#ea-format')?.val()||'').trim() || '0';
    data.attr_desc = ($('#ea-desc')?.val()||'').trim() || null;
    data.check = ($('#ea-check')?.val()||'').trim() || null;
    data.check_val = ($('#ea-check-val')?.val()||'').trim() || null;
    data.check_msg = ($('#ea-check-msg')?.val()||'').trim() || null;
    try { await apiPut(API_BASE + '/' + encodeURIComponent(activeModel.id) + '/attrs/' + encodeURIComponent(attrId), data); await refreshAfterChange(); }
    catch(e) { alert('保存失败: ' + e.message); }
}

async function deleteAttr(attrId, name) {
    var attrs = activeModel?.attributes || [];
    if (isPresetAttr(attrs.find(function(a) { return a.id === attrId; }) || {})) { alert('系统预设字段不可删除'); return; }
    if (!confirm('确定删除字段 "' + name + '" 吗？')) return;
    try { await apiDel(API_BASE + '/' + encodeURIComponent(activeModel.id) + '/attrs/' + encodeURIComponent(attrId) + '?soft=true'); await refreshAfterChange(); }
    catch(e) { alert('删除失败: ' + e.message); }
}

// [FEAT] 全选/取消复选框
function toggleAllAttrs(masterCb, modelId) {
    var cbs = $('.attr-check-' + modelId);
    for (var i = 0; i < cbs.length; i++) { cbs[i].checked = masterCb.checked; }
}

// [FEAT] 批量删除选中字段
async function batchDeleteAttrs(modelId) {
    var cbs = $('.attr-check-' + modelId + ':checked');
    if (cbs.length === 0) { alert('请先勾选要删除的字段'); return; }
    var ids = [];
    for (var i = 0; i < cbs.length; i++) { ids.push(cbs.eq(i).val()); }
    if (!confirm('确定批量删除 ' + ids.length + ' 个字段吗？\n\n此操作不可恢复。')) return;

    var ok = 0, fail = 0;
    for (var j = 0; j < ids.length; j++) {
        try {
            await apiDel(API_BASE + '/' + encodeURIComponent(modelId) + '/attrs/' + encodeURIComponent(ids[j]) + '?soft=true');
            ok++;
        } catch(e) { fail++; }
    }
    showToast('批量删除完成: 成功 ' + ok + ' 个' + (fail > 0 ? '，失败 ' + fail + ' 个' : ''));
    await refreshAfterChange();
}

async function showAttrDetail(attrId, modelId) {
    var attr = (activeModel?.attributes || []).find(function(a) { return a.id === attrId; });
    var model = activeModel;
    if (!attr) {
        try { var m = await apiGet(API_BASE + '/' + encodeURIComponent(modelId) + '?with_attrs=true'); model = m; attr = (m.attributes||[]).find(function(a) { return a.id === attrId; }); } catch(e) { alert('获取失败'); return; }
    }
    if (!attr) { alert('未找到字段'); return; }
    var dtype = DATA_TYPE_LABEL[attr.attr_data_type] || attr.attr_data_type;
    var dsFlagMap = {'0':'数据字典','1':'主数据模型','2':'系统表单'};
    $('#detailContent').html(
        '<div class="ot-detail-header">' +
            '<div class="breadcrumb"><a href="#" onclick="selectModel(activeModel||{id:\'' + modelId + '\'});return false;">← 返回模型</a> / <span>字段详情</span></div>' +
            '<div style="display:flex;align-items:center;gap:0.8rem;"><h1 style="margin-bottom:0;"><code>' + escHtml(attr.code) + '</code></h1><span class="ot-tag">' + (isPresetAttr(attr)?'🔒 系统预设':'✏️ 自定义') + '</span><span class="ot-tag" style="color:#22c55e;">' + dtype + '</span></div>' +
            '<p class="desc">' + escHtml(attr.name) + ' — ' + escHtml(attr.attr_desc||'暂无描述') + '</p>' +
            '<div class="meta-tags"><span class="ot-tag">所属: ' + escHtml(model?.name||'') + '</span><span class="ot-tag">创建: ' + (attr.create_time||'').substring(0,19) + '</span></div>' +
            '<div class="ot-actions">' + (!isPresetAttr(attr) ? '<button class="btn btn-accent" onclick="editAttr(\'' + attrId + '\')">✏ 编辑</button>' : '') + '<button class="btn" onclick="selectModel(activeModel||{id:\'' + modelId + '\'})">← 返回</button></div>' +
        '</div>' +
        '<div class="ot-section"><h3><span class="dot"></span> 基本信息</h3>' +
            '<table class="ot-prop-table" style="max-width:600px;"><tbody>' +
                '<tr><td style="width:120px;color:var(--text-dim);font-size:0.75rem;">ID</td><td><code>' + escHtml(attr.id) + '</code></td></tr>' +
                '<tr><td style="color:var(--text-dim);">编码</td><td><code>' + escHtml(attr.code) + '</code></td></tr>' +
                '<tr><td style="color:var(--text-dim);">名称</td><td>' + escHtml(attr.name) + '</td></tr>' +
                '<tr><td style="color:var(--text-dim);">类型</td><td>' + dtype + '</td></tr>' +
                '<tr><td style="color:var(--text-dim);">长度</td><td>' + (attr.attr_length||'—') + '</td></tr>' +
                '<tr><td style="color:var(--text-dim);">小数位</td><td>' + (attr.attr_digit||'—') + '</td></tr>' +
                '<tr><td style="color:var(--text-dim);">必填</td><td>' + (REQ_FLAG_LABEL[attr.attr_required]||'0') + '</td></tr>' +
                '<tr><td style="color:var(--text-dim);">唯一</td><td>' + (UNIQ_FLAG_LABEL[attr.attr_is_only]||'—') + '</td></tr>' +
                '<tr><td style="color:var(--text-dim);">示例值说明</td><td><code>' + escHtml(attr.attr_example_value||'—') + '</code></td></tr>' +
                '<tr><td style="color:var(--text-dim);">默认值</td><td><code>' + escHtml(attr.attr_default_value||'—') + '</code></td></tr>' +
                '<tr><td style="color:var(--text-dim);">数据格式</td><td><code>' + escHtml(attr.attr_format||'0') + '</code></td></tr>' +
                '<tr><td style="color:var(--text-dim);">检查规则</td><td><code>' + escHtml(attr.check||'—') + '</code></td></tr>' +
                '<tr><td style="color:var(--text-dim);">检查返回值</td><td><code>' + escHtml(attr.check_val||'—') + '</code></td></tr>' +
                '<tr><td style="color:var(--text-dim);">检查返回内容</td><td>' + escHtml(attr.check_msg||'—') + '</td></tr>' +
            '</tbody></table></div>' +
        '<div class="ot-section"><h3><span class="dot"></span> 关联</h3>' +
            '<table class="ot-prop-table" style="max-width:600px;"><tbody>' +
                '<tr><td style="width:120px;color:var(--text-dim);">关联类型</td><td>' + (dsFlagMap[attr.attr_data_source_flag]||'—') + '</td></tr>' +
                '<tr><td style="color:var(--text-dim);">关联ID</td><td><code>' + escHtml(attr.attr_data_source||'—') + '</code></td></tr>' +
                '<tr><td style="color:var(--text-dim);">级联字段</td><td><code>' + escHtml(attr.attr_cascade_colum||'—') + '</code></td></tr>' +
                '<tr><td style="color:var(--text-dim);">描述</td><td>' + escHtml(attr.attr_desc||'—') + '</td></tr>' +
            '</tbody></table></div>');
    // 值列统一加 title + 点击复制：悬停显示完整值，点击复制到剪贴板
    $('#detailContent .ot-prop-table td:last-child').each(function() { var td = $(this);
        var val = td.text().trim();
        td.title = val;               // 悬停显示完整值
        td.css('cursor', 'copy');     // 光标提示可复制
        td.on('click', function(e) {
            e.stopPropagation();
            // 用隐藏 textarea + execCommand 复制（不依赖 clipboard API 权限，兼容所有环境）
            var ta = $('<textarea>');
            ta.val(val);
            ta.css('position', 'fixed'); ta.css('opacity', '0');
            $('body').append(ta);
            ta.select();
            try { document.execCommand('copy'); } catch(_) {}
            ta.remove();
            showToast('已复制: ' + val);
        });
    });
    $('#mainPanel').scrollTop(0);
}

function moveAttr(attrId, attrName, fromModelId) {
    var targets = treeData.filter(function(n) { return n.id !== fromModelId && n.delete_flag !== '1'; });
    var options = targets.map(function(n) { return '<option value="' + n.id + '">' + escHtml(n.name) + ' (' + escHtml(n.ontol_data_type||'') + ')</option>'; }).join('');
    if (!options) { alert('没有可移入的本体'); return; }
    var overlay = $('<div>'); overlay.attr('class', 'ot-move-overlay open');
    overlay.html('<div class="ot-move-box"><h4>📦 移动字段: "' + escHtml(attrName) + '"</h4><label style="font-size:0.75rem;color:var(--text-dim);">目标本体</label><select id="moveTarget" size="8">' + options + '</select><div class="btn-row"><button class="btn" onclick="this.closest(\'.ot-move-overlay\').remove()">取消</button><button class="btn btn-accent" id="confirmMoveBtn">移动</button></div></div>');
    $('body').append(overlay);
    $('#confirmMoveBtn').on('click', async function() {
        var tid = $('#moveTarget')?.val();
        if (!tid) return;
        try { await apiPut(API_BASE + '/' + encodeURIComponent(fromModelId) + '/attrs/' + encodeURIComponent(attrId), {ontol_model_id:tid}); overlay.remove(); showToast('已移动'); await refreshAfterChange(); }
        catch(e) { alert('移动失败: ' + e.message); }
    });
}

async function moveModel(modelId, modelName) {
    var fullTree; try { fullTree = await apiGet(API_BASE + '/tree'); } catch(e) { fullTree = treeData; }
    var childIds = new Set(); childIds.add(modelId);
    (function collect(pid) { fullTree.filter(function(n) { return n.ontol_parent_id === pid && n.delete_flag !== '1'; }).forEach(function(c) { childIds.add(c.id); collect(c.id); }); })(modelId);
    var selId = '';
    function tHTML(pid, lvl) {
        return fullTree.filter(function(n) { return n.ontol_parent_id === (pid||null) && n.delete_flag !== '1'; }).map(function(n) {
            var blocked = childIds.has(n.id);
            return '<div class="mtree-item lvl' + Math.min(lvl,3) + (blocked?' current':'') + '" data-id="' + n.id + '"' + (blocked?' title="不能移到自身或子孙"':'') + '><span class="micon">' + (blocked?'🚫':'📄') + '</span><span>' + escHtml(n.name) + ' <span style="color:var(--text-dim);font-size:0.7rem;">' + escHtml(n.ontol_data_type||'') + '</span></span></div>' + tHTML(n.id, lvl+1);
        }).join('');
    }
    var overlay = $('<div>'); overlay.attr('class', 'ot-move-overlay open');
    overlay.html('<div class="ot-move-box"><h4>↗ 移动 "' + escHtml(modelName) + '" 到...</h4><div class="ot-move-tree"><div class="mtree-item lvl0" data-id=""><span class="micon">📁</span><span><b>根节点</b></span></div>' + tHTML(null,0) + '</div><div class="btn-row"><button class="btn" onclick="this.closest(\'.ot-move-overlay\').remove()">取消</button><button class="btn btn-accent" id="confirmMoveModelBtn">移动</button></div></div>');
    $('body').append(overlay);
    overlay.find('.mtree-item:not(.current)').each(function() { var el = $(this); el.on('click', function() { selId = el.data('id'); overlay.find('.mtree-item:not(.current)').each(function() { $(this).removeClass('selected'); }); el.addClass('selected'); }); });
    $('#confirmMoveModelBtn').on('click', async function() {
        if (selId === undefined) { alert('请选择目标'); return; }
        var moveData = {ontol_parent_id: selId||null, update_user: 'admin'};
try { await apiPut(API_BASE + '/' + encodeURIComponent(modelId), moveData); overlay.remove(); await refreshAfterChange(); }
        catch(e) { alert('移动失败: ' + e.message); }
    });
}

function showToast(msg) {
    var t = $('<div>');
    t.attr('style', 'position:fixed;top:80px;right:1.5rem;padding:0.6rem 1rem;border-radius:8px;font-size:0.82rem;z-index:999;background:rgba(34,197,94,0.2);border:1px solid rgba(34,197,94,0.4);color:#22c55e;');
    t.text(msg);
    $('body').append(t);
    setTimeout(function() { t.css('opacity', '0'); t.css('transition', 'opacity 0.3s'); }, 2000);
    setTimeout(function() { t.remove(); }, 2500);
}

// ====================================================================
// 根节点创建
// ====================================================================

function showCreateRootForm() {
    $('#emptyState').css('display', 'none');
    $('#detailContent').css('display', 'block');
    $('#detailContent').html(
        '<div class="ot-detail-header"><h1>新建根本体</h1><p class="desc">创建顶级本体模型（无父级）</p></div>' +
        '<div style="max-width:500px;">' +
            '<label>编码 <span style="color:#ef4444;">*</span></label><input id="f-code" placeholder="唯一编码" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>名称 <span style="color:#ef4444;">*</span></label><input id="f-name" placeholder="名称" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>类型 <span style="color:#ef4444;">*</span></label><input id="f-type" placeholder="如 M_ENTITY, R_CONTAINS, BS1" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>描述</label><input id="f-desc" placeholder="描述" style="width:100%;margin-bottom:0.6rem;" />' +
            '<div class="ot-actions"><button class="btn btn-accent" onclick="createRootModel()">创建</button><button class="btn" onclick="resetSelection()">取消</button></div>' +
        '</div>');
    $('#mainPanel').scrollTop(0);
}

async function createRootModel() {
    var code = ($('#f-code')?.val()||'').trim();
    var name = ($('#f-name')?.val()||'').trim();
    if (!code || !name) { alert('请填写编码和名称'); return; }
    var data = {
        code: code, name: name,
        ontol_data_type: $('#f-type')?.val(),
        ontol_parent_id: null,
        ontol_model_desc: ($('#f-desc')?.val()||'').trim() || null,
        create_user: 'admin',
    };
    try {
        await apiPost(API_BASE, data);
        await refreshAfterChange();
    } catch(e) { alert('创建失败: ' + e.message); }
}

// ====================================================================
// 数据刷新
// ====================================================================

async function refreshAfterChange() {
    try {
        var data = await apiGet(API_BASE + '/tree');
        treeData = data;
        updateFooter(data);
        initTreeView(data);
        if (activeModel) {
            try {
                var model = await apiGet(API_BASE + '/' + encodeURIComponent(activeModel.id) + '?with_attrs=true');
                activeModel = model;
                renderDetail(model);
            } catch(_) {}
        }
    } catch(e) { console.error('刷新失败:', e); }
}

function updateFooter(tree) {
    try {
        apiGet(API_BASE + '/stats').then(function(s) {
            $('#graphDot').removeClass('offline');
            $('#graphStatus').text('数据库已连接 · ' + (s.model_count||0) + ' 模型');
            $('#nodeCountSmall').text((s.attr_count||0) + ' 字段');
        }).catch(function() {
            $('#graphStatus').text('数据库已连接 · ' + (tree?.length||0) + ' 节点');
        });
    } catch(_) {}
}

// ====================================================================
// 键盘 & 初始化
// ====================================================================

$(document).on('keydown', function(e) {
    if (document.activeElement?.tagName === 'INPUT' || document.activeElement?.tagName === 'TEXTAREA' || document.activeElement?.tagName === 'SELECT') return;
    if (e.key === 'Escape') resetSelection();
    if (e.key === 'n' && e.ctrlKey) { e.preventDefault(); showCreateRootForm(); }
});

/** 构建左侧树 — 查 ontol_model 本体字段 */
function initTreeView(data) {
    treeView = new TreeView(data || ONTOLOGY_TREE_DATA, 'sidebarTree');
    // 装饰节点(加徽标) + 绑定点击加载详情
    setTimeout(function() {
        decorateTreeNodes();
        bindTreeClicks();
        // URL 带 tree_id 参数 → 自动展开树 + 选中节点 + 加载详情
        var tid = (new URL(window.location)).searchParams.get('tree_id');
        if (tid) { expandTreeToNode(tid); }
    }, 50);
}

$(document).on('DOMContentLoaded', function() {
    // [FIX] 直接用服务端预加载的 ONTOLOGY_TREE_DATA 渲染树
    initTreeView();
    treeData = ONTOLOGY_TREE_DATA;
    updateFooter(ONTOLOGY_TREE_DATA);
});

// ═══════════════════════════════════════════════
// Excel 批量导入/导出
// [FEAT] 下载模板 + 上传Excel批量管理字段(新增/修改/删除)
// [FEAT] 模型Excel批量导入 — 序号→UUID，父级序号→parent_id
// 仅用于 /ontology-template 页面
// ═══════════════════════════════════════════════

// [FEAT] 批量导入模型 — Excel 每行一个模型
async function importModelsFromExcel(input) {
    var f = input.files[0];
    if (!f) return;
    if (!confirm(
        '即将从 Excel 批量导入模型。\\n\\n' +
        'Excel 格式要求:\\n' +
        '  序号 | 名称 | 编码 | 父级序号 | 类型 | 描述\\n\\n' +
        '• 序号为 Excel 内部序号，仅用于标识父级关系\\n' +
        '• 父级序号引用同一 Excel 中另一行的序号\\n' +
        '• 每个模型会自动分配新 ID\\n\\n' +
        '确定继续？'
    )) { input.val() = ''; return; }

    var fd = new FormData();
    fd.append('file', f);
    try {
        var url = API_BASE + '/import-models';
        var r = await fetch(url, {method:'POST', body:fd});
        var data = await r.json();
        if (!r.ok) throw new Error(data.detail || '导入失败');
        showToast('导入完成: 创建 ' + data.created + ' 个模型 (共' + data.total_rows + '行)');
        await refreshAfterChange();
    } catch(e) {
        alert('导入失败:\\n\\n' + e.message);
    }
    input.val() = '';
}

// [FEAT] 下载模型导入Excel模板
function downloadModelImportTemplate() {
    window.open(API_BASE + '/import-template', '_blank');
}

// ================================================================
// Excel 批量导入/导出 字段
// ═══════════════════════════════════════════════
var _excelModelId = null;

function openExcelModal() {
    if (!activeModel) { alert('请先在左侧树中选择一个模型'); return; }
    _excelModelId = activeModel.id;
    $('#excelModelName').text(_excelModelId + ' (' + (activeModel.name || '') + ')');
    $('#excelResult').css('display', 'none');
    $('#excelOverlay').addClass('open');
}

function closeExcelModal() {
    $('#excelOverlay').removeClass('open');
}

function downloadExcelTemplate() {
    var url = API_BASE + '/' + encodeURIComponent(_excelModelId) + '/export-excel';
    window.open(url, '_blank');
}

async function uploadExcelFile(input) {
    var f = input.files[0];
    if (!f) return;
    var resultEl = $('#excelResult');
    resultEl.css('display', 'block');
    resultEl.css('background', 'rgba(0,212,255,0.04)');
    resultEl.css('color', 'var(--text)');
    resultEl.text('正在上传并处理...');
    var fd = new FormData();
    fd.append('file', f);
    try {
        var url = API_BASE + '/' + encodeURIComponent(_excelModelId) + '/import-excel';
        var r = await fetch(url, {method:'POST', body:fd});
        var data = await r.json();
        if (!r.ok) throw new Error(data.detail || '导入失败');
        var ok = data.added>0 || data.updated>0 || data.deleted>0;
        resultEl.css('background', ok ? 'rgba(34,197,94,0.08)' : 'rgba(245,158,11,0.08)');
        resultEl.css('color', ok ? '#22c55e' : '#f59e0b');
        var parts = [];
        if (data.added>0) parts.push('新增 ' + data.added + ' 个');
        if (data.updated>0) parts.push('修改 ' + data.updated + ' 个');
        if (data.deleted>0) parts.push('删除 ' + data.deleted + ' 个');
        if (data.skipped>0) parts.push('跳过 ' + data.skipped + ' 个');
        resultEl.html('✅ 处理完成: ' + parts.join(' · ') + ' (共' + data.total_rows + '行)');
        if (data.errors && data.errors.length > 0) {
            resultEl.append('<div style="margin-top:0.4rem;color:#ef4444;font-size:0.72rem;">' + data.errors.map(function(e){return escHtml(e);}).join('<br>') + '</div>');
        }
        // 刷新
        await refreshAfterChange();
        input.val() = '';
    } catch(e) {
        resultEl.css('display', 'block');
        resultEl.css('background', 'rgba(239,68,68,0.08)');
        resultEl.css('color', '#ef4444');
        resultEl.text('❌ ' + e.message);
    }
}

$('#excelOverlay').on('click', function(e) { if(e.target===this) closeExcelModal(); });
