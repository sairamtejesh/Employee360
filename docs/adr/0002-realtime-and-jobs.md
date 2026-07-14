# ADR 0002: Separate Realtime Events from Background Jobs

- Status: Accepted
- Context: Chat and presence need low latency, while reminders and scheduled automation need retryable asynchronous execution.

## Decision

Use Django Channels over ASGI for interactive WebSocket events and Celery for queued or scheduled work. Redis supports both transports, while PostgreSQL stores durable business state.

## Consequences

The design avoids holding HTTP requests open for asynchronous work and gives each workload an appropriate execution model. Deployments must monitor Redis, workers, and scheduled tasks independently, and authorization rules must remain consistent across REST and WebSocket entry points.

