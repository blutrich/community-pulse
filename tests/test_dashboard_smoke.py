#!/usr/bin/env python3
"""Smoke tests for build_dashboard.py.

Locks in the three classes of bug this generator has already hit once:
  1. Frozen counts   — labels must reflect THIS export, not a baked-in example.
  2. Wrong language  — chrome must match the chat's language (Step 3 rule).
  3. Script injection — an attacker-controlled display name must not break out
                        of the <script> blob or the HTML.

Runs against the bundled examples/ exports, so it needs no external data.
Run with `pytest` or directly: `python3 tests/test_dashboard_smoke.py`.
"""
import os
import re
import sys
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(ROOT, "scripts", "build_dashboard.py")
EN_CHAT = os.path.join(ROOT, "examples", "sample-chat-english.txt")
HE_CHAT = os.path.join(ROOT, "examples", "sample-chat-hebrew.txt")


def _build(chat, *extra):
    """Run the generator and return (html, stderr)."""
    out = os.path.join(tempfile.mkdtemp(), "dash.html")
    p = subprocess.run([sys.executable, SCRIPT, chat, "--out", out, *extra],
                       capture_output=True, text=True)
    assert p.returncode == 0, f"generator failed: {p.stderr}"
    with open(out, encoding="utf-8") as f:
        return f.read(), p.stderr


def _members_count(html):
    m = re.search(r'const members=(\[.*?\]);', html)
    assert m, "members JSON not found"
    import json
    return len(json.loads(m.group(1)))


def test_english_chat_renders_english_ltr():
    html, err = _build(EN_CHAT)
    n = _members_count(html)
    assert '<html lang="en" dir="ltr">' in html
    assert f"Members ({n})" in html, "member-count label must match the real count"
    assert f"All active members ({n})" in html
    # no drift warnings, and no Hebrew left in section headings
    assert "WARNING" not in err
    assert not re.search(r'<h2 class="sec">[^<]*[֐-׿]', html), "Hebrew chrome leaked into EN"


def test_hebrew_chat_renders_hebrew_rtl_with_dynamic_counts():
    html, err = _build(HE_CHAT)
    n = _members_count(html)
    assert '<html lang="he" dir="rtl">' in html
    assert f"חברים ({n})" in html, "Hebrew member-count label must be dynamic, not frozen at 74"
    assert "WARNING" not in err


def test_counts_are_not_frozen_between_languages():
    # the two sample groups differ in size; the labels must differ too
    en, _ = _build(EN_CHAT)
    he, _ = _build(HE_CHAT)
    assert _members_count(en) != _members_count(he)
    assert re.search(r'Members \((\d+)\)', en).group(1) != re.search(r'חברים \((\d+)\)', he).group(1)


def test_display_name_cannot_break_out_of_script_or_html():
    payload = "</script><script>alert(1)</script>"
    with open(EN_CHAT, encoding="utf-8") as f:
        evil = f.read().replace("Tom Baker", payload)
    tmp = os.path.join(tempfile.mkdtemp(), "evil.txt")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(evil)
    html, _ = _build(tmp, "--lang", "en")
    # the raw breakout must never appear; only escaped forms are allowed
    assert "</script><script>alert" not in html, "script breakout not neutralized"
    assert "u003c/script" in html, "expected escaped form in the JS blob"


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"ok  {fn.__name__}")
    print(f"\n{len(fns)} smoke tests passed")
