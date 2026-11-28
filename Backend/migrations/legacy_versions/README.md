# Legacy migrations (not used)

These revisions were superseded by `versions/0001_baseline_baseline_schema.py`.

They had drifted far from the models (about 10 tables and dozens of columns were
never migrated, because development databases were created with
`Base.metadata.create_all`). Running them on a fresh database produced an
unusable schema, so they were replaced by a single baseline generated from the
current models.

Alembic only reads `migrations/versions/`, so nothing here is executed.

## Existing databases

A database that already has the full schema (created by `create_all` in
development) should be marked as up to date instead of migrated:

```bash
alembic stamp head
```

A database that was only ever migrated with these legacy revisions is missing
tables; back up its data and recreate it with `alembic upgrade head`.
