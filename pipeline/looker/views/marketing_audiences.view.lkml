view: marketing_audiences {
  sql_table_name: MARTS.MARKETING_AUDIENCES ;;

  dimension: customer_id {
    primary_key: yes
    type: string
    sql: ${TABLE}.customer_id ;;
  }

  dimension: audience {
    type: string
    sql: ${TABLE}.audience ;;
  }

  dimension: rfm_segment {
    type: string
    sql: ${TABLE}.rfm_segment ;;
  }

  dimension: country {
    type: string
    sql: ${TABLE}.country ;;
  }

  dimension: lifetime_value {
    type: number
    value_format_name: gbp
    sql: ${TABLE}.lifetime_value ;;
  }

  measure: customers {
    type: count
  }

  measure: audience_value {
    type: sum
    value_format_name: gbp
    sql: ${lifetime_value} ;;
  }
}
