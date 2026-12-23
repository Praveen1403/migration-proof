"""One job from start to verdict.

`prepare` needs Postgres: it builds the edge data and runs the old job on normal and edge data.
`prove` needs no database: it converts the job, runs the result through dbt, compares, and writes
reports/<job>.md. REPLAY=1 takes the model's recorded answers instead of calling it.

There are two stages, and both get the same proof. The automatic conversion is written to
dbt/models/automatic/. The corrected version in dbt/models/corrected/ is only read, never written.
"""

import json
import os
import pickle
import subprocess
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

import duckdb
import jinja2

from legacy.run import JOBS, ROOT, connect, run_job
from proof import convert, sandbox
from proof.compare import compare
from proof.testdata import ODD_DAYS, ODD_NUMBERS, ODD_TEXT, build, normal_inputs

DBT, REPORTS, WORK = ROOT / "dbt", ROOT / "reports", ROOT / ".work"
MODEL_TRIES_AFTER_FIRST = 3
CORRECTED_BY = "Corrected with AI help, not yet reviewed by a person"
KEYS = {
    "stg_customers": ["customer_id"], "stg_products": ["sku"], "stg_orders": ["order_id"],
    "stg_order_lines": ["order_id", "line_no"], "stg_coupons": ["coupon_code"],
    "dim_customer": ["customer_key"], "dim_product": ["product_key"], "dim_date": ["date_day"],
    "stg_order_charges": ["order_id", "line_no"], "fact_sales": ["order_id", "line_no"],
}


def code_of(job):
    kind = JOBS[job][0]
    return (ROOT / "legacy" / kind / f"{job}{'.sql' if kind == 'sql' else '.py'}").read_text()


def prepare(jobs):
    WORK.mkdir(exist_ok=True)
    with connect() as conn:
        for job in jobs:
            data = build(job, conn)
            cases = {name: (inputs, run_job(job, inputs, conn))
                     for name, inputs in (("normal", normal_inputs(job)), ("edge", data.inputs))}
            (WORK / f"{job}.pickle").write_bytes(pickle.dumps((data, cases)))
            print(f"{job}: edge data ready")


def judge(job, data, cases, new_of):
    """Compare the new job with the old on both data sets. `new_of` runs it on some inputs."""
    results = {}
    for name, (inputs, old) in cases.items():
        new = new_of(inputs)
        try:
            results[name] = compare(old, new, key=KEYS[job])
        except Exception as e:  # the new table is untrusted: a list column, a name used twice
            raise sandbox.Failed(f"the output cannot be compared: {e}") from e
    results["edge"] = replace(results["edge"], not_covered=data.not_covered)
    verdicts = {r.verdict for r in results.values()}
    verdict = next(v for v in ("mismatch", "not_proven", "match") if v in verdicts)
    return verdict, results


def feedback_from(results):
    """What the model may learn: column and type differences, and the first differing row."""
    for name in ("normal", "edge"):
        result = results[name]
        if result.verdict != "mismatch":
            continue
        lines = [f"missing column {c}" for c in result.missing_columns]
        lines += [f"extra column {c}" for c in result.extra_columns]
        lines += [f"column {c} must have type {old}, not {new}"
                  for c, old, new in result.type_differences]
        if d := result.first_difference:
            lines.append({"changed": "a row differs", "missing": "a row is missing",
                          "extra": "there is a row too many"}[d["kind"]]
                         + (f" in column {d['column']}" if d["column"] else ""))
            lines += [f"{title}: {row!r}" for title, row in (
                ("old job's row", d["expected_row"]), ("your row", d["actual_row"]))
                if row is not None]
        return "\n".join(lines)


def attempt(job, data, cases, who, text):
    entry = {"by": who, "sql": text, "verdict": None, "results": {}, "feedback": None}
    try:
        verdict, results = judge(job, data, cases, lambda inputs: sandbox.run(text, inputs))
    except (sandbox.Rejected, sandbox.Failed) as e:
        entry["verdict"] = "rejected" if isinstance(e, sandbox.Rejected) else "failed"
        entry["feedback"] = f"{entry['verdict']}: {e}"
    else:
        entry |= {"verdict": verdict, "results": {k: str(v) for k, v in results.items()},
                  "feedback": feedback_from(results)}
    return entry


