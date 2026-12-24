'use strict';
const $ = (id) => document.getElementById(id),
  post = (u, b, h) => fetch(u, { method: 'POST', body: b, headers: h || {} }),
  // a dropped connection must fail soon, not leave the page waiting
  get = (u, ms = 6000) => {
    const c = new AbortController(),
      t = setTimeout(() => c.abort(), ms);
    return fetch(u, { signal: c.signal }).finally(() => clearTimeout(t));
  };
const SWATCH = {
  vortex: '#f33,#fc3,#3d6,#3bf,#b4f',
  fireworks: '#b3f,#fd6,#4f6',
  slicer: '#012,#0ff,#012',
  comets: '#111,#f5c,#5cf',
  planets: '#126,#fb3,#126',
  cube: '#e22,#2c4,#24f',
  balls: '#f44,#fd3,#4df',
  snake: '#032,#ef3,#e22',
  helix: '#f3a,#fd8,#3af',
  pulse: '#0a3,#111,#0cf',
  lighthouse: '#003,#ffd9a0,#003',
  classic: '#0a4,#e33,#0a4,#fc4',
  candy: '#d11 0 25%,#fff 25% 50%,#d11 50% 75%,#fff 75%',
  snowfall: '#024,#def,#024',
  twinkle: '#420,#fc6,#420',
  gift: '#c13,#fc4,#c13',
  fairy: '#3cf,#f6d,#ffd',
  fire: '#ff3,#f80,#c00',
  aurora: '#0c7,#2bd,#54f',
  ocean: '#013,#0ae,#cff',
  lava: '#40a,#f60,#40a',
  storm: '#013,#8af,#fff,#013',
  letters: '#f33,#fd3,#3d6,#3bf',
  marquee: '#f43,#fff,#f43',
  heart: '#200,#f04,#200',
  portugal: '#063 0 40%,#fd0 40% 48%,#d00 48%',
  mirror: '#a75,#d32,#24b',
  shadow: '#f3a,#fd3,#3cf',
  dancer: '#3cf,#3e5,#f3a',
  magic: '#0cf,#112,#f73',
  dance: '#f3a,#fd3,#3cf',
  stars: '#024,#fc3,#024',
  conductor: '#0f8,#fff,#012',
  burning: '#fe6,#f70,#900',
  echo: '#40f,#0cf,#f33',
  triplets: '#f33 0 30%,#111 30% 35%,#3d6 35% 65%,#111 65% 70%,#39f 70%',
  party: '#f0f,#0ff,#fff',
  equalizer: '#0d6,#fd0,#f22',
  waves: '#207,#f4c,#207',
  disco: '#f33 0 25%,#3d6 25% 50%,#39f 50% 75%,#f3f 75%',
  river: '#e12,#1c3,#15f',
  bassfire: '#fd2,#f60,#700',
  beatworks: '#c3f,#4ff,#fd6',
  sweep: '#f33 0 48%,#fff 48% 52%,#39f 52%',
  door: '#012,#fc3,#012,#4af,#012',
  whirlpool: '#013,#0cf,#fff,#26f,#013',
  tornado: '#024,#4cf,#a8f',
  galaxy: '#206,#f7c,#fd8,#60c',
  atom: '#0cf,#f63,#c4f',
  donut: '#f36,#fc3,#3d6,#39f',
  meteors: '#013,#cdf,#013',
  ripples: '#024,#f93,#39f,#024',
  spread: '#e52 0 45%,#fff 45% 55%,#2cf 55%',
  plasma: '#f3a,#fd3,#3e7,#39f,#c4f',
  pacman: '#fd0 0 22%,#113 22% 40%,#f00 40% 55%,#f7b 55% 70%,#0cf 70% 85%,#f80 85%',
  sleigh: '#024,#fa3,#e11',
  train: '#0a4 0 30%,#e11 30% 45%,#fc3 45% 60%,#39f 60% 75%,#0a4 75%',
  solid: '#555,#ddd',
};
let hide = new Set(),
  map,
  st = {},
  colors = new Uint8Array(0),
  group,
  yaw = 0,
  pitch = 0.17,
  spin = false,
  peak = 60,
  off = 0,
  facing = 'environment',
  stream = null,
  mode = null,
  mic = null,
  bad = 0,
  dragging = false,
  wasScanning = false;
// ---- talking to the Mac
async function set(d) {
  Object.assign(st, d);
  paint();
  try {
    const r = await post('set', JSON.stringify(d));
    if (r.ok) {
      st = await r.json();
      paint();
    }
  } catch (e) {}
}
async function poll() {
  for (;;) {
    try {
      const r = await get('status');
      if (!r.ok) throw 0;
      const s = await r.json();
      bad = 0;
      if (!busyInput()) st = s;
      fresh();
      paint();
    } catch (e) {
      bad++;
      paint();
    }
    await wait(bad ? 1500 : 700);
  }
}
async function pull() {
  // far from home an answer is slow, so ask again before the last one is back
  const most = 4;
  let flying = 0,
    sent = 0,
    shown = 0,
    trip = 0,
    failed = false;
  const ask = async (n, t = performance.now()) => {
    flying++;
    try {
      const r = await get('colors');
      if (!r.ok) throw 0;
      const c = new Uint8Array(await r.arrayBuffer());
      trip += (performance.now() - t - trip) * 0.2;
      failed = false;
      if (n > shown) {
        shown = n;
        colors = c;
      }
    } catch (e) {
      failed = true;
    }
    flying--;
  };
  for (;;) {
    if (flying < (document.hidden || failed ? 1 : most)) ask(++sent);
    await wait(failed ? 800 : document.hidden ? 700 : Math.max(45, Math.min(250, trip / most)));
  }
}
const wait = (ms) => new Promise((r) => setTimeout(r, ms)),
  busyInput = () => dragging || document.activeElement === $('text');
