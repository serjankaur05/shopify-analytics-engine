view: dim_customers {
  sql_table_name: MARTS.DIM_CUSTOMERS ;;

  dimension: customer_id {
    primary_key: yes
    type: string
    sql: ${TABLE}.customer_id ;;
  }

  dimension: country {
    type: string
    sql: ${TABLE}.country ;;
  }

  dimension_group: first_order {
    type: time
    timeframes: [date, month, year]
    sql: ${TABLE}.first_order_at ;;
  }

  dimension_group: last_order {
    type: time
    timeframes: [date, month, year]
    sql: ${TABLE}.last_order_at ;;
  }

  dimension: orders {
    type: number
    sql: ${TABLE}.orders ;;
  }

  dimension: lifetime_value {
    type: number
    value_format_name: gbp
    sql: ${TABLE}.lifetime_value ;;
  }

  dimension: lifetime_value_tier {
    type: tier
    tiers: [100, 500, 1000, 5000]
    style: integer
    sql: ${lifetime_value} ;;
  }

  measure: customer_count {
    type: count
  }

  measure: average_lifetime_value {
    type: average
    value_format_name: gbp
    sql: ${lifetime_value} ;;
  }
}
