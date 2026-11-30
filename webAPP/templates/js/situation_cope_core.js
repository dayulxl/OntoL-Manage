// ====================================================================
// wargame_cope.js — Layer 2: 副本领域服务
// 职责：副本生命周期 / 推理编排 / 副本 CRUD / 推演管理弹窗
// 依赖：wargame_api.js / wargame_store.js / wargame_graph.js
// ====================================================================

// ═══ 副本模式入口 ═══

/** 进入副本（通过 _initCopeFromUrl 拉取数据并展开） */
async function loadCopeGraph(copeId) {
    await _initCopeFromUrl(copeId);
}

/** URL 跳转进入副本模式 */
function enterCopeMode(copeId) {
    window.location.href = '/sandbox-wargame-situation-copy-forward-chain?id=' + copeId;
}

/** 退出副本模式 → 清除状态 → 恢复工具栏 → 全量重载 */
function exitCopeMode() {
    copeModeId = null;
    _hasCopyNodes = false;
    _startNode = null;
    _endNode = null;
    _pinnedNode = null;
    // 隐藏重新克隆按钮
    $('#reReasonBtn').hide();
    window.history.replaceState({}, '', window.location.pathname);
    $('#wargameBtn').text('▶ 推演').css({ borderColor: '#f59e0b', color: '#f59e0b' });
    $('#clearPathBtn').hide();
    $('#copeModeTitle').hide();
    loadAndRender();
}

// ═══ URL ?id= 副本模式初始化 ═══

/**
 * 副本模式入口 — 页面加载 / 进入副本时触发。
 * 拉取副本数据 → 有副本节点→_expandCopeDownstream；无副本节点→显示种子→_doExpand 展开主图
 */
async function _initCopeFromUrl(copeId) {
    try {
        console.log('%c🔍 _initCopeFromUrl 开始 %cID=' + copeId, 'color:#f59e0b;font-weight:bold', 'color:#d4d0c0');
        var resp = await fetch(COPE_API + '/' + copeId + '/graph');
        if (!resp.ok) throw new Error(await resp.text());
        var raw = await resp.json();
        console.log('%c📦 副本数据 %c节点:' + raw.nodes?.length + ' 边:' + raw.edges?.length + ' 种子ID:' + raw.init_note_id, 'color:#f59e0b', 'color:#d4d0c0');
        copeModeId = copeId;
        _hasCopyNodes = (raw.nodes && raw.nodes.length > 0);
        // 工具栏初始化
        $('#reReasonBtn').css('display', 'inline-block');
        // 保留用户本地选择，不覆盖
        var curMode = $('#copeModeSelect').val();
        if (!curMode || curMode === '') $('#copeModeSelect').val(raw.cope_mode);
        var url = new URL(window.location);
        url.searchParams.set('id', copeId);
        window.history.replaceState({}, '', url);
        $('#wargameBtn').text('▶ 推演').css({ borderColor: '#f59e0b', color: '#f59e0b' }).prop('disabled', false);
        var conf = parseFloat(raw.confidence);
        if (!isNaN(conf)) $('#confidenceVal').val(conf.toFixed(2));
        var copeModeMap2 = { '00': '最短路径', '01': '最优模式', '02': '全链路模式', '03': '最小代价', '04': '最大价值' };
        var copeModeText = copeModeMap2[raw.cope_mode];
        var copeName = raw.name || raw.cope_name || '';
        $('#copeModeTitle').show().text('推演名称：' + copeName + '   类型：' + copeModeText + '   初始节点：' + raw.init_note_name + (raw.target_note_name ? ' → ' + raw.target_note_name : ''));
        if (raw.nodes && raw.nodes.length > 0) {
            console.log('%c🟢 有副本节点 → _expandCopeDownstream(' + raw.init_note_id + ')', 'color:#10b981');
            _expandCopeDownstream(raw.init_note_id, 600, 400, raw.nodes, raw.edges, copeName);
        } else {
            var seedId = String(raw.init_note_id);
            var seedName = String(raw.init_note_name);
            console.log('%c🟡 无副本节点 → 种子=' + seedId + ' ' + seedName, 'color:#f59e0b');
            if (!seedId) {
                _clearCanvas();
                $('#nodeCount').text('实体: 0 | 关系: 0');
                return;
            }
            _flushRender([{
                id: seedId, type: 'default',
                position: { x: 200, y: 300 },
                data: { label: seedName, labelType: 'M_ENTITY', props: { name: seedName, ont_type: 'M_ENTITY' }, isSeed: true },
                style: { background: 'rgba(245,158,11,0.12)', border: '2px dashed #f59e0b', borderRadius: '8px', padding: '12px 18px', color: '#f59e0b', fontSize: '13px', fontWeight: 600 },
            }], [], null, '种子: ' + seedName);
            $('#nodeCount').text('初始节点: ' + seedName + '  |  副本: ' + raw.cope_name);
            rfInstance?.fitView({ padding: 0.5, maxZoom: 1.5, duration: 400 });
            _doExpand({ id: seedId, data: { label: seedName, labelType: 'M_ENTITY', props: { name: seedName, ont_type: 'M_ENTITY' } }, position: { x: 200, y: 300 } });
        }
    } catch (e) {
        console.error('%c❌ _initCopeFromUrl 失败:', 'color:#ef4444', e);
        throw e;
    }
}

