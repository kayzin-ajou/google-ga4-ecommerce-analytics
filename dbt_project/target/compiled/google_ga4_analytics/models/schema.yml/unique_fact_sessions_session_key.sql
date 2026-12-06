
    
    

select
    session_key as unique_field,
    count(*) as n_records

from "ga4_analytics"."analytics"."fact_sessions"
where session_key is not null
group by session_key
having count(*) > 1


