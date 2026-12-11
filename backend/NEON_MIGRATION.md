# NeonDB Migration

## MongoDB to PostgreSQL Mapping

| MongoDB collection | PostgreSQL table | Key relationships |
|---|---|---|
| `users` | `users` | Primary key: `id` UUID |
| `predictions` | `predictions` | `user_id` references `users.id`; guest predictions have no user |
| `blogs` | `blogs` | Independent |
| `contacts` | `contacts` | Independent |
| `activity_logs` | `activity_logs` | Stores the acting user's email and role; no foreign key is required |

MongoDB ObjectIds are converted to deterministic UUIDv5 values in the migration utility. Nested prediction `input` and `result` documents are stored in JSONB. Frequently filtered prediction fields are also stored as typed columns and indexed.

## Configure Neon

Set `DATABASE_URL` in `backend/.env` using the Neon PostgreSQL connection string:

```text
DATABASE_URL=postgresql://username:password@host/database?sslmode=require
DB_SSL_REQUIRE=true
```

Do not commit credentials. Keep `SECRET_KEY` stable so existing JWTs remain valid.

## Apply the Schema

From `backend/`:

```powershell
myenv\Scripts\python.exe -m pip install -r requirements.txt
myenv\Scripts\python.exe -m alembic upgrade head
myenv\Scripts\python.exe -m uvicorn app.main:app --reload
```

The initial migration creates all tables, primary/foreign keys, defaults, and indexes.

## Migrate Existing Documents

The source MongoDB database is read-only. Install the optional migration dependency and provide source/destination environment variables:

```powershell
myenv\Scripts\python.exe -m pip install "pymongo>=4,<5"
$env:MONGO_URI="mongodb://..."
$env:MONGO_DB_NAME="insurance-premium"
$env:DATABASE_URL="postgresql://..."
myenv\Scripts\python.exe scripts\migrate_mongo_to_neon.py
```

Run the Alembic migration before the data migration. The script writes `mongo_to_neon_report.json` with source, migrated, skipped, and error counts. It does not delete or update MongoDB records.