// ═══ 推理编排 ═══

/** 推演入口 — 副本模式根据 cope_mode 调对应寻路+推理 API；普通模式弹出新增副本弹窗 */
async function wargameStart() {
    if (copeModeId) {
        // ── 副本模式：根据 cope_mode 调用对应推理 API ──
        var d = await fetchCopeMeta(copeModeId);
        if (!d) { alert('副本数据为空'); return; }
        var copeMode = $('#copeModeSelect').val() || d.cope_mode;
        // 雪花 ID 用字符串避免 JS Number 精度丢失（>2^53）
        var initNodeId = String(d.init_note_id || '');
        var targetNodeId = String(d.target_note_id || '');
        var edgeType = d.init_rel_name;
        var confEnable = $('#confidenceEnable');
        var confVal = 0;
        if (!confEnable.length || confEnable.is(':checked')) {
            confVal = parseFloat($('#confidenceVal').val());
            if (isNaN(confVal)) confVal = 0;
        }
        if (!initNodeId) { alert('副本缺少初始节点'); return; }
        // 禁用按钮
        var $btn = $('#wargameBtn');
        if ($btn.length) { $btn.prop('disabled', true).text('⏳ 推演中...'); }
        // 收集 edge_cards
        var allEdgeCards = [];
        var allLogs = [];
        try {
            var reqBody = {
                copy_version: copeModeId,
                cope_mode: copeMode,
                init_node_id: initNodeId,
                target_node_id: targetNodeId,
                edge_type: edgeType,
                weight_mode: d.weight_mode || 'highest',
                cost_prop: (copeMode === '03') ? edgeType : '',
                value_prop: (copeMode === '04') ? edgeType : '',
                confidence_threshold: confVal,
            };
            // 前置条件对齐：把副本级 precondition 作为种子节点初始属性传入推理机（克隆后覆盖种子副本节点再校验）
            if (d.precondition) {
                reqBody.init_node_props = { ontoL_precondition: d.precondition };
            }
            console.log('🚀 [推演] 请求参数:', JSON.stringify(reqBody));
            console.log('🚀 [推演] copeMode=' + copeMode + ' init=' + initNodeId + ' target=' + targetNodeId + ' edgeType=' + edgeType);
            var inferResp = await fetch(COPE_INFER_API + '/' + copeModeId + '/infer-by-mode', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(reqBody),
            });
            if (!inferResp.ok) throw new Error('HTTP ' + inferResp.status + ' — ' + (await inferResp.text().catch(function(){return '';})));
            // 读取 SSE 流
            var reader = inferResp.body.getReader();
            var decoder = new TextDecoder();
            var buffer = '';
            while (true) {
                var chunk = await reader.read();
                if (chunk.done) {
                    // 处理缓冲区剩余的最后一行
                    if (buffer.trim()) {
                        var lastLine = buffer.trim();
                        if (lastLine.startsWith('data: ')) {
                            try {
                                var ev2 = JSON.parse(lastLine.slice(6));
                                console.log('🚀', ev2.step, ev2.event, ev2.message);
                                allLogs.push(ev2.message);
                                if (ev2.event === 'edge_card' && ev2.data) allEdgeCards.push(ev2.data);
                            } catch (e2) {}
                        }
                    }
                    break;
                }
                buffer += decoder.decode(chunk.value, { stream: true });
                var lines = buffer.split('\n');
                buffer = lines.pop() || '';
                for (var i = 0; i < lines.length; i++) {
                    var line = lines[i].trim();
                    if (!line.startsWith('data: ')) continue;
                    try {
                        var ev = JSON.parse(line.slice(6));
                        console.log('🚀', ev.step, ev.event, ev.message);
                        allLogs.push(ev.message);
                        if (ev.event === 'edge_card' && ev.data) allEdgeCards.push(ev.data);
                    } catch (e2) {}
                }
            }
            console.log('✅ 推演完成 — edge_cards:' + allEdgeCards.length);
            await loadCopeGraph(copeModeId);
            // ── 渲染推理结果卡片 ──
            $('#copeResultCards').remove();
            var cardsHtml = '';
            var edgeCards = allEdgeCards;
            var nodeKeys = ['code','ont_type','ontoL_copy_state','ontoL_description','ontoL_impacted_by','ontoL_precondition','ontoL_precondition_val','ontoL_precondition_msg','ontoL_execution','ontoL_execution_val','ontoL_execution_msg'];
            var edgeKeys = ['rel_type','rel_display','ontoL_description','ontoL_impacted_by','ontoL_condition','ontoL_condition_val','ontoL_condition_msg','ontoL_execution','ontoL_execution_val','ontoL_execution_msg'];
            function _propRow(key, val, color) {
                var vs = String(val).length > 80 ? String(val).substring(0,80)+'...' : String(val);
                return '<div style="font-size:0.8rem;padding:0.06rem 0;line-height:1.5;">' +
                    '<span style="color:' + color + ';">' + escHtml(key) + '</span>: ' + escHtml(vs) + '</div>';
            }
            var _secStyle = 'margin-bottom:0.5rem;padding:0.4rem 0.5rem;border-radius:6px;';
            // 渲染一张边计算卡片
            function _edgeCard(ec) {
                var s = ec.source, r = ec.relation, t = ec.target;
                var isOk = ec.status !== '04';
                var bb = ec.blocked_by;
                var border = isOk ? 'rgba(16,185,129,0.35)' : 'rgba(239,68,68,0.45)';
                var hdColor = isOk ? '#10b981' : '#ef4444';
                var statusBadge = isOk ? '✓ 通过' : '✕ 阻断 (' + bb + ')';
                var h = '<div class="icard" data-edge-sf="' + escHtml(String(r.snowflake_id)) + '" draggable="true" style="flex-shrink:0;width:320px;background:var(--bg-card);border:1px solid ' + border + ';border-radius:8px;padding:0.6rem;max-height:560px;overflow-y:auto;cursor:grab;">';
                h += '<div style="color:' + hdColor + ';font-weight:600;font-size:0.88rem;margin-bottom:0.5rem;border-bottom:1px solid ' + border + ';padding-bottom:0.2rem;">' +
                    escHtml(s.name) + ' → ' + escHtml(r.rel_display) + ' → ' + escHtml(t.name) +
                    ' <span style="font-size:0.72rem;font-weight:400;">' + statusBadge + '</span></div>';
                h += '<div class="card-sec" data-nsf="' + escHtml(String(s.snowflake_id)) + '" data-sec="node" style="' + _secStyle + 'background:rgba(245,158,11,0.06);border:1px solid rgba(245,158,11,0.15);cursor:pointer;">';
                h += '<div style="font-size:0.78rem;color:#f59e0b;font-weight:600;margin-bottom:0.15rem;">📦 源节点</div>';
                h += '<div style="font-size:0.72rem;color:var(--text-dim);margin-bottom:0.1rem;">name: ' + escHtml(s.name) + '  sf: ' + escHtml(String(s.snowflake_id)) + '</div>';
                for (var ki = 0; ki < nodeKeys.length; ki++) { var v = s[nodeKeys[ki]]; if (v != null && String(v) !== '') h += _propRow(nodeKeys[ki], v, '#f59e0b'); }
                h += '</div>';
                h += '<div class="card-sec" data-nsf="' + escHtml(String(r.snowflake_id)) + '" data-sec="edge" style="' + _secStyle + 'background:rgba(16,185,129,0.05);border:1px solid rgba(16,185,129,0.12);cursor:pointer;">';
                h += '<div style="font-size:0.78rem;color:#10b981;font-weight:600;margin-bottom:0.15rem;">🔗 关系</div>';
                h += '<div style="font-size:0.72rem;color:var(--text-dim);margin-bottom:0.1rem;">type: ' + escHtml(r.rel_display) + '  sf: ' + escHtml(String(r.snowflake_id)) + '</div>';
                for (var ki = 0; ki < edgeKeys.length; ki++) { var v = r[edgeKeys[ki]]; if (v != null && String(v) !== '') h += _propRow(edgeKeys[ki], v, '#10b981'); }
                h += '</div>';
                h += '<div class="card-sec" data-nsf="' + escHtml(String(t.snowflake_id)) + '" data-sec="node" style="' + _secStyle + 'background:rgba(59,130,246,0.05);border:1px solid rgba(59,130,246,0.12);cursor:pointer;">';
                h += '<div style="font-size:0.78rem;color:#60a5fa;font-weight:600;margin-bottom:0.15rem;">📦 目标节点</div>';
                h += '<div style="font-size:0.72rem;color:var(--text-dim);margin-bottom:0.1rem;">name: ' + escHtml(t.name) + '  sf: ' + escHtml(String(t.snowflake_id)) + '</div>';
                for (var ki = 0; ki < nodeKeys.length; ki++) { var v = t[nodeKeys[ki]]; if (v != null && String(v) !== '') h += _propRow(nodeKeys[ki], v, '#60a5fa'); }
                h += '</div>';
                return h + '</div>';
            }
            if (edgeCards.length > 0) {
                var passedCnt = 0, blockedCnt = 0;
                for (var ei = 0; ei < edgeCards.length; ei++) {
                    if (edgeCards[ei].status !== '04') passedCnt++; else blockedCnt++;
                }
                console.log('%c📊 边计算: ' + edgeCards.length + ' (通过:' + passedCnt + ' 阻断:' + blockedCnt + ')', 'color:#f59e0b;font-weight:bold');
                for (var ei = 0; ei < edgeCards.length; ei++) {
                    cardsHtml += _edgeCard(edgeCards[ei]);
                }
            } else {
                // 推理未产生 edge_card，日志在 console 查看
                console.log('%c📊 推理日志数: ' + allLogs.length, 'color:#f59e0b;font-weight:bold');
                console.table(allLogs);
            }
            // 拼接日志
            var logsHtml = '';
            for (var li = 0; li < allLogs.length; li++) {
                logsHtml += '<div style="font-size:0.7rem;color:var(--text-dim);padding:0.1rem 0;">' + escHtml(allLogs[li]) + '</div>';
            }
            if (!cardsHtml) cardsHtml = '<div style="color:#9ca18c;font-size:0.75rem;padding:0.5rem;">推理未产生数据</div>';
            cardsHtml = '<div style="padding:0 0 8px 0;max-height:200px;overflow-y:auto;">' + logsHtml + '</div>' + cardsHtml;
            // 左侧面板
            var ecPassed = edgeCards.filter(function(x){return x.status!==ReasonerCards.BLOCKED;}).length;
            var ecBlocked = edgeCards.length - ecPassed;
            var $resultDiv = $('<div id="copeResultCards" style="position:fixed;top:148px;left:0;right:0;z-index:30;display:flex;padding:0 0 10px 0;"></div>');
            $resultDiv.append(
                '<div style="flex-shrink:0;display:flex;flex-direction:column;align-items:center;justify-content:flex-start;padding:0.3rem 0.8rem 0.5rem;margin-left:16px;background:var(--bg-mid);border:1px solid var(--border);border-radius:8px;width:175px;">'
                + '<span style="color:#10b981;font-weight:600;font-size:0.88rem;white-space:nowrap;margin-top:15px;">\u{1F4CB} 推理结果</span>'
                + '<br>'
                + '<span style="font-size:0.65rem;color:#9ca18c;text-align:center;line-height:1.3;">种子:' + escHtml(initNodeId) + '</span>'
                + '<span style="font-size:0.65rem;color:#9ca18c;text-align:center;line-height:1.3;">副本:' + escHtml(copeModeId) + '</span>'
                + '<div></div>'
                + '<div></div>'
                + '<br>'
                + '<br>'
                + '<span style="font-size:0.7rem;color:#10b981;white-space:nowrap;">' + ecPassed + ' 通过</span>'
                + (ecBlocked > 0 ? '<span style="font-size:0.7rem;color:#ef4444;white-space:nowrap;">' + ecBlocked + ' 阻断</span>' : '')
                + '<button class="cope-result-close" style="margin-top:0.2rem;background:none;border:none;color:#9ca18c;cursor:pointer;font-size:0.8rem;">✕ 关闭</button>'
                + '<button class="cope-cards-toggle" style="margin-top:0.3rem;background:none;border:1px solid var(--border);color:var(--text-dim);cursor:pointer;font-size:0.65rem;padding:0.1rem 0.4rem;border-radius:4px;">▼ 展开</button>'
                + '</div>'
                + '<div style="flex:1;min-width:0;display:flex;flex-direction:column;">'
                + '<div class="cope-cards-scroll" style="flex:1;overflow-x:auto;overflow-y:hidden;display:flex;gap:0.6rem;padding:0 16px 0 0.6rem;min-width:0;max-height:260px;">'
                + cardsHtml + '</div>'
                + '</div>'
            );
            $resultDiv.find('.cope-result-close').on('click', function() { $resultDiv.remove(); });
            $resultDiv.find('.cope-cards-toggle').on('click', function() {
                var $scroll = $resultDiv.find('.cope-cards-scroll');
                if ($scroll.css('overflow-y') === 'auto') {
                    $scroll.css({ maxHeight: '260px', overflowY: 'hidden' });
                    $(this).text('▼ 展开');
                } else {
                    $scroll.css({ maxHeight: 'none', overflowY: 'auto' });
                    $(this).text('▲ 收起');
                }
            });
            // 卡片拖拽排序
            (function() {
                var $scroll = $resultDiv.find('.cope-cards-scroll');
                $scroll.on('dragstart', '.icard', function(e) {
                    $(this).css('opacity', '0.5').addClass('dragging');
                    e.originalEvent.dataTransfer.effectAllowed = 'move';
                    e.originalEvent.dataTransfer.setData('text/plain', '');
                });
                $scroll.on('dragend', '.icard', function() {
                    $(this).css('opacity', '').removeClass('dragging');
                    $scroll.find('.icard').css('box-shadow', '');
                });
                $scroll.on('dragover', '.icard', function(e) {
                    e.preventDefault();
                    e.originalEvent.dataTransfer.dropEffect = 'move';
                    $scroll.find('.icard').css('box-shadow', '');
                    $(this).css('box-shadow', '0 0 0 2px ' + ($(this).hasClass('blocked') ? '#ef4444' : '#10b981'));
                });
                $scroll.on('drop', '.icard', function(e) {
                    e.preventDefault();
                    var $src = $scroll.find('.icard.dragging');
                    var $tgt = $(this);
                    if (!$src.length || $src.is($tgt)) return;
                    // 判断插入方向
                    var srcIdx = $scroll.find('.icard').index($src);
                    var tgtIdx = $scroll.find('.icard').index($tgt);
                    if (srcIdx < tgtIdx) $tgt.after($src); else $tgt.before($src);
                });
            })();
            $('body').append($resultDiv);
        } catch (e) {
            console.error('❌ 推理失败:', e.message);
            $('#copeResultCards').remove();
            var $errDiv = $('<div id="copeResultCards" style="position:fixed;top:100px;left:16px;right:466px;z-index:30;max-width:500px;"></div>');
            $errDiv.append(
                '<div style="background:var(--bg-modal);border:1px solid rgba(239,68,68,0.3);border-radius:8px;padding:1rem;">'
                + '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.5rem;">'
                + '<span style="color:#ef4444;font-weight:600;">❌ 推理失败</span>'
                + '<button class="cope-result-close" style="background:none;border:none;color:#9ca18c;cursor:pointer;font-size:1rem;">✕</button>'
                + '</div>'
                + '<div style="font-size:0.75rem;color:#9ca18c;">接口: /cope-versions/' + escHtml(copeModeId) + '/infer-by-mode</div>'
                + '<div style="white-space:pre-wrap;user-select:text;font-size:0.72rem;color:#f87171;margin-top:0.3rem;"><b>报错:</b>\n' + escHtml(e.message) + '</div>'
                + '</div>'
            );
            $errDiv.find('.cope-result-close').on('click', function() { $errDiv.remove(); });
            $('body').append($errDiv);
        }
        return;
    }
    // ── 普通模式：弹出新增副本弹窗 ──
    if (!_startNode) {
        alert('请先点击画布中的一个实体节点作为初始节点');
        return;
    }
    closeSidebar();
    var startProps = _startNode.data?.props;
    var startName = startProps ? startProps.name : '';
    var startId = String(_startNode.id);
    var targetId = '';
    var targetName = '';
    if (_endNode) {
        var endProps = _endNode.data?.props;
        targetName = endProps ? endProps.name : '';
        targetId = String(_endNode.id);
    }
    newCopeCard(startId, startName, targetId, targetName);
}

