-- =====================================================================
-- NorthBank Payments — Week 1 source schema (PostgreSQL 16)
-- This mirrors the legacy "core_ledger" replica that Finance and Risk query.
-- Only primary keys exist. Designing indexes is part of your job.
-- =====================================================================
SET client_min_messages = warning;
CREATE SCHEMA IF NOT EXISTS nb;
SET search_path = nb, public;

CREATE TABLE IF NOT EXISTS nb.customers (
    customer_id   integer      PRIMARY KEY,
    full_name     text         NOT NULL,
    email         text         NOT NULL,      -- legacy CRM: casing/whitespace not normalised
    country       char(2)      NOT NULL,
    segment       text         NOT NULL,      -- retail | premium | business
    created_at    timestamptz  NOT NULL
);

CREATE TABLE IF NOT EXISTS nb.accounts (
    account_id       bigint        PRIMARY KEY,
    customer_id      integer       NOT NULL REFERENCES nb.customers,
    currency         char(3)       NOT NULL,  -- USD EUR GBP UZS KZT
    account_type     text          NOT NULL,  -- card | current | savings
    status           text          NOT NULL,  -- active | closed | frozen
    opened_at        timestamptz   NOT NULL,
    closed_at        timestamptz,
    opening_balance  numeric(16,2) NOT NULL,  -- balance migrated at 2025-01-01 00:00 Asia/Tashkent (0 for newer accounts)
    overdraft_limit  numeric(16,2) NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS nb.merchants (
    merchant_id         integer PRIMARY KEY,
    parent_merchant_id  integer,             -- no FK: populated by a nightly MDM import
    name                text    NOT NULL,
    mcc                 char(4) NOT NULL,
    country             char(2) NOT NULL
);

CREATE TABLE IF NOT EXISTS nb.transactions (
    txn_id              bigint        PRIMARY KEY,
    account_id          bigint        NOT NULL,     -- no FK (replica)
    merchant_id         integer,                    -- NULL for non-merchant activity
    txn_type            text          NOT NULL,     -- purchase | refund | deposit | transfer_out | transfer_in | fee | reversal
    amount              numeric(16,2) NOT NULL,     -- always > 0, in account currency
    currency            char(3)       NOT NULL,
    status              text          NOT NULL,     -- posted | pending | failed
    created_at          timestamptz   NOT NULL,     -- when the request was created (client/device clock!)
    posted_at           timestamptz,                -- when the ledger posted it (server clock). NULL unless posted
    source_system       text          NOT NULL,     -- core | card_gw | mobile
    idempotency_key     text,                       -- NULL for legacy core rows
    transfer_group_id   text,                       -- links transfer_out <-> transfer_in
    reversal_of_txn_id  bigint                      -- reversal -> original txn (no FK: legacy purges happened)
);

CREATE TABLE IF NOT EXISTS nb.fx_rates (
    rate_date    date           NOT NULL,
    currency     char(3)        NOT NULL,
    source       text           NOT NULL,   -- ECB | INTERNAL
    rate_to_usd  numeric(20,10) NOT NULL,   -- 1 unit of currency = rate_to_usd USD
    loaded_at    timestamptz    NOT NULL    -- no PK: the loader re-runs and appends
);

CREATE TABLE IF NOT EXISTS nb.balance_snapshots (
    account_id      bigint        NOT NULL,
    month_end       date          NOT NULL,
    closing_balance numeric(16,2) NOT NULL,  -- produced by the core ledger month-end job
    PRIMARY KEY (account_id, month_end)
);

CREATE TABLE IF NOT EXISTS nb.aml_alerts (
    alert_id    integer     PRIMARY KEY,
    account_id  bigint      NOT NULL,
    alert_ts    timestamptz NOT NULL,
    rule        text        NOT NULL
);
