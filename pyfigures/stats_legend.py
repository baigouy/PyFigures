"""The statistics of a figure's data plots, written for its legend.

User, 2026-11-19: the two-way ANOVA printed under a grouped plot "is really not
elegant"; it belongs in the text that goes with the figure, which the user can edit.
So a figure shows stars, and this writes the paragraph that explains them: for each
data plot (by its panel letter) the test, its result, n, and once the meaning of the
stars. It is inserted into the caption only when asked (caption dialog button, MCP
add_statistics_to_caption); the text inserted is remembered beside the caption, so
an update replaces it only while the user has not edited it, and a caption whose
statistics no longer match the plots is reported, never rewritten behind the user's
back.
"""
from __future__ import annotations

import os
import xml.etree.ElementTree as ET

STAR_KEY = "*p < 0.05, **p < 0.01, ***p < 0.001, ****p < 0.0001"
HEAD = "Statistics: "


def _p(p) -> str:
    if p is None or p != p:
        return "p = n/a"
    if p < 0.0001:
        return "p < 0.0001"
    text = f"{p:.2g}" if p < 0.01 else f"{p:.2f}".rstrip("0").rstrip(".")
    # never rounded up onto a star's threshold: p = 0.0496 read "p = 0.05" beside a
    # star and the key "*p < 0.05" (review 2026-12-17); more digits until it is below
    for digits in (3, 4, 5):
        if not any(p < t <= float(text) for t in (0.05, 0.01, 0.001)):
            break
        text = f"{p:.{digits}g}"
    return f"p = {text}"


def _test_name(test: str) -> str:
    """'One-way ANOVA + Tukey HSD' -> 'one-way ANOVA followed by Tukey's HSD test'."""
    t = str(test or "")
    t = t.replace(" + ", " followed by ").replace("Tukey HSD", "Tukey's HSD test")
    t = t.replace("Games-Howell", "the Games-Howell test")
    t = t.replace("Dunn's test", "Dunn's test (Bonferroni)") if "Bonferroni" not in t else t
    proper = ("Mann", "Welch", "Kruskal", "Pearson", "Spearman", "Wilcoxon", "Friedman", "Dunnett", "Student")
    return t if t.startswith(proper) else t[:1].lower() + t[1:]


def _tested(rec: dict) -> bool:
    return str(rec.get("test") or "none") != "none"


def _omnibus(rec: dict) -> str:
    o = rec.get("omnibus") or {}
    if o.get("p") is None:
        return ""
    name = {"chi2": "χ²"}.get(o.get("stat_name"), o.get("stat_name") or "")
    return f" ({name} = {o['stat']:.3g}, {_p(o['p'])})" if o.get("stat") is not None else f" ({_p(o['p'])})"


def _n_text(groups: dict | None) -> str:
    if not groups:
        return ""
    ns = sorted(set(groups.values()))
    if len(ns) == 1:
        return f"n = {ns[0]} per group"
    return "n = " + ", ".join(f"{n} ({g})" for g, n in groups.items())


def _factor_names(spec: dict):
    try:
        from staplot import api
        from pyfigures.assistant.plot_info import _sel
        gt = api.grouped_table_from_csv(spec["csv"], **_sel(spec))
        names = getattr(gt, "factor_names", None)
        if names:
            return str(names[0]), str(names[1])
    except Exception:
        pass
    return "factor A", "factor B"


def _levels(spec: dict, factor: str) -> set:
    """The levels of factor A (the colours) of a two-factor plot, as text."""
    try:
        from staplot import api
        from pyfigures.assistant.plot_info import _sel
        return {str(g) for g in api.grouped_table_from_csv(spec["csv"], **_sel(spec)).col_groups}
    except Exception:
        return set()


def _effects(rec: dict, a: str, b: str) -> str:
    shown = {"factor A": a, "factor B": b, "A x B": f"{a} × {b}"}
    # ω² is in the statistics only when the plot asks for its effect sizes
    parts = [f"{shown.get(e['effect'], e['effect'])} {_p(e['p'])}" + (f", {_omega(e)}" if _omega(e) else "")
             for e in rec.get("effects") or [] if e.get("p") is not None]
    return "two-way ANOVA (" + "; ".join(parts) + ")" if parts else "two-way ANOVA"