def convert_job(job, data, cases, ask):
    """Attempts until one is not a mismatch, or the model has had its tries."""
    kind, schemas = JOBS[job][0], convert.schemas_of(cases["normal"][0])
    attempts, calls = [], []
    if kind == "sql":
        try:
            text = convert.sqlglot_sql(code_of(job), schemas)
        except Exception as e:  # noqa: BLE001 - any sqlglot error means: ask the model
            attempts.append({"by": "sqlglot", "sql": "", "verdict": "failed", "results": {},
                             "feedback": f"failed: {type(e).__name__}"})
        else:
            attempts.append(attempt(job, data, cases, "sqlglot", text))
    limit = len(attempts) + MODEL_TRIES_AFTER_FIRST + (not attempts)
    while len(attempts) < limit and not (
            attempts and attempts[-1]["verdict"] in ("match", "not_proven")):
        last = attempts[-1] if attempts else {}
        calls.append(ask(convert.prompt(kind, code_of(job), schemas,
                                        last.get("sql"), last.get("feedback"))))
        attempts.append(attempt(job, data, cases, "model", convert.sql_of(calls[-1]["answer"])))
    return attempts, calls


def model(job, stage):
    return DBT / "models" / stage / f"{job}.sql"


def final_sql(job):
    """The final model as plain SQL: the corrected version, or the automatic one if none exists."""
    path = model(job, "corrected")
    path = path if path.exists() else model(job, "automatic")
    macros = "".join(p.read_text() for p in sorted((DBT / "macros").glob("*.sql")))
    text = jinja2.Environment(undefined=jinja2.StrictUndefined).from_string(  # noqa: S701 - SQL
        macros + path.read_text()).render(ref=lambda name: name)
    return sandbox.check(text.strip(), JOBS[job][1])


def placeholder(job):
    """Keeps the dbt project readable when a job has no converted model."""
    model(job, "automatic").write_text(
        f"SELECT error('no converted model: see reports/{job}.md') AS missing\n")


def write_model(job, text):
    refs = "".join(f"-- depends_on: {{{{ ref('{name}') }}}}\n" for name in JOBS[job][1])
    model(job, "automatic").write_text(refs + sandbox.check(text, JOBS[job][1]) + "\n")


def dbt_run(job, inputs, stage="automatic"):
    """Run a job's model on these inputs, in a throwaway database. `stage`: automatic or final."""
    with tempfile.TemporaryDirectory() as folder:
        database = Path(folder) / "proof.duckdb"
        with duckdb.connect(database, config={"TimeZone": "UTC"}) as db:
            for name, table in inputs.items():
                db.register("given", table)
                db.execute(f'CREATE TABLE "{name}" AS SELECT * FROM given')  # noqa: S608
                db.unregister("given")
        try:
            done = subprocess.run(
                [Path(sys.executable).parent / "dbt", "run", "--select", job, "--project-dir", DBT,
                 "--profiles-dir", DBT, "--target-path", f"{folder}/target",
                 "--log-path", f"{folder}/logs"],
                cwd=DBT, capture_output=True, text=True, timeout=180, check=False,
                env=os.environ | {"PROOF_DB": str(database), "PROOF_EXTERNAL_ACCESS": "false",
                                  "PROOF_MODELS": stage, "DO_NOT_TRACK": "1"})
        except subprocess.TimeoutExpired:
            raise sandbox.Failed("dbt run was stopped after 180 seconds") from None
        if done.returncode:
            raise sandbox.Failed(f"dbt run failed:\n{done.stdout[-2000:]}")
        with duckdb.connect(database, config={"TimeZone": "UTC"}) as db:
            return db.sql(f'SELECT * FROM "{job}"').to_arrow_table()  # noqa: S608


def bullets(items):
    return "".join(f"- {item}\n" for item in items) or "- none\n"


ODD_VALUES = f"""Every input column got these values, one at a time, unless listed above as refused:

- any type: NULL
- text: {", ".join(ODD_TEXT)}, and near misses of a text the job's filter compares with
- numbers: {", ".join(map(str, ODD_NUMBERS))}
- dates and times: {", ".join(map(str, ODD_DAYS))}

Every table also got two equal rows, and two rows with the same key. Two odd values in one row, and
any other value, were not tried on purpose.
"""


