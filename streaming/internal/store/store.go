// Package store keeps the running revenue aggregates and the consumed Kafka
// offsets in Postgres.
//
// Exactly-once mode writes a batch's aggregates and its partition offsets in ONE
// transaction, and only if the stored offset still equals the batch's first
// offset. So a batch is applied once or not at all: a consumer that crashes
// before COMMIT leaves nothing behind, and a "zombie" consumer that lost its
// partition in a rebalance is fenced off because the offset has moved on.
//
// Autocommit mode is the naive baseline: aggregates are written, and Kafka
// commits offsets on a timer, so a crash between the two re-delivers records.
package store

import (
	"context"
	"fmt"
	"sort"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"

	"github.com/serjankaur05/shopify-analytics-engine/streaming/internal/events"
)

const schema = `
create table if not exists stream_offsets (
  mode text not null, topic text not null, partition int not null,
  next_offset bigint not null default 0, owner text, updated_at timestamptz not null default now(),
  primary key (mode, topic, partition));
create table if not exists stream_totals (
  mode text primary key, events bigint not null default 0, pennies bigint not null default 0);
create table if not exists stream_country (
  mode text not null, country text not null, pennies bigint not null default 0, events bigint not null default 0,
  primary key (mode, country));
create table if not exists stream_seen (
  mode text not null, event_id text not null, primary key (mode, event_id));
`

type Store struct{ Pool *pgxpool.Pool }

func Open(ctx context.Context, dsn string) (*Store, error) {
	pool, err := pgxpool.New(ctx, dsn)
	if err != nil {
		return nil, err
	}
	// Several consumers start at once; serialize schema creation with an advisory lock.
	tx, err := pool.Begin(ctx)
	if err != nil {
		pool.Close()
		return nil, err
	}
	defer tx.Rollback(ctx)
	if _, err := tx.Exec(ctx, "select pg_advisory_xact_lock(8675309)"); err != nil {
		pool.Close()
		return nil, err
	}
	if _, err := tx.Exec(ctx, schema); err != nil {
		pool.Close()
		return nil, fmt.Errorf("schema: %w", err)
	}
	if err := tx.Commit(ctx); err != nil {
		pool.Close()
		return nil, err
	}
	return &Store{Pool: pool}, nil
}

func (s *Store) Close() { s.Pool.Close() }

// Reset clears one mode's state and creates an offset row per partition.
func (s *Store) Reset(ctx context.Context, mode, topic string, partitions int) error {
	tx, err := s.Pool.Begin(ctx)
	if err != nil {
		return err
	}
	defer tx.Rollback(ctx)
	for _, q := range []string{
		"delete from stream_offsets where mode = $1", "delete from stream_totals where mode = $1",
		"delete from stream_country where mode = $1", "delete from stream_seen where mode = $1",
	} {
		if _, err := tx.Exec(ctx, q, mode); err != nil {
			return err
		}
	}
	if _, err := tx.Exec(ctx, "insert into stream_totals (mode) values ($1)", mode); err != nil {
		return err
	}
	for p := 0; p < partitions; p++ {
		if _, err := tx.Exec(ctx,
			"insert into stream_offsets (mode, topic, partition) values ($1, $2, $3)", mode, topic, p); err != nil {
			return err
		}
	}
	return tx.Commit(ctx)
}

// Offsets returns the next offset to read for each partition (exactly-once resume point).
func (s *Store) Offsets(ctx context.Context, mode, topic string) (map[int32]int64, error) {
	rows, err := s.Pool.Query(ctx,
		"select partition, next_offset from stream_offsets where mode = $1 and topic = $2", mode, topic)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	out := map[int32]int64{}
	for rows.Next() {
		var p int32
		var o int64
		if err := rows.Scan(&p, &o); err != nil {
			return nil, err
		}
		out[p] = o
	}
	return out, rows.Err()
}

// Batch is the records one poll returned for one partition, in offset order.
type Batch struct {
	Partition   int32
	FirstOffset int64
	LastOffset  int64
	Orders      []events.Order
}

// ApplyResult reports what a transaction did.
type ApplyResult struct {
	Applied int // records added to the aggregates
	Fenced  int // records skipped because another consumer already owns that offset
}

