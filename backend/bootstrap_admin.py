import os
import secrets

from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

from backend.database import get_db_connection

load_dotenv()


LEGACY_SEED_ADMIN_EMAIL = "admin@evsystem.com"


def initialize_admin():
    """Create or update the explicitly configured first administrator account."""
    full_name = os.getenv("INITIAL_ADMIN_NAME", "").strip()
    email = os.getenv("INITIAL_ADMIN_EMAIL", "").strip().lower()
    password = os.getenv("INITIAL_ADMIN_PASSWORD")
    if not full_name or not email or not password:
        raise RuntimeError(
            "Set INITIAL_ADMIN_NAME, INITIAL_ADMIN_EMAIL, and INITIAL_ADMIN_PASSWORD "
            "in the environment before initializing the administrator."
        )
    if len(password) < 12:
        raise RuntimeError("INITIAL_ADMIN_PASSWORD must be at least 12 characters.")

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        conn.autocommit = False
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT id, role FROM users WHERE email = %s FOR UPDATE", (email,))
        existing = cursor.fetchone()
        password_hash = generate_password_hash(password)
        if existing:
            cursor.execute(
                """
                UPDATE users
                SET full_name = %s, password_hash = %s, role = 'ADMIN'
                WHERE id = %s
                """,
                (full_name, password_hash, existing["id"]),
            )
            admin_id = existing["id"]
        else:
            cursor.execute(
                """
                INSERT INTO users (full_name, email, password_hash, role)
                VALUES (%s, %s, %s, 'ADMIN')
                """,
                (full_name, email, password_hash),
            )
            admin_id = cursor.lastrowid

        if email != LEGACY_SEED_ADMIN_EMAIL:
            cursor.execute(
                "SELECT id FROM users WHERE email = %s FOR UPDATE",
                (LEGACY_SEED_ADMIN_EMAIL,),
            )
            legacy_admin = cursor.fetchone()
            if legacy_admin:
                cursor.execute(
                    """
                    UPDATE users
                    SET full_name = 'Disabled development administrator',
                        password_hash = %s,
                        role = 'DRIVER'
                    WHERE id = %s
                    """,
                    (
                        generate_password_hash(secrets.token_urlsafe(48)),
                        legacy_admin["id"],
                    ),
                )

        cursor.execute(
            "UPDATE users SET role = 'DRIVER' WHERE role = 'ADMIN' AND id <> %s",
            (admin_id,),
        )

        conn.commit()
        return admin_id
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


if __name__ == "__main__":
    initialize_admin()
    print("Administrator initialized. No password was displayed.")
