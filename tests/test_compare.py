"""The comparison rules on small tables, then random damage to every saved output."""

import random
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from legacy.run import EXPECTED_DIR, JOBS
from proof.compare import compare
from proof.run import KEYS

NAN = float("nan")


def table(type_=None, **columns):
    return pa.table({k: pa.array(v, type=type_) for k, v in columns.items()})


def counts(r):
    return r.missing_rows, r.extra_rows, r.changed_rows


@pytest.mark.parametrize("a, b, type_", [
    (None, NAN, pa.float64()), (NAN, 0.0, pa.float64()), (0.0, -0.0, pa.float64()),
    (0.1, 0.10000000000000002, pa.float64()), (float("inf"), float("-inf"), pa.float64()),
    (None, "", pa.string()), ("A", "A ", pa.string()), ("A", "a", pa.string()),
    ("é", "e\u0301", pa.string()), (None, False, pa.bool_()),
    (2**53, 2**53 + 1, pa.int64()), (Decimal("1.10"), Decimal("1.11"), pa.decimal128(10, 2)),
    (0, 1, pa.timestamp("ns")), (0, 1, pa.timestamp("us", tz="UTC")),
])
def test_values_that_look_alike_differ(a, b, type_):
    x, y = table(type_, v=[a]), table(type_, v=[b])
    for t in (x, y):
        assert compare(t, t).verdict == "match"
        assert compare(t, t, ordered=True).verdict == "match"
    assert counts(compare(x, y)) == (1, 1, 0)
    assert counts(compare(x, y, ordered=True)) == (0, 0, 1)


@pytest.mark.parametrize("a, a_type, b, b_type, values_differ", [
    ([1], pa.int64(), [1], pa.int32(), False),
    ([1], pa.int64(), [1.0], pa.float64(), False),
    ([1], pa.int64(), [True], pa.bool_(), True),
    ([1], pa.int64(), ["1"], pa.string(), True),
    ([Decimal("1.5")], pa.decimal128(10, 1), [Decimal("1.50")], pa.decimal128(10, 2), False),
    ([Decimal("0.1")], pa.decimal128(10, 1), [0.1], pa.float64(), True),
    ([0], pa.timestamp("us", tz="UTC"), [0], pa.timestamp("us"), True),
    ([0], pa.timestamp("us", tz="UTC"), [0], pa.timestamp("us", tz="America/New_York"), False),
    ([1], pa.timestamp("us"), [1000], pa.timestamp("ns"), False),
    ([0], pa.date32(), [0], pa.timestamp("us"), True),
    ([None], pa.string(), [None], pa.null(), False),
    ([], pa.int64(), [], pa.string(), False),
])
def test_type_differences_are_reported_not_cast(a, a_type, b, b_type, values_differ):
    result = compare(table(a_type, v=a), table(b_type, v=b))
    assert result.verdict == "mismatch"
    assert result.type_differences == (("v", str(a_type), str(b_type)),)
    assert (result.first_difference is not None) == values_differ


def test_duplicates_count():
    a, b = table(v=[1, 1, 2]), table(v=[1, 2, 2])
    result = compare(a, b)
    assert counts(result) == (1, 1, 0)
    result = compare(a, table(v=[1, 2]))
    assert counts(result) == (1, 0, 0)
    d = result.first_difference
    assert (d["kind"], d["expected_copies"], d["actual_copies"]) == ("missing", 2, 1)


def test_repeated_and_empty_keys_pair_up():
    a = table(k=[None, 1, 1], v=[1, 2, 3])
    assert compare(a, table(k=[1, None, 1], v=[3, 1, 2]), key=["k"]).verdict == "match"
    result = compare(a, table(k=[1, None, 1, 1], v=[3, 9, 2, 3]), key=["k"])
    assert counts(result) == (0, 1, 1)
    # NULL keys sort by kind, so the numbered key comes second
    assert result.first_difference["expected_row"] == {"k": None, "v": 1}