// Apply writes a poll's batches in one transaction.
// exactlyOnce=true: each partition's batch only applies if stored next_offset == FirstOffset.
func (s *Store) Apply(ctx context.Context, mode, topic, owner string, batches []Batch, exactlyOnce bool) (ApplyResult, error) {
	var res ApplyResult
	tx, err := s.Pool.Begin(ctx)
	if err != nil {
		return res, err
	}
	defer tx.Rollback(ctx)

	var applied []events.Order
	sort.Slice(batches, func(i, j int) bool { return batches[i].Partition < batches[j].Partition }) // stable lock order
	for _, b := range batches {
		var n int64
		if exactlyOnce {
			n, err = exec(ctx, tx,
				`update stream_offsets set next_offset = $1, owner = $2, updated_at = now()
				 where mode = $3 and topic = $4 and partition = $5 and next_offset = $6`,
				b.LastOffset+1, owner, mode, topic, b.Partition, b.FirstOffset)
		} else {
			n, err = exec(ctx, tx,
				`update stream_offsets set next_offset = greatest(next_offset, $1), owner = $2, updated_at = now()
				 where mode = $3 and topic = $4 and partition = $5`,
				b.LastOffset+1, owner, mode, topic, b.Partition)
		}
		if err != nil {
			return res, err
		}
		if exactlyOnce && n == 0 {
			res.Fenced += len(b.Orders)
			continue
		}
		applied = append(applied, b.Orders...)
	}
	if len(applied) == 0 {
		return res, tx.Commit(ctx)
	}

	var total int64
	byCountry := map[string][2]int64{}
	ids := make([]string, 0, len(applied))
	for _, o := range applied {
		total += o.Pennies
		c := byCountry[o.Country]
		byCountry[o.Country] = [2]int64{c[0] + o.Pennies, c[1] + 1}
		ids = append(ids, o.EventID)
	}
	if _, err := tx.Exec(ctx,
		"update stream_totals set events = events + $1, pennies = pennies + $2 where mode = $3",
		len(applied), total, mode); err != nil {
		return res, err
	}
	for country, v := range byCountry {
		if _, err := tx.Exec(ctx,
			`insert into stream_country (mode, country, pennies, events) values ($1, $2, $3, $4)
			 on conflict (mode, country) do update set pennies = stream_country.pennies + excluded.pennies,
			 events = stream_country.events + excluded.events`,
			mode, country, v[0], v[1]); err != nil {
			return res, err
		}
	}
	// Distinct event IDs: lets the verifier tell duplicates (counted twice) from losses (never seen).
	if _, err := tx.Exec(ctx,
		`insert into stream_seen (mode, event_id) select $1, unnest($2::text[]) on conflict do nothing`,
		mode, ids); err != nil {
		return res, err
	}
	if err := tx.Commit(ctx); err != nil {
		return res, err
	}
	res.Applied = len(applied)
	return res, nil
}

func exec(ctx context.Context, tx pgx.Tx, sql string, args ...any) (int64, error) {
	tag, err := tx.Exec(ctx, sql, args...)
	if err != nil {
		return 0, err
	}
	return tag.RowsAffected(), nil
}

// Totals is the aggregate state for verification and monitoring.
type Totals struct {
	Events    int64
	Pennies   int64
	Distinct  int64
	ByCountry map[string]int64
}

func (s *Store) Totals(ctx context.Context, mode string, withDetail bool) (Totals, error) {
	t := Totals{ByCountry: map[string]int64{}}
	if err := s.Pool.QueryRow(ctx, "select events, pennies from stream_totals where mode = $1", mode).
		Scan(&t.Events, &t.Pennies); err != nil {
		return t, err
	}
	if !withDetail {
		return t, nil
	}
	if err := s.Pool.QueryRow(ctx, "select count(*) from stream_seen where mode = $1", mode).Scan(&t.Distinct); err != nil {
		return t, err
	}
	rows, err := s.Pool.Query(ctx, "select country, pennies from stream_country where mode = $1", mode)
	if err != nil {
		return t, err
	}
	defer rows.Close()
	for rows.Next() {
		var c string
		var p int64
		if err := rows.Scan(&c, &p); err != nil {
			return t, err
		}
		t.ByCountry[c] = p
	}
	return t, rows.Err()
}

// PartitionState is one row of stream_offsets, for recovery-time measurement.
type PartitionState struct {
	Partition  int32
	NextOffset int64
	Owner      string
	UpdatedAt  time.Time
}

func (s *Store) Partitions(ctx context.Context, mode, topic string) ([]PartitionState, error) {
	rows, err := s.Pool.Query(ctx,
		`select partition, next_offset, coalesce(owner, ''), updated_at from stream_offsets
		 where mode = $1 and topic = $2 order by partition`, mode, topic)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var out []PartitionState
	for rows.Next() {
		var p PartitionState
		if err := rows.Scan(&p.Partition, &p.NextOffset, &p.Owner, &p.UpdatedAt); err != nil {
			return nil, err
		}
		out = append(out, p)
	}
	return out, rows.Err()
}
