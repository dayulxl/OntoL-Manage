// ====================================================================
// API / 常量
// ====================================================================
// domain_model 页 — 数据源 ontol_domain_model + ontol_domain_attr
var API_BASE = '/api/v1/domain-models';            // 领域 CRUD
var ONTO_API = '/api/v1/ontology-models';           // 树/stats/导入
var ONTO_TREE_URL = ONTO_API + '/tree?attr_mapping=00&exclude_relations=true';  // 本体模板下拉数据（只节点类型，过滤关系 R_*）
var DATA_TYPE_LABEL = window._ontol.dataTypeLabels;
var REQ_FLAG_LABEL = {'0':'不必填','1':'必填'};
var UNIQ_FLAG_LABEL = {'0':'否','1':'是'};

function escHtml(s) { return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function isPresetField(field) { return String(field.code || '').startsWith('ontoL_'); }

async function refreshSelectedFeatureDetail(featureId) {
    if (selectedTreeItem && selectedTreeItem.id === featureId) {
        await _loadFeatureDetail(featureId, { allowUnselected: true });
    }
    refreshPublishedGraph();
}

/** 在嵌套树里递归查找指定 id 的节点（treeData 是嵌套树，顶层 find 找不到子节点） */
function findTreeNode(nodes, id) {
    for (var i = 0; i < (nodes || []).length; i++) {
        if (nodes[i].id === id) return nodes[i];
        if (nodes[i].children) {
            var found = findTreeNode(nodes[i].children, id);
            if (found) return found;
        }
    }
    return null;
}

/** 业务实体树只由 ontol_domain_model 构成；特征本体不参与实体层级。 */
function buildAssetTree(domainTree, featureItems) {
    return JSON.parse(JSON.stringify(domainTree || []));
}

/** 本体资产所有读请求都绕过浏览器与中间层缓存，始终读取最新配置。 */
async function apiGet(url) {
    var r = await fetch(url, { cache: 'no-store', headers: { 'Cache-Control': 'no-cache' } });
    if (!r.ok) throw new Error((await r.json()).detail || r.statusText);
    return r.json();
}
async function apiPost(url, body) { var r = await fetch(url, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}); if (!r.ok) throw new Error((await r.json()).detail || r.statusText); return r.json(); }
async function apiPut(url, body) { var r = await fetch(url, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}); if (!r.ok) throw new Error((await r.json()).detail || r.statusText); return r.json(); }
async function apiDel(url) { var r = await fetch(url, {method:'DELETE'}); if (!r.ok) throw new Error((await r.json()).detail || r.statusText); return r.json(); }

// ====================================================================
// 全局状态
// ====================================================================
var activeModel = null;
var treeData = [];
var treeView = null; // TreeView 实例
var selectedTreeItem = null; // 左树当前选中的领域模型或实体资产
var DOMAIN_MODEL_TREE_QUERY = 'tree_id';
var DOMAIN_MODEL_VIEW_QUERY = 'view';
var DOMAIN_MODEL_ENTITY_VIEW = 'entity-graph';
var DOMAIN_MODEL_ATTRIBUTE_VIEW = 'attribute-graph';
var detailRequestVersion = 0;
var assetRefreshVersion = 0;
var _ontoModelOptions = ''; // [FEAT] 本体模型下拉选项 — domain_model 页选择本体模板用
var _featureOntoModelOptions = ''; // 特征本体仅可选择非实体本体
var _ontoModels = []; // 结构化本体类型列表 {id,name,code} — 特征本体挂载其他本体时查 name/code 用
var _relationTypeOptions = ''; // [FEAT] R_* 关系类型下拉选项 — 特征本体「关系类型」用
var featureDetailAttrsById = Object.create(null);

// ====================================================================
// 左侧 — js-treeview 初始化
// ====================================================================

/** 给每个 leaf-content 追加徽标 */
function decorateTreeNodes() {
    var nodes = $('#sidebarTree .tree-leaf-content');
    for (var i = 0; i < nodes.length; i++) {
        var content = nodes[i];
        if (content.querySelector('.leaf-badges')) continue;
        try {
            var item = JSON.parse(content.getAttribute('data-item'));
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
            $(content).append(badges);
        } catch(e) {}
    }
}

/** 点击节点名称区域加载详情；展开箭头只负责展开/收起。 */
function bindTreeClicks() {
    var nodes = $('#sidebarTree .tree-leaf-content');
    for (var i = 0; i < nodes.length; i++) {
        $(nodes[i]).on('click', function(e) {
            // TreeView 的展开箭头在节点容器中，不能让该操作继续触发详情页。
            if (e.target && e.target.closest && e.target.closest('.tree-expando')) return;
            try {
                var item = JSON.parse(this.getAttribute('data-item'));
                if (item && item.id) {
                    selectTreeNode(this, item.id, item.asset_kind || 'domain');
                }
            } catch(ex) {}
        });
    }
}

/** 左侧树只作为发布图导航：选中节点后刷新右侧实体关系图。 */
function getTreeIdFromUrl() {
    var value = new URL(window.location.href).searchParams.get(DOMAIN_MODEL_TREE_QUERY);
    return value ? value.trim() : '';
}

function getGraphViewFromUrl() {
    var value = new URL(window.location.href).searchParams.get(DOMAIN_MODEL_VIEW_QUERY);
    return value === DOMAIN_MODEL_ATTRIBUTE_VIEW ? DOMAIN_MODEL_ATTRIBUTE_VIEW : DOMAIN_MODEL_ENTITY_VIEW;
}

/** 将当前资产与图视图写入可分享的页面 URL。 */
function writeDomainModelUrlState(modelId, graphView, historyMode) {
    var url = new URL(window.location.href);
    url.searchParams.delete('id');
    if (modelId) url.searchParams.set(DOMAIN_MODEL_TREE_QUERY, modelId);
    if (graphView) url.searchParams.set(DOMAIN_MODEL_VIEW_QUERY, graphView);
    window.history[historyMode === 'push' ? 'pushState' : 'replaceState']({}, '', url);
}

/** 关系图切换仅更新 view，保留 tree_id 等其余查询条件。 */
function writeDomainModelGraphView(graphView, historyMode) {
    writeDomainModelUrlState(getTreeIdFromUrl(), graphView, historyMode);
}

function selectTreeNode(contentEl, modelId, assetKind, options) {
    options = options || {};
    var graphView = options.graphView || DOMAIN_MODEL_ENTITY_VIEW;
    // 清除旧选中
    var all = $('#sidebarTree .tree-leaf-content');
    for (var i = 0; i < all.length; i++) { $(all[i]).removeClass('selected'); }
    $(contentEl).addClass('selected');
    try { selectedTreeItem = JSON.parse(contentEl.getAttribute('data-item')); } catch (e) { selectedTreeItem = null; }
    updateSelectedAssetEditButton();
    // URL 保存树选中状态；编辑状态不写入 URL。仅用户点树时新增浏览历史。
    if (!options.skipUrlUpdate) writeDomainModelUrlState(modelId, graphView, options.historyMode || 'push');
    // 领域模型需要先加载字段，属性链路切换时才有当前节点可展示。
    if (assetKind !== 'feature_entity') {
        _loadModelDetail(modelId);
    } else {
        _loadFeatureDetail(modelId);
    }
    if (window.DomainModelGraph && typeof window.DomainModelGraph.setView === 'function') {
        window.DomainModelGraph.setView(graphView, { skipUrlUpdate: true });
    }
}

/** 仅由工具栏“编辑”按钮进入编辑窗口，树点击始终只刷新发布图。 */
function editSelectedTreeAsset() {
    var item = selectedTreeItem;
    if (!item || !item.id) {
        var selectedId = getTreeIdFromUrl();
        item = selectedId ? findTreeNode(treeData, selectedId) : null;
    }
    if (!item || !item.id) {
        alert('请先从左侧树选择对象');
        return;
    }
    if (item.asset_kind === 'feature_entity') {
        openFeatureFields(item.id);
        return;
    }
    showEditModelForm(item.id);
}

/**
 * 画布中的特征本体不在左侧实体树中，不能沿用实体节点的树内定位逻辑。
 * 直接在右侧检查器显示其详情，同时保留当前实体关系图的 URL 状态。
 */
function focusFeatureAsset(featureId) {
    if (!featureId) return;
    selectedTreeItem = { id: featureId, asset_kind: 'feature_entity' };
    updateSelectedAssetEditButton();
    if (window.openDomainInspector) window.openDomainInspector();
    _loadFeatureDetail(featureId, { allowUnselected: true });
}

function updateSelectedAssetEditButton() {
    var button = document.getElementById('editSelectedAssetBtn');
    if (!button) return;
    var enabled = !!(selectedTreeItem && selectedTreeItem.id);
    button.disabled = !enabled;
    button.setAttribute('aria-disabled', String(!enabled));
    button.title = enabled ? ('编辑：' + (selectedTreeItem.name || selectedTreeItem.code || '当前对象')) : '请先从左侧树选择对象';
}

/** 根据旧 URL 的 model_id 自动展开祖先；不恢复选中或编辑状态。 */
function expandTreeToNode(modelId, options) {
    var $content = $('#sidebarTree .tree-leaf-content').filter(function() {
        try {
            var item = JSON.parse(this.getAttribute('data-item'));
            return item && item.id === modelId;
        } catch(e) { return false; }
    }).first();
    if (!$content.length) return;
    // 展开所有祖先节点（移除 .tree-child-leaves 的 hidden + 更新 .tree-expando）
    $content.closest('.tree-leaf').parents('.tree-leaf').each(function() {
        $(this).children('.tree-child-leaves').removeClass('hidden');
        var expando = $(this).children('.tree-leaf-content').find('.tree-expando');
        if (expando.length) { expando.text('-').addClass('expanded'); }
    });
    // 按 tree_id 恢复发布图与属性链路数据；不进入编辑窗口。
    var item = JSON.parse($content.attr('data-item'));
    selectTreeNode($content[0], modelId, item.asset_kind || 'domain', options);
}

/** 根据 URL 查询参数恢复页面，避免依赖残留的 DOM 选中状态。 */
function restoreTreeSelectionFromUrl() {
    var modelId = getTreeIdFromUrl();
    if (!modelId) {
        resetSelection();
        return;
    }
    expandTreeToNode(modelId, { skipUrlUpdate: true, graphView: getGraphViewFromUrl() });
}

function clearDomainModelUrlState() {
    var url = new URL(window.location.href);
    url.searchParams.delete(DOMAIN_MODEL_TREE_QUERY);
    url.searchParams.delete(DOMAIN_MODEL_VIEW_QUERY);
    window.history.replaceState({}, '', url);
}

/** 回到模型详情 — 兼容传模型对象或 id，各表单「返回/取消」按钮用 */
function selectModel(modelOrId) {
    var modelId = typeof modelOrId === 'string' ? modelOrId : (modelOrId && modelOrId.id);
    if (!modelId) { resetSelection(); return; }
    _loadModelDetail(modelId);
}

/** 点击树节点 → 查领域详情（ontol_domain_model + ontol_domain_attr） */
async function _loadModelDetail(modelId) {
    var requestVersion = ++detailRequestVersion;
    $('#emptyState').hide();
    $('#detailContent').show();
    $('#detailContent').html('<div class="ot-loading"><div class="ot-spinner"></div>加载详情...</div>');
    $('#mainPanel').scrollTop = 0;

    var fieldsUrl = API_BASE + '/' + encodeURIComponent(modelId) + '/inherited-fields';
    try {
        var fieldsData = await apiGet(fieldsUrl);
        if (requestVersion !== detailRequestVersion || getTreeIdFromUrl() !== modelId) return;
        var node = findTreeNode(treeData, modelId);
        var model = {
            id: fieldsData.model_id,
            name: fieldsData.model_name || (node?.name || ''),
            code: node?.code || '',
            ontol_data_type: node?.typeCode || '',
            ontol_parent_id: node?.parent_id || '',
            domain_parent_id: node?.parent_id || '',
            ontol_model_id: node?.ontol_model_id || '',
            ontol_model_desc: node?.desc || '',
            domain_description: node?.desc || '',
            ontol_model_status: '0',
            attributes: fieldsData.fields.map(function(f) {
                return {
                    id: f.id, code: f.code, name: f.name || f.code,
                    attr_data_type: f.data_type || '00',
                    attr_length: f.length || null,
                    attr_required: f.required || '0',
                    attr_is_only: '0',
                    attr_default_value: f.default || '',
                    attr_format: f.format || '0',
                    attr_desc: f.desc || '',
                    attr_is_system: f.is_system || '0',
                    source_model: f.source_model || '',
                };
            }),
        };
        activeModel = model;
        renderDetail(model);
    } catch(e) {
        if (requestVersion !== detailRequestVersion || getTreeIdFromUrl() !== modelId) return;
        $('#detailContent').html('<div class="ot-error">加载失败: ' + escHtml(e.message) + '</div>');
    }
}

// ====================================================================
// [FEAT] 本体模型下拉 — domain_model 页选择本体模板用
// ====================================================================

/** 加载本体模型列表（ontol_model 表），用于本体模板下拉框 */
async function _loadOntoModelOptions() {
    try {
        var tree = await apiGet(ONTO_TREE_URL);
        var models = [];
        // 递归展平树结构
        function flatten(nodes) {
            for (var i = 0; i < nodes.length; i++) {
                var n = nodes[i];
                models.push(n);
                if (n.children && n.children.length > 0) { flatten(n.children); }
            }
        }
        flatten(tree);
        _ontoModels = models; // 保存结构化数据供特征本体挂载查询
        _ontoModelOptions = models.map(function(m) {
            var displayName = m.name || m.id;
            var typeInfo = m.typeCode ? ' [' + escHtml(m.typeCode) + ']' : '';
            return '<option value="' + escHtml(m.id) + '">' + escHtml(displayName) + typeInfo + '</option>';
        }).join('');
        _featureOntoModelOptions = models.filter(function(m) {
            return m.id !== 'M_ENTITY' && m.typeCode !== 'M_ENTITY';
        }).map(function(m) {
            var displayName = m.name || m.id;
            var typeInfo = m.typeCode ? ' [' + escHtml(m.typeCode) + ']' : '';
            return '<option value="' + escHtml(m.id) + '">' + escHtml(displayName) + typeInfo + '</option>';
        }).join('');
        // 额外查 R_* 关系类型（不过滤），供特征本体「关系类型」下拉框
        var relTree = await apiGet(ONTO_API + '/tree?attr_mapping=00');
        var relModels = [];
        (function flattenRel(nodes) {
            for (var j = 0; j < (nodes || []).length; j++) {
                relModels.push(nodes[j]);
                if (nodes[j].children && nodes[j].children.length > 0) flattenRel(nodes[j].children);
            }
        })(relTree);
        _relationTypeOptions = relModels.filter(function(m) {
            return (m.id || '').indexOf('R_') === 0;
        }).map(function(m) {
            // 关系类型默认选中「包含」(R_CONTAINS)
            var selected = (m.id === 'R_CONTAINS') ? ' selected' : '';
            return '<option value="' + escHtml(m.id) + '"' + selected + '>' + escHtml(m.name || m.id) + '</option>';
        }).join('');
    } catch(e) {
        console.error('加载本体模型列表失败:', e);
        _ontoModelOptions = '';
        _featureOntoModelOptions = '';
    }
}

/** 渲染本体模板下拉框 */
function _renderTypeField(selectedId, onChange) {
    var opts = '<option value="">-- 请选择本体模板 --</option>';
    if (selectedId) {
        opts += _ontoModelOptions.replace(
            'value="' + escHtml(selectedId) + '"',
            'value="' + escHtml(selectedId) + '" selected'
        );
    } else {
        opts += _ontoModelOptions;
    }
    var onch = onChange ? ' onchange="' + onChange + '"' : '';
    return '<select id="f-type"' + onch + ' style="width:100%;margin-bottom:0.6rem;">' + opts + '</select>';
}

/** 领域模型选择本体模板后预览继承字段（名称 + 编码 + 默认值三列，默认值可编辑） */
async function previewDomainFields() {
    var ontoId = $('#f-type').val();
    var $preview = $('#domain-inherit-preview');
    if (!ontoId) { $preview.hide(); return; }
    $preview.show();
    $preview.html('<span style="color:var(--text-dim);font-size:0.7rem;">加载继承字段...</span>');
    try {
        var r = await apiGet(ONTO_API + '/' + encodeURIComponent(ontoId) + '/inherited-fields');
        var fields = r.fields || [];
        if (!fields.length) { $preview.html('<span style="color:var(--text-dim);font-size:0.7rem;">无继承字段</span>'); return; }
        var html = '<div style="font-size:0.7rem;color:var(--accent);margin-bottom:0.2rem;">继承字段预览（' + fields.length + ' 个，创建后自动继承）</div>';
        html += '<div style="max-height:180px;overflow-y:auto;border:1px solid var(--border);border-radius:4px;">';
        html += '<table style="width:100%;border-collapse:collapse;font-size:0.72rem;">';
        html += '<thead><tr style="color:var(--text-dim);border-bottom:1px solid var(--border);"><th style="text-align:left;padding:3px 6px;">名称</th><th style="text-align:left;padding:3px 6px;">编码</th><th style="text-align:left;padding:3px 6px;">默认值</th></tr></thead><tbody>';
        for (var i = 0; i < fields.length; i++) {
            var f = fields[i];
            html += '<tr style="border-bottom:1px solid var(--border);">'
                + '<td style="padding:3px 6px;">' + escHtml(f.name || '') + '</td>'
                + '<td style="padding:3px 6px;"><code>' + escHtml(f.code) + '</code></td>'
                + '<td style="padding:3px 6px;"><span class="domain-inherit-defval" data-code="' + escHtml(f.code) + '" data-value="' + escHtml(f.default || '') + '" style="cursor:pointer;color:var(--accent);" onclick="editInheritDefault(this)" title="点击修改默认值">' + escHtml(f.default || '—') + '</span></td>'
                + '</tr>';
        }
        html += '</tbody></table></div>';
        $preview.html(html);
    } catch(e) { $preview.html('<span style="color:#ef4444;font-size:0.7rem;">加载失败: ' + escHtml(e.message) + '</span>'); }
}

