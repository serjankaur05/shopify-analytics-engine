-- Customer audiences for marketing tools, synced out of the warehouse by Hightouch (reverse ETL).
-- One row per customer with an audience label a marketer can act on:
--   vip          Champions: thank, reward, ask for reviews
--   nurture      Loyal Customers: cross-sell, loyalty perks
--   win_back     At Risk / Need Attention: discount to bring them back
--   reactivate   Lost: low-cost reminder campaign
-- Hightouch selects rows by audience, so each destination list stays one SQL filter away.

select
    r.customer_id,
    c.country,
    r.segment                                    as rfm_segment,
    case
        when r.segment = 'Champions'                         then 'vip'
        when r.segment = 'Loyal Customers'                   then 'nurture'
        when r.segment in ('At Risk', 'Need Attention')      then 'win_back'
        else 'reactivate'
    end                                          as audience,
    r.recency_days,
    r.frequency                                  as orders,
    round(r.monetary, 2)                         as lifetime_value,
    round(c.avg_order_value, 2)                  as avg_order_value,
    c.last_order_at
from {{ ref('customer_rfm') }} r
join {{ ref('dim_customers') }} c using (customer_id)
