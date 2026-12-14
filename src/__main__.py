"""Run a fixture demo, fetch listings, or score a bounded batch."""

import argparse
import json
import os
from contextlib import closing
from pathlib import Path

import yaml
from dotenv import load_dotenv

from . import discover, score, tracker


def demo_jobs():
    for i, title in enumerate(
        [
            "Inventory Coordinator",
            "Inventory Coordinator II",
            "Operations Analyst",
            "Data Engineer",
        ]
    ):
        yield {
            "id": str(i),
            "title": title,
            "company": "Example Supply",
            "location": "Example City",
        }


def fixture(job, dates):
    value = {"0": 85, "2": 60, "3": 45}[job["id"]]
    return dict(
        score=value,
        tier={"0": "qualified", "2": "stretch", "3": "reach"}[job["id"]],
        family="A" if value == 85 else "B",
        reasons=["Illustrative fixture", "No model call"],
        missing_requirements=[],
        red_flags=[],
        hard_blockers=[],
        experience_years_required=0,
    )


def process(conn, judge, limit):
    rows = conn.execute(
        "SELECT id,posting FROM jobs WHERE status='pending' ORDER BY rowid LIMIT ?",
        (limit,),
    ).fetchall()
    for row in rows:
        job = json.loads(row["posting"])
        dates = tracker.repost_count(conn, job["company"], job["title"])
        result = score.apply_rules(judge(job, dates), dates)
        with conn:
            conn.execute(
                "UPDATE jobs SET status=?,result=? WHERE id=?",
                (result["status"], json.dumps(result), row["id"]),
            )


def report(conn):
    print("Title | Score | Tier | Bucket")
    for row in conn.execute(
        "SELECT title,result FROM jobs WHERE result IS NOT NULL ORDER BY rowid"
    ):
        r = json.loads(row["result"])
        title = "".join(c for c in row["title"] if c.isprintable())
        print(title, r["score"], r["tier"], r["bucket"], sep=" | ")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="mode", required=True)
    commands.add_parser("demo")
    fetch = commands.add_parser("fetch")
    fetch.add_argument("board")
    fetch.add_argument("company")
    scoring = commands.add_parser("score")
    scoring.add_argument("--limit", type=int, default=1)
    commands.add_parser("report")
    args = p.parse_args()
    with closing(
        tracker.connect(":memory:" if args.mode == "demo" else "jobs.sqlite3")
    ) as conn:
        if args.mode == "demo":
            tracker.ingest(conn, demo_jobs())
            process(conn, fixture, 4)
        elif args.mode == "fetch":
            tracker.ingest(conn, discover.fetch(args.board, args.company))
            print(
                "Pending:",
                conn.execute(
                    "SELECT count(*) FROM jobs WHERE status='pending'"
                ).fetchone()[0],
            )
            return
        elif args.mode == "score":
            if args.limit < 1:
                p.error("Use a positive limit")
            load_dotenv(".env", interpolate=False)
            model = os.environ.get("SCORE_MODEL")
            if not model or not os.environ.get("ANTHROPIC_API_KEY"):
                p.error("Set both values in .env first")
            from anthropic import Anthropic

            profile = yaml.safe_load(Path("profile.yaml").read_text(encoding="utf8"))
            if not isinstance(profile, dict) or not profile:
                p.error("Expected a nonempty profile mapping")
            with Anthropic(
                base_url="https://api.anthropic.com", max_retries=0
            ) as client:
                process(
                    conn,
                    lambda job, n: score.call_claude(client, model, profile, job, n),
                    args.limit,
                )
        report(conn)


if __name__ == "__main__":
    main()
