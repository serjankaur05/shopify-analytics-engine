// Package events defines the order event that flows through Kafka.
package events

import (
	"bufio"
	"encoding/json"
	"fmt"
	"math"
	"os"
)

// Order is one invoice from the Shopify warehouse (marts.fct_orders), replayed
// as a live event. Money is carried in integer pennies so totals are exact.
type Order struct {
	EventID    string `json:"event_id"` // unique per replay pass: "p<pass>:<order_id>"
	OrderID    string `json:"order_id"`
	CustomerID string `json:"customer_id"`
	Country    string `json:"country"`
	OrderedAt  string `json:"ordered_at"`
	Pennies    int64  `json:"pennies"`
	Pass       int    `json:"pass"`
}

// sourceRow is one line of orders.jsonl written by export_orders.py.
type sourceRow struct {
	OrderID    string  `json:"order_id"`
	CustomerID string  `json:"customer_id"`
	Country    string  `json:"country"`
	OrderedAt  string  `json:"ordered_at"`
	OrderValue float64 `json:"order_value"`
}

// Load reads orders.jsonl into events for pass 0.
func Load(path string) ([]Order, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	var out []Order
	sc := bufio.NewScanner(f)
	sc.Buffer(make([]byte, 1<<20), 1<<20)
	for sc.Scan() {
		var r sourceRow
		if err := json.Unmarshal(sc.Bytes(), &r); err != nil {
			return nil, fmt.Errorf("line %d: %w", len(out)+1, err)
		}
		out = append(out, Order{
			OrderID: r.OrderID, CustomerID: r.CustomerID, Country: r.Country,
			OrderedAt: r.OrderedAt, Pennies: int64(math.Round(r.OrderValue * 100)),
		})
	}
	return out, sc.Err()
}

// ForPass stamps an order with its replay pass and a unique event ID.
func ForPass(o Order, pass int) Order {
	o.Pass = pass
	o.EventID = fmt.Sprintf("p%d:%s", pass, o.OrderID)
	return o
}

// Expected is the exact result a correct consumer must reach after N passes.
type Expected struct {
	Events    int64            `json:"events"`
	Pennies   int64            `json:"pennies"`
	ByCountry map[string]int64 `json:"by_country_pennies"`
}

func Expect(orders []Order, passes int) Expected {
	e := Expected{ByCountry: map[string]int64{}}
	for _, o := range orders {
		e.Events += int64(passes)
		e.Pennies += o.Pennies * int64(passes)
		e.ByCountry[o.Country] += o.Pennies * int64(passes)
	}
	return e
}
