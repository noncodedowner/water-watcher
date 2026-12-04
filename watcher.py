"""Water Watcher: GitHub Actions par chalne wala 24x7 chowkidaar.

Page kholta hai (asli browser se, kyunki numbers JavaScript se aate hain),
chuni hui jagah ka number padhta hai aur limit cross hone par ntfy se
phone par notification bhejta hai.
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

URL = os.environ.get("TARGET_URL", "").strip()
LABEL = os.environ.get("WATCH_LABEL", "").strip().lower()
LIMIT = float(os.environ.get("LIMIT", "1000") or "1000")
DIRECTION = (os.environ.get("DIRECTION", "up") or "up").strip().lower()
TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
MODE = os.environ.get("MODE", "run")
STATE_FILE = Path("state.json")

JS = r"""() => {
  const skip = new Set(['SCRIPT','STYLE','TITLE','HEAD','HTML','META','LINK','NOSCRIPT']);
  const out = [];
  document.querySelectorAll('*').forEach(el => {
    if (skip.has(el.tagName.toUpperCase()) || el.children.length) return;
    const t = (el.textContent || '').trim();
    if (!/^-?\d[\d,]*(\.\d+)?$/.test(t)) return;
    const label = el.id || el.getAttribute('data-id') || el.getAttribute('name') || el.getAttribute('title') || '';
    out.push({label: label, value: parseFloat(t.replace(/,/g, ''))});
  });
  return out;
}"""


def notify(title, message, priority="urgent", tags="rotating_light"):
    if not TOPIC:
        print("NTFY_TOPIC secret nahi mila, notification nahi gaya")
        return
    try:
        req = urllib.request.Request(
            "https://ntfy.sh/" + TOPIC,
            data=message.encode("utf-8"),
            method="POST",
        )
        req.add_header("Title", title)
        req.add_header("Priority", priority)
        req.add_header("Tags", tags)
        urllib.request.urlopen(req, timeout=20).read()
        print("Notification bheja:", title)
    except Exception as e:
        print("Notification fail:", e)


def read_items():
    from playwright.sync_api import sync_playwright

    last_err = "koi number nahi mila"
    for attempt in (1, 2, 3):
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                ctx = browser.new_context(
                    locale="en-IN",
                    timezone_id="Asia/Kolkata",
                    viewport={"width": 1200, "height": 900},
                )
                page = ctx.new_page()
                resp = page.goto(URL, wait_until="domcontentloaded", timeout=60000)
                print("Try %d: HTTP %s" % (attempt, resp.status if resp else "no response"))
                items = []
                for _ in range(10):
                    page.wait_for_timeout(3000)
                    items = page.evaluate(JS)
                    if items:
                        page.wait_for_timeout(3000)
                        items = page.evaluate(JS)
                        break
                browser.close()
            if items:
                return items
            last_err = "page khuli par koi number nahi dikha"
        except Exception as e:
            last_err = "%s: %s" % (type(e).__name__, str(e)[:120])
            print("Try %d fail: %s" % (attempt, last_err))
    raise RuntimeError(last_err)


def load_state():
    try:
        return json.loads(STATE_FILE.read_text())
    except Exception:
        return {}


def save_state(state, before):
    after = json.dumps(state, sort_keys=True)
    if after != before:
        STATE_FILE.write_text(json.dumps(state, indent=2, sort_keys=True))


def pick(items):
    for it in items:
        if it["label"].strip().lower() == LABEL:
            return it
    for it in items:
        if LABEL and LABEL in it["label"].strip().lower():
            return it
    return None


def fail(state, before, msg, notifier):
    print("FAIL:", msg)
    if not state.get("failing"):
        notifier("Water Watcher: dikkat", msg[:180], "high", "warning")
    state["failing"] = True
    save_state(state, before)
    return 0


def main(reader=read_items, notifier=notify):
    state = load_state()
    before = json.dumps(state, sort_keys=True)

    if MODE == "test":
        notifier("Water Watcher test", "Notification kaam kar raha hai. Ye sirf test hai.", "default", "white_check_mark")

    try:
        items = reader()
    except Exception as e:
        return fail(state, before, "Site nahi khuli: %s" % e, notifier)

    print("%d numbers mile:" % len(items))
    for it in items:
        print("  %s = %s" % (it["label"] or "(naam nahi)", it["value"]))

    if not LABEL:
        print("WATCH_LABEL khali hai. Upar ki list se naam chuno.")
        return 0

    target = pick(items)
    if not target:
        return fail(state, before, "'%s' naam ka number nahi mila" % LABEL, notifier)

    value = target["value"]
    above = value >= LIMIT
    prev = state.get("above")
    print("Dekh raha hu: %s = %s (limit %g, upar=%s, pehle=%s)" % (target["label"], value, LIMIT, above, prev))

    if state.get("failing"):
        notifier("Water Watcher wapas chalu", "Ab number padh raha hai.", "default", "white_check_mark")

    msg = "%s = %g (limit %g)" % (target["label"], value, LIMIT)
    if prev is not None:
        if DIRECTION in ("up", "both") and above and not prev:
            notifier("LIMIT CROSS: upar gaya", msg, "urgent", "rotating_light")
        if DIRECTION in ("down", "both") and (not above) and prev:
            notifier("Limit se neeche aaya", msg, "high", "arrow_down")

    state["above"] = above
    state["failing"] = False
    state["label"] = target["label"]
    save_state(state, before)
    return 0


if __name__ == "__main__":
    if not URL:
        print("TARGET_URL nahi mila")
        sys.exit(1)
    sys.exit(main())
              
