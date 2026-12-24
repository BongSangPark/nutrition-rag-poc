import re
import secrets
from contextlib import contextmanager
from dataclasses import asdict
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from psycopg.types.json import Jsonb

from rag import Answer, Chunk, Sentence
from store import connect

PASSWORDS = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
ACCESS_LEVELS = {"member": "채팅 가능", "read_only": "읽기 전용", "disabled": "이용 중지"}


def username_key(value):
    return value.strip().lower()


def register(username, password):
    username = username_key(username)
    if not re.fullmatch(r"[a-z0-9_]{3,32}", username) or not 12 <= len(password) <= 128:
        return False
    with connect("DATABASE_URL_UNPOOLED") as db:
        return db.execute(
            """INSERT INTO app_users (username, password_hash) VALUES (%s, %s)
               ON CONFLICT (username) DO NOTHING RETURNING id""",
            (username, PASSWORDS.hash(password)),
        ).fetchone() is not None


def set_access(username, access_level):
    """Local operator action. The web app uses a different, restricted DB role."""
    if access_level not in ACCESS_LEVELS:
        raise ValueError("Invalid access level")
    with connect("DATABASE_URL_UNPOOLED") as db:
        return db.execute(
            "UPDATE app_users SET access_level = %s WHERE username = %s RETURNING id",
            (access_level, username_key(username)),
        ).fetchone() is not None


def get_access(user_id):
    with connect("DATABASE_URL") as db:
        row = db.execute("SELECT access_level FROM app_users WHERE id = %s", (user_id,)).fetchone()
    return row[0] if row and row[0] in ACCESS_LEVELS else "disabled"


@contextmanager
def chat_connection(user_id, *, write=False):
    """Bind the authenticated server-side ID to one PostgreSQL transaction."""
    if type(user_id) is not int or user_id <= 0:
        raise PermissionError("Sign in required")
    with connect("DATABASE_URL") as db:
        db.execute("SELECT set_config('nutrition.user_id', %s, true)", (str(user_id),))
        if write:
            permission = db.execute("SELECT access_level FROM app_users WHERE id = %s", (user_id,)).fetchone()
            if permission != ("member",):
                raise PermissionError("Chat access denied")
        yield db


@lru_cache(maxsize=1)
def dummy_hash():
    return PASSWORDS.hash(secrets.token_urlsafe(32))


def authenticate(username, password, client="local"):
    username = username_key(username)
    if not re.fullmatch(r"[a-z0-9_]{3,32}", username) or not 1 <= len(password) <= 128:
        return None
    with connect("DATABASE_URL") as db:
        # Database-backed limits survive opening a new browser session.
        for scope, limit in ((f"client:{client}", 30), (f"user:{username}", 8)):
            attempt = db.execute(
                """INSERT INTO app_login_attempts (scope, window_started, attempts)
                   VALUES (%s, now(), 1) ON CONFLICT (scope) DO UPDATE SET
                   attempts = CASE WHEN app_login_attempts.window_started <= now() - interval '15 minutes'
                                   THEN 1 ELSE app_login_attempts.attempts + 1 END,
                   window_started = CASE WHEN app_login_attempts.window_started <= now() - interval '15 minutes'
                                         THEN now() ELSE app_login_attempts.window_started END
                   WHERE app_login_attempts.attempts < %s
                         OR app_login_attempts.window_started <= now() - interval '15 minutes'
                   RETURNING attempts""", (scope, limit),
            ).fetchone()
            if attempt is None:
                return None
        account = db.execute(
            "SELECT id, password_hash, access_level FROM app_users WHERE username = %s", (username,)
        ).fetchone()
        try:
            PASSWORDS.verify(account[1] if account else dummy_hash(), password)
        except VerificationError:
            return None
        if account and account[2] in {"member", "read_only"}:
            db.execute("DELETE FROM app_login_attempts WHERE scope = %s", (f"user:{username}",))
            return account[0]
    return None


def list_chats(user_id):
    with chat_connection(user_id) as db:
        return db.execute(
            """SELECT id, title FROM app_chats WHERE user_id = %s
               ORDER BY updated_at DESC, id DESC""", (user_id,),
        ).fetchall()


def load_chat(user_id, chat_id):
    with chat_connection(user_id) as db:
        rows = db.execute(
            """SELECT t.question, t.answer, t.sources FROM app_chat_turns t
               JOIN app_chats c ON c.id = t.chat_id
               WHERE c.user_id = %s AND c.id = %s ORDER BY t.id""", (user_id, chat_id),
        ).fetchall()
    return [
        (question, Answer(**{**answer, "sentences": tuple(Sentence(**s) for s in answer["sentences"])}),
         [Chunk(**source) for source in sources])
        for question, answer, sources in rows
    ]


def save_turn(user_id, chat_id, question, result, chunks):
    used = {key for sentence in result.sentences for key in sentence.chunk_ids}
    if result.status in {"embedding_quota", "missing_keys", "generation_error", "evaluation_error"}:
        used = {chunk.id for chunk in chunks}
    answer = {**asdict(result), "sentences": [sentence.model_dump() for sentence in result.sentences]}
    with chat_connection(user_id, write=True) as db:
        if chat_id is None:
            row = db.execute(
                "INSERT INTO app_chats (user_id, title) VALUES (%s, %s) RETURNING id",
                (user_id, " ".join(question.split())[:100]),
            ).fetchone()
        else:
            row = db.execute(
                "UPDATE app_chats SET updated_at = now() WHERE id = %s AND user_id = %s RETURNING id",
                (chat_id, user_id),
            ).fetchone()
        if row is None:
            raise PermissionError("Conversation is unavailable")
        db.execute(
            "INSERT INTO app_chat_turns (chat_id, question, answer, sources) VALUES (%s, %s, %s, %s)",
            (row[0], question, Jsonb(answer),
             Jsonb([asdict(chunk) for chunk in chunks if chunk.id in used])),
        )
        return row[0]


if __name__ == "__main__":
    from argparse import ArgumentParser
    from getpass import getpass
    from pathlib import Path

    from dotenv import load_dotenv

    parser = ArgumentParser(description="Create an account or set an existing account's access level.")
    parser.add_argument("username")
    parser.add_argument("--set-access", choices=ACCESS_LEVELS)
    args = parser.parse_args()
    load_dotenv(Path(__file__).with_name(".env"), encoding="utf-8-sig", interpolate=False)
    if args.set_access:
        if not set_access(args.username, args.set_access):
            parser.error("Account not found.")
        print(f"{username_key(args.username)} · {ACCESS_LEVELS[args.set_access]}")
        raise SystemExit(0)
    password = getpass("Password: ")
    if password != getpass("Confirm password: "):
        parser.error("Passwords do not match.")
    if not register(args.username, password):
        parser.error("Username taken or invalid. Use 3–32 letters, digits or underscores and a 12–128 character password.")
    print("Account created.")
