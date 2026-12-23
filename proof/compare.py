"""Compare two Arrow tables exactly. Row order is ignored unless asked."""

import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction

import pyarrow as pa
import pyarrow.types as pt

NS_PER_UNIT = {"s": 10**9, "ms": 10**6, "us": 10**3, "ns": 1}
NUMBERS = ("number", "negative zero")


@dataclass(frozen=True)
class Result:
    expected_rows: int
    actual_rows: int
    key: tuple | None
    ordered: bool
    tolerance: dict  # column -> largest allowed absolute difference; empty means exact
    missing_columns: tuple
    extra_columns: tuple
    type_differences: tuple  # (column, expected type, actual type)
    column_order_differs: bool  # counts against the verdict only when ordered
    # Row counts are None when a key column is missing, because rows can't be paired.
    # Without a key, a changed row counts as one missing and one extra.
    missing_rows: int | None = None
    extra_rows: int | None = None
    changed_rows: int | None = None
    # kind is changed, missing, extra, or closest (no key: the unmatched pair most alike)
    first_difference: dict | None = None
    # Edge cases the data never reached. Set by the caller, with dataclasses.replace.
    not_covered: tuple = ()

    @property
    def verdict(self):
        """Derived, so nothing can round a difference or a gap up to a match."""
        if (self.missing_columns or self.extra_columns or self.type_differences
                or self.missing_rows or self.extra_rows or self.changed_rows
                or (self.ordered and self.column_order_differs)):
            return "mismatch"
        return "not_proven" if self.not_covered else "match"

    def __str__(self):
        parts = [self.verdict, f"rows {self.expected_rows} vs {self.actual_rows}"]
        parts += [f"missing column {c}" for c in self.missing_columns]
        parts += [f"extra column {c}" for c in self.extra_columns]
        parts += [f"type of {c}: {x} vs {y}" for c, x, y in self.type_differences]
        if self.column_order_differs:
            parts.append("column order differs" + ("" if self.ordered else " (ignored)"))
        if self.missing_rows is None:
            parts.append("rows not compared: key column missing")
        else:
            parts.append(f"{self.missing_rows} missing, {self.extra_rows} extra, "
                         f"{self.changed_rows} changed")
        if d := self.first_difference:
            what = f"first difference ({d['kind']})"
            if d["column"] is not None:
                what += f" in {d['column']}: {d['expected']!r} vs {d['actual']!r}"
            parts.append(f"{what}; expected row {d['expected_row']}, actual row {d['actual_row']}")
        parts += [f"tolerance {c}: {t}" for c, t in self.tolerance.items()]
        parts += [f"not covered: {c}" for c in self.not_covered]
        return "; ".join(parts)


def is_number(t):
    return pt.is_integer(t) or pt.is_floating(t) or pt.is_decimal(t)


def cells(column):
    """Each value as (kind, value). Python alone says True == 1, 0.0 == -0.0 and nan != nan."""
    t = column.type
    if pt.is_timestamp(t):
        kind, scale = "instant" if t.tz else "timestamp", NS_PER_UNIT[t.unit]
        values = [None if v is None else v * scale for v in column.cast(pa.int64()).to_pylist()]
    elif is_number(t):
        kind, values = "number", column.to_pylist()
    elif pt.is_string(t) or pt.is_large_string(t) or pt.is_string_view(t):
        kind, values = "text", column.to_pylist()
    elif pt.is_boolean(t) or pt.is_date32(t) or pt.is_null(t):
        kind, values = str(t), column.to_pylist()
    else:
        raise ValueError(f"cannot compare a column of type {t}")
    result = [("null", 0) if v is None else (kind, v) for v in values]
    if pt.is_floating(t):
        for i, (cell_kind, v) in enumerate(result):
            if cell_kind == "number" and math.isnan(v):
                result[i] = ("nan", 0)
            elif cell_kind == "number" and v == 0 and math.copysign(1, v) < 0:
                result[i] = ("negative zero", v)
    return result


def rows_of(table, columns):
    if not columns:
        return [()] * table.num_rows
    return list(zip(*(cells(table[c]) for c in columns)))


def same(x, y, limit):
    if x == y:
        return True
    if limit is None or x[0] not in NUMBERS or y[0] not in NUMBERS:
        return False
    if not (math.isfinite(x[1]) and math.isfinite(y[1])):
        return False
    return abs(Fraction(x[1]) - Fraction(y[1])) <= Fraction(str(limit))


def show(table, rows, row):
    """The original values of a row, from its first copy in the table."""
    i = rows.index(row)
    return {name: (table[name][i].cast(pa.string()) if pt.is_timestamp(table[name].type)
                   else table[name][i]).as_py() for name in table.column_names}


