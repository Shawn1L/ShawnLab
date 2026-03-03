from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG_DIR = REPO_ROOT / "configs"
DEFAULT_ENV_FILE = REPO_ROOT / ".env"

ENV_TO_CONFIG_KEY = {
    "RAW_DIR": "raw_dir",
    "PROCESSED_DIR": "processed_dir",
    "DAILY_RAW_DIR": "daily_raw_dir",
    "BENCHMARKS_DIR": "benchmarks_dir",
}


def _deep_merge(base: Dict[str, Any], update: Dict[str, Any]) -> Dict[str, Any]:
    for key, value in update.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            base[key] = _deep_merge(base[key], value)
        else:
            base[key] = value
    return base


def _load_env_file(env_file: Path) -> Dict[str, str]:
    env_map: Dict[str, str] = {}
    if not env_file.exists():
        return env_map

    for line in env_file.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw or raw.startswith("#") or "=" not in raw:
            continue
        key, value = raw.split("=", 1)
        env_map[key.strip()] = value.strip().strip("'").strip('"')
    return env_map


def load_configs(config_dir: Path | str | None = None) -> Dict[str, Any]:
    """
    Load all yaml files under configs directory and merge them.
    Environment variables (or .env) can override core data paths.
    """
    config_path = Path(config_dir) if config_dir else DEFAULT_CONFIG_DIR
    merged: Dict[str, Any] = {}

    if config_path.exists():
        for yaml_file in sorted(config_path.glob("*.yaml")):
            content = yaml.safe_load(yaml_file.read_text(encoding="utf-8")) or {}
            if not isinstance(content, dict):
                raise ValueError(f"Config file must contain a mapping: {yaml_file}")
            merged = _deep_merge(merged, content)

    env_from_file = _load_env_file(DEFAULT_ENV_FILE)
    for env_name, key in ENV_TO_CONFIG_KEY.items():
        value = os.getenv(env_name, env_from_file.get(env_name))
        if value:
            merged[key] = value

    return merged

