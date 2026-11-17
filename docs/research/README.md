# StructRAG research documentation

Material for writing the paper. Every number in a report traces back to the logged run files.

| Document | Use it for |
|---|---|
| [PROJECT_REPORT.md](PROJECT_REPORT.md) | **Start here.** The whole project in one document: what was built, development history, all main results, published context, limitations, supported claims |
| [paper/StructRAG_paper.pdf](paper/StructRAG_paper.pdf) | The report as an IEEE-style two-column paper (A4). Source: `paper/StructRAG_paper.md`; rebuild with `python scripts/paper_figures.py` and `python scripts/paper_to_pdf.py docs/research/paper/StructRAG_paper.md` |
| [paper/StructRAG_paper_v2.pdf](paper/StructRAG_paper_v2.pdf) | Newer version of the paper with the prose rewritten from the user's Word draft (`struct.docx`); tables, figures and references as in the first version, minus the published-results section. Source: `paper/StructRAG_paper_v2.md` |
| [RESULTS.md](RESULTS.md) | Full result tables: retrieval, ablations, answers with three answer models, efficiency |
| [V2_DEVELOPMENT.md](V2_DEVELOPMENT.md) | Every development-split decision (v2 fixes F1–F8, calibration, freeze) |
| [ERROR_ANALYSIS.md](ERROR_ANALYSIS.md) | Failure modes found in the traces and how each was handled |
| [ARCHITECTURE.md](ARCHITECTURE.md) | The method section: every stage, algorithm, formula and default parameter |
| [EXPERIMENTS.md](EXPERIMENTS.md) | The experimental setup: research questions, benchmark and subset, baselines, ablations, stages, reproduction commands, logging |
| [METRICS.md](METRICS.md) | Metric definitions with formulas, worked examples and caveats |
| [RELATED_WORK_NOTES.md](RELATED_WORK_NOTES.md) | Verified published MMLongBench-Doc numbers and how to position StructRAG |
| [LIMITATIONS.md](LIMITATIONS.md) | Threats to validity |
| [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md) | Journal of runs, auto-appended on every report |
| `data/experiments/<run>/report/` | Generated tables (CSV + LaTeX), figures, `results.md`, `summary.json` |
