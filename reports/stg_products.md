# stg_products: automatic mismatch, corrected match

- Old job: `legacy/sql/stg_products`
- Automatic conversion: `dbt/models/automatic/stg_products.sql`, by **model**, 4 attempts (3 model calls)
- Corrected version: `dbt/models/corrected/stg_products.sql`. Corrected with AI help, not yet reviewed by a person. What was wrong: rtrim also removed wide spaces, which merged SKUs that Postgres keeps apart; ß became ẞ; an empty load_id sorted last, not first.
- Reviewed by a person: no

## Verdict of the automatic conversion: mismatch

From the output of `dbt run`.

- normal data: match; rows 25 vs 25; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 452 vs 436; 18 missing, 2 extra, 36 changed; first difference (changed) in product_name: 'E29' vs 'E30'; expected row {'sku': 'E28', 'product_name': 'E29', 'category_code': 'SV', 'pack_size': 6, 'unit_cost_cents': 10400}, actual row {'sku': 'E28', 'product_name': 'E30', 'category_code': 'SV1', 'pack_size': 7, 'unit_cost_cents': 8914}

## Verdict of the corrected version: match

From the output of `dbt run`.

- normal data: match; rows 25 vs 25; 0 missing, 0 extra, 0 changed
- edge data: match; rows 452 vs 452; 0 missing, 0 extra, 0 changed

## Not tested: the old job refuses it (2)

On these rows the old job fails, changes its output types, or gives a result that depends on the
order of its input. So there is no right answer to compare with. They are not part of the verdict:
a `match` says nothing about them.

- products.pack_size, 0: the old job fails: DivisionByZero: division by zero
- products, two rows with the same sku and load_id: the old job's result depends on the order of its input rows

## Not tested: no input can show it (0)

Also not part of the verdict.

- none

## Places in the old job's code that the edge rows did not reach (0)

With one or more of these, a `match` becomes `not_proven`.

- none

## What it was tested on

Edge rows added: {'products': 512}

Every input column got these values, one at a time, unless listed above as refused:

- any type: NULL
- text: only spaces, empty text, other case, space before, space after, two spaces inside, and near misses of a text the job's filter compares with
- numbers: 0, -7, -3000000000, 3000000000, 9999999999999999
- dates and times: 1900-02-28, 2100-02-28, 2028-02-29, 2026-12-31, 2027-01-01

Every table also got two equal rows, and two rows with the same key. Two odd values in one row, and
any other value, were not tried on purpose.

Wrong versions of the old job that the edge rows expose:

