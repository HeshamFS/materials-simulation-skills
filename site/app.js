'use strict';
// Everything on the page comes from data.js. A skill, category or roadmap entry
// added there appears here with its own page, picture and install command.
const {repo, categories, skills, bundles, planned} = window.SITE;
const github = 'https://github.com/' + repo;
const $ = id => document.getElementById(id);
const all = (selector, root = document) => [...root.querySelectorAll(selector)];
const esc = v => String(v).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'})[c]);
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const sum = get => skills.reduce((t, s) => t + get(s), 0);
const byId = new Map(skills.map(s => [s.id, s]));

const paths = {
  search: 'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0Zm-2 5 6 6', menu: 'M3 6h18M3 12h18M3 18h18', close: 'M5 5l14 14M5 19 19 5',
  grid: 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z', list: 'M4 6h16M4 12h16M4 18h16',
  copy: 'M9 9h11v11H9zM5 15H4V4h11v1', done: 'm5 12 5 5L20 7', down: 'm6 9 6 6 6-6', right: 'm9 6 6 6-6 6', play: 'M8 5v14l11-7z'
};
const icon = name => `<svg class="i" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`;
all('[data-icon]').forEach(el => { el.innerHTML = icon(el.dataset.icon); });
for (const [name, path] of [['github', ''], ['request', '/issues/new'], ['contributors', '/graphs/contributors'], ['releases', '/releases'], ['contribute', '/blob/main/CONTRIBUTING.md']]) all(`[data-${name}]`).forEach(a => { a.href = github + path; });

/* Colour and picture. A category takes its colour from config.json, or a steady
   one from its name. A skill without a drawing gets its own crystal. */
const hash = text => [...text].reduce((h, c) => Math.imul(h ^ c.charCodeAt(0), 16777619) >>> 0, 2166136261);
const colours = new Map(categories.map(c => [c.id, c.color]));
const colour = id => colours.get(id) || `hsl(${hash(id)%360} 72% 34%)`;
const groups = [...new Set([...categories.map(c => c.id), ...skills.map(s => s.cat)])].filter(id => skills.some(s => s.cat === id));
const names = new Map(categories.map(c => [c.id, c.label]));
const label = id => names.get(id) || id.replace(/-/g, ' ').replace(/^./, c => c.toUpperCase());
function crystal(id) {
  let seed = hash(id);
  const next = () => (seed = Math.imul(seed ^ seed >>> 15, 2246822507) + 0x9e3779b9 >>> 0) / 4294967296;
  const step = 15 + next()*5, lean = (next()-.5)*14, turn = 3 + Math.floor(next()*4), kind = Math.floor(next()*3), dots = [], lines = [];
  for (let r = 0; r < 5; r++) for (let c = 0; c < 6; c++) {
    const x = 60 + (c-2.5)*step + (r-2)*lean*.5, y = 42 + (r-2)*16, on = (c + r*2) % turn === 0;
    if (c < 5) lines.push(`M${x} ${y}h${step}`);
    if (r < 4 && (kind || c % 2)) lines.push(`M${x} ${y}l${lean*.5} 16`);
    if (r < 4 && c < 5 && kind === 2) lines.push(`M${x} ${y}l${lean*.5+step} 16`);
    dots.push(`<circle cx="${x}" cy="${y}" r="${on ? 5 : 3.2}" fill="${on ? 'currentColor' : 'var(--pale)'}"/>`);
  }
  return `<path d="${lines.join('')}" stroke="var(--mid)"/>${dots.join('')}`;
}
const picture = s => `<svg viewBox="0 0 120 84" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${Object.hasOwn(window.ART, s.id) ? window.ART[s.id] : crystal(s.id)}</svg>`;

