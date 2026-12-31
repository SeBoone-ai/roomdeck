'use strict';

globalThis.RoomThemes = (() => {
  const GROUPS = ['Dark', 'Light', 'Wa-Modern'];

  const CATALOG = {
    'cursor-dark': {
      label: 'Cursor Dark', group: 'Dark', scheme: 'dark', on: '#0b111a',
      core: { bg: '#1a1a1a', side: '#141414', surface: '#232323', code: '#141414', fg: '#e4e4e4', muted: '#989898', line: '#343434', lineSoft: '#2e2e2e', codeFg: '#79c0ff', bubble: '#242a35', accent: '#2563eb', accentFg: '#ffffff', ok: '#3fb950', warn: '#d29922', danger: '#e75f59', dangerFg: '#0b111a' },
      lane: { plan: '#e29a55', build: '#58a6ff', review: '#3fb8a8', wait: '#9aa0a6', date: '#c7a9ff', remind: '#ff6e80', done: '#56c26c' },
      fill: { plan: '#e29a55', build: '#58a6ff', review: '#3fb8a8', wait: '#9aa0a6', date: '#c7a9ff', remind: '#ff6b7d', done: '#56c26c' },
      tint: { plan: '#342b22', build: '#222c38', review: '#1f2f2c', wait: '#2b2b2c', date: '#302d38', remind: '#382527', done: '#223025' },
      palette: ['#141414', '#e5534b', '#3fb950', '#d29922', '#58a6ff', '#bc8cff', '#39c5cf', '#e4e4e4',
        '#7d8590', '#ff7b72', '#56d364', '#e3b341', '#79c0ff', '#d2a8ff', '#56d4dd', '#f5f5f5'],
    },
    tokyo: {
      label: 'Tokyo Night', group: 'Dark', scheme: 'dark', on: '#0b111a',
      core: { bg: '#1a1b26', side: '#16161e', surface: '#232534', code: '#14151d', fg: '#d5dcf8', muted: '#909ac7', line: '#363b54', lineSoft: '#2f3348', codeFg: '#7dcfff', bubble: '#232a42', accent: '#7aa2f7', accentFg: '#11131c', ok: '#9ece6a', warn: '#e0af68', danger: '#f7768e', dangerFg: '#0b111a' },
      lane: { plan: '#ff9e64', build: '#7aa2f7', review: '#5fd3c3', wait: '#a4a9bd', date: '#c7a9ff', remind: '#f7768e', done: '#9ece6a' },
      fill: { plan: '#ff9e64', build: '#7aa2f7', review: '#5fd3c3', wait: '#a4a9bd', date: '#c7a9ff', remind: '#f7768e', done: '#9ece6a' },
      tint: { plan: '#382c2e', build: '#262d41', review: '#23333a', wait: '#2c2d3a', date: '#302d42', remind: '#372734', done: '#2b322f' },
      palette: ['#15161e', '#f7768e', '#9ece6a', '#e0af68', '#7aa2f7', '#bb9af7', '#7dcfff', '#c0caf5',
        '#656f9e', '#ff7a93', '#b9f27c', '#ff9e64', '#7da6ff', '#bb9af7', '#0db9d7', '#eaeefe'],
    },
    dracula: {
      label: 'Dracula', group: 'Dark', scheme: 'dark', on: '#0b111a',
      core: { bg: '#282a36', side: '#21222c', surface: '#323546', code: '#1f2029', fg: '#f8f8f2', muted: '#b2b8d6', line: '#44475a', lineSoft: '#373a4a', codeFg: '#8be9fd', bubble: '#363a4f', accent: '#bd93f9', accentFg: '#1b1c24', ok: '#69e88c', warn: '#f1fa8c', danger: '#ff7676', dangerFg: '#0b111a' },
      lane: { plan: '#ffb86c', build: '#86b6ff', review: '#5fe0c8', wait: '#b2b8d6', date: '#c7a9ff', remind: '#ff97a2', done: '#69e88c' },
      fill: { plan: '#ffb86c', build: '#86b6ff', review: '#5fe0c8', wait: '#b2b8d6', date: '#c7a9ff', remind: '#ff6e7e', done: '#69e88c' },
      tint: { plan: '#443c3d', build: '#343c50', review: '#2f4249', wait: '#3a3c4b', date: '#3d3b50', remind: '#443844', done: '#304341' },
      palette: ['#21222c', '#ff6e6e', '#50fa7b', '#f1fa8c', '#86b6ff', '#ff79c6', '#8be9fd', '#f8f8f2',
        '#9aa3cf', '#ff8a8a', '#69ff94', '#ffffa5', '#a8caff', '#ff92df', '#a4ffff', '#ffffff'],
    },
    navy: {
      label: 'Slate Navy', group: 'Dark', scheme: 'dark', on: '#0b111a',
      core: { bg: '#151a23', side: '#0f131a', surface: '#1e2532', code: '#10151d', fg: '#dfe6f0', muted: '#919db3', line: '#323d4f', lineSoft: '#2a3342', codeFg: '#79c0ff', bubble: '#1e2a3d', accent: '#1f6feb', accentFg: '#ffffff', ok: '#3fb950', warn: '#d29922', danger: '#e7625c', dangerFg: '#0b111a' },
      lane: { plan: '#e6a055', build: '#58a6ff', review: '#39c5cf', wait: '#97a4bc', date: '#c7a9ff', remind: '#ff6b7d', done: '#56d364' },
      fill: { plan: '#e6a055', build: '#58a6ff', review: '#39c5cf', wait: '#97a4bc', date: '#c7a9ff', remind: '#ff6b7d', done: '#56d364' },
      tint: { plan: '#302b2a', build: '#1e2c40', review: '#1a3039', wait: '#262c37', date: '#2c2d40', remind: '#33252f', done: '#1d322b' },
      palette: ['#1c2433', '#e5534b', '#57ab5a', '#c69026', '#539bf5', '#b083f0', '#39c5cf', '#dfe6f0',
        '#6e7a8a', '#ff938a', '#6bc46d', '#daaa3f', '#6cb6ff', '#dcbdfb', '#56d4dd', '#f0f6fc'],
    },
    'one-dark-pro': {
      label: 'One Dark Pro', group: 'Dark', scheme: 'dark', on: '#0b111a',
      core: { bg: '#282c34', side: '#21252b', surface: '#323742', code: '#1e2228', fg: '#e0e4ec', muted: '#a3abb8', line: '#424856', lineSoft: '#353a45', codeFg: '#61afef', bubble: '#323a48', accent: '#61afef', accentFg: '#171b21', ok: '#98c379', warn: '#e5c07b', danger: '#e7868c', dangerFg: '#0b111a' },
      lane: { plan: '#e7a869', build: '#7eb9f5', review: '#4fc9b4', wait: '#afb6be', date: '#c7a9ff', remind: '#e7a2a8', done: '#98c379' },
      fill: { plan: '#e5a05d', build: '#66adf5', review: '#4fc9b4', wait: '#a3abb8', date: '#c7a9ff', remind: '#e06c75', done: '#98c379' },
      tint: { plan: '#413c3b', build: '#333e4d', review: '#2d4045', wait: '#3a3e46', date: '#3d3c4e', remind: '#413b43', done: '#37403d' },
      palette: ['#21252b', '#e8808a', '#98c379', '#e5c07b', '#61afef', '#cf8ee6', '#56b6c2', '#e0e4ec',
        '#959eae', '#f09aa2', '#aad68c', '#f0cf90', '#7fc0f5', '#dda6ee', '#6fcbd6', '#ffffff'],
    },
    nord: {
      label: 'Nord', group: 'Dark', scheme: 'dark', on: '#0b111a',
      core: { bg: '#2e3440', side: '#252a34', surface: '#383f4e', code: '#262b35', fg: '#eceff4', muted: '#a9b4c7', line: '#4c566a', lineSoft: '#434c5e', codeFg: '#88c0d0', bubble: '#384354', accent: '#88c0d0', accentFg: '#1e222a', ok: '#a3be8c', warn: '#ebcb8b', danger: '#d79da3', dangerFg: '#0b111a' },
      lane: { plan: '#e7ba7d', build: '#a4c4f5', review: '#86d6c4', wait: '#c6c6c8', date: '#cfb7ff', remind: '#f0b2b9', done: '#b6c8a0' },
      fill: { plan: '#e6ac62', build: '#84b2f5', review: '#86d6c4', wait: '#c6c6c8', date: '#c7a9ff', remind: '#f08a94', done: '#a3be8c' },
      tint: { plan: '#464548', build: '#3d4758', review: '#394951', wait: '#424752', date: '#434559', remind: '#474450', done: '#40474c' },
      palette: ['#3b4252', '#bf616a', '#a3be8c', '#ebcb8b', '#81a1c1', '#b48ead', '#88c0d0', '#e5e9f0',
        '#8b97ad', '#bf616a', '#a3be8c', '#ebcb8b', '#81a1c1', '#b48ead', '#8fbcbb', '#ffffff'],
    },
    mocha: {
      label: 'Catppuccin Mocha', group: 'Dark', scheme: 'dark', on: '#0b111a',
      core: { bg: '#1e1e2e', side: '#181825', surface: '#28283d', code: '#161622', fg: '#dce3fa', muted: '#9ba1c4', line: '#3e4059', lineSoft: '#35374d', codeFg: '#89dceb', bubble: '#282c42', accent: '#89b4fa', accentFg: '#11111b', ok: '#a6e3a1', warn: '#f9e2af', danger: '#f38ba8', dangerFg: '#0b111a' },
      lane: { plan: '#fab387', build: '#89b4fa', review: '#7fe0cc', wait: '#b0b2c4', date: '#c7a9ff', remind: '#f38ba8', done: '#a6e3a1' },
      fill: { plan: '#fab387', build: '#89b4fa', review: '#7fe0cc', wait: '#b0b2c4', date: '#c7a9ff', remind: '#f38ba8', done: '#a6e3a1' },
      tint: { plan: '#3b313a', build: '#2c3249', review: '#2b3743', wait: '#313142', date: '#343049', remind: '#3a2c3e', done: '#30383d' },
      palette: ['#45475a', '#f38ba8', '#a6e3a1', '#f9e2af', '#89b4fa', '#cba6f7', '#94e2d5', '#cdd6f4',
        '#7f849c', '#f38ba8', '#a6e3a1', '#f9e2af', '#89b4fa', '#f5c2e7', '#94e2d5', '#f2f5ff'],
    },
    everforest: {
      label: 'Everforest', group: 'Dark', scheme: 'dark', on: '#0b111a',
      core: { bg: '#2b3339', side: '#232a2e', surface: '#343e45', code: '#22282c', fg: '#dfd7c3', muted: '#adb5a3', line: '#475258', lineSoft: '#3b454b', codeFg: '#83c092', bubble: '#374240', accent: '#a7c080', accentFg: '#1c221d', ok: '#a7c080', warn: '#dbbc7f', danger: '#e79293', dangerFg: '#0b111a' },
      lane: { plan: '#e8b474', build: '#96c0ea', review: '#74d0b4', wait: '#babeb5', date: '#caafff', remind: '#f2a9b4', done: '#afc489' },
      fill: { plan: '#e8a45c', build: '#86b8ea', review: '#74d0b4', wait: '#adb5a3', date: '#c7a9ff', remind: '#f2808c', done: '#a7c080' },
      tint: { plan: '#444441', build: '#394550', review: '#344749', wait: '#3e4549', date: '#404353', remind: '#454249', done: '#3c4643' },
      palette: ['#232a2e', '#ee8a8c', '#a7c080', '#dbbc7f', '#86b8ea', '#dba0c0', '#83c092', '#dfd7c3',
        '#a0aa9c', '#f5a0a2', '#b8d090', '#e8cc92', '#9cc8f2', '#e6b2ce', '#97d2a5', '#f5efdc'],
    },
    light: {
      label: 'VS Code Light', group: 'Light', scheme: 'light', on: '#ffffff',
      core: { bg: '#ffffff', side: '#f3f4f6', surface: '#ffffff', code: '#f6f8fa', fg: '#1f2328', muted: '#57606a', line: '#cfd6dd', lineSoft: '#d8dee4', codeFg: '#0550ae', bubble: '#edf4ff', accent: '#0969da', accentFg: '#ffffff', ok: '#1a7f37', warn: '#8b5d00', danger: '#cf222e', dangerFg: '#ffffff' },
      lane: { plan: '#9d4900', build: '#095dc2', review: '#0f6c64', wait: '#57606a', date: '#6239b8', remind: '#b81a3a', done: '#197030' },
      fill: { plan: '#a04a00', build: '#0969da', review: '#0f766e', wait: '#57606a', date: '#6239b8', remind: '#c01c3c', done: '#1a7f37' },
      tint: { plan: '#f2e7de', build: '#dfeaf7', review: '#e0eceb', wait: '#e9eaec', date: '#ebe5f6', remind: '#f6e1e5', done: '#e1ece4' },
      palette: ['#1f2328', '#cf222e', '#116329', '#7d4e00', '#0550ae', '#7a45d8', '#17747b', '#2f363d',
        '#57606a', '#a40e26', '#1a7f37', '#8f5f00', '#0969da', '#6639ba', '#17747b', '#0d1117'],
    },
    'catppuccin-latte': {
      label: 'Catppuccin Latte', group: 'Light', scheme: 'light', on: '#ffffff',
      core: { bg: '#eff1f5', side: '#e6e9ef', surface: '#dce0e8', code: '#e4e7ee', fg: '#2c3042', muted: '#555a70', line: '#bcc0cc', lineSoft: '#ccd0da', codeFg: '#0b54b8', bubble: '#dfe6f5', accent: '#1e66f5', accentFg: '#ffffff', ok: '#20711c', warn: '#8a5200', danger: '#be183a', dangerFg: '#ffffff' },
      lane: { plan: '#91430a', build: '#1950c5', review: '#0f645c', wait: '#555a70', date: '#6239b8', remind: '#ae1836', done: '#1b6719' },
      fill: { plan: '#a64a0a', build: '#1e66f5', review: '#0f766e', wait: '#555a70', date: '#6239b8', remind: '#c2183b', done: '#267d22' },
      tint: { plan: '#e3dad6', build: '#d3dcef', review: '#d2dfe1', wait: '#dbdde4', date: '#ddd9ed', remind: '#e7d5dc', done: '#d3dfd8' },
      palette: ['#2c3042', '#c2183b', '#267d22', '#8f5600', '#1a5be0', '#8233d6', '#0f6f78', '#3b3f54',
        '#555a70', '#a81433', '#1f6b1c', '#7d4b00', '#0b54b8', '#6d28bd', '#0c5f67', '#1a1d2b'],
    },
    'github-light': {
      label: 'GitHub Light', group: 'Light', scheme: 'light', on: '#ffffff',
      core: { bg: '#f6f8fa', side: '#eaeef2', surface: '#ffffff', code: '#eef2f6', fg: '#1f2328', muted: '#535c66', line: '#c7d0d9', lineSoft: '#d8dee4', codeFg: '#0550ae', bubble: '#e3effc', accent: '#0969da', accentFg: '#ffffff', ok: '#197a35', warn: '#8a5800', danger: '#c92a2a', dangerFg: '#ffffff' },
      lane: { plan: '#954700', build: '#0959ba', review: '#11666c', wait: '#5f5a68', date: '#6239b8', remind: '#b41939', done: '#196c2e' },
      fill: { plan: '#984800', build: '#0969da', review: '#11747a', wait: '#5f5a68', date: '#6239b8', remind: '#c01c3c', done: '#1a7f37' },
      tint: { plan: '#e9e1da', build: '#d7e3f2', review: '#d8e5e8', wait: '#e2e3e7', date: '#e3dff1', remind: '#eddbe1', done: '#d9e6df' },
      palette: ['#1f2328', '#c0202c', '#116329', '#7d4e00', '#0550ae', '#7a45d8', '#11696f', '#2f363d',
        '#57606a', '#a40e26', '#1a7032', '#855500', '#0860ca', '#6639ba', '#0e6268', '#0d1117'],
    },
    'vercel-light': {
      label: 'Vercel Light', group: 'Light', scheme: 'light', on: '#ffffff',
      core: { bg: '#fafafa', side: '#f0f0f0', surface: '#ffffff', code: '#f2f2f2', fg: '#171717', muted: '#595959', line: '#d4d4d4', lineSoft: '#e5e5e5', codeFg: '#0b57d0', bubble: '#ebebeb', accent: '#171717', accentFg: '#ffffff', ok: '#1c7a38', warn: '#8c5300', danger: '#c51d2a', dangerFg: '#ffffff' },
      lane: { plan: '#964800', build: '#0059c5', review: '#0d695f', wait: '#595959', date: '#6239b8', remind: '#b41837', done: '#196c31' },
      fill: { plan: '#964800', build: '#0061d5', review: '#0d7369', wait: '#595959', date: '#6239b8', remind: '#c0183a', done: '#1c7a38' },
      tint: { plan: '#ede3da', build: '#dae5f3', review: '#dbe7e6', wait: '#e5e5e5', date: '#e6e1f1', remind: '#f1dde1', done: '#dde8e0' },
      palette: ['#171717', '#c0182c', '#17692f', '#7f4b00', '#0057c2', '#7a35c4', '#0b685f', '#2e2e2e',
        '#595959', '#a31225', '#1c7a38', '#8c5300', '#0061d5', '#662aa8', '#0d7369', '#000000'],
    },
    'solarized-light': {
      label: 'Solarized Light', group: 'Light', scheme: 'light', on: '#ffffff',
      core: { bg: '#fdf6e3', side: '#f2ead4', surface: '#eee5cb', code: '#f3ebd6', fg: '#334247', muted: '#526064', line: '#d0c6ab', lineSoft: '#ded5bc', codeFg: '#145a8d', bubble: '#e3e8dc', accent: '#1b6ca8', accentFg: '#fdf6e3', ok: '#506b00', warn: '#815c00', danger: '#b82522', dangerFg: '#ffffff' },
      lane: { plan: '#8e4c0a', build: '#196096', review: '#17695f', wait: '#5e5a58', date: '#6239b8', remind: '#b01a3a', done: '#4c6700' },
      fill: { plan: '#94500a', build: '#1b6ca8', review: '#17756b', wait: '#5e5a58', date: '#6239b8', remind: '#b81c3c', done: '#506b00' },
      tint: { plan: '#efe0c7', build: '#dfe3d9', review: '#dfe4d2', wait: '#e8e2d1', date: '#e9dddd', remind: '#f3d9cd', done: '#e6e3c5' },
      palette: ['#334247', '#b3222a', '#4c6600', '#7c5700', '#1b6398', '#a0286c', '#156a62', '#2a373b',
        '#526064', '#96191f', '#435a00', '#6c4c00', '#145a8d', '#8a205c', '#105850', '#1c2629'],
    },
    paper: {
      label: 'Warm Paper', group: 'Light', scheme: 'light', on: '#ffffff',
      core: { bg: '#faf6ee', side: '#efe9dd', surface: '#fffdf8', code: '#f2ece0', fg: '#26221d', muted: '#635a4e', line: '#cbbda7', lineSoft: '#d6cbb9', codeFg: '#165196', bubble: '#e8eff7', accent: '#1a5fb4', accentFg: '#ffffff', ok: '#267338', warn: '#915500', danger: '#b82c21', dangerFg: '#ffffff' },
      lane: { plan: '#8c4c00', build: '#195bac', review: '#146763', wait: '#5f564a', date: '#6239b8', remind: '#af1f39', done: '#216933' },
      fill: { plan: '#925000', build: '#1a5fb4', review: '#146d69', wait: '#5f564a', date: '#6239b8', remind: '#b3203a', done: '#267338' },
      tint: { plan: '#ece0cf', build: '#dde2e5', review: '#dce3dc', wait: '#e6e1d9', date: '#e6dde7', remind: '#f0dad6', done: '#dee4d6' },
      palette: ['#26221d', '#b82c21', '#267338', '#945700', '#1a5fb4', '#7448a8', '#176e75', '#3a332b',
        '#635a4e', '#9c251c', '#215c2d', '#7d4900', '#165196', '#5e378c', '#12595f', '#14110e'],
    },
    kanagawa: {
      label: 'Kanagawa', group: 'Wa-Modern', scheme: 'dark', on: '#0b111a',
      core: { bg: '#1f1f28', side: '#181820', surface: '#2a2a37', code: '#16161d', fg: '#e3dec1', muted: '#a9a690', line: '#3f3f52', lineSoft: '#333344', codeFg: '#7fb4ca', bubble: '#2b3140', accent: '#7e9cd8', accentFg: '#14151c', ok: '#98bb6c', warn: '#e6c384', danger: '#e66e7c', dangerFg: '#0b111a' },
      lane: { plan: '#ffa066', build: '#86aaf0', review: '#74c4b4', wait: '#a9a690', date: '#c7a9ff', remind: '#f0858e', done: '#98bb6c' },
      fill: { plan: '#ffa066', build: '#86aaf0', review: '#74c4b4', wait: '#a9a690', date: '#c7a9ff', remind: '#f0707e', done: '#98bb6c' },
      tint: { plan: '#3c3030', build: '#2c3142', review: '#2a343a', wait: '#313136', date: '#353144', remind: '#3a2c35', done: '#2f3331' },
      palette: ['#181820', '#ec7480', '#98bb6c', '#e6c384', '#7e9cd8', '#ae94d2', '#7aa89f', '#e3dec1',
        '#9a988a', '#ff8a80', '#aacb80', '#f0d29a', '#9ab4ea', '#c4acdf', '#90beb4', '#f5f0d8'],
    },
    matcha: {
      label: 'Matcha', group: 'Wa-Modern', scheme: 'light', on: '#ffffff',
      core: { bg: '#f5f3e4', side: '#e8ead2', surface: '#fdfcf3', code: '#ecedd9', fg: '#26301f', muted: '#566048', line: '#c3c9a4', lineSoft: '#d8dcc0', codeFg: '#2c5c86', bubble: '#e0e9cc', accent: '#46692a', accentFg: '#ffffff', ok: '#3a6a24', warn: '#7e5600', danger: '#b32a2c', dangerFg: '#ffffff' },
      lane: { plan: '#8f480c', build: '#2c5c94', review: '#14655a', wait: '#5b5a56', date: '#6239b8', remind: '#a92729', done: '#446528' },
      fill: { plan: '#954a0c', build: '#2c5c94', review: '#14695e', wait: '#5f5e5a', date: '#6239b8', remind: '#b32a2c', done: '#46692a' },
      tint: { plan: '#e8ddc8', build: '#dbdfda', review: '#d8e1d2', wait: '#e1dfd2', date: '#e2dbde', remind: '#ebd8cc', done: '#dee1cc' },
      palette: ['#26301f', '#a8322c', '#3c6620', '#7a5400', '#2c5c94', '#7a4a90', '#1c6a5c', '#333d2b',
        '#5a6350', '#8c2620', '#31561a', '#684700', '#244e80', '#653c78', '#17594d', '#161c11'],
    },
    sakura: {
      label: 'Sakura', group: 'Wa-Modern', scheme: 'light', on: '#ffffff',
      core: { bg: '#fbf4f3', side: '#f3e5e5', surface: '#fffdfc', code: '#f5ebea', fg: '#2b2226', muted: '#67555c', line: '#d9bfc2', lineSoft: '#e8d5d6', codeFg: '#80284e', bubble: '#f6e0e3', accent: '#8c1d40', accentFg: '#ffffff', ok: '#33693a', warn: '#835300', danger: '#c01f3a', dangerFg: '#ffffff' },
      lane: { plan: '#934708', build: '#345a94', review: '#1a6566', wait: '#615a64', date: '#6239b8', remind: '#b01b36', done: '#49642f' },
      fill: { plan: '#964808', build: '#345a94', review: '#1c696a', wait: '#67606a', date: '#6239b8', remind: '#c01f3a', done: '#4a6630' },
      tint: { plan: '#edded4', build: '#e1e0e7', review: '#dee1e1', wait: '#e7e0e0', date: '#e7dceb', remind: '#f1d8da', done: '#e4e1da' },
      palette: ['#2b2226', '#a81e3c', '#3a6636', '#7e5000', '#345a94', '#80407c', '#1f686a', '#3a2f34',
        '#6a5860', '#8c1832', '#2f562c', '#6a4300', '#2a4c80', '#6a3466', '#195658', '#170f13'],
    },
    kissaten: {
      label: 'Kissaten', group: 'Wa-Modern', scheme: 'dark', on: '#0b111a',
      core: { bg: '#241a14', side: '#1b130e', surface: '#30241c', code: '#1a120d', fg: '#f2e6d0', muted: '#bda98f', line: '#53402f', lineSoft: '#413124', codeFg: '#e6bc78', bubble: '#22392e', accent: '#e0a84e', accentFg: '#1c130a', ok: '#84c090', warn: '#e6b35c', danger: '#f0706c', dangerFg: '#0b111a' },
      lane: { plan: '#e8994a', build: '#86aee0', review: '#5fbfa4', wait: '#b4aca4', date: '#c7a9ff', remind: '#f0827e', done: '#94ba78' },
      fill: { plan: '#e8994a', build: '#86aee0', review: '#5fbfa4', wait: '#b4aca4', date: '#c7a9ff', remind: '#f0706c', done: '#94ba78' },
      tint: { plan: '#3d2b1b', build: '#312d2f', review: '#2c2f27', wait: '#372d27', date: '#392d33', remind: '#3f2822', done: '#332f21' },
      palette: ['#1a120d', '#ee8078', '#9cbf82', '#e6b35c', '#86aee0', '#d0a0c0', '#72bfa8', '#f2e6d0',
        '#a8957e', '#f8968c', '#b0d096', '#f2c678', '#9cc0ee', '#deb4d0', '#8ad0ba', '#fdf6e8'],
    },
    kawaii: {
      label: 'Kawaii', group: 'Wa-Modern', scheme: 'light', on: '#4a2140',
      core: { bg: '#fff5f8', side: '#fde8f0', surface: '#ffffff', code: '#f8eefb', fg: '#4a2140', muted: '#7a4c6c', line: '#ecc4d6', lineSoft: '#f5dbe6', codeFg: '#6a3dac', bubble: '#efe6fd', accent: '#8447b8', accentFg: '#ffffff', ok: '#1c7050', warn: '#8a5200', danger: '#c01f48', dangerFg: '#ffffff' },
      lane: { plan: '#964910', build: '#3858ac', review: '#146862', wait: '#70556a', date: '#6239b8', remind: '#b01b44', done: '#4a6616' },
      fill: { plan: '#ffc49c', build: '#aeccff', review: '#a0e6d4', wait: '#e2d6de', date: '#dcb8ff', remind: '#ff9fb6', done: '#cfe6a0' },
      tint: { plan: '#ffe4d8', build: '#e3e7fa', review: '#def0eb', wait: '#f5eaef', date: '#f3e0fa', remind: '#ffd7e1', done: '#eef0d9' },
      palette: ['#4a2140', '#b81c4a', '#1a6e50', '#855000', '#3f5cb0', '#8a3fb0', '#176b72', '#5a2c4e',
        '#7a4c6c', '#9c1840', '#155c43', '#724400', '#344e9c', '#74339a', '#125a60', '#331329'],
    },
    dopagaki: {
      label: 'Dopagaki', group: 'Wa-Modern', scheme: 'dark', on: '#0b111a',
      core: { bg: '#0d1324', side: '#090d18', surface: '#151f38', code: '#070a14', fg: '#eef4ff', muted: '#9cb3d9', line: '#2a3d66', lineSoft: '#1f2e4f', codeFg: '#5ef2ff', bubble: '#1a2750', accent: '#00d8f5', accentFg: '#04121b', ok: '#22f5a5', warn: '#ffd047', danger: '#ff4f7a', dangerFg: '#0b111a' },
      lane: { plan: '#e0a16b', build: '#7eb0ef', review: '#5cc3d4', wait: '#a3aec8', date: '#c7a9ff', remind: '#ff6b81', done: '#22f5a5' },
      fill: { plan: '#e0a16b', build: '#7eb0ef', review: '#5cc3d4', wait: '#a3aec8', date: '#c7a9ff', remind: '#ff6b81', done: '#22f5a5' },
      tint: { plan: '#28252d', build: '#1c273e', review: '#172a3b', wait: '#212739', date: '#252740', remind: '#2c1e30', done: '#103035' },
      palette: ['#090d18', '#ff4f7a', '#22f5a5', '#ffd047', '#5ea8ff', '#d58cff', '#2ef2ff', '#eef4ff',
        '#6d82a8', '#ff7a9c', '#5affbe', '#ffe078', '#87c2ff', '#e4b3ff', '#72f7ff', '#ffffff'],
    },
  };

  /* Preserved for users who already had vscode-dark stored in v0.6.0. */
  const STORED_ONLY = {
    'vscode-dark': {
      label: 'VS Code Dark', group: 'Dark', scheme: 'dark', on: '#0b111a',
      core: { bg: '#1f1f1f', side: '#181818', surface: '#282828', code: '#171717', fg: '#dedede', muted: '#9e9e9e', line: '#3a3a3a', lineSoft: '#323232', codeFg: '#6cb6ff', bubble: '#232d3b', accent: '#0078d4', accentFg: '#ffffff', ok: '#3fb950', warn: '#cca700', danger: '#f14c4c', dangerFg: '#ffffff' },
      lane: CATALOG['cursor-dark'].lane,
      fill: CATALOG['cursor-dark'].fill,
      tint: CATALOG['cursor-dark'].tint,
      palette: ['#181818', '#f14c4c', '#23d18b', '#e5c07b', '#3794ff', '#c586c0', '#29b8db', '#dedede',
        '#808080', '#ff6b6b', '#4ec9b0', '#dcdcaa', '#6cb6ff', '#d670d6', '#4fc1ff', '#f2f2f2'],
    },
  };

  const ALIASES = {
    dark: 'cursor-dark',
    black: 'cursor-dark',
    solarized: 'navy',
    'tokyo-night': 'tokyo',
    'slate-navy': 'navy',
    'catppuccin-mocha': 'mocha',
    'vscode-light': 'light',
    'warm-paper': 'paper',
  };

  const own = (obj, key) => Object.prototype.hasOwnProperty.call(obj, key);
  const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const mix = (a, b, t) => {
    const y = rgb(b);
    return '#' + rgb(a).map((v, i) => Math.round(v + (y[i] - v) * t).toString(16).padStart(2, '0')).join('');
  };
  const fade = (h, a) => `rgba(${rgb(h).join(', ')}, ${a})`;

  function entry(id) {
    if (own(CATALOG, id)) return CATALOG[id];
    if (own(STORED_ONLY, id)) return STORED_ONLY[id];
    return null;
  }

  function resolve(raw, fallback = 'cursor-dark') {
    const id = String(raw ?? '').trim().toLowerCase();
    if (own(CATALOG, id) || own(STORED_ONLY, id)) return id;
    if (own(ALIASES, id)) return ALIASES[id];
    return fallback;
  }

  function isLight(id) {
    const t = entry(resolve(id));
    return Boolean(t && t.scheme === 'light');
  }

  function toDeckTheme(t) {
    const c = t.core;
    const light = t.scheme === 'light';
    return {
      label: t.label,
      ...(light ? { colorScheme: 'light', muted: '78%', dim: '.78', c8bg: mix(c.bg, c.fg, 0.09) } : {}),
      surfaceSide: c.side,
      surfacePane: c.bg,
      surfaceElevated: c.surface,
      surfaceCode: c.code,
      frame: c.side,
      line: c.line,
      borderSubtle: c.lineSoft,
      mutedFg: c.muted,
      codeFg: c.codeFg,
      bubbleUser: c.bubble,
      accent: c.accent,
      accentFg: c.accentFg,
      ok: c.ok,
      warn: c.warn,
      danger: c.danger,
      dangerFg: c.dangerFg,
      approval: c.warn,
      background: c.bg,
      foreground: c.fg,
      cursor: c.fg,
      cursorText: c.bg,
      selectionBackground: mix(c.bg, c.accent, light ? 0.22 : 0.34),
      selectionForeground: light ? c.fg : '#ffffff',
      palette: t.palette,
    };
  }

  /* Shared lane, pill, and surface variables for TaskBoard and Foundry. */
  function pageVars(rawId) {
    const id = resolve(rawId);
    const t = entry(id);
    const c = t.core;
    const l = t.lane;
    const f = t.fill;
    const light = t.scheme === 'light';
    const raise = light ? c.side : mix(c.surface, c.fg, 0.03);
    const hover = mix(c.surface, c.fg, 0.1);
    const vars = {
      bg: c.bg,
      side: c.side,
      surface: c.surface,
      'surface-2': raise,
      'surface-hover': hover,
      code: c.code,
      fg: c.fg,
      muted: c.muted,
      line: c.line,
      'line-soft': c.lineSoft,
      'code-fg': c.codeFg,
      accent: c.accent,
      'accent-fg': c.accentFg,
      'accent-soft': fade(c.accent, 0.14),
      ok: c.ok,
      warn: c.warn,
      danger: id === 'dopagaki' ? '#ff6488' : c.danger,
      'danger-fg': c.dangerFg,
      'on-fill': t.on,
      'chip-ink': light ? '#ffffff' : t.on,
      'lane-plan': l.plan,
      'lane-build': l.build,
      'lane-review': l.review,
      'lane-wait': l.wait,
      'lane-date': l.date,
      'lane-remind': l.remind,
      'lane-done': l.done,
      'fill-plan': f.plan,
      'fill-build': f.build,
      'fill-review': f.review,
      'fill-wait': f.wait,
      'fill-date': f.date,
      'fill-remind': f.remind,
      'fill-done': f.done,
      'tint-plan': t.tint.plan,
      'tint-build': t.tint.build,
      'tint-review': t.tint.review,
      'tint-wait': t.tint.wait,
      'tint-date': t.tint.date,
      'tint-remind': t.tint.remind,
      'tint-done': t.tint.done,
      'pill-open': f.remind,
      'pill-doing': f.build,
      'pill-wait': f.wait,
      'pill-review': f.review,
      'pill-done': f.done,
      'pill-ink': t.on,
      'late-ink': l.remind,
      'shadow-card': `0 1px 2px rgba(0, 0, 0, ${light ? 0.06 : 0.28})`,
      'shadow-hover': `0 4px 12px rgba(0, 0, 0, ${light ? 0.1 : 0.36})`,
      'shadow-drawer': `-10px 0 32px rgba(0, 0, 0, ${light ? 0.14 : 0.5})`,
      backdrop: fade(light ? c.fg : '#000000', light ? 0.3 : 0.6),
      shine: `rgba(255, 255, 255, ${light ? 0.18 : 0.3})`,
      'live-band': fade(c.muted, 0.06),
      'live-done-bg': fade(l.done, 0.05),
      'live-line': mix(c.line, c.muted, 0.5),
    };
    return Object.fromEntries(Object.entries(vars).map(([k, v]) => [`--${k}`, v]));
  }

  const painted = new WeakMap();
  function applyVars(el, vars) {
    for (const k of painted.get(el) || []) if (!own(vars, k)) el.style.removeProperty(k);
    for (const [k, v] of Object.entries(vars)) el.style.setProperty(k, v);
    painted.set(el, Object.keys(vars));
  }

  function appendNode(parent, child) {
    if (typeof parent.appendChild === 'function') parent.appendChild(child);
    else if (typeof parent.append === 'function') parent.append(child);
  }

  function fillSelect(select, value) {
    const groups = GROUPS.map(group => {
      const g = document.createElement('optgroup');
      g.label = group;
      for (const [id, t] of Object.entries(CATALOG)) {
        if (t.group !== group) continue;
        const o = document.createElement('option');
        o.value = id;
        o.textContent = t.label;
        appendNode(g, o);
      }
      return g;
    });
    if (value && own(STORED_ONLY, value)) {
      const g = document.createElement('optgroup');
      g.label = 'Stored';
      const o = document.createElement('option');
      o.value = value;
      o.textContent = STORED_ONLY[value].label;
      appendNode(g, o);
      groups.push(g);
    }
    if (typeof select.replaceChildren === 'function') {
      select.replaceChildren(...groups);
    } else {
      if (Array.isArray(select.children)) select.children.length = 0;
      for (const g of groups) appendNode(select, g);
    }
    select.value = resolve(value);
  }

  return { GROUPS, CATALOG, STORED_ONLY, ALIASES, entry, resolve, isLight, toDeckTheme, pageVars, applyVars, fillSelect };
})();

