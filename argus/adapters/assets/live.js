'use strict';

const byId = id => document.getElementById(id);
const sources = {
  web: 'Argus Web',
  screen: 'Argus Screen',
  claude: 'Claude · Computer Use',
  codex: 'Codex · Computer Use',
};
const clock = new Intl.DateTimeFormat(undefined, {timeStyle: 'medium', hour12: false});
const token = readToken();
let session = null;
let online = false;
let sending = false;
let refreshTimer, refreshRequest, frameRequest, frameUrl;
let selected = null;
let draftStep = null;
const editedDrafts = new Map();
let pin = null;
let preview = null;
let viewedNote = null;
let lastSnapshot;

function readToken() {
  const fragment = location.hash.slice(1);
  history.replaceState(null, '', location.pathname);
  const key = 'argus-live';
  try {
    if (fragment) sessionStorage.setItem(key, fragment);
    return fragment || sessionStorage.getItem(key);
  } catch {
    return fragment;
  }
}

function element(name, text, className) {
  const node = document.createElement(name);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function status(text) {
  const label = text.replaceAll('_', ' ');
  const colors = {
    in_progress: 'info', reported: 'info', exercised: 'ok', delivered: 'ok',
    blocked: 'wait', interrupted: 'wait', pending: 'wait', inconclusive: 'wait', error: 'fail',
    verified: 'fail', reproduced: 'fail',
  };
  return element('span', label.charAt(0).toUpperCase() + label.slice(1), 'status ' + (colors[text] || ''));
}

function alertUser(message) {
  byId('alert').textContent = message;
  byId('alert').hidden = !message;
}

function request(path, options = {}) {
  return fetch(path, {
    ...options, cache: 'no-store', credentials: 'omit', redirect: 'error', mode: 'same-origin',
    headers: {Authorization: 'Bearer ' + token, ...options.headers},
    signal: options.signal || AbortSignal.timeout(8000),
  });
}

async function refresh() {
  clearTimeout(refreshTimer);
  const controller = new AbortController();
  refreshRequest = controller;
  let retry = true;
  try {
    const response = await request('/api/live', {
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(5000)]),
    });
    if (response.status === 401) {
      retry = false;
      throw new Error();
    }
    if (!response.ok) throw new Error();
    const snapshot = await response.text();
    if (controller.signal.aborted) return;
    if (online && !sending && snapshot === lastSnapshot) return;
    const data = JSON.parse(snapshot);
    if (!online) alertUser('');
    online = true;
    byId('connection').textContent = 'Connected';
    byId('connection').classList.add('online');
    render(data);
    lastSnapshot = snapshot;
  } catch {
    if (controller.signal.aborted) return;
    online = false;
    byId('connection').classList.remove('online');
    byId('connection').textContent = retry ? 'Reconnecting' : 'Access required';
    alertUser(retry ? 'Connection lost. The preview may be stale. Reconnecting…' :
      'Open the private Argus Live link from this server to connect.');
    byId('session-state').textContent = 'Disconnected';
    byId('hint').textContent = 'Controls are unavailable.';
    controls();
  } finally {
    if (!controller.signal.aborted && retry) {
      refreshTimer = setTimeout(refresh, online ? 800 : 2400);
    }
  }
}

async function post(path, payload, success) {
  if (sending || !online || session?.state !== 'active') return;
  clearTimeout(refreshTimer);
  refreshRequest?.abort();
  sending = true;
  controls();
  alertUser('');
  try {
    const response = await request('/api/' + path, {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({run_id: session.run_id, ...payload}),
    });
    const result = await response.json();
    if (response.ok) success?.();
    else alertUser(result.error || 'The server declined this request.');
  } catch {
    alertUser('No reply received. Check the session before trying again.');
  } finally {
    await refresh();
    sending = false;
    controls();
  }
}

function isHost() {
  return session.source === 'claude' || session.source === 'codex';
}

function current() {
  return selected || session?.steps.at(-1);
}

function anchor() {
  return draftStep || current();
}

function retained(step) {
  return session?.steps.some(s => s.id === step?.id);
}

