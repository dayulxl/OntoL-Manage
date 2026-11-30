/**
 * ForcePanel — 兵力态势面板（共享组件）
 * 用法: ForcePanel.init({ red: '红方', blue: '蓝方' })
 *       ForcePanel.load(nodeData)  // 传入 API 返回的节点列表
 */
window.ForcePanel = {
    _targets: { red: '红方', blue: '蓝方' },

    /** 初始化 — 传入红方/蓝方的搜索名称 */
    init: function(opts) {
        this._targets.red = opts.red || '红方';
        this._targets.blue = opts.blue || '蓝方';
    },

    /** 从节点数据加载兵力面板 — 直接按 side + M_ENTITY 过滤，不走 BFS、不需根节点 */
    load: async function(nodeData) {
        try {
            var redMap = {}, blueMap = {};
            for (var i = 0; i < nodeData.length; i++) {
                var nd = nodeData[i];
                var props = nd.properties || {};
                var sf = String(nd.id || nd.snowflake_id || '');
                // 兵力只取 M_ENTITY，按 side 分组
                if (props.ont_type !== 'M_ENTITY') continue;
                if (props.side === 'red') redMap[sf] = { id: sf, properties: props };
                else if (props.side === 'blue') blueMap[sf] = { id: sf, properties: props };
            }
            this._render('red', redMap);
            this._render('blue', blueMap);
        } catch (_) {}
    },

    _render: function(side, nodeMap) {
        var groups = {};
        for (var k in nodeMap) {
            var props = nodeMap[k].properties || {};
            var name = props.name || '#' + k;
            var lat = props.latitude || props.lat || '';
            var lng = props.longitude || props.lng || props.lon || '';
            var code = props.code || '';
            if (!groups[code || name]) groups[code || name] = [];
            groups[code || name].push({ name: name, lat: lat, lng: lng, sf: k });
        }
        var panel = $('#' + side + 'ForcePanel');
        var nameEl = $('#' + side + 'ForceName');
        if (nameEl.length) nameEl.text(side === 'red' ? '红方' : '蓝方');
        var h = '';
        var total = 0;
        for (var g in groups) {
            total += groups[g].length;
            h += '<div class="force-group"><div class="force-group-title">' + (g || '其他') + ' (' + groups[g].length + ')</div>';
            for (var j = 0; j < groups[g].length; j++) {
                var item = groups[g][j];
                var coord = (item.lat && item.lng) ? '<span style="font-size:0.6rem;color:var(--text-dim);">' + item.lat + ', ' + item.lng + '</span>' : '';
                h += '<div class="force-item" onclick="ForcePanel._selectNode(\'' + item.sf + '\')" title="点击查看详情"><span>' + (item.name || '') + '</span>' + coord + '</div>';
            }
            h += '</div>';
        }
        h = '<div style="color:var(--text-dim);margin-bottom:0.3rem;">兵力总计: <b style="color:var(--text);">' + total + '</b></div>' + h;
        $('#' + side + 'ForceContent').html(h || '<div style="color:var(--text-dim);">暂无下属兵力</div>');
        panel.show();
    },

    /** 点击兵力项 → 在画布上选中该节点并打开详情 */
    _selectNode: function(sf) {
        // 关闭兵力面板
        $('#redForcePanel, #blueForcePanel').hide();
        // 在画布上找该节点
        var nodes = typeof _getNodes === 'function' ? _getNodes() : [];
        var target = null;
        for (var i = 0; i < nodes.length; i++) {
            var nsf = nodes[i].data?.snowflakeId || nodes[i].data?.props?.snowflake_id || '';
            if (String(nsf) === String(sf)) { target = nodes[i]; break; }
        }
        if (target) {
            // 模拟点击节点 → 触发 sidebar 详情
            if (typeof openSidebar === 'function') openSidebar();
            if (typeof selectedNode !== 'undefined') selectedNode = target;
            if (typeof selectedEdge !== 'undefined') selectedEdge = null;
            if (typeof sidebarMode !== 'undefined') sidebarMode = 'view';
            if (typeof renderSidebar === 'function') renderSidebar();
        }
    },
};
