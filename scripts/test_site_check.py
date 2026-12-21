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
GOOD = (200, {}, b'<div class="UnitGroupCard-module__x">Rent Now</div>')
EMPTY = (200, {}, b"<html>no cards</html>")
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
print(f"ok, {checks} checks")
