-- Every customer in dim_customers must get an RFM segment, and vice versa.
select
    (select count(*) from {{ ref('dim_customers') }}) as customers,
    (select count(*) from {{ ref('customer_rfm') }})  as scored
where (select count(*) from {{ ref('dim_customers') }})
   <> (select count(*) from {{ ref('customer_rfm') }})
