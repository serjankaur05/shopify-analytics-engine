# Customer segments and marketing audiences

## RFM scores
Every customer gets three scores from 1 to 5 (higher is better), by quintile:
- Recency (r_score): days since the customer's last order, measured from a snapshot date one day after the latest order in the data. Fewer days scores higher.
- Frequency (f_score): number of orders.
- Monetary (m_score): lifetime value in GBP.
The RFM score is r_score + f_score + m_score, from 3 to 15. They live in `marts.customer_rfm`, with `recency_days`, `frequency` and `monetary`.

## Segments
Segments come from the RFM score:
- Champions: RFM score 13 to 15.
- Loyal Customers: 10 to 12.
- At Risk: 7 to 9.
- Need Attention: 5 to 6.
- Lost: 3 to 4.

## Marketing audiences
`marts.marketing_audiences` maps each segment to an audience a marketer can act on. Hightouch syncs this table to marketing tools.
- vip = Champions. Action: thank them, reward them, ask for reviews.
- nurture = Loyal Customers. Action: cross-sell and loyalty perks.
- win_back = At Risk and Need Attention. Action: a discount to bring them back.
- reactivate = Lost. Action: a low-cost reminder campaign.

## Churn
A customer who has not ordered for more than 365 days (recency_days > 365) is treated as churned.
