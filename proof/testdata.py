"""Build edge-case rows from an old job, and prove that the job's result depends on them.

The job's code gives a list of `Change`s: small, wrong versions of the job, such as the same
SQL without one rtrim. Edge rows are added to the normal rows until the old job and each wrong
version give different rows. That difference is the proof that the rows really reach that place
in the code: a migration with that mistake can't match. Anything else is `not_covered`.

A migration can also be wrong about something its job never mentions. So every input column also
gets each value in `odd_values`, and every table a repeated row. What the old job refuses is listed
in `not_tested`.
"""

import ast
import datetime as dt
import random
import string
import tempfile
from dataclasses import dataclass, field
from functools import cache
from itertools import combinations
from pathlib import Path
from zoneinfo import ZoneInfo

import duckdb
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import pyarrow.types as pt
import sqlglot
from sqlglot import exp
from sqlglot.optimizer.annotate_types import annotate_types
from sqlglot.optimizer.qualify import qualify

from legacy.run import (EXPECTED_DIR, JOBS, PG_TYPES, ROOT, SEED_DIR, connect, run_pandas,
                        run_sql)
from proof.compare import compare

DIVISION, ROUNDING = "whole-number division", "rounding of halves"
EMPTY_JOIN, EMPTY_GROUP, EMPTY_FILTER = (
    "empty values in a join", "empty values in a group", "empty values in a filter")
EMPTY_SORT, DUPLICATES = "empty sort order", "duplicate keys"
ZONE, MONTH_END = "time zone", "month end"
SPACES, CASE = "trailing spaces", "upper or lower case"
MAX_TRIES = 5
FAILS = "the old job fails: "
NOON = dt.time(12, tzinfo=dt.UTC)
MONTH_ENDS = [dt.date(2026, 2, 28), dt.date(2028, 2, 29), dt.date(2026, 12, 31),
              dt.date(2026, 3, 1)]
# Python strips all of these. Postgres trim strips none of them, DuckDB trim only the wide spaces.
BLANKS = "".join(c for c in map(chr, range(0x3001)) if c.isspace() and c != " ")
ASCII_BLANKS = " \t\n\r\x0b\x0c"
LETTERS = "\u00e9\u00df\u0130\u03a3\u0416"  # everyday letters that are not English
# Tried in every input column, whatever the job does with it. The names are used in the report.
# Both of the first two can clean up to the same key, where the last row often wins. Only the last
# one is then really tested, and `<> ''` is the more likely mistake.
ODD_TEXT = {"only spaces": lambda v: "   ", "empty text": lambda v: "", "other case": str.swapcase,
            "space before": " {}".format, "space after": "{} ".format,
            "two spaces inside": lambda v: f"{v[:1]}  {v[1:]}"}
ODD_NUMBERS = (0, -7, -3_000_000_000, 3_000_000_000, 9_999_999_999_999_999)
ODD_DAYS = (dt.date(1900, 2, 28), dt.date(2100, 2, 28), dt.date(2028, 2, 29),
            dt.date(2026, 12, 31), dt.date(2027, 1, 1))
EVERY_CHAR = "SELECT chr(i::int) AS c FROM generate_series(1, 1114111) g(i) " \
    "WHERE i NOT BETWEEN 55296 AND 57343"


def odd_values(kind, literals=()):
    """{name: function from an ordinary value to an odd one} for an Arrow type."""
    odd = {"NULL": lambda v: None}
    if pt.is_string(kind):
        near = [m for text in map(str, literals) for m in (
            *(text[:i] + text[i + 1:] for i in range(len(text))), f"{text}x", f"x{text}")]
        odd |= ODD_TEXT | {repr(m): lambda v, m=m: m for m in near}
    elif pt.is_integer(kind):
        odd |= {str(n): lambda v, n=n: n for n in ODD_NUMBERS if abs(n) < 2 ** (kind.bit_width - 1)}
    elif pt.is_floating(kind):
        odd |= {str(n): lambda v, n=n: float(n) for n in (*ODD_NUMBERS, -7.5)}
    elif pt.is_boolean(kind):
        odd |= {str(b): lambda v, b=b: b for b in (True, False)}
    elif pt.is_date32(kind) or pt.is_timestamp(kind):
        stamp = pt.is_timestamp(kind)
        odd |= {str(d): lambda v, d=d: dt.datetime.combine(d, NOON) if stamp else d
                for d in ODD_DAYS}
    return odd


@cache
def case_differences(kind):
    """{"upper": {letter: (old engine, DuckDB)}, "lower": ...} wherever the two disagree."""
    with duckdb.connect() as db:
        chars, upper, lower = zip(*db.execute(
            f"SELECT c, upper(c), lower(c) FROM ({EVERY_CHAR})").fetchall())
    if kind == "pandas":
        series = pd.Series(chars)
        old = {"upper": series.str.upper(), "lower": series.str.lower()}
    else:
        with connect() as conn:
            rows = conn.execute(f"SELECT upper(c), lower(c) FROM ({EVERY_CHAR}) s").fetchall()
        old = dict(zip(("upper", "lower"), zip(*rows)))
    return {name: {c: (a, b) for c, a, b in zip(chars, old[name], new) if a != b}
            for name, new in (("upper", upper), ("lower", lower))}


def as_duckdb(kind, how):
    """(from, to): translate() arguments that turn the old engine's letters into DuckDB's."""
    pairs = dict(case_differences(kind)[how].values())
    return "".join(pairs), "".join(pairs.values())


@dataclass(frozen=True)
class EdgeData:
    inputs: dict  # table name -> the normal rows, then the edge rows; see `World.build`
    edge_rows: dict  # table name -> how many rows were added
    covered: tuple  # each wrong version that these rows expose
    not_covered: tuple  # goes into Result.not_covered
    impossible: tuple  # edge cases that no input can test, with the reason
    not_tested: tuple = ()  # odd values and repeated rows that the old job refuses, with the reason


@dataclass
class Change:
    """One wrong version of the job. `versions` are the same mistake: the first that runs counts."""
    label: str
    versions: tuple
    recipes: tuple = ()  # rows that should expose it, see `World`


