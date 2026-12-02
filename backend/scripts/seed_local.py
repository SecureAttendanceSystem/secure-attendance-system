"""Fill a LOCAL database with one course so sessions can be tried by hand.

Run from the repository root in PowerShell, after `alembic upgrade head`:

    Get-Content -Raw backend/scripts/seed_local.py |
        docker compose exec -T backend python - --professor ID --student ID

The IDs are existing Supabase Auth user IDs, so those accounts can sign in and
be recognised locally. Names and emails are placeholders. Running it again
changes nothing. It refuses to run unless DATABASE_URL points at a local database.
"""

import argparse
import os
import sys
from uuid import UUID

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

LOCAL_HOSTS = {"db", "localhost", "127.0.0.1"}
COURSE_ID = UUID("00000000-0000-4000-8000-000000000001")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed a local database.")
    parser.add_argument("--professor", type=UUID, required=True, help="teaches the course")
    parser.add_argument(
        "--student", type=UUID, action="append", required=True, help="enrolled; repeatable"
    )
    parser.add_argument(
        "--outsider", type=UUID, action="append", default=[], help="student who is not enrolled"
    )
    parser.add_argument("--admin", type=UUID, help="administrator")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    url = make_url(os.environ["DATABASE_URL"])
    # A host in the query string would override the one checked here.
    if url.host not in LOCAL_HOSTS or "host" in url.query or "hostaddr" in url.query:
        sys.exit("Refusing to run: DATABASE_URL is not a local database.")

    people = [(args.professor, "professor", "Local Professor")]
    people += [(id_, "student", f"Local Student {n}") for n, id_ in enumerate(args.student, 1)]
    people += [(id_, "student", f"Local Outsider {n}") for n, id_ in enumerate(args.outsider, 1)]
    if args.admin:
        people.append((args.admin, "admin", "Local Admin"))
    if len({id_ for id_, _, _ in people}) != len(people):
        sys.exit("Each ID can only be used once.")

    # One transaction: if anything fails, nothing is saved.
    with create_engine(url).begin() as db:
        for id_, role, name in people:
            db.execute(
                text("INSERT INTO auth.users (id) VALUES (:id) ON CONFLICT DO NOTHING"),
                {"id": id_},
            )
            db.execute(
                text(
                    "INSERT INTO users (id, email, full_name, role) "
                    "VALUES (:id, :email, :name, :role) ON CONFLICT (id) DO NOTHING"
                ),
                {"id": id_, "email": f"{id_}@example.test", "name": name, "role": role},
            )
        db.execute(
            text(
                "INSERT INTO courses (id, code, title, term) "
                "VALUES (:id, 'ENGG 4000', 'Local Test Course', '2026FALL') "
                "ON CONFLICT (id) DO NOTHING"
            ),
            {"id": COURSE_ID},
        )
        db.execute(
            text(
                "INSERT INTO course_instructors (course_id, professor_id) "
                "VALUES (:course, :id) ON CONFLICT DO NOTHING"
            ),
            {"course": COURSE_ID, "id": args.professor},
        )
        for id_ in args.student:
            db.execute(
                text(
                    "INSERT INTO enrollments (course_id, student_id) "
                    "VALUES (:course, :id) ON CONFLICT DO NOTHING"
                ),
                {"course": COURSE_ID, "id": id_},
            )

    print(f"Seeded {len(people)} users. Course ID: {COURSE_ID}")


if __name__ == "__main__":
    main()