/** 编辑时切换本体模板，提示是否清空预设字段重新继承 */
function confirmSwitchTemplate() {
    if (!confirm('切换本体模板将清空当前预设字段（继承字段），并重新继承新模板字段。是否继续？')) {
        // 取消：恢复原模板 + 清除重继承标志
        if (activeModel && activeModel.ontol_model_id) { $('#f-type').val(activeModel.ontol_model_id); }
        window._resyncPresetFields = false;
        return;
    }
    // 确认：标记需要重新继承字段，保存时后端清空旧预设 + 继承新模板
    window._resyncPresetFields = true;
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
        var leaf = leaves[i];
        var content = leaf.querySelector(':scope > .tree-leaf-content');
        if (!content) continue;
        try {
            var item = JSON.parse(content.getAttribute('data-item'));
            var name = (item.name || '').toLowerCase();
            var id = (item.id || '').toLowerCase();
            var match = !kw || name.indexOf(kw) >= 0 || id.indexOf(kw) >= 0;
            // 检查子节点
            var childLeaves = leaf.querySelectorAll('.tree-leaf');
            var childMatch = false;
            for (var j = 0; j < childLeaves.length; j++) {
                var cc = childLeaves[j].querySelector(':scope > .tree-leaf-content');
                if (!cc) continue;
                try {
                    var ci = JSON.parse(cc.getAttribute('data-item'));
                    var cn = (ci.name || '').toLowerCase();
                    var ciid = (ci.id || '').toLowerCase();
                    if (!kw || cn.indexOf(kw) >= 0 || ciid.indexOf(kw) >= 0) childMatch = true;
                } catch(e) {}
            }
            leaf.style.display = (match || childMatch) ? '' : 'none';
            // 有匹配子节点则展开父节点
            if (childMatch && !match) {
                var childDiv = leaf.querySelector(':scope > .tree-child-leaves');
                if (childDiv && childDiv.hasClass('hidden')) {
                    childDiv.removeClass('hidden');
                    var expando = content.querySelector('.tree-expando');
                    if (expando) { $(expando).text('-'); $(expando).addClass('expanded'); }
                }
            }
        } catch(e) {}
    }
}

// ====================================================================
// 右侧 — 模型详情 (保持原样)
// ====================================================================

function resetSelection(options) {
    options = options || {};
    detailRequestVersion += 1;
    activeModel = null;
    selectedTreeItem = null;
    updateSelectedAssetEditButton();
    $('#detailContent').hide();
    $('#emptyState').show();
    $('#mainPanel').scrollTop = 0;
    if (window.DomainModelGraph) window.DomainModelGraph.update(null);
    if (window.closeDomainInspector) window.closeDomainInspector();
    var all = $('#sidebarTree .tree-leaf-content');
    for (var i = 0; i < all.length; i++) { $(all[i]).removeClass('selected'); }
    if (!options.preserveUrl) clearDomainModelUrlState();
}

function renderDetail(model) {
    var de = $('#detailContent');
    // [FIX] 展示 ontol_data_type 原值，不再通过 MODEL_TYPE_LABEL 映射为中文
    var typeLabel = model.ontol_data_type || '—';
    var statusLabel = model.ontol_model_status === '0' ? '启用中' : '已停用';
    var attrs = model.attributes || [];
    var presetAttrs = attrs.filter(isPresetField);
    var customAttrs = attrs.filter(function(a) { return !isPresetField(a); });
    function attrTable(list, readonly, mId) {
        if (list.length === 0) return '<p style="color:var(--text-dim);font-size:0.82rem;">无</p>';
        var selectAll = readonly ? '' : '<label class="ot-attr-select-all"><input type="checkbox" onchange="toggleAllAttrs(this,\'' + mId + '\')" title="全选/取消" style="margin:0;accent-color:#7c3aed;" />字段全选</label>';
        return '<div class="ot-attr-list">' + selectAll + list.map(function(a) {
            var isInheritedPreset = readonly && a.source_model && a.source_model !== mId;
            var type = DATA_TYPE_LABEL[a.attr_data_type] || a.attr_data_type || '—';
            var select = readonly ? '' : '<input type="checkbox" class="attr-check-' + mId + '" value="' + a.id + '" aria-label="选择字段 ' + escHtml(a.name) + '" onclick="event.stopPropagation()" style="margin:0;accent-color:#7c3aed;" />';
            var defaultValue = escHtml(a.attr_default_value || '—');
            var defaultCell = readonly
                ? '<div class="ot-attr-default" data-editable="true" data-preset-attr-id="' + escHtml(a.id) + '" data-preset-attr-code="' + escHtml(a.code) + '" title="点击修改默认值"><span>默认值</span><code>' + defaultValue + '</code></div>'
                : '<div class="ot-attr-default" title="' + escHtml(a.attr_default_value || '') + '"><span>默认值</span><code>' + defaultValue + '</code></div>';
            var actions = readonly
                ? ''
                : '<div class="ot-attr-card-actions" onclick="event.stopPropagation()">' +
                    '<button onclick="editAttr(\'' + a.id + '\')" title="编辑">✏</button>' +
                    '<button type="button" data-move-attr-id="' + escHtml(a.id) + '" data-attr-name="' + escHtml(a.name) + '" data-model-id="' + escHtml(mId) + '" style="border-color:#f59e0b;color:#f59e0b;" title="移动到其他本体">📦</button>' +
                    '<button type="button" data-delete-attr-id="' + escHtml(a.id) + '" data-attr-name="' + escHtml(a.name) + '" style="border-color:#ef4444;color:#ef4444;" title="删除">✕</button>' +
                    '</div>';
            var cardAction = isInheritedPreset ? '' : ' onclick="showAttrDetail(\'' + a.id + '\',\'' + mId + '\')" title="点击查看字段详情"';
            return '<article class="ot-attr-card"' + cardAction + '>' +
                '<div class="ot-attr-card-head">' + select + '<code title="' + escHtml(a.code) + '">' + escHtml(a.code) + '</code><span class="ot-attr-card-name" title="' + escHtml(a.name) + '">' + escHtml(a.name) + '</span><span class="ot-attr-card-kind">' + (readonly ? '系统预设' : '自定义') + '</span></div>' +
                '<div class="ot-attr-card-meta">' +
                    '<div><span>类型</span><strong>' + escHtml(type) + '</strong></div>' +
                    '<div><span>长度</span><strong>' + escHtml(a.attr_length || '—') + '</strong></div>' +
                    '<div><span>必填</span><strong>' + escHtml(REQ_FLAG_LABEL[a.attr_required] || a.attr_required || '—') + '</strong></div>' +
                    '<div><span>唯一</span><strong>' + escHtml(UNIQ_FLAG_LABEL[a.attr_is_only] || '—') + '</strong></div>' +
                    defaultCell +
                    '<div><span>格式</span><code>' + escHtml(a.attr_format || '0') + '</code></div>' +
                '</div>' + actions +
                '</article>';
        }).join('') + '</div>';
    }

    de.html('<div class="ot-detail-header">' +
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
                '<button class="btn" onclick="showCreateChildForm(\'' + model.id + '\')">＋ 新建子本体</button>' +
                '<button class="btn" type="button" data-delete-model-id="' + escHtml(model.id) + '" data-model-name="' + escHtml(model.name) + '" style="border-color:#ef4444;color:#ef4444;">🗑 删除</button>' +
                '<button class="btn btn-accent" onclick="openExcelModal()" title="Excel批量管理字段">📥 Excel</button>' +
            '</div>' +
        '</div>' +
        '<div class="ot-section"><details class="ot-system-fields"><summary>系统字段 (' + presetAttrs.length + ')</summary>' +
            '<div class="ot-preset-table">' + attrTable(presetAttrs, true, model.id) + '</div></details></div>' +
        '<div class="ot-section"><h3><span class="dot"></span> 自定义字段 (' + customAttrs.length + ')' +
            (customAttrs.length > 0 ? ' <button class="btn" onclick="batchDeleteAttrs(\'' + model.id + '\',this)" style="font-size:0.7rem;padding:0.15rem 0.5rem;margin-left:0.6rem;border-color:#ef4444;color:#ef4444;" title="删除选中字段">🗑 批量删除</button>' : '') +
        '</h3>' + attrTable(customAttrs, false, model.id) + '</div>' +
        '<div class="ot-section" id="featureOntoSection">' +
            '<h3><span class="dot"></span> 特征本体 <button class="btn btn-accent" onclick="showCreateFeatureForm(\'' + model.id + '\')" style="font-size:0.7rem;padding:0.15rem 0.5rem;margin-left:0.6rem;">＋ 新建</button></h3>' +
            '<div id="featureOntoList" style="color:var(--text-dim);font-size:0.82rem;overflow-x:auto;">加载中...</div>' +
        '</div>');
    // 异步加载该领域关联的特征本体（ontol_feature_model + ontol_feature_attr）
    loadFeatureOntos(model.id);
    if (window.DomainModelGraph) window.DomainModelGraph.update(model);
}

// ====================================================================
// 特征本体 — 操作 ontol_feature_model + ontol_feature_attr 表
// ====================================================================

// 特征本体 API 基路径（后端 /feature-models 端点）
var FEATURE_API = '/api/v1/feature-models';

/** 左侧或画布选择特征本体后展示详情。 */
async function _loadFeatureDetail(featureId, options) {
    options = options || {};
    var requestVersion = ++detailRequestVersion;
    $('#emptyState').hide();
    $('#detailContent').show();
    $('#detailContent').html('<div class="ot-loading"><div class="ot-spinner"></div>加载实体详情...</div>');
    $('#mainPanel').scrollTop = 0;
    try {
        var results = await Promise.all([
            apiGet(FEATURE_API + '/' + encodeURIComponent(featureId)),
            apiGet(FEATURE_API + '/' + encodeURIComponent(featureId) + '/nodes'),
        ]);
        if (requestVersion !== detailRequestVersion || (!options.allowUnselected && getTreeIdFromUrl() !== featureId)) return;
        activeModel = null;
        renderFeatureDetail(results[0], results[1] || []);
    } catch (e) {
        if (requestVersion !== detailRequestVersion || (!options.allowUnselected && getTreeIdFromUrl() !== featureId)) return;
        $('#detailContent').html('<div class="ot-error">加载实体详情失败: ' + escHtml(e.message) + '</div>');
    }
}

function renderFeatureDetail(feature, attrs) {
    featureDetailAttrsById = Object.create(null);
    attrs.forEach(function(attr) { featureDetailAttrsById[attr.id] = attr; });
    var systemAttrs = attrs.filter(isPresetField);
    var customAttrs = attrs.filter(function(attr) { return !isPresetField(attr); });
    var typeOptions = ['00', '01', '02', '03', '04', '05'].map(function(code) {
        return '<option value="' + code + '">' + escHtml(DATA_TYPE_LABEL[code] || code) + '</option>';
    }).join('');
    function fieldsHtml(fields) {
        return fields.length
        ? '<div class="ot-attr-list">' + fields.map(function(attr) {
            var type = DATA_TYPE_LABEL[attr.attr_data_type] || attr.attr_data_type || '—';
            return '<article class="ot-attr-card">' +
                '<div class="ot-attr-card-head"><code>' + escHtml(attr.code) + '</code><span class="ot-attr-card-name">' + escHtml(attr.name || attr.code) + '</span><span class="ot-attr-card-kind">' + (isPresetField(attr) ? '系统预设' : '自定义') + '</span></div>' +
                '<div class="ot-attr-card-meta"><div><span>类型</span><strong>' + escHtml(type) + '</strong></div><div><span>长度</span><strong>' + escHtml(attr.attr_length || '不限') + '</strong></div><div><span>小数位</span><strong>' + escHtml(attr.attr_digit || '—') + '</strong></div><div><span>格式</span><code>' + escHtml(attr.attr_format && attr.attr_format !== '0' ? attr.attr_format : '—') + '</code></div><div><span>必填</span><strong>' + escHtml(REQ_FLAG_LABEL[attr.attr_required] || attr.attr_required || '—') + '</strong></div><div><span>唯一</span><strong>' + escHtml(UNIQ_FLAG_LABEL[attr.attr_is_only] || '否') + '</strong></div><div class="ot-attr-default"><span>默认值</span><code>' + escHtml(attr.attr_default_value || '—') + '</code></div>' +
                    (attr.check ? '<div class="ot-attr-default"><span>检查规则</span><code>' + escHtml(attr.check) + '</code></div>' : '') +
                    (attr.attr_desc ? '<div class="ot-attr-default"><span>说明</span><strong>' + escHtml(attr.attr_desc) + '</strong></div>' : '') + '</div>' +
                (isPresetField(attr) ? '' : '<div class="ot-attr-card-actions"><button type="button" data-feature-edit-field="' + escHtml(attr.id) + '" aria-label="编辑字段 ' + escHtml(attr.name || attr.code) + '" title="编辑字段">✏</button><button type="button" data-feature-delete-field="' + escHtml(attr.id) + '" aria-label="删除字段 ' + escHtml(attr.name || attr.code) + '" title="删除字段">✕</button></div>') +
            '</article>';
        }).join('') + '</div>'
        : '<p style="color:var(--text-dim);font-size:0.82rem;">暂无字段</p>';
    }
    var parentId = feature.feature_parent_id || feature.ontol_domain_model_id || '—';
    $('#detailContent').html('<div class="ot-detail-header">' +
        '<div class="breadcrumb"><a href="#" onclick="resetSelection();return false;">本体资产</a> / <span>实体</span> / <span>' + escHtml(feature.name || feature.id) + '</span></div>' +
        '<div style="display:flex;align-items:center;gap:0.8rem;flex-wrap:wrap;"><h1 style="margin-bottom:0;">' + escHtml(feature.name || feature.id) + '</h1><span class="ot-tag">' + escHtml(feature.ontol_model_id || 'M_ENTITY') + '</span><button class="btn btn-accent" type="button" data-feature-edit-id="' + escHtml(feature.id) + '" aria-label="编辑特征本体 ' + escHtml(feature.name || feature.id) + '">编辑</button><button class="btn btn-accent" type="button" data-feature-create-parent-id="' + escHtml(feature.id) + '" data-feature-domain-id="' + escHtml(feature.ontol_domain_model_id) + '">＋ 添加下游本体</button><button class="btn" type="button" data-delete-feature-id="' + escHtml(feature.id) + '" data-delete-feature-name="' + escHtml(feature.name || feature.id) + '" style="border-color:#ef4444;color:#ef4444;" aria-label="删除特征本体 ' + escHtml(feature.name || feature.id) + '" title="删除本体及全部下游本体和字段">删除</button></div>' +
        '<p class="desc">' + escHtml(feature.feature_description || '暂无描述') + '</p>' +
        '<div class="meta-tags"><span class="ot-tag">本体编码: ' + escHtml(feature.code || '—') + '</span><span class="ot-tag">关系: ' + escHtml(feature.relation_type || '—') + '</span><span class="ot-tag">上级资产: ' + escHtml(parentId) + '</span><span class="ot-tag">' + attrs.length + ' 个字段</span></div>' +
    '</div><div class="ot-section"><details class="ot-system-fields"><summary>系统字段 (' + systemAttrs.length + ')</summary>' + fieldsHtml(systemAttrs) + '</details></div>' +
        '<div class="ot-section"><h3><span class="dot"></span> 自定义字段 (' + customAttrs.length + ') <button class="btn btn-accent" type="button" data-feature-add-field="' + escHtml(feature.id) + '">＋ 添加字段</button></h3>' +
            '<form class="ot-feature-attr-form" data-feature-attr-form="' + escHtml(feature.id) + '" hidden>' +
                '<strong data-feature-field-form-title>添加自定义字段</strong>' +
                '<label>字段名称<input name="name" required autocomplete="off" /></label>' +
                '<label>字段编码<input name="code" required autocomplete="off" /></label>' +
                '<label>类型<select name="data_type">' + typeOptions + '</select></label>' +
                '<label>长度<input name="length" type="number" min="1" step="1" placeholder="不限" /></label>' +
                '<label>小数位<input name="digit" type="number" min="0" step="1" placeholder="无" /></label>' +
                '<label>数据格式<input name="format" placeholder="如 YYYY-MM-DD HH:mm:ss" /></label>' +
                '<label class="ot-feature-attr-check"><input name="required" type="checkbox" /> 必填</label>' +
                '<label class="ot-feature-attr-check"><input name="is_only" type="checkbox" /> 唯一</label>' +
                '<label>默认值<textarea name="default" rows="2"></textarea></label>' +
                '<label>说明<textarea name="description" rows="2"></textarea></label>' +
                '<label>检查规则<input name="check" /></label>' +
                '<label>检查返回值<input name="check_val" /></label>' +
                '<label>检查返回内容<input name="check_msg" /></label>' +
                '<div class="ot-feature-attr-actions"><button class="btn btn-accent" type="submit">保存</button><button class="btn" type="button" data-feature-cancel-field>取消</button></div>' +
                '<p class="ot-error" role="alert" hidden></p>' +
            '</form><p class="ot-error" data-feature-field-error role="alert" hidden></p>' + fieldsHtml(customAttrs) + '</div>');
}