function controls() {
  const active = online && session?.state === 'active' && !sending;
  const step = anchor();
  byId('pause').disabled = !active;
  byId('single-step').disabled = !active || !session.paused || session.busy || session.step_ready;
  byId('pace').disabled = !active;
  byId('note').disabled = !step || sending;
  byId('send').disabled = !active || !retained(step) || !byId('note').value.trim();
  byId('draft').disabled = !step;
  byId('anchor').disabled = !step;
  byId('anchor').textContent = step ? 'Step ' + step.id : 'No step selected';
  byId('clear-pin').disabled = sending;
  byId('position').hidden = !pin;
  byId('point').textContent = pin ? pointText(pin) : '';
  byId('delivery').textContent = !step ? '' :
    !retained(step) ? 'This step expired. You can still save a local issue draft.' :
    session.state !== 'active' ? 'Feedback is closed. Drafts stay local.' :
    step.frame ? 'Sends this note to the agent and saves the frame.' :
      'Sends this note to the agent and saves it in the report.';
}

function render(data) {
  const previous = session;
  if (previous?.run_id !== data.run_id) {
    const issue = byId('issue');
    const body = byId('issue-body');
    if (previous && !issue.open && (byId('note').value.trim() || pin)) {
      openDraft('Issue draft', issueMarkdown());
    }
    editedDrafts.clear();
    if (issue.open) {
      byId('issue-heading').textContent = 'Previous session · local draft';
    } else {
      body.value = body.defaultValue = '';
    }
    selected = draftStep = pin = viewedNote = null;
    byId('note').value = '';
    alertUser('');
  }
  session = data;
  const paused = data.state === 'active' && data.paused;
  document.body.dataset.state = paused ? 'paused' : data.state;
  document.body.classList.toggle('host', isHost());
  byId('source').textContent = sources[data.source] || 'Waiting for a session';
  const hold = data.step_ready ? 'One step ready' : data.busy ? 'Pausing after this action' : 'Paused';
  byId('session-state').textContent = paused ? hold :
    {active: 'In progress', finished: 'Session finished', failed: 'Session failed',
      idle: 'Ready for testing', starting: 'Starting', stopping: 'Finishing'}[data.state];
  byId('hint').textContent = data.state === 'active' ?
    (isHost() ? 'Pause at next checkpoint' : 'Pause between actions') :
    data.state === 'idle' ? 'Start a session in your agent to see its steps.' :
      'Review the captured steps and save an issue draft locally.';
  byId('pause').querySelector('span').textContent = paused ? 'Resume' : 'Pause';
  byId('pause').title = byId('hint').textContent;
  byId('pause').classList.toggle('resume', paused);
  byId('pause-icon').classList.toggle('off', paused);
  byId('play-icon').classList.toggle('off', !paused);
  if (byId('pace').value !== String(data.pace_ms)) byId('pace').value = String(data.pace_ms);
  if (JSON.stringify(previous?.goals) !== JSON.stringify(data.goals)) renderGoals();
  if (JSON.stringify(previous?.test_suites) !== JSON.stringify(data.test_suites)) renderSuites();
  if (JSON.stringify(previous?.findings) !== JSON.stringify(data.findings)) renderFindings();
  const changed = previous?.steps.at(-1)?.id !== data.steps.at(-1)?.id ||
    previous?.steps.length !== data.steps.length || previous?.run_id !== data.run_id;
  if (changed) renderHistory();
  if (changed || JSON.stringify(previous?.feedback) !== JSON.stringify(data.feedback)) renderFeedback();
  display();
}

function renderGoals() {
  const goals = session.goals;
  const exercised = goals.filter(g => g.status === 'exercised').length;
  byId('progress').textContent = goals.length ? exercised + '/' + goals.length + ' exercised' : 'No goals';
  byId('coverage').hidden = !goals.length;
  byId('coverage').max = goals.length || 1;
  byId('coverage').value = exercised;
  byId('segments').replaceChildren(...goals.map(goal => element('span', null, goal.status)));
  byId('goals').replaceChildren(...goals.map(goal => {
    const row = element('li');
    row.className = goal.status;
    row.title = status(goal.status).textContent;
    row.append(element('span', goal.goal), element('span', row.title, 'sr'));
    return row;
  }));
}

