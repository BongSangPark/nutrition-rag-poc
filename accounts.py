import re
import secrets
from dataclasses import asdict
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from psycopg.types.json import Jsonb

from rag import Answer, Chunk, Sentence
from store import connect

PASSWORDS = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)


def username_key(value):
    return value.strip().lower()


def register(username, password):
    username = username_key(username)
    if not re.fullmatch(r"[a-z0-9_]{3,32}", username) or not 12 <= len(password) <= 128:
        return False
    with connect("DATABASE_URL") as db:
        return db.execute(
            """INSERT INTO app_users (username, password_hash) VALUES (%s, %s)
               ON CONFLICT (username) DO NOTHING RETURNING id""",
            (username, PASSWORDS.hash(password)),
        ).fetchone() is not None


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
            "SELECT id, password_hash FROM app_users WHERE username = %s", (username,)
        ).fetchone()
        try:
            PASSWORDS.verify(account[1] if account else dummy_hash(), password)
        except VerificationError:
            return None
        if account:
            db.execute("DELETE FROM app_login_attempts WHERE scope = %s", (f"user:{username}",))
            return account[0]
    return None


def list_chats(user_id):
    with connect("DATABASE_URL") as db:
        return db.execute(
            """SELECT id, title FROM app_chats WHERE user_id = %s
               ORDER BY updated_at DESC, id DESC""", (user_id,),
        ).fetchall()


def load_chat(user_id, chat_id):
    with connect("DATABASE_URL") as db:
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
    if result.status == "embedding_quota":
        used = {chunk.id for chunk in chunks}
    answer = {**asdict(result), "sentences": [sentence.model_dump() for sentence in result.sentences]}
    with connect("DATABASE_URL") as db:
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

    parser = ArgumentParser(description="Create a classroom account.")
    parser.add_argument("username")
    args = parser.parse_args()
    load_dotenv(Path(__file__).with_name(".env"), encoding="utf-8-sig", interpolate=False)
    password = getpass("Password: ")
    if password != getpass("Confirm password: "):
        parser.error("Passwords do not match.")
    if not register(args.username, password):
        parser.error("Username taken or invalid. Use 3–32 letters, digits or underscores and a 12–128 character password.")
    print("Account created.")
