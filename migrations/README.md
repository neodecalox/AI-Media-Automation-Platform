# Migrations

Alembic lives here, as specified in `production.md`.

```bash
# from repo root, with AMAP_DATABASE_URL set
python -m alembic -c migrations/alembic.ini upgrade head
```

M0 creates `platform_bootstrap` only. Tenant tables arrive in M1.
