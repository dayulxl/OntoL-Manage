(function () {
    var themeLink = document.getElementById('sceneTestThemeCss');
    if (!themeLink) return;

    function currentTheme() {
        try {
            var session = JSON.parse(localStorage.getItem('ontol_session') || 'null');
            return (session && session.user && session.user.theme) || '01';
        } catch (error) {
            return '01';
        }
    }

    function applyTheme(theme) {
        var lightTheme = theme === '01';
        if (lightTheme && !themeLink.getAttribute('href')) themeLink.href = '/static/css/main-light.css';
        themeLink.disabled = !lightTheme;
    }

    applyTheme(currentTheme());
    window.addEventListener('storage', function (event) {
        if (event.key === 'ontol_session') applyTheme(currentTheme());
    });
}());
