from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
from app.ml.models.base import BaseForecaster


class _RegressionTreeNode:
    """Lightweight CART regression tree node implemented in pure NumPy."""

    __slots__ = ("feature_idx", "threshold", "left", "right", "value")

    def __init__(
        self,
        feature_idx: Optional[int] = None,
        threshold: Optional[float] = None,
        left: Optional["_RegressionTreeNode"] = None,
        right: Optional["_RegressionTreeNode"] = None,
        value: Optional[float] = None,
    ):
        self.feature_idx = feature_idx
        self.threshold = threshold
        self.left = left
        self.right = right
        self.value = value

    def predict_one(self, x: np.ndarray) -> float:
        if self.value is not None:
            return self.value
        if x[self.feature_idx] <= self.threshold:
            return self.left.predict_one(x)
        return self.right.predict_one(x)


def _fit_cart_tree(
    X: np.ndarray,
    y: np.ndarray,
    depth: int = 0,
    max_depth: int = 3,
    min_samples_leaf: int = 4,
) -> _RegressionTreeNode:
    n_samples, n_features = X.shape
    mean_val = float(np.mean(y)) if n_samples > 0 else 0.0

    if depth >= max_depth or n_samples < 2 * min_samples_leaf or float(np.var(y)) < 1e-8:
        return _RegressionTreeNode(value=mean_val)

    best_sse = float("inf")
    best_feat = None
    best_thresh = None
    best_left_mask = None

    total_sum = float(np.sum(y))

    for j in range(n_features):
        col = X[:, j]
        unique_vals = np.unique(col)
        if len(unique_vals) <= 1:
            continue
        # Evaluate candidate midpoints (capped at 16 quantiles for speed)
        if len(unique_vals) > 16:
            candidates = np.quantile(col, np.linspace(0.1, 0.9, 15))
        else:
            candidates = (unique_vals[:-1] + unique_vals[1:]) / 2.0

        for thresh in candidates:
            left_mask = col <= thresh
            n_left = int(np.sum(left_mask))
            n_right = n_samples - n_left
            if n_left < min_samples_leaf or n_right < min_samples_leaf:
                continue

            left_sum = float(np.sum(y[left_mask]))
            right_sum = total_sum - left_sum
            # Minimizing SSE is equivalent to maximizing (left_sum^2 / n_left + right_sum^2 / n_right)
            score = -(left_sum * left_sum / n_left + right_sum * right_sum / n_right)
            if score < best_sse:
                best_sse = score
                best_feat = j
                best_thresh = float(thresh)
                best_left_mask = left_mask

    if best_feat is None or best_left_mask is None:
        return _RegressionTreeNode(value=mean_val)

    left_node = _fit_cart_tree(
        X[best_left_mask], y[best_left_mask], depth + 1, max_depth, min_samples_leaf
    )
    right_node = _fit_cart_tree(
        X[~best_left_mask], y[~best_left_mask], depth + 1, max_depth, min_samples_leaf
    )
    return _RegressionTreeNode(
        feature_idx=best_feat,
        threshold=best_thresh,
        left=left_node,
        right=right_node,
    )


class GradientBoostingDemandForecaster(BaseForecaster):
    """Non-linear Gradient Boosted Regression Trees (GBRT) capturing interactions between
    seasonality, trend, promotions, holidays, and autoregressive demand lags."""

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

    def __init__(
        self,
        n_estimators: int = 35,
        learning_rate: float = 0.08,
        max_depth: int = 3,
        min_samples_leaf: int = 4,
    ):
        super().__init__(name="Gradient Boosted Trees (Non-Linear ML)")
        self.n_estimators = n_estimators
        self.learning_rate = learning_rate
        self.max_depth = max_depth
        self.min_samples_leaf = min_samples_leaf
        self.init_pred: float = 0.0
        self.trees: List[_RegressionTreeNode] = []
        self.fitted_features: List[str] = []
        self.last_known_row: Optional[pd.Series] = None
        self.recent_demand_history: List[float] = []

    def _predict_matrix(self, X_arr: np.ndarray) -> np.ndarray:
        preds = np.full(len(X_arr), self.init_pred, dtype=float)
        for tree in self.trees:
            tree_preds = np.array([tree.predict_one(row) for row in X_arr], dtype=float)
            preds += self.learning_rate * tree_preds
        return preds

    def fit(self, y: pd.Series, X: Optional[pd.DataFrame] = None) -> "GradientBoostingDemandForecaster":
        if X is None or X.empty:
            raise ValueError("GradientBoostingDemandForecaster requires feature matrix X.")

        self.fitted_features = [col for col in self.FEATURE_COLUMNS if col in X.columns]
        if not self.fitted_features:
            raise ValueError("No valid feature columns found in X for GradientBoostingDemandForecaster.")

        combined = X[self.fitted_features].copy()
        combined["target"] = y.values
        clean_combined = combined.dropna().reset_index(drop=True)
        if len(clean_combined) < 6:
            clean_combined = combined.fillna(0.0).reset_index(drop=True)

        X_train = clean_combined[self.fitted_features].values.astype(float)
        y_train = clean_combined["target"].values.astype(float)

        self.init_pred = float(np.mean(y_train)) if len(y_train) > 0 else 0.0
        self.trees = []
        current_pred = np.full(len(y_train), self.init_pred, dtype=float)

        for _ in range(self.n_estimators):
            residuals = y_train - current_pred
            tree = _fit_cart_tree(
                X_train,
                residuals,
                depth=0,
                max_depth=self.max_depth,
                min_samples_leaf=self.min_samples_leaf,
            )
            self.trees.append(tree)
            tree_preds = np.array([tree.predict_one(row) for row in X_train], dtype=float)
            current_pred += self.learning_rate * tree_preds

        self.last_known_row = X.iloc[-1].copy() if not X.empty else None
        self.recent_demand_history = [float(v) for v in y.dropna().tail(14).values]
        self.is_fitted = True
        return self

    def predict(self, horizon: int, X_future: Optional[pd.DataFrame] = None) -> np.ndarray:
        if not self.is_fitted:
            raise RuntimeError("Model must be fitted before predict.")

        if X_future is not None and not X_future.empty and len(X_future) >= horizon:
            X_eval_df = X_future.head(horizon).copy()
            for col in self.fitted_features:
                if col not in X_eval_df.columns:
                    X_eval_df[col] = (
                        1.0 if col in ("seasonality_index", "trend_factor", "seasonal_dow_index") else 0.0
                    )
            X_eval = X_eval_df[self.fitted_features].fillna(0.0).values.astype(float)
            preds = self._predict_matrix(X_eval)
            return np.maximum(0.0, np.round(preds, 2))

        predictions = []
        curr_lags = (
            self.last_known_row.copy()
            if self.last_known_row is not None
            else pd.Series(0.0, index=self.fitted_features)
        )
        recent_demands = list(self.recent_demand_history) or [float(curr_lags.get("lag_1", 0.0))]

        for step in range(horizon):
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
            y_hat = float(max(0.0, self._predict_matrix(row_vals)[0]))
            predictions.append(round(y_hat, 2))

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
            "n_estimators": self.n_estimators,
            "learning_rate": self.learning_rate,
            "max_depth": self.max_depth,
            "features_used": self.fitted_features,
        }