def _signed(v, digits: int = 3) -> str:
    """A number for the text: 12345, 2.13, −0.4 (a true minus sign, no 1.2e+04)."""
    return (f"{v:.0f}" if 100 <= abs(v) < 1e7 else f"{v:.{digits}g}").replace("-", "−")


def _range(ci, digits: int = 3) -> str:
    return "" if not ci else f" [{_signed(ci[0], digits)}, {_signed(ci[1], digits)}]"


def _one_effect(e: dict) -> str:
    """'2.1 [0.4, 3.8], Hedges' g = 1.2 [0.2, 2.2]'."""
    text = _signed(e["difference"]) + _range(e.get("difference_ci"))
    if e.get("g") is not None:
        text += f", Hedges' {e.get('g_name') or 'g'} = {_signed(e['g'])}{_range(e.get('g_ci'))}"
    return text


def _omega(o: dict) -> str:
    if o.get("omega2") is None:
        return ""
    return f"{'partial ' if o.get('partial') else ''}ω² = {o['omega2']:.2g}{_range(o.get('omega2_ci'), 2)}"


def _effect_sizes(rec: dict, spec: dict) -> str:
    """The effect sizes of a plot that asks for them (effect_size): '; effect sizes (95% CI): ...'."""
    if not spec.get("effect_size"):
        return ""
    if spec["kind"] == "scatter" and rec.get("r_ci"):
        return f" (95% CI{_range(rec['r_ci'], 2)})"
    parts, notes = [], []
    # only the pairs whose brackets are drawn, when they were chosen
    chosen = {frozenset((_shown(a, spec), _shown(b, spec))) for a, b in spec.get("pairs") or []}

    def add(r, where=""):
        omega = _omega(r.get("omnibus") or {})
        if omega:
            parts.append(where + omega)
        if r.get("r_ci"):
            parts.append(f"{where}r = {_signed(r['r'], 2)}{_range(r['r_ci'], 2)}")
        for e in r.get("effects") or []:
            if where and _omega(e):                      # a single plot says them beside the p-values
                a, b = _factor_names(spec)
                name = {"factor A": a, "factor B": b, "A x B": f"{a} × {b}"}.get(e["effect"], e["effect"])
                parts.append(f"{where}{name} {_omega(e)}")
        found = [c for c in r.get("comparisons") or [] if c.get("effect")
                 and (not chosen or frozenset((str(c["a"]).lower(), str(c["b"]).lower())) in chosen)]
        parts.extend(f"{where}{c['b']} minus {c['a']} {_one_effect(c['effect'])}" for c in found)
        parts.extend(f"{where}{c['x']}: {c['b']} minus {c['a']} {_one_effect(c['effect'])}"
                     for c in r.get("split_comparisons") or [] if c.get("effect"))
        # a pair's difference has the interval that goes with its corrected p; g and ω² a plain one
        adjusted = str(r.get("effect_ci") or "").partition(", ")[2]
        if found and adjusted and adjusted not in notes:
            notes.append(adjusted)
        for w in r.get("within_x") or []:
            add({k: v for k, v in w.items() if k != "omnibus"}, f"{where}{w['x']}: ")
    add(rec)
    for name, r in (rec.get("facets") or {}).items():
        add(r, f"{name}: ")
    if not parts:
        return ""
    note = f"; differences {' or '.join(notes)}" if notes else ""
    return f"; effect sizes (difference of means, 95% CI{note}): " + "; ".join(parts)


def _shown(name, spec: dict) -> str:
    """The name a group is shown with, in lower case."""
    return {str(k).lower(): str(v) for k, v in (spec.get("rename") or {}).items()}.get(str(name).lower(),
                                                                                      str(name)).lower()


