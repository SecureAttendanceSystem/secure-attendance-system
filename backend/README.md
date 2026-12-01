# Backend

A FastAPI API with a PostgreSQL database. Docker installs everything it needs.

To start it, follow the [project setup](../README.md).
Python changes reload automatically.

## Settings

These go in `.env` in the repository root.

| Setting | Required? | What it's for |
| --- | --- | --- |
| `SUPABASE_URL` | Yes | Your Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | Yes | Lets the backend create accounts. Keep it secret |
| `DATABASE_URL` | No | Leave unset to use the local Docker database |
| `BACKEND_PORT` | No | Port on your computer. Default: `18000` |
| `APP_NAME` | No | Name shown in the API docs. Default: `Secure Attendance API` |
| `ENVIRONMENT` | No | `development` (default), `test` or `production` |
| `LOG_LEVEL` | No | `DEBUG`, `INFO` (default), `WARNING`, `ERROR` or `CRITICAL` |
| `CORS_ORIGINS` | No | Web addresses allowed to call the API. Default: port 3000 on localhost |

To use the Supabase database, set `DATABASE_URL` to its session pooler address:

```dotenv
DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/postgres?sslmode=require
```

URL-encode any special characters in the password.

## API

The full list is at http://localhost:18000/docs while the backend is running.

| Path | What it does | Who can use it |
| --- | --- | --- |
| `/health`, `/health/db` | Check the API and database | Anyone |
| `/auth/me` | Get your profile | Anyone logged in |
| `/auth/signup` | Create an account | Admins |
| `/courses` | Courses, instructors and student lists | Anyone logged in; access depends on role |
| `/face/verify` | Compare a selfie with your enrolled face | Students |
| `/face-spike/...` | Test face enrollment and matching | No login; development only |

Requests that need a login send a Supabase access token.

There is no real face enrollment endpoint yet. `/face-spike/enroll-test` is the only
endpoint that enrolls a face.

## Tests

```bash
docker compose exec backend pytest -p no:cacheprovider
```

## Change the database

1. Edit the models in `app/models/`.

2. Create a migration and read through it:

   ```bash
   docker compose exec backend alembic revision --autogenerate -m "describe change"
   ```

3. Apply it:

   ```bash
   docker compose exec backend alembic upgrade head
   ```

Both commands use the database in `DATABASE_URL`. Check with the team before running them
on the shared Supabase database.

To open the local database:

```bash
docker compose exec db psql -U attendance -d attendance
```

## Folders

| Folder | What's in it |
| --- | --- |
| `app/api/` | API routes. Add new ones to `router.py` |
| `app/core/` | Settings, errors and logging |
| `app/database/` | Database connection |
| `app/models/` | Database tables |
| `app/schemas/` | Request and response formats |
| `app/security/` | Supabase token checks |
| `app/services/` | Face matching |
| `alembic/` | Migrations |
| `evaluation/` | Script that measures face matching accuracy |
| `tests/` | Tests |