// ---- controls
function paint() {
  if (!map) return;
  $('stats').textContent = typeof st.ma === 'number' ? 'Stats, ' + amps(st.ma) : 'Stats';
  const p = map.programs.find((q) => q.id === st.program) || { name: 'Our tree', needs: [] };
  $('now').textContent = st.on === false ? 'Lights off' : p.name;
  const s = $('state');
  s.className = bad > 1 || !st.online ? 'bad' : '';
  s.textContent =
    bad > 1
      ? 'Lost the tree computer. Check this device is on the home Wi-Fi.'
      : !st.online
        ? 'The lights are not answering. Check that the light box has power.'
        : st.routine_on
          ? `Routine, ${(st.step || 0) + 1} of ${st.routine.length}`
          : st.auto
            ? p.needs.includes('mic')
              ? 'Shuffling the music programs'
              : p.needs.includes('camera')
                ? 'Shuffling the camera programs'
                : 'Shuffling the light shows'
            : p.about || '';
  for (const b of $('list').children) {
    const on = b.dataset.id === st.program;
    if (b.getAttribute('aria-pressed') !== String(on)) b.setAttribute('aria-pressed', on);
  }
  for (const b of $('tabs').children) b.setAttribute('aria-selected', b.textContent === group);
  $('textrow').hidden = !p.needs.includes('text');
  $('colorrow').hidden = !p.needs.includes('color');
  $('power').textContent = st.on === false ? 'Lights off' : 'Lights on';
  $('power').setAttribute('aria-pressed', st.on !== false);
  $('auto').setAttribute('aria-pressed', !!st.auto);
  homebar(p);
  $('plan').setAttribute('aria-pressed', !!st.routine_on);
  $('planplay').setAttribute('aria-pressed', !!st.routine_on);
  $('planplay').textContent = st.routine_on ? 'Stop' : 'Play';
  [...$('steps').children].forEach((li, i) => li.classList.toggle('now', !!st.routine_on && i === st.step));
  $('front').hidden = Math.abs(turn(yaw - (st.front || 0))) < 0.12;
  if (!busyInput()) {
    $('bri').value = st.bri;
    $('speed').value = st.speed;
    $('color').value = st.color;
    $('text').value = st.text;
  }
  $('mirror').setAttribute('aria-pressed', !!st.mirror);
  $('link').textContent = !st.online
    ? 'The light box is not answering right now.'
    : st.link === 'wifi'
      ? 'The light box is on Wi-Fi.'
      : 'The light box is on the network cable. Give it your Wi-Fi and it can work without the cable.';
  const cam = p.needs.includes('camera') && mode !== 'play',
    ear = p.needs.includes('mic') && !mic,
    ask = st.on !== false && !st.scanning && $('scanbox').hidden && ((cam && !st.person) || (ear && !st.hearing));
  $('need').hidden = !ask;
  if (ask)
    $('needtext').textContent =
      cam && ear
        ? 'This one needs a camera and a microphone.'
        : cam
          ? 'This one needs a camera pointed at a person.'
          : 'This one listens to your music.';
  if (p.needs.includes('mic') && mic && !st.auto && !bad && st.online)
    s.textContent = st.hearing ? 'I can hear the music' : 'Listening. Play some music near the tablet.';
  if (st.scanning || wasScanning) $('note').textContent = st.note;
  wasScanning = !!st.scanning;
  $('scanstart').hidden = !!st.scanning;
  $('scandone').hidden = !st.scanning;
  $('scanclose').hidden = !!st.scanning;
}
function cards() {
  $('list').replaceChildren(
    ...map.programs
      .filter((p) => p.group === group)
      .map((p) => {
        const b = document.createElement('button'),
          i = document.createElement('i'),
          n = document.createElement('b'),
          a = document.createElement('span');
        b.type = 'button';
        b.dataset.id = p.id;
        i.style.background = `linear-gradient(90deg,${SWATCH[p.id] || '#666,#999'})`;
        n.textContent = p.name;
        a.textContent = p.about;
        b.append(i, n, a);
        if (st.home && st.home.play === 'one' && st.home.program === p.id)
          b.append(Object.assign(document.createElement('em'), { textContent: 'Default' }));
        b.onclick = () => choose(p);
        return b;
      }),
  );
  $('list').scrollTop = 0;
  paint();
}
function choose(p) {
  set({ program: p.id, auto: false, routine_on: false, on: true });
  gear(p);
}
async function gear(p) {
  const ear = p.needs.includes('mic'),
    eye = p.needs.includes('camera');
  if (ear && !mic) hear();
  else if (!ear) hush();
  if (eye) {
    if (mode !== 'play') await camera('play');
  } else if (mode === 'play') stopCamera();
}
$('start').onclick = () => gear(map.programs.find((p) => p.id === st.program));
$('mirror').onclick = () => set({ mirror: !st.mirror });
$('more').onclick = () => {
  $('homeafter').replaceChildren(
    pick(
      [
        [0, 'Never'],
        [10, '10 minutes'],
        [30, '30 minutes'],
        [60, '1 hour'],
        [180, '3 hours'],
      ],
      st.home_after || 0,
      'Go back to the default after',
      (v) => set({ home_after: +v }),
    ),
  );
  $('setup').hidden = false;
};
$('setupclose').onclick = () => {
  $('setup').hidden = true;
};
$('wifi').onsubmit = async (e) => {
  e.preventDefault();
  const say = (t) => {
    $('wifinote').textContent = t;
  };
  if ($('psk').value && $('psk').value.length < 8) return say('Wi-Fi passwords have 8 or more characters.');
  say('Saving...');
  try {
    const r = await post('wifi', JSON.stringify({ ssid: $('ssid').value, password: $('psk').value }));
    say(
      r.ok
        ? 'Saved. Now unplug the network cable from the light box and wait one minute.'
        : 'The light box did not accept it. Check it is on and connected by cable.',
    );
    if (r.ok) $('psk').value = '';
  } catch (x) {
    say('Could not reach the computer.');
  }
};
for (const k of ['bri', 'speed']) {
  let t;
  $(k).oninput = (e) => {
    dragging = true;
    clearTimeout(t);
    t = setTimeout(() => {
      set({ [k]: +e.target.value });
      dragging = false;
    }, 60);
  };
}
$('color').oninput = (e) => set({ color: e.target.value });
let tt;
$('text').oninput = (e) => {
  clearTimeout(tt);
  tt = setTimeout(() => set({ text: e.target.value }), 350);
};
$('text').onkeydown = (e) => {
  if (e.key === 'Enter') e.target.blur();
};
$('power').onclick = () => set({ on: st.on === false });
$('auto').onclick = () => {
  const here = map.programs.filter((p) => p.group === group),
    now = map.programs.find((p) => p.id === st.program),
    kind = (p) => (p.needs.includes('camera') ? 2 : p.needs.includes('mic') ? 1 : 0),
    d = { auto: !st.auto, on: true };
  if (d.auto && now && kind(now) !== kind(here[0])) {
    d.program = here[0].id;
    gear(here[0]);
  }
  set(d);
};
// ---- the default look
const homeName = (h) =>
  h.play === 'routine'
    ? 'The routine'
    : h.play === 'shuffle'
      ? 'Shuffle'
      : (map.programs.find((p) => p.id === h.program) || {}).name;
