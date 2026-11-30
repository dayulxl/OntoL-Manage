// ====================================================================
// domain_model page - local ReactFlow radial relationship graph
// ====================================================================
(function () {
    var root = document.getElementById('domainGraphRoot');
    var ReactFlowLib = window.ReactFlow || {};
    var React = window.React;
    var ReactDOM = window.ReactDOM;
    var ReactFlow = ReactFlowLib.ReactFlow;
    var Background = ReactFlowLib.Background;
    var Controls = ReactFlowLib.Controls;
    var Handle = ReactFlowLib.Handle;
    var Position = ReactFlowLib.Position;
    var _setGraph = null;
    var _fitView = null;
    var _pendingGraph = null;
    var _focusId = '';
    var _currentModel = null;
    var _currentFeatures = [];
    var _mode = 'attributes';
    var _entityGraphRequestVersion = 0;
    var _fitTimer = null;

    /**
     * 首次切换属性链路时，ReactFlow 先创建空画布、后测量节点。
     * 等画布和节点都有实际尺寸后再 fitView，避免视口停在图的上边缘。
     */
    function fitGraphWhenReady(instance, attempts) {
        if (!instance || !_pendingGraph || !(_pendingGraph.nodes || []).length) return;
        if (_fitTimer) window.clearTimeout(_fitTimer);
        var remaining = typeof attempts === 'number' ? attempts : 8;
        var fit = function () {
            var canvasReady = root && root.clientWidth > 0 && root.clientHeight > 0;
            var nodes = typeof instance.getNodes === 'function' ? instance.getNodes() : [];
            var measuredNode = nodes.some(function (node) {
                return Number(node.width || (node.measured && node.measured.width) || 0) > 0;
            });
            if ((!canvasReady || !measuredNode) && remaining > 0) {
                remaining -= 1;
                _fitTimer = window.setTimeout(fit, 32);
                return;
            }
            instance.fitView({ padding: 0.22, duration: 0 });
            // ReactFlow 可能在本帧末尾才写入最终节点尺寸，补一次确保严格居中。
            _fitTimer = window.setTimeout(function () {
                instance.fitView({ padding: 0.22, duration: 0 });
            }, 80);
        };
        window.requestAnimationFrame(function () {
            window.requestAnimationFrame(fit);
        });
    }

    function flattenedTree(nodes, result) {
        result = result || [];
        (nodes || []).forEach(function (node) {
            result.push(node);
            flattenedTree(node.children || [], result);
        });
        return result;
    }

    function findDomainNode(id) {
        if (typeof findTreeNode === 'function') return findTreeNode(window.treeData || [], id);
        var list = flattenedTree(window.treeData || []);
        return list.find(function (node) { return node.id === id; }) || null;
    }

    function nodeData(kind, name, meta, extra) {
        var data = { kind: kind, name: name, meta: meta };
        Object.keys(extra || {}).forEach(function (key) { data[key] = extra[key]; });
        return data;
    }

    function graphNode(id, kind, x, y, name, meta, extra) {
        return {
            id: id,
            type: kind === 'focus' ? 'focus' : 'standard',
            position: { x: x, y: y },
            data: nodeData(kind, name, meta, extra),
            draggable: false,
        };
    }

    function graphEdge(id, source, target, label, color, handles) {
        return {
            id: id,
            source: source,
            target: target,
            sourceHandle: handles && handles.source,
            targetHandle: handles && handles.target,
            type: 'straight',
            label: label,
            animated: false,
            markerEnd: { type: 'arrowclosed', color: color },
            labelStyle: { fill: '#8b9ab5', fontSize: 10 },
            labelBgStyle: { fill: '#071321', fillOpacity: 0.9 },
            style: { stroke: color, strokeWidth: 1.35 },
        };
    }

    function horizontalPositions(count, center, gap) {
        if (count <= 1) return [center];
        var start = center - ((count - 1) * gap) / 2;
        return Array.from({ length: count }, function (_, index) { return start + index * gap; });
    }

    function verticalPositions(count, center, gap) {
        if (count <= 1) return [center];
        var start = center - ((count - 1) * gap) / 2;
        return Array.from({ length: count }, function (_, index) { return start + index * gap; });
    }

    function buildGraph(model, features) {
        var focus = findDomainNode(model.id) || model;
        var attrs = model.attributes || [];
        var graphAttrs = attrs.slice(0, 18);
        var nodes = [];
        var edges = [];
        var focusNodeId = 'domain:' + model.id;
        var fieldY = verticalPositions(graphAttrs.length, 0, 82);
        var inheritedCount = attrs.filter(function (attr) { return attr.attr_is_system === '1'; }).length;
        var localCount = attrs.length - inheritedCount;

        nodes.push(graphNode(
            focusNodeId, 'focus', 0, 0, model.name || focus.name || model.id,
            (model.code || '概念') + ' · ' + attrs.length + ' 字段', { domainId: model.id }
        ));

        graphAttrs.forEach(function (attr, index) {
            var fieldId = 'attribute:' + attr.id;
            var typeId = 'type:' + attr.id;
            var ruleId = 'rule:' + attr.id;
            var typeLabel = (window.DATA_TYPE_LABEL && window.DATA_TYPE_LABEL[attr.attr_data_type]) || attr.attr_data_type || '未定义类型';
            var requiredLabel = attr.attr_required === '1' ? '必填' : '可选';
            var ruleLabel = attr.attr_format && attr.attr_format !== '0' ? ('格式 ' + attr.attr_format) : requiredLabel;
            var ruleMeta = attr.attr_default_value ? ('默认值 ' + attr.attr_default_value) : (attr.attr_desc || '通用约束');

            nodes.push(graphNode(
                fieldId, 'attribute', 292, fieldY[index], attr.name || attr.code,
                (attr.code || '字段') + ' · ' + (attr.attr_is_system === '1' ? '继承' : '本地'),
                { inspector: true, section: 'attributes' }
            ));
            nodes.push(graphNode(typeId, 'data-type', 554, fieldY[index], typeLabel, '数据类型', { inspector: true, section: 'attributes' }));
            nodes.push(graphNode(ruleId, 'constraint', 816, fieldY[index], ruleLabel, ruleMeta, { inspector: true, section: 'attributes' }));
            edges.push(graphEdge('edge:field:' + attr.id, focusNodeId, fieldId, '', '#3b82f6', { source: 'right-source', target: 'left-target' }));
            edges.push(graphEdge('edge:type:' + attr.id, fieldId, typeId, '', '#d59a27', { source: 'right-source', target: 'left-target' }));
            edges.push(graphEdge('edge:rule:' + attr.id, typeId, ruleId, '', '#a855f7', { source: 'right-source', target: 'left-target' }));
        });

        if (attrs.length > graphAttrs.length) {
            nodes.push(graphNode(
                'attribute-more:' + model.id, 'attribute', 292, fieldY[fieldY.length - 1] + 92,
                '+' + (attrs.length - graphAttrs.length) + ' 个字段', '在检查器中查看全部', { inspector: true, section: 'attributes' }
            ));
        }

        (features || []).slice(0, 3).forEach(function (feature, index) {
            var featureId = 'feature:' + feature.id;
            var y = fieldY[index] || (index * 82);
            var sourceId = graphAttrs[index] ? ('rule:' + graphAttrs[index].id) : focusNodeId;
            nodes.push(graphNode(featureId, 'feature', 1078, y, feature.name || feature.id, feature.relation_type || '关联本体', { featureId: feature.id }));
            edges.push(graphEdge('edge:feature:' + feature.id, sourceId, featureId, '', '#22c55e', { source: 'right-source', target: 'left-target' }));
        });

        return { nodes: nodes, edges: edges, model: model, inheritedCount: inheritedCount, localCount: localCount };
    }

    function treeLayout(records, parentKey, startX) {
        var children = {};
        var ids = {};
        var positions = {};
        var row = 0;
        (records || []).forEach(function (record) { ids[record.id] = true; });
        (records || []).forEach(function (record) {
            var parentId = record[parentKey] || '';
            if (!ids[parentId]) parentId = '';
            (children[parentId] = children[parentId] || []).push(record);
        });
        function visit(record, level) {
            positions[record.id] = { x: startX + level * 272, y: row * 92 };
            row += 1;
            (children[record.id] || []).forEach(function (child) { visit(child, level + 1); });
        }
        (children[''] || []).forEach(function (rootNode) { visit(rootNode, 0); });
        return positions;
    }

    function buildEntityGraph(entityRecords, featureRecords) {
        var entities = (entityRecords || []).filter(function (record) {
            return record && record.id && record.ontol_model_id === 'M_ENTITY';
        });
        var entityIds = {};
        entities.forEach(function (record) { entityIds[record.id] = true; });
        var allFeatures = (featureRecords || []).filter(function (record) { return record && record.id; });
        var includedFeatureIds = {};
        var changed = true;
        while (changed) {
            changed = false;
            allFeatures.forEach(function (record) {
                if (!includedFeatureIds[record.id] &&
                    (entityIds[record.ontol_domain_model_id] || includedFeatureIds[record.feature_parent_id])) {
                    includedFeatureIds[record.id] = true;
                    changed = true;
                }
            });
        }
        var features = allFeatures.filter(function (record) { return includedFeatureIds[record.id]; });
        var featureIds = {};
        features.forEach(function (record) { featureIds[record.id] = true; });
        var records = entities.map(function (record) {
            return { id: 'entity:' + record.id, parent: record.domain_parent_id ? 'entity:' + record.domain_parent_id : '', source: record };
        }).concat(features.map(function (record) {
            return {
                id: 'feature:' + record.id,
                parent: featureIds[record.feature_parent_id] ? 'feature:' + record.feature_parent_id : 'entity:' + record.ontol_domain_model_id,
                source: record,
            };
        }));
        var positions = treeLayout(records, 'parent', 0);
        var nodes = [];
        var edges = [];
        entities.forEach(function (record) {
            var id = 'entity:' + record.id;
            var position = positions[id] || { x: 0, y: 0 };
            nodes.push(graphNode(id, 'abox-entity', position.x, position.y, record.name || record.id,
                record.code || record.id, { domainId: record.id }));
            if (record.domain_parent_id && entityIds[record.domain_parent_id]) {
                var parentRelationType = record.domain_parent_relation_type;
                if (parentRelationType !== 'R_SUBCLASS_OF' && parentRelationType !== 'R_CONTAINS') {
                    throw new Error('本体资产缺少或包含非法的父级关系类型：' + record.id);
                }
                var isContainment = parentRelationType === 'R_CONTAINS';
                edges.push(graphEdge(
                    'edge:entity:' + record.id,
                    isContainment ? 'entity:' + record.domain_parent_id : id,
                    isContainment ? id : 'entity:' + record.domain_parent_id,
                    isContainment ? '包含' : '继承',
                    isContainment ? '#22c55e' : '#3b82f6',
                    { source: 'right-source', target: 'left-target' }
                ));
            }
        });

        features.forEach(function (record) {
            var id = 'feature:' + record.id;
            var position = positions[id] || { x: 272, y: 0 };
            var parentId = featureIds[record.feature_parent_id] ? 'feature:' + record.feature_parent_id : 'entity:' + record.ontol_domain_model_id;
            var edgeLabel = record.relation_type || (featureIds[record.feature_parent_id] ? '下游本体' : '挂载本体');
            var isEntityAsset = record.ontol_model_id === 'M_ENTITY';
            nodes.push(graphNode(id, isEntityAsset ? 'abox-entity' : 'feature', position.x, position.y, record.name || record.id,
                isEntityAsset ? (record.code || record.id) : ((record.code || record.id) + ' · 下游本体'), { featureId: record.id }));
            edges.push(graphEdge('edge:feature:' + record.id, parentId, id, edgeLabel, '#22c55e', { source: 'right-source', target: 'left-target' }));
        });

        var featureEntityCount = features.filter(function (record) { return record.ontol_model_id === 'M_ENTITY'; }).length;
        return { nodes: nodes, edges: edges, model: { id: 'entities' }, entityCount: entities.length + featureEntityCount, featureCount: features.length - featureEntityCount };
    }

    function StandardNode(props) {
        var data = props.data || {};
        var classes = 'dm-graph-node ' + (data.kind || 'concept');
        return React.createElement('div', {
            className: classes,
            role: 'button',
            tabIndex: 0,
            'aria-label': data.name,
            onKeyDown: function (event) {
                if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault();
                    activateNode(data);
                }
            },
        },
            React.createElement(React.Fragment, null, graphHandles()),
            React.createElement('div', { className: 'dm-graph-kicker' }, nodeKindLabel(data.kind)),
            React.createElement('div', { className: 'dm-graph-name' }, data.name),
            React.createElement('div', { className: 'dm-graph-meta' }, data.meta)
        );
    }

    function FocusNode(props) {
        var data = props.data || {};
        return React.createElement('div', {
            className: 'dm-graph-node focus',
            role: 'button',
            tabIndex: 0,
            'aria-label': data.name + '，打开详情',
            onKeyDown: function (event) {
                if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault();
                    activateNode(data);
                }
            },
        },
            React.createElement(React.Fragment, null, graphHandles()),
            React.createElement('div', { className: 'dm-graph-kicker' }, '当前概念'),
            React.createElement('div', { className: 'dm-graph-name' }, data.name),
            React.createElement('div', { className: 'dm-graph-meta' }, data.meta)
        );
    }

    function graphHandles() {
        var positions = [
            ['top', Position.Top], ['right', Position.Right], ['bottom', Position.Bottom], ['left', Position.Left],
        ];
        var handles = [];
        positions.forEach(function (item) {
            handles.push(React.createElement(Handle, {
                key: item[0] + '-target', id: item[0] + '-target', type: 'target', position: item[1], className: 'dm-handle',
            }));
            handles.push(React.createElement(Handle, {
                key: item[0] + '-source', id: item[0] + '-source', type: 'source', position: item[1], className: 'dm-handle',
            }));
        });
        return handles;
    }

    function nodeKindLabel(kind) {
        if (kind === 'template') return '本体规范';
        if (kind === 'attribute') return '属性';
        if (kind === 'feature') return '关联本体';
        if (kind === 'tbox-concept') return 'TBox 概念';
        if (kind === 'tbox-relation') return 'TBox 关系';
        if (kind === 'abox-entity') return 'ABox 实体';
        if (kind === 'data-type') return '数据类型';
        if (kind === 'constraint') return '规则与约束';
        if (kind === 'template unbound') return '本体规范';
        return '业务概念';
    }

    function activateNode(data) {
        if (data.domainId) {
            if (data.domainId === _focusId) {
                if (typeof window.openDomainInspector === 'function') window.openDomainInspector();
            } else {
                focusDomain(data.domainId);
            }
            return;
        }
        if (data.featureId && typeof window.focusFeatureAsset === 'function') {
            window.focusFeatureAsset(data.featureId);
            return;
        }
        if (data.inspector && typeof window.openDomainInspector === 'function') {
            window.openDomainInspector();
            if (data.section) {
                window.requestAnimationFrame(function () {
                    var section = document.getElementById(data.section === 'features' ? 'featureOntoSection' : 'detailContent');
                    if (section) section.scrollIntoView({ block: 'start', behavior: 'smooth' });
                });
            }
        }
    }

    function focusDomain(domainId) {
        var $content = $('#sidebarTree .tree-leaf-content').filter(function () {
            try {
                var item = JSON.parse(this.getAttribute('data-item'));
                return item && item.id === domainId;
            } catch (_) {
                return false;
            }
        }).first();
        if ($content.length && typeof selectTreeNode === 'function') {
            selectTreeNode($content[0], domainId);
        } else if (typeof _loadModelDetail === 'function') {
            _loadModelDetail(domainId);
        }
    }

    function setGraph(graph) {
        _pendingGraph = graph;
        if (!_setGraph) return;
        _setGraph(graph);
    }

    function renderCurrentGraph() {
        if (!_currentModel || _mode !== 'attributes') return;
        var graph = buildGraph(_currentModel, _currentFeatures);
        setGraph(graph);
        var focusLabel = document.getElementById('domainGraphFocus');
        if (focusLabel) focusLabel.textContent = (_currentModel.name || _currentModel.id) + ' · 属性链路';
        renderMetrics(_currentModel, graph);
        updateModeControl();
    }

    function update(model) {
        if (!model || !model.id) {
            _entityGraphRequestVersion += 1;
            _focusId = '';
            _currentModel = null;
            _currentFeatures = [];
            setGraph({ nodes: [], edges: [], model: null });
            updateModeControl();
            return;
        }
        _focusId = model.id;
        _currentModel = model;
        _currentFeatures = [];
        var version = model.id + ':' + Date.now();
        _pendingFeatureRequest = version;
        renderCurrentGraph();

        fetch('/api/v1/feature-models?domain_model_id=' + encodeURIComponent(model.id), {
            cache: 'no-store', headers: { 'Cache-Control': 'no-cache' },
        })
            .then(function (response) {
                if (!response.ok) throw new Error('关联概念加载失败');
                return response.json();
            })
            .then(function (features) {
                if (_pendingFeatureRequest === version && _focusId === model.id) {
                    _currentFeatures = features || [];
                    renderCurrentGraph();
                }
            })
            .catch(function () {
                // The core concept graph remains usable when feature data is unavailable.
            });
    }

    function renderMetrics(model, graph) {
        var root = $('#domainGraphMetrics');
        if (!root.length) return;
        if (_mode === 'entities') {
            root.html('<span class="asset-metric">实体<strong>' + (graph.entityCount || 0) + '</strong></span>' +
                '<span class="asset-metric">下游本体<strong>' + (graph.featureCount || 0) + '</strong></span>' +
                '<span class="asset-metric">关系<strong>' + ((graph.edges || []).length) + '</strong></span>');
            return;
        }
        var total = (model.attributes || []).length;
        root.html('<span class="asset-metric">字段<strong>' + total + '</strong></span>' +
            '<span class="asset-metric">继承<strong>' + (graph.inheritedCount || 0) + '</strong></span>' +
            '<span class="asset-metric">本地<strong>' + (graph.localCount || 0) + '</strong></span>' +
            '<span class="asset-metric">关联<strong>' + ((graph.nodes || []).filter(function (node) { return node.data && node.data.kind === 'feature'; }).length) + '</strong></span>');
    }

    function updateModeControl() {
        var button = document.getElementById('domainEntityGraphButton');
        if (!button) return;
        var isEntityMode = _mode === 'entities';
        button.classList.toggle('is-active', isEntityMode);
        button.setAttribute('aria-pressed', String(isEntityMode));
        button.textContent = isEntityMode ? '属性链路' : '实体关系图';
        button.title = isEntityMode ? '返回字段属性链路' : '查看二维表配置的实体间包含关系';
    }

    function loadEntityGraph(options) {
        options = options || {};
        var requestVersion = ++_entityGraphRequestVersion;
        _mode = 'entities';
        if (!options.skipUrlUpdate && typeof window.writeDomainModelGraphView === 'function') {
            window.writeDomainModelGraphView('entity-graph', options.historyMode || 'push');
        }
        updateModeControl();
        var label = document.getElementById('domainGraphFocus');
        if (label) label.textContent = '实体关系图';
        setGraph({ nodes: [], edges: [], model: { id: 'entities' }, loading: true });
        Promise.all([
            fetch('/api/v1/domain-models', { cache: 'no-store', headers: { 'Cache-Control': 'no-cache' } }).then(function (response) {
                if (!response.ok) throw new Error('实体配置加载失败');
                return response.json();
            }),
            fetch('/api/v1/feature-models', { cache: 'no-store', headers: { 'Cache-Control': 'no-cache' } }).then(function (response) {
                if (!response.ok) throw new Error('下游本体配置加载失败');
                return response.json();
            }),
        ]).then(function (results) {
            if (_mode !== 'entities' || requestVersion !== _entityGraphRequestVersion) return;
            var graph = buildEntityGraph(results[0], results[1]);
            setGraph(graph);
            renderMetrics(null, graph);
        }).catch(function (error) {
            if (_mode !== 'entities' || requestVersion !== _entityGraphRequestVersion) return;
            setGraph({ nodes: [], edges: [], model: { id: 'entities' }, error: error.message || '实体关系图加载失败' });
            $('#domainGraphMetrics').empty();
        });
    }

    function loadAttributeGraph(options) {
        options = options || {};
        _entityGraphRequestVersion += 1;
        _mode = 'attributes';
        if (!options.skipUrlUpdate && typeof window.writeDomainModelGraphView === 'function') {
            window.writeDomainModelGraphView('attribute-graph', options.historyMode || 'push');
        }
        if (_currentModel) {
            renderCurrentGraph();
        } else {
            setGraph({ nodes: [], edges: [], model: null });
            updateModeControl();
        }
    }

    /** view 是 URL 的可还原值：entity-graph 或 attribute-graph。 */
    function setView(view, options) {
        if (view === 'attribute-graph') {
            loadAttributeGraph(options);
            return;
        }
        loadEntityGraph(options);
    }

    function toggleEntityGraph() {
        setView(_mode === 'entities' ? 'attribute-graph' : 'entity-graph', { historyMode: 'push' });
    }

    function renderApp() {
        if (!root || !React || !ReactDOM || !ReactFlow) return;
        var nodeTypes = { standard: StandardNode, focus: FocusNode };

        function App() {
            var state = React.useState(_pendingGraph || { nodes: [], edges: [], model: null });
            var graph = state[0];
            var setGraphState = state[1];
            var instanceRef = React.useRef(null);

            React.useEffect(function () {
                _setGraph = setGraphState;
                return function () { _setGraph = null; };
            }, [setGraphState]);

            // ReactFlow 首次初始化时图数据可能尚未到达。等节点已提交到 DOM 后再定位，
            // 否则属性链路会只在缩略图中存在而主画布仍停留在空视口。
            React.useEffect(function () {
                if (!graph.nodes || !graph.nodes.length || !instanceRef.current) return;
                fitGraphWhenReady(instanceRef.current);
            }, [graph]);

            var onInit = React.useCallback(function (instance) {
                instanceRef.current = instance;
                _fitView = instance.fitView.bind(instance);
                if (_pendingGraph && _pendingGraph.nodes.length) {
                    fitGraphWhenReady(instance);
                }
            }, []);

            return React.createElement('div', { style: { width: '100%', height: '100%', position: 'relative' } },
                React.createElement(ReactFlow, {
                    nodes: graph.nodes,
                    edges: graph.edges,
                    nodeTypes: nodeTypes,
                    onInit: onInit,
                    onNodeClick: function (_, node) { activateNode(node.data || {}); },
                    nodesDraggable: false,
                    nodesConnectable: false,
                    elementsSelectable: true,
                    fitView: false,
                    minZoom: 0.35,
                    maxZoom: 1.4,
                    proOptions: { hideAttribution: true },
                    defaultEdgeOptions: { type: 'smoothstep' },
                    style: { background: 'transparent' },
                },
                    React.createElement(Background, { color: 'rgba(0,212,255,0.11)', gap: 24, size: 1 }),
                    React.createElement(Controls, { showInteractive: false })
                ),
                !graph.model ? React.createElement('div', {
                    style: {
                        position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center',
                        color: 'var(--text-dim)', fontSize: '0.85rem', pointerEvents: 'none',
                    },
                }, '从左侧分类树选择概念') : null,
                graph.loading ? React.createElement('div', {
                    style: {
                        position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center',
                        color: 'var(--text-dim)', fontSize: '0.85rem', pointerEvents: 'none',
                    },
                }, '正在读取实体与下游本体配置...') : null,
                graph.error ? React.createElement('div', {
                    style: {
                        position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center',
                        color: '#ef4444', fontSize: '0.85rem', pointerEvents: 'none',
                    },
                }, graph.error) : null
            );
        }

        var app = React.createElement(App);
        if (ReactDOM.createRoot) ReactDOM.createRoot(root).render(app);
        else ReactDOM.render(app, root);
    }

    function init() {
        renderApp();
    }

    var _pendingFeatureRequest = '';
    window.DomainModelGraph = { init: init, update: update, focusDomain: focusDomain, toggleEntityGraph: toggleEntityGraph, setView: setView };
    window.showDomainEntityGraph = toggleEntityGraph;
    window.toggleDomainInspector = function () {
        var workspace = document.getElementById('domainWorkspace');
        if (!workspace) return;
        workspace.classList.toggle('inspector-open');
    };
    window.openDomainInspector = function () {
        var workspace = document.getElementById('domainWorkspace');
        if (workspace) workspace.classList.add('inspector-open');
    };
    window.closeDomainInspector = function () {
        var workspace = document.getElementById('domainWorkspace');
        if (workspace) workspace.classList.remove('inspector-open');
    };

    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
    else init();
}());
