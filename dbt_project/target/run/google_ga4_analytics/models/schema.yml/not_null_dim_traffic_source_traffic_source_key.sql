
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select traffic_source_key
from "ga4_analytics"."analytics"."dim_traffic_source"
where traffic_source_key is null



  
  
      
    ) dbt_internal_test