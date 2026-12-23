# dim_product: automatic mismatch, corrected match

- Old job: `legacy/pandas/dim_product`
- Automatic conversion: `dbt/models/automatic/dim_product.sql`, by **model**, 4 attempts (4 model calls)
- Corrected version: `dbt/models/corrected/dim_product.sql`. Corrected with AI help, not yet reviewed by a person. What was wrong: products with no category were dropped.
- Reviewed by a person: no

## Verdict of the automatic conversion: mismatch

From the output of `dbt run`.

- normal data: match; rows 25 vs 25; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 176 vs 169; 7 missing, 0 extra, 1 changed; first difference (missing); expected row {'product_key': 83, 'sku': 'E44', 'product_name': 'E45', 'category_code': None, 'category_name': 'Uncategorised', 'department': 'Other', 'category_size': None, 'unit_cost_cents': 10400}, actual row None

## Verdict of the corrected version: match

From the output of `dbt run`.

- normal data: match; rows 25 vs 25; 0 missing, 0 extra, 0 changed
- edge data: match; rows 176 vs 176; 0 missing, 0 extra, 0 changed

## Not tested: the old job refuses it (4)

On these rows the old job fails, changes its output types, or gives a result that depends on the
order of its input. So there is no right answer to compare with. They are not part of the verdict:
a `match` says nothing about them.

- stg_products.unit_cost_cents, NULL: the old job's output types change: unit_cost_cents from int64 to double
- stg_products, two rows with the same category_code and sku: the old job's result depends on the order of its input rows
- categories, two rows with the same category_code: the old job's result depends on the order of its input rows
- categories, two rows with the same category_code and category_name: the old job's result depends on the order of its input rows

## Not tested: no input can show it (0)

Also not part of the verdict.

- none

## Places in the old job's code that the edge rows did not reach (0)

With one or more of these, a `match` becomes `not_proven`.

- none

## What it was tested on

Edge rows added: {'stg_products': 150, 'categories': 102}

Every input column got these values, one at a time, unless listed above as refused:

- any type: NULL
- text: only spaces, empty text, other case, space before, space after, two spaces inside, and near misses of a text the job's filter compares with
- numbers: 0, -7, -3000000000, 3000000000, 9999999999999999
- dates and times: 1900-02-28, 2100-02-28, 2028-02-29, 2026-12-31, 2027-01-01

Every table also got two equal rows, and two rows with the same key. Two odd values in one row, and
any other value, were not tried on purpose.

Wrong versions of the old job that the edge rows expose:

- empty values in a join: merge on category_code (empty never equals empty)
- empty values in a join: merge on category_code (rows with no partner are dropped)
- empty values in a group: groupby category_code (empty values form a group)

## Attempts of the automatic conversion

### 1. model: mismatch

```sql
WITH merged AS (
    SELECT 
        p.sku, 
        p.product_name, 
        p.category_code, 
        p.pack_size, 
        p.unit_cost_cents,
        c.category_name, 
        c.department
    FROM 
        stg_products p
    LEFT JOIN 
        categories c ON p.category_code = c.category_code
),
ranked AS (
    SELECT 
        *,
        ROW_NUMBER() OVER (ORDER BY sku) AS product_key,
        COUNT(sku) OVER (PARTITION BY category_code) AS category_size
    FROM 
        merged
)
SELECT 
    product_key, 
    sku, 
    product_name, 
    category_code, 
    category_name, 
    department, 
    category_size, 
    unit_cost_cents
FROM 
    ranked
ORDER BY 
    sku;
```

- normal data: match; rows 25 vs 25; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 176 vs 176; 0 missing, 0 extra, 8 changed; first difference (changed) in category_name: 'Uncategorised' vs None; expected row {'product_key': 83, 'sku': 'E44', 'product_name': 'E45', 'category_code': None, 'category_name': 'Uncategorised', 'department': 'Other', 'category_size': None, 'unit_cost_cents': 10400}, actual row {'product_key': 83, 'sku': 'E44', 'product_name': 'E45', 'category_code': None, 'category_name': None, 'department': None, 'category_size': 7, 'unit_cost_cents': 10400}

### 2. model: mismatch

