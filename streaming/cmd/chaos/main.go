// Command chaos runs the crash test: it streams the order replay through Kafka
// to a 3-member consumer group, SIGKILLs one consumer mid-stream (no clean
// shutdown, no final commit), adds a new consumer later, and then checks the
// Postgres totals against the exact expected totals.
//
// It runs the same scenario once per mode (exactly-once, autocommit) and
// writes results/streaming_results.json, results/streaming_results.txt and a
// lag time series per mode (results/lag_<mode>.csv).
package main

import (
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"log"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strings"
	"syscall"
	"time"

	"github.com/twmb/franz-go/pkg/kadm"
	"github.com/twmb/franz-go/pkg/kgo"

	"github.com/serjankaur05/shopify-analytics-engine/streaming/internal/events"
	"github.com/serjankaur05/shopify-analytics-engine/streaming/internal/store"
)

type sample struct {
	T         float64 `json:"t"`
	End       int64   `json:"end"`
	Processed int64   `json:"processed"`
	Events    int64   `json:"events"`
}

type result struct {
	Mode               string           `json:"mode"`
	Partitions         int              `json:"partitions"`
	Consumers          int              `json:"consumers"`
	Produced           json.RawMessage  `json:"producer"`
	ExpectedEvents     int64            `json:"expected_events"`
	CountedEvents      int64            `json:"counted_events"`
	DistinctEvents     int64            `json:"distinct_events"`
	Duplicates         int64            `json:"duplicates"`
	Lost               int64            `json:"lost"`
	RevenueDiffPennies int64            `json:"revenue_diff_pennies"`
	CountriesWrong     int              `json:"countries_wrong"`
	Exact              bool             `json:"exact"`
	KilledAtS          float64          `json:"killed_at_s"`
	KilledPartitions   []int32          `json:"killed_partitions"`
	RecoveryS          float64          `json:"recovery_s"`
	MaxLag             int64            `json:"max_lag"`
	EndToEndS          float64          `json:"end_to_end_s"`
	EventsPerSec       float64          `json:"end_to_end_events_per_sec"`
	TimedOut           bool             `json:"timed_out"`
	ConsumerExits      []map[string]any `json:"-"`
}

func main() {
	brokers := flag.String("brokers", "localhost:9092", "seed brokers")
	dsn := flag.String("dsn", os.Getenv("PG_DSN"), "Postgres DSN")
	ordersPath := flag.String("orders", "orders.jsonl", "orders export")
	bin := flag.String("bin", "bin", "directory with the producer and consumer binaries")
	out := flag.String("out", "results", "output directory")
	modes := flag.String("modes", "exactly-once,autocommit", "modes to test")
	partitions := flag.Int("partitions", 12, "topic partitions")
	passes := flag.Int("passes", 10, "dataset replays")
	rate := flag.Int("rate", 15000, "producer events/second")
	killAfter := flag.Duration("kill-after", 8*time.Second, "SIGKILL consumer c2 this long after the producer starts (0 = never)")
	addAfter := flag.Duration("add-after", 16*time.Second, "start consumer c4 this long after the producer starts (0 = never)")
	flag.Parse()
	log.SetFlags(log.Ltime)

	ctx := context.Background()
	orders, err := events.Load(*ordersPath)
	if err != nil {
		log.Fatal(err)
	}
	exp := events.Expect(orders, *passes)
	st, err := store.Open(ctx, *dsn)
	if err != nil {
		log.Fatal(err)
	}
	defer st.Close()
	adminCl, err := kgo.NewClient(kgo.SeedBrokers(strings.Split(*brokers, ",")...))
	if err != nil {
		log.Fatal(err)
	}
	defer adminCl.Close()
	adm := kadm.NewClient(adminCl)
	if err := os.MkdirAll(*out, 0o755); err != nil {
		log.Fatal(err)
	}

	var results []result
	for _, mode := range strings.Split(*modes, ",") {
		log.Printf("=== %s: %d events (%d orders x %d passes), %d partitions", mode, exp.Events, len(orders), *passes, *partitions)
		r, series := runMode(ctx, mode, adm, st, exp, runCfg{
			brokers: *brokers, dsn: *dsn, orders: *ordersPath, bin: *bin, out: *out,
			partitions: *partitions, passes: *passes, rate: *rate, killAfter: *killAfter, addAfter: *addAfter})
		results = append(results, r)
		writeCSV(filepath.Join(*out, "lag_"+mode+".csv"), series)
		b, _ := json.MarshalIndent(r, "", "  ")
		log.Printf("%s", b)
	}
	b, _ := json.MarshalIndent(map[string]any{"expected": exp, "results": results}, "", "  ")
	_ = os.WriteFile(filepath.Join(*out, "streaming_results.json"), b, 0o644)
	_ = os.WriteFile(filepath.Join(*out, "streaming_results.txt"), []byte(markdown(results)), 0o644)
	fmt.Print(markdown(results))
}

