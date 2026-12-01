# LookML model for the Shopify analytics marts in Snowflake.
# "snowflake_shopify" is the database connection you create in Looker (Admin > Connections),
# signed in with the read-only REPORTER role from pipeline/snowflake/access_control.sql.
connection: "snowflake_shopify"

include: "/views/*.view.lkml"

datagroup: nightly_elt {
  # Cache query results until the nightly Airflow run changes the marts.
  sql_trigger: SELECT MAX(ordered_at) FROM MARTS.FCT_ORDERS ;;
  max_cache_age: "24 hours"
}
persist_with: nightly_elt

explore: orders {
  from: fct_orders
  label: "Orders"
  description: "One row per order, with the customer and their RFM segment."

  join: customers {
    from: dim_customers
    type: left_outer
    relationship: many_to_one
    sql_on: ${orders.customer_id} = ${customers.customer_id} ;;
  }

  join: rfm {
    from: customer_rfm
    type: left_outer
    relationship: many_to_one
    sql_on: ${orders.customer_id} = ${rfm.customer_id} ;;
  }
}

explore: marketing_audiences {
  label: "Marketing Audiences"
  description: "Customers by audience (vip, nurture, win_back, reactivate), the same table Hightouch syncs."
}
