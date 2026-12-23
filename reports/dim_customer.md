# dim_customer: automatic mismatch, corrected match

- Old job: `legacy/pandas/dim_customer`
- Automatic conversion: `dbt/models/automatic/dim_customer.sql`, by **model**, 4 attempts (4 model calls)
- Corrected version: `dbt/models/corrected/dim_customer.sql`. Corrected with AI help, not yet reviewed by a person. What was wrong: customers with no country got 'Unknown', not the region of the empty lookup row.
- Reviewed by a person: no

## Verdict of the automatic conversion: mismatch

From the output of `dbt run`.

- normal data: match; rows 40 vs 40; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 113 vs 113; 0 missing, 0 extra, 4 changed; first difference (changed) in region: 'Unassigned' vs 'Unknown'; expected row {'customer_key': 58, 'customer_id': 120, 'email': 'E121', 'full_name': 'E122', 'country_code': None, 'region': 'Unassigned', 'signup_date': datetime.date(2026, 5, 21)}, actual row {'customer_key': 58, 'customer_id': 120, 'email': 'E121', 'full_name': 'E122', 'country_code': None, 'region': 'Unknown', 'signup_date': datetime.date(2026, 5, 21)}

## Verdict of the corrected version: match

From the output of `dbt run`.

- normal data: match; rows 40 vs 40; 0 missing, 0 extra, 0 changed
- edge data: match; rows 113 vs 113; 0 missing, 0 extra, 0 changed

## Not tested: the old job refuses it (3)

On these rows the old job fails, changes its output types, or gives a result that depends on the
order of its input. So there is no right answer to compare with. They are not part of the verdict:
a `match` says nothing about them.

- stg_customers.customer_id, NULL: the old job's output types change: customer_id from int64 to double
- stg_customers, two rows with the same country_code and customer_id: the old job's result depends on the order of its input rows
- countries, two rows with the same country_code: the old job's result depends on the order of its input rows

## Not tested: no input can show it (0)

Also not part of the verdict.

- none

## Places in the old job's code that the edge rows did not reach (0)

With one or more of these, a `match` becomes `not_proven`.

- none

## What it was tested on

Edge rows added: {'stg_customers': 72, 'countries': 60}

Every input column got these values, one at a time, unless listed above as refused:

- any type: NULL
- text: only spaces, empty text, other case, space before, space after, two spaces inside, and near misses of a text the job's filter compares with
- numbers: 0, -7, -3000000000, 3000000000, 9999999999999999
- dates and times: 1900-02-28, 2100-02-28, 2028-02-29, 2026-12-31, 2027-01-01

Every table also got two equal rows, and two rows with the same key. Two odd values in one row, and
any other value, were not tried on purpose.

Wrong versions of the old job that the edge rows expose:

- empty values in a join: merge on country_code (empty never equals empty)
- empty values in a join: merge on country_code (rows with no partner are dropped)
- empty values in a join: df["region"].fillna("Unknown") (no fallback value)

## Attempts of the automatic conversion

### 1. model: mismatch

```sql
WITH merged AS (
    SELECT 
        c.customer_id,
        c.email,
        c.full_name,
        c.country_code,
        c.signup_date,
        COALESCE(co.region, 'Unknown') AS region
    FROM 
        stg_customers c
    LEFT JOIN 
        countries co ON c.country_code = co.country_code
)
SELECT 
    ROW_NUMBER() OVER (ORDER BY customer_id) AS customer_key,
    customer_id,
    email,
    full_name,
    country_code,
    region,
    signup_date
FROM 
    merged
ORDER BY 
    customer_id;
```

- normal data: match; rows 40 vs 40; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 113 vs 113; 0 missing, 0 extra, 4 changed; first difference (changed) in region: 'Unassigned' vs 'Unknown'; expected row {'customer_key': 58, 'customer_id': 120, 'email': 'E121', 'full_name': 'E122', 'country_code': None, 'region': 'Unassigned', 'signup_date': datetime.date(2026, 5, 21)}, actual row {'customer_key': 58, 'customer_id': 120, 'email': 'E121', 'full_name': 'E122', 'country_code': None, 'region': 'Unknown', 'signup_date': datetime.date(2026, 5, 21)}

