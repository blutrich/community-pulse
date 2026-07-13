---
name: community-pulse
description: Analyze a WhatsApp group chat export (.txt or .zip) for community managers - measure community health and impact, member engagement, repeated questions, and produce an actionable Community Pulse Report. Use this whenever the user shares or mentions a WhatsApp chat export, asks to analyze their group/community, wants community metrics or engagement insights, asks "what's happening in my group", wants to find repeated questions or quiet members, or asks how healthy/active their community is - even if they don't say "report" or "analyze" explicitly.
---

# Community Pulse - דופק הקהילה

Turn a raw WhatsApp group export into a community health report a manager can act on the same day. The core belief: a community group is not a feed, it's a database that writes itself. The manager's job is to listen at scale - this skill does the listening.

## Input

A WhatsApp chat export: in WhatsApp, Group → Export chat → **Without media** → a `.txt` (sometimes `.zip`) file. Both Android and iOS export formats work, Hebrew and English both work.

Two optional facts make the report much stronger - ask for them if not provided (but don't block on them):
1. **Total group size** (from the group info screen) - unlocks the silent-majority metrics. Without it you only see the people who ever posted.
2. **What the group is about** - one line of context sharpens the topic analysis.

If the user cares about privacy (sharing the report, demoing publicly), mention the `--anonymize` flag - it replaces every name with Member-NN throughout.

## Workflow

### Step 1 - Parse (deterministic, never eyeball the math)

Run the bundled parser. It handles format detection, RTL marks, media placeholders, system messages, and multi-line messages, and computes every quantitative metric:

```bash
python3 scripts/parse_whatsapp.py CHAT.txt --out metrics.json [--total-members N] [--anonymize]
```

Read `metrics.json`. All numbers in the report come from this file - do not recount messages yourself, the parser is the source of truth. If the parser errors ("no messages parsed"), look at the first 10 lines of the file to check it's really a WhatsApp export and tell the user what you see.

### Step 2 - Qualitative pass (the part only an LLM can do)

From `metrics.json`, analyze:

- **Repeated questions** (`questions` array): cluster questions that ask the same thing in different words. A question asked 2+ times by different people is a content opportunity - the community already wrote next month's content calendar. Report the top 3-5 clusters with counts.
- **Unanswered questions** (`answered: false`): these are the community's open wounds. Every unanswered question teaches members that asking is pointless. Name who asked and when.
- **What sparks conversation** (`top_conversations`): look at the openings of the biggest conversations. What do the ones that took off have in common? Contrast with the group's typical message.
- **People stories** (`members`, `at_risk_members`): the numbers describe roles - champions (start conversations that get replies), askers, at-risk regulars gone quiet. Turn stats into named people with a suggested action each.

### Step 3 - Render the report

Write the report in **the language of the chat** (Hebrew chat → Hebrew report). Use this exact structure:

```markdown
# 🫀 דוח דופק קהילה - [group name] / Community Pulse Report

**תקופה | Period:** [date_range] ([span_days] days, [total_messages] messages, [active_senders] active members)

## 1. תמונת מצב | Snapshot
[Health grade A-F + one-sentence verdict]
- 📈 Momentum: [recent 14d vs prior 14d, %]
- 🗣 Participation: [active_senders / total members if known; weekly active]
- 🎯 Concentration: top 10% of members produce [X]% of messages
- ❓ Question response rate: [X]% ([answered]/[total])

## 2. מגמות | Trends
- Best days: [top 2 days of week, from measured data]
- Best hours: [top window, from measured data]
- [Volume trend in one line - growing/stable/fading, with the numbers]

## 3. האנשים | The People
- 🏆 Champions: [2-3 names - start conversations that get replies]
- ⚠️ At risk: [names of regulars gone quiet 14+ days - "were here, went silent"]
- 🆕 Silent majority: [if total-members known: N members never posted = X%]

## 4. התוכן | The Content
- 🔁 Repeated questions (your ready-made content calendar):
  1. [question cluster] - asked [N] times
  2. ...
- 💬 What sparks conversation here: [pattern from top conversations]
- 🕳 Unanswered: [count + the 2-3 most important ones, named]

## 5. שלוש פעולות לשבוע הקרוב | 3 Actions This Week
1. [Concrete action with a NAMED member - e.g., "Message [champion] a thank-you; ask them to open Sunday's discussion"]
2. [Content action from a repeated-question cluster]
3. [Re-engagement action for a named at-risk member or the silent majority]
```

Rules for the report:
- **Health grade rubric:** A = growing momentum + broad participation + questions get answered. C = stable but concentrated (a few people carry it) or falling response rate. F = negative momentum + rising unanswered questions. Grade honestly and say why in one sentence - managers trust a B- with reasons over an A with none.
- Every claim carries its number. "The group is active" is noise; "31 messages/day, +18% vs the previous two weeks" is signal.
- Actions name real people from the data. "Engage your members" is not an action; "Send Dana a voice note - she asked twice about X and nobody answered" is.
- Keep it one page. A report nobody reads has zero impact on impact.

### Step 4 - Offer the tie map (the visual that lands)

After delivering the report, offer: "Want a visual map of your community's strong and weak ties?" This is usually the most memorable artifact - people SEE their community's structure for the first time.

```bash
python3 scripts/network_map.py CHAT.txt --out-png community-map.png --out-json network.json [--anonymize] [--top 40] [--title "My Community"]
```

Requires `networkx` + `matplotlib` (the skill's only optional dependencies). If missing:
```bash
python3 -m venv .venv && .venv/bin/pip install networkx matplotlib
# then run with .venv/bin/python
```

What the map shows (explain it when presenting):
- **Solid edges = strong ties** - repeated back-and-forth pairs, the community's backbone
- **Dashed edges = weak ties** - rare interactions. Granovetter's insight: these bridges between clusters are where NEW information enters a community. A community with only strong ties is an echo chamber.
- **Node size** = interaction volume; **color** = conversation cluster (who tends to talk with whom)

Pair the PNG with the JSON: name the top connectors, the top **bridges** (high betweenness - the people holding clusters together; losing one splits the community), the strongest pairs, and 2-3 weak-tie bridges worth strengthening. If a big node also appears in the report's at-risk list, say it explicitly - "this is what the map loses if X stays quiet."

**Reading the map - information vs behavior (the science, in two rules):**

1. **Information is a simple contagion** - one exposure is enough (Granovetter 1973). It travels FAST through weak ties and bridges. Want the community to *know* something? Route it through the connectors and bridges on the map.
2. **Behavior is a complex contagion** - joining a challenge, adopting a tool, paying, showing up requires *social reinforcement from multiple contacts* (Centola & Macy 2007; Centola's online health-community experiment showed clustered networks beat random ones for behavior adoption). A signal crossing a long weak tie "arrives alone." Want the community to *do* something? Seed CLUSTERS: get 2-3 members of the SAME colored cluster on board first, so everyone in that cluster sees multiple neighbors doing it. Never seed scattered individuals across the map - each arrives alone and dies alone.

When writing the action plan, apply this: announcements name bridges; activation campaigns (challenges, launches, paid offers) name clusters and the 2-3 members inside one cluster to recruit first. Strengthening a second tie between two clusters ("wide bridge") beats adding a third strong tie inside a cluster that is already dense.

### Step 5 - Build the interactive dashboard (one command)

After the report, offer: "Want this as an interactive website?" One command turns the export into a single self-contained HTML dashboard - no external libraries, works offline when double-clicked:

```bash
python3 scripts/build_dashboard.py CHAT.txt --out dashboard.html [--title "My Community"] [--total-members N] [--anonymize] [--lang auto|he|en]
```

What it generates (all inline SVG, computed deterministically from the export):
- **Snapshot** - health grade + 6 KPI cards (momentum, weekly-active, concentration, question response, totals)
- **Trends** - full daily-volume bar chart, day x hour heatmap, by-day-of-week and by-hour charts
- **People** - champions and the full at-risk list
- **Members** - searchable, sortable table of every active member, with per-member message bars
- **Content** - top question askers, unanswered questions, and what sparks conversation
- **Tie map** - a fully interactive network of every member: hover/click a node to open a stats card and highlight its connections, drag nodes, zoom/pan, search any member, filter by minimum tie strength, and mute clusters. At-risk members are ringed in red; node size = message volume; color = conversation cluster.
- **Actions** - three concrete, named next steps with check-off boxes

The script needs `networkx` (same dependency as Step 4). If missing:
```bash
python3 -m venv .venv && .venv/bin/pip install networkx matplotlib
# then run with:  .venv/bin/python scripts/build_dashboard.py CHAT.txt --out dashboard.html
```

The narrative blocks (bottom line, champions, at-risk, actions) are auto-derived from the deterministic metrics, so the dashboard stands alone straight out of the script. To sharpen them with the qualitative clustering from Step 2, hand-edit the generated HTML - the numbers, charts, and tie map are already final and never need touching.

**Language:** the dashboard matches the language of the chat, same as the report (Step 3). By default it auto-detects Hebrew vs. English from the messages and renders the whole UI accordingly - Hebrew chats get an RTL Hebrew dashboard, English chats get an LTR English one. Force it with `--lang he` or `--lang en` for mixed-language groups where the auto-detect guesses wrong. Every count in the chrome (member totals, at-risk count, unanswered/total questions) is computed from the export, so the labels are always true to the group in front of you.

**Why it renders everywhere (design constraint, keep it):** zero external `<script src>` and zero `<canvas>`. Every chart and the entire tie map are inline `<svg>`. Nothing depends on a CDN loading or a canvas measuring its container at the right moment, so the file renders identically in any browser, email preview, or embedded webview - online or offline. If you extend the dashboard, hold this line: no CDNs, no canvas.

## Edge cases

- **Zip input:** the parser opens `.zip` exports directly and takes the first `.txt` inside.
- **Small/young groups** (<100 messages or <2 weeks): say clearly that trends need more history; report what's real (people + questions), skip momentum.
- **Two-person or announcement-only groups:** this skill targets discussion communities. If >90% of messages come from one sender, say so - the report becomes a "broadcast reach" story, not a community story.
- **Date ambiguity:** exports don't say DD/MM vs MM/DD. The parser resolves it when any day >12 exists; otherwise it assumes DD/MM (Israeli default). If the resulting date range looks wrong, tell the user which assumption was made.

## Privacy

The analysis runs locally on the user's machine - the export is theirs, of their own group. When the report will be shared beyond the group's admins (a client, a public demo, a lecture), re-run the parser with `--anonymize` so no member name appears anywhere in the output.
