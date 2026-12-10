---
name: hydrotest-development
description: Maintain or extend this hydrostatic test web & desktop platform with spec-first calculation discipline, awareness of the repo package structure (hidrostatik_test + webapp/backend + webapp/frontend), and mandatory regression validation. Use when changing formulas, web API/UI, packaging, reports, or project structure in this repository.
---

# Hydrotest Development

Use this skill for general development work in this repo.

## First reads

1. Read `../../tasks/todo.md`.
2. Read `../../tasks/lessons.md`.
3. Read `../../docs/spec/ngtl_5007_hydrostatic_analysis.md` before changing formulas or acceptance logic.
4. Read `../../docs/ui_ergonomics.md` before changing the operator workflow.

## Working rules

- Keep domain/core calculation code under `../../hidrostatik_test/`, FastAPI backend under `../../webapp/backend/`, and React/TS frontend under `../../webapp/frontend/`.
- Keep tests under `../../tests/` and `../../webapp/backend/tests/`.
- Keep spec and workflow notes under `../../docs/`.
- Do not put new source files inside `../../dist/`.
- Treat formula, constant, or internet-facing upload/auth/CORS changes as safety- and security-relevant.
- If a formula or API contract changes, update tests and OpenAPI/TS types in the same change.

## Validation

- Run `pytest` across `../../tests/` and `../../webapp/backend/tests/`.
- Run `python3 -m ruff check .`, `python3 -m ruff format --check .`, and `python3 -m mypy --ignore-missing-imports webapp/backend/app`.
- If API or frontend changed, run `npm run check:api` and `npm run check:api-types` in `../../webapp/frontend/`.
