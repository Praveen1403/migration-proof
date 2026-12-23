# stg_customers: automatic mismatch, corrected match

- Old job: `legacy/sql/stg_customers`
- Automatic conversion: `dbt/models/automatic/stg_customers.sql`, by **model**, 4 attempts (3 model calls)
- Corrected version: `dbt/models/corrected/stg_customers.sql`. Corrected with AI help, not yet reviewed by a person. What was wrong: the country's letter ß became ẞ, which Postgres does not do.
- Reviewed by a person: no

## Verdict of the automatic conversion: mismatch

From the output of `dbt run`.

- normal data: match; rows 40 vs 40; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 376 vs 376; 0 missing, 0 extra, 2 changed; first difference (changed) in country_code: 'INÉßİΣЖ' vs 'INÉẞİΣЖ'; expected row {'customer_id': 1479, 'email': 'e1481', 'full_name': 'E1482', 'country_code': 'INÉßİΣЖ', 'signup_date': datetime.date(2026, 5, 21)}, actual row {'customer_id': 1479, 'email': 'e1481', 'full_name': 'E1482', 'country_code': 'INÉẞİΣЖ', 'signup_date': datetime.date(2026, 5, 21)}

## Verdict of the corrected version: match

From the output of `dbt run`.

- normal data: match; rows 40 vs 40; 0 missing, 0 extra, 0 changed
- edge data: match; rows 376 vs 376; 0 missing, 0 extra, 0 changed

## Not tested: the old job refuses it (1)

On these rows the old job fails, changes its output types, or gives a result that depends on the
order of its input. So there is no right answer to compare with. They are not part of the verdict:
a `match` says nothing about them.

- customers, two rows with the same customer_id and load_id: the old job's result depends on the order of its input rows

## Not tested: no input can show it (0)

Also not part of the verdict.

- none

## Places in the old job's code that the edge rows did not reach (0)

With one or more of these, a `match` becomes `not_proven`.

- none

## What it was tested on

Edge rows added: {'customers': 441}

Every input column got these values, one at a time, unless listed above as refused:

- any type: NULL
- text: only spaces, empty text, other case, space before, space after, two spaces inside, and near misses of a text the job's filter compares with
- numbers: 0, -7, -3000000000, 3000000000, 9999999999999999
- dates and times: 1900-02-28, 2100-02-28, 2028-02-29, 2026-12-31, 2027-01-01

Every table also got two equal rows, and two rows with the same key. Two odd values in one row, and
any other value, were not tried on purpose.

Wrong versions of the old job that the edge rows expose:

