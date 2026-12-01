-- Cancelled invoices start with "C" in this dataset. None may reach the marts.
select order_id from {{ ref('fct_orders') }} where order_id like 'C%'
