#!/usr/bin/env python3
"""
parse_whatsapp.py - Parse a WhatsApp group chat export (.txt) into structured
community metrics JSON.

Handles both export formats (Android and iOS), Hebrew and English, RTL marks,
media placeholders, system messages, and multi-line messages.

Usage:
    python3 parse_whatsapp.py CHAT.txt [--anonymize] [--total-members N] [--out FILE]

Output: JSON to stdout (or --out FILE) with metadata, per-member stats,
time patterns, conversations, questions, and at-risk/new-member signals.
The qualitative analysis (topic clustering, repeated questions, action plan)
is the LLM's job - this script only does the deterministic math.
"""

import argparse
import json
import re
import sys
import zipfile
import tempfile
import os
from collections import defaultdict, Counter
from datetime import datetime, timedelta

# Invisible direction marks WhatsApp sprinkles into exports (incl. narrow no-break space)
STRIP_CHARS = "‎‏‪‫‬﻿  "

# [31/12/2023, 21:45:12] Sender: message   (iOS)
IOS_RE = re.compile(
    r"^\[(\d{1,2}[./]\d{1,2}[./]\d{2,4}),?\s+(\d{1,2}:\d{2}(?::\d{2})?)(?:\s*[APap][Mm])?\]\s*(.*)$"
)
# 31/12/23, 21:45 - Sender: message        (Android; date sep . or /)
ANDROID_RE = re.compile(
    r"^(\d{1,2}[./]\d{1,2}[./]\d{2,4}),?\s+(\d{1,2}:\d{2}(?::\d{2})?)(?:\s*[APap]\.?[Mm]\.?)?\s*-\s*(.*)$"
)

MEDIA_MARKERS = (
    "<media omitted>", "media omitted", "image omitted", "video omitted",
    "audio omitted", "sticker omitted", "gif omitted", "document omitted",
    "המדיה לא נכללה", "הושמט", "הושמטה", "כרטיס איש קשר הושמט",
)

SYSTEM_MARKERS = (
    "messages and calls are end-to-end encrypted",
    "created group", "created this group", "added", "left", "removed",
    "changed the subject", "changed this group's icon", "joined using this group's invite link",
    "your security code", "changed their phone number", "pinned a message",
    "ההודעות והשיחות מוצפנות", "יצר/ה את הקבוצה", "יצרת את הקבוצה",
    "הצטרף/ה", "הצטרפת", "עזב/ה", "צירף/ה", "צירפת", "הוסיף/ה", "הסיר/ה",
    "שינה/תה את נושא הקבוצה", "הצטרף באמצעות קישור",
)

JOIN_MARKERS = ("added", "joined", "הצטרף", "צירף", "הוסיף")
LEAVE_MARKERS = ("left", "removed", "עזב", "הסיר")

# Strong text-level system markers: in iOS exports, system lines look like regular
# messages ("[ts] ~Name: ~Name joined using a group link"), so sender-level
# detection is not enough. These phrases never appear in real conversation.
SYSTEM_TEXT_MARKERS = (
    "end-to-end encrypted", "created this group", "created the group",
    "joined using", "you joined a group", "joined a group via invite",
    "changed the subject", "changed this group", "changed the group",
    "pinned a message", "security code", "was added", "were added",
    "left the group",
    "מוצפנות מקצה לקצה", "יצר/ה את הקבוצה", "יצרת את הקבוצה",
    "הצטרף/ה באמצעות", "הצטרפת לקבוצה", "באמצעות קישור ההזמנה",
    "שינה/תה את נושא", "הוצמדה הודעה", "קוד האבטחה",
)


def is_system_text(sender, text):
    low = text.lower()
    if any(m in low for m in SYSTEM_TEXT_MARKERS):
        return True
    # System lines echo the sender name as the start of the body: "~Name joined..."
    if sender and low.startswith(sender.lower()) and len(text) - len(sender) < 60:
        return True
    return False

CONVERSATION_GAP_MIN = 45   # minutes of silence that starts a new conversation
RECENT_WINDOW_DAYS = 14     # "recent" window for at-risk / momentum metrics


def parse_date(d, t):
    d = d.replace(".", "/")
    parts = d.split("/")
    day, month, year = None, None, None
    a, b, c = int(parts[0]), int(parts[1]), int(parts[2])
    if c < 100:
        c += 2000
    # Disambiguate DD/MM vs MM/DD: if first field > 12 it's a day; if second > 12 first is month
    if a > 12:
        day, month = a, b
    elif b > 12:
        day, month = b, a
    else:
        day, month = a, b  # default to DD/MM (Israeli exports)
    year = c
    t = t.strip()
    fmt = "%H:%M:%S" if t.count(":") == 2 else "%H:%M"
    tm = datetime.strptime(t, fmt).time()
    return datetime(year, month, day, tm.hour, tm.minute, tm.second if fmt.endswith("%S") else 0)