def check_arguments(expected, actual, key, tolerance, ordered):
    for table in (expected, actual):
        repeated = [c for c, n in Counter(table.column_names).items() if n > 1]
        if repeated:
            raise ValueError(f"repeated column names: {repeated}")
    if not expected.column_names:
        raise ValueError("the expected table has no columns")
    unknown = {*(key or ()), *tolerance} - set(expected.column_names)
    if unknown:
        raise ValueError(f"not in the expected table: {sorted(unknown)}")
    if key is not None and (not key or ordered):
        raise ValueError("key must name a column, and can't be combined with ordered")
    if tolerance and not key and not ordered:
        raise ValueError("a tolerance needs a key or ordered rows, to know which rows to pair")
    for column, limit in tolerance.items():
        if column in (key or ()) or not is_number(expected.schema.field(column).type):
            raise ValueError(f"tolerance on {column}: only for number columns outside the key")
        if not (math.isfinite(limit) and limit >= 0):
            raise ValueError(f"tolerance on {column} must be zero or more")


def compare(expected, actual, key=None, tolerance=None, ordered=False):
    """Compare two pyarrow Tables. `key` is a list of column names, and may repeat in the data."""
    tolerance = dict(tolerance or {})
    key = None if key is None else tuple(key)
    check_arguments(expected, actual, key, tolerance, ordered)
    shared = [c for c in expected.column_names if c in actual.column_names]
    types = [(c, expected.schema.field(c).type, actual.schema.field(c).type) for c in shared]
    result = dict(
        expected_rows=expected.num_rows, actual_rows=actual.num_rows, key=key, ordered=ordered,
        tolerance=tolerance,
        missing_columns=tuple(c for c in expected.column_names if c not in shared),
        extra_columns=tuple(c for c in actual.column_names if c not in shared),
        type_differences=tuple((c, str(x), str(y)) for c, x, y in types if x != y),
        column_order_differs=shared != [c for c in actual.column_names if c in shared])
    if key and not set(key) <= set(shared):
        return Result(**result)

    left, right = rows_of(expected, shared), rows_of(actual, shared)
    limits = [tolerance.get(c) for c in shared]

    def equal(a, b):
        return all(map(same, a, b, limits))

    if ordered:
        differences = [(a, b) for a, b in zip(left, right) if not equal(a, b)]
        differences += [(a, None) for a in left[len(right):]]
        differences += [(None, b) for b in right[len(left):]]
    else:
        differences = []
        positions = [shared.index(c) for c in key or ()]
        groups = defaultdict(lambda: ([], []))
        for side, rows in enumerate((left, right)):
            for row in rows:
                groups[tuple(row[p] for p in positions)][side].append(row)
        for _, (a_rows, b_rows) in sorted(groups.items()):
            a_left = sorted((Counter(a_rows) - Counter(b_rows)).elements())
            b_left = sorted((Counter(b_rows) - Counter(a_rows)).elements())
            if tolerance:
                # shortcut: takes the first partner in range, so repeated keys with a tolerance
                # can give a false mismatch, never a false match; use real matching if that happens
                for a in list(a_left):
                    partner = next((b for b in b_left if equal(a, b)), None)
                    if partner is not None:
                        a_left.remove(a)
                        b_left.remove(partner)
            pairs = min(len(a_left), len(b_left)) if key else 0
            differences += zip(a_left[:pairs], b_left[:pairs])
            differences += [(a, None) for a in a_left[pairs:]]
            differences += [(None, b) for b in b_left[pairs:]]

    result["missing_rows"] = sum(b is None for _, b in differences)
    result["extra_rows"] = sum(a is None for a, _ in differences)
    result["changed_rows"] = len(differences) - result["missing_rows"] - result["extra_rows"]
    if differences:
        a, b = differences[0]
        kind = "missing" if b is None else "extra" if a is None else "changed"
        if not key and not ordered and result["missing_rows"] and result["extra_rows"]:
            kind = "closest"
            b = min((b for a_, b in differences if a_ is None),
                    key=lambda row: (sum(x != y for x, y in zip(a, row)), row))
        first = dict(kind=kind, column=None, expected=None, actual=None,
                     expected_row=None if a is None else show(expected, left, a),
                     actual_row=None if b is None else show(actual, right, b))
        if a is not None and b is not None:
            column = next(c for c, x, y, t in zip(shared, a, b, limits) if not same(x, y, t))
            first |= dict(column=column, expected=first["expected_row"][column],
                          actual=first["actual_row"][column])
        else:
            # a "missing" row can still be there, only fewer times
            row = b if a is None else a
            first |= dict(expected_copies=left.count(row), actual_copies=right.count(row))
        if ordered:
            first["position"] = next((i for i, (x, y) in enumerate(zip(left, right))
                                      if not equal(x, y)), min(len(left), len(right)))
        result["first_difference"] = first
    return Result(**result)
