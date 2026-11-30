// ═══════════════════════════════════════════════
//  对话存储引擎
//  - 对话列表: 每次都从 /api/v1/chats 实时查（纯 DOM 渲染）
//  - 消息内容: 存在浏览器 localStorage（切换对话不丢）
// ═══════════════════════════════════════════════

const MSG_PREFIX = 'chat_msg_';

// ── 消息缓存（仅消息，不含对话元数据）──
function loadMsgs(chatId) { try { var r = localStorage.getItem(MSG_PREFIX + chatId); return r ? JSON.parse(r) : []; } catch (_) { return []; } }
function saveMsgs(chatId, msgs) { if (chatId) localStorage.setItem(MSG_PREFIX + chatId, JSON.stringify(msgs)); }
function deleteMsgs(chatId) { localStorage.removeItem(MSG_PREFIX + chatId); }

function generateUUID() {
    return crypto.randomUUID ? crypto.randomUUID() : 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function(c) { var r = Math.random() * 16 | 0; return (c === 'x' ? r : (r & 0x3 | 0x8)).toString(16); });
}

async function deleteChatSceneBindings(chatId) {
    try { var r = await fetch('/api/v1/chat-scenes/' + chatId); if (r.ok) { var rels = await r.json(); rels.forEach(function(rel) { fetch('/api/v1/chat-scenes/' + rel.id, { method: 'DELETE' }).catch(function(){}); }); } } catch (_) {}
}

async function deleteConversation(chatId) {
    deleteChatSceneBindings(chatId);
    fetch('/api/v1/chats/' + chatId, { method: 'DELETE' }).catch(function(){});
    deleteMsgs(chatId);
}

function formatTime(iso) {
    var d = new Date(iso), now = new Date(), pad = function(n) { return String(n).padStart(2, '0'); };
    if (d.toDateString() === now.toDateString()) return '今天 ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
    var y = new Date(now); y.setDate(y.getDate() - 1);
    if (d.toDateString() === y.toDateString()) return '昨天 ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
    return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
}

// ═══════════════════════════════════════════════
//  全局状态
// ═══════════════════════════════════════════════

var abortController = null, currentChatId = null, currentMessages = [];
var messagesEl = $('#messages')[0], inputEl = $('#input')[0];

var PIPELINE_STEPS = ['意图解析','知识检索','推理校验','图遍历','步骤生成','自校验','方案输出'];
var TOOL_STEP_MAP = {}, currentStepIdx = -1, stepsLoaded = false;

// ═══════════════════════════════════════════════
//  侧边栏渲染 — 每次都从数据库查
// ═══════════════════════════════════════════════

var deleteTargetChatId = null;

async function renderSidebar() {
    var dbChats = [];
    try { var resp = await fetch('/api/v1/chats'); if (resp.ok) dbChats = await resp.json(); } catch (_) {}

    $('#convCount').text(dbChats.length + ' 个对话');

    var $list = $('#conversationList');
    if (!dbChats.length) {
        $list.html('<div style="padding:1.5rem;text-align:center;color:var(--text-dim);font-size:0.8rem;">暂无对话记录<br><br>点击上方按钮开始</div>');
        return;
    }

    var html = '';
    for (var i = 0; i < dbChats.length; i++) {
        var c = dbChats[i], cid = c.id;
        var cls = cid === currentChatId ? ' active' : '';
        html += '<div class="conv-item' + cls + '" onclick="switchConversation(\'' + cid + '\')" title="' + escHtml(c.name || '') + '"><span class="conv-title">' + escHtml(c.name || '新对话') + '</span><span class="conv-meta"><span>' + loadMsgs(cid).length + ' 条消息</span><span>' + formatTime(c.update_time || c.create_time) + '</span></span><div class="conv-actions"><button class="conv-edit" onclick="event.stopPropagation(); editChat(\'' + cid + '\')" title="编辑">✏️</button><button class="conv-delete" onclick="event.stopPropagation(); promptDelete(\'' + cid + '\',\'' + escHtml(c.name || '') + '\')" title="删除">🗑</button></div></div>';
    }
    $list.html(html);
}

