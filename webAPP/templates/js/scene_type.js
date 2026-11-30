/** 场景分类与场景分配页。独立于 prompt-manager 三步向导。 */
(function () {
    'use strict';
    var state = { categories: [], scenes: [], activeCategoryId: '', searchTimer: null, page: 1, pageSize: 50, total: 0 };
    var API = { categories: '/api/v1/scene-categories', scenes: '/api/v1/scenes' };

    function esc(value) { return window._ontol.escHtml(value); }
    function errorText(xhr) { try { return JSON.parse(xhr.responseText).detail || xhr.statusText; } catch (_) { return xhr.statusText || '请求失败'; } }
    function get(url) { return $.ajax({ url: url, method: 'GET', cache: false }); }
    function post(url, data) { return $.ajax({ url: url, method: 'POST', contentType: 'application/json', data: JSON.stringify(data) }); }
    function put(url, data) { return $.ajax({ url: url, method: 'PUT', contentType: 'application/json', data: JSON.stringify(data) }); }
    function del(url) { return $.ajax({ url: url, method: 'DELETE' }); }

    function activeCategory() { return state.categories.filter(function (item) { return item.id === state.activeCategoryId; })[0]; }
    function loadAll() { loadCategories(); loadScenes(); }
    function loadCategories() {
        get(API.categories + '/tree').then(function (rows) { state.categories = rows || []; renderTree(); }).fail(function (xhr) {
            $('#sceneTypeTree').html('<div class="scene-type-empty">分类加载失败：' + esc(errorText(xhr)) + '</div>');
        });
    }
    function loadScenes() {
        $('#sceneTypeAssignmentBody').html('<tr><td colspan="5" class="scene-type-empty">加载中...</td></tr>');
        var params = new URLSearchParams();
        var keyword = ($('#sceneTypeSearch').val() || '').trim();
        if (keyword) { params.set('keyword', keyword); }
        if (state.activeCategoryId) { params.set('category_id', state.activeCategoryId); }
        params.set('page', state.page);
        params.set('page_size', state.pageSize);
        get(API.scenes + '?' + params.toString()).then(function (data) {
            state.scenes = data.rows || [];
            state.total = Number(data.total || 0);
            state.page = Number(data.page || 1);
            renderAssignments();
        }).fail(function (xhr) {
            $('#sceneTypeAssignmentBody').html('<tr><td colspan="5" class="scene-type-empty">场景加载失败：' + esc(errorText(xhr)) + '</td></tr>');
        });
    }
    function renderTree() {
        var byParent = {};
        state.categories.forEach(function (item) { var key = item.parent_id || ''; (byParent[key] = byParent[key] || []).push(item); });
        var html = row('', '全部场景', '', 0, true);
        function row(id, name, count, depth, root) {
            var active = (root && !state.activeCategoryId) || id === state.activeCategoryId;
            var actions = root ? '' : '<span class="tree-actions"><button class="st-icon-btn" type="button" title="编辑分类" aria-label="编辑分类" data-perm="scene:edit" data-st-action="edit-category" data-category-id="' + esc(id) + '">编辑</button><button class="st-icon-btn" type="button" title="删除分类" aria-label="删除分类" data-perm="scene:edit" data-st-action="delete-category" data-category-id="' + esc(id) + '">删除</button></span>';
            var content = '<div class="scene-type-tree-item' + (active ? ' active' : '') + '" role="treeitem" tabindex="0" aria-selected="' + active + '" style="padding-left:' + (12 + depth * 18) + 'px" data-st-action="select-category" data-category-id="' + esc(id) + '"><span class="tree-label">' + esc(name) + '</span><span class="tree-count">' + count + '</span>' + actions + '</div>';
            return content;
        }
        function append(parentId, depth) {
            (byParent[parentId] || []).forEach(function (item) {
                html += row(item.id, item.name, item.scene_count || 0, depth, false);
                append(item.id, depth + 1);
            });
        }
        append('', 0);
        $('#sceneTypeTree').html(html);
        var category = activeCategory();
        $('#sceneTypeTitle').text(category ? category.name : '全部场景');
    }
    function renderAssignments() {
        $('#sceneTypeMeta').text('共 ' + state.total + ' 个场景');
        if (!state.scenes.length) { $('#sceneTypeAssignmentBody').html('<tr><td colspan="5" class="scene-type-empty">没有符合条件的场景</td></tr>'); renderPager(); return; }
        var html = state.scenes.map(function (scene) {
            var deleteButton = String(scene.scene_is_system) === '1' ? '' : ' <button class="st-btn st-btn-danger" type="button" data-perm="scene:delete" data-st-action="delete-scene" data-scene-id="' + esc(scene.id) + '">删除</button>';
            return '<tr><td class="scene-type-name">' + esc(scene.name) + '</td><td>' + esc(scene.code || '-') + '</td><td class="scene-type-category" title="' + esc(scene.category_names || '') + '">' + esc(scene.category_names || '未分配') + '</td><td>' + (String(scene.enabled) === '1' ? '已启动' : '未启动') + '</td><td><button class="st-btn" type="button" data-perm="scene:edit" data-st-action="configure-scene" data-scene-id="' + esc(scene.id) + '">配置场景</button> <button class="st-btn" type="button" data-perm="scene:edit" data-st-action="assign-scene" data-scene-id="' + esc(scene.id) + '">分配分类</button>' + deleteButton + '</td></tr>';
        }).join('');
        $('#sceneTypeAssignmentBody').html(html);
        renderPager();
    }
    function renderPager() {
        var pageCount = Math.max(1, Math.ceil(state.total / state.pageSize));
        $('#sceneTypePager').html('<span>第 ' + state.page + ' / ' + pageCount + ' 页</span><button class="st-icon-btn" type="button" aria-label="上一页" title="上一页" data-st-action="previous-page"' + (state.page <= 1 ? ' disabled' : '') + '>&lsaquo;</button><button class="st-icon-btn" type="button" aria-label="下一页" title="下一页" data-st-action="next-page"' + (state.page >= pageCount ? ' disabled' : '') + '>&rsaquo;</button>');
    }
    function parentOptions(selectedId) {
        return '<option value="">顶级分类</option>' + state.categories.filter(function (item) { return item.id !== selectedId; }).map(function (item) {
            return '<option value="' + esc(item.id) + '">' + esc(item.name) + '</option>';
        }).join('');
    }
    function openCategoryForm(category) {
        category = category || {};
        $('#sceneTypeModal').html('<h3>' + (category.id ? '编辑分类' : '添加分类') + '</h3><label for="stCategoryName">分类名称</label><input id="stCategoryName" maxlength="100" value="' + esc(category.name || '') + '"><label for="stCategoryCode">分类编码</label><input id="stCategoryCode" maxlength="50" value="' + esc(category.code || '') + '"><label for="stCategoryParent">上级分类</label><select id="stCategoryParent">' + parentOptions(category.id || '') + '</select><label for="stCategoryOrder">排序</label><input id="stCategoryOrder" type="number" min="0" value="' + esc(category.sort_order || 0) + '"><label for="stCategoryDesc">说明</label><textarea id="stCategoryDesc" rows="3" maxlength="500">' + esc(category.category_desc || '') + '</textarea><div class="st-modal-actions"><button class="st-btn" type="button" data-st-action="close-modal">取消</button><button class="st-btn st-btn-accent" type="button" data-perm="scene:edit" data-st-action="save-category" data-category-id="' + esc(category.id || '') + '">保存</button></div>');
        $('#stCategoryParent').val(category.parent_id || ''); $('#sceneTypeModalOverlay').show(); $('#stCategoryName').trigger('focus');
    }
    function saveCategory(categoryId) {
        var data = { name: ($('#stCategoryName').val() || '').trim(), code: ($('#stCategoryCode').val() || '').trim(), parent_id: $('#stCategoryParent').val() || '', sort_order: Number($('#stCategoryOrder').val() || 0), category_desc: ($('#stCategoryDesc').val() || '').trim() };
        if (!data.name) { $('#stCategoryName').trigger('focus'); return; }
        var request = categoryId ? put(API.categories + '/' + encodeURIComponent(categoryId), data) : post(API.categories, data);
        request.then(function () { closeModal(); loadCategories(); }).fail(function (xhr) { alert(errorText(xhr)); });
    }
    function openAssignment(sceneId) {
        var scene = state.scenes.filter(function (item) { return item.id === sceneId; })[0];
        get(API.scenes + '/' + encodeURIComponent(sceneId) + '/categories').then(function (data) {
            var selected = data.category_ids || [];
            var rows = state.categories.length ? state.categories.map(function (category) { return '<label class="st-assignment-item"><input type="checkbox" value="' + esc(category.id) + '"' + (selected.indexOf(category.id) !== -1 ? ' checked' : '') + '><span>' + esc(category.name) + '</span></label>'; }).join('') : '<div class="scene-type-empty">请先创建分类</div>';
            $('#sceneTypeModal').html('<h3>分配场景分类</h3><p style="margin:0 0 .8rem;color:var(--text-dim);font-size:.78rem;">' + esc(scene ? scene.name : sceneId) + '</p><div class="st-assignment-list">' + rows + '</div><div class="st-modal-actions"><button class="st-btn" type="button" data-st-action="close-modal">取消</button><button class="st-btn st-btn-accent" type="button" data-perm="scene:edit" data-st-action="save-assignment" data-scene-id="' + esc(sceneId) + '">保存分配</button></div>');
            $('#sceneTypeModalOverlay').show();
        }).fail(function (xhr) { alert(errorText(xhr)); });
    }
    function saveAssignment(sceneId) {
        var ids = $('#sceneTypeModal input[type="checkbox"]:checked').map(function () { return this.value; }).get();
        put(API.scenes + '/' + encodeURIComponent(sceneId) + '/categories', { category_ids: ids }).then(function () { closeModal(); loadAll(); }).fail(function (xhr) { alert(errorText(xhr)); });
    }
    function deleteScene(sceneId) {
        if (!confirm('确定删除该场景？该操作会同时解除其场景分类分配。')) { return; }
        del(API.scenes + '/' + encodeURIComponent(sceneId) + '?soft=true').then(function () {
            if (state.scenes.length === 1 && state.page > 1) { state.page -= 1; }
            loadAll();
        }).fail(function (xhr) { alert(errorText(xhr)); });
    }
    function closeModal() { $('#sceneTypeModalOverlay').hide(); }
    $(function () {
        $(document).on('click', '[data-st-action]', function (event) {
            var $el = $(this), action = $el.data('st-action'); event.preventDefault(); event.stopPropagation();
            if (action === 'select-category') { state.activeCategoryId = String($el.data('category-id') || ''); state.page = 1; loadScenes(); renderTree(); }
            if (action === 'new-category') { openCategoryForm(); }
            if (action === 'new-scene') { window.location.href = '/prompt-manager?step=1'; }
            if (action === 'configure-scene') { window.location.href = '/prompt-manager?step=2&scene_id=' + encodeURIComponent(String($el.data('scene-id'))); }
            if (action === 'edit-category') { openCategoryForm(state.categories.filter(function (item) { return item.id === $el.data('category-id'); })[0]); }
            if (action === 'delete-category') { if (confirm('确定删除该分类？')) { del(API.categories + '/' + encodeURIComponent($el.data('category-id'))).then(function () { if (state.activeCategoryId === $el.data('category-id')) { state.activeCategoryId = ''; } loadAll(); }).fail(function (xhr) { alert(errorText(xhr)); }); } }
            if (action === 'assign-scene') { openAssignment(String($el.data('scene-id'))); }
            if (action === 'delete-scene') { deleteScene(String($el.data('scene-id'))); }
            if (action === 'previous-page' && state.page > 1) { state.page -= 1; loadScenes(); }
            if (action === 'next-page' && state.page * state.pageSize < state.total) { state.page += 1; loadScenes(); }
            if (action === 'save-category') { saveCategory(String($el.data('category-id') || '')); }
            if (action === 'save-assignment') { saveAssignment(String($el.data('scene-id'))); }
            if (action === 'close-modal') { closeModal(); }
        });
        $('#sceneTypeSearch').on('input', function () { clearTimeout(state.searchTimer); state.searchTimer = setTimeout(function () { state.page = 1; loadScenes(); }, 250); });
        $('#sceneTypeTree').on('keydown', '[data-st-action="select-category"]', function (event) {
            if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); $(this).trigger('click'); }
        });
        $(document).on('keydown', function (event) { if (event.key === 'Escape' && $('#sceneTypeModalOverlay').is(':visible')) { closeModal(); } });
        loadAll();
    });
})();