type runCfg struct {
	brokers, dsn, orders, bin, out string
	partitions, passes, rate       int
	killAfter, addAfter            time.Duration
}

func startConsumer(c runCfg, mode, topic, id string) *exec.Cmd {
	logf, err := os.Create(filepath.Join(c.out, fmt.Sprintf("consumer_%s_%s.log", mode, id)))
	if err != nil {
		log.Fatal(err)
	}
	cmd := exec.Command(filepath.Join(c.bin, "consumer"), "-brokers", c.brokers, "-topic", topic,
		"-mode", mode, "-id", id, "-dsn", c.dsn)
	cmd.Stdout, cmd.Stderr = logf, logf
	if err := cmd.Start(); err != nil {
		log.Fatal(err)
	}
	return cmd
}

func runMode(ctx context.Context, mode string, adm *kadm.Client, st *store.Store, exp events.Expected, c runCfg) (result, []sample) {
	topic := "orders-" + mode
	r := result{Mode: mode, Partitions: c.partitions, Consumers: 3, ExpectedEvents: exp.Events}
	_, _ = adm.DeleteTopics(ctx, topic)
	time.Sleep(2 * time.Second)
	if _, err := adm.CreateTopics(ctx, int32(c.partitions), 1, nil, topic); err != nil {
		log.Fatalf("create topic: %v", err)
	}
	if err := st.Reset(ctx, mode, topic, c.partitions); err != nil {
		log.Fatalf("reset: %v", err)
	}

	consumers := map[string]*exec.Cmd{}
	for _, id := range []string{"c1", "c2", "c3"} {
		consumers[id] = startConsumer(c, mode, topic, id)
	}
	time.Sleep(6 * time.Second) // let the group form before data arrives

	prodOut := &strings.Builder{}
	prod := exec.Command(filepath.Join(c.bin, "producer"), "-brokers", c.brokers, "-topic", topic,
		"-orders", c.orders, "-passes", fmt.Sprint(c.passes), "-rate", fmt.Sprint(c.rate))
	prod.Stdout, prod.Stderr = prodOut, os.Stderr
	start := time.Now()
	if err := prod.Start(); err != nil {
		log.Fatal(err)
	}
	prodDone := make(chan struct{})
	go func() { _ = prod.Wait(); close(prodDone) }()

	var series []sample
	killed, added := c.killAfter == 0, c.addAfter == 0
	var killTime time.Time
	killedAt := map[int32]int64{} // partition -> next_offset when c2 was killed
	recovered := map[int32]float64{}
	producerFinished := false
	var lastProgress time.Time
	var lastProcessed int64 = -1
	tick := time.NewTicker(250 * time.Millisecond)
	defer tick.Stop()
	for range tick.C {
		el := time.Since(start)
		parts, err := st.Partitions(ctx, mode, topic)
		if err != nil {
			log.Printf("partitions: %v", err)
			continue
		}
		var processed int64
		for _, p := range parts {
			processed += p.NextOffset
		}
		var end int64
		if offs, err := adm.ListEndOffsets(ctx, topic); err == nil {
			offs.Each(func(lo kadm.ListedOffset) { end += lo.Offset })
		}
		tot, _ := st.Totals(ctx, mode, false)
		series = append(series, sample{T: el.Seconds(), End: end, Processed: processed, Events: tot.Events})
		if lag := end - processed; lag > r.MaxLag {
			r.MaxLag = lag
		}

		if !killed && el >= c.killAfter {
			for _, p := range parts {
				if p.Owner == "c2" {
					killedAt[p.Partition] = p.NextOffset
					r.KilledPartitions = append(r.KilledPartitions, p.Partition)
				}
			}
			_ = consumers["c2"].Process.Signal(syscall.SIGKILL)
			_ = consumers["c2"].Wait()
			killTime, killed = time.Now(), true
			r.KilledAtS = el.Seconds()
			log.Printf("SIGKILL c2 at %.1fs (it last committed partitions %v)", el.Seconds(), r.KilledPartitions)
		}
		if killed {
			for _, p := range parts {
				if before, ok := killedAt[p.Partition]; ok {
					if _, done := recovered[p.Partition]; !done && p.Owner != "c2" && p.NextOffset > before {
						recovered[p.Partition] = time.Since(killTime).Seconds()
					}
				}
			}
		}
		if !added && el >= c.addAfter {
			consumers["c4"] = startConsumer(c, mode, topic, "c4")
			added = true
			log.Printf("started c4 at %.1fs", el.Seconds())
		}

		select {
		case <-prodDone:
			producerFinished = true
		default:
		}
		if processed != lastProcessed {
			lastProcessed, lastProgress = processed, time.Now()
		}
		if producerFinished && killed && added && end > 0 && processed >= end {
			r.EndToEndS = el.Seconds()
			break
		}
		if producerFinished && time.Since(lastProgress) > 90*time.Second {
			r.TimedOut, r.EndToEndS = true, el.Seconds()
			log.Printf("no progress for 90s: stopping")
			break
		}
	}

	for id, cmd := range consumers {
		if id == "c2" {
			continue
		}
		_ = cmd.Process.Signal(syscall.SIGTERM)
		done := make(chan struct{})
		go func() { _ = cmd.Wait(); close(done) }()
		select {
		case <-done:
		case <-time.After(20 * time.Second):
			_ = cmd.Process.Kill()
		}
	}
	r.Produced = json.RawMessage(strings.TrimSpace(prodOut.String()))
	if len(r.Produced) == 0 {
		r.Produced = json.RawMessage("null")
	}

	tot, err := st.Totals(ctx, mode, true)
	if err != nil {
		log.Fatalf("totals: %v", err)
	}
	r.CountedEvents, r.DistinctEvents = tot.Events, tot.Distinct
	r.Duplicates = tot.Events - tot.Distinct
	r.Lost = exp.Events - tot.Distinct
	r.RevenueDiffPennies = tot.Pennies - exp.Pennies
	for country, want := range exp.ByCountry {
		if tot.ByCountry[country] != want {
			r.CountriesWrong++
		}
	}
	r.Exact = r.Duplicates == 0 && r.Lost == 0 && r.RevenueDiffPennies == 0 && r.CountriesWrong == 0
	for _, s := range recovered {
		if s > r.RecoveryS {
			r.RecoveryS = s
		}
	}
	if len(recovered) < len(killedAt) {
		r.RecoveryS = -1 // some killed partitions never resumed
	}
	if c.killAfter == 0 {
		r.RecoveryS = 0
	}
	if r.EndToEndS > 0 {
		r.EventsPerSec = float64(exp.Events) / r.EndToEndS
	}
	sort.Slice(r.KilledPartitions, func(i, j int) bool { return r.KilledPartitions[i] < r.KilledPartitions[j] })
	return r, series
}

func writeCSV(path string, s []sample) {
	var b strings.Builder
	b.WriteString("t_s,end_offsets,processed_offsets,lag,counted_events\n")
	for _, x := range s {
		fmt.Fprintf(&b, "%.2f,%d,%d,%d,%d\n", x.T, x.End, x.Processed, x.End-x.Processed, x.Events)
	}
	_ = os.WriteFile(path, []byte(b.String()), 0o644)
}

func markdown(rs []result) string {
	var b strings.Builder
	b.WriteString("| mode | expected | counted | duplicates | lost | revenue diff (pennies) | exact | recovery after SIGKILL | max lag | end-to-end events/s |\n")
	b.WriteString("|---|---:|---:|---:|---:|---:|---|---:|---:|---:|\n")
	for _, r := range rs {
		fmt.Fprintf(&b, "| %s | %d | %d | %d | %d | %d | %v | %.1f s | %d | %.0f |\n",
			r.Mode, r.ExpectedEvents, r.CountedEvents, r.Duplicates, r.Lost, r.RevenueDiffPennies,
			r.Exact, r.RecoveryS, r.MaxLag, r.EventsPerSec)
	}
	return b.String()
}
