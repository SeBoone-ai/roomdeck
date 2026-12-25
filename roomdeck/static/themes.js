'use strict';

const THEMES = {
  'cursor-dark': {
    label: 'Cursor Dark',
    surfaceSide: '#141414', surfacePane: '#1a1a1a', surfaceElevated: '#232323', surfaceCode: '#141414',
    frame: '#141414', line: '#343434', borderSubtle: '#2e2e2e',
    mutedFg: '#989898', codeFg: '#79c0ff', bubbleUser: '#242a35',
    accent: '#2563eb', accentFg: '#ffffff', ok: '#3fb950', warn: '#d29922', danger: '#e5534b', dangerFg: '#ffffff', approval: '#e3b341',
    background: '#1a1a1a', foreground: '#e4e4e4', cursor: '#e4e4e4', cursorText: '#1a1a1a',
    selectionBackground: '#2d3f5e', selectionForeground: '#ffffff',
    palette: ['#141414', '#e5534b', '#3fb950', '#d29922', '#58a6ff', '#bc8cff', '#39c5cf', '#e4e4e4',
      '#7d8590', '#ff7b72', '#56d364', '#e3b341', '#79c0ff', '#d2a8ff', '#56d4dd', '#f5f5f5'],
  },
  'vscode-dark': {
    label: 'VS Code Dark',
    surfaceSide: '#181818', surfacePane: '#1f1f1f', surfaceElevated: '#282828', surfaceCode: '#171717',
    frame: '#181818', line: '#3a3a3a', borderSubtle: '#323232',
    mutedFg: '#9e9e9e', codeFg: '#6cb6ff', bubbleUser: '#232d3b',
    accent: '#0078d4', accentFg: '#ffffff', ok: '#3fb950', warn: '#cca700', danger: '#f14c4c', dangerFg: '#ffffff', approval: '#cca700',
    background: '#1f1f1f', foreground: '#dedede', cursor: '#dedede', cursorText: '#1f1f1f',
    selectionBackground: '#264f78', selectionForeground: '#ffffff',
    palette: ['#181818', '#f14c4c', '#23d18b', '#e5c07b', '#3794ff', '#c586c0', '#29b8db', '#dedede',
      '#808080', '#ff6b6b', '#4ec9b0', '#dcdcaa', '#6cb6ff', '#d670d6', '#4fc1ff', '#f2f2f2'],
  },
  navy: {
    label: 'Slate Navy',
    surfaceSide: '#0f131a', surfacePane: '#151a23', surfaceElevated: '#1e2532', surfaceCode: '#10151d',
    frame: '#0f131a', line: '#323d4f', borderSubtle: '#2a3342',
    mutedFg: '#919db3', codeFg: '#79c0ff', bubbleUser: '#1e2a3d',
    accent: '#1f6feb', accentFg: '#ffffff', ok: '#3fb950', warn: '#d29922', danger: '#e5534b', dangerFg: '#ffffff', approval: '#e3b341',
    background: '#151a23', foreground: '#dfe6f0', cursor: '#dfe6f0', cursorText: '#151a23',
    selectionBackground: '#2d4263', selectionForeground: '#ffffff',
    palette: ['#1c2433', '#e5534b', '#57ab5a', '#c69026', '#539bf5', '#b083f0', '#39c5cf', '#dfe6f0',
      '#6e7a8a', '#ff938a', '#6bc46d', '#daaa3f', '#6cb6ff', '#dcbdfb', '#56d4dd', '#f0f6fc'],
  },
  tokyo: {
    label: 'Tokyo Night',
    surfaceSide: '#16161e', surfacePane: '#1a1b26', surfaceElevated: '#232534', surfaceCode: '#14151d',
    frame: '#16161e', line: '#363b54', borderSubtle: '#2f3348',
    mutedFg: '#909ac7', codeFg: '#7dcfff', bubbleUser: '#232a42',
    accent: '#7aa2f7', accentFg: '#11131c', ok: '#9ece6a', warn: '#e0af68', danger: '#f7768e', dangerFg: '#15161e', approval: '#e0af68',
    background: '#1a1b26', foreground: '#d5dcf8', cursor: '#d5dcf8', cursorText: '#1a1b26',
    selectionBackground: '#283457', selectionForeground: '#ffffff',
    palette: ['#15161e', '#f7768e', '#9ece6a', '#e0af68', '#7aa2f7', '#bb9af7', '#7dcfff', '#c0caf5',
      '#656f9e', '#ff7a93', '#b9f27c', '#ff9e64', '#7da6ff', '#bb9af7', '#0db9d7', '#eaeefe'],
  },
  mocha: {
    label: 'Catppuccin Mocha',
    surfaceSide: '#181825', surfacePane: '#1e1e2e', surfaceElevated: '#28283d', surfaceCode: '#161622',
    frame: '#181825', line: '#3e4059', borderSubtle: '#35374d',
    mutedFg: '#9ba1c4', codeFg: '#89dceb', bubbleUser: '#282c42',
    accent: '#89b4fa', accentFg: '#11111b', ok: '#a6e3a1', warn: '#f9e2af', danger: '#f38ba8', dangerFg: '#11111b', approval: '#f9e2af',
    background: '#1e1e2e', foreground: '#dce3fa', cursor: '#dce3fa', cursorText: '#1e1e2e',
    selectionBackground: '#313244', selectionForeground: '#f2f5ff',
    palette: ['#45475a', '#f38ba8', '#a6e3a1', '#f9e2af', '#89b4fa', '#cba6f7', '#94e2d5', '#cdd6f4',
      '#7f849c', '#f38ba8', '#a6e3a1', '#f9e2af', '#89b4fa', '#f5c2e7', '#94e2d5', '#f2f5ff'],
  },
  nord: {
    label: 'Nord',
    surfaceSide: '#252a34', surfacePane: '#2e3440', surfaceElevated: '#383f4e', surfaceCode: '#262b35',
    frame: '#252a34', line: '#4c566a', borderSubtle: '#434c5e',
    mutedFg: '#a9b4c7', codeFg: '#88c0d0', bubbleUser: '#384354',
    accent: '#88c0d0', accentFg: '#1e222a', ok: '#a3be8c', warn: '#ebcb8b', danger: '#bf616a', dangerFg: '#ffffff', approval: '#ebcb8b',
    background: '#2e3440', foreground: '#eceff4', cursor: '#eceff4', cursorText: '#2e3440',
    selectionBackground: '#434c5e', selectionForeground: '#eceff4',
    palette: ['#3b4252', '#bf616a', '#a3be8c', '#ebcb8b', '#81a1c1', '#b48ead', '#88c0d0', '#e5e9f0',
      '#8b97ad', '#bf616a', '#a3be8c', '#ebcb8b', '#81a1c1', '#b48ead', '#8fbcbb', '#ffffff'],
  },
  light: {
    label: 'VS Code Light',
    colorScheme: 'light',
    muted: '78%', dim: '.78',
    surfaceSide: '#f3f4f6', surfacePane: '#ffffff', surfaceElevated: '#ffffff', surfaceCode: '#f6f8fa',
    frame: '#f3f4f6', line: '#cfd6dd', borderSubtle: '#d8dee4', c8bg: '#eaeef2',
    mutedFg: '#57606a', codeFg: '#0550ae', bubbleUser: '#edf4ff',
    accent: '#0969da', accentFg: '#ffffff', ok: '#1a7f37', warn: '#9a6700', danger: '#cf222e', dangerFg: '#ffffff', approval: '#9a6700',
    background: '#ffffff', foreground: '#1f2328', cursor: '#1f2328', cursorText: '#ffffff',
    selectionBackground: '#b6d3f5', selectionForeground: '#000000',
    palette: ['#1f2328', '#cf222e', '#116329', '#7d4e00', '#0550ae', '#7a45d8', '#17747b', '#2f363d',
      '#57606a', '#a40e26', '#1a7f37', '#8f5f00', '#0969da', '#6639ba', '#17747b', '#0d1117'],
  },
  paper: {
    label: 'Warm Paper',
    colorScheme: 'light',
    muted: '78%', dim: '.78',
    surfaceSide: '#efe9dd', surfacePane: '#faf6ee', surfaceElevated: '#fffdf8', surfaceCode: '#f2ece0',
    frame: '#efe9dd', line: '#cbbda7', borderSubtle: '#d6cbb9', c8bg: '#e6dccb',
    mutedFg: '#635a4e', codeFg: '#165196', bubbleUser: '#e8eff7',
    accent: '#1a5fb4', accentFg: '#ffffff', ok: '#267338', warn: '#945700', danger: '#b82c21', dangerFg: '#ffffff', approval: '#8a6200',
    background: '#faf6ee', foreground: '#26221d', cursor: '#26221d', cursorText: '#faf6ee',
    selectionBackground: '#dce6f2', selectionForeground: '#14110e',
    palette: ['#26221d', '#b82c21', '#267338', '#945700', '#1a5fb4', '#7448a8', '#176e75', '#3a332b',
      '#635a4e', '#9c251c', '#215c2d', '#7d4900', '#165196', '#5e378c', '#12595f', '#14110e'],
  },
};

