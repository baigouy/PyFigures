"""The rows of the "Data plot from a table" dialog about statistics: the animals each value
comes from (and whether they are the same ones in every group), effect sizes in the caption,
and the columns of the plots with one row per subject or gene (survival, volcano, ROC).
Its answers are arguments of add_data_plot."""
from __future__ import annotations

from qtpy.QtWidgets import QCheckBox, QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit

# per kind: (what the column holds, words found in the names of such columns, may be left out)
SERIES_ROLES = {
    "survival": (("Group", (), True),
                 ("Time", ("time", "day", "week", "month", "hour"), False),
                 ("Event (1 = happened, 0 = censored)", ("event", "dead", "death", "died", "status", "relapse",
                                                         "censor"), False)),
    "volcano": (("Name", ("gene", "name", "symbol", "protein", "id"), True),
                ("log2 fold change", ("log2", "logfc", "lfc", "fold"), False),
                ("p-value (corrected if there is one)", ("padj", "adj", "fdr", "qval", "pval", "p_val", "p-val", "p"),
                 False)),
    "roc": (("True class", ("disease", "sick", "class", "label", "status", "truth", "group"), False),
            ("Score", ("score", "marker", "rating", "prob"), False)),
}
GROUP_KINDS = ("auto", "bar", "box", "violin")
EFFECT_KINDS = GROUP_KINDS + ("paired", "scatter", "grouped", "split_violin", "line")


def guess_columns(kind: str, columns: list[str]) -> list[str | None]:
    """The table's column for each role of a *kind* plot, by its name; None when no name fits."""
    left, out = list(columns), []
    for _what, words, _optional in SERIES_ROLES[kind]:
        # the words in order: a corrected p-value before a raw one
        found = next((c for w in words for c in left
                      if (c.lower() == w if len(w) < 3 else w in c.lower())), None)
        if found:
            left.remove(found)
        out.append(found)
    if kind == "survival" and out[0] is None and len(columns) == 3 and len(left) == 1:
        out[0] = left[0]
    return out


class PlotStatisticsOptions(QFrame):
    """*kind_combo*: the dialog's plot type, which decides the rows shown."""

    def __init__(self, parent, kind_combo):
        super().__init__(parent)
        self._kind_combo = kind_combo
        self._columns: list[str] = []
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        self._form = form
        self.subject = QComboBox(self)
        self.subject.setToolTip("Several cells or fields per animal: the column naming the animal. The test then "
                                "compares the animals' means, not the cells.")
        self.same_subjects = QCheckBox("the same animals are in every group", self)
        self.same_subjects.setToolTip("Tick it only if each animal was measured in every group (before / after, left / "
                                      "right): the test is then a paired one, and a line joins each animal's means.")
        animals = QFrame(self)
        row = QHBoxLayout(animals)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.subject)
        row.addWidget(self.same_subjects)
        self.subject.currentIndexChanged.connect(self._refresh)
        form.addRow("Several values per:", animals)
        self._animals = animals
        self.roles = [QComboBox(self) for _ in range(3)]
        for combo in self.roles:
            form.addRow(" ", combo)
        self.negative = QLineEdit("", self)
        self.negative.setPlaceholderText("0, no... or the name of the healthy / untreated class")
        self.negative.setToolTip("Which of the two classes is the negative one, when they are names (control, healthy)")
        form.addRow("Negative class:", self.negative)
        self.risk_table = QCheckBox("Numbers at risk under the axis", self)
        self.risk_table.setToolTip("How many subjects are still followed at each time, one row per group")
        form.addRow(self.risk_table)
        self.effect_size = QCheckBox("Effect sizes with 95% CI in the caption", self)
        self.effect_size.setToolTip("The caption's statistics also give the difference of the means, Hedges' g and, "
                                    "after an ANOVA, omega squared. The plot does not change.")
        form.addRow(self.effect_size)
        kind_combo.currentIndexChanged.connect(self._new_kind)
        self.set_columns([])

    def kind(self) -> str:
        return self._kind_combo.currentText()

    def set_columns(self, columns):
        """The columns of the table chosen in the dialog."""
        self._columns = [str(c) for c in columns]
        self.subject.blockSignals(True)
        self.subject.clear()
        self.subject.addItem("none (one value per animal)")
        self.subject.addItems(self._columns)
        self.subject.blockSignals(False)
        self._new_kind()

    def _new_kind(self, *_):
        roles = SERIES_ROLES.get(self.kind(), ())
        guessed = guess_columns(self.kind(), self._columns) if roles else []
        for combo, role, name in zip(self.roles, roles, guessed):
            combo.clear()
            combo.addItem("none" if role[2] else "choose a column")
            combo.addItems(self._columns)
            if name:
                combo.setCurrentText(name)
            self._form.labelForField(combo).setText(role[0] + ":")
        self._refresh()

    def _show(self, widget, on):
        widget.setVisible(on)
        label = self._form.labelForField(widget)
        if isinstance(label, QLabel):
            label.setVisible(on)

    def _refresh(self, *_):
        kind = self.kind()
        self._show(self._animals, kind in GROUP_KINDS)
        self.same_subjects.setEnabled(self.subject.currentIndex() > 0)
        for i, combo in enumerate(self.roles):
            self._show(combo, i < len(SERIES_ROLES.get(kind, ())))
        self._show(self.negative, kind == "roc")
        self._show(self.risk_table, kind == "survival")
        self._show(self.effect_size, kind in EFFECT_KINDS)

    def arguments(self) -> dict:
        """add_data_plot's arguments ("columns" only for a survival, volcano or ROC plot)."""
        kind, out = self.kind(), {}
        if kind in SERIES_ROLES:
            chosen = [c.currentText() for c, _r in zip(self.roles, SERIES_ROLES[kind]) if c.currentIndex() > 0]
            needed = [c for c, r in zip(self.roles, SERIES_ROLES[kind]) if not r[2]]
            if all(c.currentIndex() > 0 for c in needed):
                out["columns"] = chosen
        if kind == "roc" and self.negative.text().strip():
            out["control"] = self.negative.text().strip()
        if kind == "survival" and self.risk_table.isChecked():
            out["risk_table"] = True
        if kind in GROUP_KINDS and self.subject.currentIndex() > 0:
            out["subject"] = self.subject.currentText()
            if self.same_subjects.isChecked():
                out["paired"] = True
        if kind in EFFECT_KINDS and self.effect_size.isChecked():
            out["effect_size"] = True
        return out
