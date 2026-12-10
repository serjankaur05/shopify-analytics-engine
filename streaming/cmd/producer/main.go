// Command producer replays warehouse orders into a Kafka topic.
package main

import (
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"log"
	"strings"

	"github.com/serjankaur05/shopify-analytics-engine/streaming/internal/events"
	"github.com/serjankaur05/shopify-analytics-engine/streaming/internal/producer"
)

func main() {
	brokers := flag.String("brokers", "localhost:9092", "comma-separated seed brokers")
	topic := flag.String("topic", "orders", "topic to write")
	in := flag.String("orders", "orders.jsonl", "orders exported from the warehouse")
	passes := flag.Int("passes", 10, "times to replay the dataset")
	rate := flag.Int("rate", 0, "events per second (0 = unthrottled)")
	flag.Parse()
	orders, err := events.Load(*in)
	if err != nil {
		log.Fatal(err)
	}
	st, err := producer.Run(context.Background(), producer.Config{
		Brokers: strings.Split(*brokers, ","), Topic: *topic, Passes: *passes, Rate: *rate}, orders)
	if err != nil {
		log.Fatal(err)
	}
	b, _ := json.Marshal(st)
	fmt.Println(string(b))
}
