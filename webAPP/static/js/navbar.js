(function ($) {
    'use strict';

    var $nav = $('#navLinks');
    var $userToggle = $('#navUserName');
    var $userArea = $('#navUser');
    if (!$nav.length) return;

    function closeMenus() {
        $nav.find('.nav-group-trigger').attr('aria-expanded', 'false');
        $userToggle.attr('aria-expanded', 'false');
    }

    $nav.on('click', '.nav-group-trigger', function () {
        var open = $(this).attr('aria-expanded') !== 'true';
        closeMenus();
        $(this).closest('.nav-item').removeClass('hover-suppressed');
        $(this).attr('aria-expanded', String(open));
    });
    $nav.on('mouseleave', '.nav-item', function () { $(this).removeClass('hover-suppressed'); });
    $userToggle.on('click', function () {
        var open = $userToggle.attr('aria-expanded') !== 'true';
        closeMenus();
        $userToggle.attr('aria-expanded', String(open));
    });
    $(document).on('keydown', function (event) {
        if (event.key !== 'Escape') return;
        var focus = $nav.find('.nav-group-trigger[aria-expanded="true"]');
        if (!focus.length && $userToggle.attr('aria-expanded') !== 'true') return;
        if (!focus.length) focus = $userToggle;
        $nav.find('.nav-item:hover').addClass('hover-suppressed');
        closeMenus();
        focus.trigger('focus');
    });
    $(document).on('click', function (event) {
        if (!$nav[0].contains(event.target) &&
            (!$userArea.length || !$userArea[0].contains(event.target))) closeMenus();
    });
    $nav.on('click', 'a', closeMenus);

    function safePath(path) {
        if (typeof path !== 'string' || !path.startsWith('/') || path.startsWith('//') || path.indexOf('\\') !== -1) return null;
        try {
            var target = new URL(path, window.location.origin);
            return target.origin === window.location.origin ? target.pathname + target.search + target.hash : null;
        } catch (_) {
            return null;
        }
    }

    function appendLink($parent, item) {
        var path = safePath(item.path);
        if (!path) return;
        var $link = $('<a>').attr('href', path).text(item.name || '未命名菜单');
        if (window.location.pathname + window.location.search === path) $link.addClass('active');
        $parent.append($link);
    }

    function renderMenus(rows) {
        var roots = [], children = {};
        rows.forEach(function (menu) {
            var parentId = String(menu.parent_id || '0');
            if (parentId === '0') roots.push(menu);
            else (children[parentId] = children[parentId] || []).push(menu);
        });
        roots.sort(function (a, b) { return (a.sort_order || 0) - (b.sort_order || 0); });
        Object.keys(children).forEach(function (key) {
            children[key].sort(function (a, b) { return (a.sort_order || 0) - (b.sort_order || 0); });
        });
        $nav.empty();
        roots.forEach(function (root) {
            var items = children[root.id];
            if (items && items.length) {
                var $group = $('<span>').addClass('nav-item');
                var $trigger = $('<button type="button">').addClass('nav-group-trigger')
                    .attr('aria-expanded', 'false').text(root.name || '未命名分组');
                var $links = $('<span>').addClass('dropdown');
                items.forEach(function (item) { appendLink($links, item); });
                if ($links.find('a.active').length) $trigger.addClass('active');
                $group.append($trigger, $links);
                $nav.append($group);
            } else {
                appendLink($nav, root);
            }
        });
    }

    $.ajax({url: '/api/v1/sys/menus', cache: false}).done(function (response) {
        var rows = response && response.data && response.data.rows;
        if (Array.isArray(rows)) renderMenus(rows);
    }).fail(function () {
        $nav.text('菜单暂不可用');
    });

    var $project = $('#navProjectSelect');
    var $projectWrap = $('#navProject');
    $.ajax({url: '/api/v1/projects'}).done(function (response) {
        var projects = response && response.data;
        if (!Array.isArray(projects) || !projects.length) return;
        projects.forEach(function (project) {
            $project.append($('<option>').val(project.id).text(project.name));
        });
        $projectWrap.css('display', 'inline-flex');
        var user = window._ontol.getUser();
        var selected = (user && user.current_project) || localStorage.getItem('ontol_project_id') || '';
        if ($project.find('option').filter(function () { return this.value === selected; }).length) $project.val(selected);
    });
    $project.on('change', function () {
        var selected = this.value;
        var user = window._ontol.getUser();
        if (!user || !user.id) return;
        var previous = user.current_project || '';
        $.ajax({
            url: '/api/v1/sys/users/' + encodeURIComponent(user.id),
            method: 'PUT', contentType: 'application/json',
            data: JSON.stringify({current_project: selected})
        }).done(function (response) {
            if (!response || response.code !== 200 || !response.token) {
                $project.val(previous);
                return;
            }
            window._ontol.saveUser({current_project: selected});
            localStorage.setItem('ontol_project_id', selected);
            var session;
            try { session = JSON.parse(localStorage.getItem('ontol_session') || '{}') || {}; }
            catch (_) { session = {}; }
            session.token = response.token;
            localStorage.setItem('ontol_session', JSON.stringify(session));
        }).fail(function () {
            $project.val(previous);
            alert('项目切换失败，请重试。');
        });
    });

    var currentUser = window._ontol.getUser();
    if (currentUser && currentUser.username) {
        $userToggle.text(currentUser.username);
        $userArea.css('display', 'inline-flex');
    }

    function applyTheme(theme) {
        var $stylesheet = $('#themeCss');
        if (!$stylesheet.length) return;
        if (theme === '01') {
            $stylesheet.attr('href', '/static/css/main-light.css').prop('disabled', false);
            $('#navThemeLabel').text('白天');
        } else {
            $stylesheet.prop('disabled', true);
            $('#navThemeLabel').text('黑夜');
        }
    }
    applyTheme((currentUser && currentUser.theme) || '01');
    $('#navThemeToggle').on('click', function () {
        var user = window._ontol.getUser();
        if (!user || !user.id) return;
        var current = user.theme || '01';
        var next = current === '01' ? '00' : '01';
        applyTheme(next);
        $.ajax({
            url: '/api/v1/sys/users/' + encodeURIComponent(user.id),
            method: 'PUT', contentType: 'application/json',
            data: JSON.stringify({theme: next})
        }).done(function () {
            window._ontol.saveUser({theme: next});
        }).fail(function () {
            applyTheme(current);
            alert('主题保存失败，请重试。');
        });
        closeMenus();
    });
    $('#navLogout').on('click', function () {
        if (!confirm('确认退出登录？')) return;
        $.ajax({url: '/api/v1/sys/auth/logout', method: 'POST'}).done(function () {
            localStorage.removeItem('ontol_session');
            window.location.href = '/login';
        }).fail(function () {
            alert('退出失败，请检查网络后重试。');
        });
    });
}(jQuery));
