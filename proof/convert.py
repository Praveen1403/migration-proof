"""Turn an old job into one DuckDB SELECT: sqlglot for SQL, and the local model for the rest.

Nothing here judges the result. The text that comes out is untrusted until proof/sandbox.py has
checked it, and only proof/compare.py gives a verdict.
"""

import json
import re
import urllib.request

import sqlglot
from sqlglot.optimizer.annotate_types import annotate_types
from sqlglot.optimizer.qualify import qualify

from legacy.run import PG_TYPES

MODEL = "qwen2.5-coder:14b"
OLLAMA = "http://127.0.0.1:11434"
OPTIONS = {"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 2000}
SYSTEM = """You convert an old data job into one DuckDB query.

Answer with exactly one SELECT statement (WITH is allowed) in one ```sql block, and nothing else.
Read only the input tables listed. The result must be equal to what the old job returns: the same
column names, column order, column types and rows.

Where DuckDB differs from the old engines:
- `/` on integers gives a double. `//` cuts toward zero, as Postgres integer division does.
- round() takes halves away from zero. round_even(x, 0) takes them to the even number, as
  numpy and pandas do.
- sum() of integers is HUGEINT, and round() of a decimal is DECIMAL. Cast to the old type.
- trim and rtrim with one argument also remove non-breaking and other wide spaces, but not tabs or
  newlines. Postgres trim and rtrim remove only ' '. Python strip and rstrip remove every blank
  character. Give the characters as a second argument.
- upper and lower treat a few non-English letters differently from Postgres and pandas.
- Empty values sort last. Postgres puts them first in a DESC sort.
- A pandas merge matches an empty key to an empty key; a SQL join does not. A pandas groupby
  drops empty keys.
- A Python date is DATE, pandas int64 is BIGINT and pandas text is VARCHAR.
"""


def schemas_of(inputs):
    return {name: {f.name: PG_TYPES[f.type] for f in table.schema}
            for name, table in inputs.items()}


def sqlglot_sql(text, schemas):
    """Postgres to DuckDB. The column types let sqlglot translate integer division."""
    tree = qualify(sqlglot.parse_one(text, read="postgres"), schema=schemas, dialect="postgres")
    return annotate_types(tree, schema=schemas, dialect="postgres").sql("duckdb", pretty=True)


def prompt(kind, code, schemas, previous=None, feedback=None):
    """Everything the model is given: the job, the input columns and, on a retry, one finding."""
    tables = "\n".join(f"- {name}({', '.join(f'{c} {t}' for c, t in columns.items())})"
                       for name, columns in schemas.items())
    what = ("The old job is a Postgres query:" if kind == "sql" else
            "The old job is Python. run() gets the input tables as pandas DataFrames, by name, "
            "and returns the result:")
    text = f"{what}\n\n```{kind}\n{code}```\n\nInput tables:\n{tables}\n"
    if previous is not None:
        text += (f"\nYour earlier answer was wrong:\n\n```sql\n{previous}\n```\n\n"
                 f"What the checker found:\n{feedback}\n\nWrite a corrected query.\n")
    return text


def sql_of(answer):
    blocks = re.findall(r"```(?:sql)?[ \t]*\n(.*?)```", answer, re.DOTALL | re.IGNORECASE)
    return (blocks[0] if len(blocks) == 1 else answer).strip()


def ollama(path, body=None):
    request = urllib.request.Request(
        OLLAMA + path, data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=600) as response:  # noqa: S310 - fixed local URL
        return json.load(response)


def ask(text):
    """One call to the local model, with everything needed to compare a later run."""
    digest = next((m["digest"] for m in ollama("/api/tags")["models"] if m["name"] == MODEL), None)
    if digest is None:
        raise SystemExit(f"{MODEL} is not installed")
    reply = ollama("/api/generate", {"model": MODEL, "system": SYSTEM, "prompt": text,
                                     "options": OPTIONS, "stream": False})
    return {"model": MODEL, "digest": digest, "options": OPTIONS, "system": SYSTEM,
            "prompt": text, "answer": reply["response"], "done_reason": reply.get("done_reason")}
