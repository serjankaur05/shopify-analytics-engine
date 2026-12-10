package consumer

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"sync"
	"testing"
	"time"

	"github.com/twmb/franz-go/pkg/kfake"
	"github.com/twmb/franz-go/pkg/kgo"

	"github.com/serjankaur05/shopify-analytics-engine/streaming/internal/events"
	"github.com/serjankaur05/shopify-analytics-engine/streaming/internal/store"
)

// A consumer is stopped part-way through and two others join; the group must
// still reach exactly the expected totals (in-memory Kafka via kfake).
func TestExactlyOnceAcrossConsumerChanges(t *testing.T) {
	dsn := os.Getenv("PG_DSN")
	if dsn == "" {
		t.Skip("PG_DSN not set")
	}
	ctx := context.Background()
	const topic, parts, n = "orders-test", 6, 3000
	cluster, err := kfake.NewCluster(kfake.NumBrokers(1), kfake.SeedTopics(parts, topic))
	if err != nil {
		t.Fatal(err)
	}
	defer cluster.Close()
	brokers := cluster.ListenAddrs()

	st, err := store.Open(ctx, dsn)
	if err != nil {
		t.Fatal(err)
	}
	defer st.Close()
	if err := st.Reset(ctx, "exactly-once", topic, parts); err != nil {
		t.Fatal(err)
	}

	prod, err := kgo.NewClient(kgo.SeedBrokers(brokers...), kgo.DefaultProduceTopic(topic))
	if err != nil {
		t.Fatal(err)
	}
	var want int64
	for i := 0; i < n; i++ {
		o := events.Order{EventID: fmt.Sprintf("e%d", i), OrderID: fmt.Sprint(i),
			CustomerID: fmt.Sprint(i % 97), Country: []string{"UK", "France", "EIRE"}[i%3], Pennies: int64(100 + i)}
		want += o.Pennies
		v, _ := json.Marshal(o)
		if err := prod.ProduceSync(ctx, &kgo.Record{Key: []byte(o.CustomerID), Value: v}).FirstErr(); err != nil {
			t.Fatal(err)
		}
	}
	prod.Close()

	cfg := func(id string) Config {
		return Config{Brokers: brokers, Topic: topic, Group: "g-test", ID: id, Mode: "exactly-once",
			SessionTimeout: 6 * time.Second, Logf: func(string, ...any) {}}
	}
	// First consumer runs briefly, then stops.
	c1ctx, stop1 := context.WithTimeout(ctx, 1500*time.Millisecond)
	_, _ = Run(c1ctx, cfg("c1"), st)
	stop1()

	ctx2, stop := context.WithCancel(ctx)
	var wg sync.WaitGroup
	for _, id := range []string{"c2", "c3"} {
		wg.Add(1)
		go func(id string) { defer wg.Done(); _, _ = Run(ctx2, cfg(id), st) }(id)
	}
	deadline := time.Now().Add(60 * time.Second)
	for time.Now().Before(deadline) {
		tot, _ := st.Totals(ctx, "exactly-once", false)
		if tot.Events >= n {
			break
		}
		time.Sleep(200 * time.Millisecond)
	}
	stop()
	wg.Wait()
	tot, err := st.Totals(ctx, "exactly-once", true)
	if err != nil {
		t.Fatal(err)
	}
	if tot.Events != n || tot.Distinct != n || tot.Pennies != want {
		t.Fatalf("want %d events / %d pennies exactly once, got %+v", n, want, tot)
	}
}
