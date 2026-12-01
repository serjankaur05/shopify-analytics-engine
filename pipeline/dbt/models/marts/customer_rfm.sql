-- RFM segmentation for marketing: Recency, Frequency, Monetary scores (1-5, higher is better).
-- Quintiles use ntile(), so customers tied at a quintile edge can land in either
-- neighbouring score; segment sizes can differ slightly from pandas.qcut in app.py.

with snapshot as (

    select {{ dbt.dateadd('day', var('rfm_snapshot_offset_days'), 'max(last_order_at)') }} as snapshot_at
    from {{ ref('dim_customers') }}

),

base as (

    select
        c.customer_id,
        {{ dbt.datediff('c.last_order_at', 's.snapshot_at', 'day') }} as recency_days,
        c.orders            as frequency,
        c.lifetime_value    as monetary
    from {{ ref('dim_customers') }} c
    cross join snapshot s

),

scored as (

    select
        *,
        ntile(5) over (order by recency_days desc, customer_id)  as r_score,
        ntile(5) over (order by frequency, customer_id)          as f_score,
        ntile(5) over (order by monetary, customer_id)           as m_score
    from base

)

select
    *,
    r_score + f_score + m_score as rfm_score,
    case
        when r_score + f_score + m_score >= 13 then 'Champions'
        when r_score + f_score + m_score >= 10 then 'Loyal Customers'
        when r_score + f_score + m_score >= 7  then 'At Risk'
        when r_score + f_score + m_score >= 5  then 'Need Attention'
        else 'Lost'
    end as segment
from scored
