"""Row filters (where) are checked before pandas' query, which with engine='python'
also runs calls and attributes (review 2026-12-17)."""
from __future__ import annotations

import pandas as pd
import pytest

from pyfigures.safe_where import UnsafeWhere, check_where, ensure_where

FILTERS = [
    "day == 14", "day == 1", "age > 2", "sex == 'male'", 'sex == "female"',
    "`cell type` in ['a', 'b']", "genotype not in ('WT',)", "x > -1 and not flag",
    "(day >= 3) & (area < 2.5) | (genotype == 'KO')", "~flag", "area * 2 > depth + 1",
    "day != 7 or day == 14", "value % 2 == 0", "name == None", "ok == True",
]

PAYLOADS = [
    "@os.system('calc') == 0", "day == @x", "__import__('os').system('x')",
    "day.__class__ == 1", "df.eval('1')", "open('f').read() == ''", "[x for x in day]",
    "(lambda: 1)() == 1", "day[0] == 1", "__builtins__ == 1", "2 ** 2 ** 100 > 1",
    "f'{day}' == '1'", "1 if day else 0", "(y := 1) == 1",
]


@pytest.mark.parametrize("expr", FILTERS)
def test_plain_filters_pass(expr):
    assert check_where(expr) is None
    assert ensure_where(expr) == expr


@pytest.mark.parametrize("expr", PAYLOADS)
def test_code_is_refused(expr):
    why = check_where(expr)
    assert why and "row filter" in why, (expr, why)
    with pytest.raises(UnsafeWhere):
        ensure_where(expr)


def test_empty_and_odd_input():
    assert check_where(None) is None and check_where("") is None
    assert check_where(14) and check_where("x" * 2000)
    assert "not valid" in check_where("day ==")


def test_a_passing_filter_still_works_in_pandas():
    df = pd.DataFrame({"day": [1, 14, 14], "cell type": ["a", "b", "c"], "flag": [True, False, True]})
    for expr, n in (("day == 14", 2), ("`cell type` in ['a', 'b']", 2), ("~flag", 1)):
        assert len(df.query(ensure_where(expr), engine="python")) == n
