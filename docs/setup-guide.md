# Setup guide: every step, in order

This is the walkthrough for anyone running the demo. Each step says **where** it runs.
You need an AWS account for the S3 bucket (see
[Accounts you need](prerequisites.md#accounts-you-need)). Do the
[prerequisites](prerequisites.md) first (Unity Catalog check, external data access,
service principal and its OAuth secret).

| # | Step | Where | Phase |
|---|---|---|---|
| B0 | Get a Databricks workspace and note its region | Databricks | 0 |
| A1 | Create an S3 bucket in the workspace's region | AWS console | 1 |
| B1 | Prerequisites: Unity Catalog, external data access, service principal | Databricks | 0 |
| B2 | Connect the bucket to Unity Catalog (storage credential + external location) | Databricks (and AWS sign-in) | 1 |
| B3 | Create the catalog, schema and Iceberg table | Databricks SQL Editor | 1 |
| B4 | Load synthetic web events | Databricks notebook | 1 |
| B5 | Grant the service principal read access | Databricks SQL Editor | 1 |
| A2 | Create a read-only AWS key for Oracle | AWS console | 1 |
| C1 | Read the table from your laptop with pyiceberg (Phase 1 check) | Your laptop | 1 |
| D1 | Oracle: OLTP tables, credentials, external table, join | Oracle (SQL Developer / SQLcl) | 2, coming next |

Names used throughout (they match `.env.example`): catalog `iceberg_demo`, schema `web`,
table `web_events`.

The order matters: the workspace comes first, because Databricks picks its region, and
the bucket should be in the same region.

---

## B0. Get a Databricks workspace and note its region (Databricks)

- [ ] Use a Databricks workspace on AWS that can create external locations: the 14-day
      trial, a paid (pay-as-you-go) account, or an AWS Marketplace sign-up. Free Edition
      doesn't work. See [Accounts you need](prerequisites.md#accounts-you-need), which
      also covers what to do if your trial has ended.
- [ ] In the **SQL Editor**, run:

  ```sql
  SELECT CURRENT_METASTORE();
  ```

  The result looks like `aws:us-east-2:<id>`. The middle part is the region.

## A1. Create an S3 bucket (AWS console)

- [ ] In the AWS console, open **S3** and create a bucket **in the region from B0**, for
      example `my-iceberg-demo`. If you already have a bucket from an earlier attempt,
      check its region (bucket > **Properties** > **AWS Region**) and reuse it only if it
      matches.
- [ ] Bucket name without dots, ACLs disabled (the default). These are requirements of the
      Databricks automatic setup in B2.
- [ ] Put the bucket name in `.env` as `S3_BUCKET`, and the region as `AWS_REGION`
      (for example `us-west-2`).

All Iceberg files for the demo go under `s3://<bucket>/iceberg-demo/`.

## B2. Connect the bucket to Unity Catalog (Databricks)

Unity Catalog needs a **storage credential** (an IAM role it can assume) and an
**external location** (the S3 path plus that credential). The automatic setup creates
both, plus the IAM role in AWS, in one flow.

- [ ] In Databricks, click **Catalog** in the left sidebar. Then either:
  - click the **Connect** button at the top of the Catalog page (next to **Govern**),
    choose **External locations**, then **Create external location**; or
  - click the **+** at the top of the Catalog pane and choose **Create an external
    location**.
- [ ] Choose **Set up Automatically** and click **Next**.
- [ ] External location name: `iceberg_demo_location`. S3 bucket URL:
      `s3://<bucket>/iceberg-demo`. Leave **Limit to read-only use** off: Databricks has
      to write the table.
- [ ] Click **Log into AWS and create external location**, then **Initiate external
      location creation**, and **Allow access** in the AWS window.
- [ ] Wait until it moves from **Pending locations** to **Existing locations** (up to
      about 8 minutes). Open it and click **Test connection**.

Who can do this: a workspace admin, metastore admin, or anyone with
`CREATE STORAGE CREDENTIAL` and `CREATE EXTERNAL LOCATION` on the metastore. In AWS, you
need permission to approve the delegation request.

**Approving the AWS request.** The automatic setup uses AWS IAM *temporary delegation*.
The location stays under **Pending locations** until you approve the request in AWS:

- In the AWS console, open **IAM** and choose **Temporary delegation requests** in the
  left menu (or type that name in the console search bar). Open the pending request from
  Databricks, check the permissions, and click **Approve**. Your user needs
  `iam:AcceptDelegationRequest`.
- The link Databricks opens may land on the IAM **Roles** list instead of the request.
  Don't select or delete anything there, and don't click **Create role** for this flow.
- New AWS accounts created with the 2026 sign-up flow have a role called
  `AccountFullAccessRole` (trusted entity `account-access`). AWS creates it, and it's
  what your own console sign-in uses. Leave it alone.
- Unapproved requests expire (Databricks shows 10 days). If you can't find the request
  in AWS, use the manual setup below instead.

### B2 manual fallback: IAM role + storage credential + external location

Use this if the automatic setup gets stuck. Replace `<bucket>` and `<account-id>` (your
12-digit AWS account ID, top right of the AWS console).

1. **AWS > IAM > Policies > Create policy**, JSON tab, name it
   `databricks-iceberg-demo-s3`:

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": [
           "s3:GetObject", "s3:PutObject", "s3:DeleteObject",
           "s3:ListBucket", "s3:GetBucketLocation",
           "s3:ListBucketMultipartUploads", "s3:ListMultipartUploadParts",
           "s3:AbortMultipartUpload"
         ],
         "Resource": ["arn:aws:s3:::<bucket>", "arn:aws:s3:::<bucket>/*"]
       },
       {
         "Effect": "Allow",
         "Action": "sts:AssumeRole",
         "Resource": "arn:aws:iam::<account-id>:role/databricks-iceberg-demo"
       }
     ]
   }
   ```

2. **AWS > IAM > Roles > Create role**, **Custom trust policy**, name it
   `databricks-iceberg-demo`, attach the policy from step 1. Temporary trust policy
   (the external ID `0000` is replaced in step 4):

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Principal": {
           "AWS": "arn:aws:iam::414351767826:role/unity-catalog-prod-UCMasterRole-14S5ZJVKOTYTL"
         },
         "Action": "sts:AssumeRole",
         "Condition": { "StringEquals": { "sts:ExternalId": "0000" } }
       }
     ]
   }
   ```