/* Commands and copying */
const pretty = text => esc(text).replace(/\S+/g, w => w.length < 24 ? `<span class="nb">${w}</span>` : w);
const command = text => `<code>${pretty(text)}</code><button type="button" class="copy" aria-label="Copy command">${icon('copy')}</button>`;
all('.copy').forEach(b => { b.innerHTML = icon('copy'); });
function toast(text) {
  $('toast').textContent = text; $('toast').classList.add('on');
  clearTimeout(toast.timer); toast.timer = setTimeout(() => $('toast').classList.remove('on'), 2200);
}
async function copy(text, button, source) {
  let ok = false;
  try { await navigator.clipboard.writeText(text); ok = true; } catch {
    const area = Object.assign(document.createElement('textarea'), {value: text, readOnly: true});
    area.style.cssText = 'position:fixed;opacity:0'; document.body.append(area); area.select();
    try { ok = document.execCommand('copy'); } catch {}
    area.remove(); button.focus({preventScroll: true});
  }
  if (ok) {
    toast('Copied');
    if (button.classList.contains('copy')) { button.innerHTML = icon('done'); button.classList.add('done'); setTimeout(() => { button.innerHTML = icon('copy'); button.classList.remove('done'); }, 1800); }
  } else {
    if (source) getSelection().selectAllChildren(source);
    toast(source ? 'Selected. Press Ctrl+C or Cmd+C to copy' : text);
  }
}
document.addEventListener('click', e => {
  const b = e.target.closest('.copy');
  if (b) { const code = b.parentElement.querySelector('code'); copy(code.textContent, b, code); }
});

/* Home */
$('quick').innerHTML = $('closing').innerHTML = command('npx skills add ' + repo);
$('metrics').innerHTML = [[skills.length, 'skill'], [sum(s => s.scripts.length), 'Python script'], [sum(s => s.checks), 'checked result']].map(([n, w]) => `<li><b>${n}</b> ${w}${n === 1 ? '' : 's'}</li>`).join('');
$('planned').innerHTML = planned.map(p => `<a href="${github}/issues/${p.issue}"><h3>${esc(p.title)}</h3><p>${esc(p.about)}${p.note ? `<em>${esc(p.note)}</em>` : ''}</p><span>Issue ${p.issue}</span></a>`).join('');

const plate = s => `<a class="plate tone" style="--c:${colour(s.cat)}" href="#skill-${esc(s.id)}" data-id="${esc(s.id)}">
  <span class="picture">${picture(s)}</span><div class="text"><h3>${esc(s.title)}</h3><p>${esc(s.blurb || s.summary)}</p></div>
  <div class="meta"><b>${esc(label(s.cat))}</b><span>${plural(s.checks, 'check')}</span></div></a>`;
const sheet = $('results'), ordered = groups.flatMap(g => skills.filter(s => s.cat === g));
sheet.className = 'sheet';
sheet.innerHTML = ordered.map(plate).join('');
const entries = ordered.map((s, i) => ({s, el: sheet.children[i], text: [s.title, s.id, s.blurb, s.summary, s.detail, s.when, label(s.cat), ...s.standards, ...s.scripts.flatMap(x => [x.name, x.name.replace(/_/g, ' '), x.about]), ...s.examples.map(x => x.ask)].join(' ').toLowerCase()}));
$('categories').innerHTML = ['', ...groups].map(id => `<button type="button" data-id="${esc(id)}" style="--c:${id ? colour(id) : 'var(--ink)'}">${id ? esc(label(id)) : 'All skills'} <span></span></button>`).join('');
let chosen = '';
function filter() {
  const words = $('query').value.toLowerCase().split(/\s+/).filter(Boolean), hits = entries.filter(e => words.every(w => e.text.includes(w)));
  let shown = 0;
  for (const e of entries) { e.el.hidden = !hits.includes(e) || Boolean(chosen && e.s.cat !== chosen); if (!e.el.hidden) shown++; }
  for (const b of $('categories').children) {
    const n = b.dataset.id ? hits.filter(e => e.s.cat === b.dataset.id).length : hits.length;
    b.lastElementChild.textContent = n; b.setAttribute('aria-pressed', b.dataset.id === chosen); b.disabled = !n && b.dataset.id !== chosen && b.dataset.id !== '';
  }
  $('count').textContent = plural(shown, 'skill') + ' shown';
  $('empty').hidden = shown > 0; sheet.hidden = !shown;
}
$('query').oninput = filter;
$('categories').onclick = e => { const b = e.target.closest('button'); if (b) { chosen = b.dataset.id === chosen ? '' : b.dataset.id; filter(); } };
$('clear').onclick = () => { $('query').value = ''; chosen = ''; filter(); $('query').focus(); };
function layout(name) {
  sheet.classList.toggle('list', name === 'list');
  all('.views button').forEach(x => x.setAttribute('aria-pressed', x.dataset.icon === name));
}
all('.views button').forEach(b => { b.onclick = () => layout(b.dataset.icon); });
if (matchMedia('(max-width: 620px)').matches) layout('list');
filter();

