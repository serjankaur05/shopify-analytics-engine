view: fct_orders {
  sql_table_name: MARTS.FCT_ORDERS ;;

  dimension: order_id {
    primary_key: yes
    type: string
    sql: ${TABLE}.order_id ;;
  }

  dimension: customer_id {
    type: string
    sql: ${TABLE}.customer_id ;;
  }

  dimension: country {
    type: string
    map_layer_name: countries
    sql: ${TABLE}.country ;;
  }

  dimension_group: ordered {
    type: time
    timeframes: [raw, date, week, month, quarter, year]
    sql: ${TABLE}.ordered_at ;;
  }

  dimension: line_items {
    type: number
    sql: ${TABLE}.line_items ;;
  }

  dimension: order_value {
    type: number
    value_format_name: gbp
    sql: ${TABLE}.order_value ;;
  }

  measure: order_count {
    type: count
    drill_fields: [order_id, customer_id, ordered_date, order_value]
  }

  measure: total_revenue {
    type: sum
    value_format_name: gbp
    sql: ${order_value} ;;
  }

  measure: average_order_value {
    type: average
    value_format_name: gbp
    sql: ${order_value} ;;
  }

  measure: total_units {
    type: sum
    sql: ${TABLE}.units ;;
  }

  measure: active_customers {
    type: count_distinct
    sql: ${customer_id} ;;
  }
}
