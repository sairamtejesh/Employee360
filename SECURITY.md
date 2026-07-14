# Security Policy

## Supported versions

Security updates are applied to the latest release on the `main` branch.

## Reporting a vulnerability

Do not open a public issue for a suspected vulnerability. Use GitHub's private vulnerability reporting feature when enabled, or contact the repository owner through the email address listed on their GitHub profile.

Include:

- A concise description of the issue and its impact
- The affected endpoint, component, or workflow
- Reproduction steps or a minimal proof of concept
- Any suggested mitigation

Do not access, modify, or disclose data that does not belong to you. The maintainer will acknowledge a complete report as soon as practical and coordinate remediation and disclosure.

## Deployment guidance

- Generate a unique `SECRET_KEY` and strong account credentials.
- Never use the development OTP defaults in a public environment.
- Restrict allowed hosts, CORS origins, and CSRF trusted origins.
- Enable HTTPS, secure cookies, HSTS, and trusted proxy headers.
- Use managed secret storage and rotate exposed credentials immediately.
- Keep Django, Node dependencies, PostgreSQL, and Redis patched.
- Review organization and role authorization whenever adding endpoints.
- Store private attachments behind authenticated or expiring URLs.
