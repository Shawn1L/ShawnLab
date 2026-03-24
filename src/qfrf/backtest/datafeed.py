from __future__ import annotations

from pathlib import Path
import warnings

import pandas as pd

from qfrf.data import api as data_api
from qfrf.factors.interface import load_factor_cross_section


class BacktestDataFeed:
    def __init__(
        self,
        *,
        processed_dir: str | Path = "data/processed",
        factors_dir: str | Path = "data/factors",
        benchmarks_dir: str | Path = "data/benchmarks",
    ):
        self.processed_dir = Path(processed_dir)
        self.factors_dir = Path(factors_dir)
        self.benchmarks_dir = Path(benchmarks_dir)

    @staticmethod
    def _normalize_date_str(value: str) -> str:
        dt = pd.to_datetime(value, errors="coerce")
        if pd.isna(dt):
            raise ValueError(f"Invalid date: {value!r}")
        return pd.Timestamp(dt).strftime("%Y-%m-%d")

    def get_trading_dates(self, start: str, end: str) -> list[str]:
        start_str = self._normalize_date_str(start)
        end_str = self._normalize_date_str(end)
        calendar_path = self.processed_dir / "calendar.parquet"
        if calendar_path.exists():
            calendar = pd.read_parquet(calendar_path)
            col = "trade_date" if "trade_date" in calendar.columns else "date"
            cal = pd.to_datetime(calendar[col], errors="coerce").dropna()
            out = cal[(cal >= pd.Timestamp(start_str)) & (cal <= pd.Timestamp(end_str))]
            return out.dt.strftime("%Y-%m-%d").tolist()
        return [pd.Timestamp(x).strftime("%Y-%m-%d") for x in data_api.get_calendar(start=start_str, end=end_str)]

    def get_snapshot(self, trade_date: str) -> pd.DataFrame:
        date_str = self._normalize_date_str(trade_date)
        part_dir = self.processed_dir / "daily_by_date" / f"date={date_str}"
        files = sorted(part_dir.glob("*.parquet"))
        if files:
            raw = pd.concat([pd.read_parquet(p) for p in files], ignore_index=True)
        else:
            raw = data_api.load_daily(symbols=None, start=date_str, end=date_str, fields=None)

        if raw.empty:
            return pd.DataFrame(columns=["trade_date", "ts_code"])

        out = raw.rename(
            columns={
                "date": "trade_date",
                "symbol": "ts_code",
                "pre_close": "preclose",
            }
        ).copy()
        out["trade_date"] = pd.to_datetime(out["trade_date"], errors="coerce")
        out["ts_code"] = out["ts_code"].astype(str)
        numeric_cols = [
            "open",
            "high",
            "low",
            "close",
            "preclose",
            "volume",
            "amount",
            "trade_status",
            "is_st",
        ]
        for col in numeric_cols:
            if col in out.columns:
                out[col] = pd.to_numeric(out[col], errors="coerce")
        out = out.dropna(subset=["trade_date", "ts_code"])
        out = out.sort_values(["trade_date", "ts_code"]).drop_duplicates(subset=["trade_date", "ts_code"], keep="last")
        return out.reset_index(drop=True)

    def get_factor_snapshot(self, trade_date: str, factor_name: str) -> pd.DataFrame:
        date_str = self._normalize_date_str(trade_date)
        factor_df = load_factor_cross_section(
            trade_date=date_str,
            out_dir=self.factors_dir,
            columns=[factor_name],
        )
        if factor_name not in factor_df.columns:
            raise ValueError(f"Factor column not found: {factor_name}")
        out = factor_df[["trade_date", "ts_code", factor_name]].rename(columns={factor_name: "score"})
        out["trade_date"] = pd.to_datetime(out["trade_date"], errors="coerce")
        out["ts_code"] = out["ts_code"].astype(str)
        out["score"] = pd.to_numeric(out["score"], errors="coerce")
        return out.dropna(subset=["trade_date", "ts_code"]).sort_values(["trade_date", "ts_code"]).reset_index(drop=True)

    def get_universe(
        self,
        trade_date: str,
        *,
        min_history: int,
        exclude_st: bool,
        require_trading: bool,
    ) -> set[str]:
        date_str = self._normalize_date_str(trade_date)
        try:
            symbols = data_api.get_universe(
                date=date_str,
                min_history=int(min_history),
                exclude_st=bool(exclude_st),
                require_trading=bool(require_trading),
                mode="error",
            )
            return {str(x) for x in symbols}
        except Exception:
            warnings.warn(
                "BacktestDataFeed.get_universe fallback enabled (MySQL unavailable).",
                RuntimeWarning,
                stacklevel=2,
            )
            if int(min_history) > 1:
                raise RuntimeError(
                    "MySQL unavailable and local fallback cannot guarantee min_history > 1 consistency."
                )
            # Fallback for environments without MySQL: apply only same-day tradable filters.
            snapshot = self.get_snapshot(date_str)
            if snapshot.empty:
                return set()
            work = snapshot.copy()
            work["ts_code"] = work["ts_code"].astype(str)
            if require_trading and "trade_status" in work.columns:
                work = work[work["trade_status"] == 1]
            if exclude_st and "is_st" in work.columns:
                work = work[work["is_st"] == 0]
            if "close" in work.columns:
                work["close"] = pd.to_numeric(work["close"], errors="coerce")
                work = work[work["close"] > 0]
            return set(work["ts_code"].tolist())

    def get_benchmark_returns(self, start: str, end: str, benchmark: str | None) -> pd.DataFrame:
        if not benchmark:
            return pd.DataFrame(columns=["trade_date", "benchmark_return"])
        start_str = self._normalize_date_str(start)
        end_str = self._normalize_date_str(end)

        mapping = {
            "sh.000001": "sse_composite_sh_000001.csv",
            "sh.000300": "csi300_sh_000300.csv",
            "sh.000852": "csi1000_sh_000852.csv",
            "sz.399006": "chinext_sz_399006.csv",
        }
        file_name = mapping.get(benchmark, benchmark)
        path = self.benchmarks_dir / file_name
        if not path.exists():
            return pd.DataFrame(columns=["trade_date", "benchmark_return"])

        bench = pd.read_csv(path)
        bench["trade_date"] = pd.to_datetime(bench["date"], errors="coerce")
        if "pctChg" in bench.columns:
            bench["benchmark_return"] = pd.to_numeric(bench["pctChg"], errors="coerce") / 100.0
        else:
            close = pd.to_numeric(bench["close"], errors="coerce")
            bench["benchmark_return"] = close.pct_change()

        out = bench[(bench["trade_date"] >= pd.Timestamp(start_str)) & (bench["trade_date"] <= pd.Timestamp(end_str))]
        return out[["trade_date", "benchmark_return"]].dropna(subset=["trade_date"]).reset_index(drop=True)
