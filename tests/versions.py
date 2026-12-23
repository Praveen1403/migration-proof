"""The final models as plain DuckDB SQL, and wrong versions made from them."""

from legacy.run import JOBS
from proof.run import final_sql

RIGHT = {job: final_sql(job) for job in JOBS}


def swap(job, *changes):
    """The final model of a job with some text replaced: (old, new, old, new, ...)."""
    text = RIGHT[job]
    for old, new in zip(changes[::2], changes[1::2]):
        assert old in text, old
        text = text.replace(old, new)
    return text
