# FaultAgent: Evidence-Guided Exploration of Residual Fault Obligations in Microservices

**Artifact and Replication Package**

This repository contains the replication package for *"FaultAgent: Evidence-Guided Exploration of Residual Fault Obligations in Microservices"*. It provides the standalone offline three-valued coverage solver (full-scan and indexed implementations), the history-aware positive filter (`HA-EQ`), query benchmarks, blind human audit annotations, synthetic scalability and partition-limit measurements, archived online experiment summaries, supplementary figures, prompt/schema/contract definitions, and pinned deployment image digests.

All offline verification scripts use only the Python standard library (Python 3.9+) and require no Kubernetes cluster, cloud account, LLM API key, or network access.

---

## Quick Start (Offline Verification)

Run the following commands from the repository root:

```sh
# 1. Replay all 899 EvidenceJoint queries (Scan == Indexed: 899/899; HA-EQ: 732/899)
python3 -B core/replay.py

# 2. Verify all 40 original runs, 6,310 index parity checks, 129/15 gate audit,
#    RQ4 case observations, and the 100-query blind audit (100/100, kappa = 1.00)
python3 -B core/check.py

# 3. Verify Figure 4 (business.tex) labels against archived cancellation replay observations
python3 -B core/check_diagrams.py

# 4. Verify the 180 post-freeze balanced synthetic queries (180/180 for Scan & Indexed; 93/180 for native HA-EQ)
python3 -B post_freeze_validation/validate.py
```

---

## Paper-to-Artifact Mapping

| Paper Section / Element | Content | Artifact Path |
|---|---|---|
| **RQ1 — Table 2** | 899 EvidenceJoint queries (779 historical + 120 controlled), FS/Extended aggregates, `HA-EQ` replay | `core/replay.py`, `core/joint.jsonl`, `core/semantics.json`, `core/historical.json` |
| **RQ1 — Blind Audit** | 100-query proportional stratified sample (`seed=20270111`) and independent annotations (`100/100`, kappa = 1.00) | `core/blind_audit.json`, verified by `core/check.py` |
| **RQ1 — Post-Freeze Synthetic** | 180 balanced queries (60 TRUE / 60 FALSE / 60 UNKNOWN, `seed=20261230`, 7 mechanism families) | `post_freeze_validation/` (`unseen_180.jsonl`, `validate.py`, `summary.json`) |
| **RQ2 — Figure 3 & Scaling** | 6,310 archived parity checks, live snapshot timings, 500–10,000 selective & low-selectivity scaling, append-order check, 8,192 partition limit | `core/parity.json`, `core/timing.json`, `scalability_benchmarks/` |
| **RQ3 — Tables 1, 3, 4** | 37 original comparative runs + 3 stateful sessions, pre-injection gate audit (15/69 blocks), prefix curves & per-pair frontier plots | `core/runs.json`, `core/pairs.json`, `core/curves.json`, `core/decisions.json`, `supplementary_figures/` |
| **RQ3 — Table 5 (`Full` vs `FA-HA-EQ`)** | 6 paired TrainTicket runs with partially masked trivalent histories (19 vs. 9 initial gaps closed, `p = 0.03125`) | `online_followup_tt/mixed_trivalent_ha_eq.json` |
| **RQ3 — Table 6 (Compact Ablation)** | 6 `FA-no-C2-compact` runs (952,241 tokens) + 0-token `Det-Solver` baseline | `online_followup_tt/compact_history_ablation.json`, `online_followup_tt/det_solver_summary.json` |
| **RQ4 — Figure 4 & Case Studies** | Fixed 11-step cancellation replays (`ack.json`), refund tests (`refund.json`), and OTel connection intervention (`rpc.json`) | `core/ack.json`, `core/refund.json`, `core/rpc.json`, `core/diagrams/business.tex` |
| **Methodology & Testbed** | System prompts, typed action schemas, verification contracts/projections, pinned OTel Demo & TrainTicket (`313886e`) image digests | `prompts_contracts_env/` |

---

## Repository Structure

```text
.
├── core/                         # Standalone offline solver, HA-EQ, 899 queries, 100-query blind audit,
│   ├── solver/                   #   40 original run summaries, RQ4 observations, verification scripts,
│   ├── diagrams/                 #   and editable TikZ sources for Figures 1–4 (including index_fig.tex)
│   ├── replay.py                 #   (Python stdlib only)
│   ├── check.py                  #   (Python stdlib only)
│   ├── check_diagrams.py         #   (Python stdlib only)
│   └── tables.py                 #   Generates LaTeX fragments for original-study tables
├── post_freeze_validation/       # 180 post-freeze balanced synthetic queries, generator spec, lock hashes,
│                                 #   per-query outputs, and offline verification script
├── scalability_benchmarks/       # 500–10,000 selective & low-selectivity timing CSVs, tracemalloc peaks,
│                                 #   40-query append-order consistency, and 8,192 partition-limit data
├── online_followup_tt/           # 12 paired Full vs. FA-HA-EQ runs, 6 FA-no-C2-compact runs,
│                                 #   and Det-Solver deterministic selection summary
├── supplementary_figures/        # Rendered prefix curves (prefix.pdf) and per-pair frontier plot
│                                 #   (frontier.pdf) omitted from the 18-page main text, plus SVG/JSON sources
└── prompts_contracts_env/        # System prompts (Full & ablation), typed action schema,
                                  #   verification contracts/projections, and pinned container image digests
```

---

## Rebuilding Vector Figures (Optional)

All four manuscript figures (`example.pdf`, `architecture.pdf`, `index.pdf`, `business.pdf`) can be rebuilt from their standalone TikZ sources using TeX Live with `standalone`, `tikz`, `libertine`, `newtxmath`, `fontawesome5`, and `inconsolata`:

```sh
cd core/diagrams
pdflatex -interaction=nonstopmode -halt-on-error example.tex
pdflatex -interaction=nonstopmode -halt-on-error architecture.tex
pdflatex -interaction=nonstopmode -halt-on-error index_fig.tex
pdflatex -interaction=nonstopmode -halt-on-error business.tex
```

The supplementary plots (`supplementary_figures/prefix.pdf` and `frontier.pdf`) include their editable SVG sources, JSON plot inputs, and an optional zero-dependency Node.js/Inkscape renderer under `supplementary_figures/figure-source/`.

---

## Scope and Data Handling

- **Offline vs. live replication**: All coverage verdicts, blind audit checks, statistical summaries, and scalability benchmarks are directly reproducible offline using the included data and standalone solver code. Live fault-injection execution requires a Kubernetes cluster with Chaos Mesh, deployed OpenTelemetry Demo and TrainTicket (`313886e`) benchmarks (pinned image digests in `prompts_contracts_env/deployment_image_digests.csv`), and LLM API access.
- **Identifiers and exclusions**: Opaque aliases preserve identity, cohort, epoch, unit, and window equality as well as evidence-reference presence. Cluster-specific operational identifiers, raw model provider messages, account credentials, and private logs are omitted.