let undo = null,
  undoTimer,
  lastHome = '';
function homebar(p) {
  if (!st.home) return;
  const live = p.needs.includes('camera') || p.needs.includes('mic');
  $('homename').textContent = homeName(st.home);
  $('gohome').setAttribute('aria-pressed', !!st.at_home && st.on !== false);
  $('sethome').disabled = !!st.at_home || live || st.on === false;
  $('sethome').textContent = st.at_home
    ? 'This is the default'
    : live
      ? 'Needs a tablet, so it cannot be the default'
      : 'Make this the default';
  const key = JSON.stringify(st.home);
  if (key !== lastHome) {
    lastHome = key;
    const top = $('list').scrollTop;
    cards();
    $('list').scrollTop = top;
  }
}
function said(text, before) {
  undo = before;
  $('homenote').firstChild.textContent = text;
  $('undohome').hidden = !before;
  $('homenote').hidden = false;
  clearTimeout(undoTimer);
  undoTimer = setTimeout(() => ($('homenote').hidden = true), 9000);
}
$('gohome').onclick = () => {
  stopCamera();
  hush();
  set({ go_home: true, on: true });
};
$('sethome').onclick = async () => {
  const before = st.home,
    kind = (p) => p && (p.needs.includes('camera') || p.needs.includes('mic')),
    now = map.programs.find((p) => p.id === st.program);
  if (kind(now)) return;
  const home = {
    play: st.routine_on ? 'routine' : st.auto ? 'shuffle' : 'one',
    program: st.program,
    color: st.color,
    text: st.text,
    speed: st.speed,
    bri: st.bri,
  };
  await set({ home });
  if (JSON.stringify(st.home) === JSON.stringify(home))
    said(homeName(home) + ' is now the default, with this speed and brightness.', before);
  else said('That was not saved. Try again.', null);
};
$('undohome').onclick = async () => {
  if (undo) await set({ home: undo });
  said('Back to ' + homeName(st.home) + '.', null);
};
// ---- numbers from the light box
const amps = (ma) => (ma / 1000).toFixed(1) + ' A',
  ago = (s) => {
    const d = Math.floor(s / 86400),
      h = Math.floor(s / 3600) % 24,
      m = Math.floor(s / 60) % 60;
    return d ? `${d} d ${h} h` : h ? `${h} h ${m} min` : m ? `${m} min` : `${Math.floor(s)} s`;
  };
