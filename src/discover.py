"""Read public Greenhouse job boards without visiting application links."""

import html
import json
import re
import urllib.request
from datetime import datetime, timezone


def html_to_text(s: str) -> str:
    s = html.unescape(s or "")
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>|</div>", "\n", s)
    s = re.sub(r"(?i)<li[^>]*>", "• ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    return re.sub(r"\n\s*\n+", "\n", s).strip()


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def _parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def _greenhouse(company: dict, data: dict) -> list[dict]:
    out = []
    for j in data.get("jobs", []):
        job_type = None
        for m in j.get("metadata") or []:
            if isinstance(m.get("value"), str) and re.search(
                r"time|employment|type", m.get("name", ""), re.I
            ):
                job_type = m["value"]
        out.append(
            {
                "id": f"greenhouse:{company['board']}:{j['id']}",
                "company": company["name"],
                "title": j.get("title", "").strip(),
                "location": (j.get("location") or {}).get("name", ""),
                "url": j.get("absolute_url"),
                "posted_at": _iso(
                    _parse_iso(j.get("first_published") or j.get("updated_at"))
                ),
                "description": html_to_text(j.get("content", "")),
                "job_type": job_type,
            }
        )
    return out


def fetch(board, company):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", board):
        raise ValueError("Expected a board slug")
    url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
    with urllib.request.urlopen(url, timeout=45) as response:
        data = json.load(response)
    if not isinstance(data.get("jobs"), list):
        raise ValueError("Missing jobs array")
    return [
        dict(j, source="greenhouse")
        for j in _greenhouse({"board": board, "name": company}, data)
    ]