def clean(s):
    return s.translate({ord(c): None for c in STRIP_CHARS}).strip()


def clean_sender(s):
    # WhatsApp prefixes non-contact names with "~ " - strip it
    return s.lstrip("~").strip()


def is_media(text):
    low = text.lower()
    return any(m in low for m in MEDIA_MARKERS)


def is_system(body):
    low = body.lower()
    return any(m in low for m in SYSTEM_MARKERS)


def load_lines(path):
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            txts = [n for n in z.namelist() if n.lower().endswith(".txt")]
            if not txts:
                sys.exit("ERROR: no .txt file inside the zip")
            with z.open(txts[0]) as f:
                return f.read().decode("utf-8", errors="replace").splitlines()
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def parse(path):
    messages, system_events = [], []
    current = None
    for raw in load_lines(path):
        line = clean(raw)
        if not line:
            continue
        m = IOS_RE.match(line) or ANDROID_RE.match(line)
        if m:
            if current:
                messages.append(current)
                current = None
            date_s, time_s, body = m.group(1), m.group(2), clean(m.group(3))
            try:
                ts = parse_date(date_s, time_s)
            except (ValueError, IndexError):
                continue
            if ":" in body:
                sender, text = body.split(":", 1)
                sender, text = clean_sender(clean(sender)), clean(text)
                # A sender name is short; a "sender" of 60 chars is a system line.
                # iOS system lines also masquerade as messages - check the text too.
                if (sender and len(sender) <= 40 and not is_system(sender)
                        and not is_system_text(sender, text)):
                    current = {"ts": ts, "sender": sender, "text": text}
                    continue
            system_events.append({"ts": ts, "text": body})
        else:
            if current:
                current["text"] += "\n" + line
    if current:
        messages.append(current)
    return messages, system_events


