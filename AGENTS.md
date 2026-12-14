# Folia workspace

- UI: theo `docs/UI_RULES.md`. Không em/en dash, không `a / b` (viết `a/b`), không `&` trong chữ tiếng Việt, không hex ngoài `tokens.css`, mọi `select` định kiểu ở `styles-controls.css`. Chạy `npm run lint:ui` trước khi xong.

- `doc/` contains original course requirements. Preserve these documents.
- Frontend: React + TypeScript in `src/`. Backend: Python/FastAPI in `backend/`; agent and verification logic in `backend/agent/`. Use `.venv` and `requirements.txt`. `legacy/node-backend/` is an archived reference, never part of runtime.
- Use the Folia palette: warm paper background, ivory reading and writing surfaces, dark brown text, terracotta primary actions, and pale peach selections. The logo uses a folded paper ribbon inside a terracotta square. Use Newsreader for article titles and draft text in reading and editing views. Use Be Vietnam Pro for the wordmark, controls, metadata, and other interface text. Use thin rules and compact controls. Desktop is primary. Keep green, amber and red for semantic states. Open the article list when entering a newsroom and show evidence on demand. Avoid neon, gradients and generic dashboard cards. The public Home preview may use the requested shallow paper-stack depth and bounded pointer tilt. Avoid continuous decorative animation.
- Do not repeat visible workspace page titles or generic descriptive subtitles below the breadcrumb. Keep the accessible page heading visually hidden; place actions with the table, filters, or related data. Preserve real article titles and public Home copy. Keep queue totals with their filters, and the next-article shortcut compact.
- Keep all demo/provider labels accurate. Do not present fixtures as real LLM output, real fact-checks or real AI visibility measurements.
- Keep approval checks on the server. Do not publish drafts automatically or send data to external services without a requested integration.
- Keep eval answer keys in `evals/` out of runtime agent/retriever inputs. Runtime sources must not expose oracle fields such as `flagged`, `kind=trap`, or gold verdicts.
- Automated tests and `npm run eval` must not read `.env` or call a model/search provider. Use stub clients for provider contract tests and label fixture measurements accurately.
- Runtime data belongs in ignored `.local/`; secrets belong in ignored `.env`, with placeholders in `.env.example`.
- Run `npm test`, `npm run build`, and `npm run eval` after relevant functional changes. The small offline eval is separate from course-sized evaluation and must not be presented as AI model performance.
