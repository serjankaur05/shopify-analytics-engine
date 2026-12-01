-- Data-quality finding: the source file repeats some invoice lines exactly
-- (same invoice, product, quantity, price and timestamp). They are kept, to match
-- the original app's numbers, but this test reports how many there are.
{{ config(severity = 'warn') }}

select order_id, product_id, quantity, unit_price, ordered_at, count(*) as copies
from {{ ref('stg_sales') }}
group by order_id, product_id, quantity, unit_price, ordered_at, product_name, customer_id, country
having count(*) > 1
