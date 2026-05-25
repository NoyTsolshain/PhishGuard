"""
Generate report figures from existing artefacts.

All figures are written to figures/ as PNG (300 dpi) and SVG.
Each figure reads from real on-disk JSON; no numbers are hardcoded
that aren't directly traceable to a preds_*.json or trainer_state.json.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).parent
OUT  = ROOT / "figures"
OUT.mkdir(exist_ok=True)

plt.rcParams.update({
    "font.family":      "DejaVu Sans",
    "font.size":         10,
    "axes.titlesize":    11,
    "axes.labelsize":    10,
    "axes.spines.top":   False,
    "axes.spines.right": False,
    "axes.grid":         True,
    "grid.alpha":        0.25,
    "grid.linestyle":    "--",
    "figure.dpi":        120,
    "savefig.dpi":       300,
    "savefig.bbox":      "tight",
})

NAVY   = "#1f3a68"
TEAL   = "#2a9d8f"
AMBER  = "#e9c46a"
CORAL  = "#e76f51"
GREY   = "#6c757d"


def save(fig, name: str) -> None:
    fig.savefig(OUT / f"{name}.png")
    fig.savefig(OUT / f"{name}.svg")
    print(f"  wrote figures/{name}.png  ({(OUT / f'{name}.png').stat().st_size // 1024} KB)")


# ---------------------------------------------------------------------------
# Figure 1 — Training curves (loss over steps + per-epoch eval F1 / loss)
# ---------------------------------------------------------------------------
def fig_training_curves() -> None:
    state_path = ROOT / "phish_model" / "checkpoint-37364" / "trainer_state.json"
    state = json.loads(state_path.read_text())

    train_steps, train_loss = [], []
    eval_epoch, eval_loss, eval_f1, eval_p, eval_r = [], [], [], [], []
    for log in state["log_history"]:
        if "loss" in log and "eval_f1" not in log:
            train_steps.append(log["step"])
            train_loss.append(log["loss"])
        if "eval_f1" in log:
            eval_epoch.append(log["epoch"])
            eval_loss.append(log["eval_loss"])
            eval_f1.append(log["eval_f1"])
            eval_p.append(log["eval_precision"])
            eval_r.append(log["eval_recall"])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4))

    # Left: training loss vs steps, with epoch boundaries
    ax1.plot(train_steps, train_loss, color=NAVY, linewidth=0.9, alpha=0.85)
    ax1.set_xlabel("training step")
    ax1.set_ylabel("training loss")
    ax1.set_title("Training loss across 4 epochs")
    steps_per_epoch = state["max_steps"] / state["num_train_epochs"]
    for k in range(1, int(state["num_train_epochs"]) + 1):
        ax1.axvline(k * steps_per_epoch, color=GREY, linestyle=":", linewidth=0.7)
        ax1.text(k * steps_per_epoch, ax1.get_ylim()[1] * 0.95,
                 f" epoch {k}", color=GREY, fontsize=8, ha="left", va="top")

    # Right: per-epoch eval metrics
    width = 0.25
    x = np.arange(len(eval_epoch))
    ax2.bar(x - width, eval_p,  width, label="precision", color=NAVY)
    ax2.bar(x,         eval_r,  width, label="recall",    color=TEAL)
    ax2.bar(x + width, eval_f1, width, label="F1",        color=AMBER)
    ax2.set_xticks(x)
    ax2.set_xticklabels([f"epoch {int(e)}" for e in eval_epoch])
    ax2.set_ylim(0.96, 1.0)
    ax2.set_ylabel("score (in-distribution validation)")
    ax2.set_title("Validation precision / recall / F1 by epoch")
    ax2.legend(loc="lower right", frameon=False)

    fig.suptitle("Figure 1 — Training dynamics on `phish_model/checkpoint-37364`",
                 fontsize=11, y=1.02)
    save(fig, "fig1_training_curves")
    plt.close(fig)


# ---------------------------------------------------------------------------
# Figure 2 — Per-language final metrics (Global vs Hebrew baseline vs Hebrew final)
# ---------------------------------------------------------------------------
def fig_per_language_metrics() -> None:
    def m(path: str) -> dict:
        return json.loads((ROOT / path).read_text())["metrics"]

    global_final = m("preds_MVP_final.json")
    heb_base     = m("preds_he_t030.json")        # PHISH_THR=0.30, pre-§3.13
    heb_final    = m("preds_he_MVP_final.json")   # post-§3.13

    groups = ["Global\n(real_mail, N=894)",
              "Hebrew baseline\n(pre-§3.13, N=91)",
              "Hebrew final\n(post-§3.13, N=91)"]
    precisions = [global_final["precision"], heb_base["precision"], heb_final["precision"]]
    recalls    = [global_final["recall"],    heb_base["recall"],    heb_final["recall"]]
    f1s        = [global_final["f1"],        heb_base["f1"],        heb_final["f1"]]

    fig, ax = plt.subplots(figsize=(9, 4.5))
    width = 0.26
    x = np.arange(len(groups))
    ax.bar(x - width, precisions, width, label="precision", color=NAVY)
    ax.bar(x,         recalls,    width, label="recall",    color=TEAL)
    ax.bar(x + width, f1s,        width, label="F1",        color=AMBER)

    for xi, (p, r, f) in enumerate(zip(precisions, recalls, f1s)):
        ax.text(xi - width, p + 0.012, f"{p:.3f}", ha="center", fontsize=8)
        ax.text(xi,         r + 0.012, f"{r:.3f}", ha="center", fontsize=8)
        ax.text(xi + width, f + 0.012, f"{f:.3f}", ha="center", fontsize=8)

    ax.set_xticks(x)
    ax.set_xticklabels(groups)
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("score")
    ax.set_title("Figure 2 — Precision, recall, F1 by evaluation set\n"
                 "Hebrew recall rises from 0.711 to 0.800 after the §3.13 adjustments, with precision held")
    ax.legend(loc="lower right", frameon=False)
    save(fig, "fig2_per_language_metrics")
    plt.close(fig)


# ---------------------------------------------------------------------------
# Figure 3 — Confusion matrices, Hebrew before vs after §3.13
# ---------------------------------------------------------------------------
def fig_confusion_matrices() -> None:
    def cm(path: str) -> tuple[np.ndarray, dict]:
        d = json.loads((ROOT / path).read_text())
        c = d["metrics"]["confusion_matrix"]
        mat = np.array([[c["TN"], c["FP"]],
                        [c["FN"], c["TP"]]])
        return mat, d["metrics"]

    before, mb = cm("preds_he_t030.json")
    after,  ma = cm("preds_he_MVP_final.json")

    fig, axes = plt.subplots(1, 2, figsize=(9, 4.2))
    for ax, mat, title, m_ in [
        (axes[0], before, "Hebrew — baseline (PHISH_THR=0.30, no §3.13)", mb),
        (axes[1], after,  "Hebrew — final (PHISH_THR=0.21 + §3.13)",      ma),
    ]:
        im = ax.imshow(mat, cmap="Blues", vmin=0, vmax=max(before.max(), after.max()))
        ax.set_xticks([0, 1]); ax.set_yticks([0, 1])
        ax.set_xticklabels(["pred legit", "pred phish"])
        ax.set_yticklabels(["true legit", "true phish"])
        ax.set_title(title, fontsize=10)
        ax.grid(False)
        for i in range(2):
            for j in range(2):
                v = mat[i, j]
                txt_color = "white" if v > mat.max() * 0.55 else "black"
                ax.text(j, i, str(v), ha="center", va="center",
                        color=txt_color, fontsize=14, fontweight="bold")
        ax.set_xlabel(f"P={m_['precision']:.3f}   R={m_['recall']:.3f}   "
                      f"F1={m_['f1']:.3f}", fontsize=9)

    fig.suptitle("Figure 3 — Hebrew confusion matrices before vs after the §3.13 adjustments",
                 fontsize=11, y=1.02)
    save(fig, "fig3_confusion_matrices_hebrew")
    plt.close(fig)


# ---------------------------------------------------------------------------
# Figure 4 — Rule wrapper firing distribution on real_mail.csv
# ---------------------------------------------------------------------------
def fig_rule_firing() -> None:
    d = json.loads((ROOT / "preds_MVP_final.json").read_text())
    usage = d["rule_usage"]
    detailed = d["rule_detailed_stats"]

    rules_order = ["model", "listserv_or_quote", "doc_host_legit",
                   "long_article", "stock_promo"]
    counts = [usage.get(r, 0) for r in rules_order]
    labels = [r.replace("_", "\n") for r in rules_order]
    colors = [NAVY, TEAL, AMBER, GREY, CORAL]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.3),
                                   gridspec_kw={"width_ratios": [1.05, 1]})

    # Left: horizontal bar of counts
    y = np.arange(len(rules_order))
    bars = ax1.barh(y, counts, color=colors)
    ax1.set_yticks(y)
    ax1.set_yticklabels(labels)
    ax1.invert_yaxis()
    ax1.set_xlabel("messages decided by this branch")
    ax1.set_title("Decision path taken on the 894 real-mail messages")
    total = sum(counts)
    for bar, c in zip(bars, counts):
        ax1.text(bar.get_width() + total * 0.01,
                 bar.get_y() + bar.get_height() / 2,
                 f"{c}  ({c/total*100:.1f}%)",
                 va="center", fontsize=9)
    ax1.set_xlim(0, max(counts) * 1.25)

    # Right: stacked TP/FP/TN/FN per rule
    tp = [detailed.get(r, {}).get("TP", 0) for r in rules_order]
    fp = [detailed.get(r, {}).get("FP", 0) for r in rules_order]
    tn = [detailed.get(r, {}).get("TN", 0) for r in rules_order]
    fn = [detailed.get(r, {}).get("FN", 0) for r in rules_order]
    y = np.arange(len(rules_order))
    height = 0.7
    ax2.barh(y, tp, height, label="TP", color=TEAL)
    ax2.barh(y, fp, height, left=tp, label="FP", color=CORAL)
    ax2.barh(y, tn, height, left=[a+b for a, b in zip(tp, fp)],
             label="TN", color=NAVY, alpha=0.55)
    ax2.barh(y, fn, height,
             left=[a+b+c for a, b, c in zip(tp, fp, tn)],
             label="FN", color=AMBER)
    ax2.set_yticks(y)
    ax2.set_yticklabels(labels)
    ax2.invert_yaxis()
    ax2.set_xlabel("count")
    ax2.set_title("Outcome breakdown per branch")
    ax2.legend(loc="lower right", frameon=False, fontsize=9)

    fig.suptitle("Figure 4 — Hybrid-classifier rule wrapper: where the 894 decisions go",
                 fontsize=11, y=1.02)
    save(fig, "fig4_rule_firing")
    plt.close(fig)


# ---------------------------------------------------------------------------
# Figure 5 — Hebrew improvement progression
# ---------------------------------------------------------------------------
def fig_hebrew_progression() -> None:
    cfgs = [
        ("Baseline\n(THR=0.30, no §3.13)", "preds_he_t030.json"),
        ("THR=0.21\nonly",                  "preds_he_t010.json"),
        ("Final\n(THR=0.21 + §3.13)",       "preds_he_MVP_final.json"),
    ]
    recalls, costs, fns, f1s = [], [], [], []
    for _, path in cfgs:
        d = json.loads((ROOT / path).read_text())
        recalls.append(d["metrics"]["recall"])
        f1s.append(d["metrics"]["f1"])
        costs.append(d["cost_metrics"]["total_cost"])
        fns.append(d["metrics"]["confusion_matrix"]["FN"])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.3))
    x = np.arange(len(cfgs))
    labels = [c[0] for c in cfgs]

    width = 0.36
    ax1.bar(x - width / 2, recalls, width, label="recall", color=TEAL)
    ax1.bar(x + width / 2, f1s,     width, label="F1",     color=AMBER)
    ax1.set_xticks(x); ax1.set_xticklabels(labels)
    ax1.set_ylim(0, 1.0)
    ax1.set_ylabel("score")
    ax1.set_title("Hebrew recall and F1 improve in two steps")
    ax1.legend(loc="lower right", frameon=False)
    for xi, (r, f) in enumerate(zip(recalls, f1s)):
        ax1.text(xi - width / 2, r + 0.015, f"{r:.3f}", ha="center", fontsize=8)
        ax1.text(xi + width / 2, f + 0.015, f"{f:.3f}", ha="center", fontsize=8)

    ax2.bar(x, costs, color=CORAL, width=0.55)
    ax2.set_xticks(x); ax2.set_xticklabels(labels)
    ax2.set_ylabel("asymmetric cost  ($1×FP + $10×FN)")
    ax2.set_title("Cost on the Hebrew test set drops 131 → 91")
    for xi, (cst, fn) in enumerate(zip(costs, fns)):
        ax2.text(xi, cst + 3, f"${cst:.0f}\n(FN={fn})",
                 ha="center", fontsize=9)
    ax2.set_ylim(0, max(costs) * 1.22)

    fig.suptitle("Figure 5 — Hebrew progression: threshold drop + §3.13 adjustments",
                 fontsize=11, y=1.02)
    save(fig, "fig5_hebrew_progression")
    plt.close(fig)


if __name__ == "__main__":
    print("Generating report figures into figures/ ...")
    fig_training_curves()
    fig_per_language_metrics()
    fig_confusion_matrices()
    fig_rule_firing()
    fig_hebrew_progression()
    print("Done.")
