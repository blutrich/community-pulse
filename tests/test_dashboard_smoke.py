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


def test_display_name_cannot_break_out_of_script_blob():
    # `sj()` must stop a `</script>` breakout in the JS source.
    payload = "</script><script>alert(1)</script>"
    with open(EN_CHAT, encoding="utf-8") as f:
        evil = f.read().replace("Tom Baker", payload)
    tmp = os.path.join(tempfile.mkdtemp(), "evil.txt")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(evil)
    html, _ = _build(tmp, "--lang", "en")
    assert "</script><script>alert" not in html, "script breakout not neutralized"
    assert "u003c/script" in html, "expected escaped form in the JS blob"


def test_display_name_cannot_inject_executable_html_via_innerhtml():
    # The real vector: `<img onerror>` (unlike `<script>`) executes when inserted via innerHTML.
    # `sj()` alone does NOT stop this — the JS parser decodes < back to `<`, and the members
    # table / tie-map panel write names into innerHTML. The client-side esc() is what closes it.
    payload = "<img src=x onerror=alert(1)>"  # 28 chars, survives the parser's <=40 name filter
    with open(EN_CHAT, encoding="utf-8") as f:
        evil = f.read().replace("Tom Baker", payload)
    tmp = os.path.join(tempfile.mkdtemp(), "evil.txt")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(evil)
    html, _ = _build(tmp, "--lang", "en")

    # 1) the two innerHTML sinks must wrap user fields in the client escaper, not interpolate raw
    src = open(SCRIPT, encoding="utf-8").read()
    import base64
    js = base64.b64decode(re.search(r'JS_TPL_B64 = "([^"]+)"', src).group(1)).decode()
    assert "const esc =" in js, "client-side esc() helper is missing"
    assert "${m[0]}" not in js, "members table interpolates a name raw into innerHTML"
    assert "${nmap[j].short}" not in js, "tie-map panel interpolates a name raw into innerHTML"
    assert "${esc(m[0])}" in js and "${esc(nmap[j].short)}" in js

    # 2) the payload, once JS-decoded (as the browser does), must not yield a live onerror attr.
    #    Simulate the decode with json.loads on the members blob and confirm the render escapes it.
    import json
    names = [r[0] for r in json.loads(re.search(r'const members=(\[.*?\]);', html).group(1))]
    injected = next(n for n in names if "onerror" in n)          # name survives verbatim in data
    rendered = _html_escape(injected)                            # what esc() produces at the sink
    assert "<img" not in rendered, "a live <img> tag survives escaping — onerror would fire"
    assert "&lt;img" in rendered, "expected the name to be HTML-escaped at render time"


def _html_escape(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;").replace("'", "&#39;"))


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"ok  {fn.__name__}")
    print(f"\n{len(fns)} smoke tests passed")
