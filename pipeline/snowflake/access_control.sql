-- Warehouse access control for the Shopify analytics pipeline (run once, in a Snowflake worksheet).
--
-- Least privilege: each tool gets a role that can touch only the layer it needs.
--
--   role               reads                         writes
--   TRANSFORMER        RAW, Fivetran feed            STAGING, MARTS      (dbt)
--   REPORTER           MARTS                         -                   (Looker / Looker Studio)
--   PC_HIGHTOUCH_ROLE  MARTS                         -                   (Hightouch, created by Partner Connect)
--   PC_FIVETRAN_ROLE   -                             its own database    (Fivetran, created by Partner Connect)
--
-- Future grants matter here: dbt recreates mart tables on every run, and a grant on
-- a table disappears with it. "on future tables" applies to every table created later.
-- Run the Hightouch / Fivetran sections only after setting those tools up through Partner Connect.

use role accountadmin;

-- ---------- roles ----------
create role if not exists transformer comment = 'dbt: reads raw data, builds staging and marts';
create role if not exists reporter    comment = 'BI tools: read-only access to marts';
grant role transformer to role sysadmin;
grant role reporter    to role sysadmin;

grant usage on warehouse compute_wh to role transformer;
grant usage on warehouse compute_wh to role reporter;
grant usage on database shopify_analytics to role transformer;
grant usage on database shopify_analytics to role reporter;

-- ---------- dbt (transformer) ----------
grant usage  on schema shopify_analytics.raw to role transformer;
grant select on all tables    in schema shopify_analytics.raw to role transformer;
grant select on future tables in schema shopify_analytics.raw to role transformer;
-- dbt creates STAGING and MARTS itself. If they already exist from an ACCOUNTADMIN run,
-- drop them first (drop schema shopify_analytics.staging; drop schema shopify_analytics.marts;)
-- so TRANSFORMER owns everything it builds, then run dbt with SNOWFLAKE_ROLE=TRANSFORMER.
grant create schema on database shopify_analytics to role transformer;

-- ---------- BI (reporter) ----------
grant usage  on schema shopify_analytics.marts to role reporter;
grant select on all tables    in schema shopify_analytics.marts to role reporter;
grant select on future tables in schema shopify_analytics.marts to role reporter;

-- ---------- Hightouch: read-only on marts ----------
grant usage  on database shopify_analytics to role pc_hightouch_role;
grant usage  on schema shopify_analytics.marts to role pc_hightouch_role;
grant select on all tables    in schema shopify_analytics.marts to role pc_hightouch_role;
grant select on future tables in schema shopify_analytics.marts to role pc_hightouch_role;

-- ---------- Fivetran feed: dbt may read it ----------
-- Fivetran writes to FIVETRAN_DATABASE (created by pipeline/snowflake/fivetran_destination.sql);
-- the sheet lands in schema GOOGLE_SHEETS. With Partner Connect instead, use PC_FIVETRAN_DB.
grant usage  on database fivetran_database to role transformer;
grant usage  on schema fivetran_database.google_sheets to role transformer;
grant select on all tables    in schema fivetran_database.google_sheets to role transformer;
grant select on future tables in schema fivetran_database.google_sheets to role transformer;

-- ---------- people ----------
-- Replace <YOUR_USER> with your Snowflake username.
grant role transformer to user <YOUR_USER>;
grant role reporter    to user <YOUR_USER>;

-- Check: what can each role see?
show grants to role transformer;
show grants to role reporter;
