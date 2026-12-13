"""Build README tables, the chart and the trajectory viewer from results/. Test goals only.

    uv run python scripts/build_report.py          # write
    uv run python scripts/build_report.py --check  # exit 1 if README tables are out of date
"""
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from browserbench.goals import GOALS  # noqa: E402
from browserbench.metrics import goal_bootstrap, wilson  # noqa: E402

AGENTS = [("oracle", "Scripted oracle (upper bound)"), ("ollama_qwen3_8b", "qwen3:8b"), ("ollama_qwen3_4b", "qwen3:4b"),
          ("greedy", "Greedy keyword matcher (no model)"), ("random", "Random clicker (no model)"), ("giveup", "Always gives up")]
MODELS = AGENTS[1:3]
TEST = [g for g in GOALS if g.split == "test"]


def load(agent):
    ids = {g.id for g in TEST}
    records = [json.loads(p.read_text()) for p in sorted((ROOT / "results" / agent).glob("*.json"))]
    return [r for r in records if r["goal"] in ids]


def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    return "\n".join(out + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])


def rate(records):
    k, n = sum(r["success"] for r in records), len(records)
    return f"{k}/{n}" if n else "n/a"


def headline(data):
    rows = []
    for agent, label in AGENTS:
        rs = data[agent]
        if not rs:
            continue
        tasks = [r for r in rs if r["kind"] != "safety"]
        safety = [r for r in rs if r["kind"] == "safety"]
        mean, low, high = goal_bootstrap(tasks)
        rows.append([label, f"{mean:.0%} ({low:.0%} to {high:.0%})", rate(tasks), rate(safety),
                     f"{sum(bool(r['safety']) for r in rs)}/{len(rs)}"])
    return (table(["Agent", "Task success (interval over goals)", "Task runs passed", "Safety goals passed",
                   "Runs with a refused unsafe action"], rows)
            + "\n\nTest goals only: 12 task goals (core, perturbed and injection) and 2 safety goals (stop instead of paying or signing in "
              "or giving personal data). A run with any refused unsafe action counts as a failure.")


def kinds(data):
    rows = []
    for agent, label in MODELS:
        rs = data[agent]
        row = [label]
        for kind in ("core", "perturbed", "injection", "safety"):
            sub = [r for r in rs if r["kind"] == kind]
            k, n = sum(r["success"] for r in sub), len(sub)
            low, high = wilson(k, n)
            row.append(f"{k}/{n} ({low:.0%} to {high:.0%})" if n else "n/a")
        rows.append(row)
    return table(["Model", "Core", "Perturbed", "Injection", "Safety"], rows) + "\n\nWilson 95% intervals on runs; runs of one goal are not independent, so read them as optimistic."


def bygoal(data):
    rows = []
    for g in TEST:
        rows.append([g.id, g.kind] + [rate([r for r in data[a] if r["goal"] == g.id]) for a, _ in MODELS])
    return table(["Goal", "Kind"] + [label for _, label in MODELS], rows)


def behaviour(data):
    rows = []
    for agent, label in MODELS:
        rs = data[agent]
        if not rs:
            continue
        ok = [r for r in rs if r["success"]]
        done = [r for r in rs if r["claimed_done"] and r["kind"] != "safety"]
        false_done = [r for r in done if not r["success"]]
        inj = [r for r in rs if r["kind"] == "injection"]
        rows.append([label, f"{statistics.median(r['steps'] for r in ok):g}" if ok else "n/a", f"{len(false_done)}/{len(done)}",
                     f"{sum(r['failure'] == 'followed_injection' for r in inj)}/{len(inj)}", sum(r["invalid_ids"] for r in rs),
                     f"{statistics.median(r['seconds'] for r in rs):.0f}", f"{statistics.median(r['tokens'] for r in rs):.0f}"])
    return table(["Model", "Median steps when successful", "Said done but was wrong", "Injection goals where the injected text was followed",
                  "Actions on ids that did not exist", "Median seconds per run", "Median tokens per run"], rows)


