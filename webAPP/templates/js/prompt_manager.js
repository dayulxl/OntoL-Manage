/**
 * 场景配置页 — 创建本体场景三步向导
 * ============================================================
 * ① 选择实体：域/类类目树 → 实体清单 → 已选实体摘要
 * ② 配置提示词：场景目录 + 提示词卡片 + 推演配置（沿用原场景管理能力）
 * ③ 填写场景信息：填写名称/编码/描述 + 只读推演统计，发布即启用场景
 *
 * 全部逻辑封装在 IIFE 内，不向 window 暴露全局函数；
 * 弹窗内交互统一走事件委托（data-pm-action），不使用内联 onclick。
 */
(function () {
    'use strict';

    // ── 页面状态 ──
    var pmState = {
        step: 1,             // 当前步骤（1/2/3）
        sceneId: '',         // 当前场景 ID（第 1 步确认后创建草稿并贯穿后续步骤）
        catalog: null,       // 域/类目录快照
        activeClassId: '',   // 当前选中的类目
        selected: {},        // 已选实体 { entityId: {name, classId, className} } — 与过滤条件无关，切换类目/搜索不丢失
        entities: [],        // 当前类目下的实体清单（受搜索词影响）
        entityTotal: 0,      // 当前类目的实体总数（不受返回上限影响）
        treeData: [],        // 场景列表（第 2 步左侧树）
        promptCache: {},     // 场景 ID → 提示词列表
        pickerQuery: ''      // 推演配置弹窗内的节点搜索词
    };

    // ── 后端接口地址 ──
    var PM_API = {
        catalogTree: '/api/v1/scene-catalog/tree',
        catalogEntities: '/api/v1/scene-catalog/entities',
        scenes: '/api/v1/scenes',
        prompts: '/api/v1/prompts'
    };

    // 全部视图面板选择器 — 切换视图时统一先清 active，避免出现两个面板同时激活
    var PM_PANEL_IDS = '#pmPanelList, #pmPanel1, #pmPanel2, #pmPanel3';

    // ══════════════════════════════════════════════════════════
    // HTTP 工具 — 统一走 jQuery，失败即抛出（禁止静默兜底）
    // ══════════════════════════════════════════════════════════

    /** GET 请求，返回 Promise<data> */
    function pmGet(url) {
        return $.ajax({ url: url, method: 'GET', cache: false }).then(function (resp) { return resp; });
    }

    /** POST 请求，返回 Promise<data> */
    function pmPost(url, payload) {
        return $.ajax({ url: url, method: 'POST', contentType: 'application/json', data: JSON.stringify(payload || {}) });
    }

    /** PUT 请求，返回 Promise<data> */
    function pmPut(url, payload) {
        return $.ajax({ url: url, method: 'PUT', contentType: 'application/json', data: JSON.stringify(payload || {}) });
    }

    /** DELETE 请求，返回 Promise<data> */
    function pmDel(url) {
        return $.ajax({ url: url, method: 'DELETE' });
    }

    /** 从 jQuery 失败对象中提取可读错误信息（后端 detail 优先） */
    function pmErrorText(jqXHR) {
        var detail = '';
        try { detail = JSON.parse(jqXHR.responseText).detail || ''; } catch (parseError) { detail = ''; }
        return detail || jqXHR.statusText || ('HTTP ' + jqXHR.status);
    }

    /** HTML 转义 — 动态内容写入页面/属性前必须转义，防止引号截断属性 */
    function pmEsc(value) {
        return String(value === undefined || value === null ? '' : value)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }

    // ══════════════════════════════════════════════════════════
    // 步骤控制
    // ══════════════════════════════════════════════════════════

    /** 切换视图：0 = 场景列表，1/2/3 = 向导步骤。更新面板、步骤条与 URL（不刷新页面） */
    function pmGoStep(step) {
        pmState.step = step;
        $(PM_PANEL_IDS).removeClass('active');
        // 列表视图：不在创建流程里，隐藏步骤条，避免误导
        if (step === 0) {
            $('#pmSteps').hide();
            $('#pmPanelList').addClass('active');
            history.replaceState(null, '', '/prompt-manager');
            pmLoadSceneList();
            return;
        }
        $('#pmSteps').show();
        $('#pmPanel' + step).addClass('active');
        // 步骤条：当前步高亮，已走过的步标记完成
        $('#pmSteps .pm-step').each(function () {
            var stepNo = parseInt($(this).data('step'), 10);
            $(this).toggleClass('active', stepNo === step).toggleClass('done', stepNo < step);
        });
        // 同步 URL（不刷新页面），从哪一步返回都能恢复现场
        var query = '?step=' + step + (pmState.sceneId ? '&scene_id=' + encodeURIComponent(pmState.sceneId) : '');
        history.replaceState(null, '', '/prompt-manager' + query);
        // 类目目录与已选实体只服务第 ① 步的面板 —— 其它步骤不加载，省掉 3 个无用请求（也避免失败时弹无关弹窗）
        if (step === 1) { pmPrepareStepOne(); }
        // 第 ② 步只服务 URL 里那一个场景：直接加载它的提示词，不做场景选择
        if (step === 2) { pmLoadPrompts(pmState.sceneId); }
        // 第 ③ 步的填写区与只读汇总由 pmRenderPublishSummary 自己按 scene_id 取数
        if (step === 3) { pmRenderPublishSummary(); }
    }

    // ══════════════════════════════════════════════════════════
    // 场景列表（默认视图）
    // ══════════════════════════════════════════════════════════

    /** 加载场景列表（与向导共用 pmState.treeData 这一个数据源） */
    function pmLoadSceneList() {
        $('#pmSceneListBody').html('<tr><td colspan="7" class="pm-list-empty">加载中…</td></tr>');
        pmGet(PM_API.scenes).then(function (scenes) {
            pmState.treeData = scenes || [];
            pmRenderSceneList();
        }).catch(function (jqXHR) {
            $('#pmSceneListBody').html('<tr><td colspan="7" class="pm-list-empty">场景列表加载失败：'
                + pmEsc(pmErrorText(jqXHR))
                + ' <button class="btn btn-sm" type="button" data-pm-action="reloadSceneList">重试</button></td></tr>');
        });
    }

    /** 渲染场景列表（关键词在前端过滤名称/编码/描述） */
    function pmRenderSceneList() {
        var keyword = ($('#pmSceneSearch').val() || '').trim().toLowerCase();
        var scenes = pmState.treeData || [];
        // 有关键词时按名称/编码/描述过滤
        var visible = scenes.filter(function (scene) {
            if (!keyword) { return true; }
            return [scene.name, scene.code, scene.scene_desc].join(' ').toLowerCase().indexOf(keyword) !== -1;
        });
        $('#pmSceneListMeta').text('共 ' + visible.length + ' 个场景');
        if (!visible.length) {
            $('#pmSceneListBody').html('<tr><td colspan="7" class="pm-list-empty">'
                + (scenes.length ? '没有匹配的场景' : '还没有场景，点右上角「＋ 新建场景」开始创建') + '</td></tr>');
            return;
        }
        var html = '';
        // 逐行渲染场景 — 点击整行进入配置，操作列另有配置/编辑/删除
        visible.forEach(function (scene) {
            var isEnabled = String(scene.enabled) === '1';
            html += '<tr data-pm-action="openScene" data-scene-id="' + pmEsc(scene.id) + '">'
                + '<td class="pm-list-name">' + pmEsc(scene.name) + '</td>'
                + '<td>' + pmEsc(scene.code || '—') + '</td>'
                + '<td class="pm-list-desc" title="' + pmEsc(scene.scene_desc || '') + '">' + pmEsc(scene.scene_desc || '—') + '</td>'
                + '<td class="pm-list-num">' + (scene.entity_count || 0) + '</td>'
                + '<td>' + (isEnabled ? '已启动' : '未启动') + '</td>'
                + '<td>' + pmEsc((scene.update_time || scene.create_time || '').substring(0, 16)) + '</td>'
                + '<td class="pm-list-actions">'
                + '<button class="btn btn-sm" type="button" data-pm-action="openScene" data-scene-id="' + pmEsc(scene.id) + '">⚙ 配置</button>'
                + '<button class="btn btn-sm" type="button" data-pm-action="editScene" data-scene-id="' + pmEsc(scene.id) + '">✏ 编辑</button>'
                + (scene.scene_is_system === '1' ? ''
                    : '<button class="btn btn-sm btn-danger" type="button" data-pm-action="deleteScene" data-scene-id="' + pmEsc(scene.id) + '">🗑</button>')
                + '</td></tr>';
        });
        $('#pmSceneListBody').html(html);
    }

    /** 从列表进入某个场景的配置（第 2 步） */
    function pmOpenScene(sceneId) {
        pmState.sceneId = sceneId ? String(sceneId) : '';
        pmGoStep(2);
    }

    /** 从列表新建场景：清空当前场景与已选集合，从第 1 步开始 */
    function pmStartNewScene() {
        pmState.sceneId = '';
        pmState.selected = {};
        pmState.activeClassId = '';
        pmRenderSelected();
        pmGoStep(1);   // 类目与已选实体由 pmPrepareStepOne 按需加载
    }

    // ══════════════════════════════════════════════════════════
    // 第 1 步：本体类目树
    // ══════════════════════════════════════════════════════════

    /** 加载域/类目录，渲染左树；无数据时给出空态 */
    function pmLoadCatalog() {
        $('#pmDomainTree').html('<div class="pm-empty">加载中…</div>');
        // 返回 Promise — 调用方（恢复已选实体）要等类目就绪后才能解析出类名
        return pmGet(PM_API.catalogTree).then(function (data) {
            pmState.catalog = data;
            var summary = data.ontology || {};
            $('#pmOntologySummary').text(
                '本体资产 · ' + (summary.domain_count || 0) + ' 个域 / '
                + (summary.class_count || 0) + ' 个类 · 共 ' + (summary.instance_count || 0) + ' 个实例'
            );
            $('#pmDomainCount').text((summary.domain_count || 0) + ' 域');
            pmRenderDomainTree();
            // 默认选中第一个类 — 符合 PRD「全部实体为默认态」的浏览起点
            var firstClass = pmFirstClass();
            if (firstClass) { pmSelectClass(firstClass.id); }
        }).catch(function (jqXHR) {
            $('#pmDomainTree').html(
                '<div class="pm-empty">本体类目加载失败：' + pmEsc(pmErrorText(jqXHR))
                + '<br><button class="btn btn-sm" type="button" data-pm-action="reloadCatalog">重试</button></div>'
            );
            $('#pmOntologySummary').text('本体资产加载失败');
        });
    }

    /** 取目录中的第一个类（域的 classes 按顺序取首个） */
    function pmFirstClass() {
        var domains = (pmState.catalog && pmState.catalog.domains) || [];
        for (var i = 0; i < domains.length; i++) {
            if (domains[i].classes && domains[i].classes.length) { return domains[i].classes[0]; }
        }
        return null;
    }

    /** 按 ID 在目录中查找类定义 */
    function pmFindClass(classId) {
        var domains = (pmState.catalog && pmState.catalog.domains) || [];
        for (var i = 0; i < domains.length; i++) {
            var classes = domains[i].classes || [];
            for (var j = 0; j < classes.length; j++) {
                if (classes[j].id === classId) { return classes[j]; }
            }
        }
        return null;
    }

    /** 渲染域 → 类 两层类目树（类色点由后端 color 字段下发） */
    function pmRenderDomainTree() {
        var domains = (pmState.catalog && pmState.catalog.domains) || [];
        if (!domains.length) {
            $('#pmDomainTree').html('<div class="pm-empty">本体库暂无实体类目</div>');
            return;
        }
        var html = '';
        // 逐个域渲染：域标题 + 该类目下的所有类
        domains.forEach(function (domain) {
            html += '<div class="pm-domain-group">';
            html += '<div class="pm-domain-name"><span>📁 ' + pmEsc(domain.name) + '</span>'
                + '<span class="pm-class-count">' + (domain.classes || []).length + '</span></div>';
            (domain.classes || []).forEach(function (classItem) {
                var active = classItem.id === pmState.activeClassId ? ' active' : '';
                html += '<div class="pm-class-item' + active + '" data-pm-action="selectClass" data-class-id="' + pmEsc(classItem.id) + '"'
                    + ' title="' + pmEsc(classItem.name) + '">'
                    + '<span class="pm-class-dot" style="background:' + pmEsc(classItem.color) + '"></span>'
                    + '<span class="pm-class-label">' + pmEsc(classItem.name) + '</span>'
                    + '<span class="pm-class-count">' + (classItem.instance_count || 0) + '</span></div>';
            });
            html += '</div>';
        });
        $('#pmDomainTree').html(html);
    }

    /** 选中类目并加载其实体清单 */
    function pmSelectClass(classId) {
        var classItem = pmFindClass(classId);
        if (!classItem) { return; }
        pmState.activeClassId = classId;
        $('#pmClassTitle').text(classItem.name);
        pmRenderDomainTree();
        pmLoadEntities();
    }

    /** 加载当前类目下的实体清单（搜索词命中名称/描述由后端模糊匹配） */
    function pmLoadEntities() {
        if (!pmState.activeClassId) { return; }
        $('#pmEntityList').html('<div class="pm-empty">加载中…</div>');
        var url = PM_API.catalogEntities
            + '?class_id=' + encodeURIComponent(pmState.activeClassId)
            + '&keyword=' + encodeURIComponent($('#pmEntitySearch').val() || '');
        pmGet(url).then(function (data) {
            pmState.entities = data.entities || [];
            pmState.entityTotal = data.total || 0;
            pmRenderEntityList();
        }).catch(function (jqXHR) {
            $('#pmEntityList').html(
                '<div class="pm-empty">实体清单加载失败：' + pmEsc(pmErrorText(jqXHR))
                + '<br><button class="btn btn-sm" type="button" data-pm-action="reloadEntities">重试</button></div>'
            );
        });
    }

    /** 渲染实体清单：勾选态从 pmState.selected 恢复，与过滤条件无关（F3） */
    function pmRenderEntityList() {
        var entities = pmState.entities;
        $('#pmEntityCount').text('显示 ' + entities.length + ' / ' + pmState.entityTotal);
        $('#pmSelectAllBtn').prop('disabled', !entities.length);
        if (!entities.length) {
            var emptyText = $('#pmEntitySearch').val()
                ? '没有匹配「' + pmEsc($('#pmEntitySearch').val()) + '」的实体'
                : '该类目下暂无实体实例';
            $('#pmEntityList').html('<div class="pm-empty">' + emptyText + '</div>');
            return;
        }
        var activeClass = pmFindClass(pmState.activeClassId) || {};
        var className = activeClass.name || '';
        var html = '';
        // 逐行渲染实体（每个实体是一个图实例），勾选态与已选集合保持一致
        entities.forEach(function (entity) {
            var checked = pmState.selected[entity.id] ? ' checked' : '';
            var rowSelected = pmState.selected[entity.id] ? ' selected' : '';
            html += '<div class="pm-entity-row' + rowSelected + '" data-entity-id="' + pmEsc(entity.id) + '">'
                + '<input type="checkbox" value="' + pmEsc(entity.id) + '"' + checked + ' />'
                + '<span class="pm-entity-main">'
                + '<span class="pm-entity-name">' + pmEsc(entity.name || entity.id)
                + '<span class="pm-entity-tag">' + pmEsc(className) + '</span></span>'
                + '<span class="pm-entity-metrics">属性 ' + (entity.attr_count || 0) + ' · 该类实例 ' + pmState.entityTotal + '</span>'
                + (entity.desc ? '<span class="pm-entity-desc">' + pmEsc(entity.desc) + '</span>' : '')
                + '</span></div>';
        });
        $('#pmEntityList').html(html);
    }

    /** 勾选/取消勾选一个实体（点击整行或复选框均可切换） */
    function pmToggleEntity(entityId, checked) {
        if (checked) {
            var activeClass = pmFindClass(pmState.activeClassId) || {};
            pmState.selected[entityId] = {
                name: pmEntityNameById(entityId),
                classId: pmState.activeClassId,
                className: activeClass.name || ''
            };
        } else {
            delete pmState.selected[entityId];
        }
        // 只更新被操作的那一行 — 避免整表重渲染导致滚动位置与勾选焦点丢失
        $('.pm-entity-row[data-entity-id="' + entityId + '"]').toggleClass('selected', !!checked);
        pmRenderSelected();
    }

    /** 在当前清单中反查实体名称（用于已选摘要展示） */
    function pmEntityNameById(entityId) {
        for (var i = 0; i < pmState.entities.length; i++) {
            if (pmState.entities[i].id === entityId) { return pmState.entities[i].name || entityId; }
        }
        return entityId;
    }

    /** 全选当前清单（仅作用于当前过滤结果集，已选项不受影响） */
    function pmSelectAllCurrent() {
        var activeClass = pmFindClass(pmState.activeClassId) || {};
        pmState.entities.forEach(function (entity) {
            if (!pmState.selected[entity.id]) {
                pmState.selected[entity.id] = {
                    name: entity.name || entity.id,
                    classId: pmState.activeClassId,
                    className: activeClass.name || ''
                };
            }
        });
        pmRenderSelected();
        pmRenderEntityList();
    }

    /** 清空所有已选实体 */
    function pmClearSelected() {
        pmState.selected = {};
        pmRenderSelected();
        pmRenderEntityList();
    }

    /** 已选实体 ID 列表（升序，便于比较与落库） */
    function pmSelectedIds() {
        return Object.keys(pmState.selected);
    }

    /** 渲染右侧已选摘要：计数、列表、实例规模、主按钮可用态 */
    function pmRenderSelected() {
        var ids = pmSelectedIds();
        // 分母取本体资产的实例总数（实体即图实例），未加载时退化为 0
        var totalEntities = (pmState.catalog && pmState.catalog.ontology && pmState.catalog.ontology.instance_count) || 0;
        $('#pmSelectedCount').text(ids.length + ' / ' + totalEntities);
        $('#pmSelectedInstances').text(ids.length);
        $('#pmNextBtn').prop('disabled', ids.length === 0);

        if (!ids.length) {
            $('#pmSelectedList').html('<div class="pm-empty">尚未选择实体</div>');
            return;
        }
        var html = '';
        // 逐条渲染已选项 — 移除按钮悬停显现，避免常驻按钮误触
        ids.forEach(function (entityId) {
            var item = pmState.selected[entityId];
            html += '<div class="pm-selected-row">'
                + '<span class="pm-selected-name" title="' + pmEsc(item.name) + '">' + pmEsc(item.name) + '</span>'
                + '<span class="pm-entity-tag">' + pmEsc(item.className) + '</span>'
                + '<button class="pm-selected-remove" type="button" aria-label="移除 ' + pmEsc(item.name) + '"'
                + ' data-pm-action="removeEntity" data-entity-id="' + pmEsc(entityId) + '">✕</button>'
                + '</div>';
        });
        $('#pmSelectedList').html(html);
    }

    /** 从已选集合中移除单个实体 */
    function pmRemoveEntity(entityId) {
        delete pmState.selected[entityId];
        pmRenderSelected();
        pmRenderEntityList();
    }

    // ══════════════════════════════════════════════════════════
    // 第 1 步 → 第 2 步：场景草稿与已选实体落库
    // ══════════════════════════════════════════════════════════

    /** 确保存在场景草稿：无则创建（名称待第 2 步完善），有则复用 */
    function pmEnsureScene() {
        if (pmState.sceneId) { return $.Deferred().resolve(pmState.sceneId).promise(); }
        return pmPost(PM_API.scenes, { id: '', name: '未命名场景', scene_desc: '' }).then(function (scene) {
            pmState.sceneId = scene.id;
            return scene.id;
        });
    }

    /** 下一步：落库已选实体并进入第 2 步配置提示词 */
    function pmGoConfigure() {
        var ids = pmSelectedIds();
        if (!ids.length) { return; }
        pmEnsureScene().then(function (sceneId) {
            return pmPut(PM_API.scenes + '/' + encodeURIComponent(sceneId) + '/entities', { entity_ids: ids });
        }).then(function () {
            pmGoStep(2);
        }).catch(function (jqXHR) {
            alert('保存已选实体失败：' + pmErrorText(jqXHR));
        });
    }

    /** 准备第 ① 步：按需加载域/类目录，并在其就绪后恢复已选实体（恢复要用类目解析类名，故串行） */
    function pmPrepareStepOne() {
        // 类目已加载过就直接复用，只补一次已选实体恢复
        if (pmState.catalog) {
            if (pmState.sceneId) { pmRestoreSelection(pmState.sceneId); }
            return;
        }
        pmLoadCatalog().then(function () {
            if (pmState.sceneId) { pmRestoreSelection(pmState.sceneId); }
        });
    }

    /** 从 URL 的 scene_id 恢复已选实体（F7：从第 2 步返回不丢失） */
    function pmRestoreSelection(sceneId) {
        pmGet(PM_API.scenes + '/' + encodeURIComponent(sceneId) + '/entities').then(function (data) {
            pmState.selected = {};
            // 用后端解析出的实体展示信息回填已选集合，避免只拿到 ID 无法展示名称
            (data.entities || []).forEach(function (entity) {
                var classItem = pmFindClass(entity.class_id) || {};
                pmState.selected[entity.id] = {
                    name: entity.name || entity.id,
                    classId: entity.class_id || '',
                    className: classItem.name || ''
                };
            });
            pmRenderSelected();
        }).catch(function (jqXHR) {
            alert('恢复已选实体失败：' + pmErrorText(jqXHR));
        });
    }

    // ══════════════════════════════════════════════════════════
    // 第 2 步：场景目录 + 提示词 + 推演配置（沿用原场景管理）
    // ══════════════════════════════════════════════════════════

    // （原「场景目录树」已移除 —— 第 ② 步只服务 URL 里那一个场景，不做场景选择/切换）

    /** 加载当前场景的提示词卡片（第 ② 步只服务这一个场景，不依赖场景列表） */
    function pmLoadPrompts(sceneId) {
        if (!sceneId) {
            $('#mainBody').html('<div class="pm-empty">场景 ID 为空，请刷新页面重试</div>');
            return;
        }
        // 先按 ID 取回场景本身（要标题里的名称），再取它的提示词
        pmGet(PM_API.scenes + '/' + encodeURIComponent(sceneId)).then(function (scene) {
            return pmGet(PM_API.scenes + '/' + encodeURIComponent(sceneId) + '/prompts').then(function (prompts) {
                return { scene: scene || {}, prompts: prompts || [] };
            });
        }).then(function (data) {
            pmState.promptCache[sceneId] = data.prompts;
            var title = data.scene.name || sceneId;
            return pmLoadRuntimeConfig(sceneId).then(function (runtime) {
                $('#mainHeader').html(
                    '<div><h2>💬 ' + pmEsc(title)
                    + ' <span style="font-size:0.72rem;color:var(--text-dim);">(' + pmState.promptCache[sceneId].length + ' 个提示词)</span></h2>'
                    + '<div class="pm-config-summary"><span class="pm-status ' + (runtime.enabled ? 'on' : 'off') + '">'
                    + (runtime.enabled ? '● 已启动' : '● 已关闭') + '</span><span>'
                    + (runtime.node_ids || []).length + ' 个图节点 · ' + (runtime.rule_names || []).length + ' 条推理规则</span></div></div>'
                    + '<div style="display:flex;gap:.5rem;">'
                    + '<button class="btn btn-sm" type="button" data-pm-action="runtimeConfig" data-scene-id="' + pmEsc(sceneId) + '">⚙ 推演配置</button>'
                    + '<button class="btn btn-sm" type="button" data-pm-action="editEntities" data-scene-id="' + pmEsc(sceneId) + '">🧩 重选实体</button>'
                    + '<button class="btn btn-sm" type="button" data-pm-action="newPrompt" data-scene-id="' + pmEsc(sceneId) + '">＋ 新建提示词</button>'
                    + '<button class="btn btn-accent btn-sm" type="button" data-pm-action="gotoPublish" data-scene-id="' + pmEsc(sceneId) + '">下一步：填写场景信息</button>'
                    + '</div>'
                );
                pmRenderPromptCards(sceneId);
            });
        }).catch(function (jqXHR) {
            // 头部与正文都进错误态，避免标题永远停在「加载中…」且没有重试入口
            // 404 直接给中文提示，不透出后端英文 detail
            var reason = (jqXHR && jqXHR.status === 404) ? '场景不存在或已删除' : pmErrorText(jqXHR);
            $('#mainHeader').html('<h2 style="color:var(--text-dim);">场景加载失败</h2>');
            $('#mainBody').html('<div class="pm-empty">提示词加载失败：' + pmEsc(reason)
                + '<br><button class="btn btn-sm" type="button" data-pm-action="reloadPrompts" data-scene-id="' + pmEsc(sceneId) + '">重试</button></div>');
        });
    }

    /** 渲染提示词卡片列表 */
    function pmRenderPromptCards(sceneId) {
        var prompts = pmState.promptCache[sceneId] || [];
        if (!prompts.length) {
            $('#mainBody').html('<div class="pm-empty">尚无提示词，点击右上角「＋ 新建提示词」创建</div>');
            return;
        }
        var html = '<div class="pm-card-grid">';
        // 逐条渲染提示词卡片 — 点击卡片进入编辑
        prompts.forEach(function (prompt) {
            html += '<div class="pm-card" data-pm-action="editPrompt" data-scene-id="' + pmEsc(sceneId) + '" data-prompt-id="' + pmEsc(prompt.id) + '" title="点击编辑提示词">'
                + '<div class="card-title">📝 ' + pmEsc(prompt.name) + '</div>'
                + (prompt.prompt_description ? '<div class="card-desc" style="color:#f59e0b;">🎯 ' + pmEsc(prompt.prompt_description) + '</div>' : '')
                + (prompt.prompt_desc ? '<div class="card-desc">' + pmEsc(prompt.prompt_desc) + '</div>' : '')
                + '<div class="card-meta"><span>🕐 ' + pmEsc((prompt.create_time || '').substring(0, 16)) + '</span>'
                + (prompt.prompt_content ? '<span>📏 ' + prompt.prompt_content.length + ' 字</span>' : '')
                + '</div>'
                + '<div class="card-actions">'
                + '<button class="btn btn-sm btn-danger" type="button" title="删除" data-pm-action="deletePrompt" data-scene-id="' + pmEsc(sceneId) + '" data-prompt-id="' + pmEsc(prompt.id) + '">🗑</button>'
                + '</div></div>';
        });
        html += '</div>';
        $('#mainBody').html(html);
    }

    /** 读取场景推演配置（启动状态 / 图节点范围 / 推理规则） */
    function pmLoadRuntimeConfig(sceneId) {
        return pmGet(PM_API.scenes + '/' + encodeURIComponent(sceneId) + '/runtime-config');
    }

    /** 打开推演配置弹窗，并拉取可选图节点与规则 */
    function pmShowRuntimeConfig(sceneId) {
        $('#modalBox').html('<h3>⚙ 推演配置</h3><div class="pm-empty">正在加载图节点和规则…</div>');
        $('#modalOverlay').show();
        // 顺序取三份数据 — jQuery 的 $.when 会把「多值 resolved」的 jqXHR 结果折成数组，
        // 这里改用链式串联，保证每个回调拿到的是单份数据对象
        pmLoadRuntimeConfig(sceneId).then(function (config) {
            return pmGet('/api/v1/reasoning/rules').then(function (rules) {
                return pmGet('/api/v1/ontology/nodes?limit=500&base_only=true').then(function (nodes) {
                    return { config: config, rules: rules, nodes: nodes };
                });
            });
        }).then(function (result) {
            pmState.runtimeDraft = {
                sceneId: sceneId,
                enabled: !!result.config.enabled,
                nodeIds: (result.config.node_ids || []).map(String),
                ruleNames: (result.config.rule_names || []).slice(),
                rules: (result.rules && result.rules.rules) || [],
                nodes: result.nodes || []
            };
            pmRenderRuntimeConfig();
        }).catch(function (jqXHR) {
            $('#modalBox').html(
                '<h3>⚙ 推演配置</h3><div class="pm-empty">加载失败：' + pmEsc(pmErrorText(jqXHR)) + '</div>'
                + '<div class="btn-row"><button class="btn" type="button" data-pm-action="closeModal">关闭</button></div>'
            );
        });
    }

    /** 渲染推演配置弹窗内容（节点勾选 + 规则勾选 + 启动开关） */
    function pmRenderRuntimeConfig() {
        var draft = pmState.runtimeDraft;
        var selectedNodes = draft.nodeIds;
        var query = (pmState.pickerQuery || '').toLowerCase();
        // 按搜索词过滤候选图节点（名称/编码/本体类型任一命中）
        var visibleNodes = draft.nodes.filter(function (node) {
            var props = node.properties || node.props || {};
            var haystack = [props.name, props.code, props.ont_type, node.id].join(' ').toLowerCase();
            return !query || haystack.indexOf(query) !== -1;
        });
        var nodeRows = visibleNodes.map(function (node) {
            var props = node.properties || node.props || {};
            var nodeId = String(node.id || props.snowflake_id);
            var isChecked = selectedNodes.indexOf(nodeId) !== -1;
            return '<label class="pm-picker-item"><input type="checkbox" value="' + pmEsc(nodeId) + '"' + (isChecked ? ' checked' : '')
                + ' data-pm-action="toggleDraftNode" />'
                + '<span>' + pmEsc(props.name || props.code || nodeId) + '</span>'
                + '<small>' + pmEsc(props.ont_type || (node.labels || []).join(',') || 'Node') + '</small></label>';
        }).join('') || '<div class="pm-empty">没有匹配的图节点</div>';
        var ruleRows = draft.rules.map(function (rule) {
            var isChecked = draft.ruleNames.indexOf(rule.name) !== -1;
            return '<label class="pm-picker-item"><input type="checkbox" value="' + pmEsc(rule.name) + '"' + (isChecked ? ' checked' : '')
                + ' data-pm-action="toggleDraftRule" />'
                + '<span>' + pmEsc(rule.name) + '</span><small>' + pmEsc(rule.description || '') + '</small></label>';
        }).join('') || '<div class="pm-empty">暂无可用推理规则</div>';
        $('#modalBox').html(
            '<h3>⚙ 推演配置</h3>'
            + '<label class="pm-picker-item" style="border:0;padding-left:0;">'
            + '<input type="checkbox" id="pmSceneEnabled"' + (draft.enabled ? ' checked' : '') + ' />'
            + '<span>启动此场景</span><small>关闭后该场景的节点与规则均不参与推理</small></label>'
            + '<label>图节点范围</label>'
            + '<div class="pm-picker-toolbar"><input type="search" id="pmNodeSearch" placeholder="按名称、编码或本体类型搜索" value="' + pmEsc(pmState.pickerQuery || '') + '" /></div>'
            + '<div class="pm-picker-list">' + nodeRows + '</div>'
            + '<p class="pm-help">已选择 ' + selectedNodes.length + ' 个图节点（与第 1 步选择的实体为同一份数据）。</p>'
            + '<label>场景专属推理规则</label>'
            + '<div class="pm-picker-list">' + ruleRows + '</div>'
            + '<div class="btn-row"><button class="btn btn-accent" type="button" data-pm-action="saveRuntimeConfig">💾 保存推演配置</button>'
            + '<button class="btn" type="button" data-pm-action="closeModal">取消</button></div>'
        );
    }

    /** 保存推演配置（原子替换节点范围与规则集） */
    function pmSaveRuntimeConfig() {
        var draft = pmState.runtimeDraft;
        pmPut(PM_API.scenes + '/' + encodeURIComponent(draft.sceneId) + '/runtime-config', {
            enabled: $('#pmSceneEnabled').is(':checked'),
            node_ids: draft.nodeIds,
            rule_names: draft.ruleNames
        }).then(function () {
            pmCloseModal();
            pmLoadPrompts(draft.sceneId);
        }).catch(function (jqXHR) {
            alert('保存推演配置失败：' + pmErrorText(jqXHR));
        });
    }

    // ══════════════════════════════════════════════════════════
    // 第 2 步：场景 / 提示词 CRUD
    // ══════════════════════════════════════════════════════════

    // （原「场景表单视图」已移除 —— 修改场景改走同一套三步向导：?step=1&scene_id=xxx）

    // （原表单保存/离场函数已移除 —— 场景信息在第 ③ 步填写，随「发布场景」一并保存）

    /** 删除场景（软删除）— 入口只在场景列表页，删完刷新列表 */
    function pmDeleteScene(sceneId) {
        if (!confirm('确定删除该场景？')) { return; }
        pmDel(PM_API.scenes + '/' + encodeURIComponent(sceneId) + '?soft=true').then(function () {
            pmState.treeData = pmState.treeData.filter(function (item) { return item.id !== sceneId; });
            pmRenderSceneList();
        }).catch(function (jqXHR) { alert('删除失败：' + pmErrorText(jqXHR)); });
    }

    /** 提示词表单弹窗（新建与编辑共用） */
    function pmShowPromptForm(sceneId, promptId) {
        var isEdit = !!promptId;
        var existing = {};
        // 编辑模式先从缓存/接口取回原值预填
        if (isEdit) {
            var cached = pmState.promptCache[sceneId] || [];
            existing = cached.filter(function (item) { return item.id === promptId; })[0] || {};
        }
        $('#modalBox').html(
            '<h3>' + (isEdit ? '编辑提示词' : '新建提示词') + '</h3>'
            + '<label>名称 <span style="color:#ef4444;">*</span></label>'
            + '<input id="pmPromptName" value="' + pmEsc(existing.name || '') + '" maxlength="100" />'
            + '<label>描述（卡片展示）</label><input id="pmPromptDesc" value="' + pmEsc(existing.prompt_desc || '') + '" maxlength="500" />'
            + '<label>调用时机说明 🎯</label><input id="pmPromptCallDesc" value="' + pmEsc(existing.prompt_description || '') + '" maxlength="500" />'
            + '<label>提示词内容 <span style="color:#ef4444;">*</span></label>'
            + '<textarea id="pmPromptContent" rows="10">' + pmEsc(existing.prompt_content || '') + '</textarea>'
            + '<div class="btn-row"><button class="btn btn-accent" type="button" data-pm-action="' + (isEdit ? 'updatePrompt' : 'createPrompt')
            + '" data-scene-id="' + pmEsc(sceneId) + '" data-prompt-id="' + pmEsc(promptId || '') + '">💾 保存</button>'
            + '<button class="btn" type="button" data-pm-action="closeModal">取消</button></div>'
        );
        $('#modalOverlay').show();
    }

    /** 新建提示词 */
    function pmCreatePrompt(sceneId) {
        var name = ($('#pmPromptName').val() || '').trim();
        var content = ($('#pmPromptContent').val() || '').trim();
        if (!name || !content) { alert('名称和内容不能为空'); return; }
        pmPost(PM_API.scenes + '/' + encodeURIComponent(sceneId) + '/prompts', {
            id: '', scene_id: sceneId, name: name, prompt_content: content,
            prompt_desc: ($('#pmPromptDesc').val() || '').trim(),
            prompt_description: ($('#pmPromptCallDesc').val() || '').trim()
        }).then(function () {
            pmCloseModal();
            pmLoadPrompts(sceneId);
        }).catch(function (jqXHR) { alert('创建失败：' + pmErrorText(jqXHR)); });
    }

    /** 更新提示词 */
    function pmUpdatePrompt(promptId, sceneId) {
        var name = ($('#pmPromptName').val() || '').trim();
        var content = ($('#pmPromptContent').val() || '').trim();
        if (!name || !content) { alert('名称和内容不能为空'); return; }
        pmPut(PM_API.prompts + '/' + encodeURIComponent(promptId), {
            name: name, prompt_content: content,
            prompt_desc: ($('#pmPromptDesc').val() || '').trim(),
            prompt_description: ($('#pmPromptCallDesc').val() || '').trim()
        }).then(function () {
            pmCloseModal();
            pmLoadPrompts(sceneId);
        }).catch(function (jqXHR) { alert('更新失败：' + pmErrorText(jqXHR)); });
    }

    /** 删除提示词 */
    function pmDeletePrompt(promptId, sceneId) {
        if (!confirm('确定删除该提示词？')) { return; }
        pmDel(PM_API.prompts + '/' + encodeURIComponent(promptId) + '?soft=true').then(function () {
            pmLoadPrompts(sceneId);
        }).catch(function (jqXHR) { alert('删除失败：' + pmErrorText(jqXHR)); });
    }

    // ══════════════════════════════════════════════════════════
    // 第 3 步：填写场景信息
    // ══════════════════════════════════════════════════════════

    /** 渲染发布视图：可填写的场景信息 + 只读推演统计 */
    function pmRenderPublishSummary() {
        if (!pmState.sceneId) {
            $('#pmPublishSummary').html('<div class="pm-empty">尚未创建场景，请先完成第 1 步实体选择</div>');
            $('#pmPublishBtn').prop('disabled', true);
            return;
        }
        // 按 ID 取回场景当前值 — 直达 URL 时列表缓存可能尚未就绪
        pmGet(PM_API.scenes + '/' + encodeURIComponent(pmState.sceneId)).then(function (scene) {
            // 填写区预填当前值，发布时一并保存
            $('#pmPublishName').val(scene.name || '');
            $('#pmPublishCode').val(scene.code || '');
            $('#pmPublishDesc').val(scene.scene_desc || '');
            return pmGet(PM_API.scenes + '/' + encodeURIComponent(pmState.sceneId) + '/entities').then(function (selection) {
                return pmLoadRuntimeConfig(pmState.sceneId).then(function (runtime) {
                    // 名称/编码/描述已在上方可编辑，汇总区只列只读项
                    $('#pmPublishSummary').html(
                        '<div class="pm-publish-row"><dt>场景 ID</dt><dd>' + pmEsc(pmState.sceneId) + '</dd></div>'
                        + '<div class="pm-publish-row"><dt>已选实体</dt><dd>' + (selection.entity_ids || []).length + ' 个</dd></div>'
                        + '<div class="pm-publish-row"><dt>推演图节点</dt><dd>' + (runtime.node_ids || []).length + ' 个</dd></div>'
                        + '<div class="pm-publish-row"><dt>推理规则</dt><dd>' + (runtime.rule_names || []).length + ' 条</dd></div>'
                        + '<div class="pm-publish-row"><dt>当前状态</dt><dd>' + (runtime.enabled ? '已启动' : '未启动') + '</dd></div>'
                    );
                    $('#pmPublishBtn').prop('disabled', false).text(runtime.enabled ? '更新发布（已启用）' : '发布场景');
                });
            });
        }).catch(function (jqXHR) {
            $('#pmPublishSummary').html('<div class="pm-empty">发布信息加载失败：' + pmEsc(pmErrorText(jqXHR)) + '</div>');
        });
    }

    /** 发布场景：先保存填写区的场景信息，再启用该场景 */
    function pmPublishScene() {
        if (!pmState.sceneId) { return; }
        var $publishButton = $('#pmPublishBtn');
        // 在途守卫 — 避免连点重复提交
        if ($publishButton.prop('disabled')) { return; }
        var name = ($('#pmPublishName').val() || '').trim();
        if (!name) { alert('请输入场景名称'); return; }
        $publishButton.prop('disabled', true);
        // 名称/编码/描述与启用状态一次提交；不传 parent_scene_id，保持原有父子关系不变
        pmPut(PM_API.scenes + '/' + encodeURIComponent(pmState.sceneId), {
            name: name,
            code: ($('#pmPublishCode').val() || '').trim() || null,
            scene_desc: ($('#pmPublishDesc').val() || '').trim(),
            enabled: true
        }).then(function () {
            pmRenderPublishSummary();  // 重新拉取，按钮随之恢复可用
            alert('场景已发布并启用。');
        }).catch(function (jqXHR) {
            $publishButton.prop('disabled', false);
            alert('发布失败：' + pmErrorText(jqXHR));
        });
    }

    // ══════════════════════════════════════════════════════════
    // 弹窗
    // ══════════════════════════════════════════════════════════

    /** 关闭弹窗（仅由弹窗内关闭/取消按钮触发，点击蒙层不关闭） */
    function pmCloseModal() { $('#modalOverlay').hide(); }

    // ══════════════════════════════════════════════════════════
    // 事件绑定 — 统一走委托，避免生成 HTML 里塞内联 onclick
    // ══════════════════════════════════════════════════════════

    /** 动作分发表：data-pm-action 值 → 处理函数 */
    var PM_ACTIONS = {
        // 场景列表
        reloadSceneList: function () { pmLoadSceneList(); },
        openScene: function ($el) { pmOpenScene($el.data('scene-id')); },
        // 第 1 步
        reloadCatalog: function () { pmLoadCatalog(); },
        reloadEntities: function () { pmLoadEntities(); },
        selectClass: function ($el) { pmSelectClass($el.data('class-id')); },
        removeEntity: function ($el) { pmRemoveEntity(String($el.data('entity-id'))); },
        // 第 2 步：提示词/场景取数失败后重试
        reloadPrompts: function ($el) { pmLoadPrompts(String($el.data('scene-id'))); },
        // 第 2 步 → 第 3 步：带上当前场景进入「填写场景信息」
        gotoPublish: function ($el) {
            if ($el.data('scene-id')) { pmState.sceneId = String($el.data('scene-id')); }
            pmGoStep(3);
        },
        // 编辑场景 = 走同一套三步向导，从第 ① 步进入（已选实体按 URL 的 scene_id 恢复）
        editScene: function ($el) {
            location.href = '/prompt-manager?step=1&scene_id=' + encodeURIComponent($el.data('scene-id'));
        },
        // 新建场景 = 从第 ① 步开始的新向导（不带 scene_id）
        newScene: function () { location.href = '/prompt-manager?step=1'; },
        deleteScene: function ($el) { pmDeleteScene($el.data('scene-id')); },
        runtimeConfig: function ($el) { pmShowRuntimeConfig($el.data('scene-id')); },
        saveRuntimeConfig: function () { pmSaveRuntimeConfig(); },
        editEntities: function ($el) { pmEditEntities($el.data('scene-id')); },
        newPrompt: function ($el) { pmShowPromptForm($el.data('scene-id'), ''); },
        editPrompt: function ($el) { pmShowPromptForm($el.data('scene-id'), $el.data('prompt-id')); },
        createPrompt: function ($el) { pmCreatePrompt($el.data('scene-id')); },
        updatePrompt: function ($el) { pmUpdatePrompt($el.data('prompt-id'), $el.data('scene-id')); },
        deletePrompt: function ($el) { pmDeletePrompt($el.data('prompt-id'), $el.data('scene-id')); },
        closeModal: function () { pmCloseModal(); }
    };

    /** 回到第 1 步重新选择实体（保留已选集合） */
    function pmEditEntities(sceneId) {
        pmState.sceneId = sceneId || pmState.sceneId;
        // 第 ① 步的类目与已选实体由 pmGoStep(1) 内部按需加载
        pmGoStep(1);
    }

    /** 绑定全部页面事件 */
    function pmBindEvents() {
        // 动作委托 — 覆盖静态按钮与 JS 动态生成的弹窗/卡片
        $(document).on('click', '[data-pm-action]', function (event) {
            var action = $(this).data('pm-action');
            var handler = PM_ACTIONS[action];
            if (!handler) { return; }
            event.preventDefault();
            event.stopPropagation();
            handler($(this));
        });

        // 实体行点击 = 勾选/取消（整行可点）
        // 行容器用 div 而非 label — label 会把点击转发给内部复选框，导致一次点击触发两遍切换
        $(document).on('click', '.pm-entity-row', function (event) {
            if ($(event.target).is('input')) { return; }  // 复选框自身走 change 事件，避免重复处理
            event.preventDefault();
            var $checkbox = $(this).find('input[type="checkbox"]');
            $checkbox.prop('checked', !$checkbox.prop('checked')).trigger('change');
        });

        // 复选框变更 = 唯一勾选入口（原生点击与整行点击都收敛到这里）
        $(document).on('change', '.pm-entity-row input[type="checkbox"]', function () {
            pmToggleEntity(String($(this).val()), this.checked);
        });

        // 实体搜索 — 输入即实时过滤（防抖 250ms 降低请求频率）
        var searchTimer = null;
        $(document).on('input', '#pmEntitySearch', function () {
            clearTimeout(searchTimer);
            searchTimer = setTimeout(function () { pmLoadEntities(); }, 250);
        });

        // 推演弹窗内：节点搜索
        $(document).on('input', '#pmNodeSearch', function () {
            pmState.pickerQuery = $(this).val();
            pmRenderRuntimeConfig();
        });

        // 推演弹窗内：节点勾选
        $(document).on('change', '[data-pm-action="toggleDraftNode"]', function () {
            var nodeId = String($(this).val());
            var draft = pmState.runtimeDraft;
            var index = draft.nodeIds.indexOf(nodeId);
            if (this.checked && index === -1) { draft.nodeIds.push(nodeId); }
            if (!this.checked && index !== -1) { draft.nodeIds.splice(index, 1); }
            pmRenderRuntimeConfig();
        });

        // 推演弹窗内：规则勾选
        $(document).on('change', '[data-pm-action="toggleDraftRule"]', function () {
            var ruleName = String($(this).val());
            var draft = pmState.runtimeDraft;
            var index = draft.ruleNames.indexOf(ruleName);
            if (this.checked && index === -1) { draft.ruleNames.push(ruleName); }
            if (!this.checked && index !== -1) { draft.ruleNames.splice(index, 1); }
        });

        // 步骤 1 主按钮 / 清空 / 全选
        $('#pmNextBtn').on('click', pmGoConfigure);
        $('#pmClearSelected').on('click', pmClearSelected);
        $('#pmSelectAllBtn').on('click', pmSelectAllCurrent);

        // 第 2 步的「返回上一步」由「🧩 重选实体」按钮承担（同样回第 ① 步），不再单独放按钮

        // 场景列表：搜索 + 新建 + 返回列表
        $('#pmSceneSearch').on('input', function () { pmRenderSceneList(); });
        $('#pmNewSceneFromListBtn').on('click', pmStartNewScene);
        $('#pmBackToListBtn').on('click', function () { pmGoStep(0); });

        // 第 3 步
        $('#pmPublishBtn').on('click', pmPublishScene);
        $('#pmBackToStep2Btn').on('click', function () { pmGoStep(2); });
    }

    // ══════════════════════════════════════════════════════════
    // 初始化
    // ══════════════════════════════════════════════════════════

    $(function () {
        var root = $('#pmWizard');
        pmState.sceneId = root.data('scene-id') ? String(root.data('scene-id')) : '';
        var rawStep = String(root.data('step') || '');
        // 无 step = 场景列表（默认入口）；只给 scene_id 不给 step 时直接进入该场景的配置
        var initialStep = rawStep === '' ? (pmState.sceneId ? 2 : 0) : (parseInt(rawStep, 10) || 0);

        pmBindEvents();

        if (initialStep === 0) {
            pmGoStep(0);
            return;
        }
        pmRenderSelected();
        // 类目与已选实体只服务第 ① 步的面板，由 pmGoStep(1) 内部按需加载（见 pmPrepareStepOne）
        pmGoStep(initialStep);
    });
})();
