/**
 * 字段标签服务 — 三张表 code→name 映射，变量名与数据库表名对齐。
 *
 * 数据来源：GET /api/v1/field-labels（返回 _version 哈希）
 * 缓存策略：localStorage，以 _version 为 key，数据变化 → 版本变化 → 自动失效。
 * 新增 _version_key 哨兵 key，用于清理旧版本孤岛数据。
 *
 * 四张表：
 *   ontol_model_attr   — 本体字段 (通用属性)
 *   ontol_domain_attr  — 领域字段 (业务属性)
 *   ontol_model        — 模型类型 (M_ENTITY→实体 等)
 *   ontol_domain_model — 领域模板 (DM_VESSEL→容器数据表)
 *
 * 用法：
 *   <script src="/static/tool/fieldLabelService.js"></script>
 *   await FieldLabels.ready;
 *   var name = FieldLabels.ontol_model_attr['DOC_PROJECT_NO'];  // → "项目号"
 *   FieldLabels.getName('M_ENTITY');  // 自动查四表，返回"实体"
 *   FieldLabels.refresh();            // 强制刷新缓存
 *
 * 三个页面共用：/ontology /sandbox-wargame /view-model
 */

var FieldLabels = (function () {
    'use strict';

    var CACHE_TTL = 24 * 60 * 60 * 1000;  // 兜底 TTL，正常靠 _version 自动刷新

    // 四张表的数据，变量名与数据库表名对齐
    var ontol_model_attr = {};   // code→name  本体字段
    var ontol_domain_attr = {};  // code→name  领域字段
    var ontol_model = {};        // code→name  模型类型 (M_ENTITY→实体)
    var ontol_domain_model = {}; // code→name  领域模板 (DM_VESSEL→容器数据表)
    var _loaded = false;
    var _currentVersion = null;

    var _readyPromise = null;

    /** 哨兵 key：记录当前生效的完整 key，用于清理旧版本孤岛 */
    var _activeKeySentinel = 'ontol_field_labels_active_key';

    function _makeKey(version) {
        return 'ontol_field_labels_' + (version || 'v0');
    }

    function _cleanupOldKeys(currentKey) {
        // 清理与当前版本不同的旧缓存 key
        var prevActive = null;
        try { prevActive = localStorage.getItem(_activeKeySentinel); } catch (_) {}
        if (prevActive && prevActive !== currentKey) {
            try { localStorage.removeItem(prevActive); } catch (_) {}
        }
        try { localStorage.setItem(_activeKeySentinel, currentKey); } catch (_) {}
    }

    function _fetchAndCache() {
        return fetch('/api/v1/field-labels')
            .then(function (resp) {
                if (!resp.ok) throw new Error('Field labels API error: ' + resp.status);
                return resp.json();
            })
            .then(function (data) {
                ontol_model_attr = data.ontol_model_attr || {};
                ontol_domain_attr = data.ontol_domain_attr || {};
                ontol_model = data.ontol_model || {};
                ontol_domain_model = data.ontol_domain_model || {};
                _loaded = true;
                _currentVersion = data._version || 'v0';

                var key = _makeKey(_currentVersion);
                var cacheEntry = {
                    ontol_model_attr: ontol_model_attr,
                    ontol_domain_attr: ontol_domain_attr,
                    ontol_model: ontol_model,
                    ontol_domain_model: ontol_domain_model,
                    _version: _currentVersion,
                    cachedAt: Date.now(),
                };
                try { localStorage.setItem(key, JSON.stringify(cacheEntry)); } catch (_) {}
                _cleanupOldKeys(key);
            });
    }

    function _loadFromCache() {
        try {
            // 先看哨兵记录的是哪个 key
            var raw = localStorage.getItem(_activeKeySentinel);
            if (!raw) return false;
            var key = raw;
            var entry = JSON.parse(localStorage.getItem(key));
            if (!entry) return false;
            if (Date.now() - (entry.cachedAt || 0) > CACHE_TTL) return false;
            ontol_model_attr = entry.ontol_model_attr || {};
            ontol_domain_attr = entry.ontol_domain_attr || {};
            ontol_model = entry.ontol_model || {};
            ontol_domain_model = entry.ontol_domain_model || {};
            _currentVersion = entry._version || 'v0';
            _loaded = true;
            return true;
        } catch (_) { return false; }
    }

    function _ensureLoaded() {
        if (_loaded) return Promise.resolve();
        if (_loadFromCache()) return Promise.resolve();
        return _fetchAndCache();
    }

    return {
        ontol_model_attr: ontol_model_attr,
        ontol_domain_attr: ontol_domain_attr,
        ontol_model: ontol_model,
        ontol_domain_model: ontol_domain_model,

        get ready() {
            if (_readyPromise) return _readyPromise;
            _readyPromise = _ensureLoaded();
            return _readyPromise;
        },

        get isLoaded() { return _loaded; },

        getName: function (code) {
            if (!code) return '';
            if (ontol_model_attr[code]) return ontol_model_attr[code];
            if (ontol_domain_attr[code]) return ontol_domain_attr[code];
            if (ontol_model[code]) return ontol_model[code];
            if (ontol_domain_model[code]) return ontol_domain_model[code];
            return code;
        },

        refresh: function () {
            ontol_model_attr = {};
            ontol_domain_attr = {};
            ontol_model = {};
            ontol_domain_model = {};
            _loaded = false;
            _readyPromise = null;
            _currentVersion = null;
            // 先清除旧缓存再重新拉取，避免并发 _loadFromCache 读到旧版本数据
            try {
                var oldKey = localStorage.getItem(_activeKeySentinel);
                if (oldKey) localStorage.removeItem(oldKey);
                localStorage.removeItem(_activeKeySentinel);
            } catch (_) {}
            return _fetchAndCache();
        },
    };
})();

(function init() { FieldLabels.ready; })();
