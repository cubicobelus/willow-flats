"""Smoke test: every page loads at desktop and phone size with no page errors and no failed requests;
the phone context (touch, no mouse) shows the phone card and does not start the game, the desktop one does not show it.

Run from the repo root:  python tests/smoke.py
Needs: pip install playwright (drives the installed Microsoft Edge; no browser download).
Passing prints "smoke: all N checks passed" and exits 0.
"""
import functools, http.server, os, sys, threading
from playwright.sync_api import sync_playwright

PAGES = ["index.html"]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZES = {"desktop": dict(viewport={"width": 1280, "height": 720}),
         "phone": dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def screen_checks(page, size):
    """Phone (no mouse or trackpad) gets only the phone card and never starts the game; a computer never sees it."""
    bad = []
    card = page.locator("#phoneScreen")
    shown = card.is_visible()
    frames = page.evaluate("document.getElementById('phoneScreen').dataset.frames")
    # the clock reads 06:00 in the markup; the game loop rewrites it (08:00 at the start) as soon as it runs
    clock = page.evaluate("document.getElementById('sTime').textContent.trim()")
    if size == "phone":
        if not shown: bad.append("phone card is not visible")
        for sel in ("header", ".gamerow", "#intro", "#speed", ".toolcol", "#map"):
            if page.locator(sel).first.is_visible(): bad.append(f"{sel} is visible on a phone")
        if not page.locator("#phoneShare").is_visible(): bad.append("no share button")
        if clock != "06:00": bad.append(f"game loop ran on a phone (clock shows {clock!r})")
        if not frames or int(frames) < 5: bad.append(f"attract mode is not drawing (frames={frames})")
        page.wait_for_timeout(500)
        if int(page.evaluate("document.getElementById('phoneScreen').dataset.frames")) <= int(frames):
            bad.append("attract mode stopped moving")
    else:
        if shown: bad.append("phone card shown on a computer")
        if clock == "06:00": bad.append("game loop did not start on a computer")
        if not page.locator("#intro").is_visible(): bad.append("intro is not showing on a computer")
    return bad


def main():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}/"
    failures, checks = [], 0
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        for page_name in PAGES:
            for size, opts in SIZES.items():
                checks += 1
                ctx = browser.new_context(**opts)
                page = ctx.new_page()
                problems = []
                page.on("pageerror", lambda e: problems.append(f"page error: {e}"))
                page.on("console", lambda m: problems.append(f"console error: {m.text}") if m.type == "error" else None)
                page.on("requestfailed", lambda r: problems.append(f"failed request: {r.url}"))
                page.on("response", lambda r: problems.append(f"HTTP {r.status}: {r.url}") if r.status >= 400 else None)
                page.goto(base + page_name, wait_until="load")
                page.wait_for_timeout(2500)
                if not page.title():
                    problems.append("page has no title")
                for msg in problems:
                    failures.append(f"{page_name} ({size}): {msg}")
                checks += 1
                for msg in screen_checks(page, size):
                    failures.append(f"{page_name} ({size}): {msg}")
                ctx.close()
        # ?phone forces the phone card on a computer (no touch, mouse present); this also goes through the old
        # address, city_planner.html, which must forward to the game and keep the ?phone
        ctx = browser.new_context(viewport={"width": 1280, "height": 720})
        page = ctx.new_page()
        checks += 1
        page.goto(base + "city_planner.html?phone", wait_until="load")
        page.wait_for_timeout(800)
        if not page.url.endswith("/?phone"):
            failures.append(f"city_planner.html does not forward to the game (ended at {page.url})")
        if not page.locator("#phoneScreen").is_visible() or page.locator("#intro").is_visible():
            failures.append("?phone does not force the phone card on a computer")
        ctx.close()
        browser.close()
    srv.shutdown()
    if failures:
        print("\n".join(failures))
        print(f"smoke: {len(failures)} problem(s) in {checks} checks")
        sys.exit(1)
    print(f"smoke: all {checks} checks passed")


if __name__ == "__main__":
    main()
