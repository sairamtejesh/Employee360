# ADR 0001: Use a Modular Monolith

- Status: Accepted
- Context: Employee360 contains many workflows that share identity, tenant, project, and employee data.

## Decision

Use one Django deployment and PostgreSQL database, with business capabilities separated into Django applications and explicit URL modules.

## Consequences

Transactions, migrations, and local development remain straightforward. Domain boundaries must be maintained in reviews, and a high-volume capability can be extracted later only when operational evidence justifies the additional distributed-system cost.