/* Skill page */
const json = text => esc(text).replace(/(&quot;(?:\\.|(?!&quot;).)*?&quot;)(\s*:)?|\b(true|false|null)\b|(?<![\w.])-?\d+(?:\.\d+)?(?:e[+-]?\d+)?(?![\w.])/gi, (m, str, colon, word) => str ? `<span class="${colon ? 'j-k' : 'j-s'}">${str}</span>${colon || ''}` : `<span class="${word ? ({true: 'j-t', false: 'j-f'})[word.toLowerCase()] || 'j-z' : 'j-n'}">${m}</span>`);
const answer = x => `<div class="command">${command(x.run)}</div><pre tabindex="0" aria-label="Output">${/^\s*[{[]/.test(x.out) ? json(x.out) : esc(x.out)}</pre>`;
const nice = b => b.id === 'full' ? 'All domain skills' : label(b.id);
const link = s => `<a href="#skill-${esc(s.id)}">${esc(s.title)}</a>`;
function skillPage(s) {
  const same = ordered.filter(x => x.cat === s.cat && x !== s), at = ordered.indexOf(s);
  const related = [...same, ...ordered.slice(at+1), ...ordered.slice(0, at)].filter((x, i, a) => x !== s && a.indexOf(x) === i).slice(0, 4);
  const inBundles = bundles.filter(b => b.kind === 'curated' && b.id !== 'full' && b.skills.includes(s.id)), needs = s.needs.map(id => byId.get(id)).filter(Boolean);
  const rows = [['Version', esc(s.version)], ['Scripts', s.scripts.length], ['Checked results', s.checks], needs.length && ['Works with', needs.map(link).join(', ')], inBundles.length && ['Bundle', inBundles.map(b => esc(nice(b))).join(', ')], ['Source', `<a href="${github}/tree/main/${esc(s.path)}">GitHub</a>`], ['Changes', `<a href="${github}/blob/main/${esc(s.path)}/CHANGELOG.md">Changelog</a>`]].filter(Boolean);
  $('page').innerHTML = `<article class="tone" style="--c:${colour(s.cat)}">
    <div class="masthead"><div class="wrap"><div>
      <nav class="crumb" aria-label="Breadcrumb"><a href="#library" data-return>Skill library</a>${icon('right')}<a href="#library" data-category="${esc(s.cat)}">${esc(label(s.cat))}</a></nav>
      <h1 tabindex="-1">${esc(s.title)}</h1><p>${esc(s.blurb || s.summary)}</p>
      <div class="command">${command(`npx skills add ${repo} --skill ${s.id}`)}</div>
    </div><div class="big">${picture(s)}</div></div></div>
    <div class="wrap columns"><div>
      ${s.examples.length ? `<section><h2>Questions it answers</h2><div class="asks" role="tablist" aria-label="Example questions" aria-orientation="vertical">${s.examples.map((x, i) => `<button type="button" role="tab" id="ask-${i}" aria-controls="answer">${esc(x.ask)}</button>`).join('')}</div><div class="answer" id="answer" role="tabpanel"></div></section>` : ''}
      <section class="prose"><h2>What it does</h2><p>${esc(s.detail || s.summary)}</p>${s.when ? `<p><strong>Use it for:</strong> ${esc(s.when)}</p>` : ''}</section>
      <section><h2>${s.scripts.length === 1 ? 'The script' : 'The scripts'}</h2><ul class="scripts">${s.scripts.map(x => `<li><a href="${github}/blob/main/${esc(s.path)}/scripts/${esc(x.name)}.py"><code>${esc(x.name)}</code></a><span>${esc(x.about)}</span></li>`).join('')}</ul></section>
      ${s.standards.length ? `<section><h2>What it is based on</h2><ul class="basis">${s.standards.map(x => `<li>${esc(x)}</li>`).join('')}</ul></section>` : ''}
    </div><aside class="facts" aria-label="Details"><dl>${rows.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join('')}</dl>
      <a class="button primary" href="#install-${esc(s.id)}">More ways to install</a><button type="button" class="button secondary" id="share">Copy link to this page</button></aside></div>
    <section class="more"><div class="wrap"><h2>${same.length ? `More in ${esc(label(s.cat).replace(/^[A-Z](?=[a-z])/, c => c.toLowerCase()))}` : 'More skills'}</h2><div class="sheet">${related.map(plate).join('')}</div></div></section></article>`;
  const tabs = all('.asks button', $('page'));
  const pick = i => { tabs.forEach((b, k) => { b.setAttribute('aria-selected', k === i); b.tabIndex = k === i ? 0 : -1; }); $('answer').innerHTML = answer(s.examples[i]); $('answer').setAttribute('aria-labelledby', 'ask-'+i); };
  tabs.forEach((b, i) => {
    b.onclick = () => pick(i);
    b.onkeydown = e => { const d = {ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1}[e.key]; if (d) { e.preventDefault(); const k = (i+d+tabs.length)%tabs.length; pick(k); tabs[k].focus(); } };
  });
  if (tabs.length) pick(0);
  $('share').onclick = e => copy(location.href, e.target);
  return s.title;
}

