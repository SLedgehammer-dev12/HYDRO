# HYDRO (Hidrostatik Test Değerlendirme) — Agent Guide

Bu dosya hem **Google Antigravity** hem de **OpenCode** ajanları için proje rehberidir. Beceriler tek kaynaktan `skills/` altında tutulur; `.agents/skills` (Antigravity) ve `.opencode/skills` (OpenCode, ek olarak `opencode.json` `skills.paths`) sembolik linkleri üzerinden her iki araç tarafından okunur.

## 0. Oturum Başlangıç Kuralı (Graphify)
- Her yeni oturumun başında kod tabanını taramadan önce varsa `.graphify/GRAPH_REPORT.md` dosyasını oku.
- Herhangi bir çekirdek modül, API uç noktası, servis veya veritabanı tablosunu değiştirmeden önce `python3 skills/graphify/scripts/graphify.py impact <hedef>` ve `test-map <modül>` komutlarıyla etki alanını kontrol et; kapsamlı değişikliklerden sonra `python3 skills/graphify/scripts/graphify.py build` ile bilgi grafiğini tazele.

## 1. Proje Mimarisi
- **Web Frontend:** React + TypeScript + Vite + `lucide-react` + Framer Motion (`webapp/frontend/src/`, `webapp/frontend/package.json`)
- **Web Backend:** FastAPI (`webapp/backend/`, `webapp/run_web.py`)
- **Masaüstü / Çekirdek:** `Hidrostatik_Test_Chat.py`, `hidrostatik_test/`

## 2. Mevcut Beceriler (Antigravity & OpenCode)

### Projeye Özgü Çekirdek Beceriler
- **`hydrotest-development`** (`skills/hydrotest-development/SKILL.md`): NGTL / hidrostatik test hesaplama ve paket geliştirme disiplini.
- **`hydrotest-spec-audit`** (`skills/hydrotest-spec-audit/SKILL.md`): NGTL 5007 formül ve kabul kriteri denetimi.
- **`hydrotest-ui-review`** (`skills/hydrotest-ui-review/SKILL.md`): Operatör iş akışı, birim/işaret uyumu ve arayüz incelemesi.
- **`stageshow`** (`skills/stageshow/SKILL.md`, OpenCode `/stageshow`): Ürün arayüzü illüstrasyonları, özellik kartları ve walkthrough animasyonları.

### Graphify (`Graphify-Labs/graphify` + HYDRO AST)
- **`graphify`** (`skills/graphify/SKILL.md`, OpenCode `/graphify`): Deterministik AST kod tabanı bilgi grafiği (`skills/graphify/scripts/graphify.py`) ve `Graphify-Labs/graphify` bilgi grafiği referansları (`skills/graphify/references/`).

### UI/UX Pro Max (`nextlevelbuilder/ui-ux-pro-max-skill`)
- **`ui-ux-pro-max`** (`skills/ui-ux-pro-max/SKILL.md`, OpenCode `/ui-ux-pro-max`): Aranabilir tasarım zekâsı (`scripts/search.py`, 51 aktif stil, 194 palet, 74 font çifti, 141 UX kuralı, 25 grafik tipi, 23 stack).
- **`design`**, **`design-system`**, **`ui-styling`**, **`brand`**, **`banner-design`**, **`slides`**: Tasarım sistemi, görsel hiyerarşi, stil/token ve sunum eşlikçi becerileri.

### Superpowers (`obra/superpowers`)
- **`using-superpowers`** (`skills/using-superpowers/SKILL.md`, OpenCode `/superpowers`), **`brainstorming`**, **`writing-plans`**, **`executing-plans`**, **`subagent-driven-development`**, **`dispatching-parallel-agents`**, **`test-driven-development`**, **`systematic-debugging`** (OpenCode `/systematic-debugging`), **`verification-before-completion`**, **`requesting-code-review`**, **`receiving-code-review`**, **`finishing-a-development-branch`**, **`using-git-worktrees`**, **`writing-skills`**, **`diagnosing-superpowers`**.

### Engineering & Productivity (`mattpocock/skills`)
- **Mühendislik:** `ask-matt`, `code-review` (OpenCode `/code-review`), `codebase-design`, `diagnosing-bugs`, `domain-modeling`, `grill-with-docs`, `implement`, `implement-spec`, `improve-codebase-architecture`, `pr`, `prototype`, `research`, `retro`, `tdd`, `to-spec`, `to-tickets`, `triage`, `wayfinder`, `wizard`.
- **Üretkenlik & Araçlar:** `grill-me`, `grilling`, `handoff`, `teach`, `to-questionnaire`, `wait-what`, `writing-for-agents`, `setup-pre-commit`.

### Humanizer (`blader/humanizer`)
- **`humanizer`** (`skills/humanizer/SKILL.md`, OpenCode `/humanizer`): Yapay zekâ kalıplarından arındırılmış, doğrudan ve net teknik/editöryel metin düzenleme becerisi.