function drawStats(s) {
  const some = (v, f) => (v === null || v === undefined ? 'Not reported' : f(v)),
    tile = (value, name) => el('div', {}, el('b', { textContent: value }), el('small', { textContent: name }));
  $('statnote').textContent = !s.known
    ? 'The light box has not answered yet.'
    : s.online
      ? 'Live, updated every 3 seconds.'
      : `Not answering. These numbers are ${ago(s.age)} old.`;
  for (const k of ['big', 'facts']) $(k).hidden = !s.known;
  $('chart').parentElement.hidden = !s.known;
  if (!s.known) return;
  $('big').replaceChildren(
    tile(amps(s.ma), 'Current'),
    tile(Math.round((s.ma / 1000) * s.volts) + ' W', `Power at ${s.volts} V`),
    tile(s.limit ? Math.round((100 * s.ma) / s.limit) + '%' : 'None', s.limit ? `Of the ${amps(s.limit)} limit` : 'Limit'),
  );
  $('chartname').textContent = `Last 30 minutes: average ${amps(s.mean)}, highest ${amps(s.peak)}`;
  $('facts').replaceChildren(
    ...[
      ['Temperature', s.temperature === null ? 'No sensor in this light box' : s.temperature + ' °C'],
      ['Pictures per second', some(s.fps, (v) => `${v} shown, ${s.sent} sent`)],
      ['Connection', s.link === 'cable' ? 'Network cable' : s.link === 'wifi' ? 'Wi-Fi' : 'None'],
      ...(s.link === 'cable' ? [] : [['Wi-Fi signal', some(s.signal, (v) => `${v}% (${s.rssi} dBm, channel ${s.channel})`)]]),
      ['Questions answered', s.answers + '%'],
      ['Running for', ago(s.uptime)],
      ['Free memory', some(s.memory, (v) => Math.round(v / 1024) + ' KB')],
      ['Storage', some(s.disk[0], (v) => `${v} of ${s.disk[1]} KB used`)],
      ['Processor', `${s.chip}, ${s.clock} MHz`],
      ['Lights', s.lights === s.expected ? s.lights : `${s.lights} in the light box, ${s.expected} in this program`],
      ['Model', s.product],
      ['Software', 'WLED ' + s.version],
      ['Address', s.address],
    ].map(([k, v]) => el('div', {}, el('dt', { textContent: k }), el('dd', { textContent: v }))),
  );
  const c = $('chart'),
    k = devicePixelRatio || 1,
    w = c.clientWidth,
    h = c.clientHeight,
    g = c.getContext('2d'),
    top = Math.max(s.limit, s.peak, 1000) * 1.1,
    X = (t) => 34 + (w - 34) * (1 + t / s.span),
    Y = (ma) => h - 6 - ((h - 12) * ma) / top;
  c.width = w * k;
  c.height = h * k;
  g.scale(k, k);
  g.font = '12px system-ui';
  g.fillStyle = '#a9b8ad';
  g.textBaseline = 'middle';
  g.lineWidth = 1;
  const rule = (ma, color, dash) => {
    g.strokeStyle = color;
    g.setLineDash(dash);
    g.beginPath();
    g.moveTo(34, Y(ma));
    g.lineTo(w, Y(ma));
    g.stroke();
    g.fillText(amps(ma).replace('.0', ''), 0, Y(ma));
  };
  rule(0, '#2c3d34', []);
  if (s.limit) rule(s.limit, '#e2574c', [5, 4]);
  g.setLineDash([]);
  g.strokeStyle = '#f0b94a';
  g.lineWidth = 2;
  g.beginPath();
  s.history.forEach(([t, ma], i) => {
    const gap = !i || t - s.history[i - 1][0] > 20;
    g[gap ? 'moveTo' : 'lineTo'](X(t), Y(ma));
  });
  g.stroke();
}
let look = 0;
$('stats').onclick = async () => {
  const mine = ++look;
  $('statbox').hidden = false;
  $('statclose').focus({ preventScroll: true });
  while (mine === look && !$('statbox').hidden) {
    try {
      const r = await fetch('stats');
      if (!r.ok) throw 0;
      drawStats(await r.json());
    } catch (e) {
      $('statnote').textContent = 'The tree computer is not answering.';
    }
    await wait(3000);
  }
};
$('statclose').onclick = () => {
  $('statbox').hidden = true;
};
// ---- a new version on the tree computer: reload, but never in the middle of something
let version = null;
function fresh() {
  if (!st.version) return;
  version = version || st.version;
  const busy = stream || mic || drag || busyInput() || ['planner', 'setup', 'scanbox', 'statbox'].some((k) => !$(k).hidden);
  if (version !== st.version && !busy) location.reload();
}
// ---- routine and hours
const TIMES = [15, 30, 45, 60, 90, 120, 180, 300, 600],
  DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'],
  el = (tag, props, ...kids) => {
    const e = Object.assign(document.createElement(tag), props);
    e.append(...kids);
    return e;
  },
  pick = (options, value, label, change) => {
    const s = el(
      'select',
      { onchange: () => change(s.value) },
      ...options.map(([v, t]) => new Option(t, v, false, String(v) === String(value))),
    );
    s.setAttribute('aria-label', label);
    return s;
  },
  btn = (text, label, onclick, props) => {
    const b = el('button', { type: 'button', textContent: text, onclick, ...props });
    b.setAttribute('aria-label', label);
    return b;
  },
  swatch = (id) => {
    const i = el('i', {});
    i.style.background = `linear-gradient(90deg,${SWATCH[id] || '#666,#999'})`;
    return i;
  },
  long = (n) => (n < 60 ? n + ' s' : n / 60 + ' min');
let steps = [],
  hours = [],
  noteTimer;
