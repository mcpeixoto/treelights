'use strict';
const $ = (id) => document.getElementById(id),
  post = (u, b, h) => fetch(u, { method: 'POST', body: b, headers: h || {} });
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
  solid: '#555,#ddd',
};
let hide = new Set(),
  map,
  st = {},
  colors = new Uint8Array(1800),
  group,
  yaw = 0,
  pitch = 0.12,
  spin = true,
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
      const r = await fetch('status');
      if (!r.ok) throw 0;
      const s = await r.json();
      bad = 0;
      if (!busyInput()) st = s;
      paint();
    } catch (e) {
      bad++;
      paint();
    }
    await wait(bad ? 1500 : 700);
  }
}
async function pull() {
  for (;;) {
    try {
      const r = await fetch('colors');
      if (r.ok) colors = new Uint8Array(await r.arrayBuffer());
    } catch (e) {
      await wait(800);
    }
    await wait(document.hidden ? 700 : 45);
  }
}
const wait = (ms) => new Promise((r) => setTimeout(r, ms)),
  busyInput = () => dragging || document.activeElement === $('text');
// ---- controls
function paint() {
  if (!map) return;
  const p = map.programs.find((q) => q.id === st.program) || { name: 'Our tree', needs: [] };
  $('now').textContent = st.on === false ? 'Lights off' : p.name;
  const s = $('state');
  s.className = bad > 1 || !st.online ? 'bad' : '';
  s.textContent =
    bad > 1
      ? 'Lost the Mac. Check it is awake and on the same Wi-Fi.'
      : !st.online
        ? 'The lights are not answering. Check the plug and network cable.'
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
        b.onclick = () => choose(p);
        return b;
      }),
  );
  $('list').scrollTop = 0;
  paint();
}
function choose(p) {
  set({ program: p.id, auto: false, on: true });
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
$('spin').onclick = (e) => {
  spin = !spin;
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
function draw(now) {
  requestAnimationFrame(draw);
  const dt = Math.min(0.1, (now - last) / 1000);
  last = now;
  if (!map || !W) return;
  if (spin && !drag) yaw += dt * 0.25;
  g2.globalCompositeOperation = 'source-over';
  g2.clearRect(0, 0, W, H);
  const S = Math.min(H * 0.7, W * 1.15),
    cy = Math.cos(yaw),
    sy = Math.sin(yaw),
    cp = Math.cos(pitch),
    sp = Math.sin(pitch),
    X0 = W / 2,
    Y0 = H * 0.5,
    proj = (x, y, z) => {
      const a = x * cy + y * sy,
        b = -x * sy + y * cy,
        h = z - 0.5,
        dep = b * cp - h * sp,
        f = 2.6 / (2.6 + dep);
      return [X0 + a * S * f, Y0 - (h * cp + b * sp) * S * f, dep, f];
    };
  g2.strokeStyle = 'rgba(120,150,130,.16)';
  g2.lineWidth = 1;
  for (const z of [0, 0.25, 0.5, 0.75]) {
    g2.beginPath();
    for (let i = 0; i <= 40; i++) {
      const t = (i / 40) * 6.2832,
        r = 0.345 - 0.3 * z,
        q = proj(r * Math.cos(t), r * Math.sin(t), z);
      i ? g2.lineTo(q[0], q[1]) : g2.moveTo(q[0], q[1]);
    }
    g2.stroke();
  }
  let m = 12;
  for (let i = 0; i < 1800; i++) if (colors[i] > m) m = colors[i];
  peak += (m - peak) * 0.08;
  const n = map.pos.length,
    P = map.pos
      .map((p, i) => [...proj(p[0], p[1], p[2]), i])
      .filter((q) => !hide.has(q[4]))
      .sort((a, b) => b[2] - a[2]);
  g2.globalCompositeOperation = 'lighter';
  for (const [x, y, d, f, i] of P) {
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
