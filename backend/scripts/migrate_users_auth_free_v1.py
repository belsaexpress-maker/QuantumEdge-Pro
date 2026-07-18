from __future__ import annotations

import re
from datetime import UTC, datetime

from sqlalchemy import inspect, text

from app.database.database import engine


NEW_COLUMNS: dict[str, str] = {
    "username": "VARCHAR(50)",
    "hashed_password": "VARCHAR(512)",
    "full_name": "VARCHAR(150)",
    "picture": "VARCHAR(500)",
    "google_sub": "VARCHAR(255)",
    "auth_provider": "VARCHAR(30) DEFAULT 'local'",
    "role": "VARCHAR(30) DEFAULT 'free'",
    "is_active": "BOOLEAN DEFAULT 1",
    "created_at": "DATETIME",
    "updated_at": "DATETIME",
    "last_login_at": "DATETIME",
}


def get_existing_columns() -> set[str]:
    inspector = inspect(engine)

    if "users" not in inspector.get_table_names():
        return set()

    return {
        column["name"]
        for column in inspector.get_columns("users")
    }


def safe_username(email: str | None, user_id: int) -> str:
    base = (email or f"user{user_id}").split("@", 1)[0].lower()
    base = re.sub(r"[^a-z0-9_.]", "", base)
    return base or f"user{user_id}"


def add_missing_columns() -> None:
    existing = get_existing_columns()

    if not existing:
        raise RuntimeError(
            "users tablosu bulunamadı. Önce backend'i bir kez çalıştır."
        )

    with engine.begin() as connection:
        for name, sql_type in NEW_COLUMNS.items():
            if name in existing:
                print(f"Mevcut: users.{name}")
                continue

            connection.execute(
                text(f"ALTER TABLE users ADD COLUMN {name} {sql_type}")
            )
            print(f"Eklendi: users.{name}")


def normalize_existing_users() -> None:
    now = datetime.now(UTC).isoformat()

    with engine.begin() as connection:
        rows = connection.execute(
            text(
                """
                SELECT
                    id,
                    email,
                    username,
                    google_sub,
                    auth_provider,
                    role,
                    is_active,
                    created_at,
                    updated_at
                FROM users
                """
            )
        ).mappings().all()

        used_usernames: set[str] = {
            str(row["username"]).lower()
            for row in rows
            if row.get("username")
        }

        for row in rows:
            user_id = int(row["id"])
            email = row.get("email") or f"user{user_id}@local"

            if not row.get("username"):
                base = safe_username(email, user_id)
                candidate = base
                suffix = 1

                while candidate in used_usernames:
                    suffix += 1
                    candidate = f"{base}{suffix}"

                used_usernames.add(candidate)

                connection.execute(
                    text(
                        """
                        UPDATE users
                        SET username = :username
                        WHERE id = :user_id
                        """
                    ),
                    {
                        "username": candidate,
                        "user_id": user_id,
                    },
                )

            if not row.get("auth_provider"):
                provider = (
                    "google_legacy"
                    if row.get("google_sub")
                    else "local"
                )

                connection.execute(
                    text(
                        """
                        UPDATE users
                        SET auth_provider = :provider
                        WHERE id = :user_id
                        """
                    ),
                    {
                        "provider": provider,
                        "user_id": user_id,
                    },
                )

            if not row.get("role"):
                connection.execute(
                    text(
                        """
                        UPDATE users
                        SET role = 'free'
                        WHERE id = :user_id
                        """
                    ),
                    {"user_id": user_id},
                )

            if row.get("is_active") is None:
                connection.execute(
                    text(
                        """
                        UPDATE users
                        SET is_active = 1
                        WHERE id = :user_id
                        """
                    ),
                    {"user_id": user_id},
                )

            if not row.get("created_at"):
                connection.execute(
                    text(
                        """
                        UPDATE users
                        SET created_at = :now
                        WHERE id = :user_id
                        """
                    ),
                    {
                        "now": now,
                        "user_id": user_id,
                    },
                )

            if not row.get("updated_at"):
                connection.execute(
                    text(
                        """
                        UPDATE users
                        SET updated_at = :now
                        WHERE id = :user_id
                        """
                    ),
                    {
                        "now": now,
                        "user_id": user_id,
                    },
                )


def create_indexes() -> None:
    statements = [
        (
            "ix_users_username",
            "CREATE UNIQUE INDEX IF NOT EXISTS "
            "ix_users_username ON users (username)",
        ),
        (
            "ix_users_email",
            "CREATE UNIQUE INDEX IF NOT EXISTS "
            "ix_users_email ON users (email)",
        ),
        (
            "ix_users_google_sub",
            "CREATE UNIQUE INDEX IF NOT EXISTS "
            "ix_users_google_sub ON users (google_sub)",
        ),
    ]

    with engine.begin() as connection:
        for index_name, statement in statements:
            try:
                connection.execute(text(statement))
                print(f"Index hazır: {index_name}")
            except Exception as exc:
                print(f"Index uyarısı ({index_name}): {exc}")


def print_final_columns() -> None:
    print("\nusers sütunları:")

    for column in sorted(get_existing_columns()):
        print(f" - {column}")


def main() -> None:
    add_missing_columns()
    normalize_existing_users()
    create_indexes()
    print_final_columns()
    print("\nÜcretsiz auth migration başarıyla tamamlandı.")


if __name__ == "__main__":
    main()
