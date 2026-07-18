"""
QuantumEdge Pro users tablosu migration.

Çalıştır:
cd backend
C:\Python314\python.exe scripts/migrate_users_auth_v1.py
"""

import re
from datetime import UTC, datetime

from sqlalchemy import inspect, text

from app.database.database import engine


NEW_COLUMNS = {
    "username": "VARCHAR(50)",
    "hashed_password": "VARCHAR(512)",
    "auth_provider": "VARCHAR(30) DEFAULT 'local'",
    "updated_at": "DATETIME",
    "last_login_at": "DATETIME",
}


def safe_username(email: str, user_id: int) -> str:
    base = (email or f"user{user_id}").split("@", 1)[0].lower()
    base = re.sub(r"[^a-z0-9_.]", "", base)
    return base or f"user{user_id}"


def main() -> None:
    inspector = inspect(engine)

    if "users" not in inspector.get_table_names():
        print("users tablosu bulunamadı. Önce backend'i bir kez çalıştır.")
        return

    existing = {column["name"] for column in inspector.get_columns("users")}

    with engine.begin() as connection:
        for name, sql_type in NEW_COLUMNS.items():
            if name not in existing:
                connection.execute(
                    text(f"ALTER TABLE users ADD COLUMN {name} {sql_type}")
                )
                print(f"Eklendi: users.{name}")

        rows = connection.execute(
            text("SELECT id, email, username, google_sub, auth_provider FROM users")
        ).mappings().all()

        used: set[str] = set()

        for row in rows:
            username = row.get("username")
            if username:
                used.add(str(username).lower())

        for row in rows:
            user_id = int(row["id"])
            email = row.get("email") or f"user{user_id}@local"
            username = row.get("username")

            if not username:
                candidate = safe_username(email, user_id)
                suffix = 1

                while candidate in used:
                    suffix += 1
                    candidate = f"{safe_username(email, user_id)}{suffix}"

                used.add(candidate)

                connection.execute(
                    text(
                        "UPDATE users SET username = :username WHERE id = :user_id"
                    ),
                    {"username": candidate, "user_id": user_id},
                )

            provider = row.get("auth_provider")
            if not provider:
                provider = "google" if row.get("google_sub") else "local"
                connection.execute(
                    text(
                        "UPDATE users SET auth_provider = :provider "
                        "WHERE id = :user_id"
                    ),
                    {"provider": provider, "user_id": user_id},
                )

            connection.execute(
                text(
                    "UPDATE users SET updated_at = COALESCE(updated_at, :now) "
                    "WHERE id = :user_id"
                ),
                {
                    "now": datetime.now(UTC).isoformat(),
                    "user_id": user_id,
                },
            )

        try:
            connection.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS "
                    "ix_users_username ON users (username)"
                )
            )
        except Exception as exc:
            print(f"Username index uyarısı: {exc}")

    print("Migration tamamlandı.")


if __name__ == "__main__":
    main()