- duplicate keys: SELECT DISTINCT ON ("customer_id") (every copy is kept)
- empty sort order: ORDER BY "customers"."updated_at" DESC (empty values sort at the other end)
- duplicate keys: ORDER BY "customers"."updated_at" DESC (the other copy is kept)
- duplicate keys: ORDER BY "customers"."updated_at" DESC (this sort column is ignored)
- empty sort order: ORDER BY "customers"."load_id" (empty values sort at the other end)
- duplicate keys: ORDER BY "customers"."load_id" (the other copy is kept)
- empty values in a group: one row per "customer_id" (the empty group is dropped)
- upper or lower case: LOWER(RTRIM("customers"."email")) (no lower)
- upper or lower case: LOWER(RTRIM("customers"."email")) (only English letters change)
- trailing spaces: RTRIM("customers"."full_name") (no trim)
- trailing spaces: RTRIM("customers"."full_name") (both ends)
- trailing spaces: RTRIM("customers"."full_name") (tabs and newlines stripped too)
- trailing spaces: RTRIM("customers"."full_name") (wide spaces stripped too)
- upper or lower case: UPPER(RTRIM("customers"."country_code")) (no upper)
- upper or lower case: UPPER(RTRIM("customers"."country_code")) (only English letters change)
- upper or lower case: UPPER(RTRIM("customers"."country_code")) (DuckDB's letters)
- trailing spaces: RTRIM("customers"."email") (no trim)
- trailing spaces: RTRIM("customers"."email") (both ends)
- trailing spaces: RTRIM("customers"."email") (tabs and newlines stripped too)
- trailing spaces: RTRIM("customers"."email") (wide spaces stripped too)
- trailing spaces: RTRIM("customers"."country_code") (no trim)
- trailing spaces: RTRIM("customers"."country_code") (both ends)
- trailing spaces: RTRIM("customers"."country_code") (tabs and newlines stripped too)
- trailing spaces: RTRIM("customers"."country_code") (wide spaces stripped too)
- time zone: "customers"."signup_at" AT TIME ZONE 'America/New_York' (UTC)
- time zone: "customers"."signup_at" AT TIME ZONE 'America/New_York' (Etc/GMT+5)
- time zone: "customers"."signup_at" AT TIME ZONE 'America/New_York' (Etc/GMT+4)

## Attempts of the automatic conversion

### 1. sqlglot: mismatch

```sql
/* Latest record per customer. In Postgres, DESC puts an empty updated_at first. */
SELECT DISTINCT ON ("customer_id")
  "customers"."customer_id" AS "customer_id",
  LOWER(RTRIM("customers"."email")) AS "email",
  RTRIM("customers"."full_name") AS "full_name",
  UPPER(RTRIM("customers"."country_code")) AS "country_code",
  CAST((
    "customers"."signup_at" AT TIME ZONE 'America/New_York'
  ) AS DATE) AS "signup_date"
FROM "customers" AS "customers"
ORDER BY
  "customer_id",
  "customers"."updated_at" DESC NULLS FIRST,
  "customers"."load_id"
```

- normal data: match; rows 40 vs 40; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 376 vs 376; 0 missing, 0 extra, 50 changed; first difference (changed) in email: 'e916\xa0' vs 'e916'; expected row {'customer_id': 916, 'email': 'e916\xa0', 'full_name': 'E918', 'country_code': 'IN', 'signup_date': datetime.date(2026, 5, 21)}, actual row {'customer_id': 916, 'email': 'e916', 'full_name': 'E918', 'country_code': 'IN', 'signup_date': datetime.date(2026, 5, 21)}

### 2. model: mismatch

```sql
/* Latest record per customer. In Postgres, DESC puts an empty updated_at first. */
SELECT DISTINCT ON (customer_id)
  customer_id,
  lower(rtrim(email, ' ')) AS email,
  rtrim(full_name, ' ') AS full_name,
  upper(rtrim(country_code, ' ')) AS country_code,
  CAST((signup_at AT TIME ZONE 'America/New_York') AS DATE) AS signup_date
FROM customers
ORDER BY
  customer_id,
  updated_at DESC NULLS FIRST,
  load_id
```

- normal data: match; rows 40 vs 40; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 376 vs 376; 0 missing, 0 extra, 2 changed; first difference (changed) in country_code: 'INÉßİΣЖ' vs 'INÉẞİΣЖ'; expected row {'customer_id': 1479, 'email': 'e1481', 'full_name': 'E1482', 'country_code': 'INÉßİΣЖ', 'signup_date': datetime.date(2026, 5, 21)}, actual row {'customer_id': 1479, 'email': 'e1481', 'full_name': 'E1482', 'country_code': 'INÉẞİΣЖ', 'signup_date': datetime.date(2026, 5, 21)}

### 3. model: mismatch

```sql
/* Latest record per customer. In Postgres, DESC puts an empty updated_at first. */
SELECT DISTINCT ON (customer_id)
  customer_id,
  lower(rtrim(email, ' ')) AS email,
  rtrim(full_name, ' ') AS full_name,
  upper(rtrim(country_code, ' ')) AS country_code,
  CAST((signup_at AT TIME ZONE 'America/New_York') AS DATE) AS signup_date
FROM customers
ORDER BY
  customer_id,
  updated_at DESC NULLS FIRST,
  load_id
```

- normal data: match; rows 40 vs 40; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 376 vs 376; 0 missing, 0 extra, 2 changed; first difference (changed) in country_code: 'INÉßİΣЖ' vs 'INÉẞİΣЖ'; expected row {'customer_id': 1479, 'email': 'e1481', 'full_name': 'E1482', 'country_code': 'INÉßİΣЖ', 'signup_date': datetime.date(2026, 5, 21)}, actual row {'customer_id': 1479, 'email': 'e1481', 'full_name': 'E1482', 'country_code': 'INÉẞİΣЖ', 'signup_date': datetime.date(2026, 5, 21)}

### 4. model: mismatch

```sql
/* Latest record per customer. In Postgres, DESC puts an empty updated_at first. */
SELECT DISTINCT ON (customer_id)
  customer_id,
  lower(rtrim(email, ' ')) AS email,
  rtrim(full_name, ' ') AS full_name,
  upper(rtrim(country_code, ' ')) AS country_code,
  CAST((signup_at AT TIME ZONE 'America/New_York') AS DATE) AS signup_date
FROM customers
ORDER BY
  customer_id,
  updated_at DESC NULLS FIRST,
  load_id
```

- normal data: match; rows 40 vs 40; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 376 vs 376; 0 missing, 0 extra, 2 changed; first difference (changed) in country_code: 'INÉßİΣЖ' vs 'INÉẞİΣЖ'; expected row {'customer_id': 1479, 'email': 'e1481', 'full_name': 'E1482', 'country_code': 'INÉßİΣЖ', 'signup_date': datetime.date(2026, 5, 21)}, actual row {'customer_id': 1479, 'email': 'e1481', 'full_name': 'E1482', 'country_code': 'INÉẞİΣЖ', 'signup_date': datetime.date(2026, 5, 21)}

## What the model was given

Model `qwen2.5-coder:14b`, digest `9ec8897f747e246e970bc5cfdda85d22f1123dc2e3d34978a010a75968716849`, options `{"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 2000}`.

A fixed instruction, the old job's code, and the input tables' names and column types. A retry adds its own earlier query and one finding: column or type differences and the first differing row (old and new), which can come from the edge data, or the error message. It got no other rows, no saved output and no verdict. Every prompt and answer is in `reports/calls/stg_customers.json`.