/** 更新推演按钮文案 + 清空按钮显隐 */
function updateWargameBtnLabel() {
    var $btn = $('#wargameBtn');
    var $clearBtn = $('#clearPathBtn');
    if (!_startNode) {
        $btn.text('▶ 新建副本').css({ borderColor: '#f59e0b', color: '#f59e0b' });
        $clearBtn.hide();
        return;
    }
    $clearBtn.show();
    var startName = _startNode.data?.props?.name;
    var label = '▶ 推演: ' + (startName ? startName.substring(0, 12) : '');
    if (_endNode) {
        var endName = _endNode.data?.props?.name;
        label += ' → ' + (endName ? endName.substring(0, 12) : '');
    }
    $btn.text(label).css({ borderColor: '#f59e0b', color: '#f59e0b' });
}

/** 清空寻路选中 → 重新来 */
function clearPathSelection() {
    _startNode = null;
    _endNode = null;
    _pinnedNode = null;
    // 清空搜索框
    $('#searchInput').val('');
    // 退出搜索模式 + 刷新画布
    _searchMode = false;
    loadAndRender();
    updateWargameBtnLabel();
    console.log('🔄 寻路选中已清空，画布已刷新');
}

// ═══ 副本 CRUD ═══

/** 状态编码 → {label, cls} */
function getStatusLabel(code) {
    var labels = window._ontol && window._ontol.statusLabels;
    var label = (labels && labels[code]) ? labels[code] : code;
    return { label: label, cls: 's' + code };
}