function newConversation() { openSceneModal(); }

// ═══════════════════════════════════════════════
//  场景选择器
// ═══════════════════════════════════════════════

var currentEditChatId = null;

function openSceneModal(preselectedSceneIds, preselectedCopeId, preselectedCopeType) {
    $('#sceneSelectModal').css('display', 'flex');
    $('#sceneCheckList').html('<div style="text-align:center;padding:1rem;color:var(--text-dim);"><div class="ot-spinner" style="width:12px;height:12px;margin:0 auto 0.4rem;border:2px solid rgba(0,212,255,0.2);border-top-color:#00d4ff;border-radius:50%;animation:spin 0.6s linear infinite;"></div>加载中...</div>');
    $('#copeVersionSelect').html('<option value="">加载中...</option>');

    // 同时拉普通副本 + 态势副本
    var copeOpts = '';
    var selSandbox = (preselectedCopeType || 'sandbox') === 'sandbox' ? preselectedCopeId : '';
    var selSituation = preselectedCopeType === 'situation' ? preselectedCopeId : '';

    Promise.all([
        fetch('/api/v1/cope-versions').then(function(r) { return r.json(); }).catch(function(){ return []; }),
        fetch('/api/v1/situation-cope-versions').then(function(r) { return r.json(); }).catch(function(){ return []; })
    ]).then(function(results) {
        var sandboxList = results[0] || [], sitList = results[1] || [];
        copeOpts = '<option value="">— 不选择，自动创建新副本 —</option>';
        if (sandboxList.length) {
            copeOpts += '<optgroup label="▸ 沙盘推演副本">';
            sandboxList.forEach(function(cv) {
                var val = 'sandbox:' + cv.id;
                var sel = selSandbox && cv.id === selSandbox ? ' selected' : '';
                copeOpts += '<option value="' + val + '"' + sel + '>' + escHtml(cv.name || cv.id) + ' (初始: ' + escHtml((cv.init_note_name || '—').split(',').join('、')) + ')</option>';
            });
            copeOpts += '</optgroup>';
        }
        if (sitList.length) {
            copeOpts += '<optgroup label="▸ 态势推演副本">';
            sitList.forEach(function(cv) {
                var val = 'situation:' + cv.id;
                var sel = selSituation && cv.id === selSituation ? ' selected' : '';
                copeOpts += '<option value="' + val + '"' + sel + '>' + escHtml(cv.name || cv.id) + ' (初始: ' + escHtml((cv.init_note_name || '—').split(',').join('、')) + ')</option>';
            });
            copeOpts += '</optgroup>';
        }
        $('#copeVersionSelect').html(copeOpts);
    }).catch(function() { $('#copeVersionSelect').html('<option value="">— 加载失败 —</option>'); });

    fetch('/api/v1/scenes').then(function(r) { return r.json(); }).then(function(scenes) {
        if (!scenes.length) { $('#sceneCheckList').html('<div style="text-align:center;padding:1rem;color:var(--text-dim);">暂无可用场景，将直接创建对话</div>'); return; }
        var preIds = preselectedSceneIds || [];
        $('#sceneCheckList').html(scenes.map(function(sc) {
            var isSys = sc.scene_is_system === '1', chk = preIds.indexOf(sc.id) >= 0 ? ' checked' : '';
            return '<label class="scene-check-item' + (chk ? ' selected' : '') + '" data-sid="' + sc.id + '"><input type="checkbox" value="' + sc.id + '"' + chk + ' /><div class="sc-info"><div class="sc-name">' + escHtml(sc.name) + (isSys ? ' <span class="sc-badge">预设</span>' : '') + '</div><div class="sc-desc">' + escHtml(sc.scene_desc || '') + '</div></div></label>';
        }).join(''));
        // jQuery 事件委托
        $('#sceneCheckList').off('click', '.scene-check-item').on('click', '.scene-check-item', function(e) {
            if (e.target.tagName === 'INPUT') return;
            var $cb = $(this).find('input'), v = !$cb.prop('checked');
            $cb.prop('checked', v);
            $(this).toggleClass('selected', v);
        });
        $('#sceneCheckList').off('change', '.scene-check-item input').on('change', '.scene-check-item input', function() {
            $(this).closest('.scene-check-item').toggleClass('selected', this.checked);
        });
    }).catch(function() { $('#sceneCheckList').html('<div style="text-align:center;padding:1rem;color:#ef4444;">加载失败，将直接创建对话</div>'); });
}