def build_metrics(messages, system_events, total_members=None, anonymize=False):
    if not messages:
        sys.exit("ERROR: no messages parsed. Is this a WhatsApp chat export?")

    messages.sort(key=lambda m: m["ts"])
    first_ts, last_ts = messages[0]["ts"], messages[-1]["ts"]
    span_days = max((last_ts - first_ts).days, 1)
    recent_cut = last_ts - timedelta(days=RECENT_WINDOW_DAYS)
    prev_cut = last_ts - timedelta(days=2 * RECENT_WINDOW_DAYS)

    name_map = {}
    def nm(sender):
        if not anonymize:
            return sender
        if sender not in name_map:
            name_map[sender] = f"Member-{len(name_map)+1:02d}"
        return name_map[sender]

    per = defaultdict(lambda: {
        "messages": 0, "media": 0, "questions": 0, "first": None, "last": None,
        "conversations_started": 0, "replies_received": 0, "recent_messages": 0,
    })
    daily = Counter()
    hour_hist = Counter()
    dow_hist = Counter()

    # Conversations: split on silence gaps
    conversations = []
    conv = None
    for msg in messages:
        s = nm(msg["sender"])
        p = per[s]
        p["messages"] += 1
        p["first"] = p["first"] or msg["ts"]
        p["last"] = msg["ts"]
        if msg["ts"] >= recent_cut:
            p["recent_messages"] += 1
        if is_media(msg["text"]):
            p["media"] += 1
        if "?" in msg["text"] or "؟" in msg["text"]:
            p["questions"] += 1
        daily[msg["ts"].strftime("%Y-%m-%d")] += 1
        hour_hist[msg["ts"].hour] += 1
        dow_hist[msg["ts"].strftime("%A")] += 1

        if conv and (msg["ts"] - conv["last_ts"]).total_seconds() <= CONVERSATION_GAP_MIN * 60:
            conv["msgs"].append(msg)
            conv["last_ts"] = msg["ts"]
            conv["participants"].add(s)
        else:
            if conv:
                conversations.append(conv)
            conv = {"start_ts": msg["ts"], "last_ts": msg["ts"], "msgs": [msg],
                    "participants": {s}, "starter": s}
    if conv:
        conversations.append(conv)

    for c in conversations:
        per[c["starter"]]["conversations_started"] += 1
        if len(c["participants"]) > 1:
            per[c["starter"]]["replies_received"] += 1

    # Questions + answered-within-conversation-or-6h
    questions = []
    for ci, c in enumerate(conversations):
        for i, msg in enumerate(c["msgs"]):
            if ("?" in msg["text"] or "؟" in msg["text"]) and not is_media(msg["text"]):
                sender = nm(msg["sender"])
                answered = any(nm(m2["sender"]) != sender for m2 in c["msgs"][i+1:])
                if not answered and ci + 1 < len(conversations):
                    nxt = conversations[ci + 1]
                    if (nxt["start_ts"] - msg["ts"]).total_seconds() <= 6 * 3600:
                        answered = any(nm(m2["sender"]) != sender for m2 in nxt["msgs"])
                questions.append({
                    "sender": sender,
                    "date": msg["ts"].strftime("%Y-%m-%d"),
                    "text": msg["text"][:200].replace("\n", " "),
                    "answered": answered,
                })

    # Engagement concentration
    counts = sorted((p["messages"] for p in per.values()), reverse=True)
    total_msgs = sum(counts)
    top10 = counts[: max(1, round(len(counts) * 0.1))]
    concentration_top10pct = round(100 * sum(top10) / total_msgs, 1)

    # Momentum: recent window vs the one before it
    recent_n = sum(1 for m in messages if m["ts"] >= recent_cut)
    prev_n = sum(1 for m in messages if prev_cut <= m["ts"] < recent_cut)
    momentum = None if prev_n == 0 else round(100 * (recent_n - prev_n) / prev_n, 1)

    # At-risk: meaningful history, silent recently
    at_risk = sorted(
        (s for s, p in per.items()
         if p["messages"] >= 5 and p["recent_messages"] == 0
         and p["last"] < recent_cut and p["first"] < prev_cut),
        key=lambda s: -per[s]["messages"])

    # New members from system events vs did-they-ever-post
    joins = [e for e in system_events if any(k in e["text"].lower() for k in JOIN_MARKERS)]
    leaves = [e for e in system_events if any(k in e["text"].lower() for k in LEAVE_MARKERS)]

    active_senders = len(per)
    weekly_active = len({nm(m["sender"]) for m in messages if m["ts"] >= last_ts - timedelta(days=7)})

    members_out = {
        s: {
            "messages": p["messages"],
            "share_pct": round(100 * p["messages"] / total_msgs, 1),
            "questions": p["questions"],
            "conversations_started": p["conversations_started"],
            "replies_received": p["replies_received"],
            "recent_messages_14d": p["recent_messages"],
            "first_seen": p["first"].strftime("%Y-%m-%d"),
            "last_seen": p["last"].strftime("%Y-%m-%d"),
        }
        for s, p in sorted(per.items(), key=lambda kv: -kv[1]["messages"])
    }

    # Conversation topics sample for the LLM: biggest conversations, first lines
    top_convs = sorted(conversations, key=lambda c: -len(c["msgs"]))[:15]
    conv_samples = [{
        "date": c["start_ts"].strftime("%Y-%m-%d"),
        "starter": c["starter"],
        "messages": len(c["msgs"]),
        "participants": len(c["participants"]),
        "opening": c["msgs"][0]["text"][:180].replace("\n", " "),
    } for c in top_convs]

    return {
        "meta": {
            "date_range": [first_ts.strftime("%Y-%m-%d"), last_ts.strftime("%Y-%m-%d")],
            "span_days": span_days,
            "total_messages": total_msgs,
            "active_senders": active_senders,
            "total_members_provided": total_members,
            "silent_members": (total_members - active_senders) if total_members else None,
            "participation_rate_pct": round(100 * active_senders / total_members, 1) if total_members else None,
            "anonymized": anonymize,
        },
        "health": {
            "messages_per_day_avg": round(total_msgs / span_days, 1),
            "weekly_active_senders": weekly_active,
            "momentum_pct_14d_vs_prior": momentum,
            "recent_14d_messages": recent_n,
            "prior_14d_messages": prev_n,
            "concentration_top10pct_senders_pct": concentration_top10pct,
            "questions_total": len(questions),
            "questions_answered": sum(1 for q in questions if q["answered"]),
            "question_response_rate_pct": round(100 * sum(1 for q in questions if q["answered"]) / len(questions), 1) if questions else None,
        },
        "time_patterns": {
            "by_hour": dict(sorted(hour_hist.items())),
            "by_day_of_week": dict(dow_hist),
            "daily_last_30": {d: c for d, c in sorted(daily.items())[-30:]},
        },
        "members": members_out,
        "at_risk_members": at_risk[:10],
        "at_risk_total": len(at_risk),
        "system_events": {"joins": len(joins), "leaves": len(leaves)},
        "questions": questions[-80:],
        "top_conversations": conv_samples,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chat", help="WhatsApp export .txt (or the exported .zip)")
    ap.add_argument("--anonymize", action="store_true", help="replace names with Member-NN")
    ap.add_argument("--total-members", type=int, default=None,
                    help="group size from WhatsApp group info (enables silent-member metrics)")
    ap.add_argument("--out", default=None, help="write JSON here instead of stdout")
    args = ap.parse_args()

    messages, system_events = parse(args.chat)
    metrics = build_metrics(messages, system_events, args.total_members, args.anonymize)
    payload = json.dumps(metrics, ensure_ascii=False, indent=1)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(payload)
        print(f"Wrote metrics to {args.out} "
              f"({metrics['meta']['total_messages']} messages, "
              f"{metrics['meta']['active_senders']} senders, "
              f"{metrics['meta']['date_range'][0]} to {metrics['meta']['date_range'][1]})")
    else:
        print(payload)


if __name__ == "__main__":
    main()