/** 右侧详情按需渲染，使用事件委托避免将资产 ID 写入内联脚本。 */
document.addEventListener('click', function(event) {
    var addFieldButton = event.target.closest('[data-feature-add-field]');
    if (addFieldButton) {
        var fieldForm = addFieldButton.closest('.ot-section').querySelector('[data-feature-attr-form]');
        fieldForm.querySelectorAll('[data-legacy-type]').forEach(function(option) { option.remove(); });
        fieldForm.reset();
        fieldForm.removeAttribute('data-field-id');
        fieldForm.querySelector('[data-feature-field-form-title]').textContent = '添加自定义字段';
        fieldForm.querySelector('[role="alert"]').hidden = true;
        fieldForm.hidden = false;
        fieldForm.elements.namedItem('name').focus();
        return;
    }
    var editFieldButton = event.target.closest('[data-feature-edit-field]');
    if (editFieldButton) {
        var attr = featureDetailAttrsById[editFieldButton.getAttribute('data-feature-edit-field')];
        if (!attr) return;
        var editForm = editFieldButton.closest('.ot-section').querySelector('[data-feature-attr-form]');
        editForm.reset();
        editForm.setAttribute('data-field-id', attr.id);
        editForm.querySelector('[data-feature-field-form-title]').textContent = '编辑自定义字段';
        editForm.elements.namedItem('name').value = attr.name || '';
        editForm.elements.namedItem('code').value = attr.code || '';
        var typeSelect = editForm.elements.namedItem('data_type');
        if (attr.attr_data_type && !Array.from(typeSelect.options).some(function(option) { return option.value === attr.attr_data_type; })) {
            var legacyOption = new Option(attr.attr_data_type, attr.attr_data_type);
            legacyOption.setAttribute('data-legacy-type', '');
            typeSelect.add(legacyOption);
        }
        typeSelect.value = attr.attr_data_type || '00';
        editForm.elements.namedItem('required').checked = attr.attr_required === '1';
        editForm.elements.namedItem('length').value = attr.attr_length || '';
        editForm.elements.namedItem('digit').value = attr.attr_digit || '';
        editForm.elements.namedItem('is_only').checked = attr.attr_is_only === '1';
        editForm.elements.namedItem('format').value = attr.attr_format && attr.attr_format !== '0' ? attr.attr_format : '';
        ['check', 'check_val', 'check_msg'].forEach(function(key) { editForm.elements.namedItem(key).value = attr[key] || ''; });
        editForm.elements.namedItem('default').value = attr.attr_default_value || '';
        editForm.elements.namedItem('description').value = attr.attr_desc || '';
        editForm.querySelector('[role="alert"]').hidden = true;
        editForm.hidden = false;
        editForm.elements.namedItem('name').focus();
        editForm.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
        return;
    }
    var deleteFieldButton = event.target.closest('[data-feature-delete-field]');
    if (deleteFieldButton) {
        var field = featureDetailAttrsById[deleteFieldButton.getAttribute('data-feature-delete-field')];
        if (field) deleteFeatureFieldFromDetail(deleteFieldButton, field);
        return;
    }
    var cancelFieldButton = event.target.closest('[data-feature-cancel-field]');
    if (cancelFieldButton) {
        var form = cancelFieldButton.closest('[data-feature-attr-form]');
        form.reset();
        form.hidden = true;
        form.querySelector('[role="alert"]').hidden = true;
        return;
    }
    var createButton = event.target.closest('[data-feature-create-parent-id]');
    if (createButton) {
        showCreateFeatureForm(createButton.getAttribute('data-feature-domain-id'), createButton.getAttribute('data-feature-create-parent-id'));
        return;
    }
    var button = event.target.closest('[data-feature-edit-id]');
    if (!button) return;
    var featureId = button.getAttribute('data-feature-edit-id');
    if (featureId) openFeatureFields(featureId);
});

document.addEventListener('submit', async function(event) {
    var form = event.target.closest('[data-feature-attr-form]');
    if (!form) return;
    event.preventDefault();
    var featureId = form.getAttribute('data-feature-attr-form');
    var name = form.elements.namedItem('name').value.trim();
    var code = form.elements.namedItem('code').value.trim();
    var fieldId = form.getAttribute('data-field-id');
    var error = form.querySelector('[role="alert"]');
    if (!name || !code) return;
    if (code.startsWith('ontoL_')) {
        error.textContent = 'ontoL_ 前缀保留给系统字段';
        error.hidden = false;
        return;
    }
    var submitButton = form.querySelector('[type="submit"]');
    submitButton.disabled = true;
    error.hidden = true;
    try {
        var body = {
            name: name, code: code,
            data_type: form.elements.namedItem('data_type').value,
            length: form.elements.namedItem('length').value.trim(),
            digit: form.elements.namedItem('digit').value.trim(),
            is_only: form.elements.namedItem('is_only').checked ? '1' : '0',
            format: form.elements.namedItem('format').value.trim(),
            required: form.elements.namedItem('required').checked ? '1' : '0',
            default: form.elements.namedItem('default').value,
            description: form.elements.namedItem('description').value.trim(),
            check: form.elements.namedItem('check').value.trim(),
            check_val: form.elements.namedItem('check_val').value.trim(),
            check_msg: form.elements.namedItem('check_msg').value.trim(),
        };
        var url = FEATURE_API + '/' + encodeURIComponent(featureId) + '/nodes';
        if (fieldId) await apiPut(url + '/' + encodeURIComponent(fieldId), body);
        else await apiPost(url, body);
        await refreshSelectedFeatureDetail(featureId);
    } catch (e) {
        error.textContent = e.message;
        error.hidden = false;
    } finally {
        submitButton.disabled = false;
    }
});

async function deleteFeatureFieldFromDetail(button, field) {
    if (!confirm('确定删除字段「' + (field.name || field.code) + '」吗？')) return;
    var section = button.closest('.ot-section');
    var featureId = section.querySelector('[data-feature-attr-form]').getAttribute('data-feature-attr-form');
    var error = section.querySelector('[data-feature-field-error]');
    button.disabled = true;
    error.hidden = true;
    try {
        await apiDel(FEATURE_API + '/' + encodeURIComponent(featureId) + '/nodes/' + encodeURIComponent(field.id));
        await refreshSelectedFeatureDetail(featureId);
    } catch (e) {
        error.textContent = e.message;
        error.hidden = false;
        button.disabled = false;
    }
}

/** 加载当前领域（实体本体）挂载的特征本体树（按 ontol_domain_model_id 过滤，支持嵌套） */
async function loadFeatureOntos(domainId, containerId) {
    var $container = containerId ? $('#' + containerId) : $('#featureOntoList');
    if (!$container.length) return;
    $container.html('加载中...');
    try {
        var list = await apiGet(FEATURE_API + '?domain_model_id=' + encodeURIComponent(domainId));
        // 按 feature_parent_id 分组，构建嵌套树（顶级 + 子特征本体）
        var byParent = {};
        var topLevel = [];
        (list || []).forEach(function (f) {
            if (f.feature_parent_id) { (byParent[f.feature_parent_id] = byParent[f.feature_parent_id] || []).push(f); }
            else { topLevel.push(f); }
        });
        $container.html(topLevel.length === 0
            ? '<p style="color:var(--text-dim);font-size:0.82rem;">暂无特征本体</p>'
            : topLevel.map(function (f) { return renderFeatureNode(f, byParent); }).join(''));
    } catch (e) {
        $container.html('<p class="ot-error">特征本体加载失败: ' + escHtml(e.message) + '</p>');
    }
}

/** 刷新详情页和编辑弹框中属于同一实体的特征本体列表。 */
async function refreshFeatureOntos(domainId) {
    var loads = [];
    if ($('#featureOntoList').length) loads.push(loadFeatureOntos(domainId));
    if ($('#domainEditFeatureOntoList').length) loads.push(loadFeatureOntos(domainId, 'domainEditFeatureOntoList'));
    await Promise.all(loads);
}

/** 根据 ontol_model_id 查本体类型中文名（如 M_BEHAVIOR → 行为） */
function ontoTypeName(ontolModelId) {
    if (!ontolModelId) return '';
    for (var i = 0; i < _ontoModels.length; i++) {
        if (_ontoModels[i].id === ontolModelId) {
            return _ontoModels[i].name || _ontoModels[i].code || ontolModelId;
        }
    }
    return ontolModelId;
}

/** 递归渲染单个特征本体节点（子特征本体横向排列在父本体右侧） */
function renderFeatureNode(f, byParent) {
    var children = byParent[f.id] || [];
    // 子特征本体横向排列在父本体右侧（不再内联到折叠详情里）
    var childrenHtml = children.length
        ? '<div style="display:flex;flex-direction:row;gap:0.6rem;align-items:flex-start;flex-wrap:nowrap;">' +
          children.map(function (c) { return renderFeatureNode(c, byParent); }).join('') +
          '</div>'
        : '';
    // 节点卡片：第一行名称 + 编码 + 类型徽标，第二行操作按钮
    var cardHtml = '<div style="border:1px solid var(--border);border-radius:8px;padding:0.9rem 0.7rem;min-width:220px;flex-shrink:0;align-self:flex-start;">' +
        '<div style="display:flex;align-items:center;gap:0.5rem;flex-wrap:wrap;">' +
            '<b style="color:var(--text);">' + escHtml(f.name) + '</b>' +
            '<code style="font-size:0.72rem;color:var(--accent);">' + escHtml(f.code) + '</code>' +
            '<span style="font-size:0.62rem;color:var(--accent);border:1px solid var(--border);border-radius:3px;padding:0.02rem 0.3rem;white-space:nowrap;">' + escHtml(ontoTypeName(f.ontol_model_id)) + '</span>' +
        '</div>' +
        '<div style="display:flex;gap:0.3rem;margin-top:0.35rem;">' +
            '<button onclick="openFeatureFields(\'' + f.id + '\')" style="font-size:0.65rem;padding:0.1rem 0.4rem;" title="编辑特征本体及字段">✏ 编辑</button>' +
            '<button onclick="showCreateFeatureForm(\'' + (activeModel?.id || '') + '\', \'' + f.id + '\')" style="font-size:0.65rem;padding:0.1rem 0.4rem;" title="添加下游特征本体">＋下游</button>' +
            '<button onclick="focusFeatureAsset(\'' + f.id + '\')" style="font-size:0.65rem;padding:0.1rem 0.4rem;" title="查看并编辑特征本体">⌖ 定位</button>' +
            '<button type="button" data-delete-feature-id="' + escHtml(f.id) + '" data-delete-feature-name="' + escHtml(f.name) + '" style="font-size:0.65rem;padding:0.1rem 0.4rem;border-color:#ef4444;color:#ef4444;" title="删除">✕ 删除</button>' +
        '</div>' +
    '</div>';
    // 同一链路父子卡片之间加小箭头（→）
    var arrowHtml = children.length
        ? '<div style="align-self:center;color:var(--text-dim);font-size:0.85rem;flex-shrink:0;line-height:1;">→</div>'
        : '';
    // 父本体卡片 + 箭头 + 子本体横向排右侧
    return '<div style="display:flex;flex-direction:row;gap:0.4rem;align-items:flex-start;">' + cardHtml + arrowHtml + childrenHtml + '</div>';
}

/** 折叠/展开特征本体详情（子特征本体已内联，这里加载字段） */
function toggleFeatureDetail(featureId, btn) {
    var $box = $('#feature-detail-' + featureId);
    if (!$box.length) return;
    if ($box.is(':hidden')) {
        if (btn) $(btn).text('▾');
        $box.show();
        loadFeatureAttrs(featureId);
    } else {
        $box.hide();
        if (btn) $(btn).text('▸');
    }
}

/** 加载某个特征本体的字段列表（ontol_feature_attr） */
async function loadFeatureAttrs(featureId) {
    var $box = $('#feature-attrs-' + featureId);
    if (!$box.length) return;
    $box.html('加载字段...');
    try {
        var attrs = await apiGet(FEATURE_API + '/' + encodeURIComponent(featureId) + '/nodes');
        $box.html((attrs.length === 0 ? '' : '<div style="font-size:0.72rem;color:var(--text-dim);margin-bottom:0.2rem;">字段</div>') +
            attrs.map(function (a) {
                var isPreset = isPresetField(a);
                return '<div style="display:flex;align-items:center;gap:0.5rem;padding:0.15rem 0;border-bottom:1px solid rgba(0,212,255,0.06);">' +
                    '<code style="font-size:0.75rem;">' + escHtml(a.code) + '</code>' +
                    '<span style="font-size:0.78rem;color:var(--text-dim);">' + escHtml(a.name) + '</span>' +
                    (isPreset
                        ? '<span style="margin-left:auto;font-size:0.6rem;color:var(--text-dim);opacity:0.5;" title="继承字段不可删除">🔒</span>'
                        : '<button type="button" data-delete-feature-attr="' + escHtml(a.id) + '" data-feature-id="' + escHtml(featureId) + '" data-field-name="' + escHtml(a.name) + '" style="margin-left:auto;font-size:0.6rem;padding:0.05rem 0.35rem;border-color:#ef4444;color:#ef4444;" title="删除">✕</button>') +
                '</div>';
            }).join(''));
    } catch (e) {
        $box.html('<p class="ot-error">字段加载失败: ' + escHtml(e.message) + '</p>');
    }
}

/** 弹出新建特征本体表单（名称 + 编码 + 本体类型 + 属性，支持挂到父特征本体下嵌套） */
function showCreateFeatureForm(domainId, parentFeatureId) {
    $('.feature-create-overlay').remove();
    var opts = '<option value="">-- 选择非实体本体类型 --</option>' + _featureOntoModelOptions;
    var overlay = $('<div class="ot-move-overlay open feature-create-overlay"></div>');
    overlay.html('<div class="ot-move-box" style="max-width:900px;">' +
        '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:1rem;">' +
        '<h4 style="margin:0;">' + (parentFeatureId ? '新建子特征本体' : '新建特征本体') + '</h4>' +
        '<button type="button" style="background:none;border:none;color:var(--text-dim);font-size:1.2rem;cursor:pointer;line-height:1;padding:0;" onclick="$(this).closest(\'.feature-create-overlay\').remove()" title="关闭">✕</button>' +
        '</div>' +
        '<label style="font-size:0.75rem;">名称 <span style="color:#ef4444;">*</span></label>' +
        '<input id="fc-name" placeholder="特征本体名称" style="width:100%;margin-bottom:0.5rem;" />' +
        '<label style="font-size:0.75rem;">编码 <span style="color:#ef4444;">*</span></label>' +
        '<input id="fc-code" placeholder="特征本体编码" style="width:100%;margin-bottom:0.5rem;" />' +
        '<label style="font-size:0.75rem;">非实体本体类型 <span style="color:#ef4444;">*</span></label>' +
        '<select id="fc-onto-type" onchange="previewFeatureFields()" style="width:100%;margin-bottom:0.6rem;">' + opts + '</select>' +
        '<label style="font-size:0.75rem;">关系类型</label>' +
        '<select id="fc-relation-type" style="width:100%;margin-bottom:0.6rem;"><option value="">— 无 —</option>' + _relationTypeOptions + '</select>' +
        '<div id="fc-inherit-preview" style="display:none;margin-bottom:0.6rem;"></div>' +
        '<label style="font-size:0.75rem;">属性（可选）</label>' +
        '<div id="fc-attrs"></div>' +
        '<button class="btn" onclick="addFeatureAttrRow()" style="font-size:0.7rem;padding:0.15rem 0.5rem;margin-bottom:0.6rem;">＋ 添加属性</button>' +
        '<div class="btn-row">' +
            '<button class="btn btn-accent" onclick="createFeature(\'' + domainId + '\', \'' + (parentFeatureId || '') + '\')">创建</button>' +
            '<button class="btn" onclick="$(this).closest(\'.feature-create-overlay\').remove()">取消</button>' +
        '</div>' +
        '</div>');
    $('body').append(overlay);
}

