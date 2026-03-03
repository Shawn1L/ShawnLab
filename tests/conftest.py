from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))


@pytest.fixture(scope="session")
def processed_dir() -> Path:
    return REPO_ROOT / "data" / "processed"


@pytest.fixture(scope="session")
def daily_root(processed_dir: Path) -> Path:
    return processed_dir / "daily_by_date"


@pytest.fixture(scope="session")
def universe_root(processed_dir: Path) -> Path:
    return processed_dir / "universe"


@pytest.fixture(scope="session")
def calendar_path(processed_dir: Path) -> Path:
    return processed_dir / "calendar.parquet"


@pytest.fixture(scope="session")
def reconcile(processed_dir: Path) -> dict:
    path = processed_dir / "reconcile.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def pick_sample(items: list[Path], n: int, seed: int = 42) -> list[Path]:
    if len(items) <= n:
        return items
    rnd = random.Random(seed)
    return rnd.sample(items, n)


def read_partition(part_dir: Path) -> pd.DataFrame:
    files = sorted(part_dir.glob("*.parquet"))
    if not files:
        return pd.DataFrame()
    return pd.concat([pd.read_parquet(p) for p in files], ignore_index=True)

