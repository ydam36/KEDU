"""Append-only attempts and teacher decisions; no overwriting of original essays/scores."""
from __future__ import annotations
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import hmac
import json
import secrets
import sqlite3
import uuid


def now():
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY, owner_hash TEXT NOT NULL, task_json TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS attempts (
                id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id),
                parent_id TEXT REFERENCES attempts(id), original_text TEXT NOT NULL,
                report_json TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS reviews (
                id TEXT PRIMARY KEY, attempt_id TEXT NOT NULL REFERENCES attempts(id),
                review_json TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS activities (
                id TEXT PRIMARY KEY, attempt_id TEXT NOT NULL REFERENCES attempts(id),
                kind TEXT NOT NULL, payload_json TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS activities_attempt ON activities(attempt_id,created_at);
            """)

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def create_session(self, task: dict):
        sid, token = str(uuid.uuid4()), secrets.token_urlsafe(32)
        with self.connect() as conn:
            conn.execute("INSERT INTO sessions VALUES(?,?,?,?)", (sid, hashlib.sha256(token.encode()).hexdigest(), json.dumps(task, ensure_ascii=False), now()))
        return sid, token

    def authorize(self, session_id: str, token: str):
        with self.connect() as conn:
            row = conn.execute("SELECT owner_hash FROM sessions WHERE id=?", (session_id,)).fetchone()
        return bool(row and token and hmac.compare_digest(row["owner_hash"], hashlib.sha256(token.encode()).hexdigest()))

    def task(self, session_id: str):
        with self.connect() as conn:
            row = conn.execute("SELECT task_json FROM sessions WHERE id=?", (session_id,)).fetchone()
        if not row:
            raise KeyError(session_id)
        return json.loads(row[0])

    def add_attempt(self, report: dict):
        with self.connect() as conn:
            conn.execute("INSERT INTO attempts VALUES(?,?,?,?,?,?)", (report["attempt_id"], report["session_id"], report["parent_attempt_id"], report["original_text"], json.dumps(report, ensure_ascii=False), report["created_at"]))

    def get_attempt(self, attempt_id: str):
        with self.connect() as conn:
            row = conn.execute("SELECT report_json FROM attempts WHERE id=?", (attempt_id,)).fetchone()
        if not row:
            raise KeyError(attempt_id)
        return json.loads(row[0])

    def attempts(self, session_id: str):
        with self.connect() as conn:
            rows = conn.execute("SELECT report_json FROM attempts WHERE session_id=? ORDER BY created_at,id", (session_id,)).fetchall()
        return [json.loads(x[0]) for x in rows]

    def queue(self):
        with self.connect() as conn:
            rows = conn.execute("SELECT a.id,a.session_id,a.created_at,a.report_json,(SELECT count(*) FROM reviews r WHERE r.attempt_id=a.id) AS review_count FROM attempts a ORDER BY a.created_at DESC LIMIT 100").fetchall()
        return [{"attempt_id": x["id"], "session_id": x["session_id"], "created_at": x["created_at"], "review_count": x["review_count"], "title": json.loads(x["report_json"])["task"]["title"], "mode": json.loads(x["report_json"])["audit"]["mode"]} for x in rows]

    def reviews(self, attempt_id: str):
        with self.connect() as conn:
            rows = conn.execute("SELECT id,review_json,created_at FROM reviews WHERE attempt_id=? ORDER BY created_at,id", (attempt_id,)).fetchall()
        return [{"review_id": x[0], "created_at": x[2], **json.loads(x[1])} for x in rows]

    def add_review(self, attempt_id: str, review: dict):
        review_id = str(uuid.uuid4())
        with self.connect() as conn:
            conn.execute("INSERT INTO reviews VALUES(?,?,?,?)", (review_id, attempt_id, json.dumps(review, ensure_ascii=False), now()))
        return review_id

    def activity(self, activity_id: str):
        with self.connect() as conn:
            row=conn.execute("SELECT * FROM activities WHERE id=?",(activity_id,)).fetchone()
        return self._activity(row) if row else None

    @staticmethod
    def _activity(row):
        return {"id":row["id"],"attempt_id":row["attempt_id"],"kind":row["kind"],"created_at":row["created_at"],"payload":json.loads(row["payload_json"])}

    def add_activity(self, activity_id: str, attempt_id: str, kind: str, payload: dict):
        encoded=json.dumps(payload,ensure_ascii=False,sort_keys=True)
        with self.connect() as conn:
            conn.execute("INSERT OR IGNORE INTO activities VALUES(?,?,?,?,?)",(activity_id,attempt_id,kind,encoded,now()))
            row=conn.execute("SELECT * FROM activities WHERE id=?",(activity_id,)).fetchone()
            if row["attempt_id"]!=attempt_id or row["kind"]!=kind or row["payload_json"]!=encoded:
                raise ValueError("같은 기록 ID에 다른 내용이 전송되었습니다.")
        return self._activity(row)

    def activity_bundle(self, attempt_id: str):
        with self.connect() as conn:
            rows=conn.execute("SELECT * FROM activities WHERE attempt_id=? ORDER BY created_at,id",(attempt_id,)).fetchall()
        items=[self._activity(row) for row in rows]
        clarifications=[x for x in items if x["kind"]=="clarification"]
        practices=[x for x in items if x["kind"]=="practice"]
        for review in self.reviews(attempt_id):
            for answer in review.get("clarification_reviews",[]):
                for entry in clarifications:
                    if entry["id"]==answer["request_id"]:
                        entry["resolution"]={**answer,"reviewer":review["reviewer"],"created_at":review["created_at"]}
            for answer in review.get("practice_reviews",[]):
                for entry in practices:
                    if entry["id"]==answer["practice_id"]:
                        entry["teacher_review"]={**answer,"reviewer":review["reviewer"],"created_at":review["created_at"]}
        return {"events":[x for x in items if x["kind"]=="interaction"],"clarifications":clarifications,"practices":practices}
