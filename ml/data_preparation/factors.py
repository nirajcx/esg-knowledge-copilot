"""One grounded decision per distinct UK activity and unit. Preserve the evidence as input."""

from collections import defaultdict
from pathlib import Path
from random import Random

from openpyxl import load_workbook

from .passages import unsafe
from .sources import digest

SHEET = "Factors by Category"
BOOK = "factors.xlsx"


def split_for(family: str) -> str:
    # Keep alternative units for one activity on the same side of the split.
    return "validation" if int(digest(family.encode())[:8], 16) % 10 == 0 else "train"


def factor_rows(path: Path) -> list[dict]:
    book = load_workbook(path, read_only=True, data_only=True)
    rows = []
    seen = set()
    try:
        for number, row in enumerate(book[SHEET].iter_rows(min_row=7, values_only=True), 7):
            _, scope, category, group, activity, subtype, column, unit, gas, value = row
            if gas != "kg CO2e" or not isinstance(value, (int, float)) or value <= 0:
                continue
            family = " / ".join(
                str(v).strip() for v in [category, group, activity, subtype, column] if v
            )
            quote = " | ".join(str(x) for x in row if x is not None)
            key = (family.casefold(), unit)
            if not unit or not scope or key in seen or unsafe(quote):
                continue
            seen.add(key)
            rows.append(
                dict(
                    row=number,
                    scope=scope,
                    category=category,
                    activity=family,
                    unit=unit,
                    value=str(value),
                    quote=quote,
                    split=split_for(family),
                )
            )
    finally:
        book.close()
    return rows


def factor_label(row: dict) -> str:
    unit = row["unit"].removeprefix("per ")
    if unit in {"litres", "miles", "tonnes", "cubic metres"}:
        unit = unit.removesuffix("s")
    elif unit == "Room per night":
        unit = "room-night"
    return f"{row['value']} kg CO2e per {unit}"


def make_question(row: dict, task: str, alt: dict | None) -> tuple[str, str]:
    activity, unit, scope = (row[k] for k in ("activity", "unit", "scope"))
    label = f"{activity} ({unit})"
    unit = unit.removeprefix("per ")
    factor = factor_label(row)
    agrees = int(digest(label.encode())[:8], 16) % 2 == 0
    wrong_unit = "kg" if unit in ("km", "miles", "litres", "kWh") else "km"
    if task == "scope":
        return (
            f"Which scope is assigned to {label} in this UK table?",
            f"The table assigns {scope}.",
        )
    if task == "lookup":
        return f"Read the 2025 UK factor for {label}. Include the units.", factor + "."
    if task == "tool":
        return (
            f"I recorded {label}. What inputs should I give the emissions calculator?",
            f"Use the measured activity in {unit} and {factor}. The tool returns kg CO2e.",
        )
    if task == "unit_check":
        reading = unit if agrees else wrong_unit
        return (
            f"For {activity}, does the displayed factor match a reading in {reading}?",
            f"Yes. Use {factor}."
            if agrees
            else f"No. This row requires {unit}. Obtain a compatible activity measurement or factor first.",
        )
    if task == "audit":
        proposed = scope if agrees else ("Scope 2" if scope == "Scope 1" else "Scope 1")
        return (
            f"An analyst filed {label} under {proposed}. Is that consistent with the UK row?",
            f"{'Yes' if agrees else 'No'}. The listed classification is {scope}.",
        )
    if task == "missing":
        return (
            f"Can you report our site's annual emissions for {label} using only this record?",
            f"The record provides a factor, but no site activity. Please supply the annual quantity in {unit}.",
        )
    if task == "selection" and alt:
        return (
            f"My activity log for {activity} is in {unit}. Which record should I use?",
            f"Use row {row['row']} with {factor}. Row {alt['row']} is for {alt['unit']}.",
        )
    if task == "year":
        return (
            f"Does the evidence establish the UK 2023 factor for {label}?",
            "No. The supplied table covers 2025. Please provide a source for the requested year.",
        )
    if task == "record":
        return (
            f"Prepare an audit note for {label} with scope, factor and source location.",
            f"{scope}. {factor}. UK 2025, {SHEET}, row {row['row']}.",
        )
    raise ValueError("Unknown factor task")


def factor_examples(rows: list[dict]) -> list[dict]:
    rng = Random(42)
    groups = defaultdict(list)
    for r in rows:
        groups[r["activity"]].append(r)
    tasks = ["scope", "lookup", "tool", "unit_check", "audit", "missing", "year", "record"]
    examples = []
    for family in groups.values():
        choices = rng.sample(tasks, len(family))
        if len(family) > 1:
            choices[rng.randrange(len(family))] = "selection"
        for row, task in zip(family, choices, strict=True):
            alt = (
                next((r for r in family if r["unit"] != row["unit"]), None)
                if task == "selection"
                else None
            )
            question, answer = make_question(row, task, alt)
            sources = [row] if not alt else [row, alt]
            rng.shuffle(sources)
            evidence = "UK 2025, Factors by Category\n" + "\n".join(
                f"Row {r['row']}: {r['quote']}" for r in sources
            )
            examples.append(
                dict(
                    source_file=BOOK,
                    sheet=SHEET,
                    row=row["row"],
                    quote=row["quote"],
                    evidence=evidence,
                    related_rows=[alt["row"]] if alt else [],
                    task=task,
                    question=question,
                    answer=answer,
                    split=row["split"],
                    category=row["category"],
                )
            )
    rng.shuffle(examples)
    # Bound repetitive abstention prompts even when the workbook has thousands of rows.
    limits = {"year": 12, "missing": 60}
    result = []
    for pair in examples:
        task = pair["task"]
        if task in limits:
            if not limits[task]:
                continue
            limits[task] -= 1
        result.append(pair)
    return result
