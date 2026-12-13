import json
import subprocess
from pathlib import Path

DISPLAY_JS = Path(__file__).resolve().parents[1] / "roomdeck" / "static" / "display.js"


def _run_display(expr: str):
    src = DISPLAY_JS.read_text(encoding="utf-8")
    script = f"""
import vm from 'node:vm';
const ctx = vm.createContext({{ document: {{}} }});
vm.runInContext({json.dumps(src)}, ctx);
process.stdout.write(JSON.stringify(vm.runInContext({json.dumps(expr)}, ctx)));
"""
    res = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def test_trim_url_end_strips_trailing_punctuation():
    assert _run_display('trimUrlEnd("https://github.com/SeBoone-ai/roomdeck。")') == "https://github.com/SeBoone-ai/roomdeck"
    assert _run_display('trimUrlEnd("https://example.com/a(b)")') == "https://example.com/a(b)"
    assert _run_display('trimUrlEnd("https://example.com/a)")') == "https://example.com/a"


def test_cell_width_handles_ascii_and_cjk():
    assert _run_display('[cellWidth("A"), cellWidth("あ")]') == [1, 2]
