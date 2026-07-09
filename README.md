# 🫀 Community Pulse — דופק הקהילה

**Turn a raw WhatsApp group export into a community health report you can act on the same day.**

Your community group is not a feed. It's a database that writes itself.
Community Pulse is a [Claude skill](https://docs.claude.com/en/docs/agents-and-tools/agent-skills) that reads a WhatsApp chat export and answers the questions every community manager actually has:

- 📈 How healthy is my community, really? (momentum, participation, honest A–F grade)
- 🏆 Who are my champions — and which regulars quietly went silent?
- 🔁 What questions keep repeating? (that's your next month's content calendar, already written)
- 🕳 Which questions went unanswered? (every one of them teaches members that asking is pointless)
- ✅ What are the 3 concrete things I should do this week — with real member names?

Built by [Ofer Blutrich](https://www.linkedin.com/in/oferblutrich/) — founder of frndz.ai (AI WhatsApp community management), founder of Climbing Culture (3,300+ member community), AI Product Builder at Base44. First shared live at the SHEVET community-managers event, July 2026.

---

## What you get

A one-page **Community Pulse Report** in your chat's language (Hebrew or English):

```
🫀 Community Pulse Report
1. Snapshot    — health grade + momentum, participation, concentration, response rate
2. Trends      — your best days and hours, measured (not guessed)
3. The People  — champions, at-risk regulars, the silent majority
4. The Content — repeated questions, what sparks conversation, unanswered questions
5. 3 Actions   — concrete, named, doable this week
```

Real-world tested on an 8,000-message, 580-member group. All the math (message parsing, engagement metrics, trends) runs in a deterministic Python script — the LLM only does what LLMs are good at: clustering questions, reading patterns, writing the plan.

## Install

### Claude Code

```bash
git clone https://github.com/blutrich/community-pulse.git ~/.claude/skills/community-pulse
```

That's it. The skill registers automatically.

### Claude.ai / Claude Desktop (Cowork)

1. Download [`community-pulse.skill`](../../releases/latest) from the latest release
2. In Claude: **Settings → Capabilities → Skills → Upload skill**
3. Upload the file

## Use

1. In WhatsApp: open your group → **⋮ → More → Export chat → Without media**
2. Get the `.txt` (or `.zip`) file onto your computer
3. Tell Claude:

> Analyze my community — here's the export: `/path/to/_chat.txt`. The group has 250 members.

Two optional details make the report stronger:
- **Total member count** (from the group info screen) — unlocks the silent-majority metrics
- **One line about what the group is about** — sharpens the topic analysis

### Privacy

Everything runs locally on your machine. Sharing the report publicly? Add the word **anonymize** to your request (or run the parser with `--anonymize`) and every member name becomes `Member-NN`.

## 🕸 The Tie Map — see your community's structure

Beyond the report, the skill can draw your community's **strong and weak ties**:

![Sample community tie map](examples/sample-tie-map.png)

- **Solid edges = strong ties** — the repeated pairs that form your community's backbone
- **Dashed edges = weak ties** — rare interactions. Granovetter's classic insight: these bridges between clusters are *where new information enters*. A community with only strong ties is an echo chamber.
- **Node size** = interaction volume · **color** = conversation cluster

```bash
python3 -m venv .venv && .venv/bin/pip install networkx matplotlib
.venv/bin/python scripts/network_map.py _chat.txt --out-png my-map.png --anonymize
```

The JSON output names your top **connectors** (volume), your **bridges** (the people holding clusters together — betweenness centrality), your strongest pairs, and the weak ties worth strengthening.

## Try it now

No group handy? Two synthetic sample chats are included:

```bash
python3 scripts/parse_whatsapp.py examples/sample-chat-hebrew.txt --total-members 180
```

## How it works

```
WhatsApp export (.txt / .zip)
        │
        ▼
scripts/parse_whatsapp.py     ← deterministic: formats (Android+iOS), Hebrew+English,
        │                        RTL marks, media, system events, conversations,
        ▼                        questions, momentum, concentration, at-risk detection
   metrics.json
        │
        ▼
     Claude                   ← qualitative: clusters repeated questions, reads what
        │                        sparks conversation, writes the named action plan
        ▼
🫀 Community Pulse Report
```

## License

MIT. Take it, use it on your community, make it better.
