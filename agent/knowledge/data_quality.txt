# Data quality notes

- Duplicate line items: 26,124 extra copies of 24,712 line items appear more than once with identical values. A dbt test flags them as a warning rather than an error, because identical rows can also be genuine repeat purchases on one invoice. They are kept in revenue, so treat them as potential duplicates, not confirmed errors.
- Cancellations: invoices starting with C are cancellations or returns. They are removed in staging and are not in any mart table.
- Guest checkouts: line items with no customer ID are removed, so customer counts and revenue cover identified customers only.
- Freshness: new orders from December 2011 can also arrive through a Fivetran feed. A freshness check stops the pipeline if that feed is stale.
- Tests: 38 dbt data tests check uniqueness, not-null keys, relationships between tables, accepted segment and audience values, positive order values, and that revenue reconciles to the raw source.
