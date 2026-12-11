from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
try:
    from sklearn.linear_model import Ridge
except ImportError:
    class Ridge:
        """Lightweight NumPy-only L2 regularized Ridge estimator to avoid heavy scipy/sklearn dependencies on serverless."""

        def __init__(self, alpha: float = 1.0):
            self.alpha = float(alpha)
            self.coef_: np.ndarray = np.array([])
            self.intercept_: float = 0.0

        def fit(self, X, y):
            X_arr = np.asarray(X, dtype=float)
            y_arr = np.asarray(y, dtype=float)
            if len(X_arr) == 0:
                self.coef_ = np.zeros(X_arr.shape[1] if X_arr.ndim > 1 else 0)
                self.intercept_ = 0.0
                return self
            x_mean = np.mean(X_arr, axis=0)
            y_mean = np.mean(y_arr)
            X_c = X_arr - x_mean
            y_c = y_arr - y_mean
            n_features = X_arr.shape[1]
            A = X_c.T @ X_c + max(self.alpha, 1e-4) * np.eye(n_features)
            b = X_c.T @ y_c
            try:
                self.coef_ = np.linalg.solve(A, b)
            except np.linalg.LinAlgError:
                self.coef_ = np.linalg.lstsq(A, b, rcond=None)[0]
            self.intercept_ = float(y_mean - x_mean @ self.coef_)
            return self

        def predict(self, X):
            X_arr = np.asarray(X, dtype=float)
            return X_arr @ self.coef_ + self.intercept_

from app.ml.models.base import BaseForecaster


class RidgeDemandForecaster(BaseForecaster):
    """Supervised L2-regularized linear model capturing seasonality, trend, lag dynamics, and exogenous parameters."""

    FEATURE_COLUMNS = [
        "day_of_week",
        "is_weekend",
        "month",
        "dow_sin",
        "dow_cos",
        "month_sin",
        "month_cos",
        "trend_time_index",
        "trend_slope_7d",
        "seasonal_dow_index",
        "lag_1",
        "lag_7",
        "rolling_7_mean",
        "seasonality_index",
        "trend_factor",
        "is_holiday",
        "is_promotion",
        "discount_pct",
    ]

    def __init__(self, alpha: float = 1.0):
        super().__init__(name="Ridge Regression (Lag + Seasonal + Trend)")
        self.alpha = alpha
        self.model = Ridge(alpha=alpha)
        self.fitted_features: List[str] = []
        self.last_known_row: Optional[pd.Series] = None
        self.recent_demand_history: List[float] = []

    def fit(self, y: pd.Series, X: Optional[pd.DataFrame] = None) -> "RidgeDemandForecaster":
        if X is None or X.empty:
            raise ValueError("RidgeDemandForecaster requires feature matrix X.")

        self.fitted_features = [col for col in self.FEATURE_COLUMNS if col in X.columns]
        if not self.fitted_features:
            raise ValueError("None of the required lag or seasonal feature columns were found in X.")

        combined = X[self.fitted_features].copy()
        combined["target"] = y.values

        clean_combined = combined.dropna().reset_index(drop=True)
        if len(clean_combined) < 3:
            clean_combined = combined.fillna(0.0).reset_index(drop=True)

        X_train = clean_combined[self.fitted_features].values
        y_train = clean_combined["target"].values

        self.model.fit(X_train, y_train)
        self.last_known_row = X.iloc[-1].copy() if not X.empty else None
        self.recent_demand_history = [float(v) for v in y.dropna().tail(14).values]
        self.is_fitted = True
        return self

    def predict(self, horizon: int, X_future: Optional[pd.DataFrame] = None) -> np.ndarray:
        if not self.is_fitted:
            raise RuntimeError("Model must be fitted before predict.")

        if X_future is not None and not X_future.empty and len(X_future) >= horizon:
            # Direct prediction using provided feature rows (e.g., test set or pre-built future scenario matrix)
            X_eval_df = X_future.head(horizon).copy()
            for col in self.fitted_features:
                if col not in X_eval_df.columns:
                    X_eval_df[col] = 1.0 if col in ("seasonality_index", "trend_factor", "seasonal_dow_index") else 0.0
            X_eval = X_eval_df[self.fitted_features].fillna(0.0).values
            preds = self.model.predict(X_eval)
            return np.maximum(0.0, np.round(preds, 2))

        # Autoregressive recursive projection updating cyclical, trend, lag, and future exogenous inputs
        predictions = []
        curr_lags = (
            self.last_known_row.copy()
            if self.last_known_row is not None
            else pd.Series(0.0, index=self.fitted_features)
        )
        recent_demands = list(self.recent_demand_history) or [float(curr_lags.get("lag_1", 0.0))]

        for step in range(horizon):
            # Apply future exogenous row if provided (even when full lag columns aren't pre-built)
            if X_future is not None and not X_future.empty and step < len(X_future):
                f_row = X_future.iloc[step]
                for ext_col in [
                    "day_of_week", "is_weekend", "month",
                    "dow_sin", "dow_cos", "month_sin", "month_cos",
                    "seasonality_index", "trend_factor", "is_holiday", "is_promotion", "discount_pct",
                ]:
                    if ext_col in self.fitted_features and ext_col in f_row and pd.notna(f_row[ext_col]):
                        curr_lags[ext_col] = float(f_row[ext_col])

            row_vals = np.array([float(curr_lags.get(f, 0.0)) for f in self.fitted_features]).reshape(1, -1)
            y_hat = float(max(0.0, self.model.predict(row_vals)[0]))

            # If exogenous seasonality/trend multipliers weren't strongly represented in sparse training data,
            # ensure explicit scenario multipliers still reflect smoothly when != 1.0
            if X_future is not None and not X_future.empty and step < len(X_future):
                f_row = X_future.iloc[step]
                if "seasonality_index" not in self.fitted_features:
                    y_hat *= float(f_row.get("seasonality_index", 1.0) or 1.0)
                if "trend_factor" not in self.fitted_features:
                    y_hat *= float(f_row.get("trend_factor", 1.0) or 1.0)

            predictions.append(round(max(0.0, y_hat), 2))

            # Update lag & rolling state for next recursive step
            recent_demands.append(y_hat)
            if "lag_1" in curr_lags:
                curr_lags["lag_1"] = y_hat
            if "lag_7" in curr_lags and len(recent_demands) >= 7:
                curr_lags["lag_7"] = float(recent_demands[-7])
            if "rolling_7_mean" in curr_lags:
                curr_lags["rolling_7_mean"] = float(np.mean(recent_demands[-7:]))
            if "trend_slope_7d" in curr_lags and len(recent_demands) >= 7:
                curr_lags["trend_slope_7d"] = float((recent_demands[-1] - recent_demands[-7]) / 6.0)
            if "day_of_week" in curr_lags:
                next_dow = (int(curr_lags["day_of_week"]) + 1) % 7
                curr_lags["day_of_week"] = next_dow
                if "is_weekend" in curr_lags:
                    curr_lags["is_weekend"] = 1 if next_dow in [5, 6] else 0
                if "dow_sin" in curr_lags:
                    curr_lags["dow_sin"] = float(np.sin(2.0 * np.pi * next_dow / 7.0))
                if "dow_cos" in curr_lags:
                    curr_lags["dow_cos"] = float(np.cos(2.0 * np.pi * next_dow / 7.0))

        return np.array(predictions, dtype=float)

    def get_params(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "alpha": self.alpha,
            "features_used": self.fitted_features,
        }
