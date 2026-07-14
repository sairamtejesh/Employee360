# Employee360 Architecture

## System context

Employee360 uses a React single-page application backed by a modular Django project. Django REST Framework exposes business workflows, while the ASGI application and Django Channels provide realtime communication. PostgreSQL is the system of record; Redis supports Channels, caching, Celery, and ephemeral presence state.

## Backend domains

| Application | Responsibility |
| --- | --- |
| `accounts` | Users, roles, JWT/OTP/password authentication, security logs |
| `organizations` | Tenant organizations and organization administration |
| `employees` | Profiles, sessions, presence, and activity |
| `projects` | Projects, teams, notifications, and push subscriptions |
| `tasks` | Assignment workflow, work state, comments, files, and time tracking |
| `team_chat` | Conversations, participants, messages, unread state |
| `attendance` | Attendance events, corrections, settings, automation |
| `leave_requests` | Leave balances, requests, decisions, monthly credits |
| `holidays` | Organization holiday calendar |
| `assets` | Inventory, assignments, employee assets, invoices |
| `payslips` | Payslip publication and employee access |
| `cafeteria` | Menus, bookings, reminders, administration, feedback |
| `employee_copilot` | Optional employee-scoped AI assistance |

## Request flow

1. The browser authenticates through a role-appropriate endpoint.
2. The API issues JWT access and refresh tokens.
3. Axios attaches the access token to protected REST calls.
4. Permission checks enforce role and organization boundaries.
5. Realtime clients authenticate their WebSocket session and subscribe only to authorized events.
6. Redis distributes Channels events and queues Celery jobs.
7. PostgreSQL commits durable business and audit records.

## Background processing

Celery handles notification delivery and scheduled automation. Celery Beat triggers daily summaries, attendance automation, stale-presence cleanup, cafeteria reminders, retry workflows, and monthly leave credits.

## Deployment model

The included templates demonstrate an Nginx TLS proxy in front of Daphne, a static Vite build, PostgreSQL, Redis, Celery worker, and Celery Beat. Treat them as examples: configure domains, operating-system users, paths, certificates, secrets, backups, and process supervision for the target environment.
