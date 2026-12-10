package store

import (
	"context"
	"os"
	"testing"

	"github.com/serjankaur05/shopify-analytics-engine/streaming/internal/events"
)

func openTest(t *testing.T) *Store {
	dsn := os.Getenv("PG_DSN")
	if dsn == "" {
		t.Skip("PG_DSN not set")
	}
	st, err := Open(context.Background(), dsn)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(st.Close)
	return st
}

func batch(p int32, first int64, n int) Batch {
	b := Batch{Partition: p, FirstOffset: first, LastOffset: first + int64(n) - 1}
	for i := 0; i < n; i++ {
		b.Orders = append(b.Orders, events.Order{EventID: "e" + string(rune('a'+p)) + string(rune('0'+int(first)+i)),
			Country: "UK", Pennies: 100})
	}
	return b
}

func TestExactlyOnceFencesStaleBatches(t *testing.T) {
	ctx := context.Background()
	st := openTest(t)
	if err := st.Reset(ctx, "test-eo", "t", 2); err != nil {
		t.Fatal(err)
	}
	r, err := st.Apply(ctx, "test-eo", "t", "a", []Batch{batch(0, 0, 3), batch(1, 0, 2)}, true)
	if err != nil || r.Applied != 5 || r.Fenced != 0 {
		t.Fatalf("first apply: %+v %v", r, err)
	}
	// A zombie re-sends partition 0 from offset 0: it must be fenced, not double-counted.
	r, err = st.Apply(ctx, "test-eo", "t", "zombie", []Batch{batch(0, 0, 3)}, true)
	if err != nil || r.Applied != 0 || r.Fenced != 3 {
		t.Fatalf("zombie apply: %+v %v", r, err)
	}
	// The real next batch applies.
	r, err = st.Apply(ctx, "test-eo", "t", "b", []Batch{batch(0, 3, 2)}, true)
	if err != nil || r.Applied != 2 {
		t.Fatalf("next apply: %+v %v", r, err)
	}
	tot, err := st.Totals(ctx, "test-eo", true)
	if err != nil {
		t.Fatal(err)
	}
	if tot.Events != 7 || tot.Pennies != 700 || tot.Distinct != 7 {
		t.Fatalf("totals %+v", tot)
	}
	offs, _ := st.Offsets(ctx, "test-eo", "t")
	if offs[0] != 5 || offs[1] != 2 {
		t.Fatalf("offsets %v", offs)
	}
}

func TestAutocommitCountsRedeliveries(t *testing.T) {
	ctx := context.Background()
	st := openTest(t)
	if err := st.Reset(ctx, "test-ac", "t", 1); err != nil {
		t.Fatal(err)
	}
	_, _ = st.Apply(ctx, "test-ac", "t", "a", []Batch{batch(0, 0, 3)}, false)
	_, _ = st.Apply(ctx, "test-ac", "t", "b", []Batch{batch(0, 0, 3)}, false) // re-delivery after a crash
	tot, _ := st.Totals(ctx, "test-ac", true)
	if tot.Events != 6 || tot.Distinct != 3 {
		t.Fatalf("want 6 counted / 3 distinct, got %+v", tot)
	}
}
