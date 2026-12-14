# Job-Search Assistant

Collect open positions from a public Greenhouse board, remove repeated listings from the scoring queue, and review Claude’s fit assessments in a terminal. **Only a person can apply.** The word `apply` is a recommendation. The program has no form filler, browser controller, or submission command.

## Try it offline

Use Python 3.11 or newer in a virtual environment. Run these commands from the project root.

```sh
python -m pip install -r requirements.txt
python -m src demo
python -m unittest discover -s tests -v
```

The demo uses an in-memory database and fixed fictional scores. Four listings produce three rows because two titles normalize to the same key. No account or profile is needed.

### Sample output with identifying details omitted

| Title | Score | Tier | Bucket |
|---|---:|---|---|
| Inventory Coordinator | 85 | qualified | apply |
| Operations Analyst | 60 | stretch | maybe |
| Data Engineer | 45 | reach | archive |

These are test inputs, not observed hiring outcomes or predictions from a live model.

## Use a public board

1. Run `python -m src fetch BOARD_SLUG "Company Name"` with the employer’s Greenhouse board slug and a consistent company name. This fetches listings and prints the pending count. It does not call Claude.
2. Copy `profile.example.yaml` to `profile.yaml` and replace the fictional details. Omit private identifiers. Copy `.env.example` to `.env`. Set `ANTHROPIC_API_KEY` and set `SCORE_MODEL` to an available Claude model that supports structured outputs.
3. Run `python -m src score --limit 1` to score the oldest pending listing. **This sends your profile and listing text to Anthropic and can incur charges.** The limit counts listings. Increase it deliberately.
4. Run `python -m src report` to see saved results without another model call. The local `jobs.sqlite3` database includes listing text, URLs, and model explanations. Keep it private along with your profile and environment file.

## How it works

**Discovery and SQL deduplication.** `src/discover.py` decodes Greenhouse HTML and builds IDs from the board slug and posting ID. In `src/tracker.py`, SQLite ignores primary-key conflicts. A second check uses indexed keys built from normalized company, title, and location. It removes common corporate suffixes and junior title markers, then folds case and whitespace in the location. Later matching rows stay in the database as `filtered_out`. Similar openings can merge, and different location spellings can slip through. A repeated ID does not refresh the saved description.

**Reposts.** The tracker looks at rows discovered in the last 60 days for the same normalized company and title across locations. It counts distinct posting dates, falling back to discovery dates. Three or more dates add a repost flag at scoring time. Existing scores stay unchanged.

**Scoring.** `src/score.py` asks Claude to assess interview fit and alignment with the profile. The rubric treats 85–100 as strong, 70–84 as good, 50–69 as uncertain and below 50 as poor. The score is a judgment, not a calibrated probability. Python clamps it to 0–100 and assigns `apply` at 70+, `maybe` at 50–69 and `archive` below 50. A suspicious posting or a missing mandatory computing or engineering degree for an AI, data or analysis role in family B overrides the score and forces archival.

Claude selects a base tier of qualified, stretch or reach. Missing required qualifications lower it one step. Two or more flags lower it another step, stopping at reach. These adjustments leave the numerical score unchanged.

**Untrusted listings.** The rubric and candidate profile go in the system message. Posting fields are JSON in a separate user message. The prompt tells Claude to ignore embedded instructions. No tools are supplied. The scorer requests a JSON schema and validates the result again locally before saving. Malformed responses leave the listing pending. These measures limit actions and output shape. An adversarial posting can still distort a judgment or elicit profile details, so review the results yourself.

This standalone edition keeps the Greenhouse adapter and scoring rules, simplifies location grouping, and uses a profile in place of a résumé. It omits personal search filters, notifications, and application automation.
