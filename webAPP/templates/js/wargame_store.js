// ====================================================================
// wargame_store.js — Layer 3: 全局状态
// 职责：所有跨文件共享的全局变量声明 + 简单状态操作函数
// 被依赖：graph.js / cope.js / ui.js / sandbox_wargame.js
// 注：使用 var 确保跨 <script> 标签兼容性（let 在部分浏览器有 TDZ 问题）
// ====================================================================

// ── 选中 & 侧边栏状态 ──
var selectedNode = null;
var selectedEdge = null;
var sidebarMode = 'view'; // view | add | add-edge | view-edge | insert-node

// ── 数据缓存 ──
var schemaData = { labels: [], relationship_types: [] };
var ontologyTypes = [];

// ── 副本模式状态 ──
var copeModeId = null;
var _hasCopyNodes = false;  // 副本是否有已克隆节点（决定 BFS 展开是否带 copy_version 过滤）

// ── ReactFlow 引用（由 sandbox_wargame.js 在 mount 时注入）──
var rfInstance = null;
var _setNodes = null;
var _setEdges = null;
var _getNodes = null;
var _getEdges = null;
var _lastNeighborId = null;
var _pinnedNode = null;
var _startNode = null;    // 寻路初始节点（第一下点击锁定）
var _endNode = null;      // 寻路目标节点（后续点击只换这个）
var _searchMode = false;  // 搜索模式 — _setNodes/_setEdges 内部门控拒绝写入

// ── 侧边栏 DOM 引用（页面加载时即存在，const 安全）──
const sidebarEl = document.getElementById('sidebar');
const sidebarContent = document.getElementById('sidebarBody');
const sidebarFooter = document.getElementById('sidebarFooter');

// ── 创建关系时的候选实体列表 ──
var _addEdgeNodes = [];

// ── 上下文选择器状态 ──
var ctxMode = 'scene';
var selectedSceneIds = [];
var selectedChatId = null;
var selectedChatTitle = '';

// ── 副本编辑状态 ──
var currentEditCopeId = null;
var pendingDelCopeNodesId = null;

// ── ReactFlow 容器 ──
const rfContainer = document.getElementById('root');


/** 适应画布 */
function fitView() { rfInstance?.fitView({ padding: 0.3, maxZoom: 1.5, duration: 300 }); }

/** 关闭推理结果面板 */
function closeInferPanel() {
    document.getElementById('inferPanel').classList.remove('open');
}
