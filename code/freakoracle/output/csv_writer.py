
"""FREAKORACLE submission CSV writer."""

import csv
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from freakoracle.core.contracts import OUTPUT_COLUMNS, SubmissionRecord


class SubmissionCSVWriter:
    """Validate and write submission records in the required schema."""

    def __init__(self, output_path):
        self.output_path = Path(output_path)

    def write(self, records, *, expected_count=500):
        records = list(records)

        if expected_count is not None and len(records) != expected_count:
            raise ValueError(
                f"Expected {expected_count} records, got {len(records)}."
            )

        seen_ids = set()
        rows = []

        for record in records:
            if not isinstance(record, SubmissionRecord):
                raise TypeError(
                    "Every record must be a SubmissionRecord."
                )

            record.validate()

            if record.case_id in seen_ids:
                raise ValueError(
                    f"Duplicate case_id: {record.case_id}"
                )

            seen_ids.add(record.case_id)
            rows.append(record.to_dict())

        self.output_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        temporary_path = None

        try:
            with NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="",
                dir=self.output_path.parent,
                suffix=".tmp",
                delete=False,
            ) as handle:
                temporary_path = Path(handle.name)

                writer = csv.DictWriter(
                    handle,
                    fieldnames=OUTPUT_COLUMNS,
                    extrasaction="raise",
                )

                writer.writeheader()
                writer.writerows(rows)

                handle.flush()
                os.fsync(handle.fileno())

            temporary_path.replace(self.output_path)

        except Exception:
            if temporary_path and temporary_path.exists():
                temporary_path.unlink()
            raise

        return {
            "output_path": str(self.output_path),
            "record_count": len(rows),
            "columns": list(OUTPUT_COLUMNS),
        }