/** 在创建表单里添加一行属性（名称 + 编码） */
function addFeatureAttrRow() {
    $('#fc-attrs').append(
        '<div class="fc-attr-row" style="display:flex;gap:0.4rem;margin-bottom:0.35rem;flex-wrap:wrap;">' +
            '<input class="fc-attr-name" placeholder="属性名称" style="flex:1;" />' +
            '<input class="fc-attr-code" placeholder="属性编码" style="flex:1;" />' +
            '<select class="fc-attr-type" title="类型">' + featureFieldTypeOptions() + '</select>' +
            '<input class="fc-attr-length" type="number" min="1" step="1" placeholder="长度" style="width:6rem;" />' +
            '<input class="fc-attr-digit" type="number" min="0" step="1" placeholder="小数位" style="width:6rem;" />' +
            '<input class="fc-attr-format" placeholder="数据格式" />' +
            '<label><input class="fc-attr-required" type="checkbox" /> 必填</label>' +
            '<label><input class="fc-attr-only" type="checkbox" /> 唯一</label>' +
            '<input class="fc-attr-default" placeholder="默认值" />' +
            '<input class="fc-attr-description" placeholder="说明" />' +
            '<input class="fc-attr-check" placeholder="检查规则" />' +
            '<input class="fc-attr-check-val" placeholder="检查返回值" />' +
            '<input class="fc-attr-check-msg" placeholder="检查返回内容" />' +
            '<button class="btn" onclick="$(this).closest(\'.fc-attr-row\').remove()" style="font-size:0.65rem;padding:0.05rem 0.4rem;border-color:#ef4444;color:#ef4444;">✕</button>' +
        '</div>'
    );
}

function featureFieldTypeOptions() {
    return ['00', '01', '02', '03', '04', '05'].map(function(code) {
        return '<option value="' + code + '">' + escHtml(DATA_TYPE_LABEL[code] || code) + '</option>';
    }).join('');
}

/** 选择本体类型后预览继承字段（名称 + 编码 + 默认值三列，默认值可编辑） */
async function previewFeatureFields() {
    var ontoId = $('#fc-onto-type').val();
    var $preview = $('#fc-inherit-preview');
    if (!ontoId) { $preview.hide(); return; }
    $preview.show();
    $preview.html('<span style="color:var(--text-dim);font-size:0.7rem;">加载继承字段...</span>');
    try {
        var r = await apiGet(ONTO_API + '/' + encodeURIComponent(ontoId) + '/inherited-fields');
        var fields = r.fields || [];
        if (!fields.length) { $preview.html('<span style="color:var(--text-dim);font-size:0.7rem;">无继承字段</span>'); return; }
        var html = '<div style="font-size:0.7rem;color:var(--accent);margin-bottom:0.2rem;">继承字段预览（' + fields.length + ' 个，创建后自动继承）</div>';
        html += '<div style="max-height:180px;overflow-y:auto;border:1px solid var(--border);border-radius:4px;">';
        html += '<table style="width:100%;border-collapse:collapse;font-size:0.72rem;table-layout:fixed;">';
        html += '<thead><tr style="color:var(--text-dim);border-bottom:1px solid var(--border);"><th style="text-align:left;padding:4px 8px;width:40%;">名称</th><th style="text-align:left;padding:4px 8px;width:25%;">编码</th><th style="text-align:left;padding:4px 8px;width:35%;">默认值</th></tr></thead><tbody>';
        for (var i = 0; i < fields.length; i++) {
            var f = fields[i];
            html += '<tr style="border-bottom:1px solid var(--border);">'
                + '<td style="padding:4px 8px;width:40%;word-break:break-all;">' + escHtml(f.name || '') + '</td>'
                + '<td style="padding:4px 8px;width:25%;word-break:break-all;"><code>' + escHtml(f.code) + '</code></td>'
                + '<td style="padding:4px 8px;width:35%;word-break:break-all;"><span class="fc-inherit-defval" data-code="' + escHtml(f.code) + '" data-value="' + escHtml(f.default || '') + '" style="cursor:pointer;color:var(--accent);" onclick="editInheritDefault(this)" title="点击修改默认值">' + escHtml(f.default || '—') + '</span></td>'
                + '</tr>';
        }
        html += '</tbody></table></div>';
        $preview.html(html);
    } catch(e) { $preview.html('<span style="color:#ef4444;font-size:0.7rem;">加载失败: ' + escHtml(e.message) + '</span>'); }
}

/** 点击继承字段默认值 → 弹出编辑框，确认后回填到单元格（仿节点详情属性编辑） */
function editInheritDefault(el) {
    var code = el.getAttribute('data-code') || '';
    var curVal = el.getAttribute('data-value') || '';
    // 移除已有编辑框，避免重复叠加
    $('#inheritDefaultModal').remove();
    var modal = $('<div id="inheritDefaultModal" style="position:fixed;inset:0;background:rgba(0,0,0,0.65);z-index:600;display:flex;align-items:center;justify-content:center;"></div>');
    modal.html('<div style="background:var(--bg-modal);border:1px solid var(--border-glow);border-radius:10px;padding:1.2rem;max-width:860px;width:94%;box-shadow:0 8px 40px rgba(0,0,0,0.5);">'
        + '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:0.8rem;">'
        + '<h4 style="margin:0;color:var(--text);font-size:0.9rem;">✏️ 编辑默认值</h4>'
        + '<button id="inheritDefaultClose" style="background:none;border:none;color:var(--text-dim);font-size:1.2rem;cursor:pointer;line-height:1;">✕</button></div>'
        + '<div style="color:var(--text-dim);font-size:0.72rem;margin-bottom:0.4rem;"><code style="color:var(--accent);">' + escHtml(code) + '</code></div>'
        + '<textarea id="inheritDefaultInput" rows="10" style="width:100%;resize:vertical;min-height:160px;background:var(--bg-input);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:0.8rem;padding:0.5rem;outline:none;box-sizing:border-box;font-family:inherit;">' + escHtml(curVal) + '</textarea>'
        + '<div style="text-align:right;margin-top:0.9rem;display:flex;gap:0.5rem;justify-content:flex-end;">'
        + '<button id="inheritDefaultCancel" style="font-size:0.75rem;padding:0.35rem 0.9rem;border:1px solid var(--border);background:transparent;color:var(--text-dim);border-radius:4px;cursor:pointer;">取消</button>'
        + '<button id="inheritDefaultSave" style="font-size:0.75rem;padding:0.35rem 0.9rem;background:var(--accent);color:#000;font-weight:600;border:none;border-radius:4px;cursor:pointer;">确定</button>'
        + '</div></div>');
    $('body').append(modal);
    var $input = $('#inheritDefaultInput');
    // 关闭（不写回）
    function close() { modal.remove(); }
    // 确认：回填 data-value + textContent
    function save() {
        var newVal = $input.val();
        el.setAttribute('data-value', newVal);
        el.textContent = newVal || '—';
        el.style.color = '#22c55e';
        modal.remove();
    }
    $('#inheritDefaultSave').on('click', save);
    $('#inheritDefaultCancel').on('click', close);
    $('#inheritDefaultClose').on('click', close);
    // Ctrl/Cmd+Enter 保存、Esc 取消
    $input.on('keydown', function(e) {
        if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); save(); }
        if (e.key === 'Escape') close();
    });
    $input.focus();
    var len = $input.val().length; $input[0].setSelectionRange(len, len);
}

/** 创建特征本体（写入 ontol_feature_model，可选挂到父特征本体 + 批量写属性到 ontol_feature_attr） */
async function createFeature(domainId, parentFeatureId) {
    var name = ($('#fc-name').val() || '').trim();
    var code = ($('#fc-code').val() || '').trim();
    if (!name || !code) { alert('请填写名称和编码'); return; }
    var ontoId = $('#fc-onto-type').val();
    if (!ontoId) { alert('请选择非实体本体类型'); return; }
    var body = { name: name, code: code, ontol_domain_model_id: domainId };
    if (ontoId) body.ontol_model_id = ontoId;
    if (parentFeatureId) body.feature_parent_id = parentFeatureId;  // 嵌套：挂到父特征本体下
    var relationType = $('#fc-relation-type').val();
    if (relationType) body.relation_type = relationType;
    // 收集预览里修改的默认值（字段 code → 默认值），创建后应用到继承字段
    var presetDefaults = {};
    $('.fc-inherit-defval').each(function() {
        var dc = $(this).data('code');
        var dv = $(this).attr('data-value');
        if (dc) presetDefaults[dc] = dv;
    });
    if (Object.keys(presetDefaults).length) body.preset_defaults = presetDefaults;
    try {
        var customFields = [];
        var $rows = $('#fc-attrs .fc-attr-row');
        for (var i = 0; i < $rows.length; i++) {
            var $row = $($rows[i]);
            var an = ($row.find('.fc-attr-name').val() || '').trim();
            var ac = ($row.find('.fc-attr-code').val() || '').trim();
            if (!an || !ac) throw new Error('自定义字段名称和编码不能为空');
            if (ac.startsWith('ontoL_')) throw new Error('ontoL_ 前缀保留给系统预设字段');
            customFields.push({ name: an, code: ac, data_type: $row.find('.fc-attr-type').val(),
                length: ($row.find('.fc-attr-length').val() || '').trim(),
                digit: ($row.find('.fc-attr-digit').val() || '').trim(),
                format: ($row.find('.fc-attr-format').val() || '').trim(),
                is_only: $row.find('.fc-attr-only').prop('checked') ? '1' : '0',
                check: ($row.find('.fc-attr-check').val() || '').trim(),
                check_val: ($row.find('.fc-attr-check-val').val() || '').trim(),
                check_msg: ($row.find('.fc-attr-check-msg').val() || '').trim(),
                required: $row.find('.fc-attr-required').prop('checked') ? '1' : '0',
                default: $row.find('.fc-attr-default').val() || '',
                description: ($row.find('.fc-attr-description').val() || '').trim() });
        }
        body.custom_fields = customFields;
        var created = await apiPost(FEATURE_API, body);
        await refreshFeatureOntos(domainId);
        $('.feature-create-overlay').remove();  // 创建成功后关闭弹窗
        if (parentFeatureId) focusFeatureAsset(created.id);
        if (window.DomainModelGraph) window.DomainModelGraph.setView(DOMAIN_MODEL_ENTITY_VIEW, { skipUrlUpdate: true });
    } catch (e) { alert('创建失败: ' + e.message); }
}

/** 删除特征本体（连带删除其全部下游子特征本体） */
async function deleteFeature(featureId, name) {
    if (!confirm('确定删除特征本体「' + name + '」吗？\n\n其全部下游本体及各级字段将一并删除。')) return;
    try {
        await apiDel(FEATURE_API + '/' + encodeURIComponent(featureId));
        detailRequestVersion += 1;
        selectedTreeItem = null;
        activeModel = null;
        updateSelectedAssetEditButton();
        $('#featureFieldsOverlay').remove();
        $('#detailContent').hide();
        $('#emptyState').show();
        await refreshAfterChange();
        refreshPublishedGraph();
    } catch (e) { alert('删除失败: ' + e.message); }
}

/** 弹出添加特征字段表单 */
function showCreateFeatureAttrForm(featureId) {
    var $box = $('#feature-attrs-' + featureId);
    if (!$box.length) return;
    $('#feature-detail-' + featureId).show();
    $('#fa-create-' + featureId).remove();
    var $form = $('<div id="fa-create-' + featureId + '" style="margin-top:0.4rem;padding:0.5rem;border:1px dashed var(--border);border-radius:6px;"></div>');
    $form.html('<label style="font-size:0.72rem;">名称 <span style="color:#ef4444;">*</span></label>' +
        '<input id="fa-name-' + featureId + '" placeholder="字段名称" style="width:100%;margin-bottom:0.4rem;" />' +
        '<label style="font-size:0.72rem;">编码 <span style="color:#ef4444;">*</span></label>' +
        '<input id="fa-code-' + featureId + '" placeholder="字段编码" style="width:100%;margin-bottom:0.5rem;" />' +
        '<div style="display:flex;gap:0.4rem;justify-content:flex-end;">' +
            '<button class="btn btn-accent" onclick="createFeatureAttr(\'' + featureId + '\')">添加</button>' +
            '<button class="btn" onclick="$(\'#fa-create-' + featureId + '\').remove()">取消</button>' +
        '</div>'
    );
    $box.prepend($form);
}

/** 创建特征字段（写入 ontol_feature_attr） */
async function createFeatureAttr(featureId) {
    var name = ($('#fa-name-' + featureId).val() || '').trim();
    var code = ($('#fa-code-' + featureId).val() || '').trim();
    if (!name || !code) { alert('请填写字段名称和编码'); return; }
    if (code.startsWith('ontoL_')) { alert('ontoL_ 前缀保留给系统预设字段'); return; }
    try {
        await apiPost(FEATURE_API + '/' + encodeURIComponent(featureId) + '/nodes', { name: name, code: code });
        await loadFeatureAttrs(featureId);
        await refreshSelectedFeatureDetail(featureId);
    } catch (e) { alert('添加失败: ' + e.message); }
}

/** 删除特征字段 */
async function deleteFeatureAttr(featureId, attrId, name) {
    if (!confirm('确认删除字段「' + name + '」？')) return;
    try {
        await apiDel(FEATURE_API + '/' + encodeURIComponent(featureId) + '/nodes/' + encodeURIComponent(attrId));
        await loadFeatureAttrs(featureId);
        await refreshSelectedFeatureDetail(featureId);
    } catch (e) { alert('删除失败: ' + e.message); }
}

// ====================================================================
// 字段管理弹出页 — 点击特征本体卡片名称 / ＋字段 打开，增删改 ontol_feature_attr
// ====================================================================

/** 打开「修改特征本体」弹出页（顶部基本信息 + 下方字段管理） */
async function openFeatureFields(featureId) {
    var feat = null;
    try { feat = await apiGet(FEATURE_API + '/' + encodeURIComponent(featureId)); } catch (e) { alert('加载失败: ' + e.message); return; }
    var featureName = feat.name || featureId;
    // 移除旧弹窗避免重复叠加
    $('#featureFieldsOverlay').remove();
    var overlay = $('<div id="featureFieldsOverlay" class="ot-move-overlay open"></div>');
    overlay.html('<div class="ot-move-box feature-edit-modal" style="display:flex;flex-direction:column;max-height:88vh;">' +
        '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:0.8rem;">' +
            '<h4 style="margin:0;">修改特征本体 — ' + escHtml(featureName) + '</h4>' +
            '<button type="button" style="background:none;border:none;color:var(--text-dim);font-size:1.2rem;cursor:pointer;line-height:1;padding:0;" onclick="$(\'#featureFieldsOverlay\').remove()" title="关闭">✕</button>' +
        '</div>' +
        // 基本信息编辑（名称/编码/描述）
        '<div class="feature-edit-basic" style="margin-bottom:0.6rem;padding-bottom:0.6rem;border-bottom:1px solid var(--border);">' +
            '<label style="font-size:0.75rem;">名称 <span style="color:#ef4444;">*</span></label>' +
            '<input id="ff-feat-name" value="' + escHtml(feat.name || '') + '" style="width:100%;margin-bottom:0.4rem;" />' +
            '<label style="font-size:0.75rem;">编码 <span style="color:#ef4444;">*</span></label>' +
            '<input id="ff-feat-code" value="' + escHtml(feat.code || '') + '" style="width:100%;margin-bottom:0.4rem;" />' +
            '<label style="font-size:0.75rem;">描述</label>' +
            '<input id="ff-feat-desc" value="' + escHtml(feat.feature_description || '') + '" style="width:100%;" />' +
        '</div>' +
        // 字段管理标题 + 新增字段输入行
        '<div style="font-size:0.8rem;font-weight:600;margin-bottom:0.4rem;">字段管理</div>' +
        '<div style="display:flex;gap:0.4rem;margin-bottom:0.6rem;">' +
            '<input id="ff-add-name" placeholder="字段名称" style="flex:1;" />' +
            '<input id="ff-add-code" placeholder="字段编码" style="flex:1;" />' +
            '<select id="ff-add-type" title="类型">' + featureFieldTypeOptions() + '</select>' +
            '<input id="ff-add-length" type="number" min="1" step="1" placeholder="长度（不限）" style="width:7rem;" />' +
            '<input id="ff-add-digit" type="number" min="0" step="1" placeholder="小数位" style="width:6rem;" />' +
            '<button class="btn btn-accent" onclick="addFeatureFieldPopup(\'' + featureId + '\')" style="font-size:0.75rem;white-space:nowrap;">＋ 添加</button>' +
        '</div>' +
        '<div style="display:flex;gap:0.4rem;margin-bottom:0.6rem;align-items:center;flex-wrap:wrap;">' +
            '<label><input id="ff-add-required" type="checkbox" /> 必填</label>' +
            '<label><input id="ff-add-only" type="checkbox" /> 唯一</label>' +
            '<input id="ff-add-default" placeholder="默认值" />' +
            '<input id="ff-add-description" placeholder="说明" />' +
            '<input id="ff-add-format" placeholder="数据格式" />' +
            '<input id="ff-add-check" placeholder="检查规则" />' +
            '<input id="ff-add-check-val" placeholder="检查返回值" />' +
            '<input id="ff-add-check-msg" placeholder="检查返回内容" />' +
        '</div>' +
        // 字段列表容器（可滚动，占据剩余空间）
        '<div id="ff-list" style="flex:1;overflow-y:auto;min-height:0;margin-bottom:0.6rem;">加载中...</div>' +
        // 底部悬浮「保存」按钮（同时保存基本信息 + 字段）
        '<div style="padding-top:0.6rem;border-top:1px solid var(--border);">' +
            '<button class="btn btn-accent" onclick="saveAllFeaturePopup(\'' + featureId + '\')" style="width:100%;font-size:0.85rem;padding:0.5rem;">保存</button>' +
        '</div>' +
    '</div>');
    $('body').append(overlay);
    // 加载并渲染字段列表
    await refreshFeatureFieldPopup(featureId);
}

