# Engineering Case Study

## Problem

Employee operations are often split across spreadsheets, messaging tools, attendance devices, and disconnected HR applications. Employee360 consolidates those workflows while preserving separate experiences and permissions for platform operators, organization administrators, sub-admins, and employees.

## Engineering constraints

- Tenant data must remain scoped to the correct organization.
- Transactional REST workflows and realtime collaboration must coexist.
- Scheduled jobs must not block browser requests.
- Sensitive employee, payroll, attendance, and asset information needs role-aware access.
- The application must support local development and a production proxy/process model.

## Key decisions

| Decision | Reason | Trade-off |
| --- | --- | --- |
| Modular Django applications | Domain boundaries remain explicit while sharing one transactional database | Requires discipline to prevent cross-domain coupling |
| PostgreSQL as system of record | Strong relational integrity for organization and workflow data | Operationally heavier than an embedded database |
| REST plus WebSockets | REST handles durable commands; Channels handles low-latency events | Two transport paths require consistent authorization |
| Redis for ephemeral and asynchronous work | One component supports Channels and Celery | Redis availability affects realtime events and background jobs |
| Environment-driven configuration | The same code can run locally and in managed infrastructure | Configuration must be validated during deployment |
| React single-page application | Shared components and role-aware routing support complex workflows | Initial bundle and client state require active management |

Detailed records are available in [`docs/adr`](adr/).

## Security model

Authentication uses short-lived JWT access tokens and refresh tokens. Django and DRF enforce authenticated-by-default API access, while domain permissions scope actions by role and organization. Realtime consumers repeat authorization checks before joining groups or broadcasting events. Authentication and password-reset endpoints use scoped throttling, and administrative events are captured for auditability.

The public repository is a sanitized edition: runtime secrets, databases, uploaded media, certificates, logs, deployment bundles, and production backups are excluded from both the working tree and Git history.

## Reliability and quality

- Health endpoint for load balancers and runtime checks
- Database migrations versioned with application changes
- Celery retry and scheduled-work architecture
- Backend unit/integration tests covering domain and authorization behavior
- Focused frontend state tests for realtime chat behavior
- CI across two supported Python and Node.js versions
- CodeQL scanning for Python and JavaScript/TypeScript
- Automated dependency update pull requests
- Reproducible containers for PostgreSQL, Redis, Django, Celery, React, and Nginx

## Validation evidence

The CI pipeline executes Django system checks, verifies that model changes have migrations, runs the backend suite with a coverage report, lints the frontend, runs chat state tests, and produces a production frontend build. Build and coverage outputs are retained as workflow artifacts.

See [`docs/QUALITY.md`](QUALITY.md) for local validation commands and quality gates.

## Remaining work

The project intentionally publishes limitations instead of presenting roadmap items as finished work. High-value next steps are browser-level accessibility tests, a versioned OpenAPI contract, trace/metrics dashboards, load-test baselines, and sanitized demo fixtures.

