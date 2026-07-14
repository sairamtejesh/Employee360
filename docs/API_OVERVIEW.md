# API Overview

Employee360 exposes versionless application endpoints under `/api/`. Except for authentication and explicitly public metadata, APIs require JWT authentication.

## Main endpoint groups

| Prefix | Purpose |
| --- | --- |
| `/api/auth/` | Login, OTP, token refresh, password reset, profile |
| `/api/organizations/` | Tenant and organization administration |
| `/api/employees/` | Employee profiles and employee-facing data |
| `/api/projects/` | Projects, teams, reports, notifications |
| `/api/tasks/` | Tasks, workflow actions, comments, work tracking |
| `/api/chat/` | Conversations, messages, read state, deletion |
| `/api/attendance/` | Attendance dashboard, events, corrections, settings |
| `/api/leave-requests/` | Requests, balances, decisions, policy settings |
| `/api/holidays/` | Holiday management and calendars |
| `/api/assets/` | Inventory, assignments, invoices, summaries |
| `/api/payslips/` | Payslip management and employee access |
| `/api/cafeteria/` | Menus, bookings, reminders, reports, feedback |
| `/api/employee-copilot/` | Optional employee assistant conversations |

## Response envelope

Application responses generally use:

```json
{
  "success": true,
  "message": "Operation completed.",
  "data": {}
}
```

Validation and permission failures use appropriate HTTP status codes with a safe error message.

## Realtime events

Authenticated WebSocket connections deliver team-chat messages, typing state, read receipts, conversation changes, employee presence, task-chat updates, and notifications. Server-side authorization is checked before joining or broadcasting to user, organization, conversation, or task scopes.

## Pagination and filtering

List endpoints use cursor or page-based pagination depending on workflow needs. Query parameters support domain-specific search, status, date, employee, project, and organization filters.