/* Install page */
// mss name, label, npx skills name
const agents = [['claude', 'Claude Code', 'claude-code'], ['codex', 'Codex', 'codex'], ['cursor', 'Cursor', 'cursor'], ['copilot', 'GitHub Copilot', 'github-copilot'], ['antigravity', 'Antigravity', 'antigravity'], ['amp', 'Amp', 'amp'], ['opencode', 'opencode', 'opencode'], ['grok', 'Grok', 'grok']];
const last = {tool: 'npx', agent: 'claude', scope: 'user'};
function installPage(skill) {
  const radios = (name, items, cls = '') => `<div class="choices ${cls}">${items.map(([v, text, note]) => `<label><input type="radio" name="${name}" id="${name}-${v}" value="${v}"${last[name] === v ? ' checked' : ''}><span>${text}${note ? `<small>${note}</small>` : ''}</span></label>`).join('')}</div>`;
  const option = (v, t) => `<option value="${esc(v)}">${esc(t)}</option>`, group = (t, items) => items.length ? `<optgroup label="${t}">${items.join('')}</optgroup>` : '';
  $('page').innerHTML = `<div class="wrap installer"><h1 tabindex="-1">Install skills</h1><p class="sub">Choose how you work and copy the command. Your agent finds the skills on its own when a question fits.</p>
    <div class="builder"><form>
      <fieldset><legend>How do you want to install?</legend>${radios('tool', [['npx', 'npx', 'Needs Node.js'], ['pip', 'pip', 'Needs Python'], ['plugin', 'Plugin', 'Claude Code only']], 'three')}</fieldset>
      <fieldset id="f-agent"><legend>Which agent do you use?</legend>${radios('agent', agents.map(a => [a[0], a[1]]))}</fieldset>
      <fieldset><label class="label" for="what">What do you want?</label><div class="select"><select id="what">${option('all', `Everything (${plural(skills.length, 'skill')})`)}${group('Bundles', bundles.filter(b => b.kind === 'curated' && b.id !== 'full').map(b => option('b:'+b.id, `${nice(b)} (${b.skills.length})`)))}${group('Categories', bundles.filter(b => groups.includes(b.id)).map(b => option('b:'+b.id, `${label(b.id)} (${b.skills.length})`)))}${group('Single skill', ordered.map(s => option('s:'+s.id, s.title)))}</select>${icon('down')}</div></fieldset>
      <fieldset id="f-scope"><legend>Where should they work?</legend>${radios('scope', [['user', 'All my projects'], ['project', 'This project only']], 'two')}</fieldset>
    </form><div class="result"><h2 id="r-title"></h2><p class="note" id="r-note"></p><div class="command" id="r-command"></div><h3>Then ask your agent</h3><blockquote id="r-ask"></blockquote></div></div></div>`;
  if (skill) $('what').value = 's:' + skill.id;
  const form = document.querySelector('.builder form');
  function update() {
    for (const name of ['tool', 'agent', 'scope']) last[name] = form.querySelector(`[name=${name}]:checked`).value;
    const what = $('what').value, id = what.slice(2), one = what[0] === 's', every = what === 'all', a = agents.find(x => x[0] === last.agent), project = last.scope === 'project';
    const chosenSkills = every ? skills.map(s => s.id) : one ? [id] : bundles.find(b => b.id === id).skills;
    let text, note;
    if (last.tool === 'npx') {
      text = `npx skills add ${repo} --agent ${a[2]} --skill ${every ? '"*"' : chosenSkills.join(' ')}${project ? '' : ' --global'}`;
      note = `Run it in your terminal${project ? ', inside your project folder' : ''}.`;
    } else if (last.tool === 'pip') {
      text = `pip install materials-simulation-skills\nmss install --agent ${a[0]}${project ? ' --scope project' : ''} ${every ? '--all' : (one ? '--skill ' : '--bundle ') + id}`;
      note = `Needs Python 3.10 or newer. ${project ? 'Run it inside your project folder.' : 'You also get mss run, to use any script by hand.'}`;
    } else {
      const b = every ? 'full' : one ? byId.get(id).cat : id;
      text = `/plugin marketplace add ${repo}\n/plugin install ${b}`;
      note = one && bundles.find(x => x.id === b)?.skills.length > 1 ? `Type this inside Claude Code. Plugins come as bundles, so this adds every ${label(b).toLowerCase()} skill.` : every ? 'Type this inside Claude Code. It adds every skill except the evaluation tool.' : 'Type this inside Claude Code.';
    }
    $('f-agent').hidden = $('f-scope').hidden = last.tool === 'plugin';
    $('r-title').textContent = `${$('what').selectedOptions[0].textContent.replace(/ \(\d.*/, '')} for ${last.tool === 'plugin' ? 'Claude Code' : a[1]}`;
    $('r-note').textContent = note; $('r-command').innerHTML = command(text);
    $('r-ask').textContent = (chosenSkills.map(i => byId.get(i)).find(s => s?.examples.length) || skills[0]).examples[0].ask;
  }
  form.onchange = update; form.onsubmit = e => e.preventDefault();
  update();
  return 'Install skills';
}

