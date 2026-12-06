import html
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

STATIC_DIR = Path(__file__).resolve().parents[1] / "roomdeck" / "static"
CHROME = shutil.which("google-chrome") or shutil.which("chromium")


def fixture_html() -> str:
    raw = (STATIC_DIR / "index.html").read_text(encoding="utf-8").replace('"static/', f'"{STATIC_DIR.as_uri()}/')
    asset = (STATIC_DIR / "deck.js").read_text(encoding="utf-8").removesuffix("deck.init();\n")
    start = raw.index('<script src=', raw.index('themes.js'))
    end = raw.index("</script>", start) + len("</script>")
    setup = """
deck.init();
const pane = deck.active;
if (!isMobile()) {
  const right = deck.split(pane, 'right');
  deck.root.a.el.style.flex = '0 0 260px';
  right.room = 'main';
  right.applyFont();
  deck.setActive(pane);
}
pane.showMenu();
deck.rooms = [
  {name: 'main', room: true, state: 'working'},
  {name: 'room-1', room: true, label: 'Sample Room with Long Descriptive Name', state: 'input'},
];
renderUsage({agents: [
  {name: 'Claude', account: 'main', windows: [{win: '5h', pct: 40, reset: Date.now() / 1000 + 3600}, {win: '7d', pct: 25, reset: Date.now() / 1000 + 86400}]},
  {name: 'Codex', account: 'sub', windows: [{win: '5h', pct: 15, reset: Date.now() / 1000 + 5400}]},
  {name: 'Grok', account: 'extra', windows: [{win: '5h', pct: 60, reset: Date.now() / 1000 + 1800}]},
]});
renderLoad({cpu: 12, memory: 45, diskFreeGb: 55});
deck.renderRoomView(new Set(['main']), Object.fromEntries(deck.rooms.map(r => [r.name, r])));
"""
    return raw[:start] + "<script>" + asset + "\n" + setup + "</script>" + raw[end:]


class SideFontSizeUnitTests(unittest.TestCase):
    def test_controls_present_in_view_bar(self):
        index = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="side-fs-down"', index)
        self.assertIn('id="side-fs-val"', index)
        self.assertIn('id="side-fs-up"', index)


@unittest.skipUnless(CHROME, "browser verification requires Chrome or Chromium")
class SideFontSizeBrowserTests(unittest.TestCase):
    def test_side_scaling_and_pane_isolation(self):
        script = """
const result = {};
const side = document.getElementById('side');
const item = document.querySelector('#side .view .item');
const secTitle = document.querySelector('#side .sec-title');
const screen = document.querySelector('.pane .screen');
const down = document.getElementById('side-fs-down');
const up = document.getElementById('side-fs-up');
const val = document.getElementById('side-fs-val');
const view = document.getElementById('view');
const theme = document.getElementById('theme-select');
const sound = document.getElementById('sound-toggle');

const paneBefore = {
  fs: deck.active.fontSize(),
  computed: parseFloat(getComputedStyle(screen).fontSize),
};
const itemBefore = parseFloat(getComputedStyle(item).fontSize);
const titleBefore = parseFloat(getComputedStyle(secTitle).fontSize);

up.click();
up.click();
const itemAfterUp = parseFloat(getComputedStyle(item).fontSize);
const titleAfterUp = parseFloat(getComputedStyle(secTitle).fontSize);
const paneAfterUp = {
  fs: deck.active.fontSize(),
  computed: parseFloat(getComputedStyle(screen).fontSize),
};

const paneBtnFsBefore = parseFloat(getComputedStyle(document.getElementById('fs-down')).fontSize);
for (let i = 0; i < 20; i++) up.click();
const maxVal = val.textContent;
const paneBtnFsAfter = parseFloat(getComputedStyle(document.getElementById('fs-down')).fontSize);
const sideRect = side.getBoundingClientRect();
const themeRect = theme.getBoundingClientRect();
const soundRect = sound.getBoundingClientRect();
const middleH = document.getElementById('middle').getBoundingClientRect().height;
const trk = document.querySelector('#usage .trk');
const trkW = trk ? trk.getBoundingClientRect().width : 0;

for (let i = 0; i < 20; i++) down.click();
const minVal = val.textContent;

result.ok = Boolean(
  itemAfterUp > itemBefore &&
  titleAfterUp > titleBefore &&
  paneBefore.fs === paneAfterUp.fs &&
  paneBefore.computed === paneAfterUp.computed &&
  paneBtnFsBefore === paneBtnFsAfter &&
  maxVal === '22' &&
  minVal === '10' &&
  middleH >= 100 &&
  trkW >= 24 &&
  themeRect.right <= sideRect.right + 1 &&
  soundRect.right <= sideRect.right + 1 &&
  view.getBoundingClientRect().bottom <= sideRect.bottom + 1
);
result.stored = localStorage.getItem('side-font');
document.body.dataset.sideFontResult = JSON.stringify(result);
"""
        with tempfile.TemporaryDirectory() as directory:
            page = Path(directory) / "side_font.html"
            page.write_text(fixture_html().replace("</body>", f"<script>{script}</script></body>"), encoding="utf-8")
            proc = subprocess.run(
                [
                    CHROME,
                    "--headless",
                    "--disable-gpu",
                    "--no-first-run",
                    "--disable-background-networking",
                    f"--user-data-dir={directory}/profile",
                    "--window-size=1280,800",
                    "--dump-dom",
                    page.as_uri(),
                ],
                capture_output=True,
                text=True,
                timeout=30,
                check=True,
            )
            marker = 'data-side-font-result="'
            self.assertIn(marker, proc.stdout)
            raw_json = html.unescape(proc.stdout.split(marker, 1)[1].split('"', 1)[0])
            data = json.loads(raw_json)
            self.assertTrue(data["ok"], f"unexpected browser result: {data}")
            self.assertEqual(data["stored"], "10")


if __name__ == "__main__":
    unittest.main()
