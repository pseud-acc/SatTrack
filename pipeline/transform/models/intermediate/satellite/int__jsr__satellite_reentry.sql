-- One row per GCAT object that has come down to Earth: re-entered, deorbited, landed, or did so attached to or inside
-- another object (roadmap 7.5b, D-064).
-- The object's fate is read from GCAT's Current Catalog, whose status and descent date describe the object's most
-- recent phase. The main catalogue file lists one phase per object, and for several hundred catalogued objects that
-- is an earlier one (a Dragon capsule is "docked" there and "Landed on Earth" in the Current Catalog).
-- The Current Catalog gives the status as text, so the status code is derived from GCAT's wording by the fixed rule
-- below, and checked against GCAT's own code wherever the main catalogue lists the same phase
-- (assert__int__jsr__satellite_reentry__status_matches_gcat_code). Wording the rule does not know is left out and
-- reported (assert__int__jsr__satellite_reentry__earth_descent_wording_known).
-- Left out: objects that came down on another world; and objects that came down attached to a carrier with a deep
-- space catalogue number ("/D01180" in the status), because the Current Catalog does not say on which world.
with cte_int__jsr__satellite_current as (
    select
        jcat
        , satcat_ref
        , cospar_id
        , sat_type
        , gcat_name
        , gcat_launch_date
        , gcat_launch_date_precision
        , current_owner_code
        , current_owner_state_code
        , first_separation_date
        , first_separation_date_precision
        , current_status
        , descent_date
        , descent_date_start
        , descent_date_end
        , descent_date_precision
        , _source_updated_at
    from {{ ref('int__jsr__satellite_current') }}
)

, cte_int__jsr__satellite_catalogue as (
    select
        jcat
        , phase_end_date
        , phase_end_date_precision
        , phase_destination
    from {{ ref('int__jsr__satellite_catalogue') }}
)

, cte_status_from_wording as ( -- GCAT's Current Catalog wording -> GCAT's phase status code (phases.html)
    select
        jcat
        , satcat_ref
        , cospar_id
        , sat_type
        , gcat_name
        , gcat_launch_date
        , gcat_launch_date_precision
        , current_owner_code
        , current_owner_state_code
        , first_separation_date
        , first_separation_date_precision
        , current_status
        , descent_date
        , descent_date_start
        , descent_date_end
        , descent_date_precision
        , _source_updated_at
        , case
            when current_status = 'Reentered Earth atmosphere' then 'R'
            when current_status = 'Deorbited into Earth atmosphere' then 'D'
            when current_status in ('Landed on Earth', 'Landed on Earth?') then 'L'
            when current_status = 'Crashed on Earth' then 'LF'
            when current_status = 'Targeted suborbital reentry' then 'S'
            when regexp_matches(current_status, '/D\d{5}') then null   -- carrier has a deep space number: world unknown
            when current_status like 'Reentered attached to %' then 'AR'
            when current_status like 'Reentered inside %' then 'AR IN'
            when current_status like 'Landed attached to %' then 'AL'
            when current_status like 'Landed inside %' then 'AL IN'
            when current_status like 'Possibly landed inside %' then 'AL IN'
        end as reentry_status_code
    from cte_int__jsr__satellite_current
    where descent_date_precision is not null   -- GCAT curcols.html: DDate blank = still in orbit
)

, cte_descent_location as ( -- GCAT Dest, only when the main catalogue lists the same (last) phase
    select
        s.jcat
        , c.phase_destination as descent_location
    from cte_status_from_wording as s
    inner join cte_int__jsr__satellite_catalogue as c
        on s.jcat = c.jcat
        and s.descent_date = c.phase_end_date
        and s.descent_date_precision = c.phase_end_date_precision
    where c.phase_destination is not null
)