def test_columns():
    a = table(k=[1], v=[2])
    missing, extra = compare(a, table(k=[1])), compare(a, table(k=[1], v=[2], w=[3]))
    assert (missing.missing_columns, missing.verdict) == (("v",), "mismatch")
    assert (extra.extra_columns, extra.verdict) == (("w",), "mismatch")
    renamed = compare(a, table(k=[1], V=[2]))
    assert (renamed.missing_columns, renamed.extra_columns) == (("v",), ("V",))
    swapped = table(v=[2], k=[1])
    assert compare(a, swapped).column_order_differs
    assert compare(a, swapped).verdict == "match"
    assert compare(a, swapped, ordered=True).verdict == "mismatch"
    no_key = compare(a, table(v=[2]), key=["k"])
    assert (no_key.verdict, counts(no_key)) == ("mismatch", (None, None, None))


def test_empty_tables():
    empty = table(pa.int64(), v=[])
    assert compare(empty, empty).verdict == "match"
    assert counts(compare(empty, table(v=[1]))) == (0, 1, 0)
    assert counts(compare(table(v=[1]), empty, ordered=True)) == (1, 0, 0)
    assert compare(empty, table(pa.int64(), w=[])).verdict == "mismatch"


def test_row_order_only_when_asked():
    a, b = table(v=[1, 2, 3]), table(v=[1, 3, 2])
    assert compare(a, b).verdict == "match"
    result = compare(a, b, ordered=True)
    assert (counts(result), result.first_difference["position"]) == ((0, 0, 2), 1)


def test_tolerance_is_per_column_and_shown():
    a, b = table(k=[1], v=[1.0], w=[1.0]), table(k=[1], v=[1.25], w=[1.25])
    result = compare(a, b, key=["k"], tolerance={"v": 0.25})
    assert result.first_difference["column"] == "w"
    assert "tolerance v: 0.25" in str(result)
    assert compare(a, b, key=["k"], tolerance={"v": 0.25, "w": 0.25}).verdict == "match"
    assert compare(a, b, key=["k"], tolerance={"v": 0.25, "w": 0.24}).verdict == "mismatch"
    zero = table(v=[0.0]), table(v=[-0.0])
    assert compare(*zero, ordered=True, tolerance={"v": 0}).verdict == "match"
    for bad in (None, NAN, float("inf")):
        r = compare(table(pa.float64(), v=[1.0]), table(pa.float64(), v=[bad]), ordered=True,
                    tolerance={"v": 1e9})
        assert r.verdict == "mismatch"


@pytest.mark.parametrize("options", [
    dict(key=["nope"]), dict(key=[]), dict(key=["k"], ordered=True), dict(tolerance={"v": 1}),
    dict(key=["k"], tolerance={"k": 1}), dict(key=["k"], tolerance={"s": 1}),
    dict(key=["k"], tolerance={"v": -1}), dict(key=["k"], tolerance={"v": NAN}),
])
def test_unclear_requests_are_refused(options):
    a = table(k=[1], v=[1.0], s=["x"])
    with pytest.raises(ValueError):
        compare(a, a, **options)


def test_uncomparable_tables_are_refused():
    lists = pa.table({"v": [[1]]})
    twice = pa.Table.from_arrays([pa.array([1]), pa.array([2])], names=["v", "v"])
    for t in (lists, twice, pa.table({})):
        with pytest.raises(ValueError):
            compare(t, t)


def test_not_proven_never_hides_a_mismatch():
    a, b = table(v=[1]), table(v=[2])
    assert replace(compare(a, a), not_covered=("halves",)).verdict == "not_proven"
    assert replace(compare(a, b), not_covered=("halves",)).verdict == "mismatch"


