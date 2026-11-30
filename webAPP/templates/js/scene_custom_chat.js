(function () {
    var root = document.querySelector('.contract-assistant');
    var form = document.getElementById('sceneCustomChatForm');
    var history = document.getElementById('sceneCustomChatHistory');
    var input = document.getElementById('sceneCustomChatInput');
    var model = document.getElementById('sceneCustomChatModel');
    var sendButton = document.getElementById('sceneCustomChatSend');
    if (!root || !form || !history || !input || !model || !sendButton) return;

    var sceneId = root.dataset.sceneId;
    var publicContract = root.dataset.publicContract === 'true';
    function newChatId() {
        var unique = window.crypto && window.crypto.randomUUID
            ? window.crypto.randomUUID() : Date.now() + '-' + Math.random().toString(36).slice(2);
        return 'scene-page-' + sceneId + '-' + unique;
    }
    var chatId = newChatId();
    var externalContext = window.val || {};
    var externalActor = {
        login_user: String(externalContext.loginid || '').trim(),
        org_department: ''
    };
    var messages = [];
    var controller = null;
    var userInfoRequested = false;
    var conversationVersion = 0;

    var activityStyle = document.createElement('style');
    activityStyle.textContent = '.contract-message-status{display:flex;align-items:center;gap:.4rem;margin:-.15rem 0 .5rem;color:var(--text-dim);font-size:.72rem;font-variant-numeric:tabular-nums;line-height:1.4}.contract-message-status.is-running::before{content:"";width:.45rem;height:.45rem;flex:none;border-radius:50%;background:var(--accent);animation:scene-chat-pulse 1.4s ease-in-out infinite}@keyframes scene-chat-pulse{50%{opacity:.35;transform:scale(.75)}}@media(prefers-reduced-motion:reduce){.contract-message-status.is-running::before{animation:none}}';
    document.head.appendChild(activityStyle);

    function syncSendButton() {
        sendButton.disabled = Boolean(controller) || !input.value.trim();
    }

    function emptyStateMarkup() {
        var title = root.dataset.welcomeTitle;
        if (!title) return '<div class="contract-chat-placeholder">合同智审助手</div>';
        var description = root.dataset.welcomeDescription || '';
        return '<div class="contract-chat-placeholder"><div class="contract-welcome">' +
            '<div class="contract-welcome-avatar" aria-hidden="true">AI</div>' +
            '<h2 class="contract-welcome-title">' + escapeHtml(title) + '</h2>' +
            '<p class="contract-welcome-description">' + escapeHtml(description) + '</p>' +
            '</div></div>';
    }

    function escapeHtml(value) {
        return String(value || '').replace(/&/g, '&amp;').replace(/</g, '&lt;')
            .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }

    function renderMarkdown(value) {
        return window.ChatMessageRenderer ? window.ChatMessageRenderer.render(value) : escapeHtml(value);
    }

    function apiFetch(url, options) {
        options = options || {};
        var headers = new Headers(options.headers || {});
        try {
            var session = JSON.parse(localStorage.getItem('ontol_session') || 'null');
            if (session && session.token) headers.set('Authorization', 'Bearer ' + session.token);
        } catch (error) { /* Anonymous access remains supported. */ }
        options.headers = headers;
        return fetch(url, options);
    }

    function messageMarkup(message) {
        var assistant = message.role !== 'user';
        var content = renderMarkdown(message.content);
        var duration = assistant && Number.isFinite(message.elapsedSeconds)
            ? '<div class="contract-message-status">' + escapeHtml(message.durationLabel || '用时') + ' · ' + message.elapsedSeconds + ' 秒</div>' : '';
        return '<article class="contract-message-row ' + (assistant ? 'assistant' : 'user') + '">' +
            (assistant ? '<div class="contract-message-avatar" aria-hidden="true">✦</div>' : '') +
            '<div class="contract-message-bubble"><div class="contract-message-role">' + (assistant ? '合同智审助手' : '我') + '</div>' + duration + '<div class="contract-message-content ai-markdown">' + content + '</div></div></article>';
    }

    function renderMessages() {
        history.innerHTML = messages.length ? messages.map(messageMarkup).join('') : emptyStateMarkup();
        history.scrollTop = history.scrollHeight;
    }

    function appendAssistant() {
        var wrapper = document.createElement('div');
        wrapper.innerHTML = messageMarkup({ role: 'assistant', content: '' });
        var element = wrapper.firstElementChild;
        history.appendChild(element);
        var status = document.createElement('div');
        status.className = 'contract-message-status is-running';
        status.setAttribute('aria-live', 'off');
        element.querySelector('.contract-message-content').before(status);
        history.scrollTop = history.scrollHeight;
        return { element: element, content: element.querySelector('.contract-message-content'), status: status };
    }

    function startActivity(status) {
        var startedAt = Date.now();
        var phase = '思考中';
        var interval = setInterval(update, 1000);
        function seconds() { return Math.floor((Date.now() - startedAt) / 1000); }
        function update() { status.textContent = phase + ' · ' + seconds() + ' 秒'; }
        update();
        return {
            generating: function () { phase = '生成中'; update(); },
            finish: function (label) {
                clearInterval(interval);
                status.classList.remove('is-running');
                status.textContent = label + ' · ' + seconds() + ' 秒';
                return seconds();
            }
        };
    }

    function appendAssistantNotice(content) {
        messages.push({ role: 'assistant', content: content });
        if (history.querySelector('.contract-chat-placeholder')) history.innerHTML = '';
        var runningStatus = history.querySelector('.contract-message-status.is-running');
        var position = runningStatus ? runningStatus.closest('.contract-message-row') : history;
        position.insertAdjacentHTML(runningStatus ? 'beforebegin' : 'beforeend', messageMarkup(messages[messages.length - 1]));
        history.scrollTop = history.scrollHeight;
    }

    async function getJson(url, options) {
        var response = await apiFetch(url, options);
        var payload = await response.json().catch(function () { return {}; });
        if (!response.ok) throw new Error(payload.detail || '查询服务不可用');
        return payload;
    }

    function getWorkcode() {
        var value = String(externalContext.workcode || '').trim();
        var embedded = value.match(/[?&]workcode=([^&\s]+)/i);
        return embedded ? embedded[1] : value;
    }

    async function greetWithUserInfo() {
        if (userInfoRequested) return;
        userInfoRequested = true;
        var greetingVersion = conversationVersion;
        var workcode = getWorkcode();
        if (!workcode) return;
        try {
            var userInfoPath = publicContract ? '/api/v1/public/contract-assistant/user-info' : '/api/v1/aisupport/user-info';
            var user = await getJson(userInfoPath + '?workcode=' + encodeURIComponent(workcode));
            if (greetingVersion !== conversationVersion) return;
            if (!user.status) {
                appendAssistantNotice('你好。' + (user.msg || '未找到对应用户。'));
                return;
            }
            externalActor.login_user = String(user.lastname || user.loginid || externalActor.login_user).trim();
            externalActor.org_department = String(user.departmentName || user.departmentMark || '').trim();
            var identity = user.lastname || user.loginid || externalContext.loginid || '您';
            var department = user.departmentName || user.departmentMark;
            appendAssistantNotice('你好，' + identity + '。' + (department ? '所属部门：' + department + '。' : ''));
        } catch (error) {
            if (greetingVersion === conversationVersion) appendAssistantNotice('你好。暂时无法获取用户信息。');
        }
    }

    function formatValidation(result) {
        var summary = result.summary || {};
        var lines = ['合同 ' + result.requestid + ' 的检查结果',
            '\n本次涉及' + (summary.steps || 0) + '个项目。',
            '其中' + (summary.passed_checks || 0) + '项通过、' +
            (summary.failed_checks || 0) + '项未通过、' +
            ((summary.pending_checks || []).length) + '项待确认。'];
        if (summary.pending_checks && summary.pending_checks.length) {
            lines.push('待确认项目：' + summary.pending_checks.join('、') + '。');
        }
        lines.push('\n影响情况：' + (summary.influences && summary.influences.length
            ? '\n' + summary.influences.map(function (item) { return '• ' + item; }).join('\n')
            : '暂无具体影响原因。'));
        lines.push('\n目前结果：' + (summary.conclusion || '尚无具体项目的检查结论。'));
        return lines.join('\n');
    }

    async function readStream(body, handleEvent) {
        var reader = body.getReader();
        var decoder = new TextDecoder();
        var pending = '';
        while (true) {
            var chunk = await reader.read();
            if (chunk.done) return;
            pending += decoder.decode(chunk.value, { stream: true });
            var lines = pending.split('\n');
            pending = lines.pop();
            lines.forEach(function (line) {
                if (!line.startsWith('data: ') || line === 'data: [DONE]') return;
                handleEvent(JSON.parse(line.slice(6)));
            });
        }
    }

    async function sendMessage(text, options) {
        var content = (text || input.value).trim();
        if (!content || controller || (!model.value && !(options && options.validateContract))) return;
        options = options || {};
        messages.push({ role: 'user', content: content });
        input.value = '';
        renderMessages();
        input.disabled = true;
        sendButton.disabled = true;
        controller = new AbortController();
        var requestController = controller;
        var requestVersion = conversationVersion;
        var assistant = appendAssistant();
        var activity = startActivity(assistant.status);
        try {
            var answer = '';
            if (options.validateContract) {
                if (!externalContext.requestid) throw new Error('链接中缺少合同流程编号');
                var result = await getJson('/api/v1/public/contract-assistant/validate?requestid=' +
                    encodeURIComponent(externalContext.requestid), { method: 'POST', signal: requestController.signal });
                if (requestVersion !== conversationVersion) { activity.finish('已停止'); return; }
                answer = formatValidation(result);
                var validationSeconds = activity.finish('用时');
                assistant.content.innerHTML = renderMarkdown(answer);
                messages.push({ role: 'assistant', content: answer, elapsedSeconds: validationSeconds });
                return;
            }
            var requestMessages = messages.slice();
            var response = await apiFetch('/api/v1/public/scene-chat/chat', {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: requestController.signal,
                body: JSON.stringify({ messages: requestMessages, model: model.value, scene_ids: [sceneId],
                    chat_id: chatId, login_user: externalActor.login_user || null,
                    org_department: externalActor.org_department || null }),
            });
            if (!response.ok || !response.body) throw new Error('对话请求失败');
            await readStream(response.body, function (event) {
                if (event.type === 'content') { activity.generating(); answer += event.content || ''; assistant.content.innerHTML = renderMarkdown(answer); }
                if (event.type === 'error') throw new Error(event.error || 'AI 响应失败');
            });
            var elapsedSeconds = activity.finish('用时');
            if (requestVersion === conversationVersion) {
                var finalAnswer = answer || '未返回可显示的文本。';
                assistant.content.innerHTML = renderMarkdown(finalAnswer);
                messages.push({ role: 'assistant', content: finalAnswer, elapsedSeconds: elapsedSeconds });
            }
        } catch (error) {
            var durationLabel = error.name === 'AbortError' ? '已停止' : '已中断';
            var failureSeconds = activity.finish(durationLabel);
            if (requestVersion !== conversationVersion) return;
            var failure = error.name === 'AbortError' ? '对话已停止。' : '请求失败：' + error.message;
            if (options.validateContract && error.name !== 'AbortError') {
                failure = error.message === '链接中缺少合同流程编号'
                    ? error.message + '，无法开始检查。'
                    : '本次合同检查未能完成，请稍后重试。';
            }
            assistant.content.innerHTML = renderMarkdown(failure);
            messages.push({ role: 'assistant', content: failure, elapsedSeconds: failureSeconds, durationLabel: durationLabel });
        } finally {
            if (controller === requestController) {
                controller = null;
                input.disabled = false;
                syncSendButton();
                input.focus();
            }
        }
    }

    form.addEventListener('submit', function (event) { event.preventDefault(); sendMessage(); });
    input.addEventListener('input', syncSendButton);
    input.addEventListener('keydown', function (event) { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); sendMessage(); } });
    document.querySelectorAll('[data-message]').forEach(function (button) {
        button.addEventListener('click', function () {
            sendMessage(button.dataset.message, { validateContract: button.dataset.message === '请校验合同内容。' });
        });
    });
    document.getElementById('contractChatReset').addEventListener('click', function () { conversationVersion += 1; if (controller) controller.abort(); controller = null; messages = []; chatId = newChatId(); input.value = ''; input.disabled = false; renderMessages(); syncSendButton(); input.focus(); });
    syncSendButton();
    greetWithUserInfo();
}());
