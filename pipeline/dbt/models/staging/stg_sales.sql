-- Cleaned invoice lines: one row per valid line item.
-- Same rules as clean_data() in app.py, now running inside the warehouse:
--   * drop rows with no customer (guest checkouts can't be segmented)
--   * drop cancellations and returns (quantity <= 0)
--   * drop zero or negative prices (adjustments, samples, bad debt)

with source as (

    select * from {{ source('raw', 'sales') }}

),

cleaned as (

    select
        invoice                                         as order_id,
        stock_code                                      as product_id,
        trim(description)                               as product_name,
        cast(cast(customer_id as integer) as varchar)   as customer_id,
        country,
        invoice_date                                    as ordered_at,
        quantity,
        price                                           as unit_price,
        quantity * price                                as line_revenue
    from source
    where customer_id is not null
      and quantity > 0
      and price > 0

)

select * from cleaned
