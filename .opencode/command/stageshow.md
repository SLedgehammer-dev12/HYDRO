---
description: Build polished faux product UI illustrations, hero cards, cursor walkthroughs, and animated UI demos with Stageshow
---

Build or refine the requested product UI illustration, feature card, bento grid, or animated cursor walkthrough ($ARGUMENTS).

Follow the Stageshow skill in `skills/stageshow/SKILL.md` and this repository's host integration guide in `skills/stageshow/references/project-adaptation.md`:
1. Read `skills/stageshow/SKILL.md` and `skills/stageshow/references/project-adaptation.md` first.
2. Choose the closest gold example under `skills/stageshow/examples/`, read `skills/stageshow/references/craft.md` and `skills/stageshow/references/framing.md`, and adapt tokens/chrome/copy to this project's web UI.
3. Integrate into this project using the stack pattern in `references/project-adaptation.md` (direct React `kit/` import for React frontends, or standalone Stageshow playground build / `st.components.v1.html` / static embed / filmed still for FastAPI, HTML/JS, and Streamlit hosts).
4. Verify with `npm --prefix skills/stageshow run typecheck`, `npm --prefix skills/stageshow run check:css`, and `node skills/stageshow/scripts/film.mjs ... --gate` until rehearsal passes.