@dataclass
class Plan:
    """What the job's code says. A column is (table, name)."""
    text: str = ""  # the job as parsed and written back, the base of every wrong version
    root: str = ""
    joins: list = field(default_factory=list)  # (left column, right column, is it a left join)
    keys: set = field(default_factory=set)  # columns that rows are grouped or deduplicated by
    changes: list = field(default_factory=list)
    unknown: list = field(default_factory=list)
    impossible: list = field(default_factory=list)
    literals: dict = field(default_factory=dict)  # column -> texts it is compared with

    def add(self, edge, wrong, code, versions, *recipes):
        code = " ".join(code.split())
        versions = (versions,) if isinstance(versions, str) else tuple(versions)
        self.changes.append(Change(f"{edge}: {code} ({wrong})", versions, recipes))


# Postgres SQL, through sqlglot. Any node or argument not listed here is reported, never guessed.
KNOWN_SQL = {name: set(args.split()) for name, args in {
    "Add": "this expression", "Alias": "this alias", "And": "this expression",
    "AtTimeZone": "this zone", "CTE": "this alias", "Cast": "this to",
    "Coalesce": "this expressions", "Column": "this table", "Count": "this big_int",
    "DataType": "this", "Distinct": "on", "Div": "this expression typed", "EQ": "this expression",
    "Extract": "this expression", "From": "this", "Group": "expressions",
    "Identifier": "this quoted", "Interval": "this unit", "Join": "this on side kind",
    "Literal": "this is_string", "Lower": "this", "Mul": "this expression", "Null": "",
    "Order": "expressions", "Ordered": "this desc nulls_first", "Paren": "this", "Round": "this",
    "Select": "distinct expressions from_ group joins order with_", "Star": "",
    "Sub": "this expression", "Sum": "this", "Table": "this alias", "TableAlias": "this",
    "TimestampTrunc": "this unit", "Trim": "this position", "Tuple": "expressions",
    "Upper": "this", "Var": "this", "With": "expressions"}.items()}
WHOLE = {exp.DType.BIGINT, exp.DType.INT, exp.DType.SMALLINT}


def pg(node):
    return node.sql("postgres", comments=False)


