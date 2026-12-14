"""Store every distinct source ID. Only the first match is scored."""

import json
import re
import sqlite3
from datetime import datetime, timezone

_TITLE_NOISE = re.compile(r"\(.*?\)|\[.*?\]|[^a-z0-9 ]+")


def normalize_title(title: str) -> str:
    t = _TITLE_NOISE.sub(" ", (title or "").lower())
    t = re.sub(r"\b(i|ii|iii|1|2|3|jr|junior|entry level|entry-level)\b", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def normalize_company(company: str) -> str:
    c = re.sub(r"[^a-z0-9 ]+", " ", (company or "").lower())
    c = re.sub(
        r"\b(inc|llc|ltd|corp|corporation|co|company|the|group|holdings|usa|us)\b",
        " ",
        c,
    )
    return re.sub(r"\s+", " ", c).strip()


def dedupe_key(company: str, title: str, location_bucket: str) -> str:
    return (
        f"{normalize_company(company)}|{normalize_title(title)}|{location_bucket or ''}"
    )


def connect(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY, company TEXT NOT NULL, title TEXT NOT NULL,
            posted_at TEXT, discovered_at TEXT NOT NULL, dedupe_key TEXT NOT NULL,
            status TEXT NOT NULL, posting TEXT NOT NULL, result TEXT
        );
        CREATE INDEX IF NOT EXISTS ix_jobs_dedupe ON jobs(dedupe_key);
        CREATE INDEX IF NOT EXISTS ix_jobs_status ON jobs(status);
    """)
    return conn


def ingest(conn, jobs):
    with conn:
        seen = {
            r["dedupe_key"]
            for r in conn.execute(
                "SELECT dedupe_key FROM jobs WHERE status != 'filtered_out'"
            )
        }
        for job in jobs:
            if not job["title"].strip():
                continue
            location = " ".join(job["location"].casefold().split())
            key = dedupe_key(job["company"], job["title"], location)
            status = "filtered_out" if key in seen else "pending"
            inserted = conn.execute(
                """
                INSERT INTO jobs (id,company,title,posted_at,discovered_at,dedupe_key,status,posting)
                VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING
            """,
                (
                    job["id"],
                    job["company"],
                    job["title"],
                    job.get("posted_at"),
                    datetime.now(timezone.utc).isoformat(),
                    key,
                    status,
                    json.dumps(job),
                ),
            )
            if inserted.rowcount:
                seen.add(key)


def repost_count(
    conn: sqlite3.Connection, company: str, title: str, days: int = 60
) -> int:
    """Count distinct posting dates for recently discovered listings."""
    nc, nt = normalize_company(company), normalize_title(title)
    rows = conn.execute(
        "SELECT company, title, COALESCE(substr(posted_at, 1, 10), substr(discovered_at, 1, 10)) AS d "
        "FROM jobs WHERE julianday('now') - julianday(discovered_at) <= ?",
        (days,),
    ).fetchall()
    return len(
        {
            r["d"]
            for r in rows
            if normalize_company(r["company"]) == nc
            and normalize_title(r["title"]) == nt
        }
    )
