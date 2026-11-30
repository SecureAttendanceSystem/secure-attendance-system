# Secure University Attendance System

A web app for university attendance, with login and face verification.

- **Web:** Next.js
- **Backend:** FastAPI
- **Database:** PostgreSQL
- **Login:** Supabase Auth

More details: [tech stack](docs/architecture/README.md) |
[project proposal](docs/Smart_Attendance_Proposal.pdf) |
[contributing](CONTRIBUTING.md)

## What you need

- [Git](https://git-scm.com/downloads)
- [Node.js 24](https://nodejs.org/en/download), version 24.3 or newer
- [Docker Desktop](https://docs.docker.com/desktop/)
- Access to the team's Supabase project

You don't need to install Python or PostgreSQL. Docker provides both.

## Set up

1. Clone the repository:

   ```bash
   git clone https://github.com/SecureAttendanceSystem/secure-attendance-system.git
   cd secure-attendance-system
   ```

2. Create your settings files. Skip any file you already have:

   ```bash
   cp .env.example .env
   cp web/.env.example web/.env.local
   ```

3. Fill in the Supabase values in both files. The [backend settings](backend/README.md#settings)
   and [web settings](web/README.md#settings) explain each one.

Never commit `.env` or `.env.local`.

## Run

1. Start Docker Desktop.

2. Start the backend and database:

   ```bash
   docker compose up --build -d
   ```

3. Create or update the database tables:

   ```bash
   docker compose exec backend alembic upgrade head
   ```

   This changes the database that `DATABASE_URL` points to. Check with the team before
   running it on the shared Supabase database.

4. Start the web app:

   ```bash
   cd web
   npm ci
   npm run dev
   ```

| What | Where |
| --- | --- |
| Web app | http://localhost:3000 |
| API docs | http://localhost:18000/docs |
| API health | http://localhost:18000/health |
| Database health | http://localhost:18000/health/db |

You need an account to log in. See [accounts](web/README.md#accounts).

## Common commands

Run these from the repository root.

| To do this | Run |
| --- | --- |
| See what is running | `docker compose ps` |
| Run backend tests | `docker compose exec backend pytest -p no:cacheprovider` |
| View backend logs | `docker compose logs -f backend` |
| Rebuild after changing dependencies | `docker compose up --build -d` |
| Apply changes to `.env` | `docker compose up -d --force-recreate backend` |
| Stop the backend and database | `docker compose down` |

Press Ctrl+C to stop the web app. Your local database data is kept when you stop.

## Folders

| Folder | What's in it |
| --- | --- |
| [`backend/`](backend/README.md) | API, database models and migrations, tests |
| [`web/`](web/README.md) | Web app |
| `docs/` | Tech stack and project proposal |

## Windows tips

- If PowerShell blocks `npm` or `npx`, use `npm.cmd` or `npx.cmd`.
- If you use WSL, turn on its integration in Docker Desktop.
- If you switch between Windows and WSL, run `npm ci` again.