def read_sql(text, schemas):
    types = {t: {f.name: PG_TYPES[f.type] for f in s} for t, s in schemas.items()}
    try:
        tree = annotate_types(
            qualify(sqlglot.parse_one(text, read="postgres"), schema=types, dialect="postgres"),
            schema=types, dialect="postgres")
    except sqlglot.errors.SqlglotError as e:
        return Plan(unknown=[f"not understood: {str(e).splitlines()[0]}"])
    plan, ctes = Plan(text=pg(tree)), {c.alias: c.this for c in tree.find_all(exp.CTE)}

    def swapped(node, new):
        """The job with this node replaced. If it must equal a copy elsewhere, all copies change."""
        def replace(match):
            return pg(tree.transform(lambda n: sqlglot.parse_one(new, read="postgres")
                                     if match(n) else n))
        node.meta["swap"] = True
        texts = (replace(lambda n: n.meta.get("swap")), replace(lambda n: n == node))
        node.meta.pop("swap")
        return texts

    def sources(node):
        """The input columns behind an expression."""
        found = set()
        for column in node.find_all(exp.Column):
            select = column.find_ancestor(exp.Select)
            tables = {t.alias_or_name: t.name for t in select.find_all(exp.Table)
                      if t.find_ancestor(exp.Select) is select}
            table = tables.get(column.table)
            if table in schemas:
                found.add((table, column.name))
            else:  # a column of a CTE, or an output name used in ORDER BY
                for p in (ctes[table] if table else select).selects:
                    if p.alias_or_name == column.name and column.find_ancestor(exp.Alias) is not p:
                        found |= sources(p)
        return found

    def unknown(node, why=""):
        plan.unknown.append(f"not understood: {pg(node) or type(node).__name__}{why}")

    for node in tree.walk():
        name, used = type(node).__name__, {k for k, v in node.args.items() if v}
        if not used <= KNOWN_SQL.get(name, set()) or name not in KNOWN_SQL:
            unknown(node, f" [{name}]")
    if plan.unknown:
        return plan  # rows for half a job could be misleading

    tables = [t.name for t in tree.find_all(exp.Table) if t.name in schemas]
    roots = [f.this.name for f in tree.find_all(exp.From) if f.this.name in schemas]
    if len(roots) != 1 or len(set(tables)) != len(tables):
        unknown(tree, " [one main table, and each table once]")
        return plan
    plan.root = roots[0]

    for join in tree.find_all(exp.Join):
        on = join.args.get("on")
        pairs = list(on.flatten()) if isinstance(on, exp.And) else [on]
        if (join.args.get("side") not in (None, "", "LEFT") or join.args.get("kind") not in
                (None, "", "INNER") or not all(
                    isinstance(p, exp.EQ) and isinstance(p.this, exp.Column)
                    and isinstance(p.expression, exp.Column) for p in pairs)):
            unknown(join)
            continue
        left = join.args.get("side") == "LEFT"
        for pair in pairs:
            a, b = sorted((min(sources(p)) for p in (pair.this, pair.expression)),
                          key=lambda c: c[0] == join.this.name)
            plan.joins.append((a, b, left, pair))
        if left:
            wrong = join.copy()
            wrong.set("side", None)
            # a join can't be parsed alone, so change it in place
            join.set("side", None)
            text = pg(tree)
            join.set("side", "LEFT")
            plan.add(EMPTY_JOIN, "rows with no partner are dropped", pg(join), text,
                     ("no partner", join.this.name))
    never_empty = {(c, pair) for a, b, left, pair in plan.joins if not left for c in (a, b)}
    for a, b, _, pair in plan.joins:
        dropped = [c for c, other in never_empty if c in (a, b) and other is not pair]
        if dropped:
            plan.impossible.append(f"{EMPTY_JOIN}: {pg(pair)}: another inner join already "
                                   f"drops rows with an empty {dropped[0][1]}")
        else:
            plan.add(EMPTY_JOIN, "empty equals empty", pg(pair), swapped(
                pair, f"{pg(pair.this)} IS NOT DISTINCT FROM {pg(pair.expression)}"),
                ("empty", (a, b)))
    plan.joins = [j[:3] for j in plan.joins]

    for select in tree.find_all(exp.Select):
        distinct, group = select.args.get("distinct"), select.args.get("group")
        keys = group.expressions if group else []
        if distinct and group:
            unknown(select, " [DISTINCT together with GROUP BY]")
        elif distinct:
            select.set("distinct", None)
            wrong = pg(tree)
            select.set("distinct", distinct)
            on = distinct.args.get("on")
            keys = on.expressions if on else [
                e.this for e in select.selects if isinstance(e.unalias(), exp.Column)]
            columns = {c for e in keys for c in sources(e)}
            order = select.args.get("order")
            terms = order.expressions if order else []
            rest = [t for t in terms if t.this not in keys] if on else []
            by = tuple(min(sources(t.this)) for t in rest)
            recipes = [("pair", by, c, kind) for c in by for kind in ("empty", "value")]
            plan.add(DUPLICATES, "every copy is kept", f"SELECT {pg(distinct)}".strip(), wrong,
                     *recipes, ("same", tuple(sorted(columns))))
            if on and not rest:
                unknown(select, " [the row kept depends on input order]")
            for i, term in enumerate(rest):
                desc, first = bool(term.args.get("desc")), bool(term.args.get("nulls_first"))
                code = f"ORDER BY {pg(term.this)}{' DESC' if desc else ''}"
                for edge, wrong, d, f, kind in (
                        (EMPTY_SORT, "empty values sort at the other end", desc, not first,
                         "empty"),
                        (DUPLICATES, "the other copy is kept", not desc, first, "value")):
                    old = dict(term.args)
                    term.set("desc", d)
                    term.set("nulls_first", f)
                    plan.add(edge, wrong, code, pg(tree), ("pair", by, by[i], kind))
                    term.set("desc", old.get("desc"))
                    term.set("nulls_first", old.get("nulls_first"))
                if i < len(rest) - 1:
                    order.set("expressions", [t for t in terms if t is not term])
                    plan.add(DUPLICATES, "this sort column is ignored", code, pg(tree),
                             ("pair", by, by[i], "value"))
                    order.set("expressions", terms)
        for key in keys:
            plan.keys |= sources(key)
            select.where(exp.Not(this=exp.Is(this=key.copy(), expression=exp.Null())), copy=False)
            plan.add(EMPTY_GROUP, "the empty group is dropped", f"one row per {pg(key)}", pg(tree),
                     ("empty", tuple(sorted(sources(key)))))
            select.set("where", None)
            if not isinstance(key, exp.Column) and len(columns := sources(key)) == 1:
                raw = pg(next(key.find_all(exp.Column)))
                holder = select.copy()
                for part in ("distinct", "group", "order"):
                    if holder.args.get(part):
                        holder.args[part].transform(
                            lambda n: sqlglot.parse_one(raw, read="postgres") if n == key else n,
                            copy=False)
                text = pg(holder) if select is tree else pg(
                    tree.transform(lambda n: holder if n is select else n))
                plan.add(DUPLICATES, "keys are compared before they are cleaned", pg(key), text,
                         ("text", min(columns)))

    grouped = bool(tree.find(exp.Group))
    for node in tree.find_all(exp.Expression):
        inner = node.this.unnest() if isinstance(node.this, exp.Expression) else None
        columns = tuple(sorted(sources(node)))
        texts = [("text", c) for c in columns]
        if isinstance(node, exp.Div):
            kinds = {node.this.type.this, node.expression.type.this}
            if kinds <= WHOLE:
                plan.add(DIVISION, "rounded, not cut off", pg(node), swapped(
                    node, f"(round({pg(node.this)}::numeric / {pg(node.expression)})::"
                          f"{pg(node.type)})"), ("numbers", columns, grouped))
                plan.add(DIVISION, "rounded down, not toward zero", pg(node), swapped(
                    node, f"(floor({pg(node.this)}::numeric / {pg(node.expression)}))::"
                          f"{pg(node.type)}"), ("numbers", columns, grouped))
                plan.add(DIVISION, "through floating point", pg(node), swapped(
                    node, f"trunc({pg(node.this)}::double precision / {pg(node.expression)})::"
                          f"{pg(node.type)}"), *[("large", columns, c, grouped) for c in columns])
            else:
                unknown(node, " [division that is not between whole numbers]")
        elif isinstance(node, exp.Round):
            # In Postgres, numeric rounds halves away from zero, and double precision to even.
            double = any(n.type.this == exp.DType.DOUBLE
                         for n in node.find_all(exp.Column, exp.Cast))
            plan.add(ROUNDING, "away from zero" if double else "to even", pg(node), swapped(
                node, f"round({pg(node.this)}::{'numeric' if double else 'double precision'})"),
                ("numbers", columns, grouped))
            if not double:
                plan.add(ROUNDING, "halves go up, also below zero", pg(node), swapped(
                    node, f"floor(({pg(node.this)})::numeric + 0.5)"),
                    ("numbers", columns, grouped))
        elif isinstance(node, (exp.Upper, exp.Lower)):
            plan.add(CASE, f"no {node.key}", pg(node), swapped(node, pg(node.this)), *texts)
            english = [string.ascii_lowercase, string.ascii_uppercase]
            a, b = english if node.key == "upper" else english[::-1]
            plan.add(CASE, "only English letters change", pg(node), swapped(
                node, f"translate({pg(node.this)}, '{a}', '{b}')"), *texts)
            a, b = as_duckdb("sql", node.key)
            if a:
                plan.add(CASE, "DuckDB's letters", pg(node), swapped(
                    node, f"translate({pg(node)}, '{a}', '{b}')"), *texts)
        elif isinstance(node, exp.Trim):
            x, side = pg(node.this), node.args.get("position") or "BOTH"
            wrong = {"no trim": x, "both ends": f"trim({x})", "only the start": f"ltrim({x})",
                     "only the end": f"rtrim({x})"}
            wrong.pop({"BOTH": "both ends", "LEADING": "only the start",
                       "TRAILING": "only the end"}[side])
            if side != "BOTH":
                wrong.pop("only the start" if side == "TRAILING" else "only the end")
            strip = {"BOTH": "btrim", "LEADING": "ltrim", "TRAILING": "rtrim"}[side]
            for what, blanks in (("tabs and newlines stripped too", "\t\n\r\x0b\x0c"),
                                 ("wide spaces stripped too", "\xa0\u2003\u3000")):
                chars = " || ".join(f"chr({ord(c)})" for c in " " + blanks)
                wrong[what] = f"{strip}({x}, {chars})"
            for what, new in wrong.items():
                plan.add(SPACES, what, pg(node), swapped(node, new), *texts)
        elif isinstance(node, exp.AtTimeZone):
            zone = node.args["zone"]
            others = other_zones(zone.name) if zone.is_string else None
            if others is None or node.this.type.this != exp.DType.TIMESTAMPTZ:
                unknown(node)
            for other in others or ():
                plan.add(ZONE, other, pg(node),
                         swapped(node, f"{pg(node.this)} AT TIME ZONE '{other}'"),
                         *[("zone", c, zone.name) for c in columns])
        elif isinstance(node, exp.TimestampTrunc):
            if (node.unit.name.upper() != "MONTH"
                    or node.this.type.this not in (exp.DType.TIMESTAMP, exp.DType.DATE)):
                unknown(node)
            plan.add(MONTH_END, "a month end moves to the next month", pg(node), swapped(
                node, f"date_trunc('month', {pg(node.this)} + interval '1 day')"),
                *[("month end", c) for c in columns])
        elif isinstance(node, exp.Coalesce):
            plan.add(EMPTY_JOIN, "no fallback value", pg(node), swapped(node, pg(node.this)))
        elif isinstance(node, exp.Sum):
            plan.add(DUPLICATES, "only one row per group", pg(node),
                     swapped(node, f"max({pg(node.this)})"), ("numbers", columns, grouped))
        elif isinstance(node, exp.Count):
            if not isinstance(node.this, exp.Star):
                unknown(node)
            plan.add(DUPLICATES, "only one row per group", pg(node), swapped(node, "1::bigint"),
                     ("same", tuple(sorted(plan.keys))))
        elif isinstance(node, exp.Extract) and node.expression.unnest().type.this not in (
                exp.DType.DATE, exp.DType.TIMESTAMP):
            unknown(node)
        elif isinstance(node, exp.Cast):
            to, given = node.to.this, node.this.type.this
            shifted = isinstance(inner, exp.AtTimeZone) or (
                isinstance(inner, exp.Add) and isinstance(inner.this, exp.TimestampTrunc))
            if not (to in WHOLE and (given in WHOLE or isinstance(inner, (exp.Round, exp.Extract)))
                    or to in (exp.DType.DATE, exp.DType.TIMESTAMP)
                    and (shifted or given in (exp.DType.DATE, exp.DType.TIMESTAMP))):
                unknown(node, " [cast]")
        elif isinstance(node, exp.Distinct) and not isinstance(node.parent, exp.Select):
            unknown(node.parent)
    return plan


