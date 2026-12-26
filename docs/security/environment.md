# Environment and secrets

## Rules

- Copy `.env.example` to `.env` for local use. `.env` is gitignored.
- `.env.example` contains placeholders only.
- Do not put secrets in `NEXT_PUBLIC_*` variables.
- Database and Redis must not bind to `0.0.0.0` in Compose. Development Compose publishes only web and API on `127.0.0.1`.
- Staging/production secrets come from runtime secret files or a secret manager, not from Git.
- Rotate any credential that was ever pasted into chat, logs, or a public repository.

## Current repository risk

The GitHub repository is currently **public**. The PRD requires a private repository. Until the owner changes visibility, treat this remote as unsuitable for any real credential or customer data.