/** 拉取副本列表 → 渲染卡片 */
async function refreshCopeCards() {
    var $el = $('#copeCards');
    try {
        var rows = await fetchCopeVersions();
        if (!rows.length) {
            $el.html('<div style="text-align:center;padding:1.5rem;color:var(--text-dim);">暂无推演副本<br><span style="font-size:0.7rem;">在画布中点击初始节点 → 再点击目标节点 → 点工具栏「推演」按钮创建</span></div>');
            return;
        }
        $el.html(rows.map(function(r) {
            var st = getStatusLabel(r.cope_version_status);
            return '<div class="cope-card">'
                + '<span class="cope-status ' + st.cls + '">' + st.label + '</span>'
                + '<div class="card-name" title="' + escHtml(r.name) + '">' + escHtml(r.name) + '</div>'
                + '<div class="card-node">🔗 ' + escHtml(r.init_note_name) + '</div>'
                + '<div class="card-meta">'
                + '<span>' + String(r.create_time).substring(0,10) + '</span>'
                + '<span>' + escHtml(String(r.description).substring(0,12)) + '</span>'
                + '</div>'
                + '<div class="card-actions">'
                + '<button class="btn-enter" onclick="enterCopeMode(\'' + r.id + '\')">▶ 进入</button>'
                + '<button class="btn-edit" onclick="editCopeVersion(\'' + r.id + '\')">✏ 编辑</button>'
                + '<button class="btn-del-nodes" onclick="promptDelCopeNodes(\'' + r.id + '\',\'' + escAttr(r.name) + '\')">🗑 删除推演数据</button>'
                + '<button class="btn-del" onclick="delCopeVersion(\'' + r.id + '\',\'' + escAttr(r.name) + '\')">✕ 删除</button>'
                + '</div></div>';
        }).join(''));
    } catch (e) {
        $el.html('<div style="text-align:center;padding:1rem;color:#ef4444;">加载失败: ' + escHtml(e.message) + '</div>');
    }
}

