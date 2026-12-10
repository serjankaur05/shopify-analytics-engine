# Real-time order stream: Kafka + Go, exactly-once under a consumer crash

The batch pipeline in this repo loads orders once a day. This is the streaming
version: the same 36,969 orders replayed 10 times (369,690 events) through
Kafka to a group of Go consumers that keep live revenue totals in Postgres.
The test kills a consumer with SIGKILL mid-stream and checks that every order
was still counted exactly once.

```
orders.jsonl ──► producer (Go, idempotent, acks=all, keyed by customer_id)
                     │
                     ▼
        Kafka topic, 12 partitions ──► consumer group (Go, cooperative-sticky)
                                        c1   c2 ✗ SIGKILL at 8 s   c3   c4 joins at 16 s
                                         │
                                         ▼  one transaction per poll:
                              Postgres:  aggregates + partition offsets
```

## How exactly-once works here

Kafka's own auto-commit stores the consumer's position separately from the
results it wrote, so a crash between the two re-delivers records. Here:

1. **Offsets live in Postgres, next to the results.** Each poll's aggregates and
   each partition's new offset are written in **one transaction**. A crash before
   COMMIT leaves nothing; a crash after leaves both.
2. **New owners resume from Postgres.** When a partition is assigned, the fetch
   position is replaced with the stored offset (`AdjustFetchOffsetsFn`).
3. **Zombies are fenced.** A batch only applies if the stored offset still equals
   the batch's first offset, so a consumer that lost a partition in a rebalance
   cannot double-count it.
4. **Rebalances wait for the commit.** `BlockRebalanceOnPoll` holds a rebalance
   until the current batch's transaction has committed.

The baseline (`autocommit`) is the common default: write the results, let Kafka
commit offsets every 5 seconds.

## Results

Real Kafka 3.9 broker and Postgres 16 on a GitHub Actions runner
([workflow](../.github/workflows/streaming.yml), raw results and every
consumer's log on the [`streaming-results`](../../tree/streaming-results) branch).

**Crash test**: 369,690 events at 15,000 events/s, 3 consumers, consumer c2
SIGKILLed at 8 s (it owned 4 of 12 partitions), c4 added at 16 s.

| Mode | Counted | Duplicates | Lost | Revenue error | Countries wrong | Exact |
|---|---:|---:|---:|---:|---:|---|
| **exactly-once** | 369,690 | **0** | **0** | **£0.00** | 0 | ✅ |
| autocommit | 417,274 | 47,584 (12.9%) | 0 | +£24,407,109.72 | 37 of 41 | ❌ |

- After the SIGKILL, the dead consumer's partitions resumed on other consumers
  **6.2 s** later. That is the group's 6 s session timeout: the broker waits that
  long before deciding a silent member is dead.
- Across the two crash-test runs, autocommit double-counted 34,788 and 47,584
  events (every record processed since its last 5-second commit). Exactly-once
  was exact both times.

**Throughput** (unthrottled producer, no failures): the producer wrote
369,690 events in 0.6 s, and the exactly-once consumer group processed them
in 4.25 s end to end, about **87,000 events/s**, with every total exact. The
monitor samples every 250 ms, so treat that figure as approximate.

## Tests

- `internal/store`: a zombie re-sending an old batch is fenced, not counted;
  autocommit re-delivery is counted twice and detected.
- `internal/consumer`: against an in-memory Kafka cluster (franz-go `kfake`), a
  consumer stops part-way, two others take over, and totals come out exact.
- `cmd/chaos`: the end-to-end crash test above, run in CI on every change.

## Run it

```bash
docker run -d -p 9092:9092 apache/kafka:3.9.0
docker run -d -p 5432:5432 -e POSTGRES_USER=stream -e POSTGRES_PASSWORD=stream -e POSTGRES_DB=stream postgres:16
export PG_DSN=postgres://stream:stream@localhost:5432/stream?sslmode=disable
python export_orders.py orders.jsonl          # needs the dbt-built warehouse
go test ./... && go build -o bin/ ./cmd/...
./bin/chaos -orders orders.jsonl -bin bin -out results
```