async function keep(d) {
  let text = 'Saved';
  try {
    const r = await post('set', JSON.stringify(d));
    if (r.ok) st = await r.json();
    else text = 'Not saved. The start and end times must be different.';
  } catch (e) {
    text = 'Not saved. The tree computer is not answering.';
  }
  $('plannote').textContent = text;
  clearTimeout(noteTimer);
  if (text === 'Saved') noteTimer = setTimeout(() => ($('plannote').textContent = ''), 1500);
  hoursline();
  paint();
}
function hoursline() {
  const w = hours[0],
    d = w ? w.days.length : 0,
    when = d === 7 ? 'Every day' : d ? w.days.map((i) => DAYS[i]).join(', ') : 'No days chosen';
  $('hourson').setAttribute('aria-checked', !!st.hours_on);
  $('hourstitle').textContent = w ? `${when}, ${w.from} to ${w.to}` : 'No hours yet';
  $('hoursnote').textContent = !w
    ? 'Add hours below'
    : (st.hours_on ? 'The tree turns on and off by itself' : 'Off. The tree only follows the buttons') +
      (hours.length > 1 ? `, plus ${hours.length - 1} more` : '');
}
function saveSteps() {
  planner();
  return keep({ routine: steps });
}
function saveHours() {
  drawHours();
  return keep({ hours });
}
function planner() {
  const total = steps.reduce((t, q) => t + +q[1], 0),
    same = steps.every((q) => q[1] === steps[0][1]);
  $('total').textContent =
    `${steps.length} program${steps.length === 1 ? '' : 's'}, ${Math.max(1, Math.round(total / 60))} min`;
  $('every').replaceChildren(
    pick(
      [...(same ? [] : [['', 'Mixed times']]), ...TIMES.map((n) => [n, long(n) + ' each'])],
      same && steps[0] ? steps[0][1] : '',
      'Time for every program',
      (v) => {
        if (v) steps.forEach((q) => (q[1] = +v));
        saveSteps();
      },
    ),
  );
  $('steps').replaceChildren(
    ...steps.map((q, i) => {
      const p = map.programs.find((x) => x.id === q[0]),
        grip = btn('\u2261', `Move ${p.name}. Use the arrow keys or drag`, null, { className: 'grip' }),
        li = el(
          'li',
          {},
          grip,
          swatch(p.id),
          btn(p.name, `Play the routine from ${p.name}`, () => (stopCamera(), hush(), keep({ step: i })), {
            className: 'name',
          }),
          pick(
            [...new Set([...TIMES, +q[1]])].sort((a, b) => a - b).map((n) => [n, long(n)]),
            q[1],
            `Time for ${p.name}`,
            (v) => ((q[1] = +v), saveSteps()),
          ),
          btn('\u00d7', `Remove ${p.name}`, () => (steps.splice(i, 1), saveSteps()), { disabled: steps.length < 2 }),
        );
      li.step = q;
      grip.onpointerdown = (e) => hold(e, li, grip);
      grip.onkeydown = (e) => {
        const to = i + (e.key === 'ArrowUp' ? -1 : e.key === 'ArrowDown' ? 1 : 0);
        if (to === i || to < 0 || to >= steps.length) return;
        e.preventDefault();
        steps.splice(to, 0, ...steps.splice(i, 1));
        saveSteps();
        $('steps').children[to].firstChild.focus();
      };
      return li;
    }),
  );
  const shows = map.programs.filter((p) => !p.needs.includes('camera') && !p.needs.includes('mic'));
  $('gallery').replaceChildren(
    ...[...new Set(shows.map((p) => p.group))].flatMap((g) => [
      el('h4', { textContent: g }),
      el(
        'div',
        { className: 'chips' },
        ...shows
          .filter((p) => p.group === g)
          .map((p) => {
            const at = steps.findIndex((q) => q[0] === p.id),
              b = el(
                'button',
                { type: 'button', className: at < 0 ? '' : 'in' },
                swatch(p.id),
                el('span', { textContent: p.name }),
              );
            b.setAttribute('aria-pressed', at >= 0);
            b.onclick = () => {
              if (at < 0) steps.push([p.id, same && steps[0] ? steps[0][1] : 45]);
              else if (steps.length > 1) steps = steps.filter((q) => q[0] !== p.id);
              saveSteps();
            };
            return b;
          }),
      ),
    ]),
  );
  paint();
}
function hold(e, li, grip) {
  // drag a row up or down; the list is saved when it is dropped
  e.preventDefault();
  const list = $('steps'),
    box =
      list.closest('.cols').scrollHeight > list.closest('.cols').clientHeight + 4
        ? list.closest('.cols')
        : list.closest('section');
  let y = e.clientY,
    timer = 0;
  grip.setPointerCapture(e.pointerId);
  li.classList.add('held');
  const place = () => {
    const next = [...list.children].find((q) => q !== li && y < q.getBoundingClientRect().top + q.offsetHeight / 2);
    if (li.nextElementSibling !== (next || null)) {
      list.insertBefore(li, next || null);
      grip.setPointerCapture(e.pointerId);
    }
  };
  const edge = () => {
    const r = box.getBoundingClientRect(),
      by = y < r.top + 60 ? -9 : y > r.bottom - 60 ? 9 : 0;
    if (by) {
      box.scrollTop += by;
      place();
    }
    timer = requestAnimationFrame(edge);
  };
  timer = requestAnimationFrame(edge);
  grip.onpointermove = (m) => {
    y = m.clientY;
    place();
  };
  grip.onpointerup = grip.onpointercancel = () => {
    cancelAnimationFrame(timer);
    grip.onpointermove = grip.onpointerup = grip.onpointercancel = null;
    steps = [...list.children].map((q) => q.step);
    saveSteps();
  };
}
function drawHours() {
  $('hours').replaceChildren(
    ...hours.map((w, i) => {
      const time = (k, label) => {
          const t = el('input', {
            type: 'time',
            value: w[k],
            required: true,
            onchange: () => t.value && ((w[k] = t.value.slice(0, 5)), saveHours()),
          });
          t.setAttribute('aria-label', label);
          return t;
        },
        day = (d) => {
          const on = w.days.includes(d),
            b = btn(
              DAYS[d],
              DAYS[d],
              () => ((w.days = on ? w.days.filter((x) => x !== d) : [...w.days, d].sort()), saveHours()),
            );
          b.setAttribute('aria-pressed', on);
          return b;
        };
      return el(
        'div',
        { className: 'window' },
        el(
          'div',
          { className: 'times' },
          time('from', 'On at'),
          'to',
          time('to', 'Off at'),
          btn('\u00d7', 'Remove these hours', () => (hours.splice(i, 1), saveHours()), { className: 'drop' }),
        ),
        el('div', { className: 'days' }, ...DAYS.map((_, d) => day(d))),
        pick(
          [
            ['routine', 'Play the routine'],
            ['shuffle', 'Shuffle the light shows'],
            ['home', 'Show the default'],
            ['same', 'Whatever was on before'],
          ],
          w.play,
          'What to play',
          (v) => ((w.play = v), saveHours()),
        ),
      );
    }),
  );
  hoursline();
}
$('plan').onclick = () => {
  steps = structuredClone(st.routine || []);
  hours = structuredClone(st.hours || []);
  $('plannote').textContent = '';
  planner();
  drawHours();
  $('planner').hidden = false;
};
$('planclose').onclick = () => {
  $('planner').hidden = true;
};
$('planplay').onclick = () => {
  stopCamera();
  hush();
  keep(st.routine_on && st.on !== false ? { routine_on: false } : { routine_on: true, on: true });
};
$('hourson').onclick = () => keep({ hours_on: !st.hours_on });
$('hoursedit').onclick = () => {
  const open = ($('hoursbox').hidden = !$('hoursbox').hidden);
  $('hoursedit').setAttribute('aria-expanded', !open);
  $('hoursedit').textContent = open ? 'Change hours' : 'Hide hours';
};
$('addhours').onclick = () => {
  hours.push({ from: '07:00', to: '09:00', days: [0, 1, 2, 3, 4], play: 'routine' });
  saveHours();
};
// ---- which way we look
const turn = (a) => Math.atan2(Math.sin(a), Math.cos(a));
let goal = null; // where the view is gliding to
$('home').onclick = () => {
  goal = st.front || 0;
  pitch = 0.17;
  spin = false;
  $('spin').setAttribute('aria-pressed', false);
};
$('spin').onclick = (e) => {
  spin = !spin;
  goal = null;
  e.target.setAttribute('aria-pressed', spin);
};
$('front').onclick = () => {
  set({ front: +yaw.toFixed(3) });
  spin = false;
  $('spin').setAttribute('aria-pressed', false);
};
// ---- camera: people and calibration
async function sync() {
  let best = 1e9;
  for (let i = 0; i < 8; i++) {
    const a = Date.now(),
      t = +(await (await fetch('time')).text()),
      z = Date.now();
    if (z - a < best) {
      best = z - a;
      off = t * 1000 - (a + z) / 2;
    }
  }
}
async function camera(m) {
  const v = m === 'scan' ? $('scanvideo') : $('video'),
    say = (t) => {
      (m === 'scan' ? $('note') : $('seen')).textContent = t;
    };
  stopCamera();
  mode = m;
  if (m === 'play') $('cam').hidden = false;
  if (!navigator.mediaDevices) {
    say('The camera needs the secure page. Open the address again.');
    return false;
  }
  try {
    const w = m === 'scan' ? 1280 : 960;
    const s = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: {
        width: { ideal: w },
        height: { ideal: (w * 9) / 16 },
        frameRate: { ideal: 30 },
        facingMode: { ideal: m === 'scan' ? 'environment' : facing },
      },
    });
    if (mode !== m) {
      s.getTracks().forEach((t) => t.stop());
      return false;
    }
    stream = s;
    s.getVideoTracks()[0].onended = () => {
      if (stream === s) stopCamera();
    };
    v.srcObject = s;
    await v.play();
  } catch (e) {
    say(
      e.name === 'NotAllowedError'
        ? 'Camera blocked. Allow it for this page in the browser settings, then try again.'
        : 'The camera did not start: ' + e.name,
    );
    mode = null;
    return false;
  }
  awake();
  await sync();
  send(stream, v, m);
  return true;
}
async function send(s, v, m) {
  const c = document.createElement('canvas'),
    g = c.getContext('2d'),
    size = m === 'scan' ? 1280 : 448;
  while (stream === s) {
    try {
      if (v.videoWidth && !document.hidden) {
        const k = Math.min(1, size / Math.max(v.videoWidth, v.videoHeight));
        c.width = Math.round(v.videoWidth * k);
        c.height = Math.round(v.videoHeight * k);
        g.drawImage(v, 0, 0, c.width, c.height);
        const t = (Date.now() + off) / 1000,
          b = await new Promise((r) => c.toBlob(r, 'image/jpeg', m === 'scan' ? 0.85 : 0.7)),
          r = await post('frame', b, { 'X-T': t });
        if (r.ok) {
          const d = await r.json();
          st.person = d.person;
          if (m === 'scan') $('note').textContent = d.note;
          else $('seen').textContent = d.person ? 'I see you!' : 'Step into view, head to toe';
        }
      }
    } catch (e) {
      await wait(400);
    }
    await wait(m === 'scan' ? 20 : 35);
  }
}
async function awake() {
  try {
    await navigator.wakeLock.request('screen');
  } catch (e) {}
}
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && (stream || mic)) awake();
});
function stopCamera() {
  if (stream) stream.getTracks().forEach((t) => t.stop());
  stream = null;
  mode = null;
  $('cam').hidden = true;
}
$('flip').onclick = () => {
  facing = facing === 'user' ? 'environment' : 'user';
  camera('play');
};
$('scan').onclick = async () => {
  $('setup').hidden = true;
  hush();
  $('scanbox').hidden = false;
  if (await camera('scan'))
    $('note').textContent =
      'Stand 2 metres away with the whole tree in view, then start. Hold still when asked, then take one small step sideways. Aim for 12 or more views.';
};
$('scanstart').onclick = async () => {
  if (mode !== 'scan' && !(await camera('scan'))) return;
  const r = await post('scan');
  if (r.ok) {
    st = await r.json();
    paint();
  }
};
$('scandone').onclick = () => {
  post('done');
  $('note').textContent = 'Finishing...';
};
$('scanclose').onclick = async () => {
  stopCamera();
  $('scanbox').hidden = true;
  await loadMap();
};
// ---- microphone
async function hear() {
  hush();
  const x = new AudioContext(),
    me = (mic = { x, s: null }); // made right away: browsers only allow sound work that starts from a tap
  try {
    const s = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
    });
    if (mic !== me) return s.getTracks().forEach((t) => t.stop());
    me.s = s;
    s.getTracks()[0].onended = () => {
      if (mic === me) hush();
    };
    const a = x.createAnalyser();
    a.fftSize = 2048;
    a.smoothingTimeConstant = 0.25;
    x.createMediaStreamSource(s).connect(a);
    await x.resume();
    awake();
    const d = new Uint8Array(a.frequencyBinCount),
      hz = x.sampleRate / 2048,
      edge = Array.from({ length: 13 }, (_, i) => 40 * Math.pow(300, i / 12));
    while (mic === me) {
      a.getByteFrequencyData(d);
      const v = [];
      for (let k = 0; k < 12; k++) {
        const lo = Math.round(edge[k] / hz),
          hi = Math.max(lo + 1, Math.round(edge[k + 1] / hz));
        let t = 0;
        for (let i = lo; i < hi; i++) t += d[i];
        v.push(+(t / (hi - lo) / 255).toFixed(3));
      }
      try {
        await post('audio', JSON.stringify(v));
      } catch (e) {
        await wait(300);
      }
      await wait(25);
    }
  } catch (e) {
    if (mic === me) hush();
    const why =
      e.name === 'NotAllowedError'
        ? 'Microphone blocked. Allow it for this page in the browser settings.'
        : 'The microphone did not start: ' + e.name;
    $('state').textContent = why;
  }
}
function hush() {
  if (mic) {
    if (mic.s) mic.s.getTracks().forEach((t) => t.stop());
    mic.x.close();
    mic = null;
  }
}
// ---- 3D tree
const cv = $('tree'),
  g2 = cv.getContext('2d');
