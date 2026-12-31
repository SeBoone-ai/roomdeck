'use strict';
/* Theme effects and synthesized sounds for RoomDeck. No external audio files or confetti. */
globalThis.RoomFx = (() => {
  const PROFILE = { kanagawa: 'wa', matcha: 'wa', sakura: 'wa', kissaten: 'wa', kawaii: 'kawaii', dopagaki: 'dopagaki' };
  const MOTIF = { kanagawa: 'wave', matcha: 'ink', sakura: 'petal', kissaten: 'gold' };
  const HUES = {
    wave: ['#7e9cd8', '#7fb4ca', '#e3dec1'],
    ink: ['#46692a', '#6f8f4e', '#26301f'],
    petal: ['#f0b8c4', '#e594a8', '#c65f7c'],
    gold: ['#e0a84e', '#f4d58c', '#c98a2e'],
    kawaii: ['#ff9fb6', '#c9a4f5', '#7fd8c0', '#ffc49c', '#8fb8ff'],
    dopagaki: ['#ffffff', '#2ef2ff', '#ffd047', '#ff6be0', '#22f5a5'],
  };
  const own = (obj, key) => Object.prototype.hasOwnProperty.call(obj, key);
  const profile = id => (own(PROFILE, id) ? PROFILE[id] : 'calm');

  /* [start s, Hz, end Hz, length s, loudness, wave]; wave 'noise' is filtered noise. */
  const koto = (t, f, long, loud) => [
    [t, f * 1.012, f, long, loud, 'triangle'],
    [t, f * 2.004, f * 2, long * 0.45, loud * 0.3, 'sine'],
    [t, 2600, 1500, 0.025, loud * 0.22, 'noise'],
  ];
  const chime = (t, f, long, loud) => [
    [t, f, f, long, loud, 'sine'],
    [t, f * 2.76, f * 2.76, long * 0.5, loud * 0.22, 'sine'],
  ];
  const box = (t, f, long, loud) => [
    [t, f, f, long, loud, 'sine'],
    [t, f * 4, f * 4, long * 0.3, loud * 0.2, 'sine'],
  ];
  const thump = (t, loud) => [
    [t, 190, 62, 0.34, loud * 1.7, 'sine'],
    [t, 1800, 300, 0.07, loud * 0.5, 'noise'],
  ];
  const zap = (t, loud) => [
    [t, 5200, 2400, 0.09, loud, 'noise'],
    [t, 1320, 2640, 0.07, loud * 0.5, 'square'],
  ];

  const BANK = {
    calm: {
      approve: [[0, 587.3, 587.3, 0.16, 0.3, 'sine'], [0.09, 880, 880, 0.3, 0.3, 'sine']],
      send: [[0, 880, 880, 0.12, 0.3, 'sine']],
    },
    wa: {
      start: [...koto(0, 293.7, 0.5, 0.5), ...koto(0.12, 392, 0.5, 0.48), ...koto(0.24, 440, 0.8, 0.5)],
      next: [...koto(0, 440, 0.4, 0.46), ...koto(0.14, 587.3, 0.8, 0.46)],
      ask: [...chime(0, 880, 0.9, 0.42), ...chime(0.36, 622.3, 1, 0.42)],
      done: [...koto(0, 293.7, 0.6, 0.4), ...koto(0.09, 392, 0.6, 0.4), ...koto(0.18, 440, 0.6, 0.42), ...koto(0.27, 587.3, 1.1, 0.46), ...chime(0.42, 1174.7, 1.1, 0.16)],
      approve: [...koto(0, 392, 0.4, 0.34), ...koto(0.1, 587.3, 0.7, 0.36)],
      send: koto(0, 587.3, 0.25, 0.2),
    },
    kawaii: {
      start: [...box(0, 784, 0.3, 0.4), ...box(0.09, 987.8, 0.3, 0.4), ...box(0.18, 1174.7, 0.55, 0.44)],
      next: [...box(0, 987.8, 0.25, 0.38), ...box(0.1, 1318.5, 0.5, 0.4)],
      ask: [...box(0, 1174.7, 0.5, 0.44), ...box(0.3, 880, 0.7, 0.46)],
      done: [784, 987.8, 1174.7, 1568, 1318.5, 1568].flatMap((f, i) => box(i * 0.1, f, i === 5 ? 1 : 0.35, 0.38)),
      approve: [...box(0, 1046.5, 0.25, 0.32), ...box(0.07, 1318.5, 0.25, 0.32), ...box(0.14, 1568, 0.55, 0.34)],
      send: [[0, 660, 1100, 0.1, 0.2, 'sine'], ...box(0.06, 1568, 0.2, 0.16)],
    },
    dopagaki: {
      start: [...thump(0, 0.6), ...zap(0.03, 0.2), [0.05, 440, 880, 0.16, 0.26, 'sawtooth'], [0.16, 1174.7, 1174.7, 0.35, 0.26, 'triangle']],
      next: [...thump(0, 0.42), [0.03, 587.3, 1174.7, 0.12, 0.26, 'triangle'], ...zap(0.08, 0.14)],
      ask: [...thump(0, 0.55), [0.02, 880, 880, 0.16, 0.34, 'square'], [0.22, 698.5, 698.5, 0.4, 0.4, 'triangle'], ...thump(0.22, 0.4)],
      done: [...thump(0, 0.7), ...zap(0.04, 0.22), [0.06, 523.3, 523.3, 0.2, 0.3, 'sawtooth'], [0.13, 784, 784, 0.2, 0.3, 'triangle'], [0.2, 1046.5, 1046.5, 0.7, 0.4, 'triangle'], ...zap(0.22, 0.16), [0.24, 2093, 2093, 0.5, 0.12, 'sine']],
      approve: [...thump(0, 0.6), ...zap(0.03, 0.2), [0.05, 784, 784, 0.14, 0.28, 'triangle'], [0.11, 1174.7, 1174.7, 0.34, 0.32, 'triangle']],
      send: [...thump(0, 0.3), ...zap(0.02, 0.1)],
    },
  };

  let noise = null;
  const outs = new WeakMap();
  const busy = new WeakMap();
  const MAX_AT_ONCE = 6;
  const MAX_BITS = 120;
  let bits = 0;
  const flashTimes = [];
  const shakeTimes = [];

  function soundEnabled() {
    try {
      if (typeof localStorage === 'undefined') return true;
      const raw = localStorage.getItem('sound');
      if (raw === null) return true;
      return raw !== 'false' && raw !== '0';
    } catch {
      return false;
    }
  }

  function noiseOf(ctx) {
    if (noise && noise.sampleRate === ctx.sampleRate) return noise;
    noise = ctx.createBuffer(1, Math.round(ctx.sampleRate * 0.3), ctx.sampleRate);
    const d = noise.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    return noise;
  }

  function outOf(ctx) {
    if (outs.has(ctx)) return outs.get(ctx);
    const gain = ctx.createGain();
    const limit = ctx.createDynamicsCompressor();
    const room = ctx.createGain();
    gain.gain.value = 0.42;
    room.gain.value = 0.75;
    limit.threshold.value = -8;
    limit.ratio.value = 12;
    limit.attack.value = 0.003;
    limit.release.value = 0.12;
    gain.connect(limit);
    limit.connect(room);
    room.connect(ctx.destination);
    outs.set(ctx, gain);
    return gain;
  }

  const has = (id, kind) => Boolean(own(BANK[profile(id)], kind) && BANK[profile(id)][kind]);

  function play(id, kind, ctx, at) {
    try {
      if (!soundEnabled()) return false;
      const bank = BANK[profile(id)];
      if (!own(bank, kind)) return false;
      const notes = bank[kind];
      if (!notes || !ctx) return false;
      const ends = (busy.get(ctx) || []).filter(t => t > ctx.currentTime);
      if (ends.length >= MAX_AT_ONCE) return false;
      const startAt = Number.isFinite(at) ? at : ctx.currentTime;
      busy.set(ctx, [...ends, startAt + Math.max(...notes.map(n => n[0] + n[3]))]);
      const out = outOf(ctx);
      for (const [t, from, to, long, loud, wave] of notes) {
        const g = ctx.createGain();
        const s = wave === 'noise' ? ctx.createBufferSource() : ctx.createOscillator();
        let last = s;
        if (wave === 'noise') {
          s.buffer = noiseOf(ctx);
          last = ctx.createBiquadFilter();
          last.type = 'bandpass';
          last.Q.value = 0.9;
          s.connect(last);
        } else {
          s.type = wave;
        }
        last.frequency.setValueAtTime(from, startAt + t);
        if (to !== from) {
          last.frequency.exponentialRampToValueAtTime(to, startAt + t + (wave === 'noise' ? long : Math.min(long, 0.12)));
        }
        g.gain.setValueAtTime(0.0001, startAt + t);
        g.gain.exponentialRampToValueAtTime(loud, startAt + t + 0.006);
        g.gain.exponentialRampToValueAtTime(0.0001, startAt + t + long);
        last.connect(g);
        g.connect(out);
        s.start(startAt + t);
        s.stop(startAt + t + long + 0.02);
      }
      return true;
    } catch {
      return false;
    }
  }

  function calmed() {
    try {
      return typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
    } catch {
      return false;
    }
  }

  const rnd = (a, b) => a + Math.random() * (b - a);
  const OUT = 'cubic-bezier(.16, 1, .3, 1)';

  function reserveSlot(times, at, minGap) {
    const keepAfter = Math.min(Date.now(), at) - 5000;
    while (times.length && times[0] < keepAfter) times.shift();
    for (const t of times) if (Math.abs(at - t) < minGap) return false;
    times.push(at);
    times.sort((a, b) => a - b);
    return true;
  }

  const CLIP = {
    petal: 'border-radius: 80% 0 80% 0',
    gold: 'clip-path: polygon(20% 0, 100% 30%, 70% 100%, 0 70%)',
    star: 'clip-path: polygon(50% 0, 61% 35%, 98% 35%, 68% 57%, 79% 91%, 50% 70%, 21% 91%, 32% 57%, 2% 35%, 39% 35%)',
    heart: 'clip-path: path("M8 15 C-4 7 2 -1 8 4 C14 -1 20 7 8 15Z")',
  };

  function bit(layer, css, frames, opts) {
    const e = document.createElement('i');
    e.style.cssText = `position: absolute; display: block; pointer-events: none; ${css}`;
    layer.append(e);
    if (typeof e.animate === 'function') e.animate(frames, { fill: 'both', ...opts });
    return e;
  }

  function ring(layer, size, color, width, grow, ms, delay) {
    bit(
      layer,
      `left: ${-size / 2}px; top: ${-size / 2}px; width: ${size}px; height: ${size}px; border-radius: 50%; border: ${width}px solid ${color}`,
      [{ transform: 'scale(.15)', opacity: 0.9 }, { transform: `scale(${grow})`, opacity: 0 }],
      { duration: ms, delay, easing: OUT }
    );
  }

  function burst(id, kind, host, x, y, delay = 0) {
    try {
      if (calmed() || !host) return null;
      const p = profile(id);
      const big = kind === 'done' || kind === 'approve';
      const layer = document.createElement('div');
      layer.className = `rfx rfx-${p}`;
      layer.setAttribute('aria-hidden', 'true');
      layer.style.cssText = `position: absolute; left: ${x}px; top: ${y}px; width: 0; height: 0; z-index: 9; pointer-events: none`;
      let n = 0;
      let ms = 700;
      const take = want => {
        n = Math.min(want, MAX_BITS - bits);
        return Math.max(0, n);
      };
      if (p === 'calm') {
        ring(layer, 44, 'var(--ok, #2f8f63)', 1.5, 1.2, 420, delay);
        ms = 460;
      } else if (p === 'wa') {
        const m = own(MOTIF, id) ? MOTIF[id] : 'wave';
        const hue = HUES[m];
        ms = big ? 1900 : 1100;
        if (m === 'ink' || m === 'wave') {
          for (let i = 0; i < (big ? 3 : 2); i++) ring(layer, 90, hue[i % 3], 3 - i * 0.8, 1.3 + i * 0.35, ms - 200, delay + i * 170);
        }
        const count = take(big ? 12 : 5);
        for (let i = count; i > 0; i--) {
          const s = rnd(6, 11);
          const dx = rnd(-30, 110);
          const dy = rnd(50, 130);
          const round = m === 'ink' || m === 'wave';
          bit(
            layer,
            `width: ${round ? s * 0.5 : s}px; height: ${round ? s * 0.5 : s}px; background: ${hue[i % 3]}; ${CLIP[m] || 'border-radius: 50%'}`,
            [
              { transform: `translate(${rnd(-24, 24)}px, ${rnd(-34, -8)}px) rotate(0)`, opacity: 0 },
              { opacity: 0.95, offset: 0.15 },
              { transform: `translate(${dx * 0.4}px, ${dy * 0.45}px) rotate(120deg)`, opacity: 0.9, offset: 0.55 },
              { transform: `translate(${dx}px, ${dy}px) rotate(${rnd(180, 320)}deg)`, opacity: 0 },
            ],
            { duration: rnd(ms * 0.7, ms - 100), delay: delay + rnd(0, 100), easing: 'ease-in-out' }
          );
        }
      } else if (p === 'kawaii') {
        ms = 950;
        const all = take(big ? 16 : 8);
        for (let i = all; i > 0; i--) {
          const a = Math.PI * 2 * i / all + rnd(-0.2, 0.2);
          const d = rnd(34, big ? 88 : 56);
          const shape = i % 3 ? 'star' : 'heart';
          bit(
            layer,
            `left: -8px; top: -8px; width: 16px; height: 16px; background: ${HUES.kawaii[i % 5]}; ${CLIP[shape]}`,
            [
              { transform: 'scale(0)', opacity: 1 },
              { transform: `translate(${Math.cos(a) * d}px, ${Math.sin(a) * d - 10}px) scale(1.25) rotate(${rnd(-40, 40)}deg)`, opacity: 1, offset: 0.45 },
              { transform: `translate(${Math.cos(a) * d * 1.08}px, ${Math.sin(a) * d + 8}px) scale(.5) rotate(${rnd(-80, 80)}deg)`, opacity: 0 },
            ],
            { duration: rnd(650, 900), delay, easing: 'cubic-bezier(.34, 1.4, .64, 1)' }
          );
        }
      } else if (p === 'dopagaki') {
        ms = 720;
        const shownAt = Date.now() + delay;
        if (reserveSlot(flashTimes, shownAt, 400)) {
          bit(
            layer,
            'left: -90px; top: -90px; width: 180px; height: 180px; border-radius: 50%; background: radial-gradient(circle, #ffffff, #2ef2ff55 45%, transparent 70%)',
            [{ opacity: 0.7, transform: 'scale(.4)' }, { opacity: 0, transform: 'scale(1.1)' }],
            { duration: 130, delay, easing: 'ease-out' }
          );
        }
        for (let i = 0; i < (big ? 3 : 2); i++) {
          ring(layer, 120, kind === 'ask' ? '#ff4f7a' : HUES.dopagaki[1 + i], 4 - i, 1.3 + i * 0.4, 480 + i * 80, delay + i * 60);
        }
        const all = take(big ? 22 : 12);
        for (let i = all; i > 0; i--) {
          const a = 360 * i / all + rnd(-9, 9);
          const d = rnd(70, big ? 170 : 110);
          const long = rnd(18, 42);
          bit(
            layer,
            `left: 0; top: -1.5px; width: ${long}px; height: 3px; transform-origin: 0 50%; background: linear-gradient(90deg, transparent, ${HUES.dopagaki[i % 5]}); clip-path: polygon(0 40%, 100% 0, 100% 100%, 0 60%)`,
            [
              { transform: `rotate(${a}deg) translateX(6px) scaleX(.4)`, opacity: 1 },
              { transform: `rotate(${a}deg) translateX(${d * 0.8}px) scaleX(1)`, opacity: 1, offset: 0.5 },
              { transform: `rotate(${a}deg) translateX(${d}px) scaleX(.1)`, opacity: 0 },
            ],
            { duration: rnd(260, 460), delay, easing: 'cubic-bezier(.05, .8, .3, 1)' }
          );
        }
      }
      const used = Math.max(0, n);
      bits += used;
      host.append(layer);
      setTimeout(() => {
        try { layer.remove(); } catch { /* node already detached */ }
        bits = Math.max(0, bits - used);
      }, delay + ms + 60);
      return { el: layer, ms: delay + ms };
    } catch {
      return null;
    }
  }

  function shake(id, el, power = 1, delay = 0) {
    try {
      if (profile(id) !== 'dopagaki' || calmed() || !el || typeof el.animate !== 'function') return false;
      if (!reserveSlot(shakeTimes, Date.now() + delay, 250)) return false;
      const frames = Array.from({ length: 9 }, (_, i) => {
        const k = i === 8 ? 0 : (1 - i / 8) ** 2 * Math.min(6, 6 * power);
        return { transform: `translate(${(rnd(0.6, 1) * k * (i % 2 ? -1 : 1)).toFixed(2)}px, ${(rnd(-0.7, 0.7) * k).toFixed(2)}px)` };
      });
      el.animate(frames, { duration: 210, delay, composite: 'add' });
      return true;
    } catch {
      return false;
    }
  }

  function press(id, el) {
    try {
      if (calmed() || !el || typeof el.animate !== 'function') return false;
      const p = profile(id);
      const spec = {
        calm: [['scale(1)', 'scale(.96)', 'scale(1)'], 140],
        wa: [['scale(1)', 'scale(.97)', 'scale(1)'], 240],
        kawaii: [['scale(1)', 'scale(1.2, .85)', 'scale(.92, 1.12)', 'scale(1.05, .97)', 'scale(1)'], 380],
        dopagaki: [['scale(1)', 'scale(1.22, .78)', 'scale(.9, 1.14)', 'scale(1)'], 200],
      }[p];
      el.animate(spec[0].map(transform => ({ transform })), { duration: spec[1], composite: 'add', easing: 'ease-out' });
      return true;
    } catch {
      return false;
    }
  }

  function safe(fn) {
    try { return fn(); } catch { return null; }
  }

  return { profile, has, play, burst, shake, press, safe, BANK, state: () => ({ bits }) };
})();