def result_lines(results):
    return "".join(f"- {name} data: {result}\n" for name, result in results.items())


def report(job, data, attempts, calls, automatic, corrected):
    text = f"""# {job}: automatic {automatic["verdict"]}, corrected {corrected["verdict"]}

- Old job: `legacy/{JOBS[job][0]}/{job}`
- Automatic conversion: `dbt/models/automatic/{job}.sql`, by **{automatic["by"]}**, \
{len(attempts)} attempts ({len(calls)} model calls)
- Corrected version: {corrected["file"]}
- Reviewed by a person: no

## Verdict of the automatic conversion: {automatic["verdict"]}

{automatic["note"]}

{result_lines(automatic["results"])}
## Verdict of the corrected version: {corrected["verdict"]}

{corrected["note"]}

{result_lines(corrected["results"])}
## Not tested: the old job refuses it ({len(data.not_tested)})

On these rows the old job fails, changes its output types, or gives a result that depends on the
order of its input. So there is no right answer to compare with. They are not part of the verdict:
a `match` says nothing about them.

{bullets(data.not_tested)}
## Not tested: no input can show it ({len(data.impossible)})

Also not part of the verdict.

{bullets(data.impossible)}
## Places in the old job's code that the edge rows did not reach ({len(data.not_covered)})

With one or more of these, a `match` becomes `not_proven`.

{bullets(data.not_covered)}"""
    text += "\n## What it was tested on\n\n"
    text += f"Edge rows added: {data.edge_rows}\n\n{ODD_VALUES}\n"
    text += "Wrong versions of the old job that the edge rows expose:\n\n" + bullets(data.covered)
    text += "\n## Attempts of the automatic conversion\n"
    for number, a in enumerate(attempts, 1):
        text += f"\n### {number}. {a['by']}: {a['verdict']}\n\n```sql\n{a['sql']}\n```\n\n"
        text += result_lines(a["results"])
        if not a["results"]:
            text += f"- {a['feedback']}\n"
    text += "\n## What the model was given\n\n"
    if calls:
        first = calls[0]
        text += (f"Model `{first['model']}`, digest `{first['digest']}`, options "
                 f"`{json.dumps(first['options'])}`.\n\n"
                 "A fixed instruction, the old job's code, and the input tables' names and column "
                 "types. A retry adds its own earlier query and one finding: column or type "
                 "differences and the first differing row (old and new), which can come from the "
                 "edge data, or the error message. It got no other rows, no saved output and no "
                 f"verdict. Every prompt and answer is in `reports/calls/{job}.json`.\n")
    else:
        text += "Nothing: the model was not called.\n"
    (REPORTS / f"{job}.md").write_text(text)


def prove_stage(job, data, cases, stage):
    """The verdict on what dbt makes of the job's model."""
    try:
        if stage == "final":
            final_sql(job)  # the same rules as for the model's answers
        verdict, results = judge(job, data, cases, lambda inputs: dbt_run(job, inputs, stage))
    except (sandbox.Rejected, sandbox.Failed) as e:
        print(f"{job}: {e}")
        return {"verdict": "not_proven", "results": {},
                "note": "There was no table to compare, so nothing is proven."}
    return {"verdict": verdict, "results": {k: str(v) for k, v in results.items()},
            "note": "From the output of `dbt run`."}


def prove_corrected(job, data, cases, automatic):
    path = model(job, "corrected")
    if not path.exists():
        kept = automatic["verdict"] == "match"
        return automatic | {
            "change": "nothing, the automatic version is used" if kept else "not corrected yet",
            "file": "none", "note": "The automatic version is the final one."}
    change = path.read_text().splitlines()[0].removeprefix("-- Corrected: ")
    return prove_stage(job, data, cases, "final") | {
        "change": change,
        "file": f"`dbt/models/corrected/{job}.sql`. {CORRECTED_BY}. What was wrong: {change}"}