const LEGACY_THEMES = {
  black: 'cursor-dark',
  solarized: 'navy',
};

function resolveThemeName(name) {
  if (name && THEMES[name]) return name;
  if (name && LEGACY_THEMES[name]) return LEGACY_THEMES[name];
  return 'cursor-dark';
}

function currentTheme() {
  try {
    const param = typeof location !== 'undefined' ? new URLSearchParams(location.search).get('theme') : null;
    if (param && (THEMES[param] || LEGACY_THEMES[param])) return resolveThemeName(param);
    const saved = typeof localStorage !== 'undefined' ? localStorage.getItem('theme') : null;
    return resolveThemeName(saved);
  } catch { return 'cursor-dark'; }
}

function applyTheme(name, target = document.documentElement) {
  const resolved = resolveThemeName(name);
  const t = THEMES[resolved];
  const isLight = t.colorScheme === 'light';
  const vars = {
    '--bg': t.background, '--fg': t.foreground, '--cursor': t.cursor, '--cursor-text': t.cursorText,
    '--sel-bg': t.selectionBackground, '--sel-fg': t.selectionForeground,
    '--muted-mix': t.muted || '68%', '--dim': t.dim || '.72',
    '--bubble-mix': isLight ? '14%' : '20%',
    '--code-fg': t.codeFg || (isLight ? '#0550ae' : '#79c0ff'),
    '--accent': t.accent || '#2563eb', '--accent-fg': t.accentFg || '#ffffff',
    '--ok': t.ok || '#3fb950', '--warn': t.warn || '#d29922',
    '--danger': t.danger || '#e5534b', '--danger-fg': t.dangerFg || '#ffffff',
    '--approval': t.approval || '#e3b341',
  };
  const optional = {
    '--frame-x': t.frame, '--line-x': t.line, '--c8bg': t.c8bg,
    '--surface-side-x': t.surfaceSide, '--surface-pane-x': t.surfacePane,
    '--surface-elevated-x': t.surfaceElevated, '--surface-code-x': t.surfaceCode,
    '--muted-x': t.mutedFg, '--border-subtle-x': t.borderSubtle, '--bubble-user-x': t.bubbleUser,
  };
  for (const [k, v] of Object.entries(optional)) { if (v) vars[k] = v; else target.style.removeProperty(k); }
  t.palette.forEach((c, i) => { vars[`--c${i}`] = c; });
  for (const [k, v] of Object.entries(vars)) target.style.setProperty(k, v);
  if (target === document.documentElement) {
    document.documentElement.style.colorScheme = isLight ? 'light' : 'dark';
    if (typeof document.querySelector === 'function') {
      const meta = document.querySelector('meta[name="theme-color"]');
      if (meta && typeof meta.setAttribute === 'function') meta.setAttribute('content', t.surfaceSide || t.background);
    }
  }
}

applyTheme(currentTheme());
addEventListener('storage', e => { if (e.key === 'theme') applyTheme(currentTheme()); });
