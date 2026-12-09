# Tables the analytics agent can query

All tables are in the `marts` schema. Raw and staging tables are not available to the agent.

## marts.fct_orders
One row per order (invoice). Columns: order_id (text), customer_id (text), country (text), ordered_at (timestamp), line_items (integer), units (integer), order_value (GBP).

## marts.dim_customers
One row per customer. Columns: customer_id, country, first_order_at, last_order_at, orders (number of orders), lifetime_value (GBP), avg_order_value (GBP).

## marts.customer_rfm
One row per customer with RFM scoring. Columns: customer_id, recency_days, frequency, monetary (GBP), r_score, f_score, m_score, rfm_score, segment.

## marts.marketing_audiences
One row per customer with a marketing audience. Columns: customer_id, country, rfm_segment, audience (vip, nurture, win_back, reactivate), recency_days, orders, lifetime_value, avg_order_value, last_order_at.

## marts.monthly_revenue
One row per calendar month. Columns: month (timestamp, first day of the month), orders, active_customers, revenue (GBP).