```sql
WITH merged AS (
    SELECT 
        p.sku, 
        p.product_name, 
        p.category_code, 
        p.pack_size, 
        p.unit_cost_cents,
        c.category_name, 
        c.department
    FROM 
        stg_products p
    LEFT JOIN 
        categories c ON p.category_code = c.category_code
),
ranked AS (
    SELECT 
        *,
        ROW_NUMBER() OVER (ORDER BY sku) AS product_key,
        COUNT(sku) OVER (PARTITION BY category_code) AS category_size
    FROM 
        merged
)
SELECT 
    product_key, 
    sku, 
    product_name, 
    category_code, 
    category_name, 
    department, 
    category_size, 
    unit_cost_cents
FROM 
    ranked
WHERE 
    category_code IS NOT NULL
ORDER BY 
    sku;
```

- normal data: match; rows 25 vs 25; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 176 vs 169; 7 missing, 0 extra, 1 changed; first difference (missing); expected row {'product_key': 83, 'sku': 'E44', 'product_name': 'E45', 'category_code': None, 'category_name': 'Uncategorised', 'department': 'Other', 'category_size': None, 'unit_cost_cents': 10400}, actual row None

### 3. model: mismatch

```sql
WITH merged AS (
    SELECT 
        p.sku, 
        p.product_name, 
        p.category_code, 
        p.pack_size, 
        p.unit_cost_cents,
        c.category_name, 
        c.department
    FROM 
        stg_products p
    LEFT JOIN 
        categories c ON p.category_code = c.category_code
),
ranked AS (
    SELECT 
        *,
        ROW_NUMBER() OVER (ORDER BY sku) AS product_key,
        COUNT(sku) OVER (PARTITION BY category_code) AS category_size
    FROM 
        merged
)
SELECT 
    product_key, 
    sku, 
    product_name, 
    category_code, 
    category_name, 
    department, 
    category_size, 
    unit_cost_cents
FROM 
    ranked
ORDER BY 
    sku;
```

- normal data: match; rows 25 vs 25; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 176 vs 176; 0 missing, 0 extra, 8 changed; first difference (changed) in category_name: 'Uncategorised' vs None; expected row {'product_key': 83, 'sku': 'E44', 'product_name': 'E45', 'category_code': None, 'category_name': 'Uncategorised', 'department': 'Other', 'category_size': None, 'unit_cost_cents': 10400}, actual row {'product_key': 83, 'sku': 'E44', 'product_name': 'E45', 'category_code': None, 'category_name': None, 'department': None, 'category_size': 7, 'unit_cost_cents': 10400}

### 4. model: mismatch

```sql
WITH merged AS (
    SELECT 
        p.sku, 
        p.product_name, 
        p.category_code, 
        p.pack_size, 
        p.unit_cost_cents,
        c.category_name, 
        c.department
    FROM 
        stg_products p
    LEFT JOIN 
        categories c ON p.category_code = c.category_code
),
ranked AS (
    SELECT 
        *,
        ROW_NUMBER() OVER (ORDER BY sku) AS product_key,
        COUNT(sku) OVER (PARTITION BY category_code) AS category_size
    FROM 
        merged
)
SELECT 
    product_key, 
    sku, 
    product_name, 
    category_code, 
    category_name, 
    department, 
    category_size, 
    unit_cost_cents
FROM 
    ranked
WHERE 
    category_code IS NOT NULL
ORDER BY 
    sku;
```

- normal data: match; rows 25 vs 25; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 176 vs 169; 7 missing, 0 extra, 1 changed; first difference (missing); expected row {'product_key': 83, 'sku': 'E44', 'product_name': 'E45', 'category_code': None, 'category_name': 'Uncategorised', 'department': 'Other', 'category_size': None, 'unit_cost_cents': 10400}, actual row None

## What the model was given

Model `qwen2.5-coder:14b`, digest `9ec8897f747e246e970bc5cfdda85d22f1123dc2e3d34978a010a75968716849`, options `{"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 2000}`.

A fixed instruction, the old job's code, and the input tables' names and column types. A retry adds its own earlier query and one finding: column or type differences and the first differing row (old and new), which can come from the edge data, or the error message. It got no other rows, no saved output and no verdict. Every prompt and answer is in `reports/calls/dim_product.json`.
