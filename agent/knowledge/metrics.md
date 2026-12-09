# Business metrics

## Dataset
The data is the Online Retail II dataset: a UK-based online gift retailer selling mostly to wholesale customers. It covers orders from 1 December 2009 to 9 December 2011. All money is in pounds sterling (GBP, £).

## Order
An order is one invoice. `marts.fct_orders` has one row per order. An order belongs to exactly one customer.

## Revenue
Revenue is the sum of quantity × unit price over cleaned line items. It is `order_value` in `marts.fct_orders`, summed. Revenue excludes:
- cancellations and returns (rows with quantity of zero or less, invoices starting with C),
- adjustments, samples and bad debt (unit price of zero or less),
- guest checkouts with no customer ID, because they cannot be tied to a customer.
Total revenue across the dataset reconciles to the raw source within £0.01 (checked by a dbt test).

## Average order value (AOV)
Average order value is revenue divided by the number of orders. Per customer it is `avg_order_value` in `marts.dim_customers`.

## Lifetime value
A customer's lifetime value is the sum of all their order values over the whole dataset (`lifetime_value` in `marts.dim_customers`).

## Monthly revenue
`marts.monthly_revenue` has one row per calendar month with orders, active customers (distinct customers who ordered that month) and revenue. The month column is the first day of the month. December 2011 is a partial month (data ends on 9 December 2011).

## Repeat customer
A repeat customer has placed more than one order (`orders > 1` in `marts.dim_customers`).
