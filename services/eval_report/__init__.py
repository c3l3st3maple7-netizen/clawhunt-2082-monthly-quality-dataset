"""Monthly quality-report dataset builder (ClawHunt ticket 【S5-EVAL-041】).

The public entry point is :func:`services.eval_report.builder.build_monthly_dataset`.
"""
from .builder import build_monthly_dataset, DatasetConfigError, ReaderUnavailable
from .models import MonthlyDataset

__all__ = ["build_monthly_dataset", "MonthlyDataset", "DatasetConfigError", "ReaderUnavailable"]
