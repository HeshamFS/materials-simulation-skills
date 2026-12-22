// The live check. verdict() repeats the arithmetic of cfl_checker.py for a pure
// advection case, and solve() runs that case with the first-order upwind scheme.
const Check = {
  verdict({dx, dt, v}) {
    const cfl = v*dt/dx;
    return {cfl, stable: cfl <= 1 + 1e-12, recommended: dt/cfl};
  },
  solve({dx, dt, v}, travel = .45) {
    const n = Math.round(1/dx), c = v*dt/dx, steps = Math.max(1, Math.round(travel/(v*dt)));
    let u = Float64Array.from({length: n}, (_, i) => { const x = (i+.5)*dx; return x > .1 && x < .3 ? 1 : 0; });
    const history = [u];
    for (let s = 0; s < steps; s++) {
      const next = new Float64Array(n);
      for (let i = 0; i < n; i++) next[i] = u[i] - c*(u[i] - u[(i+n-1)%n]);
      history.push(u = next);
    }
    return {history, steps, moved: steps*v*dt, peak: history.at(-1).reduce((m, x) => Math.max(m, Math.abs(x)), 0)};
  }
};
if (typeof module !== 'undefined') module.exports = Check;
else (() => {
  const $ = id => document.getElementById(id), svg = $('wave'), calm = matchMedia('(prefers-reduced-motion: reduce)');
  const W = 720, H = 380, L = 44, R = 12, T = 16, B = 40, lo = -1.4, hi = 2.4;
  const X = x => L + x*(W-L-R), Y = y => T + (hi-Math.min(9, Math.max(-9, y)))/(hi-lo)*(H-T-B);
  const num = x => String(+x.toPrecision(3)), code = x => String(+x.toPrecision(6));
  let state, run, frame;
  svg.innerHTML = `<defs><clipPath id="inside"><rect x="${L}" y="${T}" width="${W-L-R}" height="${H-T-B}"/></clipPath></defs>
    <g class="axis">${[-1,0,1,2].map(y => `<path d="M${L} ${Y(y)}H${W-R}"/><text x="${L-10}" y="${Y(y)+4}" text-anchor="end">${y}</text>`).join('')}
    ${[0,.25,.5,.75,1].map(x => `<text x="${X(x)}" y="${H-14}" text-anchor="${x ? x === 1 ? 'end' : 'middle' : 'start'}">${x}${x === 1 ? ' m' : ''}</text>`).join('')}</g>
    <g clip-path="url(#inside)"><path id="exact"/><path id="computed"/></g>`;
  function draw(step) {
    const {dx, dt, v} = state, u = run.history[step], a = .1+step*v*dt, b = .3+step*v*dt;
    $('exact').setAttribute('d', `M${X(0)} ${Y(0)}H${X(a)}V${Y(1)}H${X(b)}V${Y(0)}H${X(1)}`);
    let d = '';
    u.forEach((y, i) => { d += (i ? 'L' : 'M') + X((i+.5)*dx).toFixed(1) + ' ' + Y(y).toFixed(1); });
    $('computed').setAttribute('d', d);
  }
  function play() {
    cancelAnimationFrame(frame);
    if (calm.matches) return draw(run.steps);
    const begin = performance.now();
    const next = now => { const t = Math.min(1, (now-begin)/1500); draw(Math.round(t*run.steps)); if (t < 1) frame = requestAnimationFrame(next); };
    frame = requestAnimationFrame(next);
  }
  function update() {
    cancelAnimationFrame(frame);
    state = {dx: +document.querySelector('[name=cell]:checked').value/1000, dt: +$('step').value/1000, v: +$('speed').value};
    const {dx, dt, v} = state, r = Check.verdict(state), limit = String(Math.floor(r.recommended*1e5+1e-6)/100);
    run = Check.solve(state);
    $('step-out').textContent = `${num(dt*1000)} ms`; $('speed-out').textContent = `${num(v)} m/s`;
    $('ask').innerHTML = `My grid spacing is ${num(dx*1000)} mm, the flow moves at <span class="nb">${num(v)} m/s</span> and my time step is ${num(dt*1000)} ms. Is that stable?`;
    $('ran').innerHTML = `mss run numerical-stability cfl_checker -- --dx ${code(dx)} --dt ${code(dt)} --velocity ${code(v)} --json`.split(' ').map(w => `<span class=\"nb\">${w}</span>`).join(' ');
    $('verdict').innerHTML = `<strong>${r.stable ? 'Yes, it is stable.' : 'No, it will blow up.'}</strong> The Courant number is ${num(r.cfl)}${r.stable ? ', within the limit of 1' : `, above the limit of 1. Use a time step of ${limit} ms or less`}.`;
    $('live').classList.toggle('bad', !r.stable);
    $('peak').textContent = run.peak >= 1000 ? run.peak.toExponential(1).replace('e+', 'e') : run.peak.toFixed(2);
    $('steps').textContent = run.steps;
    draw(run.steps);
  }
  for (const el of $('live').querySelectorAll('input')) { el.addEventListener('input', update); el.addEventListener('change', play); }
  $('replay').onclick = play;
  update();
})();
