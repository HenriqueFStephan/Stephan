# Navigation for agents

| Path | What it is |
|------|------------|
| `frontend/src/app/app.routes.ts` | Public routes. `/studio` is hidden from the header. |
| `frontend/src/app/core/api.service.ts` | The only HTTP client. Base URL is `environment.apiUrl`. |
| `frontend/src/environments/` | Dev points at `localhost:8000`. Production is generated. |
| `backend/app/main.py` | App factory, `/health`, `/api/v1/status`. |
| `backend/app/api/v1/contact.py` | Contact form. Writes `backend/data/messages.jsonl`. |
| `backend/app/api/v1/studio.py` | Studio gate and issue creation. |
| `.cursor/skills/studio-mode/SKILL.md` | Required when a public page, its copy, or its layout changes. `/studio` frames the live site and must be updated in that same change. |
| `frontend/src/app/features/company/` | Company portal at `/empresa`. Header Login. |
| `frontend/src/app/features/billing/` | Signup at `/cadastro`. The header register link lands here. The monthly fee follows how many forms the cycle covers, so signup does not choose a plan or a payment method. Supplier facts stay in `offer.config.ts`. |
| `backend/app/api/v1/orders.py` | Stores a signup in `backend/data/orders.jsonl` and sends the confirmation email. Does not charge. No card fields. No plan is chosen on signup. The access stays closed until `/confirmar` opens it. |
| `backend/app/api/v1/cnpj.py` | Public CNPJ lookup for `/cadastro`. Fills company and address. Does not return partners or store the number. |
| `backend/app/api/v1/company.py` | Company login, confirmation, and password reset. `internal` and `hse-it` do not share invitations. Those two accounts are already confirmed. The `internal` login can list companies and place or send a list on another company's own round, and close a company's open round to start the next (`close_round_and_open_next` in `campaign_store.py`; see `docs/COMPANY_PORTAL.md`). |
| `frontend/src/app/features/account/` | `/confirmar` opens a signup from the email link. `/senha` asks for a reset and, with `?t=`, stores the new password. |
| `backend/app/db/schema.sql` | PostgreSQL schema for the HSE campaign. |
| `docs/TOOL.md` | `/tool` campaign: anonymity, upload formats, local and Lightsail PostgreSQL. |
| `frontend/src/app/features/modeloq/` | `/modeloq`. UNICAMP revalidation: the study consent term, Anexo B, then the HSE-IT items. Hidden from the header. Posts nothing. |
| `frontend/src/app/features/legislation/` | `/legislacao`. The home legislation copy, then the NR-1 chronology in `law-updates.json`. A weekly run appends a real amendment; a week with none leaves the page as it is. |
| `docs/COMPANY_PORTAL.md` | Demo account, simulated forms, and the plan for real data. |
| `backend/app/services/results_export.py` | The Excel download of a round or of all rounds (`GET /company/results/export`, admin per company at `/company/accounts/{slug}/results/export`). Aggregate sheets built on `overview_for_round`, plus an anonymous `Respostas` sheet with each form's raw marks (`Perguntas` is its legend). Formula-safe text cells. See `docs/COMPANY_PORTAL.md`. |
| `backend/app/core/config.py` | Settings from `debt.txt` / `backend/.env`. |
| `.github/workflows/` | Lightsail deploy, weekly NR-1 check, legislation page, public link check, issue solver. |
| `docs/NFSE.md` | National service invoice: tags, Simples Nacional, Fator R, and what emission still needs. |
| `docs/research/` | Destination for `[POST]` briefings. |

Public copy lives in `frontend/src/app/core/i18n/messages.ts`. Do not invent the partners' names.
