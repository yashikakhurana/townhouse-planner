#!/usr/bin/env python3
"""Open each realtor.ca listing in a real browser and write lines for the tracker's Sync box.

Setup (once):   pip install playwright && playwright install chromium
Use:
  1. In the tracker: Sync from realtor.ca -> "Show my data as JSON", copy it into homes.json
  2. python3 sync_listings.py homes.json
  3. Open sync_out.txt, copy everything, paste into Sync from realtor.ca, press Review changes.

A browser window opens (realtor.ca often blocks hidden browsers). If a "verify you are human"
page appears, solve it in the window and press Enter in the terminal. The login/cookies are
kept in ./.rc-profile so you usually only do this once.
"""
import argparse, base64, json, re, sys, time
from playwright.sync_api import sync_playwright

def token(url, title, text):
    rec = {"u": url, "t": title, "x": text[:14000]}
    return "TTRK1:" + base64.b64encode(json.dumps(rec, ensure_ascii=False).encode("utf-8")).decode()

def blocked(text):
    return bool(re.search(r"verify you are (a )?human|incapsula|access denied|unusual traffic", text[:1500], re.I))

def collect(todo, headless=False, delay=4.0, progress=None, interactive=True):
    """Open each home's link in a real browser. Returns (token_lines, failed_addresses)."""
    lines, failed = [], []
    def say(i, msg):
        if progress: progress(i, len(todo), msg)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context("./.rc-profile", headless=headless, viewport={"width": 1280, "height": 900})
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        for i, h in enumerate(todo, 1):
            print(f"[{i}/{len(todo)}] {h.get('addr')}")
            say(i - 1, h.get("addr"))
            try:
                page.goto(h["url"], wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(3500)
                text = page.inner_text("body")
                if blocked(text) and not headless:
                    if interactive:
                        input("  Page asks for verification. Solve it in the browser, then press Enter here... ")
                    else:
                        say(i - 1, "Waiting for you to verify in the browser window: " + str(h.get("addr")))
                        for _ in range(45):
                            page.wait_for_timeout(2000); text = page.inner_text("body")
                            if not blocked(text): break
                    page.wait_for_timeout(2000); text = page.inner_text("body")
                if blocked(text) or len(text) < 200:
                    print("  could not read this page"); failed.append(h.get("addr")); continue
                lines.append(token(page.url, page.title(), text))
            except Exception as e:
                print("  error:", str(e)[:100]); failed.append(h.get("addr"))
            time.sleep(delay)
        ctx.close()
    return lines, failed

def pick(homes, any_url=False, include_done=False):
    todo = []
    for h in homes:
        u = (h.get("url") or "").strip()
        if h.get("col") == "done" and not include_done: continue
        if not u: print("skip (no saved link):", h.get("addr")); continue
        if not any_url and not u.startswith("https://www.realtor.ca/"): print("skip (not realtor.ca):", h.get("addr")); continue
        todo.append(h)
    return todo

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("homes_json")
    ap.add_argument("-o", "--out", default="sync_out.txt")
    ap.add_argument("--headless", action="store_true", help="hidden browser (often blocked by realtor.ca)")
    ap.add_argument("--include-done", action="store_true", help="also check Sold or passed tiles")
    ap.add_argument("--any-url", action="store_true", help="testing: allow non realtor.ca links")
    ap.add_argument("--delay", type=float, default=4.0, help="seconds between pages")
    a = ap.parse_args()
    homes = json.load(open(a.homes_json, encoding="utf-8"))
    todo = pick(homes, a.any_url, a.include_done)
    if not todo: sys.exit("No homes with a saved realtor.ca link. Add the link in each tile's panel first.")
    lines, failed = collect(todo, a.headless, a.delay)
    open(a.out, "w", encoding="utf-8").write("\n".join(lines) + ("\n" if lines else ""))
    print(f"\nWrote {len(lines)} listing(s) to {a.out}." + (f" Could not read: {', '.join(failed)}" if failed else ""))
    print("Next: copy the file's contents into the tracker's Sync from realtor.ca box.")

if __name__ == "__main__":
    main()