const THEMES = Object.fromEntries(
  Object.entries(RoomThemes.CATALOG).map(([id, t]) => [id, RoomThemes.toDeckTheme(t)])
);
const LEGACY_THEMES = { ...RoomThemes.ALIASES };

function resolveThemeName(name) {
  return RoomThemes.resolve(name, 'cursor-dark');
}

function currentTheme() {
  try {
    const param = typeof location !== 'undefined' ? new URLSearchParams(location.search).get('theme') : null;
    if (param) {
      const clean = String(param).trim().toLowerCase();
      if (Object.prototype.hasOwnProperty.call(RoomThemes.CATALOG, clean)
        || Object.prototype.hasOwnProperty.call(RoomThemes.STORED_ONLY, clean)
        || Object.prototype.hasOwnProperty.call(LEGACY_THEMES, clean)) {
        return resolveThemeName(clean);
      }
    }
    const saved = typeof localStorage !== 'undefined' ? localStorage.getItem('theme') : null;
    return resolveThemeName(saved);
  } catch {
    return 'cursor-dark';
  }
}

function applyTheme(name, target = document.documentElement) {
  const resolved = resolveThemeName(name);
  const entry = RoomThemes.entry(resolved) || RoomThemes.CATALOG['cursor-dark'];
  const t = RoomThemes.toDeckTheme(entry);
  const isLight = t.colorScheme === 'light';
  const vars = {
    '--bg': t.background,
    '--fg': t.foreground,
    '--cursor': t.cursor,
    '--cursor-text': t.cursorText,
    '--sel-bg': t.selectionBackground,
    '--sel-fg': t.selectionForeground,
    '--muted-mix': t.muted || '68%',
    '--dim': t.dim || '.72',
    '--bubble-mix': isLight ? '14%' : '20%',
    '--code-fg': t.codeFg || (isLight ? '#0550ae' : '#79c0ff'),
    '--accent': t.accent || '#2563eb',
    '--accent-fg': t.accentFg || '#ffffff',
    '--ok': t.ok || '#3fb950',
    '--warn': t.warn || '#d29922',
    '--danger': t.danger || '#e5534b',
    '--danger-fg': t.dangerFg || '#ffffff',
    '--approval': t.approval || '#e3b341',
  };
  const optional = {
    '--frame-x': t.frame,
    '--line-x': t.line,
    '--c8bg': t.c8bg,
    '--surface-side-x': t.surfaceSide,
    '--surface-pane-x': t.surfacePane,
    '--surface-elevated-x': t.surfaceElevated,
    '--surface-code-x': t.surfaceCode,
    '--muted-x': t.mutedFg,
    '--border-subtle-x': t.borderSubtle,
    '--bubble-user-x': t.bubbleUser,
  };
  for (const [k, v] of Object.entries(optional)) {
    if (v) vars[k] = v;
    else target.style.removeProperty(k);
  }
  t.palette.forEach((c, i) => { vars[`--c${i}`] = c; });
  for (const [k, v] of Object.entries(vars)) target.style.setProperty(k, v);
  if (target === document.documentElement) {
    document.documentElement.style.colorScheme = isLight ? 'light' : 'dark';
    if (typeof document.querySelector === 'function') {
      const meta = document.querySelector('meta[name="theme-color"]');
      if (meta && typeof meta.setAttribute === 'function') meta.setAttribute('content', t.surfaceSide || t.background);
    }
    if (typeof RoomThemes.applyVars === 'function') {
      // Keep shared page variables synced for pages using board/foundry tokens.
      const pv = RoomThemes.pageVars(resolved);
      for (const [k, v] of Object.entries(pv)) {
        if (!Object.prototype.hasOwnProperty.call(vars, k)) target.style.setProperty(k, v);
      }
    }
  }
}

applyTheme(currentTheme());
addEventListener('storage', e => { if (e.key === 'theme') applyTheme(currentTheme()); });