def damaged(value, type_, rng):
    """A nearby but different value, the kind a migration gets wrong."""
    if value is None:
        return ""  # only text columns have empty values
    if rng.random() < 0.2:
        return None
    if type_ == pa.string():
        return rng.choice([value + " ", " " + value, value + "x", ""])
    if type_ == pa.bool_():
        return not value
    if type_ == pa.date32():
        return value + timedelta(days=rng.choice([-1, 1]))
    if pa.types.is_timestamp(type_):
        return value + timedelta(microseconds=1)
    if type_ == pa.float64():
        return rng.choice([value + 0.001, -0.0 if value == 0 else -value, NAN])
    if pa.types.is_decimal(type_):
        return value + Decimal("0.01")
    return value + rng.choice([-1, 1])


def with_more_types(t):
    """The saved outputs have no floats, decimals or timestamps, so add some."""
    n = range(t.num_rows)
    return (t.append_column("x_float", pa.array([i / 3 for i in n], pa.float64()))
            .append_column("x_decimal", pa.array([Decimal(i) / 4 for i in n], pa.decimal128(12, 2)))
            .append_column("x_time", pa.array([datetime(2026, 1, 1, tzinfo=UTC) + timedelta(hours=i)
                                               for i in n], pa.timestamp("us", tz="UTC"))))


def test_random_damage_is_always_caught():
    rng = random.Random(7)
    tried, caught = {}, {}

    def check(kind, ok):
        tried[kind] = tried.get(kind, 0) + 1
        caught[kind] = caught.get(kind, 0) + bool(ok)

    def shuffled(rows):
        return rng.sample(rows, len(rows))

    assert set(KEYS) == set(JOBS)
    for job, key in KEYS.items():
        saved = with_more_types(pq.read_table(EXPECTED_DIR / f"{job}.parquet"))
        rows = saved.to_pylist()

        def build(new_rows):
            return pa.Table.from_pylist(new_rows, schema=saved.schema)

        def results(new_rows):
            new = build(shuffled(new_rows))
            return compare(saved, new, key=key), compare(saved, new), compare(
                saved, build(new_rows), ordered=True)

        for _ in range(60):
            column, i = rng.choice(saved.column_names), rng.randrange(len(rows))
            value = damaged(rows[i][column], saved.schema.field(column).type, rng)
            keyed, no_key, ordered = results(
                rows[:i] + [rows[i] | {column: value}] + rows[i + 1:])
            check("cell", (counts(keyed) == (1, 1, 0) if column in key
                           else counts(keyed) == (0, 0, 1)
                           and keyed.first_difference["column"] == column)
                  and counts(no_key) == (1, 1, 0) and no_key.first_difference["column"] == column
                  and counts(ordered) == (0, 0, 1) and ordered.first_difference["position"] == i)
        for _ in range(20):
            i = rng.randrange(len(rows))
            keyed, no_key, ordered = results(rows[:i] + rows[i + 1:])
            check("row dropped", counts(keyed) == counts(no_key) == (1, 0, 0)
                  and keyed.first_difference["expected_row"][key[0]] == rows[i][key[0]]
                  and ordered.verdict == "mismatch")
            keyed, no_key, ordered = results(rows[:i] + [rows[i]] + rows[i:])
            check("row duplicated", counts(keyed) == counts(no_key) == (0, 1, 0)
                  and keyed.first_difference["actual_copies"] == 2
                  and ordered.verdict == "mismatch")
            # same row count: one row lost, another doubled
            j = rng.choice([n for n in range(len(rows)) if n != i])
            keyed, no_key, ordered = results(rows[:i] + [rows[j]] + rows[i + 1:])
            check("row replaced by a copy", counts(keyed) == counts(no_key) == (1, 1, 0)
                  and counts(ordered) == (0, 0, 1))
            keyed, no_key, ordered = results(rows)
            check("only shuffled, must match",
                  keyed.verdict == no_key.verdict == ordered.verdict == "match")
            # the same damage in another row order gives the same report
            bad = [r | {"x_decimal": Decimal(rng.randrange(3))} for r in rows]
            check("same report in any order", len({
                str(compare(saved, build(shuffled(bad)), key=key)) for _ in range(2)}) == 1)
    print()
    for kind in tried:
        print(f"{kind}: {caught[kind]} of {tried[kind]}")
    assert caught == tried