function closeSceneModal() {
    $('#sceneSelectModal').css('display', 'none');
    currentEditChatId = null;
    $('#sceneSelectModal h4').text('📋 新建对话');
}

async function editChat(chatId) {
    currentEditChatId = chatId;
    var chatName = '新对话', sceneIds = [], copeId = '', copeType = 'sandbox';
    try { var dr = await fetch('/api/v1/chats/' + chatId); if (dr.ok) { var db = await dr.json(); chatName = db.name || chatName; } } catch (_) {}
    try { var cr = await fetch('/api/v1/chat-cope-versions/' + chatId); if (cr.ok) { var cd = await cr.json(); if (cd && cd.length) { copeId = cd[0].cope_version_id || ''; copeType = cd[0].cope_type || 'sandbox'; } } } catch (_) {}
    try { var sr = await fetch('/api/v1/chat-scenes/' + chatId); if (sr.ok) { var sd = await sr.json(); sceneIds = (sd || []).map(function(s) { return s.scene_id || s.id || ''; }).filter(Boolean); } } catch (_) {}
    $('#sceneSelectModal h4').text('✏️ 编辑对话');
    $('#newChatNameInput').val(chatName);
    openSceneModal(sceneIds, copeId, copeType);
}

function getSelectedSceneIds() {
    return $.makeArray($('#sceneCheckList input[type="checkbox"]:checked').map(function() { return this.value; }));
}

async function confirmNewConversation() {
    var chatName = $('#newChatNameInput').val()?.trim() || '新对话';
    var sceneIds = getSelectedSceneIds();
    // 下拉值格式: "sandbox:id" 或 "situation:id"，拆出 cope_type + cope_id
    var copeVal = ($('#copeVersionSelect').val() || '').split(':');
    var selectedCopeType = copeVal.length > 1 ? copeVal[0] : 'sandbox';
    var selectedCopeId = copeVal.length > 1 ? copeVal[1] : (copeVal[0] || '');
    var isEdit = !!currentEditChatId;
    var chatId = isEdit ? currentEditChatId : generateUUID();

    try { await fetch('/api/v1/chats' + (isEdit ? '/' + chatId : ''), { method: isEdit ? 'PUT' : 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(isEdit ? { name: chatName } : { id: chatId, name: chatName, code: '' }) }); } catch (_) {}

    if (isEdit) {
        try { (await fetch('/api/v1/chat-scenes/' + chatId).then(function(r) { return r.ok ? r.json() : []; })).forEach(function(s) { fetch('/api/v1/chat-scenes/' + s.id, { method: 'DELETE' }).catch(function(){}); }); } catch (_) {}
        // 删旧绑定时传入 cope_type
        try { (await fetch('/api/v1/chat-cope-versions/' + chatId).then(function(r) { return r.ok ? r.json() : []; })).forEach(function(c) { var ct = c.cope_type || 'sandbox'; fetch('/api/v1/chat-cope-versions/' + c.id + '?cope_type=' + ct, { method: 'DELETE' }).catch(function(){}); }); } catch (_) {}
    }
    if (sceneIds.length) fetch('/api/v1/chat-scenes/bind', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ chat_id: chatId, scene_ids: sceneIds }) }).catch(function(){});
    if (selectedCopeId) fetch('/api/v1/chat-cope-versions/bind', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ chat_id: chatId, cope_version_id: selectedCopeId, cope_type: selectedCopeType }) }).catch(function(){});

    closeSceneModal();
    isEdit ? renderSidebar() : switchConversation(chatId);
}

