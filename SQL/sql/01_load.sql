-- Loads the CSV files mounted at /data (see docker-compose.yml).
SET search_path = nb, public;
\echo 'Loading NorthBank dataset from /data ...'
COPY nb.customers         FROM '/data/customers.csv'         WITH (FORMAT csv, HEADER true);
COPY nb.accounts          FROM '/data/accounts.csv'          WITH (FORMAT csv, HEADER true);
COPY nb.merchants         FROM '/data/merchants.csv'         WITH (FORMAT csv, HEADER true);
COPY nb.transactions      FROM '/data/transactions.csv'      WITH (FORMAT csv, HEADER true);
COPY nb.fx_rates          FROM '/data/fx_rates.csv'          WITH (FORMAT csv, HEADER true);
COPY nb.balance_snapshots FROM '/data/balance_snapshots.csv' WITH (FORMAT csv, HEADER true);
COPY nb.aml_alerts        FROM '/data/aml_alerts.csv'        WITH (FORMAT csv, HEADER true);
ANALYZE;
\echo 'Done.'
SELECT 'transactions' AS t, count(*) FROM nb.transactions
UNION ALL SELECT 'accounts', count(*) FROM nb.accounts
UNION ALL SELECT 'merchants', count(*) FROM nb.merchants;
