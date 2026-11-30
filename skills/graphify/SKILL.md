---
name: graphify
description: >-
  Deterministic AST codebase knowledge graph, call-graph analyzer, impact
  mapping, and Graphify-Labs knowledge graph workflow for HYDRO. Indexes files,
  classes, methods, imports, SQLite tables, and maps affected downstream
  consumers and linked test suites, with Graphify-Labs extraction/query
  references in references/.
---

# Graphify (HYDRO Knowledge Graph & Impact Analyzer)

Graphify turns the HYDRO codebase, docs, and test suite into a queryable
knowledge graph using deterministic AST analysis (local script) and optional
full `graphify` CLI / knowledge-graph workflows (`references/`).

## Local HYDRO Commands (Zero-Dependency, Instant)

Run these from the `HYDRO/` repository root:

```bash
# Rebuild knowledge graph snapshot (.graphify/graph.json)
python3 skills/graphify/scripts/graphify.py build

# Impact analysis for a file or symbol
python3 skills/graphify/scripts/graphify.py impact hidrostatik_test/domain/hydrotest_core.py
python3 skills/graphify/scripts/graphify.py impact evaluate_pressure_variation_test

# Find callers of a function or class
python3 skills/graphify/scripts/graphify.py callers _refresh_live_coefficients

# Tests linked to a module
python3 skills/graphify/scripts/graphify.py test-map hydrotest_core

# Graph metrics and DB table usage
python3 skills/graphify/scripts/graphify.py stats
```

## Upstream Graphify-Labs Workflow (`references/`)

When doing deeper multi-modal or community-clustered knowledge-graph analysis
(`graphify-out/graph.json`, `GRAPH_REPORT.md`, `query`, `path`, `explain`):

- `references/extraction-spec.md` — `EXTRACTED` / `INFERRED` / `AMBIGUOUS` edge tagging and god-node / community detection rules
- `references/query.md` — BFS (`query`) / DFS (`--dfs`) / `path` / `explain` traversal rules
- `references/update.md` — Incremental `--update` / `--force` rebuild semantics
- `references/exports.md` — HTML, SVG, GraphML, Neo4j, FalkorDB, Obsidian exports
- `references/hooks.md`, `references/add-watch.md`, `references/github-and-merge.md`, `references/transcribe.md`

## Standard Workflow in HYDRO

1. Run `python3 skills/graphify/scripts/graphify.py build` to refresh `.graphify/graph.json`.
2. Run `impact <target>` and `callers <symbol>` before modifying any signature, schema, or service.
3. Run `test-map <module>` to identify linked test suites before verification.
4. For architectural deep dives, tag relationships as `EXTRACTED` (AST-verified) vs `INFERRED` (cross-layer / runtime).
