"""
End-to-End Pipeline Runner
==========================
Executes the entire Banking Transaction Intelligence workflow from start to finish:
  1. Synthetic dataset generation (`data/*.csv`)
  2. Data exploration & anomaly diagnostics
  3. Data cleaning, validation & quarantine (`cleaned_data/*.csv`, DQ reports)
  4. ETL load into MySQL (or offline SQLite verification mirror if MySQL unavailable)
  5. Suspicious activity detection engine R01-R07 & risk classification
  6. Investigation report & Power BI star-schema exports
"""

from __future__ import annotations

import time

from config import get_logger
from data_exploration import explore_datasets
from etl_pipeline import run_etl
from generate_datasets import main as generate_datasets_main
from generate_reports import run_report_generation
from suspicious_detection import run_suspicious_detection

logger = get_logger("run_pipeline")


def main() -> None:
    t0 = time.time()
    logger.info("Starting end-to-end Banking Transaction Intelligence pipeline...")

    generate_datasets_main()
    explore_datasets(print_report=True)
    db_engine, counts = run_etl(skip_cleaning=False)
    run_suspicious_detection()
    run_report_generation()

    elapsed = time.time() - t0
    logger.info("Full pipeline completed in %.2f seconds (DB backend: %s)", elapsed, db_engine)
    print(f"\n=== END-TO-END PIPELINE COMPLETE in {elapsed:.2f}s (DB: {db_engine}) ===")
    print(f"Loaded counts: {counts}")


if __name__ == "__main__":
    main()
