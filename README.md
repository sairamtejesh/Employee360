# Employee360

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-5-092E20?logo=django&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=111827)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green.svg)
[![CI](https://github.com/sairamtejesh/Employee360/actions/workflows/ci.yml/badge.svg)](https://github.com/sairamtejesh/Employee360/actions/workflows/ci.yml)
[![CodeQL](https://github.com/sairamtejesh/Employee360/actions/workflows/codeql.yml/badge.svg)](https://github.com/sairamtejesh/Employee360/actions/workflows/codeql.yml)

Employee360 is a full-stack employee management and productivity platform. It brings workforce administration, project delivery, attendance, communication, and operational reporting into one responsive application with dedicated super-admin, organization-admin, and employee experiences.

> This repository is a sanitized portfolio edition. It contains no production database, uploaded media, credentials, private certificates, or deployment archives.

## Table of contents

- [Highlights](#highlights)
- [Engineering proof](#engineering-proof)
- [Architecture](#architecture)
- [Technology stack](#technology-stack)
- [Repository structure](#repository-structure)
- [Getting started](#getting-started)
- [Environment configuration](#environment-configuration)
- [Testing](#testing)
- [API overview](#api-overview)
- [Security](#security)
- [Screenshots](#screenshots)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License](#license)

## Highlights

- Multi-tenant organization and employee management
- Role-based workspaces for super admins, organization admins, sub-admins, and employees
- JWT authentication, password workflows, and configurable OTP login
- Projects, teams, task assignment, workflow states, time tracking, and task discussions
- Real-time team chat using Django Channels and WebSockets
- Attendance tracking, shift/location configuration, correction requests, and automation
- Leave requests, balances, approval workflows, monthly credits, and holiday calendars
- Asset inventory, assignment history, invoice attachments, and employee asset views
- Payslips, workplace policies, work updates, notifications, and web push support
- Dashboard analytics and operational reports
- Cafeteria menus, bookings, reminders, feedback, and administration
- Optional AI employee copilot with Ollama or Groq providers
- Responsive React interface designed for desktop and mobile workflows

## Engineering proof

This repository shows how the system is engineered, not only what appears in the UI:

- Automated backend validation on Python 3.11 and 3.12
- Automated frontend validation on Node.js 20 and 22
- CodeQL scanning for Python and JavaScript/TypeScript
- Dependabot updates for backend, frontend, and CI dependencies
- Reproducible six-service Docker stack with health checks
- Explicit architecture decisions and documented engineering trade-offs
- Sanitized public history with secrets and runtime data excluded

Read the [engineering case study](docs/ENGINEERING_CASE_STUDY.md), [quality strategy](docs/QUALITY.md), and [architecture documentation](docs/ARCHITECTURE.md).

## Architecture

```mermaid
flowchart LR
    UI[React + Vite SPA] -->|REST / JWT| API[Django REST Framework]
    UI <-->|WebSocket| ASGI[Daphne + Django Channels]
    API --> DB[(PostgreSQL)]
    API --> CACHE[(Redis)]
    ASGI --> CACHE
    CACHE --> WORKER[Celery worker]
    SCHEDULER[Celery beat] --> WORKER
    API -. optional .-> OBJECTS[S3-compatible storage]
    API -. optional .-> AI[Ollama / Groq]
```

The backend is an ASGI-first Django application. REST endpoints handle transactional workflows while Channels delivers presence, chat, and notification events. Celery processes scheduled and asynchronous work through Redis.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for additional detail.

## Technology stack

| Layer | Technologies |
| --- | --- |
| Backend | Python, Django, Django REST Framework, Daphne |
| Realtime | Django Channels, Channels Redis, WebSockets |
| Data | PostgreSQL, Redis |
| Background jobs | Celery, Celery Beat |
| Frontend | React 18, Vite, Tailwind CSS, Axios, Recharts |
| Authentication | Simple JWT, password authentication, configurable OTP |
| Files and exports | Local/S3-compatible attachments, OpenPyXL, ReportLab |
| Deployment | Docker Compose, Nginx, systemd templates |
| Optional AI | Ollama or Groq-compatible chat completion provider |

## Repository structure

```text
Employee360/
├── backend/                 # Django project and domain applications
│   ├── accounts/            # Identity, roles, authentication, audit logs
│   ├── attendance/          # Attendance and correction workflows
│   ├── employees/           # Employee profiles and activity
│   ├── projects/            # Projects, teams, notifications, push
│   ├── tasks/               # Task workflow and time tracking
│   ├── team_chat/           # Conversations and message APIs
│   └── office_work_tracker/ # Settings, URLs, ASGI, Celery configuration
├── frontend/
│   ├── public/              # Static application assets
│   ├── src/                 # React pages, layouts, components, and API client
│   ├── Dockerfile           # Production multi-stage frontend image
│   └── nginx.conf           # SPA, REST, and WebSocket reverse proxy
├── deploy/                  # Example Nginx/systemd/ASGI deployment templates
├── docs/                    # Architecture, ADRs, API, quality, and case study
├── screenshots/             # Screenshot contribution guide
├── .github/                 # CI, security, dependency, issue, and PR automation
├── docker-compose.yml       # Complete local application stack
└── .env.example             # Safe configuration template
```

## Getting started

### Prerequisites

- Python 3.11+
- Node.js 20+
- PostgreSQL 15+
- Redis 7+

### 1. Clone and configure

```bash
git clone https://github.com/YOUR_USERNAME/Employee360.git
cd Employee360
cp .env.example .env
```

Update `.env` with a new Django secret, local PostgreSQL credentials, and unique bootstrap-account credentials. Never reuse the example values in a public deployment.

### 2. Backend

```bash
cd backend
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py ensure_root_super_admin
python manage.py ensure_builtin_myhub_admin
python manage.py runserver
```

macOS/Linux:

```bash
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py ensure_root_super_admin
python manage.py ensure_builtin_myhub_admin
python manage.py runserver
```

The API is available at `http://127.0.0.1:8000/api/`.

### 3. Frontend

```bash
cd frontend
npm ci
npm run dev
```

The application opens at `http://localhost:5173`. Vite proxies `/api` and `/ws` requests to the local backend.

### Docker Compose

After copying `.env.example` to `.env`:

```bash
docker compose up --build
```

Compose starts PostgreSQL, Redis, Django/Daphne, a Celery worker, Celery Beat, and the React/Nginx frontend. Open `http://localhost:8080` after the containers become healthy. PostgreSQL and Redis use named volumes, and local credentials can be replaced in `.env`.

## Environment configuration

All runtime secrets are read from environment variables. Copy [.env.example](.env.example) and configure only the services you use. Important groups include:

- Django and browser security settings
- PostgreSQL and Redis connections
- Bootstrap admin identities
- Email and web-push providers
- Optional S3-compatible attachment storage
- Optional Ollama or Groq employee-copilot integration

The example OTP is for local development only. Enable real OTP delivery and use unique credentials before any public deployment.

## Testing

Backend:

```bash
cd backend
python manage.py check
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

## API overview

The API uses Django REST Framework and a consistent JSON response envelope. Major areas include authentication, organizations, employees, teams, projects, tasks, attendance, leave, holidays, assets, payslips, notifications, policies, reports, cafeteria, chat, and employee copilot.

Realtime traffic uses authenticated WebSocket connections for chat messages, typing state, read receipts, presence, and notification delivery. See [docs/API_OVERVIEW.md](docs/API_OVERVIEW.md).

## Security

- JWT-protected APIs with authenticated-by-default REST permissions
- Django password hashing and password validation
- Role and organization-aware authorization rules
- Scoped throttling for authentication, OTP, and password-reset endpoints
- CSRF, CORS, secure-cookie, HSTS, and proxy settings controlled by environment
- Login and administrative activity audit trails
- Private values loaded from environment variables instead of source code
- Optional presigned object-storage URLs for attachments

For responsible disclosure, see [SECURITY.md](SECURITY.md).

## Screenshots

The repository includes a [screenshot guide](screenshots/README.md). Recommended portfolio views are:

1. Login and role selection
2. Admin dashboard analytics
3. Employee directory and profile
4. Project and team management
5. Task workflow and time tracking
6. Attendance dashboard
7. Leave approval workflow
8. Asset inventory
9. Reports
10. Team chat and employee copilot

Use seeded demo data only. Never capture real employee details, emails, access tokens, or production URLs.

## Roadmap

- Expand integration and browser test coverage
- Add OpenAPI schema generation and interactive API documentation
- Add reusable demo-data fixtures
- Add observability dashboards and structured tracing
- Establish versioned load-test baselines and service-level objectives
- Add internationalization and accessibility audits

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md), the [Code of Conduct](CODE_OF_CONDUCT.md), and the [Security Policy](SECURITY.md) before opening an issue or pull request.

## License

Employee360 is available under the [MIT License](LICENSE).
