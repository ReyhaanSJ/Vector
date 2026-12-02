"""Opens VECTOR Remote in a pretend iPhone (Playwright) against a pretend computer, then checks
that taps, scrolling, keys, asking and Allow all reached the computer. Run by CI:

    npm install playwright@1.63.0 && npx playwright install chromium
    python tests/phone/run.py [folder for screenshots]
"""
import io
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1])]

from PIL import Image, ImageDraw  # noqa: E402
from test_remote import FakeBridge, FakeDesktop  # noqa: E402

from vector.remote import Remote  # noqa: E402

desk = Image.new("RGB", (1920, 1080), (40, 70, 110))
draw = ImageDraw.Draw(desk)
for i in range(0, 1920, 160):
    draw.rectangle((i + 40, 60, i + 120, 140), fill=(230, 237, 243))
bar = Image.open(HERE.parents[1] / "docs" / "images" / "summon-bar.png").convert("RGB")
bar.thumbnail((900, 600))
desk.paste(bar, ((1920 - bar.width) // 2, 220))
buf = io.BytesIO()
desk.save(buf, "JPEG", quality=70)
JPEG = buf.getvalue()


class Desk(FakeDesktop):
    copied = "hello from the computer"
    mouse = (0.25, 0.5)

    def screenshot(self, max_width, quality):
        return JPEG, {"mouse_x": self.mouse[0], "mouse_y": self.mouse[1]}

    def move(self, x, y):
        super().move(x, y)
        self.mouse = (x / 1920, y / 1080)


class Bridge(FakeBridge):
    def ask(self, text):
        super().ask(text)
        state = self.state

        def finish(ok):
            time.sleep(0.3)
            state.finished("Closed the calculator." if ok else "Okay, I left it open.")

        def run():
            state.started(text)
            time.sleep(0.3)
            state.step("Open app: calculator")
            time.sleep(0.2)
            state.ask("Needs your OK", "close_app(name='calculator')",
                      lambda ok: threading.Thread(target=finish, args=(ok,)).start())

        threading.Thread(target=run).start()


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else HERE / "screenshots")
    out.mkdir(parents=True, exist_ok=True)
    server = Remote(Bridge(), "test-key-" + "x" * 34, port=0, host="127.0.0.1", desktop=Desk())
    assert server.start()
    try:
        url = f"http://127.0.0.1:{server.port}/?k={server.key}"
        result = subprocess.run(["node", str(HERE / "check.js"), url, str(out)], capture_output=True,
                                text=True, timeout=120, env=dict(os.environ))
        print(result.stdout, result.stderr)
        assert result.returncode == 0, "the phone check crashed"
        seen = json.loads(result.stdout.strip().splitlines()[-1])
        assert seen["errors"] == [], seen["errors"]
        did = server.desktop.did
        assert did[0] == ("click", 480, 540, "left", 1), did     # the tap landed where the finger was
        assert seen["zoomText"].startswith(("2", "3", "4", "5")), seen  # pinching zoomed in
        clicks = [d for d in did if d[0] == "click"]
        want = (seen["zoomedTap"]["x"] * 1920, seen["zoomedTap"]["y"] * 1080)
        assert len(clicks) == 3 and abs(clicks[1][1] - want[0]) <= 3 and abs(clicks[1][2] - want[1]) <= 3, \
            (clicks, want)                                        # zoomed in, taps still land right
        assert 0.3 < seen["zoomedTap"]["x"] < 0.5, seen          # (and it really was zoomed)
        assert seen["zoomGone"], seen
        assert ("keys", ["ctrl", "c"]) in did or ("keys", ["command", "c"]) in did, did
        assert seen["clip"] == "hello from the computer", seen
        moves = [d for d in did if d[0] == "move"]
        assert moves and abs(moves[-1][1] - 787) <= 10 and moves[-1][2] == 540, moves  # 0.25 -> 0.41
        assert clicks[2][1:3] == moves[-1][1:3], (clicks, moves)   # the trackpad tap clicked there
        assert any(d[0] == "scroll" and d[1] < 0 for d in did), did  # dragging up scrolls down
        assert ("keys", ["enter"]) in did, did
        assert server.bridge.asked == ["close calculator"]
        assert server.bridge.state.reply == "Closed the calculator."  # Allow was pressed
    finally:
        server.stop()
    print("VECTOR Remote works in a pretend iPhone. Screenshots:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