def prove(job, ask):
    data, cases = pickle.loads((WORK / f"{job}.pickle").read_bytes())  # noqa: S301 - our own file
    placeholder(job)
    attempts, calls = convert_job(job, data, cases, ask)
    (REPORTS / "calls" / f"{job}.json").write_text(json.dumps(calls, indent=1) + "\n")
    ran = [a for a in attempts if a["results"]]
    automatic = {"verdict": "not_proven", "results": {}, "by": "nobody",
                 "note": "No converted query could be run, so nothing was compared."}
    if ran:
        # the last query that ran; the loop stops as soon as one is not a mismatch
        write_model(job, ran[-1]["sql"])
        automatic = prove_stage(job, data, cases, "automatic") | {"by": ran[-1]["by"]}
    corrected = prove_corrected(job, data, cases, automatic)
    report(job, data, attempts, calls, automatic, corrected)
    print(f"{job:18} automatic {automatic['verdict']:10} by {automatic['by']:8} "
          f"tries {len(attempts)}  corrected {corrected['verdict']}")
    return dict(job=job, verdict=automatic["verdict"], by=automatic["by"], tries=len(attempts),
                calls=len(calls), corrected=corrected["verdict"], change=corrected["change"],
                impossible=data.impossible, not_tested=data.not_tested)


def summary_row(x):
    return (f"| [{x['job']}]({x['job']}.md) | {x['verdict']} | {x['corrected']} | {x['by']} "
            f"| {x['tries']} | {x['calls']} | {len(x['not_tested']) + len(x['impossible'])} |\n")


def summary(lines):
    text = ("# Verdicts\n\n| Job | Automatic conversion | Corrected version | Converted by "
            "| Attempts | Model calls | Not tested |\n" + "|---" * 7 + "|\n")
    text += "".join(map(summary_row, lines))
    text += (f"\nThe corrected versions are the final models. {CORRECTED_BY}. Both columns come "
             "from the same proof.\n\n"
             "## What was wrong in the automatic conversion, and is corrected\n\n")
    text += bullets(f"{x['job']}: {x['change']}" for x in lines)
    text += ("\n## Not tested\n\nA `match` says nothing about these: the old job refuses such "
             "rows, or no input can show the difference. Each report says what was tried.\n")
    for x in lines:
        if items := (*x["not_tested"], *x["impossible"]):
            text += f"\n### {x['job']}\n\n{bullets(items)}"
    (REPORTS / "summary.md").write_text(text)


def recorded(job):
    """A stand-in for the model that gives back the answers of the last run."""
    calls = json.loads((REPORTS / "calls" / f"{job}.json").read_text())

    def ask(text):
        for call in calls:
            if call["prompt"] == text and call["system"] == convert.SYSTEM:
                return call
        raise SystemExit(f"{job}: no recorded answer for this prompt; run without REPLAY")
    return ask


def prove_all(jobs):
    (REPORTS / "calls").mkdir(parents=True, exist_ok=True)
    for job in JOBS:
        if not model(job, "automatic").exists():
            placeholder(job)
    replay = os.environ.get("REPLAY") == "1"
    loaded = [] if replay else [m["name"] for m in convert.ollama("/api/ps")["models"]]
    if [m for m in loaded if m != convert.MODEL]:
        raise SystemExit(f"another model is loaded ({', '.join(loaded)}); try again later")
    # so that a run that stops half-way never leaves an old verdict behind
    for job in jobs:
        (REPORTS / f"{job}.md").unlink(missing_ok=True)
    overview = REPORTS / "summary.md"
    if len(jobs) == len(JOBS):
        overview.unlink(missing_ok=True)
    try:
        lines = [prove(job, recorded(job) if replay else convert.ask) for job in jobs]
    finally:
        # free the memory, but never unload a model that was there before us
        if not replay and not loaded:
            subprocess.run(["ollama", "stop", convert.MODEL], capture_output=True, check=False)
    if len(jobs) == len(JOBS):
        summary(lines)
    elif overview.exists() and any(summary_row(x) not in overview.read_text() for x in lines):
        overview.unlink()
        print("reports/summary.md no longer fits and was removed: run `make prove-all`")


if __name__ == "__main__":
    command, *names = sys.argv[1:]
    if unknown := set(names) - set(JOBS):
        raise SystemExit(f"unknown job: {', '.join(unknown)}")
    {"prepare": prepare, "prove": prove_all}[command](names or list(JOBS))