// ── 弹窗控制 ──

async function openCopeModal() { $('#copeModal').css('display', 'flex'); await refreshCopeCards(); }
function closeCopeModal() { $('#copeModal').hide(); }
function closeCopeEditModal() { $('#copeEditModal').hide(); currentEditCopeId = null; }

/** 根据初始节点查询下游边类型，填充初始方向下拉框。
 *  @param {string} nodeId - 初始节点 snowflake_id
 *  @param {string} selectedVal - 当前已选值（编辑时回填），新增时传 ''
 *  @param {string} [selId] - 下拉框选择器，默认 '#copeEditInitRel'
 */
async function _loadInitRelOptions(nodeId, selectedVal, selId) {
    selId = selId || '#copeEditInitRel';
    var $sel = $(selId);
    if (!$sel.length) return;
    // 先显示加载中
    $sel.html('<option value="">-- 加载中... --</option>');
    if (!nodeId) {
        $sel.html('<option value="">-- 无初始节点 --</option>');
        return;
    }
    // 查初始节点的下游邻域（depth=1），获取所有出边类型
    var edgeTypes = [];
    try {
        var resp = await fetch(API + '/neighborhood/' + encodeURIComponent(nodeId) + '?direction=downstream&depth=1');
        if (resp.ok) {
            var data = await resp.json();
            var neighbors = data.neighbors || [];
            // 收集去重的边类型
            var seen = {};
            for (var i = 0; i < neighbors.length; i++) {
                var edgeType = neighbors[i].edge && neighbors[i].edge.type;
                if (edgeType && !seen[edgeType]) {
                    seen[edgeType] = true;
                    edgeTypes.push(edgeType);
                }
            }
        }
    } catch (e) {
        console.warn('查询初始节点下游边类型失败:', e);
    }
    // 构建下拉选项
    var html = '<option value="">-- 不限制 --</option>';
    for (var j = 0; j < edgeTypes.length; j++) {
        var t = edgeTypes[j];
        var sel = (t === selectedVal) ? ' selected' : '';
        html += '<option value="' + escHtml(t) + '"' + sel + '>' + escHtml(t) + '</option>';
    }
    $sel.html(html);
}

