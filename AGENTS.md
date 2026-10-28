# Folio workspace

- `doc/` contains original course requirements. Preserve these documents.
- Frontend: React + TypeScript in `src/`. Backend: Python/FastAPI in `backend/`; agent and verification logic in `backend/agent/`. Use `.venv` and `requirements.txt`. `legacy/node-backend/` is an archived reference, never part of runtime.
- Preserve the user-approved utility visual direction: white/soft gray surfaces with pale lavender, dark sans-serif text (Be Vietnam Pro), restrained purple for actions, thin rules and compact controls. Desktop is primary. The user changed the original blue accent to light purple; keep green/amber/red for semantic states. Open on the article list; show evidence on demand. Avoid olive styling, serif headings, neon, gradients and generic dashboard cards. The Home preview may use the requested shallow paper-stack depth and bounded pointer tilt; avoid continuous decorative animation.
- Do not repeat visible workspace page titles or generic descriptive subtitles below the breadcrumb. Keep the accessible page heading visually hidden; place actions with the table, filters, or related data. Preserve real article titles and public Home copy. Keep queue totals with their filters, and the next-article shortcut compact.
- Keep all demo/provider labels accurate. Do not present fixtures as real LLM output, real fact-checks or real AI visibility measurements.
- Keep approval checks on the server. Do not publish drafts automatically or send data to external services without a requested integration.
- Keep eval answer keys in `evals/` out of runtime agent/retriever inputs. Runtime sources must not expose oracle fields such as `flagged`, `kind=trap`, or gold verdicts.
- Automated tests and `npm run eval` must not read `.env` or call a model/search provider. Use stub clients for provider contract tests and label fixture measurements accurately.
- Runtime data belongs in ignored `.local/`; secrets belong in ignored `.env`, with placeholders in `.env.example`.
- Run `npm test`, `npm run build`, and `npm run eval` after relevant functional changes. The small offline eval is separate from course-sized evaluation and must not be presented as AI model performance.
