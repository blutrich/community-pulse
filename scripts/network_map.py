#!/usr/bin/env python3
"""
network_map.py - Build a strong/weak-tie map of a WhatsApp community.

Ties are inferred from conversation adjacency: every time two members exchange
consecutive messages inside the same conversation window, their edge gains
weight. High-weight pairs = strong ties (the community's backbone);
low-weight cross-cluster edges = weak ties (Granovetter's bridges - where new
information enters the community).

Requires: networkx + matplotlib (optional dependencies of the skill):
    python3 -m venv .venv && .venv/bin/pip install networkx matplotlib

Usage:
    python3 network_map.py CHAT.txt --out-png map.png --out-json network.json
                           [--top 40] [--anonymize] [--min-weight 2]
"""

import argparse
import json
import sys
import re
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from parse_whatsapp import parse, is_media, CONVERSATION_GAP_MIN

try:
    import networkx as nx
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:
    sys.exit("Missing dependencies. Run:\n"
             "  python3 -m venv .venv && .venv/bin/pip install networkx matplotlib\n"
             "then rerun with .venv/bin/python")

HEB = re.compile(r"[֐-׿]")


def display_name(name):
    # matplotlib has no bidi support - reverse Hebrew strings so they read correctly
    if HEB.search(name):
        return name[::-1]
    return name


def build_graph(messages, anonymize=False):
    name_map = {}

    def nm(s):
        if not anonymize:
            return s
        if s not in name_map:
            name_map[s] = f"M{len(name_map)+1:02d}"
        return name_map[s]

    messages.sort(key=lambda m: m["ts"])
    edges = defaultdict(float)
    strength = defaultdict(float)

    prev = None
    for msg in messages:
        if is_media(msg["text"]):
            prev = msg
            continue
        if prev is not None:
            gap_ok = (msg["ts"] - prev["ts"]).total_seconds() <= CONVERSATION_GAP_MIN * 60
            a, b = nm(prev["sender"]), nm(msg["sender"])
            if gap_ok and a != b:
                # closer in time = stronger interaction signal
                mins = (msg["ts"] - prev["ts"]).total_seconds() / 60
                w = 1.0 if mins <= 10 else 0.5
                key = tuple(sorted((a, b)))
                edges[key] += w
                strength[a] += w
                strength[b] += w
        prev = msg

    G = nx.Graph()
    for (a, b), w in edges.items():
        G.add_edge(a, b, weight=w)
    return G


