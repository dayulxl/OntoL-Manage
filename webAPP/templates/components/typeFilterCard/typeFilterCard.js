/**
 * TypeFilterCard — 左侧卡片式筛选面板（jQuery，支持多选）
 * ========================================================
 * 给定一个空容器，组件用 jQuery 渲染完整的左侧筛选面板：
 *   标题 + "全部"按钮 + 类型卡片列表（圆点+名称+数量，支持多选）
 * 所有事件通过 jQuery 绑定。
 *
 * 依赖: jQuery（base.html 已加载）
 * 挂载: window._ontol.TypeFilter
 *
 * 使用:
 *   var filter = _ontol.TypeFilter.create({
 *       containerId: 'typeFilterPanel',
 *       title: '🔍 本体类型',
 *       allLabel: '📋 全部',
 *       items: [
 *           { label: 'M_ENTITY', name: '实体', color: '#f59e0b', count: 42 },
 *       ],
 *       onChange: function(selectedLabels) { ... },  // 选中数组，空数组=全部
 *   });
 *   filter.setItems(newItems);          // 更新列表
 *   filter.getSelected();               // → ['M_ENTITY', 'M_BEHAVIOR']
 *   filter.clear();                     // 回到"全部"
 */

(function() {
    if (!window._ontol) window._ontol = {};
    if (!_ontol.TypeFilter) _ontol.TypeFilter = {};

    var escHtml = _ontol.escHtml || function(s) {
        return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
    };

    function TypeFilter(opts) {
        this.containerId = opts.containerId;
        this.title = opts.title || '筛选';
        this.allLabel = opts.allLabel || '全部';
        this.items = opts.items || [];
        this.selectedSet = {};  // label → true 的 map（用于 O(1) 查找）
        this.onChangeFn = opts.onChange || null;
        this._allId = '__tf_all_' + this.containerId;
        this._listId = '__tf_list_' + this.containerId;
        this._build();
    }

    TypeFilter.prototype._build = function() {
        var $c = $('#' + this.containerId);
        if (!$c.length) return;
        $c.empty();

        var $title = $('<div class="type-filter-title"></div>').text(this.title);
        $c.append($title);

        var self = this;
        var $all = $('<div class="type-filter-all active" id="' + this._allId + '"></div>')
            .text(this.allLabel)
            .on('click', function() { self.clear(); });
        $c.append($all);

        $c.append('<div id="' + this._listId + '"></div>');

        this._render();
    };

    TypeFilter.prototype._render = function() {
        var self = this;
        var $list = $('#' + this._listId);
        if (!$list.length) return;

        var html = '';
        if (!this.items.length) {
            html = '<div class="type-filter-empty">暂无数据</div>';
        } else {
            $.each(this.items, function(i, item) {
                var sel = self.selectedSet[item.label] ? ' active' : '';
                html += '<div class="type-filter-item' + sel + '" data-label="' + escHtml(item.label) + '">'
                    + '<span class="type-filter-dot" style="background:' + escHtml(item.color || '#64748b') + ';border:1px solid ' + escHtml(item.color || '#64748b') + ';"></span>'
                    + escHtml(item.name || item.label)
                    + '<span class="type-filter-count">' + (item.count || 0) + '</span></div>';
            });
        }
        $list.html(html);

        // 绑定点击 → 切换选中
        $list.find('.type-filter-item').on('click', function() {
            self._toggle($(this).data('label'));
        });
    };

    // 切换单个 label
    TypeFilter.prototype._toggle = function(label) {
        if (!label) return;
        if (this.selectedSet[label]) {
            delete this.selectedSet[label];
        } else {
            this.selectedSet[label] = true;
        }
        this._syncUI();
        this._fire();
    };

    // 清空 → 回到"全部"
    TypeFilter.prototype.clear = function() {
        this.selectedSet = {};
        this._syncUI();
        this._fire();
    };

    // 同步 UI 状态
    TypeFilter.prototype._syncUI = function() {
        var selected = Object.keys(this.selectedSet);
        var isEmpty = selected.length === 0;
        // 全部按钮
        $('#' + this._allId).toggleClass('active', isEmpty);
        // 卡片高亮
        var self = this;
        $('#' + this._listId).find('.type-filter-item').each(function() {
            $(this).toggleClass('active', !!self.selectedSet[$(this).data('label')]);
        });
        // 有选中项 → 固定展开面板
        $('#' + this.containerId).toggleClass('pinned', !isEmpty);
    };

    // 触发回调
    TypeFilter.prototype._fire = function() {
        if (this.onChangeFn) this.onChangeFn(Object.keys(this.selectedSet));
    };

    // ═══ 公开方法 ═══

    /** 更新列表数据 */
    TypeFilter.prototype.setItems = function(items) {
        this.items = items || [];
        // 清理已不在列表中的选中项
        var valid = {};
        $.each(this.items, function(i, item) { valid[item.label] = true; });
        for (var k in this.selectedSet) { if (!valid[k]) delete this.selectedSet[k]; }
        this._render();
    };

    /** 获取当前选中的 label 数组（空数组=全部） */
    TypeFilter.prototype.getSelected = function() {
        return Object.keys(this.selectedSet);
    };

    // ═══════════════════════════════════════════════════════════════
    // 全局工厂
    // ═══════════════════════════════════════════════════════════════
    _ontol.TypeFilter.create = function(opts) {
        return new TypeFilter(opts);
    };

    // ═══════════════════════════════════════════════════════════════
    // 共享：M_* 本体类型颜色映射
    // ═══════════════════════════════════════════════════════════════
    _ontol.TypeFilter.M_TYPE_COLORS = {
        'M_ENTITY':'#f59e0b','M_BEHAVIOR':'#3b82f6','M_RULE':'#8b5cf6',
        'M_SCENE':'#10b981','M_ACTOR':'#ef4444','M_EXCEPTION':'#f97316',
        'M_QUALITY':'#06b6d4','M_EVENT':'#eab308','M_TEMPLATE':'#6b7280',
        'M_RULER':'#d946ef',
    };

    /**
     * 从图节点数据中加载本体类型筛选器
     *
     * 根据已加载的节点数据统计 ont_type 数量，从本体模型 API 获取 M_* 列表，
     * 合并为 TypeFilter 的 items 并写入指定实例。
     *
     * @param {TypeFilter} filter - 已创建的 TypeFilter 实例
     * @param {Array} nodeData - 图节点数组，每个节点含 properties.ont_type
     * @param {string} [modelsUrl='/api/v1/ontology-models'] - 本体模型 API 地址
     * @returns {Promise<void>}
     */
    _ontol.TypeFilter.loadFromNodes = function(filter, nodeData, modelsUrl) {
        modelsUrl = modelsUrl || '/api/v1/ontology-models';
        var cmap = _ontol.TypeFilter.M_TYPE_COLORS;
        // 从节点数据统计 ont_type 出现次数
        var counts = {};
        $.each(nodeData || [], function(i, n) {
            var ot = (n.properties || {}).ont_type;
            if (ot) counts[ot] = (counts[ot] || 0) + 1;
        });
        // 异步加载本体模型列表 → 筛选 M_* → 构建 items
        return $.getJSON(modelsUrl + '?limit=50').then(function(models) {
            var mTypes = $.grep(models, function(m) { return m.id && m.id.indexOf('M_') === 0; });
            var items = $.map(mTypes, function(m) {
                return {
                    label: m.id,
                    name: m.name || m.id,
                    color: cmap[m.id] || '#64748b',
                    count: counts[m.id] || 0,
                };
            });
            filter.setItems(items);
        }).fail(function() {});
    };

    /**
     * 一步创建本体筛选器并绑定到容器
     *
     * @param {object} opts
     *   containerId: 容器 DOM ID
     *   onChange(selectedLabels): 选中变化回调（空数组=全部）
     *   modelsUrl: 可选，本体模型 API 地址
     *   title: 可选，面板标题
     *   allLabel: 可选，全部按钮文本
     * @returns {{ filter: TypeFilter, loadFromNodes: function(nodeData) }}
     */
    _ontol.TypeFilter.createOntoFilter = function(opts) {
        // [FEAT] 本体分类已全系统移除，返回空操作 stub 保证各页面调用不报错
        return {
            filter: { clear: function() {}, getSelected: function() { return []; } },
            loadFromNodes: function() {},
        };
    };

    // ═══════════════════════════════════════════════════════════════
    // 共享：颜色图例渲染
    // ═══════════════════════════════════════════════════════════════

    /** ReactFlow 节点标签 → 中文名映射（LABEL_NAMES 优先，fallback 本表） */
    var LABEL_NAME_MAP = {
        'M_ENTITY':'实体','M_BEHAVIOR':'行为','M_RULE':'规则','M_SCENE':'场景',
        'M_ACTOR':'行为主体','M_EXCEPTION':'异常补偿','M_QUALITY':'质量约束',
        'M_EVENT':'事件','M_TEMPLATE':'模板',
    };

    /**
     * 从 LABEL_COLORS 渲染颜色图例下拉内容
     *
     * @param {string} containerId - 图例下拉容器 DOM ID
     * @param {object} [labelNames] - 可选，额外的 label → 中文名映射
     */
    _ontol.TypeFilter.renderColorLegend = function(containerId, labelNames) {
        var dd = document.getElementById(containerId);
        if (!dd) return;
        if (typeof LABEL_COLORS === 'undefined') return;
        var names = labelNames || {};
        var h = '';
        for (var label in LABEL_COLORS) {
            var name = names[label] || LABEL_NAME_MAP[label] || label;
            h += '<span class="color-legend-item">'
                + '<span class="color-legend-dot" style="background:' + (LABEL_COLORS[label] || '#64748b') + ';border:1px solid ' + (LABEL_COLORS[label] || '#64748b') + ';"></span>'
                + escHtml(name)
                + '</span>';
        }
        dd.innerHTML = h;
    };
})();