function renderSuites() {
  byId('project-tests').hidden = !session.test_suites.length;
  const expanded = new Set([...byId('suites').querySelectorAll('details[open]')].map(d => d.dataset.name));
  byId('suites').replaceChildren(...session.test_suites.map(suite => {
    const row = element('li');
    const heading = element('div', null, 'row');
    heading.append(element('span', suite.name), status(suite.status));
    const counts = element('div', null, 'counts');
    for (const key of ['passed', 'failed', 'errors', 'skipped']) {
      const label = key === 'errors' && suite[key] === 1 ? 'error' : key;
      counts.append(element('span', suite[key] + ' ' + label, suite[key] ? key : ''));
    }
    row.append(heading, counts);
    if (suite.failures.length) {
      const details = element('details');
      details.dataset.name = suite.name;
      details.open = expanded.has(suite.name);
      details.append(element('summary', 'Failure examples'),
        ...suite.failures.map(name => element('code', name)));
      row.append(details);
    }
    return row;
  }));
}

function renderFindings() {
  byId('finding-count').textContent = session.findings.length;
  byId('no-findings').hidden = !!session.findings.length;
  byId('findings').replaceChildren(...session.findings.map(finding => {
    const row = element('li');
    const detail = element('p', finding.severity + '  /  ' + status(finding.status).textContent, 'eyebrow');
    const draft = element('button', 'Draft Jira issue', 'subtle');
    draft.onclick = () => {
      const evidence = [
        'Summary: ' + finding.title, 'Severity: ' + finding.severity,
        'Source: ' + sources[session.source] + (isHost() ? ' (host-reported)' : ''),
        'Verification: ' + status(finding.status).textContent,
        'Run: ' + session.run_id, 'Location: ' + (finding.url || 'Unavailable'),
        '', finding.description, '', 'Steps to reproduce',
        ...finding.steps.map((step, i) => (i + 1) + '. ' + step),
      ].join('\n');
      openDraft('Jira issue draft', '# Finding for review\n\n' + fenced(evidence));
    };
    row.append(element('div', finding.title), detail, draft);
    return row;
  }));
}

const thumbnails = new WeakMap();

function releaseThumbnail(thumb) {
  const entry = thumbnails.get(thumb);
  if (!entry) return;
  entry.controller.abort();
  if (entry.url) URL.revokeObjectURL(entry.url);
  thumbnails.delete(thumb);
  thumb.textContent = '▤';
}

async function loadThumbnail(thumb) {
  if (thumbnails.has(thumb)) return;
  const entry = {controller: new AbortController()};
  thumbnails.set(thumb, entry);
  try {
    const id = thumb.parentElement.dataset.step;
    const response = await request('/api/frames/' + id, {
      signal: AbortSignal.any([entry.controller.signal, AbortSignal.timeout(8000)]),
    });
    if (!response.ok) throw new Error();
    const blob = await response.blob();
    if (entry.controller.signal.aborted) return;
    const image = element('img');
    image.alt = '';
    image.draggable = false;
    entry.url = URL.createObjectURL(blob);
    image.src = entry.url;
    await image.decode();
    if (!entry.controller.signal.aborted) thumb.replaceChildren(image);
  } catch {
    if (thumbnails.get(thumb) === entry) releaseThumbnail(thumb);
  }
}

const filmstrip = new IntersectionObserver(entries => {
  for (const {target, isIntersecting} of entries) {
    if (isIntersecting && target.isConnected) loadThumbnail(target);
    else releaseThumbnail(target);
  }
}, {root: byId('timeline'), rootMargin: '0px 80px'});

function scrollToStep(id) {
  const timeline = byId('timeline');
  const button = timeline.querySelector('[data-step="' + Number(id) + '"]');
  if (!button) return;
  const bounds = timeline.getBoundingClientRect();
  const clip = button.getBoundingClientRect();
  if (clip.right > bounds.right) timeline.scrollLeft += clip.right - bounds.right + 4;
  else if (clip.left < bounds.left) timeline.scrollLeft -= bounds.left - clip.left + 4;
}

new ResizeObserver(() => scrollToStep(current()?.id)).observe(byId('timeline'));

