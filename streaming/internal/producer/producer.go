// Package producer replays warehouse orders into Kafka as live events.
package producer

import (
	"context"
	"encoding/json"
	"sync/atomic"
	"time"

	"github.com/twmb/franz-go/pkg/kgo"

	"github.com/serjankaur05/shopify-analytics-engine/streaming/internal/events"
)

type Config struct {
	Brokers []string
	Topic   string
	Passes  int
	Rate    int // events per second; 0 = as fast as possible
}

type Stats struct {
	Produced int64   `json:"produced"`
	Failed   int64   `json:"failed"`
	Seconds  float64 `json:"seconds"`
	PerSec   float64 `json:"events_per_sec"`
}

// Run publishes every order Passes times, keyed by customer_id so one
// customer's orders stay in order on one partition. The franz-go producer is
// idempotent with acks=all, so broker retries cannot write duplicates.
func Run(ctx context.Context, cfg Config, orders []events.Order) (Stats, error) {
	cl, err := kgo.NewClient(
		kgo.SeedBrokers(cfg.Brokers...),
		kgo.DefaultProduceTopic(cfg.Topic),
		kgo.RequiredAcks(kgo.AllISRAcks()),
		kgo.ProducerLinger(5*time.Millisecond),
	)
	if err != nil {
		return Stats{}, err
	}
	defer cl.Close()

	var produced, failed atomic.Int64
	start := time.Now()
	sent := 0
	for pass := 0; pass < cfg.Passes; pass++ {
		for _, o := range orders {
			e := events.ForPass(o, pass)
			v, _ := json.Marshal(e)
			cl.Produce(ctx, &kgo.Record{Key: []byte(e.CustomerID), Value: v}, func(_ *kgo.Record, err error) {
				if err != nil {
					failed.Add(1)
					return
				}
				produced.Add(1)
			})
			sent++
			if cfg.Rate > 0 && sent%100 == 0 {
				// pace to Rate events/second
				want := time.Duration(float64(sent) / float64(cfg.Rate) * float64(time.Second))
				if d := want - time.Since(start); d > 0 {
					time.Sleep(d)
				}
			}
			if ctx.Err() != nil {
				break
			}
		}
	}
	if err := cl.Flush(ctx); err != nil {
		return Stats{}, err
	}
	secs := time.Since(start).Seconds()
	return Stats{Produced: produced.Load(), Failed: failed.Load(), Seconds: secs,
		PerSec: float64(produced.Load()) / secs}, nil
}