def analyze(G, top=40, min_weight=2.0):
    # Focus the map on the most connected members - a 500-node hairball helps no one
    strength = {n: sum(d["weight"] for _, _, d in G.edges(n, data=True)) for n in G.nodes}
    keep = sorted(strength, key=strength.get, reverse=True)[:top]
    H = G.subgraph(keep).copy()
    H.remove_edges_from([(a, b) for a, b, d in H.edges(data=True) if d["weight"] < min_weight])
    H.remove_nodes_from(list(nx.isolates(H)))

    betweenness = nx.betweenness_centrality(H, weight=None)
    communities = list(nx.algorithms.community.greedy_modularity_communities(H, weight="weight"))
    node_comm = {n: i for i, c in enumerate(communities) for n in c}

    weights = [d["weight"] for _, _, d in H.edges(data=True)]
    strong_cut = sorted(weights, reverse=True)[max(0, len(weights) // 4 - 1)] if weights else 0

    strong_ties = sorted(
        ((a, b, d["weight"]) for a, b, d in H.edges(data=True) if d["weight"] >= strong_cut),
        key=lambda e: -e[2])
    # weak ties that BRIDGE communities = the valuable ones
    bridges = sorted(
        ((a, b, d["weight"]) for a, b, d in H.edges(data=True)
         if d["weight"] < strong_cut and node_comm.get(a) != node_comm.get(b)),
        key=lambda e: -e[2])

    return H, {
        "strength": {n: round(strength[n], 1) for n in H.nodes},
        "betweenness": betweenness,
        "communities": [sorted(c, key=lambda n: -strength[n]) for c in communities],
        "node_comm": node_comm,
        "strong_cut": strong_cut,
        "strong_ties": strong_ties[:15],
        "weak_bridges": bridges[:15],
    }


def draw(H, A, out_png, title):
    plt.rcParams["font.family"] = ["Arial Hebrew", "Arial Unicode MS", "DejaVu Sans"]
    fig, ax = plt.subplots(figsize=(16, 12), dpi=150)
    pos = nx.spring_layout(H, weight="weight", seed=44, k=1.8 / max(1, len(H)) ** 0.4)

    palette = ["#e8590c", "#1971c2", "#2f9e44", "#9c36b5", "#e8a90c", "#c2255c", "#0c8599", "#5f3dc4"]
    node_colors = [palette[A["node_comm"].get(n, 0) % len(palette)] for n in H.nodes]
    sizes = [120 + A["strength"][n] * 14 for n in H.nodes]

    strong = [(a, b) for a, b, d in H.edges(data=True) if d["weight"] >= A["strong_cut"]]
    weak = [(a, b) for a, b, d in H.edges(data=True) if d["weight"] < A["strong_cut"]]

    nx.draw_networkx_edges(H, pos, edgelist=weak, alpha=0.18, width=0.8,
                           edge_color="#868e96", style="dashed", ax=ax)
    nx.draw_networkx_edges(H, pos, edgelist=strong, alpha=0.55,
                           width=[H[a][b]["weight"] * 0.28 for a, b in strong],
                           edge_color="#343a40", ax=ax)
    nx.draw_networkx_nodes(H, pos, node_color=node_colors, node_size=sizes,
                           alpha=0.92, linewidths=1.2, edgecolors="white", ax=ax)

    top_nodes = sorted(A["strength"], key=A["strength"].get, reverse=True)[:20]
    nx.draw_networkx_labels(H, pos, {n: display_name(n) for n in top_nodes},
                            font_size=9, font_weight="bold", ax=ax)

    ax.set_title(title, fontsize=15, fontweight="bold")
    ax.text(0.01, 0.01,
            "solid = strong ties (community backbone) · dashed = weak ties (where new information enters)\n"
            "node size = interaction volume · color = conversation cluster",
            transform=ax.transAxes, fontsize=9, color="#495057")
    ax.axis("off")
    plt.tight_layout()
    plt.savefig(out_png, bbox_inches="tight")
    print(f"Wrote {out_png}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chat")
    ap.add_argument("--out-png", default="community-map.png")
    ap.add_argument("--out-json", default=None)
    ap.add_argument("--top", type=int, default=40, help="show the N most connected members")
    ap.add_argument("--min-weight", type=float, default=2.0, help="hide edges lighter than this")
    ap.add_argument("--anonymize", action="store_true")
    ap.add_argument("--title", default="Community Tie Map")
    args = ap.parse_args()

    messages, _ = parse(args.chat)
    G = build_graph(messages, anonymize=args.anonymize)
    H, A = analyze(G, top=args.top, min_weight=args.min_weight)
    draw(H, A, args.out_png, args.title)

    top_bridge_people = sorted(A["betweenness"], key=A["betweenness"].get, reverse=True)[:8]
    summary = {
        "nodes_shown": len(H.nodes),
        "clusters": [c[:8] for c in A["communities"]],
        "top_connectors_by_volume": sorted(A["strength"], key=A["strength"].get, reverse=True)[:8],
        "top_bridges_by_betweenness": top_bridge_people,
        "strongest_ties": [f"{a} ↔ {b} ({w:.0f})" for a, b, w in A["strong_ties"][:8]],
        "weak_ties_bridging_clusters": [f"{a} ↔ {b}" for a, b, _ in A["weak_bridges"][:8]],
    }
    out = json.dumps(summary, ensure_ascii=False, indent=1)
    if args.out_json:
        Path(args.out_json).write_text(out, encoding="utf-8")
        print(f"Wrote {args.out_json}")
    else:
        print(out)


if __name__ == "__main__":
    main()