function renderHistory() {
  const {steps, dropped} = session;
  byId('step-count').textContent = steps.length + (steps.length === 1 ? ' step' : ' steps');
  byId('no-steps').hidden = !!steps.length;
  byId('dropped').hidden = !dropped;
  byId('dropped').textContent = dropped + ' earlier steps expired.';
  const timeline = byId('timeline');
  const ids = new Set(steps.map(step => String(step.id)));
  for (const row of [...timeline.children]) {
    if (ids.has(row.firstChild.dataset.step)) continue;
    const thumb = row.querySelector('.thumb');
    filmstrip.unobserve(thumb);
    releaseThumbnail(thumb);
    row.remove();
  }
  const latest = Number(timeline.lastElementChild?.firstChild.dataset.step || -1);
  for (const step of steps) {
    if (step.id <= latest) continue;
    const row = element('li');
    const button = element('button');
    button.dataset.step = step.id;
    button.dataset.status = step.status;
    const timestamp = clock.format(step.timestamp * 1000);
    button.title = ['Step ' + step.id, step.action, timestamp, step.status].join(' · ');
    button.setAttribute('aria-label', button.title);
    const thumb = element('span', step.frame ? '▤' : '', 'thumb');
    if (!step.frame) {
      thumb.classList.add('text-thumb');
      thumb.append(element('span', timestamp), element('strong', step.action));
    }
    thumb.setAttribute('aria-hidden', 'true');
    const label = element('span', null, 'clip-label');
    label.append(element('span', String(step.id).padStart(2, '0'), 'step-number'),
      element('span', step.action, 'step-action'), element('time', timestamp));
    button.append(thumb, label);
    button.onclick = () => choose(step);
    row.append(button);
    timeline.append(row);
    if (step.frame) filmstrip.observe(thumb);
  }
  if (!selected && steps.length) timeline.scrollLeft = timeline.scrollWidth;
}

function pointText(point) {
  return 'Pin ' + Math.round(point.x * 100) + '% across, ' + Math.round(point.y * 100) + '% down';
}

function renderFeedback() {
  byId('feedback').replaceChildren(...[...session.feedback].reverse().map(note => {
    const step = session.steps.find(s => s.id === note.step_id);
    const item = element('li');
    const heading = element('div', null, 'row');
    const link = element('button', 'Step ' + note.step_id + (step ? '' : ' · expired'), 'subtle');
    link.dataset.number = note.id;
    link.disabled = !step;
    link.onclick = () => choose(step, note);
    heading.append(link, status(note.delivered ? 'delivered' : 'pending'));
    item.append(heading, element('p', note.text));
    if (note.x != null) link.title = pointText(note);
    return item;
  }));
}

function placeholder(title, text, retry = false) {
  byId('capture').hidden = true;
  byId('placeholder').hidden = false;
  byId('empty-title').textContent = title;
  byId('empty-help').textContent = text;
  byId('retry').hidden = !retry;
}

async function loadFrame(step) {
  frameRequest?.abort();
  if (frameUrl) URL.revokeObjectURL(frameUrl);
  const image = byId('frame');
  image.removeAttribute('src');
  const tests = step?.operation === 'record_test_suite';
  const textOnly = Boolean(step && !step.frame && (isHost() || tests));
  byId('text-step').hidden = !textOnly;
  byId('placeholder').classList.toggle('report', textOnly);
  if (!step) {
    placeholder('Waiting for a step', 'Start a web, screen or Computer Use test from your agent.');
    return;
  }
  if (!step.frame) {
    if (textOnly) {
      byId('text-origin').textContent = tests ? 'Project tests · Host-reported' : sources[session.source];
      byId('text-action').textContent = step.action;
      byId('text-result').textContent = step.outcome;
      placeholder(tests ? 'Latest counts for this step' : 'No screenshot supplied', '');
    } else {
      placeholder('No screenshot for this step', 'See the details below.');
    }
    return;
  }
  placeholder('Loading screenshot…', '');
  const controller = new AbortController();
  frameRequest = controller;
  try {
    const response = await request('/api/frames/' + step.id, {
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(8000)]),
    });
    if (!response.ok) throw new Error();
    const blob = await response.blob();
    if (controller.signal.aborted) return;
    frameUrl = URL.createObjectURL(blob);
    image.alt = 'Screenshot of step ' + step.id;
    image.src = frameUrl;
    await image.decode();
    if (controller.signal.aborted) return;
    byId('placeholder').hidden = true;
    byId('capture').hidden = false;
  } catch {
    if (!controller.signal.aborted) placeholder('Preview unavailable', 'The image may have expired.', true);
  }
}

