-- Fivetran destination setup for Snowflake: key-pair auth, SERVICE user (no password).
-- Generate a key pair first:
--   openssl genrsa 2048 | openssl pkcs8 -topk8 -inform PEM -out rsa_key.p8 -nocrypt
--   openssl rsa -in rsa_key.p8 -pubout -out rsa_key.pub
-- Paste the public key below, run with "Run All", then give Fivetran the private key (rsa_key.p8).
use role accountadmin;

create role if not exists FIVETRAN_ROLE;
grant role FIVETRAN_ROLE to role SYSADMIN;

create warehouse if not exists FIVETRAN_WAREHOUSE
  warehouse_size = xsmall auto_suspend = 60 auto_resume = true initially_suspended = true;
create database if not exists FIVETRAN_DATABASE;

grant usage on warehouse FIVETRAN_WAREHOUSE to role FIVETRAN_ROLE;
grant create schema, monitor, usage on database FIVETRAN_DATABASE to role FIVETRAN_ROLE;

create user if not exists FIVETRAN_USER
  type = SERVICE
  default_role = FIVETRAN_ROLE
  default_warehouse = FIVETRAN_WAREHOUSE;
grant role FIVETRAN_ROLE to user FIVETRAN_USER;
alter user FIVETRAN_USER set rsa_public_key = '<PASTE YOUR PUBLIC KEY: the text between the BEGIN/END lines of rsa_key.pub>';

-- Check: RSA_PUBLIC_KEY_FP should be SHA256:t8YKzv/1BEYthvwY8MeMaAlxvnD1FPmtQtu1CKlFGyY=
desc user FIVETRAN_USER;
