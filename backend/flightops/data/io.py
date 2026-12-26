"""CSV persistence and validated ingestion.

Files store UTC ISO-8601 timestamps; the domain model uses minutes from the horizon start.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import ValidationError

from flightops.models.domain import Dataset, TimeWindow

LIST_SEPARATOR = ";"
TIME_FORMAT = "%Y-%m-%dT%H:%MZ"

WINDOW_COLUMNS = {
    "aircraft": ("availability_windows", "unavailable_periods"),
    "gates": ("availability_windows", "closures"),
}
TYPE_LIST_COLUMNS = {"gates": ("compatible_types",), "flights": ("compatible_types",)}
TIME_COLUMNS = {"flights": ("scheduled_departure", "scheduled_arrival")}
TABLES = ("airports", "aircraft", "gates", "flights")


class DatasetError(ValueError):
    """Raised when dataset files are missing, malformed or inconsistent."""


def default_dataset_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "datasets" / "synthetic"


def _write_windows(dataset: Dataset, windows: list[dict[str, int]]) -> str:
    def stamp(minute: int) -> str:
        return dataset.to_utc(minute).strftime(TIME_FORMAT)

    return LIST_SEPARATOR.join(f"{stamp(w['start'])}/{stamp(w['end'])}" for w in windows)


def save_dataset(dataset: Dataset, directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    payload = dataset.model_dump(mode="json")
    for table in TABLES:
        frame = pd.DataFrame(payload[table])
        for column in WINDOW_COLUMNS.get(table, ()):
            frame[column] = [_write_windows(dataset, value) for value in frame[column]]
        for column in TYPE_LIST_COLUMNS.get(table, ()):
            frame[column] = [LIST_SEPARATOR.join(value) for value in frame[column]]
        for column in TIME_COLUMNS.get(table, ()):
            frame[column] = [dataset.to_utc(int(v)).strftime(TIME_FORMAT) for v in frame[column]]
        frame.to_csv(directory / f"{table}.csv", index=False, lineterminator="\n")
    metadata = {key: value for key, value in payload.items() if key not in TABLES}
    (directory / "metadata.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


def load_dataset(directory: Path | None = None) -> Dataset:
    """Load and validate a dataset directory."""
    directory = directory or default_dataset_dir()
    try:
        metadata: dict[str, Any] = json.loads(
            (directory / "metadata.json").read_text(encoding="utf-8")
        )
        origin = datetime.fromisoformat(metadata["horizon_start"])
    except FileNotFoundError as error:
        raise DatasetError(f"missing dataset file: {error.filename}") from error
    except (KeyError, ValueError) as error:
        raise DatasetError(f"invalid metadata.json: {error}") from error
    if origin.tzinfo is None:
        raise DatasetError("horizon_start must include a UTC offset")

    def minutes(text: str) -> int:
        moment = datetime.fromisoformat(text)
        if moment.tzinfo is None:
            raise ValueError(f"timestamp without UTC designator: {text}")
        seconds = (moment - origin).total_seconds()
        if seconds % 60:
            raise ValueError(f"timestamp is not aligned to a whole minute: {text}")
        return int(seconds // 60)

    def windows(text: str) -> list[TimeWindow]:
        parsed = []
        for part in filter(None, text.split(LIST_SEPARATOR)):
            start, end = part.split("/")
            parsed.append(TimeWindow(start=minutes(start), end=minutes(end)))
        return parsed

    tables: dict[str, list[dict[str, Any]]] = {}
    for table in TABLES:
        path = directory / f"{table}.csv"
        try:
            frame = pd.read_csv(path, dtype=str, keep_default_na=False)
            records: list[dict[str, Any]] = [
                {str(k): v for k, v in row.items()} for row in frame.to_dict(orient="records")
            ]
            for row in records:
                for column in WINDOW_COLUMNS.get(table, ()):
                    row[column] = windows(row[column])
                for column in TYPE_LIST_COLUMNS.get(table, ()):
                    row[column] = row[column].split(LIST_SEPARATOR)
                for column in TIME_COLUMNS.get(table, ()):
                    row[column] = minutes(row[column])
        except FileNotFoundError as error:
            raise DatasetError(f"missing dataset file: {path}") from error
        except (KeyError, ValueError) as error:
            raise DatasetError(f"{path.name}: {error}") from error
        tables[table] = records
    try:
        return Dataset.model_validate(metadata | tables)
    except ValidationError as error:
        raise DatasetError(f"dataset failed validation: {error}") from error
