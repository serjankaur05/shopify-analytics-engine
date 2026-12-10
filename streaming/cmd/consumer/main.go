// Command consumer runs one member of the revenue consumer group.
package main

import (
	"context"
	"encoding/json"
	"flag"
	"log"
	"os"
	"os/signal"
	"strings"
	"syscall"
	"time"

	"github.com/serjankaur05/shopify-analytics-engine/streaming/internal/consumer"
	"github.com/serjankaur05/shopify-analytics-engine/streaming/internal/store"
)

func main() {
	brokers := flag.String("brokers", "localhost:9092", "comma-separated seed brokers")
	topic := flag.String("topic", "orders", "topic to consume")
	mode := flag.String("mode", "exactly-once", "exactly-once | autocommit")
	id := flag.String("id", "c1", "consumer id")
	dsn := flag.String("dsn", os.Getenv("PG_DSN"), "Postgres DSN")
	session := flag.Duration("session-timeout", 6*time.Second, "group session timeout")
	flag.Parse()
	log.SetFlags(0)

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	st, err := store.Open(ctx, *dsn)
	if err != nil {
		log.Fatal(err)
	}
	defer st.Close()
	stats, err := consumer.Run(ctx, consumer.Config{
		Brokers: strings.Split(*brokers, ","), Topic: *topic, Group: "revenue-" + *mode,
		ID: *id, Mode: *mode, SessionTimeout: *session,
	}, st)
	b, _ := json.Marshal(map[string]any{"event": "exit", "consumer": *id, "stats": stats})
	log.Println(string(b))
	if err != nil {
		log.Fatal(err)
	}
}