def other_zones(name):
    """Wrong zones to try: UTC, and each fixed offset the zone uses. None if one can't be named."""
    hours = set()
    for month in (1, 7):
        offset = dt.datetime(2026, month, 1, tzinfo=ZoneInfo(name)).utcoffset()
        if offset % dt.timedelta(hours=1):
            return None
        hours.add(offset // dt.timedelta(hours=1))
    # the sign is the other way round in these names
    return ["UTC"] + [f"Etc/GMT{-h:+d}" for h in sorted(hours) if h and len(hours) > 1]


# pandas, through ast. Methods with the number of arguments and the keywords that are understood.
KNOWN_CALLS = {
    "merge": (1, {"on", "how"}), "fillna": (1, set()), "sort_values": (1, {"na_position"}),
    "insert": (3, set()), "groupby": (1, set()), "transform": (1, set()), "astype": (1, set()),
    "copy": (0, set()), "drop_duplicates": (1, {"keep"}), "round": (0, set()),
    "range": (2, set()), "len": (1, set()), "MonthEnd": (1, set()),
    ".str.strip": (0, set()), ".str.rstrip": (0, set()), ".str.lstrip": (0, set()),
    ".str.upper": (0, set()), ".str.lower": (0, set()), ".dt.tz_convert": (1, set()),
    ".dt.tz_localize": (1, set()), ".dt.normalize": (0, set())}
KNOWN_AST = (ast.Assign, ast.Name, ast.Attribute, ast.Call, ast.Subscript, ast.Constant, ast.List,
             ast.Compare, ast.NotEq, ast.BinOp, ast.Div, ast.Add, ast.keyword, ast.Return,
             ast.Load, ast.Store, ast.Import, ast.ImportFrom, ast.alias)


def read_pandas(text, schemas):
    plan, module, lines = Plan(text=text), ast.parse(text), text.encode().splitlines(keepends=True)

    def code(node):
        return ast.get_source_segment(text, node)

    def swapped(node, new):
        def at(line, column):
            return sum(map(len, lines[:line - 1])) + column
        raw = text.encode()
        return (raw[:at(node.lineno, node.col_offset)] + new.encode()
                + raw[at(node.end_lineno, node.end_col_offset):]).decode()

    def unknown(node, why=""):
        plan.unknown.append(f"not understood: {code(node) if hasattr(node, 'lineno') else ''}"
                            f" [{type(node).__name__}{why}]")

    def names(node):
        """A column name, or a list of them."""
        items = node.elts if isinstance(node, ast.List) else [node]
        return [i.value for i in items if isinstance(i, ast.Constant)]

    def call_name(node):
        f = node.func
        if isinstance(f, ast.Name):
            return f.id
        if not isinstance(f, ast.Attribute):
            return ""
        owner = f.value.attr if isinstance(f.value, ast.Attribute) else ""
        return f".{owner}.{f.attr}" if owner in ("str", "dt") else f.attr

    run = next((n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == "run"), None)
    for node in module.body:
        docstring = isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
        if node is not run and not docstring and not isinstance(node, (ast.Import, ast.ImportFrom)):
            unknown(node)
    if run is None or len(run.args.args) != 1:
        plan.unknown.append("not understood: no run(inputs) function")
        return plan
    param = run.args.args[0].arg
    nodes = [n for statement in run.body for n in ast.walk(statement)]
    parents = {child: n for n in nodes for child in ast.iter_child_nodes(n)}

    def table_of(node):
        if (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name)
                and node.value.id == param and isinstance(node.slice, ast.Constant)):
            return node.slice.value

    for node in nodes:
        if isinstance(node, ast.Call):
            count, keywords = KNOWN_CALLS.get(call_name(node), (None, set()))
            if len(node.args) != count or not {k.arg for k in node.keywords} <= keywords:
                unknown(node)
        elif isinstance(node, ast.Attribute):
            called = isinstance(parents[node], ast.Call) and parents[node].func is node
            if not called and node.attr not in ("str", "dt", "date"):
                unknown(node)
        elif isinstance(node, ast.Expr):
            if not (isinstance(node.value, ast.Call) and call_name(node.value) == "insert"):
                unknown(node)
        elif not isinstance(node, KNOWN_AST):
            unknown(node)
    tables = [t for n in nodes if (t := table_of(n))]
    if len(set(tables)) != len(tables) or set(tables) != set(schemas):
        plan.unknown.append("not understood: each input table must be read once, by name")
    if plan.unknown:
        return plan  # rows for half a job could be misleading

    assigned = {}
    for node in nodes:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    assigned.setdefault(("name", target.id), []).append(node.value)
                elif isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant):
                    assigned.setdefault(("column", target.slice.value), []).append(node.value)
                else:
                    unknown(node)

    def owners(column):
        return {(t, column) for t, s in schemas.items() if column in s.names}

    def sources(node, seen=()):
        """The input columns behind an expression, also through variables."""
        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
            found, step = owners(node.slice.value), ("column", node.slice.value)
        elif isinstance(node, ast.Name):
            found, step = set(), ("name", node.id)
        else:
            return {c for child in ast.iter_child_nodes(node) for c in sources(child, seen)}
        if step not in seen:
            for value in assigned.get(step, ()):
                found |= sources(value, (*seen, step))
        return found

    calls = {name: [n for n in nodes if isinstance(n, ast.Call) and call_name(n) == name]
             for name in KNOWN_CALLS}
    arguments = lambda node: {k.arg: k.value for k in node.keywords}

    right_tables = set()
    for node in calls["merge"]:
        found = {t for n in ast.walk(node.args[0]) if (t := table_of(n))}
        how = arguments(node).get("how")
        kind = how.value if isinstance(how, ast.Constant) else "inner" if how is None else ""
        on = names(arguments(node)["on"]) if "on" in arguments(node) else []
        if len(found) != 1 or kind not in ("left", "inner") or not on:
            unknown(node)
            continue
        right = found.pop()
        right_tables.add(right)
        for key in on:
            pair = (*sorted(owners(key) - {(right, key)}), (right, key))
            plan.joins += [(left, (right, key), kind == "left") for left in pair[:-1]]
            plan.add(EMPTY_JOIN, "empty never equals empty", f"merge on {key}", swapped(
                node.args[0], f"({code(node.args[0])}).dropna(subset=[{key!r}])"), ("empty", pair))
        if kind == "left":
            plan.add(EMPTY_JOIN, "rows with no partner are dropped", f"merge on {', '.join(on)}",
                     swapped(how, '"inner"'), ("no partner", right))
    roots = set(schemas) - right_tables
    if len(roots) != 1:
        plan.unknown.append("not understood: one main table is needed")
        return plan
    plan.root = roots.pop()

    for node in calls["groupby"]:
        for key in names(node.args[0]):
            joined = {c for a, b, _ in plan.joins for c in (a, b)}
            own = owners(key) if owners(key) <= joined else {(plan.root, key)}
            plan.keys.add((plan.root, key))
            # the same order as the join on this key, so both use the same rows
            columns = tuple(sorted(own, key=lambda c: (c[0] != plan.root, c)))
            plan.add(EMPTY_GROUP, "empty values form a group", f"groupby {key}", swapped(
                node, f"{code(node.func.value)}.groupby({code(node.args[0])}, dropna=False)"),
                ("empty", columns))
        if not names(node.args[0]):
            unknown(node)
    for node in calls["transform"]:
        if names(node.args[0]) != ["size"]:
            unknown(node)

    for node in calls["drop_duplicates"]:
        keys, keep = names(node.args[0]), arguments(node).get("keep")
        sorts = [s for s in calls["sort_values"] if s.end_lineno < node.lineno]
        if len(sorts) != 1 or not keys or not isinstance(keep, ast.Constant) or keep.value not in (
                "first", "last"):
            unknown(node, ", needs one sort before it, and keep first or last")
            continue
        plan.keys |= {(plan.root, k) for k in keys}
        sort, position = sorts[0], arguments(sorts[0]).get("na_position")
        first = isinstance(position, ast.Constant) and position.value == "first"
        rest = [c for c in names(sort.args[0]) if c not in keys]
        by = tuple((plan.root, c) for c in rest)
        both = [("pair", by, c, kind) for c in by for kind in ("empty", "value")]
        plan.add(DUPLICATES, "every copy is kept", code(node),
                 swapped(node, code(node.func.value)), *both)
        plan.add(DUPLICATES, "the other copy is kept", code(node),
                 swapped(keep, '"first"' if keep.value == "last" else '"last"'), *both)
        for i, c in enumerate(rest):
            start = f"{code(sort.func.value)}.sort_values({{}}, na_position=" \
                    f"{'first' if first else 'last'!r}"
            only = f"key=lambda s: {{}} if s.name == {c!r} else s)"
            wrong = start.format(code(sort.args[0])) + ", " + only
            plan.add(EMPTY_SORT, "empty values sort at the other end", f"sort by {c}", swapped(
                sort, wrong.format(f"s.rank(na_option={'bottom' if first else 'top'!r})")),
                ("pair", by, by[i], "empty"))
            plan.add(DUPLICATES, "sorted the other way", f"sort by {c}",
                     swapped(sort, wrong.format("-s.rank()")), ("pair", by, by[i], "value"))
            if i < len(rest) - 1:
                fewer = [k for k in names(sort.args[0]) if k != c]
                plan.add(DUPLICATES, "this sort column is ignored", f"sort by {c}",
                         swapped(sort, start.format(repr(fewer)) + ")"),
                         ("pair", by, by[i], "value"))

    grouped = bool(calls["groupby"])
    for name in (".str.upper", ".str.lower", ".str.strip", ".str.lstrip", ".str.rstrip"):
        for node in calls[name]:
            x, method = code(node.func.value.value), node.func.attr
            texts = [("text", c) for c in sorted(sources(node.func.value.value))]
            wrong = {f"no {method}": x}
            if method == "strip":
                wrong["only the start"] = f"{x}.str.lstrip()"
                wrong["only the end"] = f"{x}.str.rstrip()"
                wrong["only spaces at the start"] = f"{x}.str.lstrip(' ').str.rstrip()"
                wrong["only spaces at the end"] = f"{x}.str.lstrip().str.rstrip(' ')"
            elif "strip" in method:
                wrong["both ends"] = f"{x}.str.strip()"
            if "strip" in method:
                wrong["only spaces"] = f"{x}.str.{method}(' ')"
                wrong["wide spaces kept"] = f"{x}.str.{method}({ASCII_BLANKS!r})"
            else:
                english = [string.ascii_lowercase, string.ascii_uppercase]
                a, b = english if method == "upper" else english[::-1]
                literal = parents.get(node)
                literal = (str(literal.comparators[0].value) if isinstance(literal, ast.Compare)
                           else None)
                only_english = f"{x}.str.translate(str.maketrans({a!r}, {b!r}))"
                # Only I, K and S have a partner outside English, so a comparison with other
                # letters can't tell the difference.
                if literal is not None and not set(literal.lower()) & set("iks"):
                    plan.impossible.append(
                        f"{CASE}: {code(node)}: non-English letters can't change a comparison "
                        f"with {literal!r}")
                else:
                    wrong["only English letters change"] = only_english
                    a, b = as_duckdb("pandas", method)
                    if a:
                        wrong["DuckDB's letters"] = (
                            f"{code(node)}.str.translate(str.maketrans({a!r}, {b!r}))")
            for what, new in wrong.items():
                plan.add(SPACES if "strip" in method else CASE, what, code(node),
                         swapped(node, new), *texts)
    for node in calls[".dt.tz_convert"]:
        zone = names(node.args[0])
        others = other_zones(zone[0]) if zone and isinstance(zone[0], str) else None
        if others is None:
            unknown(node)
        for other in others or ():
            plan.add(ZONE, other, code(node), swapped(node.args[0], repr(other)),
                     *[("zone", c, zone[0]) for c in sorted(sources(node.func.value.value))])
    for node in calls[".dt.tz_localize"]:
        if names(node.args[0]) != [None]:
            unknown(node)
    for node in calls["MonthEnd"]:
        if names(node.args[0]) != [0]:
            unknown(node)
        plan.add(MONTH_END, "a month end moves to the next month", code(parents[node]),
                 swapped(node.args[0], "1"),
                 *[("month end", c) for c in sorted(sources(parents[node]))])
    for node in calls["round"]:
        x = code(node.func.value)
        plan.add(ROUNDING, "away from zero", code(node), swapped(node, f"((({x}) + 0.5) // 1)"),
                 ("numbers", tuple(sorted(sources(node.func.value))), grouped))
    for node in calls["fillna"]:
        plan.add(EMPTY_JOIN, "no fallback value", code(node), swapped(node, code(node.func.value)))
    for node in calls["astype"]:
        given = node.func.value
        if not (isinstance(given, ast.Call) and call_name(given) in ("round", "transform")):
            unknown(node)
    for node in nodes:
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            plan.add(DIVISION, "whole-number division instead", code(node),
                     swapped(node, f"({code(node.left)} // {code(node.right)})"),
                     ("numbers", tuple(sorted(sources(node))), grouped))
        elif isinstance(node, ast.BinOp) and not (
                isinstance(node.right, ast.Call) and call_name(node.right) == "MonthEnd"
                or isinstance(node.left, ast.Call) and call_name(node.left) == "len"):
            unknown(node)
        elif isinstance(node, ast.Compare):
            columns = sorted(sources(node.left))
            if len(node.ops) != 1 or not isinstance(node.comparators[0], ast.Constant):
                unknown(node)
                continue
            for c in columns:
                plan.literals.setdefault(c, []).append(node.comparators[0].value)
            plan.add(EMPTY_FILTER, "rows with an empty value are dropped", code(node), swapped(
                node, f"(({code(node)}) & ({code(node.left)}).notna())"),
                *[("empty", (c,)) for c in columns])
    return plan