### 2. model: mismatch

```sql
WITH merged AS (
    SELECT 
        c.customer_id,
        c.email,
        c.full_name,
        c.country_code,
        c.signup_date,
        COALESCE(co.region, 'Unknown') AS region
    FROM 
        stg_customers c
    LEFT JOIN 
        countries co ON c.country_code = co.country_code
)
SELECT 
    ROW_NUMBER() OVER (ORDER BY customer_id) AS customer_key,
    customer_id,
    email,
    full_name,
    country_code,
    region,
    signup_date
FROM 
    merged
ORDER BY 
    customer_id;
```

- normal data: match; rows 40 vs 40; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 113 vs 113; 0 missing, 0 extra, 4 changed; first difference (changed) in region: 'Unassigned' vs 'Unknown'; expected row {'customer_key': 58, 'customer_id': 120, 'email': 'E121', 'full_name': 'E122', 'country_code': None, 'region': 'Unassigned', 'signup_date': datetime.date(2026, 5, 21)}, actual row {'customer_key': 58, 'customer_id': 120, 'email': 'E121', 'full_name': 'E122', 'country_code': None, 'region': 'Unknown', 'signup_date': datetime.date(2026, 5, 21)}

### 3. model: mismatch

```sql
WITH merged AS (
    SELECT 
        c.customer_id,
        c.email,
        c.full_name,
        c.country_code,
        c.signup_date,
        COALESCE(co.region, 'Unknown') AS region
    FROM 
        stg_customers c
    LEFT JOIN 
        countries co ON c.country_code = co.country_code
)
SELECT 
    ROW_NUMBER() OVER (ORDER BY customer_id) AS customer_key,
    customer_id,
    email,
    full_name,
    country_code,
    region,
    signup_date
FROM 
    merged
ORDER BY 
    customer_id;
```

- normal data: match; rows 40 vs 40; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 113 vs 113; 0 missing, 0 extra, 4 changed; first difference (changed) in region: 'Unassigned' vs 'Unknown'; expected row {'customer_key': 58, 'customer_id': 120, 'email': 'E121', 'full_name': 'E122', 'country_code': None, 'region': 'Unassigned', 'signup_date': datetime.date(2026, 5, 21)}, actual row {'customer_key': 58, 'customer_id': 120, 'email': 'E121', 'full_name': 'E122', 'country_code': None, 'region': 'Unknown', 'signup_date': datetime.date(2026, 5, 21)}

### 4. model: mismatch

```sql
WITH merged AS (
    SELECT 
        c.customer_id,
        c.email,
        c.full_name,
        c.country_code,
        c.signup_date,
        COALESCE(co.region, 'Unknown') AS region
    FROM 
        stg_customers c
    LEFT JOIN 
        countries co ON c.country_code = co.country_code
)
SELECT 
    ROW_NUMBER() OVER (ORDER BY customer_id) AS customer_key,
    customer_id,
    email,
    full_name,
    country_code,
    region,
    signup_date
FROM 
    merged
ORDER BY 
    customer_id;
```

- normal data: match; rows 40 vs 40; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 113 vs 113; 0 missing, 0 extra, 4 changed; first difference (changed) in region: 'Unassigned' vs 'Unknown'; expected row {'customer_key': 58, 'customer_id': 120, 'email': 'E121', 'full_name': 'E122', 'country_code': None, 'region': 'Unassigned', 'signup_date': datetime.date(2026, 5, 21)}, actual row {'customer_key': 58, 'customer_id': 120, 'email': 'E121', 'full_name': 'E122', 'country_code': None, 'region': 'Unknown', 'signup_date': datetime.date(2026, 5, 21)}

## What the model was given

Model `qwen2.5-coder:14b`, digest `9ec8897f747e246e970bc5cfdda85d22f1123dc2e3d34978a010a75968716849`, options `{"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 2000}`.

A fixed instruction, the old job's code, and the input tables' names and column types. A retry adds its own earlier query and one finding: column or type differences and the first differing row (old and new), which can come from the edge data, or the error message. It got no other rows, no saved output and no verdict. Every prompt and answer is in `reports/calls/dim_customer.json`.
