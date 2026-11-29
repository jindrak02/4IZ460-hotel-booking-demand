"""Minimal KL-Miner (GUHA) implementation built on Kendall's tau-b.

KL-Miner mines KL-relations ``R ~ C / chi`` where

* ``R`` is a categorical row attribute with categories r_1 ... r_K,
* ``C`` is a categorical column attribute with categories c_1 ... c_L,
* ``chi`` is a condition (a conjunction of ``attribute(value)`` literals) that
  selects the sub-matrix M/chi,
* ``~`` is a KL-quantifier: a {0, 1}-valued function of the K x L contingency
  table of R and C computed on M/chi.

A relation is valid when every quantifier in the conjunction holds.
Categories of R and C are ordered by their sorted string values (the
categorized dataset carries numeric prefixes such as ``1_0-7``), or by an
explicit order passed in.

As in LISp-Miner, every ``attribute(value)`` literal is precomputed once as a
boolean vector (the "bit string"); a condition is evaluated by AND-ing the
vectors of its literals.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from itertools import combinations, product

import numpy as np
import pandas as pd
from scipy.stats import kendalltau


# --- Contingency table statistics -------------------------------------------


def kendall_tau_b(table: np.ndarray) -> float:
    """Kendall's tau-b of a K x L contingency table {n_ij}.

    tau_b = 2 (P - Q) / sqrt((n^2 - sum_i n_i*^2) (n^2 - sum_j n_*j^2))

    P = sum_ij n_ij * sum_{k>i, l>j} n_kl   (concordant pairs)
    Q = sum_ij n_ij * sum_{k>i, l<j} n_kl   (discordant pairs)

    Returns NaN when a margin is constant (the denominator is zero).
    """
    t = np.asarray(table, dtype=float)
    n = t.sum()

    # below_right[i, j] = sum of n_kl with k > i and l > j;
    # below_left[i, j]  = sum of n_kl with k > i and l < j.
    suffix = t[::-1].cumsum(axis=0)[::-1]  # rows k >= i
    rows_below = np.vstack([suffix[1:], np.zeros((1, t.shape[1]))])  # rows k > i
    right = rows_below[:, ::-1].cumsum(axis=1)[:, ::-1]  # cols l >= j
    below_right = np.hstack([right[:, 1:], np.zeros((t.shape[0], 1))])
    left = rows_below.cumsum(axis=1)  # cols l <= j
    below_left = np.hstack([np.zeros((t.shape[0], 1)), left[:, :-1]])

    concordant = (t * below_right).sum()
    discordant = (t * below_left).sum()

    denominator = (n**2 - (t.sum(axis=1) ** 2).sum()) * (n**2 - (t.sum(axis=0) ** 2).sum())
    if denominator <= 0:
        return float("nan")
    return float(2 * (concordant - discordant) / np.sqrt(denominator))


def tau_b_pvalue(table: np.ndarray) -> float:
    """Two-sided p-value of H0: tau_b = 0 (scipy's asymptotic test with ties)."""
    t = np.asarray(table, dtype=int)
    rows, cols = np.indices(t.shape)
    x = np.repeat(rows.ravel(), t.ravel())
    y = np.repeat(cols.ravel(), t.ravel())
    if len(np.unique(x)) < 2 or len(np.unique(y)) < 2:
        return float("nan")
    return float(kendalltau(x, y, variant="b").pvalue)


def bootstrap_tau_b(
    table: np.ndarray, n_boot: int = 2000, seed: int | None = 0
) -> np.ndarray:
    """Bootstrap distribution of tau_b.

    Resampling n rows with replacement is equivalent to drawing a new table
    from Multinomial(n, n_ij / n), so we never touch the raw rows.
    """
    t = np.asarray(table, dtype=int)
    rng = np.random.default_rng(seed)
    n = int(t.sum())
    draws = rng.multinomial(n, t.ravel() / n, size=n_boot)
    return np.array([kendall_tau_b(d.reshape(t.shape)) for d in draws])


def column_share(table: np.ndarray, column: int = -1) -> np.ndarray:
    """Share of the given column in every row (NaN for empty rows)."""
    t = np.asarray(table, dtype=float)
    totals = t.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(totals > 0, t[:, column] / totals, np.nan)


# --- KL-quantifiers ---------------------------------------------------------

# Each quantifier maps a K x L table to a number; a task compares it with
# a threshold using ">=" (the usual LISp-Miner semantics for lower bounds).
QUANTIFIERS: dict[str, Callable[[np.ndarray], float]] = {
    "SUM": lambda t: float(np.asarray(t).sum()),
    "TauB": kendall_tau_b,
}


# --- Miner ------------------------------------------------------------------


@dataclass
class KLResult:
    """Output of one KL-Miner task."""

    row: str
    col: str
    row_categories: list[str]
    col_categories: list[str]
    quantifiers: dict[str, float]
    # One line per evaluated condition: quantifier values and validity.
    relations: pd.DataFrame
    # Contingency table of every evaluated condition, keyed by condition text.
    tables: dict[str, np.ndarray] = field(repr=False)

    @property
    def hypotheses(self) -> pd.DataFrame:
        """Valid relations only (all quantifiers hold), strongest TauB first."""
        valid = self.relations[self.relations["valid"]]
        return valid.sort_values("TauB", ascending=False) if "TauB" in valid else valid

    def table(self, condition: str) -> pd.DataFrame:
        """Contingency table of a condition with category labels."""
        return pd.DataFrame(
            self.tables[condition], index=self.row_categories, columns=self.col_categories
        )


def condition_text(literals: Sequence[tuple[str, str]]) -> str:
    """``[("hotel", "City Hotel")] -> "hotel(City Hotel)"``; empty -> ``"(none)"``."""
    return " ∧ ".join(f"{a}({v})" for a, v in literals) or "(none)"


def kl_miner(
    df: pd.DataFrame,
    row: str,
    col: str,
    condition: Sequence[str] = (),
    quantifiers: dict[str, float] | None = None,
    cond_minlen: int = 1,
    cond_maxlen: int | None = None,
    row_order: Sequence[str] | None = None,
    col_order: Sequence[str] | None = None,
    base_mask: pd.Series | None = None,
) -> KLResult:
    """Evaluate every relation ``row ~ col / chi``.

    ``chi`` ranges over all conjunctions of ``cond_minlen`` to ``cond_maxlen``
    distinct attributes from ``condition``, each fixed to one of its values.
    ``cond_minlen=0`` includes the empty condition (the whole data matrix).
    Conditions that select no rows are skipped.

    ``base_mask`` restricts the data matrix M before mining (e.g. to study
    a fixed sub-population); it is applied to every condition.
    """
    quantifiers = dict(quantifiers or {})
    unknown = set(quantifiers) - set(QUANTIFIERS)
    if unknown:
        raise ValueError(f"Unknown quantifiers: {sorted(unknown)}")
    cond_maxlen = len(condition) if cond_maxlen is None else cond_maxlen

    row_categories = list(row_order or sorted(df[row].dropna().unique()))
    col_categories = list(col_order or sorted(df[col].dropna().unique()))
    row_codes = pd.Categorical(df[row], categories=row_categories).codes
    col_codes = pd.Categorical(df[col], categories=col_categories).codes
    base = np.ones(len(df), dtype=bool) if base_mask is None else base_mask.to_numpy(bool)
    # pandas may hand out read-only views, so build a new array instead of "&=".
    base = base & (row_codes >= 0) & (col_codes >= 0)

    # Bit strings: one boolean vector per attribute(value) literal.
    bits = {
        (a, v): (df[a] == v).to_numpy()
        for a in condition
        for v in sorted(df[a].dropna().unique())
    }
    values = {a: sorted(df[a].dropna().unique()) for a in condition}

    records, tables = [], {}
    for length in range(cond_minlen, cond_maxlen + 1):
        for attributes in combinations(condition, length):
            for chosen in product(*(values[a] for a in attributes)):
                literals = list(zip(attributes, chosen))
                mask = base.copy()
                for literal in literals:
                    mask &= bits[literal]
                if not mask.any():
                    continue

                table = np.zeros((len(row_categories), len(col_categories)), dtype=int)
                np.add.at(table, (row_codes[mask], col_codes[mask]), 1)

                text = condition_text(literals)
                record = {"condition": text, **dict(literals)}
                record.update({name: QUANTIFIERS[name](table) for name in QUANTIFIERS})
                record["valid"] = all(
                    record[name] >= threshold for name, threshold in quantifiers.items()
                )
                records.append(record)
                tables[text] = table

    relations = pd.DataFrame(records)
    return KLResult(
        row=row,
        col=col,
        row_categories=row_categories,
        col_categories=col_categories,
        quantifiers=quantifiers,
        relations=relations,
        tables=tables,
    )
