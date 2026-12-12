
"""FREAKORACLE runtime configuration."""

from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[3]
CODE_DIR = PROJECT_ROOT / "code"
DATASET_DIR = PROJECT_ROOT / "dataset"
OUTPUT_DIR = PROJECT_ROOT
TRACE_DIR = PROJECT_ROOT / "agent-trace"

REQUESTS_FILE = DATASET_DIR / "marketing_requests.csv"
CAMPAIGN_BRIEFS_DIR = DATASET_DIR / "campaign_briefs"

OUTPUT_FILE = OUTPUT_DIR / "output.csv"
TRACE_FILE = TRACE_DIR / "agent_trace.jsonl"


@dataclass(frozen=True)
class Settings:
    project_root: Path = PROJECT_ROOT
    code_dir: Path = CODE_DIR
    dataset_dir: Path = DATASET_DIR
    output_dir: Path = OUTPUT_DIR
    trace_dir: Path = TRACE_DIR

    requests_file: Path = REQUESTS_FILE
    campaign_briefs_dir: Path = CAMPAIGN_BRIEFS_DIR

    output_file: Path = OUTPUT_FILE
    trace_file: Path = TRACE_FILE

    strict_validation: bool = True
    preserve_unknown_values: bool = True


def get_settings() -> Settings:
    """Return immutable application settings."""
    return Settings()
