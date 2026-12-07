// Copyright (c) 2026 CourseAssistant contributors. All rights reserved.
// SPDX-License-Identifier: LicenseRef-Proprietary
// Independent local utility. Not affiliated with any third-party learning platform.

const token = document.querySelector('meta[name="control-token"]').content;
const labels = {idle:'未运行',starting:'启动中',waiting_login:'等待登录',discovering:'读取课程',learning:'学习中',resuming:'恢复中',paused:'已暂停',pending:'待学习',exam_pending:'视频完成，待考试',skipped:'已跳过（非视频）',failed:'失败',needs_attention:'需要人工处理',stopped:'已停止',completed:'本轮完成',error:'运行异常'};
const byId = id => document.getElementById(id);
const text = (id, value) => { byId(id).textContent = value; };
const escapeHtml = value => String(value ?? '').replace(/[&<>'"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));
let courseRecords = [];
let courseFilter = 'all';
let courseSearch = '';
const statusLabel = status => labels[status] || status || '未知';
const isAbnormal = status => ['needs_attention','failed','error'].includes(status);
const speedLabels = {1:'1x',1.25:'1.25x',1.5:'1.5x',1.75:'1.75x',2:'2x'};

function renderSpeed(speed) {
  const value = Number(speed) || 1;
  for (const button of document.querySelectorAll('.speed-option')) {
    button.classList.toggle('active', Math.abs(Number(button.dataset.speed) - value) < 0.01);
  }
  text('speed-current', `当前 ${speedLabels[value] || `${value}x`}`);
}

async function setSpeed(value) {
  try {
    const response = await fetch('/api/speed', {
      method:'POST',
      headers:{'X-Control-Token':token,'Content-Type':'application/json'},
      body:JSON.stringify({speed:Number(value)})
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || '倍速设置失败');
    renderSpeed(result.speed);
    await refresh();
    text('message', `播放倍速已设为 ${speedLabels[result.speed] || result.speed + 'x'}，将应用到当前和后续视频`);
  } catch (error) { text('message', error.message); }
}

function countFor(filter) {
  if (filter === 'all') return courseRecords.length;
  if (filter === 'abnormal') return courseRecords.filter(c => isAbnormal(c.status)).length;
  return courseRecords.filter(c => c.status === filter).length;
}

function matchesCourse(course) {
  const status = course.status || '';
  if (courseFilter === 'abnormal') {
    if (!isAbnormal(status)) return false;
  } else if (courseFilter !== 'all' && status !== courseFilter) {
    return false;
  }
  if (!courseSearch) return true;
  const haystack = [
    course.title,
    course.page_status,
    statusLabel(status),
    course.message,
    course.progress,
  ].join(' ').toLowerCase();
  return haystack.includes(courseSearch);
}

function renderCourses() {
  for (const filter of ['all','pending','learning','exam_pending','completed','skipped','abnormal']) {
    const target = byId(`count-${filter}`);
    if (target) target.textContent = countFor(filter);
  }
  for (const chip of document.querySelectorAll('.filter-chip')) {
    const active = chip.dataset.filter === courseFilter;
    chip.classList.toggle('active', active);
    chip.setAttribute('aria-pressed', String(active));
  }
  const rows = courseRecords.filter(matchesCourse);
  if (!rows.length) {
    const message = courseRecords.length ? '没有匹配的课程记录' : '暂无记录';
    byId('courses').innerHTML = `<tr><td colspan="5">${message}</td></tr>`;
    return;
  }
  byId('courses').innerHTML = rows.map(course => {
    const status = course.status || '';
    const rowClass = status === 'exam_pending' ? 'exam-row' : isAbnormal(status) ? 'abnormal-row' : status === 'skipped' ? 'skipped-row' : '';
    const progress = course.progress ?? course.media?.video_percent;
    return `<tr class="${rowClass}"><td>${escapeHtml(course.title)}</td><td>${escapeHtml(course.page_status || statusLabel(status))}</td><td><span class="status-pill ${escapeHtml(status)}">${escapeHtml(statusLabel(status))}</span></td><td>${progress === null || progress === undefined ? '—' : `${progress}%`}</td><td>${escapeHtml(course.message || '')}</td></tr>`;
  }).join('');
}

for (const chip of document.querySelectorAll('.filter-chip')) {
  chip.addEventListener('click', () => {
    courseFilter = chip.dataset.filter;
    renderCourses();
  });
}

byId('course-search-btn').addEventListener('click', () => {
  courseSearch = byId('course-search').value.trim().toLowerCase();
  renderCourses();
});
byId('course-search').addEventListener('keydown', event => {
  if (event.key === 'Enter') {
    event.preventDefault();
    byId('course-search-btn').click();
  }
});
byId('course-search-clear').addEventListener('click', () => {
  byId('course-search').value = '';
  courseSearch = '';
  renderCourses();
});

for (const button of document.querySelectorAll('.speed-option')) {
  button.addEventListener('click', () => setSpeed(button.dataset.speed));
}

async function action(name) {
  try {
    const response = await fetch(`/api/${name}`, {method:'POST', headers:{'X-Control-Token':token}});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || '操作失败');
    await refresh();
  } catch (error) { text('message', error.message); }
}

for (const name of ['start','pause','resume','stop','confirm-login']) {
  byId(name).addEventListener('click', () => action(name));
}

async function refresh() {
  try {
    const response = await fetch('/api/status', {cache:'no-store'});
    const data = await response.json();
    const run = data.run;
    const current = run.current_course;
    text('status', labels[run.status] || run.status);
    byId('status').className = `badge ${run.status}`;
    text('message', run.message || '—');
    text('current-course', current ? current.title : '—');
    text('video-progress', current && current.video_percent !== null && current.video_percent !== undefined ? `${current.video_percent}%` : '—');
    text('completed-count', run.completed_this_run || 0);
    text('resume-count', run.resume_count || 0);
    text('updated-at', run.updated_at ? new Date(run.updated_at).toLocaleString() : '—');
    const scope = data.config.course_scope;
    renderSpeed(data.config.playback_speed || 1);
    const includes = scope.include_keywords.length ? scope.include_keywords.join('、') : '无关键字';
    const urls = scope.course_urls.length ? `；指定链接 ${scope.course_urls.length} 条` : '';
    text('scope', `${scope.allow_all_pending ? '允许全部待学课程' : '仅白名单'}；名称关键字：${includes}${urls}；本轮最多 ${scope.max_courses} 门`);
    text('webhook', data.config.webhook_configured ? 'Webhook 已配置' : 'Webhook 未配置');
    byId('start').disabled = data.active;
    byId('pause').disabled = !data.active || ['paused','waiting_login','stopped','completed'].includes(run.status);
    byId('resume').disabled = !data.active || !['paused','needs_attention'].includes(run.status);
    byId('stop').disabled = !data.active;
    byId('confirm-login').disabled = !data.active || !['waiting_login','needs_attention'].includes(run.status);

    courseRecords = Object.values(data.courses || {});
    renderCourses();
    const history = (data.history || []).slice(-10).reverse();
    byId('history').innerHTML = history.length ? history.map(item => `<li><strong>${escapeHtml(item.title)}</strong> · ${escapeHtml(labels[item.status] || item.status)}<br><span class="muted">${escapeHtml(item.at)} ${escapeHtml(item.message || '')}</span></li>`).join('') : '<li>暂无事件</li>';
  } catch (error) { text('message', `控制台连接失败：${error.message}`); }
}

refresh();
setInterval(refresh, 2000);