/** 弹窗内「保存」：同时保存基本信息（ontol_feature_model）+ 所有字段（ontol_feature_attr） */
async function saveAllFeaturePopup(featureId) {
    var name = ($('#ff-feat-name').val() || '').trim();
    var code = ($('#ff-feat-code').val() || '').trim();
    if (!name || !code) { alert('请填写名称和编码'); return; }
    try {
        var changedFields = [];
        $('#ff-list .ff-field-row').each(function() {
            var $row = $(this);
            var isPreset = $row.attr('data-preset') === '1';
            var attrName = ($row.find('.ff-edit-name').val() || '').trim();
            var attrCode = ($row.find('.ff-edit-code').val() || '').trim();
            var attrDefault = $row.find('.ff-edit-default').val() || '';
            var attrType = $row.find('.ff-edit-type').val();
            var attrRequired = $row.find('.ff-edit-required').prop('checked') ? '1' : '0';
            var attrDescription = ($row.find('.ff-edit-description').val() || '').trim();
            var attrLength = ($row.find('.ff-edit-length').val() || '').trim();
            var attrFormat = ($row.find('.ff-edit-format').val() || '').trim() || '0';
            var attrDigit = ($row.find('.ff-edit-digit').val() || '').trim();
            var attrOnly = $row.find('.ff-edit-only').prop('checked') ? '1' : '0';
            var attrCheck = ($row.find('.ff-edit-check').val() || '').trim();
            var attrCheckVal = ($row.find('.ff-edit-check-val').val() || '').trim();
            var attrCheckMsg = ($row.find('.ff-edit-check-msg').val() || '').trim();
            if (!isPreset && (!attrName || !attrCode)) throw new Error('自定义字段名称和编码不能为空');
            if (!isPreset && attrCode.startsWith('ontoL_')) throw new Error('ontoL_ 前缀保留给系统预设字段');
            var defaultChanged = attrDefault !== $row.attr('data-original-default');
            var nameChanged = attrName !== $row.attr('data-original-name');
            var codeChanged = attrCode !== $row.attr('data-original-code');
            var typeChanged = attrType !== $row.attr('data-original-type');
            var requiredChanged = attrRequired !== $row.attr('data-original-required');
            var descriptionChanged = attrDescription !== $row.attr('data-original-description');
            var lengthChanged = attrLength !== $row.attr('data-original-length');
            var formatChanged = attrFormat !== $row.attr('data-original-format');
            var extraChanged = attrDigit !== $row.attr('data-original-digit') || attrOnly !== $row.attr('data-original-only') || attrCheck !== $row.attr('data-original-check') || attrCheckVal !== $row.attr('data-original-check-val') || attrCheckMsg !== $row.attr('data-original-check-msg');
            if (!defaultChanged && (isPreset || (!nameChanged && !codeChanged && !typeChanged && !requiredChanged && !descriptionChanged && !lengthChanged && !formatChanged && !extraChanged))) return;
            changedFields.push({
                id: $row.attr('data-id'),
                body: isPreset ? { default: attrDefault } : { name: attrName, code: attrCode,
                    data_type: attrType, length: attrLength, digit: attrDigit, is_only: attrOnly, format: attrFormat,
                    required: attrRequired, default: attrDefault, description: attrDescription,
                    check: attrCheck, check_val: attrCheckVal, check_msg: attrCheckMsg },
            });
        });
        // ① 保存基本信息（ontol_feature_model）
        await apiPut(FEATURE_API + '/' + encodeURIComponent(featureId) + '/save', {
            feature: { name: name, code: code,
                feature_description: ($('#ff-feat-desc').val() || '').trim() },
            fields: changedFields.map(function(field) { return { id: field.id, changes: field.body }; }),
        });
        // 保存后同步检查器详情与画布，避免编辑结果仍显示旧名称或字段。
        $('#featureFieldsOverlay').remove();
        var domainId = getTreeIdFromUrl();
        if (domainId) await refreshFeatureOntos(domainId);
        await _loadFeatureDetail(featureId, { allowUnselected: true });
        refreshPublishedGraph();
    } catch (e) { alert('保存失败: ' + e.message); }
}

/** 刷新字段弹窗列表 */
async function refreshFeatureFieldPopup(featureId) {
    var $list = $('#ff-list');
    if (!$list.length) return;
    $list.html('加载中...');
    try {
        var attrs = await apiGet(FEATURE_API + '/' + encodeURIComponent(featureId) + '/nodes');
        if (!attrs.length) { $list.html('<p style="color:var(--text-dim);font-size:0.8rem;">暂无字段</p>'); return; }
        var header = '';
        function fieldRows(fields) { return fields.map(function (a) {
            var isPreset = isPresetField(a);
            var typeOptions = featureFieldTypeOptions();
            if (a.attr_data_type && !['00', '01', '02', '03', '04', '05'].includes(a.attr_data_type)) {
                typeOptions += '<option value="' + escHtml(a.attr_data_type) + '">' + escHtml(a.attr_data_type) + '</option>';
            }
            return '<div class="ff-field-row" data-id="' + escHtml(a.id) + '" data-preset="' + (isPreset ? '1' : '0') + '" data-original-name="' + escHtml(a.name || '') + '" data-original-code="' + escHtml(a.code || '') + '" data-original-default="' + escHtml(a.attr_default_value || '') + '" data-original-type="' + escHtml(a.attr_data_type || '00') + '" data-original-required="' + escHtml(a.attr_required || '0') + '" data-original-description="' + escHtml(a.attr_desc || '') + '" data-original-length="' + escHtml(a.attr_length || '') + '" data-original-format="' + escHtml(a.attr_format || '0') + '" data-original-digit="' + escHtml(a.attr_digit || '') + '" data-original-only="' + escHtml(a.attr_is_only || '0') + '" data-original-check="' + escHtml(a.check || '') + '" data-original-check-val="' + escHtml(a.check_val || '') + '" data-original-check-msg="' + escHtml(a.check_msg || '') + '" style="padding:0.4rem 0.2rem;border-bottom:1px solid var(--border);">' +
                '<div style="display:flex;align-items:center;gap:0.4rem;flex-wrap:wrap;">' +
                '<input class="ff-edit-name" value="' + escHtml(a.name || '') + '" ' + (isPreset ? 'readonly' : '') + ' style="flex:1;font-size:0.78rem;" title="字段名称" />' +
                '<input class="ff-edit-code" value="' + escHtml(a.code || '') + '" ' + (isPreset ? 'readonly' : '') + ' style="flex:0.8;font-size:0.78rem;" title="字段编码" />' +
                '<input class="ff-edit-default" value="' + escHtml(a.attr_default_value || '') + '" style="flex:1.2;font-size:0.78rem;" title="默认值" placeholder="默认值" />' +
                '<span style="flex:0 0 auto;white-space:nowrap;">' +
                    (isPreset
                        ? '<span style="font-size:0.6rem;color:var(--text-dim);" title="继承字段">🔒</span>'
                        : '<button type="button" data-popup-delete-field="' + escHtml(a.id) + '" data-feature-id="' + escHtml(featureId) + '" data-field-name="' + escHtml(a.name) + '" style="font-size:0.65rem;padding:0.1rem 0.4rem;border-color:#ef4444;color:#ef4444;" title="删除">✕</button>') +
                '</span></div>' +
                (isPreset ? '' : '<div style="display:flex;gap:0.4rem;align-items:center;flex-wrap:wrap;margin-top:0.35rem;">' +
                    '<select class="ff-edit-type" title="类型">' + typeOptions + '</select>' +
                    '<input class="ff-edit-length" type="number" min="1" step="1" value="' + escHtml(a.attr_length || '') + '" placeholder="长度（不限）" title="长度" style="width:7rem;" />' +
                    '<input class="ff-edit-digit" type="number" min="0" step="1" value="' + escHtml(a.attr_digit || '') + '" placeholder="小数位" title="小数位" style="width:6rem;" />' +
                    '<input class="ff-edit-format" value="' + escHtml(a.attr_format && a.attr_format !== '0' ? a.attr_format : '') + '" placeholder="数据格式" title="数据格式" style="width:12rem;" />' +
                    '<label><input class="ff-edit-required" type="checkbox" ' + (a.attr_required === '1' ? 'checked' : '') + ' /> 必填</label>' +
                    '<label><input class="ff-edit-only" type="checkbox" ' + (a.attr_is_only === '1' ? 'checked' : '') + ' /> 唯一</label>' +
                    '<input class="ff-edit-description" value="' + escHtml(a.attr_desc || '') + '" placeholder="说明" title="说明" style="flex:1;" />' +
                    '<input class="ff-edit-check" value="' + escHtml(a.check || '') + '" placeholder="检查规则" title="检查规则" />' +
                    '<input class="ff-edit-check-val" value="' + escHtml(a.check_val || '') + '" placeholder="检查返回值" title="检查返回值" />' +
                    '<input class="ff-edit-check-msg" value="' + escHtml(a.check_msg || '') + '" placeholder="检查返回内容" title="检查返回内容" />' +
                    '</div>') +
            '</div>';
        }).join(''); }
        var systemAttrs = attrs.filter(isPresetField);
        var customAttrs = attrs.filter(function (attr) { return !isPresetField(attr); });
        var html = '<div style="font-size:0.8rem;font-weight:600;margin-bottom:0.3rem;">自定义字段 (' + customAttrs.length + ')</div>' + header + fieldRows(customAttrs);
        if (systemAttrs.length) {
            html += '<details class="ot-system-fields" style="margin-top:1rem;"><summary>系统字段 (' + systemAttrs.length + ')</summary>' + header + fieldRows(systemAttrs) + '</details>';
        }
        $list.html(html);
        $list.find('.ff-field-row').each(function() {
            var $row = $(this);
            $row.find('.ff-edit-type').val($row.attr('data-original-type'));
        });
    } catch (e) { $list.html('<p class="ot-error">' + escHtml(e.message) + '</p>'); }
}

async function refreshFeatureFieldPopupPreservingEdits(featureId) {
    var edits = Object.create(null);
    $('#ff-list .ff-field-row').each(function() {
        var row = $(this);
        edits[row.attr('data-id')] = {
            name: row.find('.ff-edit-name').val(), code: row.find('.ff-edit-code').val(),
            defaultValue: row.find('.ff-edit-default').val(), type: row.find('.ff-edit-type').val(),
            required: row.find('.ff-edit-required').prop('checked'),
            description: row.find('.ff-edit-description').val(),
            length: row.find('.ff-edit-length').val(), format: row.find('.ff-edit-format').val(),
            digit: row.find('.ff-edit-digit').val(), isOnly: row.find('.ff-edit-only').prop('checked'),
            check: row.find('.ff-edit-check').val(), checkVal: row.find('.ff-edit-check-val').val(),
            checkMsg: row.find('.ff-edit-check-msg').val(),
        };
    });
    await refreshFeatureFieldPopup(featureId);
    $('#ff-list .ff-field-row').each(function() {
        var row = $(this);
        var values = edits[row.attr('data-id')];
        if (!values) return;
        row.find('.ff-edit-name').val(values.name);
        row.find('.ff-edit-code').val(values.code);
        row.find('.ff-edit-default').val(values.defaultValue);
        row.find('.ff-edit-type').val(values.type);
        row.find('.ff-edit-required').prop('checked', values.required);
        row.find('.ff-edit-description').val(values.description);
        row.find('.ff-edit-length').val(values.length);
        row.find('.ff-edit-format').val(values.format);
        row.find('.ff-edit-digit').val(values.digit);
        row.find('.ff-edit-only').prop('checked', values.isOnly);
        row.find('.ff-edit-check').val(values.check);
        row.find('.ff-edit-check-val').val(values.checkVal);
        row.find('.ff-edit-check-msg').val(values.checkMsg);
    });
}

/** 弹窗内新增字段 */
async function addFeatureFieldPopup(featureId) {
    var name = ($('#ff-add-name').val() || '').trim();
    var code = ($('#ff-add-code').val() || '').trim();
    if (!name || !code) { alert('请填写字段名称和编码'); return; }
    if (code.startsWith('ontoL_')) { alert('ontoL_ 前缀保留给系统预设字段'); return; }
    try {
        await apiPost(FEATURE_API + '/' + encodeURIComponent(featureId) + '/nodes', {
            name: name, code: code, data_type: $('#ff-add-type').val(),
            length: ($('#ff-add-length').val() || '').trim(),
            digit: ($('#ff-add-digit').val() || '').trim(),
            is_only: $('#ff-add-only').prop('checked') ? '1' : '0',
            format: ($('#ff-add-format').val() || '').trim(),
            check: ($('#ff-add-check').val() || '').trim(),
            check_val: ($('#ff-add-check-val').val() || '').trim(),
            check_msg: ($('#ff-add-check-msg').val() || '').trim(),
            required: $('#ff-add-required').prop('checked') ? '1' : '0',
            default: $('#ff-add-default').val() || '',
            description: ($('#ff-add-description').val() || '').trim(),
        });
        $('#ff-add-name,#ff-add-code,#ff-add-default,#ff-add-description,#ff-add-length,#ff-add-digit,#ff-add-format,#ff-add-check,#ff-add-check-val,#ff-add-check-msg').val('');
        $('#ff-add-required,#ff-add-only').prop('checked', false);
        await refreshFeatureFieldPopupPreservingEdits(featureId);
        await refreshSelectedFeatureDetail(featureId);
    } catch (e) { alert('添加失败: ' + e.message); }
}

/** 弹窗内删除字段 */
async function removeFeatureFieldPopup(featureId, attrId, name) {
    if (!confirm('确认删除字段「' + name + '」？')) return;
    try {
        await apiDel(FEATURE_API + '/' + encodeURIComponent(featureId) + '/nodes/' + encodeURIComponent(attrId));
        await refreshFeatureFieldPopupPreservingEdits(featureId);
        await refreshSelectedFeatureDetail(featureId);
    } catch (e) { alert('删除失败: ' + e.message); }
}

document.addEventListener('click', function(event) {
    var button = event.target.closest('[data-preset-attr-id]');
    if (button) {
        event.stopPropagation();
        editPresetDefault(button, button.dataset.presetAttrId, button.dataset.presetAttrCode);
        return;
    }
    button = event.target.closest('[data-move-attr-id]');
    if (button) {
        event.stopPropagation();
        moveAttr(button.dataset.moveAttrId, button.dataset.attrName, button.dataset.modelId);
        return;
    }
    button = event.target.closest('[data-delete-attr-id]');
    if (button) {
        event.stopPropagation();
        deleteAttr(button.dataset.deleteAttrId, button.dataset.attrName);
        return;
    }
    button = event.target.closest('[data-delete-model-id]');
    if (button) {
        deleteModelConfirm(button.dataset.deleteModelId, button.dataset.modelName);
        return;
    }
    button = event.target.closest('[data-popup-delete-field]');
    if (button) {
        removeFeatureFieldPopup(button.dataset.featureId, button.dataset.popupDeleteField, button.dataset.fieldName);
        return;
    }
    button = event.target.closest('[data-delete-feature-attr]');
    if (button) {
        deleteFeatureAttr(button.dataset.featureId, button.dataset.deleteFeatureAttr, button.dataset.fieldName);
        return;
    }
    button = event.target.closest('[data-delete-feature-id]');
    if (button) deleteFeature(button.dataset.deleteFeatureId, button.dataset.deleteFeatureName);
});

// ====================================================================
// CRUD 操作
// ====================================================================

function showCreateChildForm(parentId, defaultType) {
    var de = $('#detailContent');
    de.html('<div class="ot-detail-header"><div class="breadcrumb"><a href="#" onclick="selectModel(activeModel);return false;">← 返回</a></div><h1>新建子本体</h1><p class="desc">在 <b>' + escHtml(activeModel?.name||parentId) + '</b> 下创建</p></div>' +
        '<div style="max-width:500px;">' +
            '<label>本体编码 <span style="color:#ef4444;">*</span></label><input id="f-code" placeholder="唯一编码" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>名称 <span style="color:#ef4444;">*</span></label><input id="f-name" placeholder="本体名称" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>本体模板 <span style="color:#ef4444;">*</span></label>' + _renderTypeField(defaultType || '', 'previewDomainFields()') +
            '<div id="domain-inherit-preview" style="display:none;margin-bottom:0.6rem;"></div>' +
            '<label>父级关系</label><select id="f-parent-relation-type" style="width:100%;margin-bottom:0.6rem;"><option value="R_CONTAINS">包含</option><option value="R_SUBCLASS_OF">继承</option></select>' +
            '<label>描述</label><input id="f-desc" placeholder="本体描述" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>同义词</label><input id="f-synonym" placeholder="多个同义词用逗号分隔" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>错意词/变体词</label><input id="f-query-variant" placeholder="多个变体词用逗号分隔" style="width:100%;margin-bottom:0.6rem;" />' +
            '<div class="ot-actions"><button class="btn btn-accent" onclick="createChildModel(\'' + parentId + '\')">创建</button><button class="btn" onclick="selectModel(activeModel);return false;">取消</button></div>' +
        '</div>');
}

