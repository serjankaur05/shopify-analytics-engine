-- Revenue must survive every transformation: order-level and customer-level totals
-- must equal the line-item total (to the penny). Returns a row only on mismatch.

with lines as (select sum(line_revenue) as revenue from {{ ref('stg_sales') }}),
     orders as (select sum(order_value) as revenue from {{ ref('fct_orders') }}),
     customers as (select sum(lifetime_value) as revenue from {{ ref('dim_customers') }})

select l.revenue as line_revenue, o.revenue as order_revenue, c.revenue as customer_revenue
from lines l cross join orders o cross join customers c
where abs(l.revenue - o.revenue) > 0.01
   or abs(l.revenue - c.revenue) > 0.01
