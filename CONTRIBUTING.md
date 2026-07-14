# Contributing to Employee360

Thank you for helping improve Employee360.

## Development workflow

1. Fork the repository and create a branch from `main`.
2. Copy `.env.example` to `.env` and use local-only credentials.
3. Keep changes focused and include tests for changed behavior.
4. Run backend and frontend validation before opening a pull request.
5. Complete the pull-request template and describe any migration or configuration impact.

## Branch and commit conventions

Use short, descriptive branch names such as `feature/attendance-export` or `fix/chat-scroll`. Write imperative commits that explain one logical change, for example `Add attendance correction validation`.

## Quality checks

```bash
cd backend
python manage.py check
python manage.py test

cd ../frontend
npm ci
npm run lint
npm run test:chat
npm run build
```

## Database migrations

Commit schema migrations with model changes. Verify both forward migration and a clean database setup. Do not add production dumps, SQLite files, media, or generated backups.

## Security and privacy

Never commit `.env` files, credentials, private certificates, production URLs containing secrets, employee information, or screenshots with real data. Report vulnerabilities privately according to [SECURITY.md](SECURITY.md).

## Style

- Follow existing Django/DRF and React patterns.
- Keep authorization and organization boundaries explicit.
- Prefer small reusable components and service functions.
- Add comments only where behavior is not clear from the code.
- Preserve responsive and keyboard-accessible behavior.
