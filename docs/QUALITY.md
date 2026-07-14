# Quality Strategy

## Automated gates

Every pull request and main-branch push runs:

1. Django configuration checks.
2. Migration drift detection with `makemigrations --check --dry-run`.
3. The backend test suite on Python 3.11 and 3.12 with a coverage report.
4. ESLint, focused frontend tests, and the production build on Node.js 20 and 22.
5. CodeQL analysis for Python and JavaScript/TypeScript.

Dependabot checks Python and npm dependencies weekly and GitHub Actions monthly.

## Local validation

Backend:

```bash
cd backend
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

Frontend:

```bash
cd frontend
npm ci
npm run lint
npm run test:chat
npm run build
```

Full container stack:

```bash
cp .env.example .env
docker compose up --build
```

Open `http://localhost:8080`. The backend health endpoint is available through the proxy at `http://localhost:8080/api/healthz/`.

## Review checklist

- Authorization is tested across roles and organization boundaries.
- Schema changes include migrations and backward-compatibility notes.
- Realtime groups cannot be joined without equivalent REST authorization.
- Background tasks are idempotent where retries are possible.
- User-facing changes include keyboard, responsive, empty, loading, and error states.
- Logs and errors exclude credentials and unnecessary personal data.
- No runtime data, generated output, or secrets enter version control.