function display() {
  const step = current();
  if (step?.id !== preview?.id || step?.frame !== preview?.frame) {
    preview = step;
    loadFrame(step);
  }
  const message = step?.outcome || '';
  byId('step-title').textContent = step?.action || 'Waiting for a step';
  byId('step-number').textContent = step ? 'Step ' + step.id : 'Preview';
  byId('outcome').textContent = message;
  byId('location').textContent = step?.location || '';
  byId('location').title = byId('location').textContent;
  byId('timestamp').textContent = step ? clock.format(step.timestamp * 1000) : '';
  byId('outcome').classList.toggle('sr', !byId('text-step').hidden);
  byId('outcome').hidden = !message || (!isHost() && message === step.location);
  byId('frame-help').textContent = step ? [
    isHost() ? 'Host-reported' : status(step.status).textContent,
    ...step.goals,
    step.frame ? 'Read-only · click to mark a point' : '',
  ].filter(Boolean).join(' · ') : 'Only steps reported to this local session are shown.';
  byId('follow').disabled = !selected;
  byId('follow').querySelector('span').textContent = selected ? 'Jump to latest' :
    (session.state === 'active' ? 'Following live' : 'Latest');
  for (const button of byId('timeline').querySelectorAll('button')) {
    button.setAttribute('aria-current', Number(button.dataset.step) === step?.id ? 'step' : 'false');
    button.classList.toggle('annotated', session.feedback.some(n => n.step_id === Number(button.dataset.step)));
  }
  const point = pin && draftStep?.id === step?.id ? pin :
    viewedNote?.step_id === step?.id ? viewedNote :
    session.feedback.findLast(n => n.step_id === step?.id && n.x != null);
  byId('marker').classList.toggle('off', point?.x == null);
  if (point?.x != null) {
    for (const circle of byId('marker').querySelectorAll('circle')) {
      circle.setAttribute('cx', point.x * 100 + '%');
      circle.setAttribute('cy', point.y * 100 + '%');
    }
    const number = byId('marker').querySelector('text');
    number.setAttribute('x', point.x * 100 + '%');
    number.setAttribute('y', point.y * 100 + '%');
    number.textContent = point.id || '+';
  }
  controls();
}

function choose(step, note = null) {
  selected = step;
  viewedNote = note;
  display();
  scrollToStep(current()?.id);
}

function expand(expanded) {
  document.body.classList.toggle('expanded', expanded);
  const button = byId('expand');
  button.setAttribute('aria-pressed', expanded);
  button.title = expanded ? 'Restore workspace' : 'Expand preview';
  button.setAttribute('aria-label', button.title);
  byId('expand-icon').setAttribute('d', expanded ?
    'M3 8h5V3m5 0v5h5M8 21v-5H3m10 5v-5h5' :
    'M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5');
}

byId('expand').onclick = () => expand(!document.body.classList.contains('expanded'));
window.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !byId('issue').open) expand(false);
});

byId('timeline').onkeydown = event => {
  const keys = {ArrowRight: 1, ArrowLeft: -1};
  if (!keys[event.key]) return;
  event.preventDefault();
  const index = session.steps.findIndex(step => step.id === current()?.id);
  const target = session.steps[index + keys[event.key]];
  if (target) {
    choose(target);
    byId('timeline').querySelector('[aria-current="step"]').focus({preventScroll: true});
  }
};

byId('retry').onclick = () => loadFrame(current());
byId('follow').onclick = () => choose(null);
byId('anchor').onclick = () => choose(anchor());
byId('pause').onclick = () => post('control', {action: session.paused ? 'resume' : 'pause'});
byId('single-step').onclick = () => post('control', {action: 'step'});
byId('pace').onchange = event => post('control', {action: 'pace', pace_ms: Number(event.target.value)});

function mark(x, y) {
  if (sending) return;
  if (draftStep && draftStep.id !== current().id) {
    alertUser('Your note is pinned to step ' + draftStep.id + '. Send or clear it before marking a different step.');
    return;
  }
  const bound = value => Math.max(0, Math.min(1, value));
  pin = {x: bound(x), y: bound(y)};
  draftStep = current();
  if (document.body.classList.contains('expanded')) expand(false);
  choose(draftStep);
  alertUser('');
}

