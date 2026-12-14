{#- Which monthly band a parsed GCAT vague date counts in (D-086 decision 2: a separate "month not known" band).
    month_known: GCAT gives the month or finer (precision second, minute, hour, centiday, day or month, with or without
    GCAT's '?'); month_not_known: only a quarter, year, decade or coarser, counted in its year's band, never in a month;
    no_date: no date (blank, '*' still current, '?' unknown, unparsed). GCAT 'Vague Date' format:
    https://planet4589.org/space/gcat/web/intro/vague.html. -#}
{% macro helper__classify_month_band(date_col, precision_col) -%}
(case
    when {{ date_col }} is null then 'no_date'
    when rtrim({{ precision_col }}, '?') in ('second', 'minute', 'hour', 'centiday', 'day', 'month') then 'month_known'
    else 'month_not_known'
end)
{%- endmacro %}