async function createChildModel(parentId) {
    var code = ($('#f-code').val()||'').trim();
    var name = ($('#f-name').val()||'').trim();
    if (!code || !name) { alert('请填写本体编码和名称'); return; }
    var desc = ($('#f-desc').val()||'').trim();
    var synonymVal = ($('#f-synonym').val()||'').trim();
    var queryVariantVal = ($('#f-query-variant').val()||'').trim();
    var ontol_model_id = $('#f-type').val() || null;
    // 收集预览里修改的默认值（字段 code → 默认值），创建后应用到继承字段
    var presetDefaults = {};
    $('.domain-inherit-defval').each(function() {
        var dc = $(this).data('code');
        var dv = $(this).attr('data-value');
        if (dc) presetDefaults[dc] = dv;
    });
    try {
        await apiPost(API_BASE, {code:code, name:name, ontol_model_id:ontol_model_id, domain_parent_id:parentId, domain_parent_relation_type:$('#f-parent-relation-type').val(), domain_description:desc, domain_synonym:synonymVal, query_variant:queryVariantVal, preset_defaults:presetDefaults, create_user:'admin'});
        await refreshAfterChange();
    } catch(e) { alert('创建失败: ' + e.message); }
}

async function showEditModelForm(modelId) {
    var model = findTreeNode(treeData, modelId) || activeModel;
    if (!model) return;
    var parentVal = model.parent_id || model.domain_parent_id || model.ontol_parent_id || '';
    var parentRelationType = model.domain_parent_relation_type;
    if (parentRelationType !== 'R_SUBCLASS_OF' && parentRelationType !== 'R_CONTAINS') {
        alert('本体资产缺少或包含非法的父级关系类型，请修复数据后重试。');
        return;
    }
    var descVal = model.domain_description || model.ontol_model_desc || model.desc || '';
    // 拉取领域模型扁平列表，父级用下拉框选择
    var domainList = [];
    try { domainList = await apiGet(API_BASE); } catch(e) { domainList = []; }
    var parentOpts = '<option value="">-- 根节点 --</option>' + domainList.filter(function(d) { return d.id !== modelId; }).map(function(d) {
        var sel = d.id === parentVal ? ' selected' : '';
        return '<option value="' + escHtml(d.id) + '"' + sel + '>' + escHtml(d.name) + ' (' + escHtml(d.code) + ')</option>';
    }).join('');
    $('#domainEditOverlay').remove();
    var overlay = $('<div id="domainEditOverlay" class="ot-move-overlay open"></div>');
    overlay.html('<div class="ot-move-box domain-edit-modal" style="overflow-y:auto;">' +
        '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:1rem;">' +
            '<h4 style="margin:0;">编辑本体 - ' + escHtml(model.name || modelId) + '</h4>' +
            '<button type="button" style="background:none;border:none;color:#64748b;font-size:1.65rem;cursor:pointer;line-height:1;padding:0;" onclick="$(\'#domainEditOverlay\').remove()" title="关闭">×</button>' +
        '</div>' +
        '<div>' +
            '<label>本体编码 <span style="color:#ef4444;">*</span></label><input id="f-code" value="' + escHtml(model.code||'') + '" style="width:100%;" />' +
            '<label>名称</label><input id="f-name" value="' + escHtml(model.name||'') + '" style="width:100%;" />' +
            '<label>本体模板</label>' + _renderTypeField(model.ontol_model_id || '', 'confirmSwitchTemplate()') +
            '<label>父级</label><select id="f-parent" style="width:100%;">' + parentOpts + '</select>' +
            '<label>父级关系</label><select id="f-parent-relation-type" style="width:100%;"><option value="R_CONTAINS"' + (parentRelationType === 'R_CONTAINS' ? ' selected' : '') + '>包含</option><option value="R_SUBCLASS_OF"' + (parentRelationType === 'R_SUBCLASS_OF' ? ' selected' : '') + '>继承</option></select>' +
            '<label>描述</label><input id="f-desc" value="' + escHtml(descVal) + '" style="width:100%;" />' +
            '<label>同义词</label><input id="f-synonym" value="' + escHtml(model.synonym||'') + '" placeholder="多个同义词用逗号分隔" style="width:100%;" />' +
            '<label>错意词/变体词</label><input id="f-query-variant" value="' + escHtml(model.query_variant||'') + '" placeholder="多个变体词用逗号分隔" style="width:100%;" />' +
            '<div id="domainEditDetailSections" class="domain-edit-assets"></div>' +
            '<div class="btn-row"><button class="btn btn-accent" onclick="saveEditModel(\'' + modelId + '\')">保存</button><button class="btn" onclick="$(\'#domainEditOverlay\').remove()">取消</button></div>' +
        '</div></div>');
    overlay.on('click', function(event) {
        if (event.target === overlay[0]) overlay.remove();
    });
    $('body').append(overlay);

    // 字段卡片直接复用详情页现有的渲染结果，确保字段信息与操作入口完全一致。
    var $detailSections = $('#detailContent .ot-section').not('#featureOntoSection').clone();
    $detailSections.find('[id]').removeAttr('id');
    $('#domainEditDetailSections').append($detailSections);
    // 全选属于批量操作，放在「自定义字段」标题行，不能占用字段卡片网格。
    $('#domainEditDetailSections .ot-section').each(function () {
        var $section = $(this);
        var $selectAll = $section.children('.ot-attr-list').children('.ot-attr-select-all');
        var $heading = $section.children('h3');
        var $batchDelete = $heading.find('button[onclick^="batchDeleteAttrs"]');
        if ($selectAll.length && $batchDelete.length) $selectAll.insertBefore($batchDelete);
        else if ($selectAll.length) $heading.append($selectAll);
    });
    // 详情标题中的新增字段操作也放入弹框，字段管理入口与详情页保持一致。
    $('#domainEditDetailSections').prepend(
        '<div class="ot-section domain-edit-field-toolbar">' +
            '<h3><span class="dot"></span> 字段编辑 <button class="btn btn-accent" onclick="openDomainAttrCreateOverlay(\'' + modelId + '\')" style="font-size:0.7rem;padding:0.15rem 0.5rem;margin-left:0.6rem;">＋ 添加字段</button></h3>' +
        '</div>'
    );
    $('#domainEditDetailSections').append(
        '<div class="ot-section" id="domainEditFeatureOntoSection">' +
            '<h3><span class="dot"></span> 特征本体 <button class="btn btn-accent" onclick="showCreateFeatureForm(\'' + modelId + '\')" style="font-size:0.7rem;padding:0.15rem 0.5rem;margin-left:0.6rem;">＋ 新建</button></h3>' +
            '<div id="domainEditFeatureOntoList" class="domain-edit-feature-list" style="font-size:0.82rem;overflow-x:auto;">加载中...</div>' +
        '</div>'
    );
    loadFeatureOntos(modelId, 'domainEditFeatureOntoList');
}

/** 在实体编辑弹框内打开字段创建窗，不切走右侧详情页。 */
function openDomainAttrCreateOverlay(modelId) {
    $('#domainAttrCreateOverlay').remove();
    var overlay = $('<div id="domainAttrCreateOverlay" class="ot-move-overlay open" role="dialog" aria-modal="true" aria-label="添加字段"></div>');
    overlay.html('<div class="ot-move-box domain-edit-modal domain-attr-create-modal" style="overflow-y:auto;">' +
        '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:1rem;">' +
            '<h4 style="margin:0;">添加字段</h4>' +
            '<button type="button" style="background:none;border:none;color:#64748b;font-size:1.65rem;cursor:pointer;line-height:1;padding:0;" onclick="$(\'#domainAttrCreateOverlay\').remove()" aria-label="关闭" title="关闭">×</button>' +
        '</div>' +
        '<label>字段编码 <span style="color:#ef4444;">*</span></label><input id="dea-code" placeholder="唯一编码" />' +
        '<label>字段名称 <span style="color:#ef4444;">*</span></label><input id="dea-name" placeholder="字段名称" />' +
        '<div class="domain-attr-create-grid">' +
            '<div><label>数据类型</label><select id="dea-dtype"><option value="00">00 — 文本</option><option value="01">01 — 整数</option><option value="02">02 — 浮点数</option><option value="03">03 — 日期</option><option value="04">04 — 日期时间</option><option value="05">05 — JSON</option></select></div>' +
            '<div><label>长度</label><input id="dea-len" placeholder="如 100" /></div>' +
            '<div><label>小数位</label><input id="dea-digit" placeholder="如 2" /></div>' +
        '</div>' +
        '<div class="domain-attr-create-grid two-columns">' +
            '<div><label>必填</label><select id="dea-req"><option value="0">否</option><option value="1">是</option></select></div>' +
            '<div><label>唯一</label><select id="dea-uniq"><option value="0">否</option><option value="1">是</option></select></div>' +
        '</div>' +
        '<label>默认值</label><input id="dea-defval" placeholder="默认值" />' +
        '<label>数据格式</label><input id="dea-format" placeholder="如 JSON、XML、CSV" />' +
        '<label>字段描述</label><input id="dea-desc" placeholder="字段用途" />' +
        '<label>检查规则</label><input id="dea-check" placeholder="字段检查规则（DSL 表达式）" />' +
        '<label>检查返回值</label><input id="dea-check-val" placeholder="字段检查返回值" />' +
        '<label>检查返回内容</label><input id="dea-check-msg" placeholder="字段检查返回内容" />' +
        '<div class="btn-row"><button class="btn btn-accent" onclick="createDomainAttrFromEdit(\'' + modelId + '\')">创建</button><button class="btn" onclick="$(\'#domainAttrCreateOverlay\').remove()">取消</button></div>' +
    '</div>');
    overlay.on('click', function(event) { if (event.target === overlay[0]) overlay.remove(); });
    $('#domainEditOverlay').append(overlay);
    $('#dea-code').trigger('focus');
}

function captureDomainEditDraft() {
    return {
        code: $('#f-code').val(), name: $('#f-name').val(), type: $('#f-type').val(), parent: $('#f-parent').val(), parentRelationType: $('#f-parent-relation-type').val(),
        desc: $('#f-desc').val(), synonym: $('#f-synonym').val(), queryVariant: $('#f-query-variant').val(),
    };
}

function restoreDomainEditDraft(draft) {
    $('#f-code').val(draft.code);
    $('#f-name').val(draft.name);
    $('#f-type').val(draft.type);
    $('#f-parent').val(draft.parent);
    $('#f-parent-relation-type').val(draft.parentRelationType);
    $('#f-desc').val(draft.desc);
    $('#f-synonym').val(draft.synonym);
    $('#f-query-variant').val(draft.queryVariant);
}

/** 创建后仅重绘当前编辑弹框的字段区，不丢弃用户尚未保存的实体修改。 */
async function refreshDomainEditFields(modelId, draft) {
    var fieldsData = await apiGet(API_BASE + '/' + encodeURIComponent(modelId) + '/inherited-fields');
    if (!activeModel || activeModel.id !== modelId) return;
    activeModel.attributes = (fieldsData.fields || []).map(function(f) {
        return {
            id: f.id, code: f.code, name: f.name || f.code,
            attr_data_type: f.data_type || '00', attr_length: f.length || null,
            attr_required: f.required || '0', attr_is_only: '0',
            attr_default_value: f.default || '', attr_format: f.format || '0',
            attr_desc: f.desc || '', attr_is_system: f.is_system || '0',
        };
    });
    renderDetail(activeModel);
    await showEditModelForm(modelId);
    restoreDomainEditDraft(draft);
}

async function createDomainAttrFromEdit(modelId) {
    var code = ($('#dea-code').val() || '').trim();
    var name = ($('#dea-name').val() || '').trim();
    if (!code || !name) { alert('请填写字段编码和名称'); return; }
    if (code.startsWith('ontoL_')) { alert('ontoL_ 前缀保留给系统预设字段'); return; }
    var existingAttrs = activeModel?.attributes || [];
    if (existingAttrs.some(function(attr) { return attr.name === name; })) { alert('字段名已存在'); return; }
    if (existingAttrs.some(function(attr) { return attr.code === code; })) { alert('字段编码已存在'); return; }
    var draft = captureDomainEditDraft();
    try {
        await apiPost(API_BASE + '/' + encodeURIComponent(modelId) + '/attrs', {
            id: 'placeholder', ontol_model_id: modelId, name: name, code: code,
            attr_data_type: $('#dea-dtype').val() || '00',
            attr_length: ($('#dea-len').val() || '').trim() || null,
            attr_digit: ($('#dea-digit').val() || '').trim() || null,
            attr_required: $('#dea-req').val() || '0',
            attr_is_only: $('#dea-uniq').val() || '0',
            attr_default_value: ($('#dea-defval').val() || '').trim() || null,
            attr_format: ($('#dea-format').val() || '').trim() || '0',
            attr_desc: ($('#dea-desc').val() || '').trim() || null,
            check: ($('#dea-check').val() || '').trim() || null,
            check_val: ($('#dea-check-val').val() || '').trim() || null,
            check_msg: ($('#dea-check-msg').val() || '').trim() || null,
            attr_is_system: '0', create_user: 'admin',
        });
        $('#domainAttrCreateOverlay').remove();
        await refreshDomainEditFields(modelId, draft);
        showToast('字段已添加');
    } catch (e) { alert('创建失败: ' + e.message); }
}

async function saveEditModel(modelId) {
    // 待保存的领域模板字段（每个变量独立绑定一个字段，不复用）
    var data = {update_user:'admin'};
    var codeVal = ($('#f-code').val() || '').trim(); if (codeVal) data.code = codeVal;
    var nameVal = ($('#f-name').val() || '').trim(); if (nameVal) data.name = nameVal;
    var ontolModelId = ($('#f-type').val() || '').trim() || null;
    if (ontolModelId) data.ontol_model_id = ontolModelId;
    // 切换本体模板后，标记清空旧预设字段重新继承
    if (window._resyncPresetFields) {
        data.resync_preset_fields = true;
        window._resyncPresetFields = false;
    }
    data.domain_parent_id = ($('#f-parent').val() || '').trim();
    data.domain_parent_relation_type = $('#f-parent-relation-type').val();
    data.domain_description = ($('#f-desc').val() || '').trim();
    data.domain_synonym = ($('#f-synonym').val() || '').trim();
    data.query_variant = ($('#f-query-variant').val() || '').trim();
    try {
        await apiPut(API_BASE + '/' + encodeURIComponent(modelId), data);
        $('#domainEditOverlay').remove();
        await refreshAfterChange();
    } catch(e) { alert('保存失败: ' + e.message); }
}

function deleteModelConfirm(modelId, name) {
    if (!confirm('确定删除本体 "' + name + '" (' + modelId + ') 吗？')) return;
    apiDel(API_BASE + '/' + encodeURIComponent(modelId) + '?soft=true').then(async function() {
        if (activeModel?.id === modelId) resetSelection();
        await refreshAfterChange();
    }).catch(function(e) { alert('删除失败: ' + e.message); });
}

