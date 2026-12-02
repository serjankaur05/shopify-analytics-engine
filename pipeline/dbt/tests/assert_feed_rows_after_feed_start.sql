-- Contract between the two sources: the Fivetran feed only carries orders from
-- feed_start onward, and the batch history only before it, so no order is counted twice.
{{ config(enabled = var('use_fivetran_feed', false) | as_bool) }}

select order_id, ordered_at, source_system
from {{ ref('stg_sales') }}
where (source_system = 'fivetran'   and ordered_at <  cast('{{ var("feed_start") }}' as {{ dbt.type_timestamp() }}))
   or (source_system = 'batch_load' and ordered_at >= cast('{{ var("feed_start") }}' as {{ dbt.type_timestamp() }}))