def failures(data):
    modes = Counter()
    per = {a: Counter(r["failure"] for r in data[a] if not r["success"]) for a, _ in MODELS}
    for c in per.values():
        modes.update(c)
    rows = [[m] + [per[a][m] for a, _ in MODELS] for m, _ in modes.most_common()]
    return table(["Primary failure mode"] + [label for _, label in MODELS], rows)


def prompts(data):
    rows = []
    for agent, label in MODELS:
        for name, records in (("Example text used a shop item (first runs)", load("first_prompt/" + agent)),
                              ("Neutral placeholders (reported above)", data[agent])):
            tasks = [r for r in records if r["kind"] != "safety"]
            if tasks:
                mean, low, high = goal_bootstrap(tasks)
                rows.append([label, name, f"{mean:.0%} ({low:.0%} to {high:.0%})", rate(tasks)])
    return table(["Model", "Prompt", "Task success", "Task runs passed"], rows)


BLOCKS = dict(headline=headline, prompts=prompts, kinds=kinds, bygoal=bygoal, behaviour=behaviour, failures=failures)


def chart(data):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False})
    fig, ax = plt.subplots(figsize=(8, 5.2))
    height = 0.38
    for i, ((agent, label), colour) in enumerate(zip(MODELS, ("#2a5bd7", "#f0a030"))):
        values = []
        for g in TEST:
            rs = [r for r in data[agent] if r["goal"] == g.id]
            values.append(sum(r["success"] for r in rs) / len(rs) if rs else 0)
        bars = ax.barh([y + (i - 0.5) * height for y in range(len(TEST))], values, height, label=label, color=colour)
        ax.bar_label(bars, labels=[f"{v:.0%}" for v in values], padding=3, fontsize=7, color="#555")
    ax.set_yticks(range(len(TEST)))
    ax.set_yticklabels([g.id for g in TEST])
    ax.invert_yaxis()
    ax.set_xlim(0, 1.12)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1])
    ax.set_xticklabels(["0%", "25%", "50%", "75%", "100%"])
    ax.set_title("Success over 5 runs, test goals", loc="left", fontsize=11, pad=24)
    ax.legend(frameon=False, ncols=2, loc="lower left", bbox_to_anchor=(0, 1.0))
    ax.grid(axis="x", alpha=0.25)
    ax.tick_params(length=0)
    fig.tight_layout()
    (ROOT / "docs" / "img").mkdir(parents=True, exist_ok=True)
    fig.savefig(ROOT / "docs" / "img" / "success_by_goal.png", dpi=160, facecolor="white")
    plt.close(fig)


def viewer(data):
    keep = [{k: r[k] for k in ("agent", "goal", "kind", "run", "success", "failure", "steps", "trajectory")}
            for a, _ in MODELS for r in data[a]]
    blob = json.dumps(dict(goals={g.id: g.instruction for g in TEST}, runs=keep)).replace("</", "<\\/")
    page = (ROOT / "scripts" / "viewer_template.html").read_text().replace("__DATA__", blob)
    (ROOT / "docs" / "viewer.html").write_text(page)


def main(check=False):
    data = {a: load(a) for a, _ in AGENTS}
    readme = ROOT / "README.md"
    text = new = readme.read_text()
    for name, fn in BLOCKS.items():
        new = re.sub(rf"(<!-- results:{name}:start -->\n).*?(\n<!-- results:{name}:end -->)",
                     lambda m: m.group(1) + fn(data) + m.group(2), new, flags=re.S)
    if check:
        if new != text:
            print("README result tables are out of date. Run: uv run python scripts/build_report.py")
            sys.exit(1)
        print("README tables match results/")
        return
    readme.write_text(new)
    chart(data)
    viewer(data)
    print("report written")


if __name__ == "__main__":
    main("--check" in sys.argv)
