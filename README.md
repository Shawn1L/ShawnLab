# QFRF Data Layer

## Data Layer Usage

- Build processed data:
  - `python scripts/build_processed_data.py --raw_dir data --out_dir data/processed`
- Generate data quality report:
  - `python scripts/data_quality_report.py --processed_dir data/processed --out artifacts/reports/data_quality.md`
- Run pytest acceptance checks:
  - `pytest -q`

## Data Layer Assumptions

- `tradestatus == 1` is treated as tradable.
- `isST == 1` is treated as ST; when `exclude_st=True`, ST symbols are excluded from universe.
- Universe applies additional sanity filters: `volume > 0` and `close > 0`.
- `min_history` means a symbol has at least `min_history` records up to and including that trade date.
- Research calendar is the intersection of:
  - benchmark calendar (prefer `000300`, fallback to `000001`)
  - stock daily data calendar
