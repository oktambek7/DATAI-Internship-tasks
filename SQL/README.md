# NorthBank — Data Engineering Selection, Stage 1 (Advanced SQL)

You are a Data Engineer at **NorthBank Payments**, a digital bank operating in Uzbekistan,
Kazakhstan, the UK, Germany and the US. Finance, Risk and Fraud all depend on a replica of the
legacy core ledger, and it is messy:
* duplicated gateway retries
* untrusted device clocks
* a corrupted merchant hierarchy
* balances that don't reconcile

Your job is to answer **10 business questions in SQL** (T1–T10), exactly as the bank's rulebook
defines them.

## What's in this package

| File | What it is |
|---|---|
| `README.md` | this file: setup, rules and how to submit |
| `DATASET.md` | the tables and the **Ledger Rulebook (R1–R12)**. Read it twice: every task depends on it |
| `TASKS.md` | the 10 tasks, each with its exact expected output (columns, types, order) |
| `sql/` | schema and loader used by Docker |
| `docker-compose.yml` | PostgreSQL 16 with the data loaded automatically |
| `submission/` | empty templates `task01.sql … task10.sql`, `task07a.sql`, `task07b.sql` |

The dataset is posted separately: `northbank_public.tar.gz` (~108 MB, 2.78 million transactions).

## Setup

You need **PostgreSQL 16**. The easiest way is Docker:

```bash
mkdir -p data && tar -xzf northbank_public.tar.gz -C data
docker compose up -d                      # first start loads the data (~1–2 minutes)
docker compose logs -f db                 # wait until you see "Done."
psql postgresql://intern:intern@localhost:5432/northbank
```

Then, inside `psql`:

```sql
CREATE SCHEMA IF NOT EXISTS work;
SET search_path = work, nb, public;
```

**Without Docker:** create a database, run `sql/00_schema.sql`, then load each CSV from `data/`
into the matching `nb.<table>` (for example with `\copy nb.transactions FROM 'data/transactions.csv'
CSV HEADER`).

## How your answers are graded

* Your SQL files are executed **automatically**, in order (task01 … task10), in one session with
  `search_path = work, nb, public`.
* They run on a **hidden dataset**: same structure and rules, different data, plus extra edge
  cases. A query that is tailored to the public data will fail. Write from the rules.
* For each task, the rows returned by the **last** statement in the file are compared with the
  expected result. Column names, column order and row order must match `TASKS.md`.
* `nb` is **read-only**. Create every helper object (tables, views, indexes) in schema `work`.
* Each file has a **45-second** time limit.
* Score: 0–100. Every task carries equal weight, and passing the hidden edge cases also counts.

## How to submit (Telegram bot)

1. Open the bot and send `/start`. Register with your full name and phone number.
2. Put your files in one `.zip` archive: `task01.sql … task10.sql`, `task07a.sql`, `task07b.sql`.
   Folders inside the zip are fine. Missing files simply score 0.
3. Send the zip to the bot **as a file**. The bot shows which files it found and asks you to
   confirm. The attempt only counts after you confirm.
4. You'll receive your **total score** in the bot within a few minutes.

**You have 2 attempts. Your best score counts.** Test your queries locally before submitting.

## Rules

* Individual work. Near-identical submissions are detected automatically.
* AI tools are allowed, but the top candidates will **defend their code live** in the next
  stage. You must be able to explain every line you submit.
* Submissions are accepted only between the opening date and the deadline announced in the channel.

Good luck!