/* Pages. Each has its own address, so links, back and forward all work. */
const site = document.title, reduced = matchMedia('(prefers-reduced-motion: reduce)');
let homeScroll = 0, clicked = null, open = null;
history.scrollRestoration = 'manual';
const plateFor = id => document.querySelector(`#results [data-id="${CSS.escape(id)}"]:not([hidden]) .picture`);
function read() {
  const id = decodeURIComponent(location.hash.slice(1)).replace('/', '-');
  if (id === 'install' || id.startsWith('install-')) return {page: 'install', skill: byId.get(id.slice(8))};
  if (id.startsWith('skill-')) return {page: 'skill', skill: byId.get(id.slice(6))};
  return {page: 'home', section: id};
}
function render(to) {
  const wasHome = open === null || open.page === 'home', from = clicked;
  clicked = null;
  if (wasHome && open) homeScroll = render.leaving ?? scrollY;
  setMenu(false);
  $('home').hidden = to.page !== 'home'; $('page').hidden = to.page === 'home';
  document.querySelector('.close').hidden = to.page === 'install';
  let title = '';
  if (to.page === 'install') title = installPage(to.skill);
  else if (to.page === 'skill') title = to.skill ? skillPage(to.skill) : missing();
  document.title = title ? `${title} | ${site}` : site;
  all('#navigation a').forEach(a => a.toggleAttribute('aria-current', a.hash === '#'+(to.section || (to.page === 'skill' ? 'library' : '')) && a.hash !== '#'));
  if (to.page !== 'home') { scrollTo(0, 0); if (open) $('page').querySelector('h1').focus({preventScroll: true}); }
  else {
    if (from?.dataset.category) { $('query').value = ''; chosen = from.dataset.category; filter(); }
    const target = to.section && $(to.section), back = !wasHome && (!from || 'return' in from.dataset);
    if (back) { scrollTo(0, homeScroll); if (open.skill) plateFor(open.skill.id)?.parentElement.focus({preventScroll: true}); }
    else if (target && !(open === null && to.section === 'top')) target.scrollIntoView();
    else if (open) scrollTo(0, 0);
  }
  open = to;
}
function missing() {
  $('page').innerHTML = '<div class="wrap installer"><h1 tabindex="-1">This skill is not in the library</h1><p class="sub">It may have been renamed. The library lists every skill there is.</p><a class="button primary" href="#library">Browse the library</a></div>';
  return 'Skill not found';
}
function route() {
  const to = read(), from = open, moving = !(from.page === 'home' && to.page === 'home');
  render.leaving = route.y ?? scrollY; route.y = null;
  if (!moving || !document.startViewTransition || reduced.matches) return render(to);
  const shared = from.page === 'home' ? to.skill && to.page === 'skill' && plateFor(to.skill.id) : from.page === 'skill' && to.page === 'home' && $('page').querySelector('.big');
  if (shared) shared.style.viewTransitionName = 'plate';
  let arrived;
  const change = document.startViewTransition(() => {
    render(to);
    if (shared) shared.style.viewTransitionName = '';
    arrived = shared && (to.page === 'skill' ? $('page').querySelector('.big') : from.skill && plateFor(from.skill.id));
    if (arrived) arrived.style.viewTransitionName = 'plate';
  });
  change.ready.catch(() => {});
  change.finished.finally(() => { if (arrived) arrived.style.viewTransitionName = ''; });
}
document.addEventListener('click', e => {
  const a = e.target.closest('a');
  if (!a) return;
  if (a.getAttribute('href').startsWith('#')) { clicked = a; route.y = scrollY; if (a.hash === location.hash) { clicked = null; if (a.dataset.category) { chosen = a.dataset.category; filter(); } } }
  else if (window !== top) { a.target = '_blank'; a.rel = 'noopener'; }
}, true);
addEventListener('hashchange', route);

/* Menu and shortcuts */
function setMenu(on) { $('navigation').classList.toggle('open', on); $('menu').setAttribute('aria-expanded', on); $('menu').innerHTML = icon(on ? 'close' : 'menu'); }
$('menu').onclick = e => { e.stopPropagation(); setMenu(!$('navigation').classList.contains('open')); };
document.addEventListener('click', e => { if (!e.target.closest('#bar') || e.target.closest('#navigation a')) setMenu(false); });
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && $('navigation').classList.contains('open')) { setMenu(false); $('menu').focus(); }
  if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey && !/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName) && !$('home').hidden) { e.preventDefault(); $('query').focus(); }
});
render(read());
