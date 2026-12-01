-- Revenue and order volume per calendar month, for the trend chart.

select
    {{ dbt.date_trunc('month', 'ordered_at') }}    as month,
    count(*)                                        as orders,
    count(distinct customer_id)                     as active_customers,
    sum(order_value)                                as revenue
from {{ ref('fct_orders') }}
group by 1
