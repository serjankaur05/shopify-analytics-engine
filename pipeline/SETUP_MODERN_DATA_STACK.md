# Fivetran, Hightouch, Looker: setup guide

The pipeline already runs end to end with Airflow, Snowflake and dbt. These steps add
the rest of the modern data stack around it:

```
Google Sheet "new_orders"  --Fivetran-->  FIVETRAN_DATABASE.GOOGLE_SHEETS.NEW_ORDERS --+
data/shopifydataset.zip    --load_raw-->  SHOPIFY_ANALYTICS.RAW.SALES --------------+--dbt-->  MARTS
                                                                                              |
                                      Looker / Looker Studio  <-- reads marts ----------------+
                                      Hightouch  --> Google Sheet of "win_back" customers  <--+
```

Do them in this order. Each takes about 15-30 minutes.

## 0. Access control (Snowflake)

Open a Snowflake worksheet and run [`snowflake/access_control.sql`](snowflake/access_control.sql)
(replace `<YOUR_USER>` first). It creates a `TRANSFORMER` role for dbt and a read-only
`REPORTER` role for BI. Run the Hightouch and Fivetran sections after steps 1 and 2,
because Partner Connect creates those roles.

## 1. Fivetran: ingest new orders from a Google Sheet

The last month of data (Dec 2011, 25,526 raw rows) arrives through Fivetran instead of
the batch file. dbt takes history before 2011-12-01 from `RAW.SALES` and everything
from that date from Fivetran, so nothing is counted twice.

1. **Make the sheet.** Download [`data/new_orders_feed.csv`](../data/new_orders_feed.csv)
   (or run `python pipeline/fivetran/make_new_orders_feed.py`). In Google Sheets:
   **File > Import > Upload**, choose *Replace current sheet*, and **untick
   "Convert text to numbers, dates, and formulas"** so stock codes and timestamps stay as written.
2. **Name the range.** Select all data (A1:H25527), then **Data > Named ranges**, name it `new_orders`.
   Fivetran's Google Sheets connector syncs a named range (if your Fivetran version
   offers syncing a whole sheet instead, that works too).
3. **Connect Fivetran to Snowflake.** Run [`snowflake/fivetran_destination.sql`](snowflake/fivetran_destination.sql)
   with **Run All** (it creates `FIVETRAN_USER`, `FIVETRAN_ROLE`, `FIVETRAN_WAREHOUSE`,
   `FIVETRAN_DATABASE`, with key-pair auth). In Fivetran add a **Snowflake** destination: host
   `<org>-<account>.snowflakecomputing.com`, database `FIVETRAN_DATABASE`, auth `KEY_PAIR`,
   user `FIVETRAN_USER`, role `FIVETRAN_ROLE`, Snowflake Native Table, warehouse `FIVETRAN_WAREHOUSE`.
   (Snowflake Partner Connect is an alternative; it uses `PC_FIVETRAN_DB` instead.)
4. **Add the connector.** In Fivetran: **Add connector > Google Sheets**.
   Destination schema `google_sheets`, table `new_orders`, paste the sheet URL, pick the
   `new_orders` named range, then **Save & Test** and start the initial sync.
5. **Let dbt read it:** run the *Fivetran* section of `access_control.sql`.
6. **Run the pipeline with the feed:**
   ```bash
   cd pipeline/dbt
   VARS='{use_fivetran_feed: true, fivetran_database: FIVETRAN_DATABASE}'
   dbt source freshness --profiles-dir . --target snowflake --vars "$VARS" --select source:fivetran_sheets
   dbt build --profiles-dir . --target snowflake --vars "$VARS"
   ```
   With Airflow instead: `export ELT_TARGET=snowflake USE_FIVETRAN_FEED=true FIVETRAN_DATABASE=FIVETRAN_DATABASE`.
7. **Check it** in Snowflake:
   ```sql
   select source_system, count(*) from shopify_analytics.staging.stg_sales group by 1;
   -- expect fivetran 17,305 and batch_load 788,244 (805,549 in total, same as before)
   ```

Trial: 14 days, then the Free plan applies under 500,000 monthly active rows.

## 2. Hightouch: send marketing audiences out of the warehouse (reverse ETL)

`MARTS.MARKETING_AUDIENCES` labels every customer `vip`, `nurture`, `win_back` or
`reactivate` from their RFM segment. Hightouch syncs a list to a tool marketers use.

1. In Snowflake: **Admin > Partner Connect > Hightouch**. Under *Optional grant* pick
   `SHOPIFY_ANALYTICS`. Connect, then activate and sign in.
2. If **Test connection** fails on the Snowflake source, edit its *Account* field and remove
   `.snowflakecomputing.com`, keeping only the account identifier.
3. **Create a model:** SQL editor,
   `select * from shopify_analytics.marts.marketing_audiences where audience = 'win_back'`,
   primary key `customer_id`.
4. **Create a destination:** *Google Sheets (Service Account)*. Make a new sheet and share
   it with the service account email Hightouch shows, as Editor.
5. **Create a sync** from the model to that sheet, mode **Mirror**, schedule **daily**.
   Run it: the sheet fills with the win-back customers.
6. Run the *Hightouch* section of `access_control.sql` so the role keeps read access
   after dbt rebuilds the marts.

## 3. Looker: dashboards on the marts

Two options. They are different products, so name the one you used.

**Looker Studio (free).** [lookerstudio.google.com](https://lookerstudio.google.com) >
**Create > Data source > Snowflake** (the connector by Snowflake). Sign in as your user
with role `REPORTER`, warehouse `COMPUTE_WH`, and use a query such as
`select * from shopify_analytics.marts.fct_orders`. Build: revenue by month (line),
orders by country (map), customers by RFM segment (bar from `marketing_audiences`).

**Looker with LookML** (needs a Looker instance, such as the Looker (Google Cloud core)
trial; check its pricing first). The LookML is in [`looker/`](looker/):

- `shopify_analytics.model.lkml`: two explores, *Orders* (orders joined to customers and
  RFM) and *Marketing Audiences*, with a datagroup that refreshes the cache after the
  nightly Airflow run.
- `views/*.view.lkml`: one view per mart with dimensions, time dimension groups and measures
  (revenue, average order value, active customers, segment revenue).

In Looker: create a Snowflake connection named `snowflake_shopify` (role `REPORTER`),
create a LookML project, add these files, **Validate LookML**, then explore.

CI checks the LookML: it parses every file and confirms each `${TABLE}.column` exists
in the dbt-built tables, so a renamed dbt column fails the build before it breaks a dashboard.
