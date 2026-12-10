import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path


@dataclass
class ExamSession:
    id: int
    question_ids: list[int]
    position: int
    pending_answer: str | None


class ProgressStore:
    def __init__(self, path: Path):
        self.path = path
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY,
                    chat_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    question_ids TEXT NOT NULL,
                    position INTEGER NOT NULL DEFAULT 0,
                    pending_answer TEXT,
                    active INTEGER NOT NULL DEFAULT 1
                );
                CREATE UNIQUE INDEX IF NOT EXISTS active_session
                    ON sessions (chat_id, user_id) WHERE active = 1;
                CREATE TABLE IF NOT EXISTS attempts (
                    id INTEGER PRIMARY KEY,
                    session_id INTEGER NOT NULL REFERENCES sessions(id),
                    user_id INTEGER NOT NULL,
                    question_id INTEGER NOT NULL,
                    position INTEGER NOT NULL,
                    is_correct INTEGER NOT NULL,
                    UNIQUE (session_id, position)
                );
                CREATE INDEX IF NOT EXISTS attempts_by_user
                    ON attempts (user_id, question_id, id);
            """)

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path)
        try:
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db
        finally:
            db.close()

    def start(self, chat_id: int, user_id: int, question_ids: list[int]) -> ExamSession:
        with self._connect() as db:
            self._deactivate(db, chat_id, user_id)
            row = db.execute(
                "INSERT INTO sessions (chat_id, user_id, question_ids) VALUES (?, ?, ?)",
                (chat_id, user_id, json.dumps(question_ids)),
            )
            return ExamSession(row.lastrowid, question_ids, 0, None)

    def active(self, chat_id: int, user_id: int) -> ExamSession | None:
        with self._connect() as db:
            row = db.execute(
                """SELECT id, question_ids, position, pending_answer FROM sessions
                   WHERE chat_id = ? AND user_id = ? AND active = 1""",
                (chat_id, user_id),
            ).fetchone()
        if row is None:
            return None
        session_id, question_ids, position, pending_answer = row
        return ExamSession(session_id, json.loads(question_ids), position, pending_answer)

    def cancel(self, chat_id: int, user_id: int) -> None:
        with self._connect() as db:
            self._deactivate(db, chat_id, user_id)

    @staticmethod
    def _deactivate(db, chat_id: int, user_id: int) -> None:
        db.execute(
            """UPDATE sessions SET active = 0, pending_answer = NULL
               WHERE chat_id = ? AND user_id = ? AND active = 1""",
            (chat_id, user_id),
        )

    def queue_answer(self, session: ExamSession, answer: str) -> bool:
        with self._connect() as db:
            updated = db.execute(
                """UPDATE sessions SET pending_answer = ?
                   WHERE id = ? AND position = ? AND active = 1 AND pending_answer IS NULL""",
                (answer, session.id, session.position),
            )
            return updated.rowcount == 1

    def grade(self, session: ExamSession, user_id: int, question_id: int, correct: bool) -> bool:
        with self._connect() as db:
            updated = db.execute(
                """UPDATE sessions SET position = position + 1, pending_answer = NULL
                   WHERE id = ? AND position = ? AND active = 1 AND pending_answer IS NOT NULL""",
                (session.id, session.position),
            )
            if updated.rowcount != 1:
                return False
            db.execute(
                """INSERT INTO attempts (session_id, user_id, question_id, position, is_correct)
                   VALUES (?, ?, ?, ?, ?)""",
                (session.id, user_id, question_id, session.position, int(correct)),
            )
            session.position += 1
            session.pending_answer = None
            return True

    def score(self, session_id: int) -> tuple[int, int]:
        with self._connect() as db:
            return db.execute(
                "SELECT COALESCE(SUM(is_correct), 0), COUNT(*) FROM attempts WHERE session_id = ?",
                (session_id,),
            ).fetchone()

    def mistakes(self, user_id: int) -> list[int]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT question_id FROM attempts
                   WHERE id IN (
                       SELECT MAX(id) FROM attempts WHERE user_id = ? GROUP BY question_id
                   ) AND is_correct = 0
                   ORDER BY id""",
                (user_id,),
            ).fetchall()
        return [row[0] for row in rows]
