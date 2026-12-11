from typing import Any, Dict, Optional
import numpy as np
import pandas as pd
from app.ml.models.base import BaseForecaster


class HoltWintersTrendSeasonalForecaster(BaseForecaster):
    """Triple-component additive trend + multiplicative/additive weekly seasonality forecaster."""

    def __init__(
        self,
        alpha: float = 0.35,
        beta: float = 0.15,
        gamma: float = 0.25,
        season_length: int = 7,
    ):
        super().__init__(name="Holt-Winters (Trend + Seasonality)")
        self.alpha = float(alpha)
        self.beta = float(beta)
        self.gamma = float(gamma)
        self.season_length = max(2, int(season_length))
        self.level: float = 0.0
        self.trend: float = 0.0
        self.seasonals: np.ndarray = np.zeros(self.season_length, dtype=float)
        self.last_index: int = 0
        self.baseline_s_mult: float = 1.0
        self.baseline_t_mult: float = 1.0

    def fit(self, y: pd.Series, X: Optional[pd.DataFrame] = None) -> "HoltWintersTrendSeasonalForecaster":
        if X is not None and not X.empty:
            if "seasonality_index" in X.columns:
                self.baseline_s_mult = float(X["seasonality_index"].tail(7).mean() or 1.0)
            if "trend_factor" in X.columns:
                self.baseline_t_mult = float(X["trend_factor"].tail(7).mean() or 1.0)
        else:
            self.baseline_s_mult = 1.0
            self.baseline_t_mult = 1.0

        y_clean = y.dropna().values.astype(float)
        n = len(y_clean)
        if n == 0:
            self.level = 0.0
            self.trend = 0.0
            self.seasonals = np.zeros(self.season_length, dtype=float)
            self.last_index = 0
            self.is_fitted = True
            return self

        if n < self.season_length + 2:
            self.level = float(np.mean(y_clean))
            if n >= 2:
                self.trend = float((y_clean[-1] - y_clean[0]) / max(1, n - 1)) * 0.3
            else:
                self.trend = 0.0
            self.seasonals = np.zeros(self.season_length, dtype=float)
            self.last_index = n
            self.is_fitted = True
            return self

        m = self.season_length
        init_level = float(np.mean(y_clean[:m]))
        init_trend = float((np.mean(y_clean[m : min(2 * m, n)]) - init_level) / m) if n >= 2 * m else 0.0
        seasonals = np.array([y_clean[i] - init_level for i in range(m)], dtype=float)

        level = init_level
        trend = init_trend

        for t in range(m, n):
            s_idx = t % m
            val = y_clean[t]
            prev_level = level
            level = self.alpha * (val - seasonals[s_idx]) + (1.0 - self.alpha) * (level + trend)
            trend = self.beta * (level - prev_level) + (1.0 - self.beta) * trend
            seasonals[s_idx] = self.gamma * (val - level) + (1.0 - self.gamma) * seasonals[s_idx]

        self.level = float(level)
        # Dampen extreme trend to prevent runaway long-horizon drift
        self.trend = float(np.clip(trend, -0.05 * max(1.0, abs(level)), 0.05 * max(1.0, abs(level))))
        self.seasonals = seasonals
        self.last_index = n
        self.is_fitted = True
        return self

    def predict(self, horizon: int, X_future: Optional[pd.DataFrame] = None) -> np.ndarray:
        if not self.is_fitted:
            raise RuntimeError("Model must be fitted before predict.")

        preds = []
        m = self.season_length
        for h in range(1, horizon + 1):
            s_idx = (self.last_index + h - 1) % m
            damped_step = sum(0.92 ** k for k in range(1, h + 1))
            base_pred = self.level + self.trend * damped_step + self.seasonals[s_idx]

            # Apply ONLY relative exogenous changes vs historical baseline to avoid double-counting level
            if X_future is not None and not X_future.empty and (h - 1) < len(X_future):
                row = X_future.iloc[h - 1]
                s_mult = float(row.get("seasonality_index", 1.0) or 1.0)
                t_mult = float(row.get("trend_factor", 1.0) or 1.0)
                rel_s = s_mult / max(self.baseline_s_mult, 1e-3)
                rel_t = t_mult / max(self.baseline_t_mult, 1e-3)
                promo_boost = 1.10 if int(row.get("is_promotion", 0) or 0) == 1 else 1.0
                holiday_boost = 1.08 if int(row.get("is_holiday", 0) or 0) == 1 else 1.0
                base_pred = base_pred * rel_s * rel_t * promo_boost * holiday_boost

            preds.append(round(max(0.0, float(base_pred)), 2))

        return np.array(preds, dtype=float)

    def get_params(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "alpha": self.alpha,
            "beta": self.beta,
            "gamma": self.gamma,
            "season_length": self.season_length,
            "level": round(self.level, 3),
            "trend_per_period": round(self.trend, 3),
        }