3. **Databricks > Catalog > + > Create a credential**. Type **AWS IAM Role**, name
   `iceberg_demo_credential`, paste the role ARN
   (`arn:aws:iam::<account-id>:role/databricks-iceberg-demo`), click **Create**, and copy
   the **External ID** it shows.
4. **AWS > IAM > Roles > databricks-iceberg-demo > Trust relationships > Edit**: replace
   `0000` with that External ID, and add the role's own ARN next to the Databricks one so
   the role can assume itself (Databricks requires this):

   ```json
   "AWS": [
     "arn:aws:iam::414351767826:role/unity-catalog-prod-UCMasterRole-14S5ZJVKOTYTL",
     "arn:aws:iam::<account-id>:role/databricks-iceberg-demo"
   ]
   ```

5. **Databricks > Catalog > External Data > Credentials**: open the credential and click
   **Validate Configuration**.
6. **Databricks > Catalog > + > Create an external location > Manual**: name
   `iceberg_demo_location`, URL `s3://<bucket>/iceberg-demo`, credential
   `iceberg_demo_credential`. Then **Test connection**.

The Databricks role ARN above is for AWS commercial regions, as listed in the Databricks
doc. If Databricks shows a different trust policy when you create the credential, use
the one it shows.

([Automatic setup](https://docs.databricks.com/aws/en/connect/unity-catalog/cloud-storage/s3/automatedsetups3),
[manual setup](https://docs.databricks.com/aws/en/connect/unity-catalog/cloud-storage/s3/s3-external-location-manual))

## B3. Create the catalog, schema and Iceberg table (Databricks SQL Editor)

- [ ] Open [`01-databricks/01_create_catalog_and_table.sql`](../01-databricks/01_create_catalog_and_table.sql),
      replace `<your-bucket>`, and run it in the **SQL Editor** on any SQL warehouse.

It creates:

- catalog `iceberg_demo` with `MANAGED LOCATION 's3://<bucket>/iceberg-demo'`, so the
  table files land in your bucket (this needs `CREATE MANAGED STORAGE` on the external
  location; as its creator you have it);
- schema `iceberg_demo.web`;
- table `iceberg_demo.web.web_events`, created `USING ICEBERG` (native Iceberg, format
  version 2).

The last statement, `DESCRIBE TABLE EXTENDED`, should show `Provider: iceberg`.

([Managed tables](https://docs.databricks.com/aws/tables/managed),
[CREATE CATALOG](https://docs.databricks.com/aws/sql/language-manual/sql-ref-syntax-ddl-create-catalog))

## B4. Load synthetic web events (Databricks notebook)

- [ ] In the workspace, **Import** [`01-databricks/02_load_events.py`](../01-databricks/02_load_events.py)
      as a notebook. Attach it to **serverless** compute.
- [ ] Leave the widgets at their defaults (`event_rows` 10000, `customers` 1000,
      `batch` 1) and **Run all**.

The last cell shows the totals. To add more data later, run it again with a new `batch`
number. It only ever appends, which keeps the table free of delete files.

## B5. Grant the service principal read access (Databricks SQL Editor)

- [ ] Open [`01-databricks/03_grants.sql`](../01-databricks/03_grants.sql), replace
      `<application-id>` with the service principal's application ID (same as
      `DATABRICKS_CLIENT_ID`), and run it as the catalog owner.

It grants `USE CATALOG`, `USE SCHEMA`, `SELECT` on the table, and
`EXTERNAL USE SCHEMA`. Only the catalog owner can grant `EXTERNAL USE SCHEMA`, and
`ALL PRIVILEGES` doesn't include it.
([External data access](https://docs.databricks.com/aws/en/external-access/admin))

- [ ] Run [`01-databricks/04_count.sql`](../01-databricks/04_count.sql) and keep the
      numbers. Oracle must return the same count in Phase 2.

## A2. Create a read-only AWS key for Oracle (AWS console)

Oracle gets the table's metadata from Unity Catalog, but reads the data files straight
from S3 with its own credential.

- [ ] In **IAM**, create a user, for example `oracle-iceberg-reader`, with no console
      access.
- [ ] Attach an inline policy that only allows reading the demo path:

  ```json
  {
    "Version": "2012-10-17",
    "Statement": [
      {
        "Effect": "Allow",
        "Action": "s3:ListBucket",
        "Resource": "arn:aws:s3:::<bucket>",
        "Condition": { "StringLike": { "s3:prefix": ["iceberg-demo/*"] } }
      },
      {
        "Effect": "Allow",
        "Action": "s3:GetObject",
        "Resource": "arn:aws:s3:::<bucket>/iceberg-demo/*"
      }
    ]
  }
  ```

- [ ] Create an access key for it and put it in `.env` as `AWS_ACCESS_KEY_ID` and
      `AWS_SECRET_ACCESS_KEY`.

Oracle's docs confirm this is the credential type it accepts for S3 with Unity Catalog:
"S3 access/secret key". IAM role ARNs are not supported.

## C1. Read the table from your laptop (Phase 1 verification)

```bash
source .venv/bin/activate
python scripts/check_iceberg_rest.py
```

This reads `web_events` through the Unity Catalog Iceberg REST endpoint with pyiceberg,
using the service principal's OAuth credentials, the same path Oracle will use. Expected:
`[PASS] Rows read: 10000`, `Delete files: 0`, and the result saved to
`results/01-iceberg-rest-<date>.txt`.

If it fails, Oracle will fail too. Common causes:

- `403` or permission errors: external data access is off (prerequisites step 3), or
  `EXTERNAL USE SCHEMA` is missing (B5).
- `Unable to load region`: `AWS_REGION` is not set in `.env`.
- Token errors: wrong client ID or secret, or the secret wasn't generated with the
  `all-apis` scope.

## D1. Oracle side (Phase 2)

Coming after Phase 1 is verified: create `customers` and `orders` with matching
`customer_id` values (1 to 1000), the two `DBMS_CLOUD` credentials (Databricks OAuth and
S3), the external table over `web_events`, and the join query. All of it runs in the
Oracle database, from SQL Developer, SQLcl or Database Actions.
