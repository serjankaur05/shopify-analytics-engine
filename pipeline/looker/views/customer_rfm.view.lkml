view: customer_rfm {
  sql_table_name: MARTS.CUSTOMER_RFM ;;

  dimension: customer_id {
    primary_key: yes
    type: string
    sql: ${TABLE}.customer_id ;;
  }

  dimension: segment {
    type: string
    sql: ${TABLE}.segment ;;
  }

  dimension: recency_days {
    type: number
    sql: ${TABLE}.recency_days ;;
  }

  dimension: r_score {
    type: number
    sql: ${TABLE}.r_score ;;
  }

  dimension: f_score {
    type: number
    sql: ${TABLE}.f_score ;;
  }

  dimension: m_score {
    type: number
    sql: ${TABLE}.m_score ;;
  }

  dimension: rfm_score {
    type: number
    sql: ${TABLE}.rfm_score ;;
  }

  measure: customers {
    type: count
    drill_fields: [customer_id, segment, rfm_score]
  }

  measure: segment_revenue {
    type: sum
    value_format_name: gbp
    sql: ${TABLE}.monetary ;;
  }
}
