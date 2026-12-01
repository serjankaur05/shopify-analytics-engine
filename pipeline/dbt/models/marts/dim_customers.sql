-- One row per customer, with lifetime order behaviour.

select
    customer_id,
    min(country)                        as country,
    min(ordered_at)                     as first_order_at,
    max(ordered_at)                     as last_order_at,
    count(*)                            as orders,
    sum(order_value)                    as lifetime_value,
    sum(order_value) / count(*)         as avg_order_value
from {{ ref('fct_orders') }}
group by customer_id
