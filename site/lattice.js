// Crystal structures you can turn and heat. Atoms move only while the thermal
// motion slider is above zero, and the curve below counts the real distances
// between the atoms on screen.
(() => {
  const canvas = document.querySelector('#crystal'), ctx = canvas.getContext('2d');
  const pairs = document.querySelector('#pairs'), plot = pairs.getContext('2d');
  const slider = document.querySelector('#heat'), picker = document.querySelector('#structures');
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const size = 192;

  function material(dark, mid) {
    const sprite = document.createElement('canvas');
    sprite.width = sprite.height = size;
    const paint = sprite.getContext('2d'), pixels = paint.createImageData(size, size);
    for (let i = 0; i < size * size; i++) {
      const x = ((i % size) + .5) * 2 / size - 1, y = (Math.floor(i / size) + .5) * 2 / size - 1, r = Math.hypot(x, y);
      if (r >= 1) continue;
      const z = Math.sqrt(1 - r * r);
      const light = Math.max(0, -.44*x - .76*y + .47*z), bounce = Math.max(0, .68*x + .72*y - .06*z), gloss = Math.max(0, -.36*x - .54*y + .76*z);
      const shine = .83*gloss**65 + .29*gloss**10 + .33*bounce**10 + .29*(1-z)**3;
      for (let c = 0; c < 3; c++) {
        const color = dark[c] + (mid[c]-dark[c]) * (light**.75 + .12*z);
        pixels.data[i*4+c] = color + (255-color)*shine;
      }
      pixels.data[i*4+3] = (1-r)*size*128;
    }
    paint.putImageData(pixels, 0, 0);
    return sprite;
  }
  const materials = [material([2,16,84], [20,94,255]), material([54,69,98], [217,228,246]), material([1,6,28], [46,66,120])];

  // name, cells per side, [x, y, z, species] in one cell, radius per species, bonds between
  const half = .5, q = .25, face = [[0,0,0],[half,half,0],[half,0,half],[0,half,half]];
  const structures = {
    'Rock salt': {n: 1.5, basis: [...face.map(p => [...p,0]), ...face.map(p => [(p[0]+half)%1,p[1],p[2],1])], radius: [.27,.2]},
    'BCC': {n: 2, basis: [[0,0,0,1],[half,half,half,0]], radius: [.24,.2]},
    'FCC': {n: 2, basis: face.map((p,i) => [...p, i ? 0 : 1]), radius: [.24,.21]},
    'Diamond': {n: 2, basis: [...face.map(p => [...p,0]), ...face.map(p => p.map(v => v+q)).map(p => [...p,0])], radius: [.25]},
    'Perovskite': {n: 2, basis: [[0,0,0,1],[half,half,half,2],[half,half,0,0],[half,0,half,0],[0,half,half,0]], radius: [.22,.44,.3], bond: s => s === 2}
  };
  const noise = i => { const v = Math.sin(i*127.1 + 311.7) * 43758.5453; return v - Math.floor(v); };
  let atoms = [], bonds = [], scale = 1, near = 1, radius = [], cold = 1;

  function build(name) {
    const s = structures[name], sites = new Map();
    for (let i = 0; i <= s.n; i++) for (let j = 0; j <= s.n; j++) for (let k = 0; k <= s.n; k++) {
      for (const [x,y,z,type] of s.basis) {
        const p = [i+x, j+y, k+z];
        if (p.every(v => v <= s.n + 1e-9)) sites.set(p.map(v => v.toFixed(3)).join(), {p: p.map(v => v - s.n/2), type});
      }
    }
    atoms = [...sites.values()];
    const gap = (a,b) => Math.hypot(...a.p.map((v,i) => v-b.p[i]));
    near = Infinity;
    for (const a of atoms) for (const b of atoms) if (a !== b) near = Math.min(near, gap(a,b));
    const linked = (a,b) => Math.abs(gap(a,b)-(s.bond ? .5 : near)) < 1e-6 && (!s.bond || s.bond(a.type) || s.bond(b.type));
    const count = () => { bonds = []; atoms.forEach((a,i) => atoms.slice(0,i).forEach(b => { if (linked(a,b)) bonds.push({a,b}); })); };
    count();
    if (name === 'Diamond') { atoms = atoms.filter(a => bonds.filter(b => b.a === a || b.b === a).length > 1); count(); }
    const reach = Math.max(...atoms.map(a => Math.hypot(...a.p)));
    scale = 222 / reach;
    radius = s.radius.map(r => r * near * scale);
    atoms.forEach((a,i) => {
      a.phase = [0,1,2,3,4,5].map(k => noise(i*7+k)*6.283);
      a.speed = [0,1,2,3,4,5].map(k => 5 + 4*noise(i*11+k+.5));
      a.stray = [0,1,2].map(k => noise(i*13+k+.2)*2-1);
    });
    cold = 0;
    cold = Math.max(...histogram(0));
  }

  let yaw = .55, tilt = .39, heat = 0, clock = 0;
  const start = [yaw, tilt];
  function move() {
    for (const a of atoms) a.now = a.p.map((v,k) => v + near*heat*(.11*(Math.sin(clock*a.speed[k]+a.phase[k]) + Math.sin(clock*a.speed[k+3]*.7+a.phase[k+3])) + .5*heat*heat*a.stray[k]));
  }
  function project([x,y,z]) {
    const d = x*Math.sin(yaw) + z*Math.cos(yaw);
    return {u: scale*(x*Math.cos(yaw) - z*Math.sin(yaw)), v: scale*(d*Math.sin(tilt) + y*Math.cos(tilt)), depth: (d*Math.cos(tilt) - y*Math.sin(tilt))*scale/79};
  }

  function drawBond({a,b,fade}) {
    const dx = b.u-a.u, dy = b.v-a.v, len = Math.hypot(dx,dy), ia = radius[a.type]*.94, ib = radius[b.type]*.94;
    if (len < ia+ib || fade <= 0) return;
    ctx.save();
    ctx.globalAlpha = fade;
    ctx.translate(a.u,a.v);
    ctx.rotate(Math.atan2(dy,dx));
    const shade = ctx.createLinearGradient(0,-2.2,0,2.2);
    [[0,'#526895'],[.32,'#e1ecff'],[.63,'#91a8cf'],[1,'#344d7a']].forEach(s => shade.addColorStop(...s));
    ctx.fillStyle = shade;
    ctx.fillRect(ia,-2.2,len-ia-ib,4.4);
    ctx.restore();
  }

  function draw() {
    ctx.setTransform(canvas.width/560,0,0,canvas.height/480,canvas.width/2,canvas.height/2);
    ctx.clearRect(-280,-240,560,480);
    move();
    for (const a of atoms) Object.assign(a, project(a.now));
    for (const b of bonds) {
      const stretch = Math.hypot(...b.a.now.map((v,i) => v-b.b.now[i])) / Math.hypot(...b.a.p.map((v,i) => v-b.b.p[i]));
      b.depth = (b.a.depth+b.b.depth)/2;
      b.fade = Math.min(1, Math.max(0, (1.5-stretch)*4)) * (1-Math.max(0,-b.depth*.17));
    }
    for (const part of [...atoms,...bonds].sort((a,b) => a.depth-b.depth)) {
      if (part.a) { drawBond(part); continue; }
      const {u,v,type} = part, r = radius[type], haze = Math.max(0,-part.depth*.17);
      ctx.drawImage(materials[type],u-r,v-r,2*r,2*r);
      if (haze) {
        ctx.fillStyle = `rgba(236,243,255,${Math.min(.75,haze)})`;
        ctx.beginPath(); ctx.arc(u,v,r,0,Math.PI*2); ctx.fill();
      }
    }
  }

  const bins = 150, from = .5, to = 3.1;
  function histogram(still) {
    const counts = new Float32Array(bins);
    for (let i = 0; i < atoms.length; i++) for (let j = 0; j < i; j++) {
      const a = still === 0 ? atoms[i].p : atoms[i].now, b = still === 0 ? atoms[j].p : atoms[j].now;
      const at = ((Math.hypot(a[0]-b[0],a[1]-b[1],a[2]-b[2])/near)-from)/(to-from)*bins;
      const k = Math.floor(at);
      for (let m = -3; m <= 3; m++) if (k+m >= 0 && k+m < bins) counts[k+m] += Math.exp(-((k+m+.5-at)**2)/1.6);
    }
    return counts;
  }
  function drawPairs() {
    const w = pairs.clientWidth, h = pairs.clientHeight, base = h-20;
    plot.setTransform(pairs.width/w,0,0,pairs.height/h,0,0);
    plot.clearRect(0,0,w,h);
    const counts = histogram(), x = i => i/(bins-1)*w, y = c => base - Math.min(1,(c/cold)**.5)*(base-6);
    plot.beginPath(); plot.moveTo(0,base);
    counts.forEach((c,i) => plot.lineTo(x(i),y(c)));
    plot.lineTo(w,base); plot.closePath();
    const fill = plot.createLinearGradient(0,0,0,base);
    fill.addColorStop(0,'#164fea55'); fill.addColorStop(1,'#164fea0a');
    plot.fillStyle = fill; plot.fill();
    plot.beginPath(); counts.forEach((c,i) => plot[i ? 'lineTo' : 'moveTo'](x(i),y(c)));
    plot.strokeStyle = '#164fea'; plot.lineWidth = 1.8; plot.lineJoin = 'round'; plot.stroke();
    plot.strokeStyle = '#b9c6de'; plot.lineWidth = 1; plot.beginPath(); plot.moveTo(0,base+.5); plot.lineTo(w,base+.5);
    plot.fillStyle = '#50607a'; plot.font = '500 12px Inter, sans-serif'; plot.textAlign = 'center';
    for (const r of [1,2,3]) {
      const at = (r-from)/(to-from)*w;
      plot.moveTo(at+.5,base); plot.lineTo(at+.5,base+5); plot.fillText(r+(r === 1 ? ' bond' : ' bonds'),Math.min(at,w-24),h-3);
    }
    plot.stroke();
  }
  const paint = () => { draw(); drawPairs(); };

  let seen = true, last = 0, cooling = 0, frame = 0;
  function tick(now) {
    frame = 0;
    const step = Math.min(.05,(now-last)/1000 || .016);
    last = now; clock += step;
    if (cooling > 0) {
      cooling = Math.max(0,cooling-step/2.4);
      heat = cooling**2.2;
      slider.value = Math.round(heat*100);
    }
    paint();
    if (heat > .002 || cooling) run();
  }
  function run() { if (!frame && seen) { last = performance.now(); frame = requestAnimationFrame(tick); } }
  function show(name) {
    build(name);
    for (const b of picker.children) b.setAttribute('aria-pressed', b.textContent === name);
    canvas.setAttribute('aria-label', `${name} crystal structure. Drag or use the arrow keys to turn it. Press Home to reset.`);
    if (calm.matches) { heat = cooling = 0; slider.value = 0; paint(); }
    else { cooling = 1; heat = 1; paint(); run(); }
  }
  picker.innerHTML = Object.keys(structures).map(n => `<button type="button">${n}</button>`).join('');
  picker.onclick = e => { if (e.target.tagName === 'BUTTON') show(e.target.textContent); };
  slider.oninput = () => { cooling = 0; heat = slider.value/100; paint(); run(); };

  const fit = el => { const d = Math.min(2.5,devicePixelRatio); el.width = Math.round(el.clientWidth*d); el.height = Math.round(el.clientHeight*d); };
  new ResizeObserver(() => { if (!canvas.clientWidth) return; fit(canvas); fit(pairs); if (atoms.length) paint(); }).observe(canvas);
  new IntersectionObserver(([e]) => { seen = e.isIntersecting; if (seen && (heat > .002 || cooling)) run(); }).observe(canvas);

  let drag;
  canvas.onpointerdown = e => { if (e.isPrimary && !e.button) { canvas.setPointerCapture(e.pointerId); drag = {x: e.clientX, y: e.clientY, yaw, tilt}; } };
  canvas.onpointermove = e => { if (drag && e.isPrimary) { yaw = drag.yaw-(e.clientX-drag.x)*.01; tilt = drag.tilt+(e.clientY-drag.y)*.01; if (!frame) draw(); } };
  canvas.onlostpointercapture = () => { drag = null; };
  canvas.onkeydown = e => {
    if (e.key === 'Home') [yaw,tilt] = start;
    else if (e.key === 'ArrowUp') tilt -= .12; else if (e.key === 'ArrowDown') tilt += .12;
    else if (e.key === 'ArrowLeft') yaw += .12; else if (e.key === 'ArrowRight') yaw -= .12;
    else return;
    e.preventDefault(); if (!frame) draw();
  };
  show('Rock salt');
})();
