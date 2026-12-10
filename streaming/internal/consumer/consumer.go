// Package consumer reads order events from Kafka in a consumer group and keeps
// running revenue totals in Postgres.
//
// Exactly-once mode:
//   - Kafka auto-commit is off. The consumer's position lives in Postgres and is
//     written in the same transaction as the aggregates (store.Apply).
//   - When partitions are assigned, the fetch offsets are replaced with the
//     Postgres offsets (AdjustFetchOffsetsFn), so a new owner resumes exactly
//     where the last committed transaction ended.
//   - Rebalances are held until the current batch has committed
//     (BlockRebalanceOnPoll + AllowRebalance), and the offset check in Apply
//     fences any consumer that kept processing a partition it lost.
//
// Autocommit mode is the common default: Kafka commits polled offsets every few
// seconds, so a crash re-delivers whatever was processed since the last commit.
package consumer

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"time"

	"github.com/twmb/franz-go/pkg/kgo"

	"github.com/serjankaur05/shopify-analytics-engine/streaming/internal/events"
	"github.com/serjankaur05/shopify-analytics-engine/streaming/internal/store"
)

type Config struct {
	Brokers        []string
	Topic          string
	Group          string
	ID             string
	Mode           string // "exactly-once" or "autocommit"
	SessionTimeout time.Duration
	Logf           func(format string, args ...any)
}

// Stats counts what this consumer did; returned when Run exits.
type Stats struct {
	Polled  int64 `json:"polled"`
	Applied int64 `json:"applied"`
	Fenced  int64 `json:"fenced"`
}

func (c *Config) logf(format string, args ...any) {
	if c.Logf != nil {
		c.Logf(format, args...)
		return
	}
	log.Printf(format, args...)
}

func Run(ctx context.Context, cfg Config, st *store.Store) (Stats, error) {
	var stats Stats
	exactlyOnce := cfg.Mode == "exactly-once"
	if !exactlyOnce && cfg.Mode != "autocommit" {
		return stats, fmt.Errorf("unknown mode %q", cfg.Mode)
	}
	if cfg.SessionTimeout == 0 {
		cfg.SessionTimeout = 6 * time.Second
	}
	opts := []kgo.Opt{
		kgo.SeedBrokers(cfg.Brokers...),
		kgo.ClientID(cfg.ID),
		kgo.ConsumerGroup(cfg.Group),
		kgo.ConsumeTopics(cfg.Topic),
		kgo.Balancers(kgo.CooperativeStickyBalancer()),
		kgo.SessionTimeout(cfg.SessionTimeout),
		kgo.HeartbeatInterval(cfg.SessionTimeout / 6),
		kgo.FetchMaxWait(250 * time.Millisecond),
		kgo.ConsumeResetOffset(kgo.NewOffset().AtStart()),
		kgo.OnPartitionsAssigned(func(_ context.Context, _ *kgo.Client, m map[string][]int32) {
			cfg.logf(`{"event":"assigned","consumer":%q,"partitions":%v,"ts":%d}`, cfg.ID, m[cfg.Topic], time.Now().UnixMilli())
		}),
		kgo.OnPartitionsRevoked(func(_ context.Context, _ *kgo.Client, m map[string][]int32) {
			cfg.logf(`{"event":"revoked","consumer":%q,"partitions":%v,"ts":%d}`, cfg.ID, m[cfg.Topic], time.Now().UnixMilli())
		}),
	}
	if exactlyOnce {
		opts = append(opts,
			kgo.DisableAutoCommit(),
			kgo.BlockRebalanceOnPoll(),
			kgo.AdjustFetchOffsetsFn(func(ctx context.Context, m map[string]map[int32]kgo.Offset) (map[string]map[int32]kgo.Offset, error) {
				stored, err := st.Offsets(ctx, cfg.Mode, cfg.Topic)
				if err != nil {
					return nil, err
				}
				for p := range m[cfg.Topic] {
					m[cfg.Topic][p] = kgo.NewOffset().At(stored[p])
				}
				return m, nil
			}),
		)
	} else {
		opts = append(opts, kgo.AutoCommitInterval(5*time.Second))
	}

	cl, err := kgo.NewClient(opts...)
	if err != nil {
		return stats, err
	}
	defer func() {
		// With BlockRebalanceOnPoll, leaving the group waits for the blocked
		// rebalance, so release it before closing.
		cl.AllowRebalance()
		cl.Close()
	}()

	for {
		fetches := cl.PollFetches(ctx)
		if fetches.IsClientClosed() || ctx.Err() != nil {
			return stats, nil
		}
		for _, fe := range fetches.Errors() {
			if errors.Is(fe.Err, context.Canceled) {
				return stats, nil
			}
			cfg.logf(`{"event":"fetch_error","consumer":%q,"partition":%d,"error":%q}`, cfg.ID, fe.Partition, fe.Err.Error())
		}
		var batches []store.Batch
		fetches.EachPartition(func(p kgo.FetchTopicPartition) {
			if len(p.Records) == 0 {
				return
			}
			b := store.Batch{Partition: p.Partition, FirstOffset: p.Records[0].Offset,
				LastOffset: p.Records[len(p.Records)-1].Offset}
			for _, r := range p.Records {
				var o events.Order
				if err := json.Unmarshal(r.Value, &o); err != nil {
					cfg.logf(`{"event":"bad_record","partition":%d,"offset":%d}`, p.Partition, r.Offset)
					continue
				}
				b.Orders = append(b.Orders, o)
			}
			batches = append(batches, b)
			stats.Polled += int64(len(p.Records))
		})
		if len(batches) > 0 {
			res, err := applyWithRetry(ctx, st, cfg, batches, exactlyOnce)
			if err != nil {
				if ctx.Err() != nil {
					return stats, nil
				}
				return stats, err
			}
			stats.Applied += int64(res.Applied)
			stats.Fenced += int64(res.Fenced)
		}
		if exactlyOnce {
			cl.AllowRebalance()
		}
	}
}

func applyWithRetry(ctx context.Context, st *store.Store, cfg Config, b []store.Batch, eo bool) (store.ApplyResult, error) {
	var lastErr error
	for attempt := 0; attempt < 5; attempt++ {
		res, err := st.Apply(ctx, cfg.Mode, cfg.Topic, cfg.ID, b, eo)
		if err == nil {
			return res, nil
		}
		lastErr = err
		select {
		case <-ctx.Done():
			return res, ctx.Err()
		case <-time.After(time.Duration(100*(attempt+1)) * time.Millisecond):
		}
	}
	return store.ApplyResult{}, lastErr
}