async function switchConversation(chatId, skipUrl) {
    if (currentChatId && currentChatId !== chatId && currentMessages.length) persistCurrentMessages();
    currentChatId = chatId;
    currentMessages = loadMsgs(chatId);

    $('#inferCards').html('<div class="rp-empty">推理结果将在此处以卡片展示</div>');
    $('#inferMeta').text('—');

    if (!skipUrl) { try { var u = new URL(window.location); u.searchParams.set('id', chatId); window.history.replaceState({}, '', u); } catch (_) {} }

    updateChatHeader();
    updateShareUrl();
    $('#chatEmpty').hide();
    renderMessages();
    renderSidebar();
    $('#input').focus();
}

function updateChatHeader() {
    $('.conv-label').html('当前对话 <span class="uuid" id="currentChatId">' + (currentChatId || '').substring(0, 8) + '…</span>');
}

function updateShareUrl() {
    var cid = currentChatId; if (!cid) return;
    var base = window.location.origin + '/api_chat?id=' + cid;
    $('#shareUrl').text(base);
    $('#shareChatId').text(cid.substring(0, 12) + '…');
    $('#curlExample').text('curl -N -X POST ' + window.location.origin + '/api/v1/chat \\\n  -H "Content-Type: application/json" \\\n  -d \'{"messages":[{"role":"user","content":"你好"}],"model":"' + ($('#model-select').val() || '') + '","chat_id":"' + cid + '"}\'');
}

function persistCurrentMessages() {
    if (!currentChatId) return;
    saveMsgs(currentChatId, currentMessages.slice());
    fetch('/api/v1/chats/' + currentChatId, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: '{}' }).catch(function(){});
}

// ═══════════════════════════════════════════════
//  删除确认
// ═══════════════════════════════════════════════

function promptDelete(chatId, title) {
    deleteTargetChatId = chatId;
    $('#deleteModalMsg').text('确定要删除「' + title + '」吗？此操作不可恢复。');
    $('#deleteModal').css('display', 'flex');
}
function closeDeleteModal() {
    deleteTargetChatId = null;
    $('#deleteModal').css('display', 'none');
}
function confirmDelete() {
    if (!deleteTargetChatId) return;
    var wasCurrent = deleteTargetChatId === currentChatId;
    deleteConversation(deleteTargetChatId);
    if (wasCurrent) {
        currentChatId = null; currentMessages = [];
        $('#currentChatId').text('—');
        $('#chatEmpty').show();
        try { var u = new URL(window.location); u.searchParams.delete('id'); window.history.replaceState({}, '', u); } catch (_) {}
        $('#messages').html('<div class="chat-empty" id="chatEmpty"><div class="empty-icon">💬</div><div class="empty-text">选择或创建一个对话开始聊天</div><div class="empty-hint">点击左侧「＋ 新建对话」或选择历史对话</div></div>');
    }
    renderSidebar();
    closeDeleteModal();
}

// ═══════════════════════════════════════════════
//  消息渲染
// ═══════════════════════════════════════════════

function renderMessages() {
    if (!currentMessages.length) { $('#chatEmpty').show(); $('.msg').remove(); return; }
    $('#chatEmpty').hide();
    $('.msg').remove();
    currentMessages.forEach(function(m) {
        $('#messages').append($('<div class="msg ' + m.role + '"><div class="role">' + (m.role === 'user' ? '你' : 'AI') + '</div><div class="content ai-markdown">' + formatMarkdown(m.content || '') + '</div></div>'));
    });
    scrollToBottom();
}

function renderMsg(role, content) {
    var stepsBar = role === 'assistant' ? '<div class="pipeline-steps">' + PIPELINE_STEPS.map(function(s, i) { return '<span class="pipeline-step" id="step-' + i + '">' + (i + 1) + '.' + s + '</span>'; }).join('') + '</div>' : '';
    var contentHtml = role === 'user' ? formatMarkdown(content) : '';
    var $div = $('<div class="msg ' + role + '"><div class="role">' + (role === 'user' ? '你' : 'AI') + '</div>' + stepsBar + '<div class="content ai-markdown">' + contentHtml + '</div></div>');
    $('#messages').append($div);
    $('#chatEmpty').hide();
    scrollToBottom();
    return $div[0];
}