class World:
    """Makes edge rows. Each call to `add` copies one joined set of normal rows, one row per table,
    under new keys, and changes only what the recipe asks for. So types and links stay right."""

    def __init__(self, plan, normal, kind):
        self.plan, self.normal, self.kind = plan, normal, kind
        self.rows = {t: table.to_pylist() for t, table in normal.items()}
        self.types = {(t, f.name): f.type for t, table in normal.items() for f in table.schema}
        self.linked = {c for a, b, _ in plan.joins for c in (a, b)} | plan.keys
        measured = {c for change in plan.changes for r in change.recipes if r[0] == "numbers"
                    for c in r[1]}
        self.unique = set()
        for t, table in normal.items():
            names = [f.name for f in table.schema
                     if pt.is_integer(f.type) or pt.is_string(f.type)]
            for size in (1, 2):
                found = [c for c in combinations(names, size)
                         if not (size == 1 and (t, c[0]) in measured - self.linked)
                         and len(set(zip(*(table[n].to_pylist() for n in c)))) == table.num_rows]
                if found:
                    self.unique |= {(t, n) for c in (found if size == 1 else found[:1]) for n in c}
                    break
        numbers = [abs(v) for c in self.linked | self.unique if pt.is_integer(self.types[c])
                   for v in normal[c[0]][c[1]].to_pylist() if v is not None]
        self.next = max(numbers, default=0) + 1

    def samples(self):
        """Joined sets of normal rows with no empty value, one per main row."""
        for row in self.rows[self.plan.root]:
            sample = {self.plan.root: row}
            pending = [t for t in self.normal if t != self.plan.root]
            while pending:
                # a joined table is ready once the other side of all its joins is there
                ready = [(t, on) for t in pending
                         if (on := [(a, b) for a, b, _ in self.plan.joins if b[0] == t])
                         and all(a[0] in sample for a, _ in on)]
                if not ready:
                    return
                table, on = ready[0]
                match = next((r for r in self.rows[table] if all(
                    r[b[1]] is not None and r[b[1]] == sample[a[0]][a[1]] for a, b in on)), None)
                if match is None:
                    break
                sample[table] = match
                pending.remove(table)
            if not pending and all(v is not None for r in sample.values() for v in r.values()):
                yield sample

    def fresh(self, column, number):
        kind = self.types[column]
        if pt.is_date32(kind):
            return dt.date(2000, 1, 1) + dt.timedelta(days=number)
        return number if pt.is_integer(kind) else f"E{number}" if pt.is_string(kind) else None

    def add(self, sample, out, copies=1, drop=None, many=None, once=None, **changes):
        """`changes` maps "values" to {column: one value per copy of the main row}. `many` is the
        table that gets the copies. `once` is the inputs so far: a lookup row whose key is already
        there is left out, or it would double the joined rows."""
        values, order = changes.get("values", {}), changes.get("order", ())
        shared, many = self.next, many or self.plan.root
        self.next += 1
        for table in self.normal:
            if table == drop:
                continue
            keys = [b[1] for _, b, _ in self.plan.joins if b[0] == table]
            for copy in range(copies if table == many else 1):
                row = dict(sample[table])
                for name, old in sample[table].items():
                    column = (table, name)
                    if column in values:
                        row[name] = values[column][copy]
                    elif column in self.linked:
                        row[name] = old if (v := self.fresh(column, shared)) is None else v
                    elif column in self.unique:
                        row[name] = self.fresh(column, self.next)
                        self.next += 1
                    elif copy and column not in order:  # copies must differ in what is kept
                        row[name] = (old + copy if pt.is_integer(self.types[column]) else
                                     f"{old}{copy}" if pt.is_string(self.types[column]) else old)
                key = [row[k] for k in keys]
                if once and keys and (any(key == [r[k] for k in keys] for r in out[table])
                                      or key in map(list, zip(*(once[table][k].to_pylist()
                                                                for k in keys)))):
                    continue
                out[table].append(row)

    def generic_recipes(self):
        """Groups of recipes that do not depend on what the job does. See `odd_values`."""
        for column, kind in self.types.items():
            yield [("odd", column, name)
                   for name in odd_values(kind, self.plan.literals.get(column, ()))]
        for t, table in self.normal.items():
            linked = [n for n in table.column_names if (t, n) in self.linked]
            for what in (["values"], linked, *([*linked, n] for n in table.column_names
                                               if (t, n) in self.unique - self.linked)):
                if what:
                    yield [("twice", t, f"two rows with the same {' and '.join(what)}")]

    def add_generic(self, recipe, sample, out, inputs):
        kind, column, name = recipe
        if kind == "twice":
            values = {}
            for n, old in sample[column].items():
                c = (column, n)
                if c not in self.linked and {"values", n} & set(name.split()):
                    values[c] = [self.fresh(c, self.next) if c in self.unique else old] * 2
                    self.next += 1
            return self.add(sample, out, 2, many=column, values=values)

        change = odd_values(self.types[column], self.plan.literals.get(column, ()))[name]
        own = column in self.linked | self.unique

        def put(copies=(0,), partners=()):
            old = own and self.fresh(column, self.next) or sample[column[0]][column[1]]
            pair = (change(old), old)
            self.add(sample, out, len(copies), once=inputs, values={
                column: [pair[i] for i in copies], **{c: [pair[0]] for c in partners}})

        put()
        # next to an ordinary copy; but an earlier job gives each row its own key
        if self.plan.keys and column[0] == self.plan.root and not (
                column in self.unique - self.linked and column[0] in JOBS):
            put((0, 1))
            put((1, 0))
        same = {column}
        for _ in self.plan.joins:
            same |= {c for a, b, _ in self.plan.joins if {a, b} & same for c in (a, b)}
        if len(same) > 1:
            put(partners=same - {column})

    def build(self, recipe, sample, inputs, again=False):
        """The inputs with the rows of one recipe added."""
        kind, *args = recipe
        out = {t: [] for t in self.normal}
        root = self.plan.root
        if kind == "plain":
            self.add(sample, out)
        elif kind == "generic":
            for each in args:
                self.add_generic(each, sample, out, inputs)
        elif kind == "no partner":
            self.add(sample, out, drop=args[0])
        elif kind == "empty":
            copies = 2 if any(c in self.plan.keys for c in args[0]) else 1
            self.add(sample, out, copies, values={c: [None] * copies for c in args[0]})
            # In a join the lookup table comes last. A second empty row there would double the
            # joined rows, so keep the normal one. If that proved nothing (a 0% coupon looks like
            # no coupon), let the edge row replace it.
            table, name = args[0][-1]
            if table != root and inputs[table][name].null_count:
                if again:
                    inputs = inputs | {table: inputs[table].filter(pc.field(name).is_valid())}
                else:
                    out[table] = []
        elif kind == "text":
            [column] = args
            own = column in self.linked | self.unique
            odd = "".join({c for how in case_differences(self.kind).values() for c in how})
            messes = ["{} ".format, " {}".format, str.swapcase,
                      *(lambda v, c=c: v + c for c in BLANKS),
                      *(lambda v, c=c: c + v for c in BLANKS),
                      lambda v: v + LETTERS, lambda v: v + "".join(sorted(odd))]
            for text in (None, *dict.fromkeys(self.plan.literals.get(column, ()))):
                for mess in messes:
                    # a new key each time, or the rows would hide each other
                    base = text or (f"E{self.next}" if own else sample[column[0]][column[1]])
                    messy = mess(base)
                    if column in self.plan.keys:
                        self.add(sample, out, 2, values={column: [base, messy]})
                    else:
                        self.add(sample, out, values={column: [messy]})
        elif kind == "numbers":
            columns, grouped = args
            rng = random.Random(0)
            columns = [c for c in columns if pt.is_integer(self.types[c])
                       and c not in self.linked | self.unique]
            for i in range(80):
                copies = 1 + i % 3 if grouped else 1
                # the second half also has negative amounts; never zero, which may be a divisor
                signs = (1,) if i < 40 else (-1, 1)
                self.add(sample, out, copies, values={
                    c: [rng.randint(1, 20) * rng.choice(signs) for _ in range(copies)]
                    for c in columns})
        elif kind == "large":
            # one column beyond the whole numbers a double can hold, the others small
            columns, big, grouped = args
            rng = random.Random(0)
            columns = [c for c in columns if pt.is_int64(self.types[c])
                       and c not in self.linked | self.unique]
            for i in range(20 if big in columns else 0):
                copies = 1 + i % 3 if grouped else 1
                self.add(sample, out, copies, values={
                    c: [rng.randint(2**53, 9 * 10**16) if c == big else rng.randint(1, 9)
                        for _ in range(copies)] for c in columns})
        elif kind == "same":
            # the columns stay equal, so the two rows are copies of each other
            self.add(sample, out, 2, values={
                c: [sample[c[0]][c[1]]] * 2 for c in args[0]
                if c[0] == root and c not in self.linked})
        elif kind == "pair":
            by, column, what = args
            low, high = self.two_values(column)
            for swap in (False, True):
                pair = [None if what == "empty" else low, high]
                self.add(sample, out, 2, order=by,
                         values={column: pair[::-1] if swap else pair})
        elif kind == "zone":
            column, zone = args
            for month in (3, 7):
                midnight = dt.datetime(2026, month, 1, tzinfo=ZoneInfo(zone)).astimezone(dt.UTC)
                for minutes in (-30, 30):
                    self.add(sample, out, values={
                        column: [midnight + dt.timedelta(minutes=minutes)]})
        elif kind == "month end":
            for day in MONTH_ENDS:
                [column] = args
                stamp = pt.is_timestamp(self.types[column])
                self.add(sample, out, values={
                    column: [dt.datetime.combine(day, NOON) if stamp else day]})
        return {t: pa.concat_tables([table, pa.Table.from_pylist(out[t], schema=table.schema)])
                for t, table in inputs.items()}

    def two_values(self, column):
        kind = self.types[column]
        if pt.is_timestamp(kind):
            noon = dt.datetime.combine(MONTH_ENDS[0], NOON)
            return noon, noon + dt.timedelta(microseconds=1)  # so sorting by day is not enough
        if pt.is_date32(kind):
            return tuple(MONTH_ENDS[:2])
        if pt.is_integer(kind):
            self.next += 1
            return self.next - 1, 10 ** len(str(self.next - 1))  # the other way round as text
        self.next += 2
        return self.fresh(column, self.next - 2), self.fresh(column, self.next - 1)


