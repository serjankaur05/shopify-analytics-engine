-- Cleaned invoice lines: one row per valid line item.
-- Same rules as clean_data() in app.py, now running inside the warehouse:
--   * drop rows with no customer (guest checkouts can't be segmented)
--   * drop cancellations and returns (quantity <= 0)
--   * drop zero or negative prices (adjustments, samples, bad debt)
--
-- Two sources feed it:
--   * batch_load: the historical file, loaded by pipeline/load_raw.py
--   * fivetran:   new orders synced by Fivetran from a Google Sheet
--                 (only when the var use_fivetran_feed is true; history then stops at feed_start)

{% set use_feed = var('use_fivetran_feed', false) | as_bool %}

with history as (

    select
        cast(invoice as {{ dbt.type_string() }})           as invoice,
        cast(stock_code as {{ dbt.type_string() }})        as stock_code,
        description,
        quantity,
        invoice_date,
        price,
        {{ clean_customer_id('customer_id') }}             as customer_id,
        country,
        'batch_load'                                       as source_system
    from {{ source('raw', 'sales') }}
    {% if use_feed %}
    where invoice_date < cast('{{ var("feed_start") }}' as {{ dbt.type_timestamp() }})
    {% endif %}

),

{% if use_feed %}
feed as (

    -- Fivetran infers column types from the sheet, so cast everything explicitly.
    select
        cast(invoice as {{ dbt.type_string() }})           as invoice,
        cast(stock_code as {{ dbt.type_string() }})        as stock_code,
        cast(description as {{ dbt.type_string() }})       as description,
        cast(quantity as {{ dbt.type_int() }})             as quantity,
        cast(invoice_date as {{ dbt.type_timestamp() }})   as invoice_date,
        cast(price as {{ dbt.type_numeric() }})            as price,
        {{ clean_customer_id('customer_id') }}             as customer_id,
        cast(country as {{ dbt.type_string() }})           as country,
        'fivetran'                                         as source_system
    from {{ source('fivetran_sheets', 'new_orders') }}

),
{% endif %}

combined as (

    select * from history
    {% if use_feed %}
    union all
    select * from feed
    {% endif %}

),

cleaned as (

    select
        invoice                                         as order_id,
        stock_code                                      as product_id,
        trim(description)                               as product_name,
        customer_id,
        country,
        invoice_date                                    as ordered_at,
        quantity,
        price                                           as unit_price,
        quantity * price                                as line_revenue,
        source_system
    from combined
    where customer_id is not null
      and quantity > 0
      and price > 0

)

select * from cleaned
