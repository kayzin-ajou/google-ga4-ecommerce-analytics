
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    

select
    user_pseudo_id as unique_field,
    count(*) as n_records

from "ga4_analytics"."analytics"."dim_users"
where user_pseudo_id is not null
group by user_pseudo_id
having count(*) > 1



  
  
      
    ) dbt_internal_test