def _series_sentence(rec: dict, kind: str) -> str:
    """The sentence of a survival, volcano or ROC plot."""
    if kind == "volcano":
        fc, p = (f"{rec[k]:.3g}" for k in ("fc_threshold", "p_threshold"))
        up, down = rec["sides"]
        return (f"volcano plot of {rec['n']} features; {up}: {rec['up']}, {down}: {rec['down']} "
                f"(|{rec['fc_name']}| ≥ {fc} and {rec['p_name']} ≤ {p}, dashed lines)")
    if kind == "roc":
        curves = [f"{name + ': ' if len(rec['curves']) > 1 else ''}AUC = {c['auc']:.3f}"
                  + (f" (95% CI {c['auc_ci'][0]:.3f} to {c['auc_ci'][1]:.3f}, DeLong)" if c.get("auc_ci") else "")
                  + f", {_p(c['p'])}, n = {c['n_positive']} ({rec['class']}: {rec['positive']}) and "
                    f"{c['n_negative']} ({rec['negative']})"
                  for name, c in rec["curves"].items()]
        return ("ROC curve" + ("s" if len(curves) > 1 else "") + "; " + "; ".join(curves)
                + "; p: Mann-Whitney test of AUC = 0.5")
    groups = []
    for name, g in rec["groups"].items():
        median = f"median {g['median']:g}" if g["median"] is not None else "median not reached"
        groups.append(f"{name + ': ' if len(rec['groups']) > 1 else ''}n = {g['n']}, {g['events']} events, {median}")
    text = "Kaplan-Meier survival curves; " + "; ".join(groups)
    if any(g["censored"] for g in rec["groups"].values()):
        text += "; ticks: censored subjects"
    if rec.get("test"):
        o = rec["omnibus"]
        text += f"; log-rank test (χ² = {o['stat']:.3g}, df = {o['df']}), {_p(o['p'])}"
        if len(rec["comparisons"]) > 1:
            text += "; pairs (log-rank, Bonferroni): " + ", ".join(
                f"{c['a']} vs {c['b']} {_p(c['p'])}" for c in rec["comparisons"])
    return text


def panel_sentence(letter: str, spec: dict) -> tuple[str, bool]:
    """(the sentence of one data plot, whether it shows stars)."""
    from pyfigures.assistant.plot_info import plot_statistics, _groups
    if not spec.get("annotate_stats", True):
        return "", False
    rec = plot_statistics(spec) or {}
    if rec.get("error"):
        return "", False
    kind = spec["kind"]
    lead = f"({letter}) " if letter else ""
    bars = {"sd": "mean ± SD", "sem": "mean ± SEM", "ci95": "mean ± 95% CI"}.get(spec.get("error") or "sd")
    if kind in ("survival", "volcano", "roc"):       # they write their p-value or none: no stars
        if rec.get("facets"):
            texts = [f"{name}: {_series_sentence(r, kind)}" for name, r in rec["facets"].items() if not r.get("error")]
            return f"{lead}one plot per {spec['facet']}; " + ". ".join(texts) + ".", False
        return lead + _series_sentence(rec, kind) + ".", False
    if rec.get("facets"):
        tests = sorted({_test_name(r.get("test")) for r in rec["facets"].values() if _tested(r)})
        return (f"{lead}one plot per {spec['facet']}" + (f" and {spec['facet_row']}" if spec.get("facet_row") else "")
                + (f", each tested separately ({'; '.join(tests)})" if tests else "")
                + _effect_sizes(rec, spec) + ".", bool(tests))
    if kind in ("bar", "box", "violin"):
        bits = []
        if kind == "bar" and bars:
            bits.append(bars)
        n = _n_text(rec.get("n") or _groups(spec)) if not rec.get("paired") else ""
        if rec.get("paired"):
            n = (f"n = {rec['n_subjects']} ({spec.get('subject')}), each measured in every group and joined by a line "
                 f"(the mean of its values in the group; {sum((rec.get('n_values') or {}).values())} values in all)")
        elif n and rec.get("unit"):
            n += (f" (each the mean of one {spec.get('subject')}'s values; "
                  f"{sum((rec.get('n_values') or {}).values())} values in all)")
        if n:
            bits.append(n)
        if not _tested(rec):
            bits.append("not tested (a test needs two groups of 2 values or more)")
            return lead + "; ".join(bits) + ".", False
        test = _test_name(rec.get("test")) + _omnibus(rec)
        pairs = rec.get("comparisons") or []
        if len(pairs) == 1:
            test += f", {_p(pairs[0]['p'])}"
        bits.append(test)
        # most tests against a control name it: "Dunnett's test (vs WT)"
        if spec.get("control") and len(pairs) > 1 and "vs " not in str(rec.get("test")):
            bits.append(f"each group compared with {pairs[0]['a']}")
        return lead + "; ".join(b for b in bits if b) + _effect_sizes(rec, spec) + ".", True
    if kind == "paired":
        test = _test_name(rec.get("test")) + _omnibus(rec)
        if len(rec.get("comparisons") or []) == 1:
            test += f", {_p(rec['comparisons'][0]['p'])}"
        n = rec.get("n_subjects")
        return f"{lead}{test}" + (f"; n = {n} subjects" if n else "") + _effect_sizes(rec, spec) + ".", True
    if kind == "scatter":
        r = rec.get("r")
        if r is None:
            return "", False
        return (f"{lead}{rec.get('test') or 'Pearson correlation'}: r = {r:.2f}{_effect_sizes(rec, spec)}, "
                f"{_p(rec.get('p'))}, n = {rec.get('n')}.", False)
    if kind in ("grouped", "line", "split_violin"):
        a, b = _factor_names(spec)
        text = lead + (bars + "; " if kind in ("grouped", "line") and bars else "") + _effects(rec, a, b)
        if kind == "split_violin" and rec.get("split_comparisons"):
            tests = sorted({c["test"] for c in rec["split_comparisons"] if c.get("test")})
            first = rec["split_comparisons"][0]
            halves = {str(first.get("a")), str(first.get("b"))}
            # the halves are the two-level factor: name the other one as the x axis
            x_name = b if halves <= _levels(spec, a) else a
            text += (f"; at each {x_name}, {first.get('a')} vs {first.get('b')} compared "
                     f"({', '.join(tests)})")
        elif rec.get("within_x"):
            tests = sorted({_test_name(w["test"]) for w in rec["within_x"] if w.get("test")})
            text += f"; stars: the {a} groups compared within each {b} level ({', '.join(tests)})"
        return text + _effect_sizes(rec, spec) + ".", True
    return "", False