def normal_inputs(job):
    """The clean rows a job normally reads: seed data, or the saved output of an earlier job."""
    return {name: pq.read_table(next(p for folder in (SEED_DIR, EXPECTED_DIR)
                                     if (p := folder / f"{name}.parquet").exists()))
            for name in JOBS[job][1]}


def run_text(kind, text, inputs, conn):
    """Run a version of a job exactly as legacy/run.py runs the real one."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "job"
        path.with_suffix(".sql" if kind == "sql" else ".py").write_text(text)
        # an absolute name makes legacy/run.py read this file, not one in legacy/
        return run_sql(str(path), inputs, conn) if kind == "sql" else run_pandas(str(path), inputs)


def build_text(kind, text, normal, conn=None):
    """Edge data for the text of a job. `kind` is sql or pandas; only sql needs a connection."""
    plan = (read_sql if kind == "sql" else read_pandas)(text, {t: v.schema
                                                               for t, v in normal.items()})
    run = lambda version, inputs: run_text(kind, version, inputs, conn)
    old = run(text, normal)
    empty = [t for t, v in {**normal, "the job's output": old}.items() if not v.num_rows]
    if empty:
        raise ValueError(f"no rows in {', '.join(empty)}, so there is nothing to compare")

    def attempt(bigger):
        """The inputs, or None and why the old job can't take them."""
        try:
            new = run(text, bigger)
            shuffler = random.Random(1)
            again = [run(text, {t: v.take(order(v.num_rows)) for t, v in bigger.items()})
                     for order in (lambda n: list(range(n))[::-1],
                                   lambda n: shuffler.sample(range(n), n))]
        except Exception as e:  # any error of the old job means the same: it takes no such rows
            return None, FAILS + f"{type(e).__name__}: {e}".splitlines()[0]
        if new.schema != old.schema:
            return None, "the old job's output types change: " + ", ".join(
                f"{a.name} from {a.type} to {b.type}" for a, b in zip(old.schema, new.schema)
                if a != b)
        if any(compare(new, a).verdict != "match" for a in again):
            return None, "the old job's result depends on the order of its input rows"
        return bigger, None

    def exposed(change, inputs, right):
        for version in change.versions:
            try:
                wrong = run(version, inputs)
            except Exception:  # noqa: S112 - a version that can't run proves nothing
                continue
            # other types are not enough: that difference needs no edge rows
            return wrong.schema == right.schema and compare(right, wrong).verdict == "mismatch"
        return False

    inputs, refused, not_tested, missed = normal, {}, [], plan.changes
    if plan.root:
        world = World(plan, normal, kind)
    if not plan.unknown:
        zeros = lambda sample: sum(v == 0 for row in sample.values() for v in row.values())
        for sample in sorted(world.samples(), key=zeros):
            # an amount of zero, or a row the job drops, would hide the odd values
            if run(text, {t: pa.Table.from_pylist([row], schema=normal[t].schema)
                          for t, row in sample.items()}).num_rows:
                break
        else:
            sample = None
            plan.unknown.append("odd values in each column: no complete normal row to copy")
        groups = list(world.generic_recipes()) if sample else []
        while groups:
            group = groups.pop(0)
            recipe, bigger = ("generic", *group), True
            if group[0][0] == "twice":
                # alone first: among many rows, two that tie can keep their order by luck
                nothing = {t: v.slice(0, 0) for t, v in normal.items()}
                bigger, why = attempt(world.build(recipe, sample, nothing))
            if bigger:
                bigger, why = attempt(world.build(recipe, sample, inputs))
            if bigger:
                inputs = bigger
            elif len(group) > 1:  # one at a time, so only the refused ones are left out
                groups[:0] = [[r] for r in group]
            else:
                _, where, what = group[0]
                where = where if isinstance(where, str) else ".".join(where)
                not_tested.append(f"{where}, {what}: {why}")
    if missed:
        for tries, sample in zip(range(MAX_TRIES), world.samples()):
            bigger, _ = attempt(world.build(("plain",), sample, inputs))
            if bigger is None:
                continue
            inputs = bigger
            for recipe in dict.fromkeys(r for c in missed for r in c.recipes):
                bigger, error = attempt(world.build(recipe, sample, inputs, again=tries > 0))
                if bigger:
                    inputs = bigger
                elif error.startswith(FAILS) and recipe[0] == "empty":
                    refused[recipe] = error.removeprefix(FAILS)
            right = run(text, inputs)
            if compare(right, run(plan.text, inputs)).verdict != "match":
                raise ValueError("sqlglot changed the job, so its wrong versions prove nothing")
            missed = [c for c in plan.changes if not exposed(c, inputs, right)]
            if not missed:
                break

    # No right answer exists when the old job itself fails on an empty key.
    impossible = {c.label: refused[c.recipes[0]] for c in missed
                  if len(c.recipes) == 1 and c.recipes[0] in refused}
    # one label can stand for several copies of the same code, and then all must be exposed
    names = list(dict.fromkeys(c.label for c in missed))
    return EdgeData(
        inputs=inputs,
        edge_rows={t: v.num_rows - normal[t].num_rows for t, v in inputs.items()},
        covered=tuple(n for n in dict.fromkeys(c.label for c in plan.changes) if n not in names),
        not_covered=(*plan.unknown, *(n for n in names if n not in impossible)),
        impossible=(*plan.impossible, *(f"{n}: the old job fails on such rows: {e}"
                                        for n, e in impossible.items())),
        not_tested=tuple(not_tested))


def build(job, conn=None):
    """Edge data for one of the old jobs."""
    kind = JOBS[job][0]
    path = ROOT / "legacy" / kind / f"{job}{'.sql' if kind == 'sql' else '.py'}"
    return build_text(kind, path.read_text(), normal_inputs(job), conn)
