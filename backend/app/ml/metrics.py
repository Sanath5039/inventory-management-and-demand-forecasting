from typing import Dict, List, Union
import numpy as np
import pandas as pd


METRIC_DEFINITIONS: List[Dict[str, str]] = [
    {
        "key": "mae",
        "name": "MAE (Mean Absolute Error)",
        "formula": "mean(|y_actual - y_pred|)",
        "significance": "Average unit error per period in original stock units; directly measures expected daily over/under-forecast magnitude.",
    },
    {
        "key": "rmse",
        "name": "RMSE (Root Mean Squared Error)",
        "formula": "sqrt(mean((y_actual - y_pred)^2))",
        "significance": "Penalizes large spike errors heavily due to squaring; critical for sizing safety stock against demand shocks.",
    },
    {
        "key": "mape",
        "name": "MAPE (Mean Absolute Percentage Error)",
        "formula": "mean(|y_actual - y_pred| / y_actual) * 100%",
        "significance": "Scale-independent percentage accuracy across fast and slow SKUs (computed safely on non-zero demand days).",
    },
    {
        "key": "smape",
        "name": "sMAPE (Symmetric MAPE)",
        "formula": "mean(|y_actual - y_pred| / ((|y_actual| + |y_pred|)/2)) * 100%",
        "significance": "Bounded (0%-200%) symmetric percentage error that stays stable even when intermittent zero-sale days occur.",
    },
    {
        "key": "r2",
        "name": "R2 (Coefficient of Determination)",
        "formula": "1 - sum((y_actual - y_pred)^2) / sum((y_actual - mean(y_actual))^2)",
        "significance": "Explained variance score (up to 1.0); indicates how well trend and seasonality features explain demand fluctuations vs a flat mean.",
    },
]


def calculate_mae(y_true: Union[np.ndarray, pd.Series], y_pred: Union[np.ndarray, pd.Series]) -> float:
    """Calculates Mean Absolute Error."""
    y_true_arr = np.asarray(y_true, dtype=float)
    y_pred_arr = np.asarray(y_pred, dtype=float)
    if len(y_true_arr) == 0:
        return 0.0
    return float(np.mean(np.abs(y_true_arr - y_pred_arr)))


def calculate_rmse(y_true: Union[np.ndarray, pd.Series], y_pred: Union[np.ndarray, pd.Series]) -> float:
    """Calculates Root Mean Squared Error."""
    y_true_arr = np.asarray(y_true, dtype=float)
    y_pred_arr = np.asarray(y_pred, dtype=float)
    if len(y_true_arr) == 0:
        return 0.0
    return float(np.sqrt(np.mean((y_true_arr - y_pred_arr) ** 2)))


def calculate_mape(
    y_true: Union[np.ndarray, pd.Series],
    y_pred: Union[np.ndarray, pd.Series],
    epsilon: float = 1.0,
) -> float:
    """Calculates Mean Absolute Percentage Error.

    Zero-Handling: In retail demand forecasting, zero-demand days (y_true == 0) cause division by zero.
    We apply a smoothing epsilon denominator (max(y, epsilon)) or compute over non-zero demand points.
    """
    y_true_arr = np.asarray(y_true, dtype=float)
    y_pred_arr = np.asarray(y_pred, dtype=float)
    if len(y_true_arr) == 0:
        return 0.0

    non_zero_mask = y_true_arr > 0
    if np.any(non_zero_mask):
        pe = np.abs((y_true_arr[non_zero_mask] - y_pred_arr[non_zero_mask]) / y_true_arr[non_zero_mask])
        return float(np.mean(pe) * 100.0)
    else:
        pe = np.abs(y_true_arr - y_pred_arr) / np.maximum(y_true_arr, epsilon)
        return float(np.mean(pe) * 100.0)


def calculate_smape(y_true: Union[np.ndarray, pd.Series], y_pred: Union[np.ndarray, pd.Series]) -> float:
    """Calculates Symmetric Mean Absolute Percentage Error (bounded between 0% and 200%)."""
    y_true_arr = np.asarray(y_true, dtype=float)
    y_pred_arr = np.asarray(y_pred, dtype=float)
    if len(y_true_arr) == 0:
        return 0.0
    denom = (np.abs(y_true_arr) + np.abs(y_pred_arr)) / 2.0
    valid = denom > 0
    if not np.any(valid):
        return 0.0
    smape_vals = np.abs(y_true_arr[valid] - y_pred_arr[valid]) / denom[valid]
    return float(np.mean(smape_vals) * 100.0)


def calculate_r2(y_true: Union[np.ndarray, pd.Series], y_pred: Union[np.ndarray, pd.Series]) -> float:
    """Calculates Coefficient of Determination (R^2)."""
    y_true_arr = np.asarray(y_true, dtype=float)
    y_pred_arr = np.asarray(y_pred, dtype=float)
    if len(y_true_arr) < 2:
        return 0.0
    ss_res = float(np.sum((y_true_arr - y_pred_arr) ** 2))
    ss_tot = float(np.sum((y_true_arr - np.mean(y_true_arr)) ** 2))
    if ss_tot <= 1e-9:
        return 1.0 if ss_res <= 1e-9 else 0.0
    return float(1.0 - (ss_res / ss_tot))


def calculate_bias(y_true: Union[np.ndarray, pd.Series], y_pred: Union[np.ndarray, pd.Series]) -> float:
    """Calculates Forecast Bias (Mean Error: positive = over-forecasting, negative = under-forecasting)."""
    y_true_arr = np.asarray(y_true, dtype=float)
    y_pred_arr = np.asarray(y_pred, dtype=float)
    if len(y_true_arr) == 0:
        return 0.0
    return float(np.mean(y_pred_arr - y_true_arr))


def evaluate_forecast(
    y_true: Union[np.ndarray, pd.Series],
    y_pred: Union[np.ndarray, pd.Series],
) -> Dict[str, float]:
    """Calculates standard time-series evaluation metrics."""
    return {
        "mae": round(calculate_mae(y_true, y_pred), 3),
        "rmse": round(calculate_rmse(y_true, y_pred), 3),
        "mape": round(calculate_mape(y_true, y_pred), 2),
        "smape": round(calculate_smape(y_true, y_pred), 2),
        "r2": round(calculate_r2(y_true, y_pred), 3),
        "bias": round(calculate_bias(y_true, y_pred), 3),
    }
