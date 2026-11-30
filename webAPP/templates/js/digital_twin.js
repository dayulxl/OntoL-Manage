(function () {
  'use strict';

  var devices = [
    { id: 'SMT-01', name: '锡膏印刷机', short: '印刷机', x: .15, y: .30, load: 11.4, state: 'normal', detail: '运行平稳，良率 99.1%' },
    { id: 'SMT-02', name: '回流焊', short: '回流焊', x: .34, y: .30, load: 20.9, state: 'warning', detail: '炉温波动 1.8°C，建议复核温区' },
    { id: 'AOI-01', name: '自动光学检测', short: 'AOI-01', x: .54, y: .30, load: 12.8, state: 'normal', detail: '检测通过率 98.7%' },
    { id: 'PACK-01', name: '包装线 1', short: '包装线 1', x: .76, y: .30, load: 8.9, state: 'normal', detail: '等待上游供料' },
    { id: 'AOI-02', name: '自动光学检测', short: 'AOI-02', x: .54, y: .66, load: 10.5, state: 'normal', detail: '检测节拍稳定' },
    { id: 'PACK-02', name: '包装线 2', short: '包装线 2', x: .76, y: .66, load: 6.7, state: 'normal', detail: '计划切换产品型号' },
    { id: 'MATERIAL', name: '物料缓存区', short: '物料区', x: .15, y: .66, load: 4.1, state: 'fault', detail: 'MCU 物料库存低于安全阈值' },
    { id: 'WAREHOUSE', name: '成品仓', short: '成品仓', x: .90, y: .48, load: 3.2, state: 'normal', detail: '出库通道空闲' }
  ];
  var insights = [
    { title: '交期医院为什么会延期？', desc: 'SO-HOSP-10 受到温控异常与物料短缺双重影响', status: '待处理', answer: '<strong>SO-HOSP-10 延期风险：</strong>SMT-02 的温控复核预计占用 38 分钟，同时 MCU 库存仅覆盖 1.2 小时生产。建议优先调拨物料，并将订单转入包装线 2 排产。' },
    { title: '哪些订单需要优先处理？', desc: '2 个 P0 / 1 个 P1 订单将越过交付阈值', status: '高优先级', answer: '<strong>优先处理顺序：</strong><em>SO-HOSP-10</em>、<em>SO-RENAN-01</em>、SO-RES-09。前两项需要在 14:30 前释放 SMT-02 的复核限制。' },
    { title: 'SMT-02 故障后会影响哪些订单？', desc: '影响 4 条在制任务，最早影响 16:00 交付窗口', status: '影响链', answer: '<strong>影响链：</strong>SMT-02 → AOI-01 → PACK-01 → SO-HOSP-10 / SO-RENAN-01。当前下游缓存可吸收约 26 分钟波动。' },
    { title: '当前排产是否存在资源瓶颈？', desc: '回流焊负荷 20.9 h，超过同类设备平均值', status: '需关注', answer: '<strong>资源瓶颈：</strong>回流焊负荷最高，超过当前时段平均水平 42%。可以把 P2 订单切换到第二条包装线，为 P0 订单预留产能。' },
    { title: '物料库存是否已低于安全库存？', desc: 'MCU 物料低于安全阈值，预计 72 分钟后断供', status: '库存预警', answer: '<strong>库存预警：</strong>MCU 物料当前可用 1,240 件，安全库存为 1,800 件。按当前节拍将在 <em>72 分钟</em>后影响 SMT 工序。' }
  ];
  var orders = [
    ['SO-HOSP-10', '市中医院', '准时', 'P0', '0.38', '2026-09-23 15:30'], ['SO-RENAN-01', '泽海家园', '准时', 'P1', '0.27', '2026-09-23 18:00'],
    ['SO-MALL-07', '万达广场', '准时', 'P2', '0.20', '2026-09-24 09:00'], ['SO-HOSP-02', '市第一医院', '延时', 'P0', '0.41', '2026-09-24 01:57'],
    ['SO-RES-09', '滨海家园', '延时', 'P1', '0.31', '2026-09-24 02:04'], ['SO-OFFICE-06', '科创中心', '准时', 'P2', '0.16', '2026-09-24 05:20'],
    ['SO-SCHOOL-03', '东城中学', '准时', 'P2', '0.12', '2026-09-24 08:10'], ['SO-HOTEL-02', '新港酒店', '准时', 'P2', '0.14', '2026-09-24 11:30']
  ];
  var state = { selected: devices[1], interval: null, output: 421, activeInsight: 0 };
  var canvas = document.getElementById('twinCanvas');
  var ctx = canvas && canvas.getContext('2d');
  function $id(id) { return document.getElementById(id); }
  function pad(v) { return String(v).padStart(2, '0'); }
  function now() { var d = new Date(); return pad(d.getHours()) + ':' + pad(d.getMinutes()) + ':' + pad(d.getSeconds()); }
  function color(device) { return device.state === 'fault' ? '#df6a6a' : device.state === 'warning' ? '#e6a94e' : '#43c481'; }
  function updateStamp(message) { $id('lastUpdated').textContent = now(); $id('loadUpdated').textContent = '更新于 ' + now(); $id('footerMessage').textContent = message || '设备状态已同步'; }

  function renderLoads() {
    var rows = devices.slice(0, 7).sort(function (a, b) { return b.load - a.load; });
    $id('loadList').innerHTML = rows.map(function (device) {
      var width = Math.round(device.load / 21 * 100);
      return '<div class="dt-load-row"><span>' + device.short + '</span><span class="dt-load-track"><i class="dt-load-fill" style="width:' + width + '%;background:' + color(device) + '"></i></span><span class="dt-load-number">' + device.load.toFixed(1) + '</span></div>';
    }).join('');
    var average = devices.slice(0, 7).reduce(function (sum, item) { return sum + item.load; }, 0) / 7;
    $id('avgLoad').textContent = average.toFixed(1) + ' h'; $id('peakLoad').textContent = rows[0].load.toFixed(1) + ' h';
  }
  function renderInsights() {
    $id('insightList').innerHTML = insights.map(function (item, index) {
      return '<button class="dt-insight' + (index === state.activeInsight ? ' active' : '') + '" type="button" data-insight="' + index + '"><span class="dt-insight-level">' + (index + 1) + '</span><span><span class="dt-insight-title">' + item.title + '</span><span class="dt-insight-desc">' + item.desc + '</span></span><span class="dt-insight-status">' + item.status + '</span></button>';
    }).join('');
  }
  function renderOrders() {
    $id('orderBody').innerHTML = orders.map(function (row) {
      var status = row[2] === '延时' ? '<span style="color:#ef7a7a">延时</span>' : '<span style="color:#8cc7d9">准时</span>';
      return '<tr><td>' + row[0] + '</td><td>' + row[1] + '</td><td>' + status + '</td><td><span class="dt-priority ' + row[3].toLowerCase() + '">' + row[3] + '</span></td><td>' + row[4] + '</td><td>' + row[5] + '</td></tr>';
    }).join('');
  }
  function renderQuestions() {
    var codes = ['delivery_risk', 'priority_queue', 'impact_chain', 'resource_eligibility', 'material_safety'];
    $id('queryList').innerHTML = insights.map(function (item, index) { return '<button class="dt-query" type="button" data-question="' + index + '">' + item.title + '<span class="dt-query-code">' + codes[index] + '</span></button>'; }).join('');
  }
  function selectDevice(device) {
    state.selected = device;
    $id('deviceSelection').innerHTML = '当前选择：<strong>' + device.id + ' ' + device.name + '</strong> · ' + device.detail + '，设备负荷 ' + Math.round(device.load / 21 * 100) + '%';
    $id('assistantAnswer').innerHTML = '<strong>' + device.id + ' 状态：</strong>' + device.detail + '。当前负荷 <em>' + device.load.toFixed(1) + ' h</em>，' + (device.state === 'fault' ? '需要优先处理物料补给。' : device.state === 'warning' ? '建议执行设备点检。' : '暂不需要人工干预。');
    drawTwin();
  }
  function setAnswer(index) { state.activeInsight = index; $id('assistantAnswer').innerHTML = insights[index].answer; renderInsights(); }
  function roundedRect(x, y, w, h, r) { var n = Math.min(r, w / 2, h / 2); ctx.beginPath(); ctx.moveTo(x + n, y); ctx.arcTo(x + w, y, x + w, y + h, n); ctx.arcTo(x + w, y + h, x, y + h, n); ctx.arcTo(x, y + h, x, y, n); ctx.arcTo(x, y, x + w, y, n); ctx.closePath(); }
  function drawTwin() {
    if (!canvas || !ctx) return;
    var box = canvas.getBoundingClientRect(), ratio = window.devicePixelRatio || 1, width = box.width, height = box.height;
    canvas.width = Math.max(1, Math.round(width * ratio)); canvas.height = Math.max(1, Math.round(height * ratio)); ctx.setTransform(ratio, 0, 0, ratio, 0, 0); ctx.clearRect(0, 0, width, height); ctx.fillStyle = '#071018'; ctx.fillRect(0, 0, width, height);
    ctx.strokeStyle = 'rgba(70,136,156,.14)'; ctx.lineWidth = 1;
    for (var gx = 18; gx < width; gx += 24) { ctx.beginPath(); ctx.moveTo(gx, 0); ctx.lineTo(gx, height); ctx.stroke(); }
    for (var gy = 18; gy < height; gy += 24) { ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(width, gy); ctx.stroke(); }
    [['SMT 贴片区',.06,.14,.35,.30],['检测区',.44,.14,.24,.30],['包装区',.70,.14,.23,.30],['物料与缓存区',.06,.52,.35,.30],['复检区',.44,.52,.24,.30],['仓储区',.70,.52,.23,.30]].forEach(function (z) { var x=z[1]*width,y=z[2]*height,w=z[3]*width,h=z[4]*height; ctx.fillStyle='rgba(26,58,70,.20)';ctx.strokeStyle='rgba(66,128,148,.35)';roundedRect(x,y,w,h,5);ctx.fill();ctx.stroke();ctx.fillStyle='#627b86';ctx.font='11px Arial';ctx.fillText(z[0],x+8,y+16); });
    [[.15,.30,.34,.30],[.34,.30,.54,.30],[.54,.30,.76,.30],[.15,.66,.54,.66],[.54,.66,.76,.66],[.76,.30,.90,.48],[.76,.66,.90,.48]].forEach(function (line) { ctx.strokeStyle='rgba(51,187,222,.55)';ctx.lineWidth=3;ctx.setLineDash([7,6]);ctx.beginPath();ctx.moveTo(line[0]*width,line[1]*height);ctx.lineTo(line[2]*width,line[3]*height);ctx.stroke(); }); ctx.setLineDash([]);
    devices.forEach(function (device) { var x=device.x*width,y=device.y*height,selected=device.id===state.selected.id,c=color(device); if(selected){ctx.beginPath();ctx.arc(x,y,24,0,Math.PI*2);ctx.fillStyle='rgba(38,188,225,.12)';ctx.fill();}ctx.beginPath();ctx.arc(x,y,selected?13:10,0,Math.PI*2);ctx.fillStyle=c;ctx.fill();ctx.strokeStyle=selected?'#d4f8ff':'#0e2027';ctx.lineWidth=selected?2:1;ctx.stroke();ctx.fillStyle='#d2e3e7';ctx.font='10px Arial';ctx.textAlign='center';ctx.fillText(device.id,x,y+27);ctx.textAlign='left'; });
    ctx.fillStyle='#54707a';ctx.font='10px Arial';ctx.fillText('A 区生产楼 1F · 数字孪生空间',14,height-14);
  }
  function refreshData() {
    devices.forEach(function (d) { d.load = Math.max(2.4, Math.min(21, +(d.load + (Math.random() - .45) * .8).toFixed(1))); });
    state.output = Math.min(558, state.output + Math.floor(Math.random() * 4 + 1)); $id('actualOutput').textContent = state.output; $id('actualNote').textContent = '完成率 ' + (state.output / 558 * 100).toFixed(1) + '%'; $id('oeeValue').textContent = (86.8 + Math.random() * 1.7).toFixed(1) + '%'; renderLoads(); selectDevice(state.selected); updateStamp('已完成一次生产态势同步');
  }
  function restartTimer() { if (state.interval) window.clearInterval(state.interval); if ($id('liveToggle').checked) state.interval = window.setInterval(refreshData, Number($id('refreshRate').value)); }
  function escapeHtml(text) { return text.replace(/[&<>]/g, function (c) { return ({'&':'&amp;','<':'&lt;','>':'&gt;'})[c]; }); }
  function bindEvents() {
    window.addEventListener('resize', drawTwin); if (typeof ResizeObserver !== 'undefined') new ResizeObserver(drawTwin).observe(canvas.parentElement);
    canvas.addEventListener('click', function (event) { var r=canvas.getBoundingClientRect(),x=(event.clientX-r.left)/r.width,y=(event.clientY-r.top)/r.height,target=devices.reduce(function(best,d){var distance=Math.pow(d.x-x,2)+Math.pow(d.y-y,2);return !best||distance<best.distance?{device:d,distance:distance}:best;},null);if(target&&target.distance<.012)selectDevice(target.device); });
    $id('refreshButton').addEventListener('click', refreshData); $id('focusAlertButton').addEventListener('click', function(){selectDevice(devices[6]);$id('footerMessage').textContent='已定位物料缓存区异常';});
    $id('liveToggle').addEventListener('change', function(){restartTimer();$id('twinStatus').textContent=this.checked?'数据链路正常':'实时更新已暂停';}); $id('refreshRate').addEventListener('change', restartTimer);
    $id('insightList').addEventListener('click', function(event){var button=event.target.closest('[data-insight]');if(button)setAnswer(Number(button.getAttribute('data-insight')));}); $id('queryList').addEventListener('click', function(event){var button=event.target.closest('[data-question]');if(button)setAnswer(Number(button.getAttribute('data-question')));});
    $id('chatForm').addEventListener('submit', function(event){event.preventDefault();var input=$id('chatInput'),question=input.value.trim();if(!question)return;$id('assistantAnswer').innerHTML='<strong>已接收问题：</strong>'+escapeHtml(question)+'<br>系统已关联当前设备状态、订单风险与物料库存。建议先查看 MCU 物料预警与 SMT-02 的异常影响链。';input.value='';});
    document.querySelectorAll('.dt-nav-item').forEach(function(button){button.addEventListener('click',function(){document.querySelectorAll('.dt-nav-item').forEach(function(item){item.classList.remove('active');});button.classList.add('active');});});
  }
  renderLoads(); renderInsights(); renderOrders(); renderQuestions(); drawTwin(); updateStamp('生产态势已加载'); bindEvents(); restartTimer();
}());
