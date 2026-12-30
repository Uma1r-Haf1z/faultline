"""Turns a CSV export of telemetry into the series the engine analyses."""

from __future__ import annotations

import csv
import io
import math
import re
from datetime import datetime
from typing import Any

from faultline.core.topology import CLUSTER_NODES, NODE_ORDER, simulate_cyber_physical_series

MIN_ROWS, MAX_ROWS = 20, 2000
MAX_GAP_SHARE = 0.2
TIME_COLUMNS = {"time", "timestamp", "datetime", "date"}


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


_NODES_BY_NAME = {_key(name): node.id for node in CLUSTER_NODES for name in (node.id, node.label)}


def _numbers(column: str, cells: list[str]) -> list[float]:
    """Reads one column. A short gap repeats the last reading; a mostly empty column is refused."""
    values: list[float | None] = []
    for row, cell in enumerate(cells, start=2):
        if not cell.strip():
            values.append(None)
            continue
        try:
            number = float(cell)
        except ValueError:
            number = math.nan
        if not math.isfinite(number):
            raise ValueError(f"Row {row}, column '{column}': '{cell[:40]}' is not a number.")
        values.append(number)
    known = [v for v in values if v is not None]
    if len(values) - len(known) > MAX_GAP_SHARE * len(values):
        raise ValueError(f"Column '{column}' is missing more than {MAX_GAP_SHARE:.0%} of its values.")
    filled, last = [], known[0]
    for value in values:
        last = last if value is None else value
        filled.append(last)
    return filled


def _timestamps(cells: list[str]) -> list[str]:
    try:
        moments = [datetime.fromisoformat(cell.strip()) for cell in cells]
        in_order = all(a < b for a, b in zip(moments, moments[1:]))
    except (ValueError, TypeError) as exc:
        raise ValueError("The time column must hold ISO dates such as 2026-12-30T09:45:00Z.") from exc
    if not in_order:
        raise ValueError("The rows must be in time order, oldest first, with no repeated times.")
    return [moment.isoformat() for moment in moments]


def parse_telemetry_csv(text: str) -> dict[str, Any]:
    rows = [row for row in csv.reader(io.StringIO(text.lstrip("\ufeff"))) if any(cell.strip() for cell in row)]
    if not rows:
        raise ValueError("The file is empty.")
    header, body = [name.strip() for name in rows[0]], rows[1:]
    if not MIN_ROWS <= len(body) <= MAX_ROWS:
        raise ValueError(f"The file has {len(body)} rows of readings. Use between {MIN_ROWS} and {MAX_ROWS}.")
    for number, row in enumerate(body, start=2):
        if len(row) != len(header):
            raise ValueError(f"Row {number} has {len(row)} values but the header has {len(header)}.")

    series: dict[str, list[float]] = {}
    timestamps: list[str] | None = None
    ignored: list[str] = []
    for index, name in enumerate(header):
        cells = [row[index] for row in body]
        node_id = _NODES_BY_NAME.get(_key(name))
        if node_id in series:
            raise ValueError(f"Two columns hold '{node_id}'. Keep one.")
        if node_id:
            series[node_id] = _numbers(name, cells)
        elif _key(name) in TIME_COLUMNS and timestamps is None:
            timestamps = _timestamps(cells)
        else:
            ignored.append(name)
    if not series:
        raise ValueError("No column matches a known signal. Download the template to see the names.")
    return {
        "series": series,
        "timestamps": timestamps,
        "ignored_columns": ignored,
        "estimated": [node_id for node_id in NODE_ORDER if node_id not in series],
    }


def template_csv(rows: int = 60) -> str:
    """A working example file: every signal behaving normally."""
    sample = simulate_cyber_physical_series(n_steps=rows, seed=11)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["timestamp", *NODE_ORDER])
    for i in range(rows):
        writer.writerow([sample["timestamps"][i], *(round(sample["series"][n][i], 4) for n in NODE_ORDER)])
    return out.getvalue()
