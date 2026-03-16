from __future__ import annotations

import os
from typing import Dict

from sqlalchemy import create_engine

from qfrf.common.config import load_configs


def mysql_config() -> Dict[str, object]:
    cfg = load_configs()
    mysql_cfg = cfg.get("mysql", {}) if isinstance(cfg, dict) else {}
    if not isinstance(mysql_cfg, dict):
        mysql_cfg = {}
    return {
        "host": os.getenv("MYSQL_HOST", str(mysql_cfg.get("host", "127.0.0.1"))),
        "port": int(os.getenv("MYSQL_PORT", str(mysql_cfg.get("port", 3306)))),
        "user": os.getenv("MYSQL_USER", str(mysql_cfg.get("user", "root"))),
        "password": os.getenv("MYSQL_PASSWORD", str(mysql_cfg.get("password", ""))),
        "database": os.getenv("MYSQL_DB", str(mysql_cfg.get("database", "qfrf_daily_bucket"))),
    }


def mysql_engine():
    c = mysql_config()
    url = f"mysql+pymysql://{c['user']}:{c['password']}@{c['host']}:{c['port']}/{c['database']}?charset=utf8mb4"
    return create_engine(url, pool_pre_ping=True, future=True)