// ── 新增 ──

function newCopeCard(nodeId, nodeName, targetNodeId, targetNodeName) {
    currentEditCopeId = null;
    $('#copeEditTitle').text('新增副本');
    $('#copeEditName').val('');
    $('#copeEditNodeId').val(nodeId);
    $('#copeEditNodeName').val(nodeName);
    $('#copeEditTargetId').val(targetNodeId);
    $('#copeEditTargetName').val(targetNodeName);
    $('#copeEditMode').val('00');
    $('#copeEditMaxDepth').val('10');
    $('#copeEditStatus').val('00');
    $('#copeEditConfidence').val('0');
    $('#copeEditDesc').val('');
    $('#copeEditPrecondition').val('');
    $('#copeEditWeightMode').val('highest');
    // 根据初始节点查询下游边类型，填充下拉框
    _loadInitRelOptions(nodeId, '');
    $('#copeEditModal').css('display', 'flex');
}

// ── 编辑 ──

async function editCopeVersion(copeId) {
    currentEditCopeId = copeId;
    $('#copeEditTitle').text('编辑副本');
    try {
        var rows = await fetchCopeVersions();
        var row = rows.find(function(r) { return r.id === copeId; });
        if (!row) throw new Error('记录不存在');
        $('#copeEditName').val(row.name);
        $('#copeEditNodeId').val(row.init_note_id);
        $('#copeEditNodeName').val(row.init_note_name);
        $('#copeEditTargetId').val(row.target_note_id);
        $('#copeEditTargetName').val(row.target_note_name);
        var initRelVal = row.init_rel_name || row.init_rel_id || '';
        $('#copeEditMode').val(row.cope_mode);
        $('#copeEditMaxDepth').val(row.max_depth);
        $('#copeEditStatus').val(row.cope_version_status);
        $('#copeEditDesc').val(row.description);
        $('#copeEditConfidence').val(row.confidence);
        $('#copeEditPrecondition').val(row.precondition || '');
        $('#copeEditWeightMode').val(row.weight_mode || 'highest');
        // 根据初始节点查询下游边类型，填充下拉框并选中已有值
        _loadInitRelOptions(row.init_note_id, initRelVal);
        $('#copeEditModal').css('display', 'flex');
    } catch (e) { alert('加载失败: ' + e.message); }
}

