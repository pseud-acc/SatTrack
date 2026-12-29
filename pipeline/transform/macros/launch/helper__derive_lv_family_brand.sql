{#- launch_vehicle_brand, family step (D-116): a name brand that starts with the vehicle's own GCAT LV_Family value takes
    the family value, so GCAT's variants of one base stage count as one rocket: Thor Delta, Thor Agena and
    Thorad SLV-2G Agena -> Thor; Atlas Centaur -> Atlas; Mu-3S-II -> Mu; R-36O 8K69 -> R-36. The match is a plain,
    case-sensitive prefix: the family name must be the brand's opening characters. Any other brand is kept, so Delta
    (family Thor), Soyuz (R-7), Chang Zheng (DF5) and Falcon (Falcon9) stay. No family (NULL) keeps the brand. -#}
{% macro helper__derive_lv_family_brand(brand_col, family_col) -%}
case
    when {{ family_col }} is not null and starts_with({{ brand_col }}, {{ family_col }}) then {{ family_col }}
    else {{ brand_col }}
end
{%- endmacro %}
