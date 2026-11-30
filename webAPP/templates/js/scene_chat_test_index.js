(function () {
    var root = document.querySelector('.scene-test-index');
    var list = document.getElementById('sceneTestIndexList');
    var frame = document.getElementById('sceneTestFrame');
    if (!root || !list || !frame) return;

    var pageIds = new Set(JSON.parse(root.dataset.pageIds || '[]'));
    var activeSceneId = root.dataset.activeSceneId || '';

    function escapeHtml(value) {
        return String(value || '').replace(/&/g, '&amp;').replace(/</g, '&lt;')
            .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }

    function openScene(sceneId, updateAddress) {
        if (!pageIds.has(sceneId)) return;
        activeSceneId = sceneId;
        frame.src = '/scene-chat-custom/page?tree_id=' + encodeURIComponent(sceneId);
        if (updateAddress) window.history.pushState({ sceneId: sceneId }, '', '/scene-chat-custom?tree_id=' + encodeURIComponent(sceneId));
        renderScenes(window.sceneTestIndexScenes || []);
    }

    function renderScenes(scenes) {
        window.sceneTestIndexScenes = scenes;
        var testableScenes = scenes.filter(function (scene) { return pageIds.has(scene.id); });
        if (!testableScenes.length) {
            list.textContent = '暂无已创建独立测试页的场景。';
            return;
        }
        list.innerHTML = testableScenes.map(function (scene) {
            var label = escapeHtml(scene.name || scene.code || scene.id);
            var code = escapeHtml(scene.code || scene.id);
            var active = scene.id === activeSceneId ? ' active' : '';
            return '<a class="scene-test-index-item' + active + '" href="/scene-chat-custom?tree_id=' + encodeURIComponent(scene.id) + '" data-scene-id="' + escapeHtml(scene.id) + '"><strong>' + label + '</strong><span>' + code + '</span></a>';
        }).join('');
        list.querySelectorAll('[data-scene-id]').forEach(function (link) {
            link.addEventListener('click', function (event) { event.preventDefault(); openScene(link.dataset.sceneId, true); });
        });
    }

    fetch('/api/v1/scenes').then(function (response) {
        if (!response.ok) throw new Error('场景列表加载失败');
        return response.json();
    }).then(function (scenes) {
        renderScenes(scenes);
        if (activeSceneId && pageIds.has(activeSceneId)) openScene(activeSceneId, false);
        else if (scenes.length && pageIds.has(scenes[0].id)) openScene(scenes[0].id, true);
    }).catch(function () {
        list.textContent = '无法加载场景，请刷新后重试。';
    });

    window.addEventListener('popstate', function () {
        var sceneId = new URLSearchParams(window.location.search).get('tree_id') || '';
        if (sceneId) openScene(sceneId, false);
    });
}());
