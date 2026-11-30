# Tech stack

| Part | What we use |
| --- | --- |
| Web | Next.js, React, TypeScript |
| Backend | FastAPI, Python 3.12 |
| Database | PostgreSQL 17 with pgvector, on Docker or Supabase |
| Database code | SQLAlchemy, Psycopg 3 |
| Migrations | Alembic |
| Login | Supabase Auth |
| Face matching | DeepFace (Facenet512) |
| Tests and checks | Pytest, ESLint, TypeScript |
| CI | GitHub Actions |
| Local setup | Docker Compose, Node.js 24 |
| Planning | Linear |

## How it fits together

1. A user logs in on the web app. Supabase checks the password.
2. The web app sends the Supabase token with its requests to the backend.
3. The backend checks the token and the user's role.
4. The backend reads and writes the database. The web app never does this directly.

For face checks, the web app sends a selfie to the backend. The backend turns it into
numbers (an embedding) and compares it with the saved embedding. It doesn't save the photo.

## Database tables

| Table | What it stores |
| --- | --- |
| `users` | Profiles and roles: student, professor or admin |
| `courses` | Courses |
| `course_instructors` | Which professors teach each course |
| `enrollments` | Which students are in each course |
| `student_face_embeddings` | One face embedding per student |
