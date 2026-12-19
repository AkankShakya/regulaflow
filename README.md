# RegulaFlow

A bank must report to its regulator from data that arrives late, duplicated or
wrong. RegulaFlow ingests daily bank files, checks and reconciles them, and
produces monthly regulatory-style reports with an audit trail.

All data is synthetic. Report layouts are illustrative, not real RBI formats.

## Status

| Module | Contents | State |
|---|---|---|
| 1 | Schema, partitioning, audit triggers, synthetic data with known defects | Done |
| 2 | File ingestion into raw: chunked, incremental, safe to re-run | Next |
| 3 | Data quality rules, exception table, reconciliation | Planned |
| 4 | Monthly report stored procedures (PL/pgSQL and Oracle PL/SQL) | Planned |
| 5 | Airflow DAG: retries, backfill, failure recovery | Planned |
| 6 | CI, benchmarks, failure demo | Planned |

## Data flow

```mermaid
flowchart LR
    G[Generator] --> F[Daily CSV files]
    F -->|module 2| R[(raw: text, unconstrained)]
    R -->|module 3| C[(core: typed, constrained)]
    R -->|module 3| X[(exceptions)]
    C -->|module 4| P[(reports)]
    C --> A[(audit)]
```

## Setup

Needs Python 3.11+ and Docker.

```bash
docker compose up -d --wait postgres
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```

Load a clean dataset to practise on:

```bash
python -m regulaflow.generate --out data/clean
python -m regulaflow.db reset            # deletes existing RegulaFlow tables
python -m regulaflow.db seed-demo data/clean
docker compose exec postgres psql -U regulaflow
```

Set `REGULAFLOW_DSN` to use a different Postgres. Tests create and drop their
own `regulaflow_test` database, so that user needs permission to create databases.

## Core schema

```mermaid
erDiagram
    customers ||--o{ accounts : owns
    accounts ||--o{ transactions : has
    accounts ||--o{ daily_balances : has
    customers { text customer_id PK }
    accounts { text account_id PK
               text customer_id FK }
    transactions { text txn_id PK
                   date txn_date PK
                   text account_id FK
                   numeric amount }
    daily_balances { text account_id PK
                     date balance_date PK
                     numeric closing_balance }
```

## Oracle

`db/oracle/01_schema.sql` is the Oracle version of the core and audit tables.
**It has not been run yet.** To try it:

```bash
docker compose --profile oracle up -d oracle
docker compose logs -f oracle            # wait for DATABASE IS READY TO USE
docker compose exec oracle sqlplus regulaflow/regulaflow@//localhost/FREEPDB1 @/sql/01_schema.sql
```
