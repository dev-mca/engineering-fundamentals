---
name: databases
description: Data modelling and database work. Use when designing or changing tables, collections or schemas, writing queries or ORM code, adding indexes, writing migrations, handling transactions or concurrent updates, or investigating slow queries.
---

# Databases

Data outlives code. A bad function is rewritten in an hour; bad data stays.

## Modelling

- Name the entities, relationships and invariants first.
- Let the database enforce what must always be true: primary and foreign keys,
  `NOT NULL`, `UNIQUE`, `CHECK`. Application checks alone lose races.
- Normalise by default; denormalise only for a measured need, and say who keeps
  the copies consistent.
- Money as decimals or integer minor units; timestamps with time zone, stored as
  UTC.

## Queries

- Parameterised statements only.
- Select the columns you need; paginate unbounded results.
- Watch for N+1 queries in ORM code: log the SQL and count the statements.
- Add indexes for real access paths and confirm with the query plan (`EXPLAIN`).
  Every index also slows writes.

## Transactions

- One business operation = one transaction; keep it short and never wait for a
  user or a remote service inside it.
- Read-then-write is a race. Use an atomic update, a unique constraint, optimistic
  locking (version column) or `SELECT … FOR UPDATE`.
- Know the isolation level you run at; retry on serialisation failures.

## Migrations

- Every schema change is a versioned migration in version control; never edit one
  that has been applied.
- Change live systems in steps (expand → migrate data → contract) so old and new
  code both work during the deployment.
- Try destructive changes on a copy, have a backup and a way back, and ask the
  user before running anything against real data.

## Testing

Test queries and constraints against the same database engine as production (a
throwaway container); test business rules without a database (see `testing`).