// ── 保存 ──

async function saveCopeVersion() {
    var body = {
        name: $('#copeEditName').val().trim(),
        cope_version_status: $('#copeEditStatus').val(),
        cope_mode: $('#copeEditMode').val(),
        max_depth: parseInt($('#copeEditMaxDepth').val()),
        description: $('#copeEditDesc').val().trim(),
        confidence: parseFloat($('#copeEditConfidence').val()),
        precondition: $('#copeEditPrecondition').val().trim(),
        weight_mode: $('#copeEditWeightMode').val() || 'highest',
    };
    var initNoteId = $('#copeEditNodeId').val().trim();
    var initNoteName = $('#copeEditNodeName').val().trim();
    var targetNoteId = $('#copeEditTargetId').val().trim();
    var targetNoteName = $('#copeEditTargetName').val().trim();
    var initRelVal = $('#copeEditInitRel').val().trim();
    var initRelId = initRelVal;
    var initRelName = initRelVal;
    if (!body.name) { alert('副本名称不能为空'); return; }
    if (!initNoteId) { alert('初始节点ID不能为空'); return; }
    if (!targetNoteId) { alert('目标节点ID不能为空'); return; }
    var isNew = !currentEditCopeId;
    try {
        var resp, savedId;
        if (currentEditCopeId) {
            resp = await fetch(COPE_API + '/' + currentEditCopeId, {
                method: 'PUT', headers: {'Content-Type':'application/json'},
                body: JSON.stringify(body),
            });
        } else {
            resp = await fetch(COPE_API, {
                method: 'POST', headers: {'Content-Type':'application/json'},
                body: JSON.stringify(body),
            });
        }
        if (!resp.ok) {
            var errData = await resp.json().catch(function(){ return {}; });
            var errMsg = '';
            if (errData.detail && Array.isArray(errData.detail)) {
                errMsg = errData.detail.map(function(e) { return e.msg; }).filter(Boolean).join('; ');
            } else if (errData.detail) {
                errMsg = String(errData.detail);
            } else {
                errMsg = 'HTTP ' + resp.status;
            }
            alert('保存失败: ' + errMsg);
            return;
        }
        if (!currentEditCopeId) {
            var saved = await resp.json();
            savedId = saved.id;
        } else {
            savedId = currentEditCopeId;
        }
        if (savedId && (initNoteId || initNoteName)) {
            await fetch(COPE_API + '/' + savedId + '/relation', {
                method: 'PUT', headers: {'Content-Type':'application/json'},
                body: JSON.stringify({ ontol_cope_config_id: savedId, init_note_id: initNoteId, init_note_name: initNoteName, target_note_id: targetNoteId, target_note_name: targetNoteName, init_rel_id: initRelId, init_rel_name: initRelName }),
            }).catch(function(e) { console.error('保存初始节点关系失败: ' + e.message); });
        }
        closeCopeEditModal();
        if (isNew && savedId) {
            // 新建副本直接进入副本页，用户手动点推演触发克隆+推理
            enterCopeMode(savedId);
        } else {
            await refreshCopeCards();
        }
    } catch (e) { alert('保存失败: ' + e.message); }
}

