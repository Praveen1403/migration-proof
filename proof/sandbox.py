"""Run one untrusted SELECT in DuckDB: a child process with no files, no network and hard limits.

The parent checks the text before anything runs: a single query that reads only the given tables
and calls only known functions. It kills the child when it takes too long. The child stops itself
when it uses too much memory.
"""

import json
import os
import pickle
import resource
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import duckdb
import pyarrow as pa
import sqlglot
from sqlglot import exp
from sqlglot.tokens import TokenType

ROOT = Path(__file__).resolve().parents[1]
SECONDS, MEMORY_MB, PROCESS_MB, MAX_ROWS = 20, 512, 1500, 100_000
LOCKED = {"enable_external_access": False, "autoinstall_known_extensions": False,
          "autoload_known_extensions": False, "allow_community_extensions": False,
          "python_enable_replacements": False, "threads": 1,
          "memory_limit": f"{MEMORY_MB}MB", "max_temp_directory_size": "0MB"}

# An allow-list, because DuckDB has functions that read files, run text as SQL or tell a query
# where it runs, and each version adds more. Operators such as + and || are always allowed.
FUNCTIONS = set("""
abs acos any_value arg_max arg_min array_agg array_extract array_slice ascii asin atan atan2 avg
bit_and bit_or bit_xor bool_and bool_or cbrt ceil ceiling chr coalesce concat concat_ws contains
corr cos cot count count_if count_star cume_dist date_add date_diff date_part date_sub date_trunc
datediff datepart datesub datetrunc day dayname dayofmonth dayofweek dayofyear degrees dense_rank
divide ends_with epoch epoch_ms epoch_ns epoch_us even exp fdiv first first_value floor fmod format
gcd greatest hash hour if ifnull initcap instr isfinite isinf isnan isodow isoyear lag last last_day
last_value lcase lcm lead least left len length levenshtein list list_aggregate list_contains
list_distinct list_element list_extract list_filter list_sort list_sum list_transform list_value ln
log log10 log2 lower lpad ltrim make_date make_time make_timestamp make_timestamptz max max_by md5
mean median min min_by minute mod mode month monthname multiply nfc_normalize nth_value ntile nullif
nvl ord percent_rank pi position pow power prefix printf product quantile quantile_cont
quantile_disc quarter radians range rank regexp_extract regexp_extract_all regexp_full_match
regexp_matches regexp_replace regexp_split_to_array repeat replace reverse right round round_even
roundbankers row row_number rpad rtrim second sign sin split split_part sqrt starts_with stddev
stddev_pop stddev_samp strftime string_agg string_split string_to_array strip_accents strlen
strpos strptime struct_extract struct_pack substr substring subtract suffix sum tan time_bucket
timezone to_days to_hours to_minutes to_months to_seconds to_timestamp to_weeks to_years translate
trim trunc try_strptime typeof ucase unicode unnest upper var_pop var_samp variance week weekday
weekofyear xor year generate_series add group_concat listagg bool_xor
""".split())
SYSTEM_VIEWS = ("duckdb_", "pragma_", "sqlite_", "pg_")


class Rejected(Exception):
    """The text is not one plain query, so it was never run."""


class Failed(Exception):
    """The query was run and gave no result."""


def check_names(query, tables):
    """Reject a table that was not given, and a function that is not in FUNCTIONS."""
    # DuckDB's own parser, so nothing can be read one way here and another way when it runs
    with duckdb.connect() as db:
        tree = json.loads(db.execute("SELECT json_serialize_sql(?)", [query]).fetchone()[0])
    if tree["error"]:
        raise Rejected("cannot be parsed")
    allowed, found, todo = {t.lower() for t in tables}, [], [tree]
    while todo:
        node = todo.pop()
        if isinstance(node, dict):
            for entry in node.get("cte_map", {}).get("map", ()):
                allowed.add(entry["key"].lower())
            if node.get("type") == "BASE_TABLE":
                place = node["catalog_name"] or node["schema_name"]
                found.append((place, node["table_name"].lower()))
            elif node.get("type") == "SHOW_REF":
                raise Rejected("DESCRIBE, SHOW and SUMMARIZE are not allowed")
            name = str(node.get("function_name", "")).lower()
            if name not in FUNCTIONS and any(c.isalpha() for c in name):
                raise Rejected(f"function {name} is not allowed")
            if node.get("schema") or node.get("catalog"):
                raise Rejected("a schema or database name is not allowed")
        todo += node.values() if isinstance(node, dict) else node if isinstance(node, list) else ()
    for place, name in found:
        if place or name not in allowed or name.startswith(SYSTEM_VIEWS):
            raise Rejected(f"table {name} is not one of the inputs")