def _panels(pyf_path: str):
    """(letter, data-plot spec) of each data plot of the figure, in figure order."""
    from pyfigures.assistant.plot_info import parse_data_plot
    from pyfigures.mcp_tools.core import _decode
    from pyfigures.mcp_tools.export import _panel_letter_label, _row_letter_map
    root = ET.parse(pyf_path).getroot()
    rows = _row_letter_map(root)
    folder = os.path.dirname(os.path.abspath(pyf_path))
    for img in root.iter("Image2D"):
        spec = parse_data_plot(_decode(img.findtext("custom_loading_script")) or "")
        if not spec:
            continue
        csv = spec["csv"]
        file = csv.split("::")[0] if isinstance(csv, str) else csv
        if isinstance(file, str) and not os.path.isabs(file):
            spec["csv"] = os.path.join(folder, csv)
        # no letter: the plot's title names it ("day = 7"), else several sentences read alike
        # and could not be told apart (MCP check 2026-11-21)
        yield (_panel_letter_label(img) or rows.get(img) or str(spec.get("title") or "").strip()), spec


def statistics_text(pyf_path: str) -> str:
    """The Statistics paragraph of the figure's data plots ('' when none is tested)."""
    sentences, stars = [], False
    for letter, spec in _panels(pyf_path):
        text, has_stars = panel_sentence(letter, spec)
        if text:
            sentences.append(text)
            stars = stars or has_stars
    if not sentences:
        return ""
    return HEAD + " ".join(sentences) + (f" {STAR_KEY}." if stars else "")


def merged_caption(caption: str, stored: str | None, fresh: str, force: bool = False):
    """(new caption, status): the statistics paragraph added or brought up to date.
    status: 'added', 'updated', 'unchanged', or 'edited' (the user changed the text
    inserted before: left alone unless *force*, which adds the new one at the end)."""
    caption = caption or ""
    if stored and stored in caption:
        if stored == fresh:
            return caption, "unchanged"
        return caption.replace(stored, fresh), "updated"
    if stored and HEAD.strip() in caption and not force:
        return caption, "edited"
    if fresh in caption:
        return caption, "unchanged"
    return (caption.rstrip() + ("\n\n" if caption.strip() else "") + fresh), "added"
