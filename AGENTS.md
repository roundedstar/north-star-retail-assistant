# Repository Instructions

## Project purpose
Northstar Retail Store Operations Assistant is a fictional portfolio demo. It demonstrates product thinking and practical AI implementation for frontline retail knowledge access. All sample businesses, policies, documents, evaluation data, and outcomes are fictional. Do not imply production deployment or measured business impact.

## Working agreement
- Treat GitHub Issues as the source of truth for scoped development tasks.
- Before coding, read the full issue and inspect the relevant existing files.
- If requirements conflict, are materially ambiguous, or would require broad changes outside the issue, stop and ask for clarification.
- Keep changes narrowly scoped. Do not perform unrelated refactors, dependency upgrades, or architecture changes.
- Prefer the simplest maintainable implementation; avoid adding dependencies unless the issue justifies them.
- Preserve the existing assistant application and its behaviour unless an issue explicitly asks for changes.
- Do not commit directly to `main`. Create a feature branch named `codex/issue-<number>-<short-slug>`.
- Never force-push, amend commits, or rewrite shared Git history.
- Open a Pull Request when the issue is complete. Do not merge it; a human reviewer approves the merge.

## Data, privacy, and security
- Never read, print, expose, commit, or transmit secrets from `.env`, API keys, credentials, or local configuration.
- Never commit `.env`, virtual environments, `node_modules`, build output, local vector indexes, caches, or generated machine-specific files.
- Use only the fictional sample data already in the repository. Never introduce real employer, client, employee, customer, or confidential data.
- The backend and Knowledge Management routes have no authentication or authorization. Do not expose them publicly or describe the current application as production-ready.
- Do not add analytics, tracking, external form submissions, or third-party scripts unless explicitly approved in an issue.

## Showcase-specific guidance
- The `showcase/` directory is a separate, public-facing case-study website for this project; it must not be coupled to the running Next.js assistant unless an issue explicitly requires it.
- Keep the Showcase self-contained and suitable for static hosting on GitHub Pages.
- Use English for public-facing copy.
- The intended audience includes management consulting, digital transformation, AI product, and business technology recruiters.
- Use an editorial/minimal visual direction with a clear consulting-style narrative. Prioritise readability, restrained typography, whitespace, and responsive layouts over decorative effects.
- Explain the business problem, product thinking, solution design, technical architecture, validation, limitations, and demo/repository links accurately.
- Do not fabricate user research, adoption, accuracy, time savings, ROI, customer testimonials, or business outcomes. Clearly label any illustrative calculation or hypothetical value as hypothetical.
- Do not use AI-generated screenshots as if they were screenshots of the working product. Use real screenshots only if they are available and approved.
- Avoid naming or revealing the user's employer or using any internal/company material.

## Validation
For backend changes, from the repository root with the virtual environment active:
```sh
pytest
```

For frontend changes:
```sh
npm run build --prefix frontend
```

For static Showcase changes, validate all changed HTML/CSS/JS and the production/deployment workflow. If a browser-based visual check is available, check desktop and mobile layouts. Do not claim a browser test was performed if it was not.

Frontend automated tests are not currently configured. Do not claim otherwise.

## Pull Request completion report
In the PR description, include:
1. What changed and why.
2. Files or key areas changed.
3. Validation commands run and their actual results.
4. Any limitations, risks, or follow-up work.
5. The related issue number.

Keep the PR focused and do not merge it.