let W,
  H,
  last = performance.now(),
  drag = null;
new ResizeObserver(() => {
  const d = Math.min(2, devicePixelRatio || 1),
    r = cv.getBoundingClientRect();
  W = r.width;
  H = r.height;
  cv.width = W * d;
  cv.height = H * d;
  g2.setTransform(d, 0, 0, d, 0, 0);
}).observe(cv);
cv.onpointerdown = (e) => {
  drag = [e.clientX, e.clientY];
  goal = null;
  cv.setPointerCapture(e.pointerId);
};
cv.onpointermove = (e) => {
  if (!drag) return;
  yaw -= (e.clientX - drag[0]) * 0.009;
  pitch = Math.max(-0.5, Math.min(1.35, pitch + (e.clientY - drag[1]) * 0.006));
  drag = [e.clientX, e.clientY];
};
cv.onpointerup = cv.onpointercancel = () => {
  drag = null;
};
// ---- the room around the tree, so you can tell which side is which
function shape(pts, fill, line) {
  g2.beginPath();
  pts.forEach((q, i) => (i ? g2.lineTo(q[0], q[1]) : g2.moveTo(q[0], q[1])));
  g2.closePath();
  g2.fillStyle = fill;
  g2.fill();
  if (line) {
    g2.strokeStyle = line;
    g2.lineWidth = 1;
    g2.stroke();
  }
}
const shade = (hex, k) => 'rgb(' + [1, 3, 5].map((i) => Math.round(parseInt(hex.slice(i, i + 2), 16) * k)) + ')';
function solid3(proj, faces) {
  // far faces first; each face is [points, colour]
  faces
    .map(([p, c, l]) => [p.map((q) => proj(...q)), c, l])
    .map((q) => [q[0].reduce((s, v) => s + v[2], 0) / q[0].length, ...q])
    .sort((a, b) => b[0] - a[0])
    .forEach(([, p, c, l]) => shape(p, c, l));
}
function gift(proj, g, z0) {
  const c = Math.cos(g.turn || 0),
    s = Math.sin(g.turn || 0),
    w = g.w / 2,
    at = (x, y, z) => [g.x + x * c - y * s, g.y + x * s + y * c, z0 + z],
    h = g.h,
    r = w * 0.22,
    sides = [];
  for (const [ux, uy, k] of [
    [0, -1, 0.62],
    [1, 0, 0.5],
    [0, 1, 0.4],
    [-1, 0, 0.52],
  ]) {
    const tx = -uy,
      ty = ux,
      p = (t, z, e = 0) => at(ux * (w + e) + tx * t, uy * (w + e) + ty * t, z);
    sides.push([[p(-w, 0), p(w, 0), p(w, h), p(-w, h)], shade(g.color, k)]);
    sides.push([[p(-r, 0, 0.002), p(r, 0, 0.002), p(r, h, 0.002), p(-r, h, 0.002)], shade(g.ribbon, k + 0.1)]);
  }
  solid3(proj, sides);
  const lid = (a, b, d, e, col) =>
    shape(
      [at(a, b, h), at(d, b, h), at(d, e, h), at(a, e, h)].map((q) => proj(...q)),
      col,
    );
  lid(-w, -w, w, w, shade(g.color, 0.8));
  lid(-r, -w, r, w, shade(g.ribbon, 0.9));
  lid(-w, -r, w, r, shade(g.ribbon, 0.9));
  for (const t of [-1, 1])
    shape(
      [at(0, 0, h), at(t * w * 0.75, -w * 0.25, h + w * 0.55), at(t * w * 0.75, w * 0.3, h + w * 0.4)].map((q) =>
        proj(...q),
      ),
      shade(g.ribbon, 0.75),
    );
}
function stairs(proj, q, z0) {
  const P = q.profile,
    y1 = q.y + q.depth,
    line = 'rgba(190,150,110,.22)';
  // each part is convex, far parts first
  const parts = [];
  for (let i = 0; i + 1 < P.length; i++) {
    const [ax, az] = P[i],
      [bx, bz] = P[i + 1];
    parts.push([
      [
        [ax, q.y, az],
        [bx, q.y, bz],
        [bx, y1, bz],
        [ax, y1, az],
      ],
      Math.abs(ax - bx) > Math.abs(az - bz) ? 'rgba(96,66,46,.55)' : 'rgba(66,45,32,.55)',
      line,
    ]);
    if (Math.abs(ax - bx) > Math.abs(az - bz))
      parts.push([
        [
          [ax, q.y, z0],
          [bx, q.y, z0],
          [bx, q.y, bz],
          [ax, q.y, az],
        ],
        'rgba(44,40,52,.45)',
        null,
      ]);
  }
  solid3(proj, parts);
}
function scenery(proj, S) {
  const s = map.scene || { gifts: [] },
    z = s.floor ?? -0.06,
    ring = (r, n = 48) =>
      Array.from({ length: n }, (_, i) => proj(r * Math.cos((i / n) * 6.2832), r * Math.sin((i / n) * 6.2832), z));
  shape(ring(1), '#1a1713', 'rgba(255,240,210,.10)');
  shape(ring(0.52), '#221d17');
  // an arrow on the floor, and the word FRONT, where people stand
  const f = (st.front || 0) - Math.PI / 2,
    on = (r, side) => proj(r * Math.cos(f) - side * Math.sin(f), r * Math.sin(f) + side * Math.cos(f), z);
  shape([on(0.47, 0), on(0.56, -0.08), on(0.535, 0), on(0.56, 0.08)], '#f0b94a');
  const w = on(0.65, 0);
  g2.fillStyle = '#f0b94a';
  g2.font = `600 ${Math.max(11, S * 0.036 * w[3])}px -apple-system, system-ui, sans-serif`;
  g2.textAlign = 'center';
  g2.fillText('FRONT', w[0], w[1] + 4);
  const things = (s.gifts || []).map((g) => [proj(g.x, g.y, z)[2], () => gift(proj, g, z)]);
  if (s.stairs) {
    const p = s.stairs.profile,
      x = (p[0][0] + p[p.length - 1][0]) / 2;
    things.push([proj(x, s.stairs.y + s.stairs.depth / 2, z)[2], () => stairs(proj, s.stairs, z)]);
  }
  things.sort((a, b) => b[0] - a[0]);
  things.filter((q) => q[0] > 0).forEach((q) => q[1]());
  const t = 0.022,
    a = proj(0, 0, z),
    b = proj(0, 0, 0.12);
  g2.fillStyle = '#4b3323';
  g2.fillRect(a[0] - S * t, b[1], S * t * 2, a[1] - b[1]);
  return () => things.filter((q) => q[0] <= 0).forEach((q) => q[1]());
}
function foliage(proj, cy, sy) {
  // see-through branches between the far lights and the near ones
  g2.globalCompositeOperation = 'source-over';
  for (const [lo, hi, r0, r1] of [
    [0.03, 0.42, 0.35, 0.1],
    [0.27, 0.65, 0.27, 0.07],
    [0.52, 0.85, 0.2, 0.05],
    [0.73, 1.02, 0.13, 0],
  ]) {
    const e = (r, z) => proj(r * cy, r * sy, z);
    shape(
      [
        e(-r0, lo),
        ...Array.from({ length: 9 }, (_, i) => e(-r0 + ((i + 1) / 10) * 2 * r0, lo - (i % 2 ? 0.012 : 0.035))),
        e(r0, lo),
        e(r1, hi),
        e(-r1, hi),
      ],
      'rgba(11,42,27,.62)',
    );
  }
  g2.globalCompositeOperation = 'lighter';
}
function draw(now) {
  requestAnimationFrame(draw);
  const dt = Math.min(0.1, (now - last) / 1000);
  last = now;
  if (!map || !W) return;
  if (spin && !drag) yaw += dt * 0.25;
  if (goal !== null) {
    const left = turn(goal - yaw);
    yaw += left * Math.min(1, dt * 7);
    if (Math.abs(left) < 0.004) goal = null;
  }
  g2.globalCompositeOperation = 'source-over';
  g2.clearRect(0, 0, W, H);
  const S = Math.min(H * (H < 520 ? 0.57 : 0.64), W * 0.6),
    cy = Math.cos(yaw),
    sy = Math.sin(yaw),
    cp = Math.cos(pitch),
    sp = Math.sin(pitch),
    X0 = W / 2,
    Y0 = H * 0.47,
    proj = (x, y, z) => {
      const a = x * cy + y * sy,
        b = -x * sy + y * cy,
        h = z - 0.5,
        dep = b * cp - h * sp,
        f = 2.6 / (2.6 + dep);
      return [X0 + a * S * f, Y0 - (h * cp + b * sp) * S * f, dep, f];
    };
  const front = scenery(proj, S);
  let m = 12;
  for (let i = 0; i < colors.length; i++) if (colors[i] > m) m = colors[i];
  peak += (m - peak) * 0.08;
  const n = map.pos.length,
    P = map.pos
      .map((p, i) => [...proj(p[0], p[1], p[2]), i])
      .filter((q) => !hide.has(q[4]))
      .sort((a, b) => b[2] - a[2]);
  g2.globalCompositeOperation = 'lighter';
  let body = false;
  for (const [x, y, d, f, i] of P) {
    if (!body && d < 0.02) {
      body = true;
      foliage(proj, cy, sy);
    }
    const c = [0, 1, 2].map((k) => Math.round(255 * Math.pow(Math.min(1, colors[i * 3 + k] / peak), 0.62))),
      l = Math.max(...c) / 255,
      r = S * 0.0066 * f,
      near = Math.max(0.35, Math.min(1, 0.72 - d * 1.1));
    if (l < 0.06) {
      g2.fillStyle = `rgba(90,115,100,${0.35 * near})`;
      g2.beginPath();
      g2.arc(x, y, r * 0.6, 0, 7);
      g2.fill();
      continue;
    }
    g2.fillStyle = `rgba(${c},${0.16 * near})`;
    g2.beginPath();
    g2.arc(x, y, r * 3.1, 0, 7);
    g2.fill();
    g2.fillStyle = `rgba(${c},${near})`;
    g2.beginPath();
    g2.arc(x, y, r, 0, 7);
    g2.fill();
  }
  g2.globalCompositeOperation = 'source-over';
  front();
}
async function loadMap() {
  for (;;) {
    try {
      const r = await fetch('map');
      if (!r.ok) throw 0;
      map = await r.json();
      hide = new Set(map.off);
      break;
    } catch (e) {
      await wait(1500);
    }
  }
  const groups = [...new Set(map.programs.map((p) => p.group))];
  group = group || groups[0];
  $('tabs').replaceChildren(
    ...groups.map((n) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.role = 'tab';
      b.textContent = n;
      b.onclick = () => {
        group = n;
        cards();
      };
      return b;
    }),
  );
  cards();
}
(async () => {
  await loadMap();
  try {
    st = await (await fetch('status')).json();
    yaw = st.front || 0;
    const p = map.programs.find((q) => q.id === st.program);
    if (p) {
      group = p.group;
      cards();
    }
  } catch (e) {}
  poll();
  pull();
  requestAnimationFrame(draw);
})();