function scrollToBottom() { messagesEl.scrollTop = messagesEl.scrollHeight; }

function markStep(idx, state) { $('#step-' + idx).attr('class', 'pipeline-step ' + state); }

function toolStepIndex(toolName) {
    if (TOOL_STEP_MAP[toolName] !== undefined) return TOOL_STEP_MAP[toolName];
    var m = { search_knowledge_graph:1, search_ontology_models:1, get_ontology_tree:1, get_model_detail:1, call_reasoner:2, list_reasoner_tools:2, traverse_graph:3 };
    return m[toolName] !== undefined ? m[toolName] : -1;
}

// ═══════════════════════════════════════════════
//  推理结果面板
// ═══════════════════════════════════════════════

function openInferPanel(reasonerResult) {
    ReasonerCards.renderFromResult(reasonerResult);
    if (reasonerResult) console.log('[infer] result len:', reasonerResult.length);
}

// ═══════════════════════════════════════════════
//  发送消息（SSE 流式）
// ═══════════════════════════════════════════════

async function send() {
    var text = $('#input').val().trim();
    if (!text || abortController) return;
    if (!currentChatId) { await newConversation(); if (!currentChatId) return; }

    $('#input').val('').prop('disabled', true);
    $('#send-btn').prop('disabled', true);
    $('#stop-btn').show();
    $('#streaming-indicator').show();
    currentStepIdx = -1;
    renderMsg('user', text);
    currentMessages.push({ role: 'user', content: text });
    persistCurrentMessages();

    var $assistantDiv = $(renderMsg('assistant', ''));
    var $contentEl = $assistantDiv.find('.content');

    var copeId = '';
    if (currentChatId) {
        try { var cr = await fetch('/api/v1/chat-cope-versions/' + currentChatId); if (cr.ok) { var cd = await cr.json(); copeId = (cd && cd.length) ? (cd[0].cope_version_id || '') : ''; } } catch (_) {}
    }

    abortController = new AbortController();
    try {
        var resp = await fetch('/api/v1/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ messages: currentMessages.slice(), model: $('#model-select').val(), chat_id: currentChatId || '', cope_version_id: copeId }), signal: abortController.signal });
        var reader = resp.body.getReader(), decoder = new TextDecoder(), full = '', buf = '';

        while (true) {
            var rv = await reader.read(); if (rv.done) break;
            buf += decoder.decode(rv.value, { stream: true });
            var lines = buf.split('\n'), last = lines[lines.length - 1];
            buf = last === '' ? '' : lines.pop();

            for (var li = 0; li < lines.length; li++) {
                var line = lines[li]; if (!line.startsWith('data: ')) continue;
                var data = line.slice(6); if (data === '[DONE]') continue;
                try {
                    var evt = JSON.parse(data), type = evt.type;
                    if (type === 'content') {
                        full += evt.content || '';
                        $contentEl.html(formatMarkdown(full)); scrollToBottom();
                        if (full.indexOf('目标理解') >= 0 && currentStepIdx < 0) { currentStepIdx = 0; markStep(0, 'done'); }
                        if ((full.indexOf('知识依据') >= 0 || full.indexOf('图谱') >= 0) && currentStepIdx < 1) { markStep(0, 'done'); markStep(1, 'active'); currentStepIdx = 1; }
                        if (full.indexOf('执行步骤') >= 0 && currentStepIdx < 4) { for (var i2 = 0; i2 <= 4; i2++) markStep(i2, 'done'); markStep(5, 'active'); currentStepIdx = 5; }
                        if ((full.indexOf('风险') >= 0 || full.indexOf('假设') >= 0) && currentStepIdx < 6) { for (var i3 = 0; i3 <= 6; i3++) markStep(i3, 'done'); currentStepIdx = 6; }
                    } else if (type === 'tool_call') {
                        var tn = evt.tool || 'unknown', si = toolStepIndex(tn);
                        if (si >= 0) { for (var s = 0; s < si; s++) markStep(s, 'done'); markStep(si, 'active'); currentStepIdx = si; }
                        if (tn !== 'call_reasoner') {
                            $contentEl.append($('<div class="tool-call"><div class="tool-call-header" onclick="$(this).parent().toggleClass(\'open\')"><span class="tool-icon">🔧</span><span class="tool-name">' + escHtml(tn) + '</span><span class="tool-args">' + escHtml(JSON.stringify(evt.args || {}).substring(0, 80)) + '</span><span style="font-size:0.65rem;opacity:0.5;">▶</span></div><div class="tool-call-body"><div class="ot-spinner" style="width:12px;height:12px;margin:0.3rem;"></div></div></div>'));
                        }
                    } else if (type === 'tool_result') {
                        var tn2 = evt.tool || 'unknown';
                        if (tn2 === 'call_reasoner') { try { openInferPanel(evt.result || ''); } catch (re) { $('#inferCards').html('<div class="rp-empty" style="color:#ef4444;">❌ 渲染失败: ' + escHtml(String(re)) + '</div>'); } }
                        else { $contentEl.find('.tool-call').each(function() { var $b = $(this).find('.tool-call-body'); if ($(this).find('.tool-name').text() === tn2 && !$b.text().trim()) { var r = evt.result || ''; $b.text(r.length > 800 ? r.substring(0, 800) + '...(截断)' : r); return false; } }); }
                        if (toolStepIndex(tn2) >= 0) markStep(toolStepIndex(tn2), 'done');
                    } else if (type === 'error') { $contentEl.append('<div style="color:#ef4444;padding:0.5rem;">❌ ' + escHtml(evt.error) + '</div>'); }
                } catch(e) { console.error('[SSE] parse error:', e); }
            }
        }
        for (var fi = 0; fi < PIPELINE_STEPS.length; fi++) markStep(fi, 'done');
        currentMessages.push({ role: 'assistant', content: full });
        persistCurrentMessages(); renderSidebar();
    } catch (e) { if (e.name !== 'AbortError') $contentEl.append('<div style="color:#ef4444;padding:0.5rem;">❌ ' + escHtml(e.message) + '</div>'); }
    finally {
        abortController = null;
        $('#input').prop('disabled', false); $('#send-btn').prop('disabled', false);
        $('#stop-btn').hide(); $('#streaming-indicator').hide(); $('#input').focus();
    }
}
function stop() { if (abortController) { abortController.abort(); abortController = null; } }

// ═══════════════════════════════════════════════
//  工具函数
// ═══════════════════════════════════════════════

function formatMarkdown(text) { return window.ChatMessageRenderer ? window.ChatMessageRenderer.render(text) : escHtml(text); }
function escHtml(s) { return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }

// ═══════════════════════════════════════════════
//  初始化
// ═══════════════════════════════════════════════

async function loadPipelineSteps() {
    try { var r = await fetch('/api/v1/pipeline-steps'); if (r.ok) { var d = await r.json(); PIPELINE_STEPS = d.steps.map(function(s) { return s.label; }); TOOL_STEP_MAP = d.tool_step_map || {}; stepsLoaded = true; } } catch (_) {}
}

async function init() {
    loadPipelineSteps();
    await renderSidebar();
    var urlChatId = new URL(window.location).searchParams.get('id') || '';
    if (!urlChatId) { try { var r = await fetch('/api/v1/chats'); if (r.ok) { var list = await r.json(); if (list.length) urlChatId = list[0].id; } } catch (_) {} }
    if (urlChatId) switchConversation(urlChatId);
    $('#input').focus();
}
init();

// ── 对外连接弹窗：点击外部关闭 ──
$(document).on('click', function(e) {
    var $pop = $('#sharePopup');
    if ($pop.hasClass('open') && !$pop.is(e.target) && !$pop.has(e.target).length && !$(e.target).closest('.chat-share-btn').length) $pop.removeClass('open');
});