function showCreateAttrForm(modelId) {
    $('#detailContent').html('<div class="ot-detail-header"><div class="breadcrumb"><a href="#" onclick="selectModel(activeModel);return false;">← 返回</a></div><h1>添加字段</h1><p class="desc">为 <b>' + escHtml(activeModel?.name||modelId) + '</b> 添加自定义属性字段</p></div>' +
        '<div style="max-width:500px;">' +
            '<label>字段编码 <span style="color:#ef4444;">*</span></label><input id="a-code" placeholder="唯一编码" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>字段名称 <span style="color:#ef4444;">*</span></label><input id="a-name" placeholder="字段名称" style="width:100%;margin-bottom:0.6rem;" />' +
            '<div style="display:flex;gap:0.5rem;">' +
                '<div style="flex:1;"><label>数据类型</label><select id="a-dtype" style="width:100%;margin-bottom:0.6rem;"><option value="00">00 — 文本</option><option value="01">01 — 整数</option><option value="02">02 — 浮点数</option><option value="03">03 — 日期</option><option value="04">04 — 日期时间</option><option value="05">05 — JSON</option></select></div>' +
                '<div style="flex:1;"><label>长度</label><input id="a-len" placeholder="如 100" style="width:100%;margin-bottom:0.6rem;" /></div>' +
                '<div style="flex:1;"><label>小数位</label><input id="a-digit" placeholder="如 2" style="width:100%;margin-bottom:0.6rem;" /></div>' +
            '</div>' +
            '<div style="display:flex;gap:0.5rem;"><div style="flex:1;"><label>必填</label><select id="a-req" style="width:100%;margin-bottom:0.6rem;"><option value="0">否</option><option value="1">是</option></select></div><div style="flex:1;"><label>唯一</label><select id="a-uniq" style="width:100%;margin-bottom:0.6rem;"><option value="0">否</option><option value="1">是</option></select></div></div>' +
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
    var code = ($('#a-code').val()||'').trim();
    var name = ($('#a-name').val()||'').trim();
    if (!code || !name) { alert('请填写字段编码和名称'); return; }
    if (code.startsWith('ontoL_')) { alert('ontoL_ 前缀保留给系统预设字段'); return; }
    var existingAttrs = activeModel?.attributes || [];
    if (existingAttrs.find(function(a) { return a.name === name; })) { alert('字段名已存在'); return; }
    if (existingAttrs.find(function(a) { return a.code === code; })) { alert('字段编码已存在'); return; }
    try {
        await apiPost(API_BASE + '/' + encodeURIComponent(modelId) + '/attrs', {
            id:'placeholder', ontol_model_id:modelId, name:name, code:code,
            attr_data_type: $('#a-dtype').val()||'00',
            attr_length: ($('#a-len').val()||'').trim()||null,
            attr_digit: ($('#a-digit').val()||'').trim()||null,
            attr_required: $('#a-req').val()||'0',
            attr_is_only: $('#a-uniq').val()||'0',
            attr_default_value: ($('#a-defval').val()||'').trim()||null,
            attr_format: ($('#a-format').val()||'').trim()||'0',
            attr_desc: ($('#a-desc').val()||'').trim()||null,
            check: ($('#a-check').val()||'').trim()||null,
            check_val: ($('#a-check-val').val()||'').trim()||null,
            check_msg: ($('#a-check-msg').val()||'').trim()||null,
            attr_is_system:'0', create_user:'admin',
        });
        await refreshAfterChange();
    } catch(e) { alert('创建失败: ' + e.message); }
}

async function editAttr(attrId) {
    if (!activeModel) return;
    var attr = (activeModel.attributes || []).find(function(a) { return a.id === attrId; });
    if (!attr) {
        try { var m = await apiGet(ONTO_API + '/' + encodeURIComponent(activeModel.id) + '?with_attrs=true'); attr = (m.attributes||[]).find(function(a) { return a.id === attrId; }); } catch(e) { alert('获取失败'); return; }
    }
    if (!attr) { alert('未找到字段'); return; }
    $('#domainEditOverlay').remove();
    var mId = activeModel.id;
    $('#detailContent').html('<div class="ot-detail-header"><div class="breadcrumb"><a href="#" onclick="selectModel(activeModel);return false;">← 返回模型</a> / <span>编辑字段</span> / <span>' + escHtml(attr.name) + '</span></div><h1>编辑字段</h1><p class="desc">所属: <b>' + escHtml(activeModel.name) + '</b></p></div>' +
        '<div style="max-width:560px;">' +
            '<label>名称</label><input id="ea-name" value="' + escHtml(attr.name||'') + '" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>编码</label><input id="ea-code" value="' + escHtml(attr.code||'') + '" style="width:100%;margin-bottom:0.6rem;" />' +
            '<div style="display:flex;gap:0.5rem;">' +
                '<div style="flex:1;"><label>类型</label><select id="ea-dtype" style="width:100%;margin-bottom:0.6rem;"><option value="00" ' + (attr.attr_data_type==='00'?'selected':'') + '>00 — 文本</option><option value="01" ' + (attr.attr_data_type==='01'?'selected':'') + '>01 — 整数</option><option value="02" ' + (attr.attr_data_type==='02'?'selected':'') + '>02 — 浮点数</option><option value="03" ' + (attr.attr_data_type==='03'?'selected':'') + '>03 — 日期</option><option value="04" ' + (attr.attr_data_type==='04'?'selected':'') + '>04 — 日期时间</option><option value="05" ' + (attr.attr_data_type==='05'?'selected':'') + '>05 — JSON</option></select></div>' +
                '<div style="flex:1;"><label>长度</label><input id="ea-len" value="' + escHtml(attr.attr_length||'') + '" style="width:100%;margin-bottom:0.6rem;" /></div>' +
                '<div style="flex:1;"><label>小数位</label><input id="ea-digit" value="' + escHtml(attr.attr_digit||'') + '" style="width:100%;margin-bottom:0.6rem;" /></div>' +
            '</div>' +
            '<div style="display:flex;gap:0.5rem;"><div style="flex:1;"><label>必填</label><select id="ea-req" style="width:100%;margin-bottom:0.6rem;"><option value="0" ' + (attr.attr_required==='0'?'selected':'') + '>否</option><option value="1" ' + (attr.attr_required==='1'?'selected':'') + '>是</option></select></div><div style="flex:1;"><label>唯一</label><select id="ea-uniq" style="width:100%;margin-bottom:0.6rem;"><option value="0" ' + (attr.attr_is_only==='0'?'selected':'') + '>否</option><option value="1" ' + (attr.attr_is_only==='1'?'selected':'') + '>是</option></select></div></div>' +
            '<label>默认值</label><textarea id="ea-defval" rows="2" style="width:100%;margin-bottom:0.6rem;">' + escHtml(attr.attr_default_value||'') + '</textarea>' +
            '<label>数据格式</label><input id="ea-format" value="' + escHtml(attr.attr_format||'0') + '" placeholder="如 JSON, XML, CSV" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>描述</label><input id="ea-desc" value="' + escHtml(attr.attr_desc||'') + '" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>检查规则</label><input id="ea-check" value="' + escHtml(attr.check||'') + '" placeholder="字段检查规则（DSL 表达式）" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>检查返回值</label><input id="ea-check-val" value="' + escHtml(attr.check_val||'') + '" placeholder="字段检查返回值" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>检查返回内容</label><input id="ea-check-msg" value="' + escHtml(attr.check_msg||'') + '" placeholder="字段检查返回内容" style="width:100%;margin-bottom:0.6rem;" />' +
            '<div class="ot-actions"><button class="btn btn-accent" onclick="saveEditAttr(\'' + attrId + '\')">💾 保存</button><button class="btn" onclick="selectModel(activeModel)">取消</button>' +
                '<button class="btn" type="button" data-delete-attr-id="' + escHtml(attrId) + '" data-attr-name="' + escHtml(attr.name) + '" style="border-color:#ef4444;color:#ef4444;margin-left:auto;">🗑 删除</button></div>' +
        '</div>');
    $('#mainPanel').scrollTop = 0;
}

// 预设字段编辑器由本体模板的 attr_format 声明；资产页不识别具体字段编码。
var PRESET_FIELD_EDITORS = {
    dynamic_source: openJsonObjectPresetEditor,
    api_dynamic_source: openJsonObjectPresetEditor,
};

/** 预设字段（继承字段）默认值编辑入口。 */
function editPresetDefault(tdEl, attrId, attrCode) {
    var field = (activeModel && activeModel.attributes || []).find(function(attr) {
        return attr.id === attrId || attr.code === attrCode;
    });
    var editor = field && PRESET_FIELD_EDITORS[field.attr_format];
    if (editor) {
        editor(field);
        return;
    }
    var $td = $(tdEl);
    var current = $td.text().trim();
    var $input = $('<input type="text" style="width:100%;padding:0.2rem;" />').val(current === '—' ? '' : current);
    $td.empty().append($input);
    $input.focus();
    function save() {
        var newVal = $input.val().trim();
        $td.text(newVal || '—');
        apiPut(API_BASE + '/' + encodeURIComponent(activeModel.id) + '/preset-fields/' + encodeURIComponent(attrCode), { default: newVal })
            .then(function() { showToast('默认值已更新'); })
            .catch(function(e) { alert('更新失败: ' + e.message); refreshAfterChange(); });
    }
    $input.on('blur', save);
    $input.on('keydown', function(e) { if (e.key === 'Enter') { $input.blur(); } });
}

/** 用于模板声明为 JSON 对象的预设字段编辑器。 */
function openJsonObjectPresetEditor(field) {
    if (!activeModel || !activeModel.id) return;
    $('#presetJsonEditor').remove();
    var overlay = $('<div id="presetJsonEditor" role="dialog" aria-modal="true" aria-labelledby="presetJsonEditorTitle" style="position:fixed;inset:0;z-index:600;background:rgba(0,0,0,0.62);display:flex;align-items:center;justify-content:center;padding:1rem;"></div>');
    var panel = $('<div style="width:min(760px,100%);max-height:calc(100vh - 2rem);overflow:auto;background:var(--bg-modal);border:1px solid var(--border-glow);border-radius:6px;padding:1rem;box-shadow:0 8px 40px rgba(0,0,0,0.5);"></div>');
    var heading = $('<h3 id="presetJsonEditorTitle" style="margin:0 0 0.35rem;color:var(--text);font-size:1rem;"></h3>').text('编辑默认值：' + (field.name || field.code));
    var help = $('<p style="margin:0 0 0.75rem;color:var(--text-dim);font-size:0.78rem;line-height:1.5;">该字段由本体模板定义为 JSON 对象。保存前会校验格式。</p>');
    var input = $('<textarea spellcheck="false" style="display:block;box-sizing:border-box;width:100%;min-height:300px;resize:vertical;background:var(--bg-input);border:1px solid var(--border);border-radius:4px;color:var(--text);font:0.78rem/1.5 Consolas,Monaco,monospace;padding:0.65rem;"></textarea>').attr('aria-label', (field.name || field.code) + ' JSON');
    var apiSelect = null;
    if (field.attr_format === 'api_dynamic_source') {
        help.text('选择已配置的动态接口，并设置参数、字段映射及多实例选项。');
        apiSelect = $('<select aria-label="动态接口" style="display:block;width:100%;margin-bottom:0.75rem;"><option value="">选择动态接口</option></select>');
        apiGet('/api/v1/dynamic-apis').then(function(apis) {
            var configured;
            try { configured = JSON.parse(input.val() || '{}').api_source || {}; } catch (_) { configured = {}; }
            (Array.isArray(apis) ? apis : []).forEach(function(api) {
                if (!api.code) return;
                apiSelect.append($('<option></option>').val(api.code).text((api.name || api.code) + ' (' + api.code + ')').attr('data-api-name', api.name || ''));
            });
            apiSelect.val(configured.api_code || '');
        }).catch(function() { apiSelect.append($('<option disabled>接口列表加载失败</option>')); });
        apiSelect.on('change', function() {
            var config;
            try { config = JSON.parse(input.val() || '{}'); } catch (_) { config = {}; }
            config.api_source = config.api_source || {};
            config.api_source.api_code = apiSelect.val() || '';
            config.api_source.api_name = apiSelect.find('option:selected').attr('data-api-name') || '';
            if (!config.props) config.props = {};
            if (!config.multi_instance) config.multi_instance = { multi: 'false', follow: 'false' };
            input.val(JSON.stringify(config, null, 2));
        });
    }
    var actions = $('<div style="display:flex;justify-content:flex-end;gap:0.5rem;margin-top:0.75rem;"></div>');
    var cancel = $('<button type="button" class="btn">取消</button>');
    var save = $('<button type="button" class="btn btn-accent">保存</button>');
    input.val(field.attr_default_value || '');
    actions.append(cancel, save);
    panel.append(heading, help);
    if (apiSelect) panel.append(apiSelect);
    panel.append(input, actions);
    overlay.append(panel);
    $('body').append(overlay);

    function close() { overlay.remove(); }
    async function persist() {
        var value = input.val().trim();
        if (value) {
            try {
                var parsed = JSON.parse(value);
                if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object') {
                    throw new Error('配置必须是 JSON 对象');
                }
                if (field.attr_format === 'api_dynamic_source' &&
                    (!parsed.api_source || !parsed.api_source.api_code)) {
                    throw new Error('请选择动态接口');
                }
                value = JSON.stringify(parsed);
            } catch (error) {
                alert('默认值必须是有效的 JSON 对象：' + error.message);
                input.focus();
                return;
            }
        }
        save.prop('disabled', true).text('保存中...');
        try {
            await apiPut(API_BASE + '/' + encodeURIComponent(activeModel.id) + '/preset-fields/' + encodeURIComponent(field.code), { default: value });
            close();
            showToast((field.name || field.code) + '已更新');
            await refreshAfterChange();
        } catch (error) {
            alert('更新失败: ' + error.message);
            save.prop('disabled', false).text('保存');
        }
    }

    cancel.on('click', close);
    save.on('click', persist);
    overlay.on('click', function(event) { if (event.target === overlay[0]) close(); });
    input.on('keydown', function(event) {
        if (event.key === 'Escape') close();
        if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
            event.preventDefault();
            persist();
        }
    });
    input.trigger('focus');
}

async function saveEditAttr(attrId) {
    var data = {};
    var name = ($('#ea-name').val()||'').trim(); if (name) data.name = name;
    var code = ($('#ea-code').val()||'').trim(); if (code) data.code = code;
    data.attr_data_type = $('#ea-dtype').val();
    data.attr_length = ($('#ea-len').val()||'').trim() || null;
    data.attr_digit = ($('#ea-digit').val()||'').trim() || null;
    data.attr_required = $('#ea-req').val();
    data.attr_is_only = $('#ea-uniq').val();
    data.attr_default_value = ($('#ea-defval').val()||'').trim() || null;
    data.attr_format = ($('#ea-format').val()||'').trim() || '0';
    data.attr_desc = ($('#ea-desc').val()||'').trim() || null;
    data.check = ($('#ea-check').val()||'').trim() || null;
    data.check_val = ($('#ea-check-val').val()||'').trim() || null;
    data.check_msg = ($('#ea-check-msg').val()||'').trim() || null;
    try { await apiPut(API_BASE + '/' + encodeURIComponent(activeModel.id) + '/attrs/' + encodeURIComponent(attrId), data); await refreshAfterChange(); }
    catch(e) { alert('保存失败: ' + e.message); }
}

async function deleteAttr(attrId, name) {
    var attrs = activeModel?.attributes || [];
    if (isPresetField(attrs.find(function(a) { return a.id === attrId; }) || {})) { alert('系统预设字段不可删除'); return; }
    if (!confirm('确定删除字段 "' + name + '" 吗？')) return;
    try { await apiDel(API_BASE + '/' + encodeURIComponent(activeModel.id) + '/attrs/' + encodeURIComponent(attrId) + '?soft=true'); await refreshAfterChange(); }
    catch(e) { alert('删除失败: ' + e.message); }
}

// [FEAT] 全选/取消复选框
function toggleAllAttrs(masterCb, modelId) {
    var root = masterCb.closest('#domainEditOverlay') || document;
    var cbs = root.querySelectorAll('.attr-check-' + modelId);
    for (var i = 0; i < cbs.length; i++) { cbs[i].checked = masterCb.checked; }
}