byId('capture').onpointerdown = () => {
  if (!selected) choose(current());
};

byId('capture').onclick = event => {
  const rect = byId('frame').getBoundingClientRect();
  if (event.detail) mark((event.clientX - rect.left) / rect.width, (event.clientY - rect.top) / rect.height);
  else mark(.5, .5);
};

byId('capture').onkeydown = event => {
  const move = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]}[event.key];
  if (!move) return;
  event.preventDefault();
  mark((pin?.x ?? .5) + move[0] * .02, (pin?.y ?? .5) + move[1] * .02);
};

byId('clear-pin').onclick = () => {
  pin = null;
  if (!byId('note').value) draftStep = null;
  display();
};

byId('note').onfocus = () => {
  if (!selected) choose(anchor());
};

byId('note').oninput = () => {
  draftStep = pin || byId('note').value ? (draftStep || current()) : null;
  if (draftStep && !selected) choose(draftStep);
  controls();
};

byId('comment').onsubmit = event => {
  event.preventDefault();
  if (byId('send').disabled) return;
  post('feedback', {step_id: anchor().id, text: byId('note').value.trim(), ...pin}, () => {
    draftStep = pin = null;
    byId('note').value = '';
  });
};

function issueMarkdown() {
  const step = anchor();
  const notes = session.feedback.filter(n => n.step_id === step.id);
  if (byId('note').value.trim() || pin) notes.push({text: byId('note').value.trim(), ...pin});
  const evidence = [
    'Source: ' + (step.operation === 'record_test_suite' ? 'Project tests (host-reported)' :
      sources[session.source] + (isHost() ? ' (host-reported)' : '')),
    'Run: ' + session.run_id,
    'Location: ' + (step.location || 'Unavailable'),
    'Step: ' + step.id + ' · ' + new Date(step.timestamp * 1000).toISOString(),
    'Action: ' + step.action,
    'Outcome: ' + (step.outcome || 'No outcome reported'),
    'Status: ' + step.status,
    'Goals: ' + (step.goals.join(', ') || 'None active'),
    ...notes.map(n => 'Feedback: ' + n.text + (n.x == null ? '' : ' (' + pointText(n) + ')')),
  ].join('\n');
  return ['# Review step ' + step.id, '', '## Expected behavior', '', '', '## Evidence', '',
    fenced(evidence), '', 'Screenshots are not attached. Check private data before sharing.'].join('\n');
}

function fenced(evidence) {
  const fence = '~'.repeat(Array.from(evidence.matchAll(/~+/g)).reduce(
    (length, match) => Math.max(length, match[0].length + 1), 3));
  return [fence, evidence, fence].join('\n');
}

function openDraft(title, draft) {
  byId('issue-heading').textContent = title;
  const body = byId('issue-body');
  body.dataset.run = session.run_id;
  body.defaultValue = draft;
  body.value = editedDrafts.get(draft) ?? draft;
  byId('copied').textContent = '';
  byId('issue').showModal();
}
byId('issue-body').oninput = event => {
  const body = event.currentTarget;
  if (body.dataset.run !== session.run_id) return;
  if (body.value === body.defaultValue) editedDrafts.delete(body.defaultValue);
  else editedDrafts.set(body.defaultValue, body.value);
};
byId('draft').onclick = () => openDraft('Issue draft', issueMarkdown());
byId('close').onclick = () => byId('issue').close();
byId('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText(byId('issue-body').value);
    byId('copied').textContent = 'Copied to clipboard.';
  } catch {
    byId('issue-body').select();
    byId('copied').textContent = 'Copy the selected text with your keyboard.';
  }
};
byId('download').onclick = () => {
  const url = URL.createObjectURL(new Blob([byId('issue-body').value], {type: 'text/markdown'}));
  const link = element('a');
  link.href = url;
  link.download = 'argus-issue.md';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};

window.addEventListener('hashchange', () => {
  if (location.hash) location.reload();
});

if (token && /^[A-Za-z0-9_-]+$/.test(token)) refresh();
else {
  byId('connection').textContent = 'Access required';
  byId('session-state').textContent = 'Disconnected';
  byId('hint').textContent = 'Open the private Argus Live link from your server.';
}
