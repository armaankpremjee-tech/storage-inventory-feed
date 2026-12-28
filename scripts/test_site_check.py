#!/usr/bin/env python3
"""Synthetic checks for check_site in site_units_check.py (no network, no waiting).

Run: python3 scripts/test_site_check.py
A single bad answer from a homepage is not an outage: 5 of the 6 DOWN alerts of 3 to
20 Dec 2026 were gone on the next pass. A page that fails 3 times 20 seconds apart is.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import site_units_check as c  # noqa: E402

FEED = (200, {"x-inventory-source": "monument"}, json.dumps([{"unitGroupUuid": "u1", "availableUnitCount": 3}]).encode())
UID = "16cff567-80a6-11f1-88dc-d79b7c94d3e6"


def page(body):
    return 200, {}, ("<html><header><button>Rent Now</button></header>" + body + "</html>").encode()


def card(css="jwJXoa_card", ident=f'id="unit-5x10-{UID}"', price="$49<span>/mo</span>", action="Rent Now"):
    return f'<article {ident} class="{css}"><h4>5 x 10</h4><span>{price}</span><button>{action}</button></article>'


GOOD = page(card())
# The error state keeps a Rent Now button in the header, so a button alone never counts as a card.
EMPTY = page("<p>We could not load current availability</p>")
ERR, TIMEOUT = (500, {}, b"oops"), (0, {}, b"timed out")


def run(feed, pages):
    pages, waits, seen = list(pages), [], {"page": 0}

    def get(url, headers=None, timeout=30):
        if url.endswith("/unit-groups"):
            return feed
        seen["page"] += 1
        return pages.pop(0) if len(pages) > 1 else pages[0]
    old = c.get, c.time.sleep
    c.get, c.time.sleep = get, waits.append
    try:
        return c.check_site("Test", "example.test", "u"), waits, seen["page"]
    finally:
        c.get, c.time.sleep = old


checks = 0


def expect(name, cond):
    global checks
    checks += 1
    if not cond:
        print("FAIL:", name)
        sys.exit(1)


out, waits, n = run(FEED, [GOOD])
expect("healthy: 1 read, no wait", out["api_ok"] and out["cards_ok"] and waits == [] and n == 1)
for name, bad in (("HTTP 500", ERR), ("timeout", TIMEOUT), ("page without cards", EMPTY)):
    out, waits, n = run(FEED, [bad, GOOD])
    expect(f"1 {name} then good is up", out["cards_ok"] and waits == [20] and n == 2)
    expect(f"the {name} stays in the notes", any("homepage try 1" in x for x in out["notes"]))
    out, waits, n = run(FEED, [bad])
    expect(f"{name} 3 times is down", not out["cards_ok"] and out["api_ok"] and waits == [20, 20] and n == 3)
out, waits, n = run(ERR, [GOOD])
expect("a dead feed is still down with a good page", not out["api_ok"] and out["cards_ok"])
# 23 Dec 2026: a build that only renamed the CSS classes was reported as an outage of both sites.
for name, body in (
    ("class names of the build before 23 Dec 2026", card(css="UnitGroupCard-module__a1b2__card")),
    ("class names of the Next.js 16.4.1 build", card(css="jwJXoa_card")),
    ("no class name at all", card(css="")),
    ("Lifetime card id", card(ident=f'id="unit-card-{UID}" data-featured-outdoor="true"', action="Rent Outdoor Storage")),
    ("a redesign without the id", card(ident="")),
    ("a redesign without the price", card(price="Call for price")),
    ("everything rented, waitlist", card(action="Join Waitlist")),
    ("everything rented, no waitlist", card(action="Sold out")),
    ("React comment inside the price", card(ident="", price="$<!-- -->1,049.50<!-- --> /mo")),
):
    out, waits, n = run(FEED, [page(body)])
    expect(f"{name}: up", out["cards_ok"] and n == 1 and "with 1 rendered unit cards" in out["notes"][-1])
for name, body in (
    ("an article that is no unit card", "<article><h3>How to pack</h3><p>Rent Now and save</p></article>"),
    ("a price outside a card", "<p>Units from $49/mo. Rent Now</p>"),
    ("a card with no way to rent", card(action="")),
    ("cards only in script data", "<script>push('UnitGroupCard-module jwJXoa_card Rent Now $49/mo')</script>"),
):
    out, waits, n = run(FEED, [page(body)])
    expect(f"{name}: down", not out["cards_ok"] and n == 3)
out, waits, n = run(FEED, [page(card() * 6)])
expect("the note counts cards, not buttons", "with 6 rendered unit cards" in out["notes"][-1])
# 26 Dec 2026: 3 "degraded" alerts (13 Dec, 2 on 26 Dec) were 1 HTTP 503 of GitHub's file host, gone on the next pass.
STATUS = (200, {}, b'{"ok": true}')


def status(answers):
    answers, waits, asked = list(answers), [], []

    def get(url, headers=None, timeout=30):
        asked.append(url)
        return answers.pop(0) if len(answers) > 1 else answers[0]
    old = c.get, c.time.sleep
    c.get, c.time.sleep = get, waits.append
    try:
        return c.read_feed_status(), waits, asked
    finally:
        c.get, c.time.sleep = old


(st, body), waits, asked = status([STATUS])
expect("status file: 1 read, no wait", st == 200 and body == STATUS[2] and waits == [] and asked == [c.FEED_STATUS])
for name, bad in (("HTTP 503", (503, {}, b"")), ("timeout", TIMEOUT)):
    (st, body), waits, asked = status([bad, STATUS])
    expect(f"status file: 1 {name} then good is good", st == 200 and body == STATUS[2] and waits == [10])
    (st, body), waits, asked = status([bad])
    expect(f"status file: {name} 3 times stays a failure", st == bad[0] and waits == [10, 10] and len(asked) == 3)
print(f"ok, {checks} checks")
