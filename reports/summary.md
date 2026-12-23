# Verdicts

| Job | Automatic conversion | Corrected version | Converted by | Attempts | Model calls | Not tested |
|---|---|---|---|---|---|---|
| [stg_customers](stg_customers.md) | mismatch | match | model | 4 | 3 | 1 |
| [stg_products](stg_products.md) | mismatch | match | model | 4 | 3 | 2 |
| [stg_orders](stg_orders.md) | mismatch | match | model | 4 | 4 | 4 |
| [stg_order_lines](stg_order_lines.md) | mismatch | match | model | 4 | 4 | 5 |
| [stg_coupons](stg_coupons.md) | mismatch | match | model | 4 | 3 | 0 |
| [dim_customer](dim_customer.md) | mismatch | match | model | 4 | 4 | 3 |
| [dim_product](dim_product.md) | mismatch | match | model | 4 | 4 | 4 |
| [dim_date](dim_date.md) | match | match | model | 2 | 1 | 0 |
| [stg_order_charges](stg_order_charges.md) | mismatch | match | model | 4 | 4 | 6 |
| [fact_sales](fact_sales.md) | mismatch | match | model | 4 | 3 | 3 |

The corrected versions are the final models. Corrected with AI help, not yet reviewed by a person. Both columns come from the same proof.

## What was wrong in the automatic conversion, and is corrected

- stg_customers: the country's letter ß became ẞ, which Postgres does not do.
- stg_products: rtrim also removed wide spaces, which merged SKUs that Postgres keeps apart; ß became ẞ; an empty load_id sorted last, not first.
- stg_orders: billing_date was a month after the order, not the month end; orders without a status were dropped; other blanks than spaces were kept.
- stg_order_lines: a line with no updated_at counted as the newest, not the oldest; other blanks than spaces were kept.
- stg_coupons: rtrim also removed wide spaces, which merged codes that Postgres keeps apart; ß became ẞ.
- dim_customer: customers with no country got 'Unknown', not the region of the empty lookup row.
- dim_product: products with no category were dropped.
- dim_date: nothing, the automatic version is used
- stg_order_charges: halves were rounded away from zero, not to the even number as numpy does.
- fact_sales: the discount was rounded, not cut off, and divided as a double, which loses the last digits of very large amounts.

## Not tested

A `match` says nothing about these: the old job refuses such rows, or no input can show the difference. Each report says what was tried.

### stg_customers

- customers, two rows with the same customer_id and load_id: the old job's result depends on the order of its input rows

### stg_products

- products.pack_size, 0: the old job fails: DivisionByZero: division by zero
- products, two rows with the same sku and load_id: the old job's result depends on the order of its input rows

### stg_orders

- orders.order_id, NULL: the old job's output types change: order_id from int64 to double
- orders.customer_id, NULL: the old job's output types change: customer_id from int64 to double
- orders.shipping_cents, NULL: the old job's output types change: shipping_cents from int64 to double
- upper or lower case: df["status"].str.strip().str.lower(): non-English letters can't change a comparison with 'cancelled'

### stg_order_lines

- order_lines.order_id, NULL: the old job's output types change: order_id from int64 to double
- order_lines.line_no, NULL: the old job's output types change: line_no from int64 to double
- order_lines.qty, NULL: the old job's output types change: qty from int64 to double
- order_lines.unit_price_cents, NULL: the old job's output types change: unit_price_cents from int64 to double
- order_lines, two rows with the same order_id and line_no and load_id: the old job's result depends on the order of its input rows

### dim_customer

- stg_customers.customer_id, NULL: the old job's output types change: customer_id from int64 to double
- stg_customers, two rows with the same country_code and customer_id: the old job's result depends on the order of its input rows
- countries, two rows with the same country_code: the old job's result depends on the order of its input rows

### dim_product

- stg_products.unit_cost_cents, NULL: the old job's output types change: unit_cost_cents from int64 to double
- stg_products, two rows with the same category_code and sku: the old job's result depends on the order of its input rows
- categories, two rows with the same category_code: the old job's result depends on the order of its input rows
- categories, two rows with the same category_code and category_name: the old job's result depends on the order of its input rows

### stg_order_charges

- stg_order_lines.order_id, NULL: the old job fails: IntCastingNaNError: Cannot convert non-finite values (NA or inf) to integer. Replace or remove non-finite values or cast to an integer type that supports these values (e.g. 'Int64')
- stg_order_lines.line_no, NULL: the old job's output types change: line_no from int64 to double
- stg_orders.order_id, NULL: the old job fails: IntCastingNaNError: Cannot convert non-finite values (NA or inf) to integer. Replace or remove non-finite values or cast to an integer type that supports these values (e.g. 'Int64')
- stg_orders.shipping_cents, NULL: the old job fails: IntCastingNaNError: Cannot convert non-finite values (NA or inf) to integer. Replace or remove non-finite values or cast to an integer type that supports these values (e.g. 'Int64')
- empty values in a join: merge on order_id (empty never equals empty): the old job fails on such rows: IntCastingNaNError: Cannot convert non-finite values (NA or inf) to integer. Replace or remove non-finite values or cast to an integer type that supports these values (e.g. 'Int64')
- empty values in a group: groupby order_id (empty values form a group): the old job fails on such rows: IntCastingNaNError: Cannot convert non-finite values (NA or inf) to integer. Replace or remove non-finite values or cast to an integer type that supports these values (e.g. 'Int64')

### fact_sales

- stg_order_lines.qty, 9999999999999999: the old job fails: NumericValueOutOfRange: bigint out of range
- stg_coupons.percent_off, 9999999999999999: the old job fails: NumericValueOutOfRange: bigint out of range
- empty values in a join: "s"."order_id" = "l"."order_id": another inner join already drops rows with an empty order_id