// ── 删除 ──

async function delCopeVersion(copeId, name) {
    if (!confirm('确定删除副本「' + name + '」？')) return;
    try {
        await fetch(COPE_API + '/' + copeId, { method: 'DELETE' });
        await refreshCopeCards();
    } catch (e) { alert('删除失败: ' + e.message); }
}

function promptDelCopeNodes(copeId, name) {
    pendingDelCopeNodesId = copeId;
    $('#copeDelNodesMsg').text('确定删除副本「' + name + '」在图数据库中的所有节点吗？\n\n将删除 Memgraph 中所有 copy_version = "' + copeId + '" 的节点。此操作不可恢复！');
    $('#copeDelNodesModal').css('display', 'flex');
}

function closeCopeDelNodesModal() {
    $('#copeDelNodesModal').hide();
    pendingDelCopeNodesId = null;
}

async function confirmDeleteCopeNodes() {
    if (!pendingDelCopeNodesId) return;
    try {
        const r = await fetch(COPE_API + '/' + pendingDelCopeNodesId + '/nodes', { method: 'DELETE' });
        const data = await r.json();
        alert('已删除 ' + data.node_count + ' 个图节点');
    } catch (e) { alert('删除失败: ' + e.message); }
    closeCopeDelNodesModal();
    await refreshCopeCards();
}
