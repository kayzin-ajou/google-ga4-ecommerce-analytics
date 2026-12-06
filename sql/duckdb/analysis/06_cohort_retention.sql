WITH first_seen AS (
    SELECT
        user_pseudo_id,
        MIN(event_date) AS cohort_date

    FROM staging.stg_events

    WHERE user_pseudo_id IS NOT NULL
      AND event_date IS NOT NULL

    GROUP BY user_pseudo_id
),

activity AS (
    SELECT DISTINCT
        user_pseudo_id,
        event_date AS activity_date

    FROM staging.stg_events

    WHERE user_pseudo_id IS NOT NULL
      AND event_date IS NOT NULL
),

cohort_activity AS (
    SELECT
        f.user_pseudo_id,
        f.cohort_date,
        a.activity_date

    FROM first_seen f

    JOIN activity a
      ON f.user_pseudo_id = a.user_pseudo_id
),

cohort_summary AS (
    SELECT
        cohort_date,

        COUNT(DISTINCT user_pseudo_id) AS cohort_users,

        COUNT(DISTINCT CASE
            WHEN activity_date = cohort_date + 1
            THEN user_pseudo_id END) AS d1_users,

        COUNT(DISTINCT CASE
            WHEN activity_date = cohort_date + 7
            THEN user_pseudo_id END) AS d7_users,

        COUNT(DISTINCT CASE
            WHEN activity_date = cohort_date + 30
            THEN user_pseudo_id END) AS d30_users

    FROM cohort_activity

    GROUP BY cohort_date
)

SELECT
    cohort_date,
    cohort_users,

    d1_users,
    CASE WHEN cohort_date <= DATE '2021-01-30'
        THEN ROUND(100.0 * d1_users /
            NULLIF(cohort_users, 0), 2)
    END AS d1_retention_pct,

    d7_users,
    CASE WHEN cohort_date <= DATE '2021-01-24'
        THEN ROUND(100.0 * d7_users /
            NULLIF(cohort_users, 0), 2)
    END AS d7_retention_pct,

    d30_users,
    CASE WHEN cohort_date <= DATE '2021-01-01'
        THEN ROUND(100.0 * d30_users /
            NULLIF(cohort_users, 0), 2)
    END AS d30_retention_pct

FROM cohort_summary

ORDER BY cohort_date
