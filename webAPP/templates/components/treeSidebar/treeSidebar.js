/**
 * TreeSidebar — js-treeview 通用封装（jQuery，完整 sidebar）
 * ============================================================
 * 给定一个空容器，组件用 jQuery 在容器内渲染完整的左侧栏：
 *   头部（标题 + 自定义按钮 + 模板/导入 + 展开/折叠 + 搜索） + 树 + footer
 * 所有按钮事件通过 jQuery 绑定，不依赖内联 onclick。
 *
 * 依赖: js-treeview.js + jQuery（base.html 已加载）
 * 挂载: window._ontol.TreeSidebar
 *
 * 使用:
 *   var tree = _ontol.TreeSidebar.create({
 *       containerId: 'sidebar',
 *       title: '分类名',
 *       data: treeData,
 *       badges: function(node) { return '<span>(' + node.fieldCount + ')</span>'; },
 *       onClick: function(node) { ... },
 *       extraButtons: [{ label:'＋ 新建', cls:'accent', onClick: function() { ... } }],
 *
 *       // 模板下载按钮（可选）
 *       template: { downloadUrl: '/api/v1/.../export-excel', fileName: '模板.xlsx' },
 *
 *       // 导入按钮（可选，自动创建隐藏 file input）
 *       import: { accept: '.xlsx,.xls', onChange: function(file) { ... } },
 *
 *       footerHtml: '<span class="ot-status-dot"></span> 已连接',
 *   });
 */