// [FEAT] 批量删除选中字段
async function batchDeleteAttrs(modelId, actionEl) {
    var root = (actionEl && actionEl.closest('#domainEditOverlay')) || document;
    var cbs = root.querySelectorAll('.attr-check-' + modelId + ':checked');
    if (cbs.length === 0) { alert('请先勾选要删除的字段'); return; }
    var ids = [];
    for (var i = 0; i < cbs.length; i++) { ids.push(cbs[i].value); }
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

/** 编辑实体时查看字段详情，使用子弹框保留实体编辑上下文。 */
function openDomainAttrDetailOverlay(attr) {
    $('#domainAttrDetailOverlay').remove();
    var dtype = DATA_TYPE_LABEL[attr.attr_data_type] || attr.attr_data_type || '—';
    var item = function(label, value) {
        return '<div class="domain-attr-detail-item"><span>' + label + '</span><strong>' + escHtml(value || '—') + '</strong></div>';
    };
    var overlay = $('<div id="domainAttrDetailOverlay" class="ot-move-overlay open" role="dialog" aria-modal="true" aria-label="字段详情"></div>');
    overlay.html('<div class="ot-move-box domain-edit-modal domain-attr-detail-modal" style="overflow-y:auto;">' +
        '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:1rem;">' +
            '<h4 style="margin:0;">字段详情</h4>' +
            '<button id="domainAttrDetailClose" type="button" style="background:none;border:none;color:#64748b;font-size:1.65rem;cursor:pointer;line-height:1;padding:0;" onclick="$(\'#domainAttrDetailOverlay\').remove()" aria-label="关闭" title="关闭">×</button>' +
        '</div>' +
        '<div class="domain-attr-detail-title"><code>' + escHtml(attr.code) + '</code><strong>' + escHtml(attr.name) + '</strong><span>' + (isPresetField(attr) ? '系统预设' : '自定义') + '</span></div>' +
        '<div class="domain-attr-detail-grid">' +
            item('类型', dtype) + item('长度', attr.attr_length) + item('小数位', attr.attr_digit) +
            item('必填', REQ_FLAG_LABEL[attr.attr_required] || attr.attr_required) + item('唯一', UNIQ_FLAG_LABEL[attr.attr_is_only] || attr.attr_is_only) +
            item('默认值', attr.attr_default_value) + item('格式', attr.attr_format) + item('描述', attr.attr_desc) +
            item('检查规则', attr.check) + item('检查返回值', attr.check_val) + item('检查返回内容', attr.check_msg) +
        '</div>' +
        '<div class="btn-row"><button class="btn" onclick="$(\'#domainAttrDetailOverlay\').remove()">关闭</button></div>' +
    '</div>');
    overlay.on('click', function(event) { if (event.target === overlay[0]) overlay.remove(); });
    $('#domainEditOverlay').append(overlay);
    $('#domainAttrDetailClose').trigger('focus');
}

async function showAttrDetail(attrId, modelId) {
    var attr = (activeModel?.attributes || []).find(function(a) { return a.id === attrId; });
    var model = activeModel;
    if (!attr) {
        try { var m = await apiGet(ONTO_API + '/' + encodeURIComponent(modelId) + '?with_attrs=true'); model = m; attr = (m.attributes||[]).find(function(a) { return a.id === attrId; }); } catch(e) { alert('获取失败'); return; }
    }
    if (!attr) { alert('未找到字段'); return; }
    if ($('#domainEditOverlay').length) {
        openDomainAttrDetailOverlay(attr);
        return;
    }
    $('#domainEditOverlay').remove();
    var dtype = DATA_TYPE_LABEL[attr.attr_data_type] || attr.attr_data_type;
    var dsFlagMap = {'0':'数据字典','1':'主数据模型','2':'系统表单'};
    $('#detailContent').html('<div class="ot-detail-header">' +
            '<div class="breadcrumb"><a href="#" onclick="selectModel(activeModel||{id:\'' + modelId + '\'});return false;">← 返回模型</a> / <span>字段详情</span></div>' +
            '<div style="display:flex;align-items:center;gap:0.8rem;"><h1 style="margin-bottom:0;"><code>' + escHtml(attr.code) + '</code></h1><span class="ot-tag">' + (isPresetField(attr)?'🔒 系统预设':'✏️ 自定义') + '</span><span class="ot-tag" style="color:#22c55e;">' + dtype + '</span></div>' +
            '<p class="desc">' + escHtml(attr.name) + ' — ' + escHtml(attr.attr_desc||'暂无描述') + '</p>' +
            '<div class="meta-tags"><span class="ot-tag">所属: ' + escHtml(model?.name||'') + '</span><span class="ot-tag">创建: ' + (attr.create_time||'').substring(0,19) + '</span></div>' +
            '<div class="ot-actions">' + (!isPresetField(attr) ? '<button class="btn btn-accent" onclick="editAttr(\'' + attrId + '\')">✏ 编辑</button>' : '') + '<button class="btn" onclick="selectModel(activeModel||{id:\'' + modelId + '\'})">← 返回</button></div>' +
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
    $('#mainPanel').scrollTop = 0;
}

function moveAttr(attrId, attrName, fromModelId) {
    var targets = treeData.filter(function(n) { return n.id !== fromModelId && n.delete_flag !== '1'; });
    var options = targets.map(function(n) { return '<option value="' + n.id + '">' + escHtml(n.name) + ' (' + escHtml(n.ontol_data_type||'') + ')</option>'; }).join('');
    if (!options) { alert('没有可移入的本体'); return; }
    var overlay = $('<div>'); overlay.addClass('ot-move-overlay open');
    overlay.html('<div class="ot-move-box"><h4>📦 移动字段: "' + escHtml(attrName) + '"</h4><label style="font-size:0.75rem;color:var(--text-dim);">目标本体</label><select id="moveTarget" size="8">' + options + '</select><div class="btn-row"><button class="btn" onclick="this.closest(\'.ot-move-overlay\').remove()">取消</button><button class="btn btn-accent" id="confirmMoveBtn">移动</button></div></div>');
    $('body').append(overlay);
    $('#confirmMoveBtn').on('click', async function() {
        var tid = $('#moveTarget').val();
        if (!tid) return;
        try { await apiPut(API_BASE + '/' + encodeURIComponent(fromModelId) + '/attrs/' + encodeURIComponent(attrId), {ontol_model_id:tid}); overlay.remove(); showToast('已移动'); await refreshAfterChange(); }
        catch(e) { alert('移动失败: ' + e.message); }
    });
}

async function moveModel(modelId, modelName) {
    var fullTree; try { fullTree = await apiGet(ONTO_API + '/tree?attr_mapping=01'); } catch(e) { fullTree = treeData; }
    var childIds = new Set(); childIds.add(modelId);
    // domain_model 树用 domain_parent_id
    (function collect(pid) { fullTree.filter(function(n) { return (n.domain_parent_id||n.parent_id) === pid && n.delete_flag !== '1'; }).forEach(function(c) { childIds.add(c.id); collect(c.id); }); })(modelId);
    var selId = '';
    function tHTML(pid, lvl) {
        return fullTree.filter(function(n) { return (n.domain_parent_id||n.parent_id) === (pid||null) && n.delete_flag !== '1'; }).map(function(n) {
            var blocked = childIds.has(n.id);
            return '<div class="mtree-item lvl' + Math.min(lvl,3) + (blocked?' current':'') + '" data-id="' + n.id + '"' + (blocked?' title="不能移到自身或子孙"':'') + '><span class="micon">' + (blocked?'🚫':'📄') + '</span><span>' + escHtml(n.name) + ' <span style="color:var(--text-dim);font-size:0.7rem;">' + escHtml(n.typeCode||'') + '</span></span></div>' + tHTML(n.id, lvl+1);
        }).join('');
    }
    var overlay = $('<div>'); overlay.addClass('ot-move-overlay open');
    overlay.html('<div class="ot-move-box"><h4>↗ 移动 "' + escHtml(modelName) + '" 到...</h4><div class="ot-move-tree"><div class="mtree-item lvl0" data-id=""><span class="micon">📁</span><span><b>根节点</b></span></div>' + tHTML(null,0) + '</div><label for="moveModelRelationType" style="font-size:0.75rem;color:var(--text-dim);">父级关系</label><select id="moveModelRelationType" aria-label="父级关系"><option value="" selected disabled>请选择关系类型</option><option value="R_CONTAINS">包含</option><option value="R_SUBCLASS_OF">继承</option></select><div class="btn-row"><button class="btn" onclick="this.closest(\'.ot-move-overlay\').remove()">取消</button><button class="btn btn-accent" id="confirmMoveModelBtn">移动</button></div></div>');
    $('body').append(overlay);
    overlay.find('.mtree-item:not(.current)').forEach(function(el) { $(el).on('click', function() { selId = el.dataset.id; overlay.find('.mtree-item:not(.current)').forEach(function(x) { $(x).removeClass('selected'); }); $(el).addClass('selected'); }); });
    $('#confirmMoveModelBtn').on('click', async function() {
        if (selId === undefined) { alert('请选择目标'); return; }
        var relationType = $('#moveModelRelationType').val();
        if (!relationType) { alert('请选择父级关系'); return; }
        try { await apiPut(API_BASE + '/' + encodeURIComponent(modelId), {domain_parent_id: selId||null, domain_parent_relation_type:relationType, update_user:'admin'}); overlay.remove(); await refreshAfterChange(); }
        catch(e) { alert('移动失败: ' + e.message); }
    });
}

function showToast(msg) {
    var t = $('<div>');
    t.attr('style', 'position:fixed;top:80px;right:1.5rem;padding:0.6rem 1rem;border-radius:8px;font-size:0.82rem;z-index:999;background:rgba(34,197,94,0.2);border:1px solid rgba(34,197,94,0.4);color:#22c55e;');
    t.text(msg); $('body').append(t);
    setTimeout(function() { t.css('opacity', '0');t.css('transition', 'opacity 0.3s'); },2000);
    setTimeout(function() { t.remove(); },2500);
}

// ====================================================================
// 根节点创建
// ====================================================================

function showCreateRootForm() {
    if (window.openDomainInspector) window.openDomainInspector();
    $('#emptyState').hide();
    $('#detailContent').show();
    $('#detailContent').html('<div class="ot-detail-header"><h1>新建根本体</h1><p class="desc">创建顶级领域模板（无父级）</p></div>' +
        '<div style="max-width:500px);">' +
            '<label>本体编码 <span style="color:#ef4444;">*</span></label><input id="f-code" placeholder="唯一编码" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>名称 <span style="color:#ef4444;">*</span></label><input id="f-name" placeholder="本体名称" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>本体模板 <span style="color:#ef4444;">*</span></label>' + _renderTypeField('', 'previewDomainFields()') +
            '<div id="domain-inherit-preview" style="display:none;margin-bottom:0.6rem;"></div>' +
            '<label>描述</label><input id="f-desc" placeholder="本体描述" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>同义词</label><input id="f-synonym" placeholder="多个同义词用逗号分隔" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>错意词/变体词</label><input id="f-query-variant" placeholder="多个变体词用逗号分隔" style="width:100%;margin-bottom:0.6rem;" />' +
            '<div class="ot-actions"><button class="btn btn-accent" onclick="createRootModel()">创建</button><button class="btn" onclick="resetSelection()">取消</button></div>' +
        '</div>');
    $('#mainPanel').scrollTop = 0;
}

async function createRootModel() {
    var code = ($('#f-code').val()||'').trim();
    var name = ($('#f-name').val()||'').trim();
    if (!code || !name) { alert('请填写本体编码和名称'); return; }
    var desc = ($('#f-desc').val()||'').trim();
    var synonymVal = ($('#f-synonym').val()||'').trim();
    var queryVariantVal = ($('#f-query-variant').val()||'').trim();
    var ontol_model_id = $('#f-type').val() || null;
    // 收集预览里修改的默认值（字段 code → 默认值），创建后应用到继承字段
    var presetDefaults = {};
    $('.domain-inherit-defval').each(function() {
        var dc = $(this).data('code');
        var dv = $(this).attr('data-value');
        if (dc) presetDefaults[dc] = dv;
    });
    try {
        await apiPost(API_BASE, {code:code, name:name, ontol_model_id:ontol_model_id, domain_parent_id:'', domain_parent_relation_type:'R_SUBCLASS_OF', domain_description:desc, domain_synonym:synonymVal, query_variant:queryVariantVal, preset_defaults:presetDefaults, create_user:'admin'});
        await refreshAfterChange();
    } catch(e) { alert('创建失败: ' + e.message); }
}

// ====================================================================
// 数据刷新
// ====================================================================

async function refreshAfterChange() {
    var requestVersion = ++assetRefreshVersion;
    try {
        var domainTree = await apiGet(ONTO_API + '/tree?attr_mapping=01');
        var featureItems = await apiGet(FEATURE_API);
        if (requestVersion !== assetRefreshVersion) return;
        treeData = buildAssetTree(domainTree, featureItems);
        updateFooter(treeData);
        initTreeView(treeData);
        // initTreeView 会在树挂载后从 tree_id/view 重放页面状态，并重新查详情与关系图。
    } catch(e) {
        if (requestVersion !== assetRefreshVersion) return;
        detailRequestVersion += 1;
        activeModel = null;
        selectedTreeItem = null;
        treeData = [];
        updateSelectedAssetEditButton();
        $('#sidebarTree').html('<div class="ot-error" role="alert">本体资产读取失败: ' + escHtml(e.message) + '</div>');
        $('#assetModelCount').text('—');
        $('#assetFieldCount').text('—');
        $('#graphStatus').text('本体资产读取失败');
        $('#detailContent').hide();
        $('#emptyState').show();
        if (window.DomainModelGraph) window.DomainModelGraph.update(null);
    }
}

function updateFooter(tree) {
    try {
        var modelCount = 0;
        var fieldCount = 0;
        (function countAssets(nodes) {
            (nodes || []).forEach(function(node) {
                modelCount += 1;
                fieldCount += Number(node.fieldCount || 0);
                countAssets(node.children || []);
            });
        })(tree || []);
        $('#assetModelCount').text(modelCount);
        $('#assetFieldCount').text(fieldCount);
        apiGet(ONTO_API + '/stats').then(function(s) {
            $('#graphDot').removeClass('offline');
            $('#graphStatus').text('数据库已连接 · ' + (s.model_count||0) + ' 模型');
            $('#nodeCountSmall').text((s.attr_count||0) + ' 字段');
        }).catch(function() {
            $('#graphStatus').text('数据库已连接 · ' + (tree?.length||0) + ' 节点');
        });
    } catch(_) {}
}

/** 刷新发布图：只重读配置并更新画布，不写入或删除图数据库数据。 */
function refreshPublishedGraph() {
    if (window.DomainModelGraph && typeof window.DomainModelGraph.setView === 'function') {
        window.DomainModelGraph.setView(DOMAIN_MODEL_ENTITY_VIEW, { historyMode: 'push' });
    }
}

/** 一键生成本体 — 按资产溯源增量同步图数据库原始本体节点 */
async function generateOntology() {
    if (!confirm('将按本体资产增量同步原始图数据：已有资产更新，未生成资产创建。\n\n推演副本不会受到影响，确认继续？')) return;
    var $button = $('#generateOntologyButton');
    var originalText = $button.text();
    try {
        $button.prop('disabled', true).text('生成中...');
        var r = await apiPost(API_BASE + '/generate-ontology', {});
        alert('生成本体完成：节点新增 ' + (r.nodes_created || 0) + ' 个、更新 ' + (r.nodes_updated || 0) + ' 个、跳过 ' + (r.nodes_skipped || 0) + ' 个；关系新增 ' + (r.edges_created || 0) + ' 条、更新 ' + (r.edges_updated || 0) + ' 条、跳过 ' + (r.edges_skipped || 0) + ' 条、清理 ' + (r.edges_deleted || 0) + ' 条。');
        refreshPublishedGraph();
    } catch (e) {
        alert('生成本体失败: ' + e.message);
    } finally {
        $button.prop('disabled', false).text(originalText || '生成本体');
    }
}

// ====================================================================
// 键盘 & 初始化
// ====================================================================

document.addEventListener('keydown', function(e) {
    if (document.activeElement?.tagName === 'INPUT' || document.activeElement?.tagName === 'TEXTAREA' || document.activeElement?.tagName === 'SELECT') return;
    if (e.key === 'Escape') resetSelection();
    if (e.key === 'n' && e.ctrlKey) { e.preventDefault(); showCreateRootForm(); }
});

/** 构建左侧树 — 查 ontol_domain_model 业务领域字段 */
function initTreeView(data) {
    treeView = new TreeView(data || ONTOLOGY_TREE_DATA, 'sidebarTree');
    // 装饰节点(加徽标) + 绑定点击加载详情
    setTimeout(function() {
        decorateTreeNodes();
        bindTreeClicks();
        // URL 查询参数是页面选中状态的唯一来源。
        restoreTreeSelectionFromUrl();
    }, 50);
}

window.addEventListener('popstate', function() {
    restoreTreeSelectionFromUrl();
});

document.addEventListener('DOMContentLoaded', function() {
    // 页面进入与浏览器刷新均从接口获取最新树；不使用预置或上次响应的数据。
    refreshAfterChange();
    // [FEAT] domain_model 页加载本体模型列表供下拉框使用
    _loadOntoModelOptions();
});

// ═══════════════════════════════════════════════
// Excel 批量导入/导出
// [FEAT] 下载模板 + 上传Excel批量管理字段(新增/修改/删除)
// [FEAT] 模型Excel批量导入 — 序号→UUID，父级序号→parent_id
// 仅用于 /domain-model 页面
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
    )) { input.value = ''; return; }

    var fd = new FormData();
    fd.append('file', f);
    try {
        var url = ONTO_API + '/import-models?attr_mapping=01';
        var r = await fetch(url, {method:'POST', body:fd});
        var data = await r.json();
        if (!r.ok) throw new Error(data.detail || '导入失败');
        showToast('导入完成: 创建 ' + data.created + ' 个模型 (共' + data.total_rows + '行)');
        await refreshAfterChange();
    } catch(e) {
        alert('导入失败:\\n\\n' + e.message);
    }
    input.value = '';
}

// [FEAT] 下载模型导入Excel模板
function downloadModelImportTemplate() {
    window.open(ONTO_API + '/import-template?attr_mapping=01', '_blank');
}

// ================================================================
// Excel 批量导入/导出 字段
// ═══════════════════════════════════════════════
var _excelModelId = null;

function openExcelModal() {
    if (!activeModel) { alert('请先在左侧树中选择一个模型'); return; }
    _excelModelId = activeModel.id;
    $('#excelModelName').text(_excelModelId + ' (' + (activeModel.name || '') + ')');
    $('#excelResult').hide();
    $('#excelOverlay').addClass('open');
}

function closeExcelModal() {
    $('#excelOverlay').removeClass('open');
}

function downloadExcelTemplate() {
    var url = ONTO_API + '/' + encodeURIComponent(_excelModelId) + '/export-excel?attr_mapping=01';
    window.open(url, '_blank');
}

async function uploadExcelFile(input) {
    var f = input.files[0];
    if (!f) return;
    var resultEl = $('#excelResult');
    resultEl.show();
    resultEl.style.background = 'rgba(0,212,255,0.04)';
    resultEl.style.color = 'var(--text)';
    resultEl.text('正在上传并处理...');

    var fd = new FormData();
    fd.append('file', f);
    try {
        var url = ONTO_API + '/' + encodeURIComponent(_excelModelId) + '/import-excel?attr_mapping=01';
        var r = await fetch(url, {method:'POST', body:fd});
        var data = await r.json();
        if (!r.ok) throw new Error(data.detail || '导入失败');
        var ok = data.added>0 || data.updated>0 || data.deleted>0;
        resultEl.style.background = ok ? 'rgba(34,197,94,0.08)' : 'rgba(245,158,11,0.08)';
        resultEl.style.color = ok ? '#22c55e' : '#f59e0b';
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
        input.value = '';
    } catch(e) {
        resultEl.show();
        resultEl.style.background = 'rgba(239,68,68,0.08)';
        resultEl.style.color = '#ef4444';
        resultEl.text('❌ ' + e.message);
    }
}

$('#excelOverlay').on('click', function(e) { if(e.target===this) closeExcelModal(); });