, cte_final as (
    select
        s.jcat
        -- GCAT cols.html: S-catalog sequence numbers are "in one-to-one correspondence with the US SATCAT catalog
        -- numbers"; objects of other catalogs carry a carrier's number or a reason code in Satcat, never their own
        , case
            when s.jcat like 'S%' and regexp_full_match(s.satcat_ref, '\d+') then cast(s.satcat_ref as integer)
        end as satcat_id
        , s.satcat_ref
        -- GCAT cols.html: JCAT prefix S = "stdcat (Standard catalog)", the objects of the US SATCAT (plus GCAT's
        -- temporary S1xxxxx numbers for objects not yet given one); every other prefix is another GCAT catalog
        , cast(s.jcat like 'S%' as integer) as flag_standard_catalogue
        , s.cospar_id
        , s.gcat_name
        , s.sat_type
        , case when left(s.sat_type, 1) in ('P', 'R', 'C', 'D') then left(s.sat_type, 1) end as sat_type_class
        , s.gcat_launch_date
        , s.gcat_launch_date_precision
        , s.first_separation_date
        , s.first_separation_date_precision
        , s.reentry_status_code
        , s.current_status
        , cast(
            s.current_status like '%?' or s.current_status like 'Possibly %' as integer
        ) as flag_reentry_status_uncertain
        , s.descent_date
        , s.descent_date_start
        , s.descent_date_end
        , s.descent_date_precision
        , case
            when s.descent_date >= s.gcat_launch_date then date_diff('day', s.gcat_launch_date, s.descent_date)
        end as days_from_launch_to_descent
        , case
            when s.descent_date >= s.first_separation_date
                then date_diff('day', s.first_separation_date, s.descent_date)
        end as days_from_separation_to_descent
        , l.descent_location
        -- GCAT phases.html: a location is free text ("W Atlantic") or "longitude/latitude coordinates (e.g. 74W 22S)"
        -- GCAT also writes longitudes past 180 ("191E 53S", "184W 28S"); they are brought into -180..180
        -- About 130 objects, Skylab and Mir among them, have the latitude first ("31S 124E", "26.22S 175.88W"; D-138)
        , case
            when regexp_full_match(l.descent_location, '\d+(\.\d+)?[EW] \d+(\.\d+)?[NS]\??')
                then (
                    cast(regexp_extract(l.descent_location, '^(\d+(\.\d+)?)[EW]', 1) as double)
                    * (case when regexp_matches(l.descent_location, '^[\d.]+W') then -1 else 1 end)
                    + 540
                ) % 360 - 180
            when regexp_full_match(l.descent_location, '\d+(\.\d+)?[NS] \d+(\.\d+)?[EW]\??')
                then (
                    cast(regexp_extract(l.descent_location, ' (\d+(\.\d+)?)[EW]', 1) as double)
                    * (case when regexp_matches(l.descent_location, 'W\??$') then -1 else 1 end)
                    + 540
                ) % 360 - 180
        end as descent_longitude
        , case
            when regexp_full_match(l.descent_location, '\d+(\.\d+)?[EW] \d+(\.\d+)?[NS]\??')
                then cast(regexp_extract(l.descent_location, ' (\d+(\.\d+)?)[NS]', 1) as double)
                    * (case when regexp_matches(l.descent_location, 'S\??$') then -1 else 1 end)
            when regexp_full_match(l.descent_location, '\d+(\.\d+)?[NS] \d+(\.\d+)?[EW]\??')
                then cast(regexp_extract(l.descent_location, '^(\d+(\.\d+)?)[NS]', 1) as double)
                    * (case when regexp_matches(l.descent_location, '^[\d.]+S') then -1 else 1 end)
        end as descent_latitude
        , case
            when l.descent_location is not null then cast(l.descent_location like '%?' as integer)
        end as flag_descent_location_uncertain
        , s.current_owner_code
        , s.current_owner_state_code
        , s._source_updated_at as gcat_updated_at
        , {{ helper__audit_fields() }}
    from cte_status_from_wording as s
    left join cte_descent_location as l
        on s.jcat = l.jcat
    where s.reentry_status_code is not null
)

select * from cte_final
