# NorthBank Payments — Dataset & Ledger Rulebook

You are joining the Data Platform team at **NorthBank Payments**, a digital bank that
operates in Uzbekistan, Kazakhstan, the UK, Germany and the US. Finance, Risk and
Fraud all query a read replica of the legacy core ledger. That replica is what you get.

Everyone receives the same public dataset. Your SQL, however, is **graded on a hidden
dataset** produced by the same system, with different numbers and different anomalies.
Sharing result numbers won't help anyone: only queries that implement the rules pass.

The **Ledger Rulebook** (section 3) is the only definition of correct. If the data looks
like it contradicts the rulebook, the rulebook wins. Every case the grader checks
is covered by rules R1–R12, so if something seems open, re-read the rulebook carefully.

---

## 1. Getting started

```bash
# in this folder (next to docker-compose.yml):
mkdir -p data && tar -xzf northbank_public.tar.gz -C data
docker compose up -d          # PostgreSQL 16 on localhost:5432, loads ./data on first start
docker compose logs -f db     # wait for "Done." (medium dataset: ~1–2 minutes)
psql postgresql://intern:intern@localhost:5432/northbank
```

To reload from scratch, run `docker compose down -v && docker compose up -d`.

The files are under `nb`. Create all of your own objects in `work`
(`CREATE SCHEMA work;`). The grader runs your files with `search_path = work, nb`.

| Table | Rows | Notes |
|---|---|---|
| `nb.customers` | 50,000 | CRM copy, so emails aren't normalised |
| `nb.accounts` | 71,270 | `opening_balance` is the migrated balance at 2025-01-01 00:00 Asia/Tashkent |
| `nb.merchants` | 2,000 | parent/child hierarchy from the nightly MDM import, with no FK |
| `nb.transactions` | 2,778,155 | append-only event log from 3 source systems |
| `nb.fx_rates` | 933 | ECB + INTERNAL feeds. There's no PK and the loader re-runs |
| `nb.balance_snapshots` | 381,578 | month-end balances produced by the core ledger job |
| `nb.aml_alerts` | 5 | Risk alerts that need fund tracing |

The period covered is **2025-01-01 00:00 to 2025-07-01 00:00, Asia/Tashkent**.

## 2. Column reference

See `sql/00_schema.sql`. The key columns:

* `transactions.amount` is always positive and in the account's currency. The direction comes from `txn_type`.
* `transactions.created_at` is when the request was created, on the client's clock. **Mobile device clocks are not trusted.**
* `transactions.posted_at` is when the ledger posted the row (server clock). It's NULL unless `status = 'posted'`.
* `transactions.idempotency_key` is the key the client sends so retries are safe. Legacy `core` rows have none (NULL).
* `transactions.transfer_group_id` links a `transfer_out` row to its `transfer_in` row.
* `transactions.reversal_of_txn_id` is the transaction a `reversal` cancels. There's no FK, because old rows were purged.
* `fx_rates.rate_to_usd` is the USD value of 1 unit of the currency. `loaded_at` is when the loader wrote the row.

## 3. Ledger Rulebook (authoritative)

**R1 Reporting timezone.** All business dates and months use **Asia/Tashkent (UTC+5)**.
A row's *business date* is the Asia/Tashkent calendar date of its `posted_at`.

**R2 Ledger time.** Balances, volumes and reconciliation use `posted_at`. They never use `created_at`.

**R3 Only posted rows move money.** `pending` and `failed` rows never affect balances or volumes.

**R4 Canonical row per idempotency key.** Several posted rows can share an
`idempotency_key` (the card gateway retries, and sometimes it retries with a different
amount). Only the **canonical** row counts. It is the posted row with the earliest
`created_at`, with ties broken by the lowest `txn_id`. A row whose `idempotency_key` is NULL is
always its own group.

**R5 Sign convention.** `purchase`, `transfer_out` and `fee` are debits (−amount).
`deposit`, `refund`, `transfer_in` and `reversal` are credits (+amount).
Only debits are ever reversed, so a reversal is always a credit.

**R6 Orphan reversals.** If a `reversal` points at a `txn_id` that doesn't exist in
`nb.transactions`, it's an orphan. Orphans are excluded from the ledger (they don't
affect balances or volumes) and they're reported as a data-quality issue.

**R7 Reversal amount.** A reversal is applied at its own `amount`, even when that amount
differs from the original's. The difference is reported as a data-quality issue.

**R8 Account balance.** The balance at time *T* is `opening_balance` plus the signed amounts
of all canonical posted rows with `posted_at < T`. Rows posted after an account was closed
still count, because the legacy system kept posting. They're reported as a data-quality issue.

**R9 FX conversion.** A transaction converts to USD at the rate for its **business date**,
chosen in this order:
1. the ECB rate for that date
2. the INTERNAL rate for that date
3. the most recent ECB rate before that date
4. the most recent INTERNAL rate before that date

When the same `(rate_date, currency, source)` was loaded more than once, the row with the
latest `loaded_at` wins. USD has a rate of 1. Never round the rate. Round only the final
aggregated USD amount, to 2 dp.

**R10 Month-end snapshots.** `balance_snapshots.closing_balance` for `month_end = M` is the R8
balance at the first instant of the following month in Asia/Tashkent. A snapshot is
*expected* for every account that was opened before that instant and wasn't closed before
the first instant of month M.

**R11 Transfers.** A transfer is a `transfer_out` row and a `transfer_in` row that share a
`transfer_group_id`. Only pairs where **both** sides are canonical and posted count as a
completed transfer.

**R12 Merchant volume.** Merchant net volume is canonical posted `purchase` minus `refund`
minus `reversal`, counting only rows with a non-NULL `merchant_id`, converted to USD with R9.

## 4. What the source systems do

| source_system | Writes | Known behaviour |
|---|---|---|
| `card_gw` | purchases, refunds | retries on timeout with the same idempotency key, and has been seen retrying with a different amount. Settlement can be 1–72 h after `created_at` |
| `mobile` | purchases, deposits, transfers | uses the device clock for `created_at` |
| `core` | fees, reversals, transfers, deposits | no idempotency keys on fees and reversals. Monthly fees are posted in one batch, so they share the same timestamp |
