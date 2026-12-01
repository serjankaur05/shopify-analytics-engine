{#- Customer IDs arrive as 13085.0 (batch file, float), 13085 (Fivetran number)
    or '13085' / '' (Fivetran text). Normalise all of them to the text '13085',
    and empty values to null. -#}
{% macro clean_customer_id(column) -%}
    cast(cast(cast(nullif(trim(cast({{ column }} as {{ dbt.type_string() }})), '') as {{ dbt.type_numeric() }}) as {{ dbt.type_int() }}) as {{ dbt.type_string() }})
{%- endmacro %}