- duplicate keys: SELECT DISTINCT ON (UPPER(RTRIM("products"."sku"))) (every copy is kept)
- empty sort order: ORDER BY "products"."load_id" DESC (empty values sort at the other end)
- duplicate keys: ORDER BY "products"."load_id" DESC (the other copy is kept)
- empty values in a group: one row per UPPER(RTRIM("products"."sku")) (the empty group is dropped)
- duplicate keys: UPPER(RTRIM("products"."sku")) (keys are compared before they are cleaned)
- upper or lower case: UPPER(RTRIM("products"."sku")) (no upper)
- upper or lower case: UPPER(RTRIM("products"."sku")) (only English letters change)
- upper or lower case: UPPER(RTRIM("products"."sku")) (DuckDB's letters)
- trailing spaces: RTRIM("products"."product_name") (no trim)
- trailing spaces: RTRIM("products"."product_name") (both ends)
- trailing spaces: RTRIM("products"."product_name") (tabs and newlines stripped too)
- trailing spaces: RTRIM("products"."product_name") (wide spaces stripped too)
- whole-number division: "products"."pack_cost_cents" / "products"."pack_size" (rounded, not cut off)
- whole-number division: "products"."pack_cost_cents" / "products"."pack_size" (rounded down, not toward zero)
- whole-number division: "products"."pack_cost_cents" / "products"."pack_size" (through floating point)
- trailing spaces: RTRIM("products"."sku") (no trim)
- trailing spaces: RTRIM("products"."sku") (both ends)
- trailing spaces: RTRIM("products"."sku") (tabs and newlines stripped too)
- trailing spaces: RTRIM("products"."sku") (wide spaces stripped too)

## Attempts of the automatic conversion

### 1. sqlglot: mismatch

```sql
/* One row per cleaned SKU, last load wins. Unit cost is whole-number division. */
SELECT DISTINCT ON (UPPER(RTRIM("products"."sku")))
  UPPER(RTRIM("products"."sku")) AS "sku",
  RTRIM("products"."product_name") AS "product_name",
  "products"."category_code" AS "category_code",
  "products"."pack_size" AS "pack_size",
  CAST(TRUNC("products"."pack_cost_cents" / "products"."pack_size") AS BIGINT) AS "unit_cost_cents"
FROM "products" AS "products"
ORDER BY
  UPPER(RTRIM("products"."sku")),
  "products"."load_id" DESC NULLS FIRST
```

- normal data: match; rows 25 vs 25; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 452 vs 436; 18 missing, 2 extra, 41 changed; first difference (changed) in unit_cost_cents: 9218128684590511 vs 9218128684590512; expected row {'sku': 'E1274', 'product_name': 'E1276', 'category_code': 'SV', 'pack_size': 7, 'unit_cost_cents': 9218128684590511}, actual row {'sku': 'E1274', 'product_name': 'E1276', 'category_code': 'SV', 'pack_size': 7, 'unit_cost_cents': 9218128684590512}

### 2. model: mismatch

```sql
/* One row per cleaned SKU, last load wins. Unit cost is whole-number division. */
SELECT DISTINCT ON (UPPER(RTRIM("products"."sku")))
  UPPER(RTRIM("products"."sku")) AS "sku",
  RTRIM("products"."product_name") AS "product_name",
  "products"."category_code" AS "category_code",
  "products"."pack_size" AS "pack_size",
  CAST("products"."pack_cost_cents" // "products"."pack_size" AS BIGINT) AS "unit_cost_cents"
FROM "products" AS "products"
ORDER BY
  UPPER(RTRIM("products"."sku")),
  "products"."load_id" DESC NULLS FIRST
```

- normal data: match; rows 25 vs 25; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 452 vs 436; 18 missing, 2 extra, 32 changed; first difference (changed) in product_name: 'E674' vs 'E676'; expected row {'sku': 'E672', 'product_name': 'E674', 'category_code': 'SV', 'pack_size': 6, 'unit_cost_cents': 10400}, actual row {'sku': 'E672', 'product_name': 'E676', 'category_code': 'SV1', 'pack_size': 7, 'unit_cost_cents': 8914}

### 3. model: mismatch

```sql
/* One row per cleaned SKU, last load wins. Unit cost is whole-number division. */
SELECT DISTINCT ON (UPPER(RTRIM("products"."sku")))
  UPPER(RTRIM("products"."sku")) AS "sku",
  RTRIM("products"."product_name") AS "product_name",
  "products"."category_code" AS "category_code",
  "products"."pack_size" AS "pack_size",
  CAST("products"."pack_cost_cents" // "products"."pack_size" AS BIGINT) AS "unit_cost_cents"
FROM "products" AS "products"
ORDER BY
  UPPER(RTRIM("products"."sku")),
  "products"."load_id" DESC
```

- normal data: match; rows 25 vs 25; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 452 vs 436; 18 missing, 2 extra, 36 changed; first difference (changed) in product_name: 'E29' vs 'E30'; expected row {'sku': 'E28', 'product_name': 'E29', 'category_code': 'SV', 'pack_size': 6, 'unit_cost_cents': 10400}, actual row {'sku': 'E28', 'product_name': 'E30', 'category_code': 'SV1', 'pack_size': 7, 'unit_cost_cents': 8914}

### 4. model: mismatch

```sql
/* One row per cleaned SKU, last load wins. Unit cost is whole-number division. */
SELECT DISTINCT ON (UPPER(RTRIM("products"."sku")))
  UPPER(RTRIM("products"."sku")) AS "sku",
  RTRIM("products"."product_name") AS "product_name",
  "products"."category_code" AS "category_code",
  "products"."pack_size" AS "pack_size",
  CAST("products"."pack_cost_cents" // "products"."pack_size" AS BIGINT) AS "unit_cost_cents"
FROM "products" AS "products"
ORDER BY
  UPPER(RTRIM("products"."sku")),
  "products"."load_id" DESC
```

- normal data: match; rows 25 vs 25; 0 missing, 0 extra, 0 changed
- edge data: mismatch; rows 452 vs 436; 18 missing, 2 extra, 36 changed; first difference (changed) in product_name: 'E29' vs 'E30'; expected row {'sku': 'E28', 'product_name': 'E29', 'category_code': 'SV', 'pack_size': 6, 'unit_cost_cents': 10400}, actual row {'sku': 'E28', 'product_name': 'E30', 'category_code': 'SV1', 'pack_size': 7, 'unit_cost_cents': 8914}

## What the model was given

Model `qwen2.5-coder:14b`, digest `9ec8897f747e246e970bc5cfdda85d22f1123dc2e3d34978a010a75968716849`, options `{"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 2000}`.

A fixed instruction, the old job's code, and the input tables' names and column types. A retry adds its own earlier query and one finding: column or type differences and the first differing row (old and new), which can come from the edge data, or the error message. It got no other rows, no saved output and no verdict. Every prompt and answer is in `reports/calls/stg_products.json`.