def check(text, tables):
    """The query without its closing semicolon, or Rejected. `tables` are the names it may read."""
    # dbt reads a model as a Jinja template first, which can do far more than SQL
    if any(mark in text for mark in ("{{", "{%", "{#")):
        raise Rejected("Jinja syntax is not allowed")
    try:
        statements = duckdb.extract_statements(text)
        if len(statements) != 1:
            raise Rejected(f"{len(statements)} statements, not one")
        if statements[0].type != duckdb.StatementType.SELECT:
            raise Rejected(f"a {statements[0].type.name} statement, not SELECT")
        query = statements[0].query.strip()
        # cut the closing semicolon and any comment after it: dbt puts the query inside brackets
        for token in reversed(sqlglot.tokenize(query, read="duckdb")):
            if token.token_type != TokenType.SEMICOLON:
                break
            query = query[:token.start]
        # DuckDB also calls DESCRIBE, SHOW and some PRAGMAs "SELECT"
        if not isinstance(sqlglot.parse_one(query, read="duckdb"), exp.Query):
            raise Rejected("not a SELECT query")
        check_names(query, tables)
    except (duckdb.Error, sqlglot.errors.SqlglotError) as e:
        raise Rejected(f"cannot be parsed: {type(e).__name__}") from e
    return query


def run(text, inputs, seconds=SECONDS):
    """`inputs` is {table name: pyarrow Table}. Returns the result of the query as a Table."""
    query = check(text, inputs)
    with tempfile.TemporaryDirectory() as folder:
        try:
            child = subprocess.run(
                [sys.executable, "-m", "proof.sandbox"], cwd=folder, capture_output=True,
                input=pickle.dumps((query, inputs)), timeout=seconds,
                env={"PYTHONPATH": str(ROOT)}, check=False)
        except subprocess.TimeoutExpired:
            raise Failed(f"stopped after {seconds} seconds") from None
    if child.returncode:
        raise Failed("stopped: too much memory" if child.returncode == 77
                     else f"the query process ended with code {child.returncode}")
    ok, value = pickle.loads(child.stdout)  # noqa: S301 - written by our own child
    if not ok:
        raise Failed(value)
    return value


def memory_used():
    if sys.platform == "darwin":
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # on Linux ru_maxrss can start at the peak of the parent process
    return int(Path("/proc/self/statm").read_text().split()[1]) * resource.getpagesize()


def watch_memory():
    while memory_used() < PROCESS_MB * 2**20:
        time.sleep(0.02)
    os._exit(77)


def child():
    query, inputs = pickle.loads(sys.stdin.buffer.read())  # noqa: S301 - from the parent
    threading.Thread(target=watch_memory, daemon=True).start()
    with duckdb.connect(config=LOCKED) as db:
        db.execute("SET TimeZone = 'UTC'")  # not accepted by connect() before ICU is loaded
        db.execute("SET lock_configuration = true")
        def result(tables):
            for name, table in tables.items():
                db.register(name, table)
            return db.execute(query).to_arrow_table()

        try:
            # First on one row of empty values: these errors quote the query only, so they are
            # safe to show. With no row at all, DuckDB skips some of the work and its errors.
            result({name: pa.table([pa.nulls(1, f.type) for f in table.schema], schema=table.schema)
                    for name, table in inputs.items()})
        except duckdb.Error as e:
            answer = False, f"{type(e).__name__}: {e}"
        else:
            try:
                answer = True, result(inputs)
            except duckdb.Error as e:  # the message may quote data rows, so only its type
                answer = False, f"{type(e).__name__} while reading the rows"
        if answer[0] and answer[1].num_rows > MAX_ROWS:
            answer = False, f"more than {MAX_ROWS} rows"
    sys.stdout.buffer.write(pickle.dumps(answer))


if __name__ == "__main__":
    child()
