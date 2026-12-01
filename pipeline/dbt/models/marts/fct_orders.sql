-- One row per order (invoice), aggregated from line items.

select
    order_id,
    customer_id,
    min(country)        as country,
    min(ordered_at)     as ordered_at,
    count(*)            as line_items,
    sum(quantity)       as units,
    sum(line_revenue)   as order_value
from {{ ref('stg_sales') }}
group by order_id, customer_id
