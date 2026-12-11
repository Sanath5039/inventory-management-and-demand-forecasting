from typing import Any, Dict, List, Literal, Optional
import numpy as np
import pandas as pd
from app.ml.models.base import BaseForecaster
from app.ml.models.ridge_regression import RidgeDemandForecaster
from app.ml.models.holt_winters import HoltWintersTrendSeasonalForecaster
from app.ml.models.gradient_boosting import GradientBoostingDemandForecaster


class EnsembleDemandForecaster(BaseForecaster):
    """Combines multiple fitted forecasting models via Equal Average or Error-Weighted Hybrid blending."""

    def __init__(
        self,
        models: List[BaseForecaster],
        mode: Literal["average", "hybrid"] = "average",
        weights: Optional[Dict[str, float]] = None,
    ):
        label = (
            "Average of All Models (Ensemble)"
            if mode == "average"
            else "Hybrid Model (Stat + ML Weighted)"
        )
        super().__init__(name=label)
        self.models = models
        self.mode = mode
        if weights:
            self.weights = dict(weights)
        else:
            n = max(1, len(models))
            self.weights = {m.name: round(1.0 / n, 4) for m in models}
        self.is_fitted = all(m.is_fitted for m in models) and len(models) > 0

    def fit(self, y: pd.Series, X: Optional[pd.DataFrame] = None) -> "EnsembleDemandForecaster":
        for m in self.models:
            if isinstance(m, (RidgeDemandForecaster, HoltWintersTrendSeasonalForecaster, GradientBoostingDemandForecaster)):
                m.fit(y=y, X=X)
            else:
                m.fit(y=y)
        self.is_fitted = True
        return self

    def predict(self, horizon: int, X_future: Optional[pd.DataFrame] = None) -> np.ndarray:
        if not self.is_fitted or not self.models:
            raise RuntimeError("EnsembleDemandForecaster must have fitted sub-models before predict.")

        combined = np.zeros(horizon, dtype=float)
        total_w = 0.0

        for m in self.models:
            w = float(self.weights.get(m.name, 0.0))
            if w <= 0.0:
                continue
            if isinstance(m, (RidgeDemandForecaster, HoltWintersTrendSeasonalForecaster, GradientBoostingDemandForecaster)):
                preds = m.predict(horizon=horizon, X_future=X_future)
            else:
                preds = m.predict(horizon=horizon)
            combined += w * np.asarray(preds, dtype=float)
            total_w += w

        if total_w > 0:
            combined = combined / total_w

        return np.maximum(0.0, np.round(combined, 2))

    def get_params(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "mode": self.mode,
            "weights": self.weights,
            "component_models": [m.name for m in self.models],
        }
