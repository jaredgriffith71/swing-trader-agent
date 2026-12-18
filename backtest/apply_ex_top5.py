"""
Apply the ex-top-5 check to Phases 1-2 retroactively (DISCOVERY_PLAN.md):
disqualify-only, no trials, no re-run of the families. Re-creates each saved
best variant on discovery data, computes P&L without its top 5 trades in both
segments, and can only turn a verdict down.
"""

import json
import re

import data
import engine
import exit_set
import report
from strategies import momentum, trend

CLASSES = {c.name: c for mod in (momentum, trend) for c in vars(mod).values()
           if isinstance(c, type) and getattr(c, "name", "")}

if __name__ == "__main__":
    bars = data.load_discovery()
    seg = report.segments()
    for family in ("momentum", "trend"):
        path = report.RESULTS / f"family_{family}.json"
        rows = json.loads(path.read_text())
        table, verdicts = [], []
        for r in rows:
            cls = CLASSES[r["strategy"]]
            params = {k: v for k, v in r["params"].items() if k != "exit"}
            s = exit_set.apply(cls(**params), r["params"]["exit"])
            ex = {name: report.ex_top5_pnl(engine.run(s, bars, a, b, report.CONSERVATIVE)) for name, (a, b) in seg.items()}
            applies = report.is_stock_strategy(cls)
            ok = (not applies) or (ex["in_sample"] > 0 and ex["validation"] > 0)
            r["checks"]["ex_top5"] = ok
            before = r["underlying_verdict"]
            if not ok and before == "advance":              # disqualify-only: never up
                r["underlying_verdict"] = "needs work"
            r["verdict"] = report.NOT_ELIGIBLE if r["survivorship"] == "upper bound" else r["underlying_verdict"]
            failed = [report.CHECK_LABELS[k] for k, v in r["checks"].items() if not v]
            verdicts.append(report.verdict_line(r["strategy"], r["verdict"], r["underlying_verdict"], failed))
            table.append(f"| {r['strategy']} | " + (f"${ex['in_sample']:,.0f} | ${ex['validation']:,.0f} | "
                         f"{'pass' if ok else '**fail**'}" if applies else "— | — | not applicable (ETFs)")
                         + f" | {before} → {r['underlying_verdict']} |")
        path.write_text(json.dumps(rows, indent=2))

        md_path = report.REPORTS / f"family_{family}.md"
        md = md_path.read_text()
        md = re.sub(r"(## 8\. Verdicts\n\n)(.*?)(\n\n## 9\.)", lambda m: m.group(1) + "\n".join(verdicts) + m.group(3),
                    md, flags=re.S)
        md = re.sub(r"\n## 10\. Ex-top-5 check.*", "", md, flags=re.S)
        md += ("\n\n## 10. Ex-top-5 check (applied retroactively, disqualify-only)\n\n"
               "Added to the plan after Phase 2: a stock strategy's P&L without its 5 most profitable trades must be "
               "positive in both segments. Applied to the saved best variants without re-running the family; it can "
               "turn a verdict down, never up. Section 8 above includes it.\n\n"
               "| Strategy | In-sample P&L without top 5 | Validation P&L without top 5 | Check | Underlying verdict |\n"
               "|---|---|---|---|---|\n" + "\n".join(table) + "\n")
        md_path.write_text(md)
        print(f"== {family} ==\n" + "\n".join(table))
    report.leaderboard()