(function() {
    if (!window._ontol) window._ontol = {};
    if (!_ontol.TreeSidebar) _ontol.TreeSidebar = {};

    var escHtml = _ontol.escHtml || function(s) {
        return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
    };

    function TreeSidebar(opts) {
        this.opts = opts;
        this.containerId = opts.containerId;
        this.treeView = null;
        this.data = opts.data || [];
        this.badgesFn = opts.badges || null;
        this.onClickFn = opts.onClick || null;
        this.title = opts.title || '';
        this.extraButtons = opts.extraButtons || [];
        this.template = opts.template || null;           // { downloadUrl, fileName }
        this.importCfg = opts.import || null;            // { accept, onChange }
        this.footerHtml = opts.footerHtml || '';
        this.searchPlaceholder = opts.searchPlaceholder || '搜索...';
        this.urlParam = opts.urlParam || null;  // [FEAT] URL 主键参数名（如 'model_id'），配置后点击加参数、刷新自动展开树
        this._searchId = '__ts_search_' + this.containerId;
        this._treeWrapId = '__ts_tree_' + this.containerId;
        this._importInputId = '__ts_import_' + this.containerId;
        this._build();
    }

    TreeSidebar.prototype._build = function() {
        var self = this;
        var $container = $('#' + this.containerId);
        if (!$container.length) return;

        // ── 第一行：标题 + 自定义按钮 + 模板 + 导入 ──
        var $titleRow = $('<div class="ot-sidebar-title" style="display:flex;justify-content:space-between;align-items:center;"></div>');
        $titleRow.append('<span>' + escHtml(this.title) + '</span>');
        var $btns = $('<span style="display:flex;gap:0.2rem;flex-shrink:0;"></span>');
        // 自定义按钮
        $.each(this.extraButtons, function(i, btn) {
            var cls = btn.cls || '';
            var $btn = $('<button class="sb-btn ' + cls + '">' + escHtml(btn.label) + '</button>');
            if (btn.onClick) $btn.on('click', btn.onClick);
            $btns.append($btn);
        });
        // 模板
        if (this.template) {
            var $tpl = $('<button class="sb-btn accent" title="下载导入模板">📋 模板</button>');
            $tpl.on('click', function() {
                var url = self.template.downloadUrl;
                if (self.template.fileName) url += (url.indexOf('?') >= 0 ? '&' : '?') + '_dl=1';
                var a = document.createElement('a');
                a.href = url;
                if (self.template.fileName) a.download = self.template.fileName;
                a.click();
            });
            $btns.append($tpl);
        }
        // 导入
        if (this.importCfg) {
            var $imp = $('<button class="sb-btn accent" title="批量导入">📥 导入</button>');
            $imp.on('click', function() { $('#' + self._importInputId).click(); });
            $btns.append($imp);
            var $input = $('<input type="file" id="' + this._importInputId +
                '" accept="' + escHtml(this.importCfg.accept || '.xlsx,.xls') +
                '" style="display:none;" />');
            $input.on('change', function() {
                var file = this.files && this.files[0];
                if (file && self.importCfg.onChange) self.importCfg.onChange(file);
                this.value = '';
            });
            $btns.append($input);
        }
        $titleRow.append($btns);

        // ── 第二行：展开/折叠 + 搜索 ──
        var $toolbar = $('<div class="sb-toolbar"></div>');
        var $expand = $('<button class="sb-btn" title="全部展开">📂</button>').on('click', function() { self.expandAll(); });
        $toolbar.append($expand);
        var $collapse = $('<button class="sb-btn" title="全部折叠">📁</button>').on('click', function() { self.collapseAll(); });
        $toolbar.append($collapse);
        var $search = $('<input class="sb-search" id="' + this._searchId + '" placeholder="' + escHtml(this.searchPlaceholder) + '" />');
        $search.on('input', function() { self.filter($(this).val()); });
        $toolbar.append($search);

        // ── 组装头部 ──
        var $header = $('<div class="ot-sidebar-header"></div>');
        $header.append($titleRow).append($toolbar);

        // 树容器
        var $treeWrap = $('<div class="sb-tree-wrap" id="' + this._treeWrapId + '"></div>');

        // 注入
        $container.empty().append($header).append($treeWrap);

        // footer（可选）
        if (this.footerHtml) {
            $container.append('<div class="ot-sidebar-footer">' + this.footerHtml + '</div>');
        }

        // 渲染 js-treeview
        this.treeView = new TreeView(this.data, this._treeWrapId);
        setTimeout(function() {
            self._decorate();
            self._bindClick();
            // URL 带主键参数 → 自动展开树 + 选中节点
            if (self.urlParam) {
                var id = (new URL(window.location)).searchParams.get(self.urlParam);
                if (id) self.selectById(id);
            }
        }, 50);
    };

    // ── 装饰节点 ──
    TreeSidebar.prototype._decorate = function() {
        var self = this;
        $('#' + this._treeWrapId).find('.tree-leaf-content').each(function() {
            var $c = $(this);
            if ($c.find('.leaf-badges').length) return;
            try {
                var node = JSON.parse($c.attr('data-item'));
                if (!node || !node.id) return;
                var b = self.badgesFn ? self.badgesFn(node) : '';
                if (b) $c.append('<span class="leaf-badges">' + b + '</span>');
            } catch(e) {}
        });
    };

    // ── 绑定点击 ──
    TreeSidebar.prototype._bindClick = function() {
        var self = this;
        $('#' + this._treeWrapId).find('.tree-leaf-content').each(function() {
            var $c = $(this);
            $c.css('cursor', 'pointer');
            $c.on('click', function(e) {
                try {
                    var node = JSON.parse($c.attr('data-item'));
                    if (node && node.id) {
                        $('#' + self._treeWrapId).find('.tree-leaf-content').removeClass('selected');
                        $c.addClass('selected');
                        if (self.onClickFn) self.onClickFn(node);
                        // 点击节点 → URL 加主键参数，刷新时自动展开树
                        if (self.urlParam) {
                            var u = new URL(window.location);
                            u.searchParams.set(self.urlParam, node.id);
                            window.history.replaceState({}, '', u);
                        }
                    }
                } catch(ex) {}
            });
        });
    };

    // ═══ 公开方法 ═══

    TreeSidebar.prototype.expandAll   = function() { if (this.treeView) this.treeView.expandAll(); };
    TreeSidebar.prototype.collapseAll = function() { if (this.treeView) this.treeView.collapseAll(); };

    TreeSidebar.prototype.filter = function(keyword) {
        var q = (keyword || '').toLowerCase();
        $('#' + this._treeWrapId).find('.tree-leaf-content').each(function() {
            var $li = $(this).closest('.tree-leaf');
            $li.toggle(!q || $(this).text().toLowerCase().indexOf(q) >= 0);
        });
    };

    TreeSidebar.prototype.refresh = function(newData) {
        if (newData) this.data = newData;
        $('#' + this._treeWrapId).empty();
        this.treeView = new TreeView(this.data, this._treeWrapId);
        var self = this;
        setTimeout(function() { self._decorate(); self._bindClick(); }, 50);
    };

    TreeSidebar.prototype.selectById = function(id) {
        var self = this;
        $('#' + this._treeWrapId).find('.tree-leaf-content').each(function() {
            try {
                var node = JSON.parse($(this).attr('data-item'));
                if (node && node.id === id) {
                    $(this).trigger('click');
                    $(this).parents('.tree-child-leaves.hidden').removeClass('hidden');
                    return false;
                }
            } catch(e) {}
        });
    };

    /** 更新 footer 文字 */
    TreeSidebar.prototype.updateFooter = function(html) {
        var $footer = $('#' + this.containerId).find('.ot-sidebar-footer');
        if ($footer.length) $footer.html(html);
    };

    // ═══════════════════════════════════════════════════════════════
    // 全局工厂
    // ═══════════════════════════════════════════════════════════════
    _ontol.TreeSidebar.create = function(opts) {
        return new TreeSidebar(opts);
    };
})();
