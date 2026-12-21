# Prerequisites

Everything you need before Phase 1. Expected time: 15 to 20 minutes if you are an admin
on both accounts.

Environment used for this demo:

| Item | Value |
|---|---|
| Databricks cloud | AWS |
| Oracle Autonomous AI Database | US West (Phoenix), `us-phoenix-1`, version 26ai |
| GoldenGate (Phase 4) | Not in scope for now |

Keep every secret in `.env` (copy it from `.env.example`). Never commit it.

## Accounts you need

| Account | Why | Notes |
|---|---|---|
| Databricks workspace on AWS, with Unity Catalog | Owns the Iceberg table | Must let you create an **external location** (see below). |
| AWS account | The S3 bucket that holds the Iceberg files | Oracle reads the data files directly from it. |
| Oracle Cloud (OCI) | Autonomous AI Database 26ai | |

Why an AWS account is required, even though Databricks already runs on AWS:

- Oracle reads Iceberg data files with its **own static storage key**. Oracle's docs list,
  for Unity Catalog: object stores "Amazon S3, Azure ADLS Gen2", storage auth "S3
  access/secret key; ADLS Gen2 SAS key", and "Object store credential vending is not
  supported". So Oracle can't borrow temporary credentials from Databricks.
  ([Query Apache Iceberg Tables](https://docs.oracle.com/iaas/autonomous-database-serverless/doc/query-external-data-apache-iceberg.html))
- Databricks-managed default storage gives you no key to hand to Oracle. The table has to
  live in a bucket you own.
- **OCI Object Storage doesn't work for this path** (re-checked December 21, 2026):
  - Oracle lists only Amazon S3 and Azure ADLS Gen2 as object stores for Unity Catalog.
    OCI Object Storage appears only for the JSON-metadata and Hadoop catalog paths.
  - Unity Catalog on AWS can store tables only in
    [S3, Cloudflare R2 or the legacy DBFS root](https://docs.databricks.com/aws/en/connect/unity-catalog/cloud-storage/).
    There is no option for a generic S3-compatible endpoint, so OCI's S3 Compatibility
    API can't be used as an external location. S3 storage credentials in Unity Catalog
    are IAM roles, which OCI doesn't have.
  - Your OCI bucket can still be used for Oracle-only files, but not for the table that
    Databricks writes and Oracle reads.

**Databricks Free Edition doesn't work for this demo.** We tested it in December 2026:
Free Edition offers **Create a credential** and **Create an external location**, but the
credential's **Test connection** always fails at "Assume Role", even with a correct IAM
role and trust policy, and CloudTrail showed no `AssumeRole` call from Databricks. Free Edition
also has no account console
([Free Edition limitations](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)).

Use the **14-day Databricks free trial** instead
([Sign up for Databricks for free](https://docs.databricks.com/aws/en/getting-started/free-trial)):

- Sign up at [signup.databricks.com](https://signup.databricks.com/) with **express
  setup** (email only). You get a serverless workspace and trial credits for 14 days.
  The AWS Marketplace option also works if you want billing through AWS later.
- **You don't pick the region.** On the databricks.com sign-up, "Databricks chooses the
  workspace region based on your location". So create the workspace first, find its
  region (see below), and put the S3 bucket in that region. Cross-region works but is
  slower and adds transfer cost.
- To find the workspace region, run `SELECT CURRENT_METASTORE();` in the SQL Editor. The
  result has the form `aws:<region>:<id>`, for example `aws:us-east-2:...`.
- The trial is a full Databricks account, so you get the account console, which the
  metastore admin step below needs. Databricks' trial page doesn't list external
  locations explicitly; they are a standard Unity Catalog feature.
- After the trial, the workspace stops unless you add a payment method. Record the
  demo's results before day 14.

**If your trial already ended.** Databricks' trial page says: "If you haven't added a
payment method, you must add one to continue using Databricks", and workspace assets are
"deleted 60 days after your trial ends" (data from the trial "may be deleted immediately
when the trial expires"). Your options:

- **Add a payment method** to the same account (pay-as-you-go). The workspace, its region
  and anything you created in Unity Catalog stay, if they weren't deleted. Check that the
  storage credential and external location still pass **Test connection**.
- **Sign up through AWS Marketplace** with your AWS account. You get a serverless
  workspace, and usage is billed through AWS. This is a new workspace: redo the
  Databricks prerequisites below and steps B2 to B5 of the setup guide. The storage
  credential gets a new External ID, so the IAM role's trust policy must be updated
  (B2 manual fallback, step 4).

Keep the demo small and stop SQL warehouses when you're done; the default data volume
costs very little to run. We'll record the cost of our own run with the results.

**Open question:** the same Oracle page says "Native Iceberg tables through Databricks
Unity Catalog Iceberg REST are not supported" (UniForm only), while Oracle's June 2026
blog shows native Iceberg tables working. We follow the blog; if Phase 2 fails on a
native table, a UniForm table is the fallback, and we'll document it.

---

## Databricks side

### 1. Confirm the workspace uses Unity Catalog

- [ ] Open the **SQL Editor** and run:

  ```sql
  SELECT CURRENT_METASTORE();
  ```

  If it returns a metastore ID, the workspace is enabled for Unity Catalog. Workspaces
  created after November 8, 2023 are enabled automatically.
  ([Unity Catalog setup guide](https://docs.databricks.com/aws/en/data-governance/unity-catalog/setup-uc))

### 2. Make sure you can change metastore settings

Turning on external data access needs a **metastore admin**. On workspaces that were
enabled automatically, the metastore was created without one, and workspace admins don't
get this setting.
([Admin privileges in Unity Catalog](https://docs.databricks.com/aws/en/data-governance/unity-catalog/manage-privileges/admin-privileges))

- [ ] Do step 3 first. If you don't see the **External data access** toggle, an account
      admin has to assign the metastore admin role:
  1. Log in to the account console as an account admin.
  2. Open the **Catalog** page.
  3. Click the metastore name.
  4. Under **Metastore Admin**, click **Edit**, pick a group you belong to (Databricks
     recommends a group over a single user), and click **Save**.

### 3. Enable external data access on the metastore

- [ ] In the workspace, open **Catalog**, click the gear icon at the top of the pane and
      select **Metastore**.
- [ ] On the **Details** tab, turn on **External data access**.

It is off by default. Without it, no external engine (pyiceberg, Oracle) can read through
the Iceberg REST endpoint.
([Enable external data access to Unity Catalog](https://docs.databricks.com/aws/en/external-access/admin))

### 4. Create the service principal Oracle will use

- [ ] As a workspace admin, click your username in the top bar and select **Settings**.
- [ ] Open the **Identity and access** tab. Next to **Service principals**, click
      **Manage**.
- [ ] Click **Add service principal** and create a new one, for example
      `oracle-iceberg-reader`. (It can also be created in the account console under
      **User management > Service principals > Add service principal**, then added to
      the workspace here.)
- [ ] It needs no extra workspace entitlements for this demo. Its access to data comes
      only from the Unity Catalog grants in step 6.

([Manage service principals](https://docs.databricks.com/aws/admin/users-groups/manage-service-principals))

### 5. Generate an OAuth secret for it

- [ ] In the same **Service principals** list, select the service principal and open the
      **Secrets** tab.
- [ ] Click **Generate secret**. Set a lifetime (maximum 730 days; for a demo, 90 days is
      enough).
- [ ] Under **Scope**, choose **Other APIs**, open **Add scope** and select **all-apis**.
      Don't pick **BI Tools**.
- [ ] Click **Generate**.
- [ ] Copy the **secret** and the **client ID** right away. The secret is shown only once.
      The client ID is the service principal's application ID.
- [ ] Put them in `.env` as `DATABRICKS_CLIENT_ID` and `DATABRICKS_CLIENT_SECRET`, and
      the workspace host (for example `dbc-a1b2345c-d6e7.cloud.databricks.com`) as
      `DATABRICKS_HOST`.

Why `all-apis`:

- A token can't have more scopes than the secret it comes from. Oracle's example, the
  Databricks Iceberg client docs and `scripts/check_prereqs.py` all request
  `scope=all-apis` from `/oidc/v1/token`, so a narrower secret would refuse that request.
- Scopes can't be changed after the secret is generated. A wrong pick means a new secret.
- Databricks marks all APIs as "not recommended" in general, because a scope list limits
  what a leaked secret can do. Here the service principal has no workspace entitlements
  and can only read what the step 6 grants allow, so the exposure stays small.
- **TODO:** a narrower secret (for example only `unity-catalog`) may work with the Iceberg
  REST endpoint, but I found no Databricks or Oracle doc that confirms it, or that says
  which scope Oracle requests. We can test it after Phase 2 works.

Notes from the docs: up to five secrets per service principal, and a secret unused for
90 days is deleted.
([OAuth M2M](https://docs.databricks.com/aws/en/dev-tools/auth/oauth-m2m))

### 6. Grants (done in Phase 1, after the catalog and table exist)

The catalog, schema and table are created in Databricks first: see
[setup-guide.md](setup-guide.md), steps B2 to B4. The grants are step B5 there, in
[`01-databricks/03_grants.sql`](../01-databricks/03_grants.sql):

```sql
GRANT USE CATALOG ON CATALOG <catalog> TO `<application-id>`;
GRANT USE SCHEMA ON SCHEMA <catalog>.<schema> TO `<application-id>`;
GRANT SELECT ON TABLE <catalog>.<schema>.<table> TO `<application-id>`;
GRANT EXTERNAL USE SCHEMA ON SCHEMA <catalog>.<schema> TO `<application-id>`;
```

`EXTERNAL USE SCHEMA` must always be granted explicitly. `ALL PRIVILEGES` doesn't include
it, and only the owner of the parent catalog can grant it. Since you will create the demo
catalog, you will own it.

### 7. SQL warehouse

- [ ] Note the ID of a SQL warehouse you can use (serverless is fine) and put it in
      `.env` as `DATABRICKS_WAREHOUSE_ID`. The Phase 1 scripts use it.

### 8. Where the Iceberg files live (decide before Phase 1)

Oracle reads the table metadata through Unity Catalog, but it reads the **data files
directly from storage**, with its own storage credential. Oracle's example uses Azure Blob
Storage; on AWS this means an S3 bucket that Oracle can read.

- [ ] The demo catalog should store its managed tables in **an S3 bucket in your own AWS
      account**, so you can give Oracle a read-only credential for it. If the catalog
      uses Databricks-managed default storage, there is no key to give Oracle.
- [ ] That requires a Unity Catalog storage credential (IAM role) and an external
      location for the bucket, then `CREATE CATALOG ... MANAGED LOCATION 's3://...'`.
      The steps are in [setup-guide.md](setup-guide.md), A1 and B2.
- [x] Credential type confirmed in Oracle's docs: an S3 access key and secret. IAM role
      ARNs and AssumeRole are "Not supported".

Also set `AWS_REGION` in `.env`. Databricks warns that external Iceberg clients fail with
"Unable to load region from any of the providers in the chain" if the region is not set.
([Access Databricks tables from Apache Iceberg clients](https://docs.databricks.com/aws/en/external-access/iceberg))

---

## Oracle side

### 1. Database

- [x] Autonomous AI Database 26ai in `us-phoenix-1` (you confirmed this). 26ai is needed
      for `CREATE ICEBERG TABLE` and Lake Cache.
- [ ] The check script in the next section prints the exact version banner. Keep that
      output as proof of the environment.

### 2. User and connection

- [ ] Decide which user runs the demo. `ADMIN` works for a first run. A dedicated demo
      user is cleaner. **TODO:** the exact grants it needs (for example `EXECUTE` on
      `DBMS_CLOUD`) will be checked against Oracle's docs in Phase 2.
- [ ] Put the user, password and connect string in `.env` (`ORACLE_USER`,
      `ORACLE_PASSWORD`, `ORACLE_DSN`).
- [ ] If the database requires mutual TLS, download the wallet from the OCI console,
      unzip it **outside the repo** (or into `wallet/`, which is in `.gitignore`), and set
      `ORACLE_WALLET_DIR` and `ORACLE_WALLET_PASSWORD`. `oracledb` thin mode needs no
      Oracle Client install.

### 3. Outbound network

- [ ] The database must reach the Databricks workspace host (Iceberg REST and OIDC token
      endpoints) and S3 over HTTPS. With a public endpoint this works by default. With a
      private endpoint, check the VCN routing and NAT before Phase 2.

---

## Phase 0 verification

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill it in
python scripts/check_prereqs.py
```

The script checks that the service principal gets an OAuth token from the workspace and
that the Oracle user can connect, then saves the result to
`results/00-prerequisites-<date>.txt`. It never prints secrets.

Expected result: two `[PASS]` lines.
