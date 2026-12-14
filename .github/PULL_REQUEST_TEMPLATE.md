## What and why

<!-- What this changes, and the reason. Link the issue if there is one. -->

## How it was checked

<!-- Commands you ran and what you looked at in the browser. -->

- [ ] `python scripts/backend.py check --slice all` (or the slice you touched)
- [ ] `npm run lint`, `npm test`, `npm run format:check`, `npm run build` in `frontend/`

## Checklist

- [ ] Targets the `dev` branch
- [ ] Anything that changes Portal stays off by default and goes through a preview and a confirmation
- [ ] No real Portal addresses, account names, tokens or customer data (use `portal.example.com`)
- [ ] Docs, `.env.example` and `CHANGELOG.md` updated if behaviour or settings changed
