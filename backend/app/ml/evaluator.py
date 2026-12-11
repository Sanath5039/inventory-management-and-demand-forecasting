from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd

from app.ml.metrics import METRIC_DEFINITIONS, evaluate_forecast
from app.ml.split import describe_split, time_series_train_test_split
from app.ml.models.base import BaseForecaster
from app.ml.models.naive import NaiveForecaster
from app.ml.models.moving_average import MovingAverageForecaster
from app.ml.models.exponential_smoothing import ExponentialSmoothingForecaster
from app.ml.models.holt_winters import HoltWintersTrendSeasonalForecaster
from app.ml.models.ridge_regression import RidgeDemandForecaster
from app.ml.models.gradient_boosting import GradientBoostingDemandForecaster
from app.ml.models.ensemble import EnsembleDemandForecaster


class ModelComparisonEvaluator:
    """Performs time-aware backtesting evaluation, compares models across MAE/RMSE/MAPE/sMAPE/R2,
    and supports Best-of-All, Average-of-All, and Hybrid (Stat + ML) model selection."""

    @staticmethod
    def _compute_hybrid_weights(successful_results: List[Dict[str, Any]]) -> Dict[str, float]:
        """Computes inverse-MAE^2 weights across successful base models, favoring Stat + ML diversity."""
        raw_weights: Dict[str, float] = {}
        for r in successful_results:
            mae_val = max(float(r["mae"]), 0.05)
            # Inverse-squared error gives higher weight to top performers while retaining ensemble stability
            w = 1.0 / (mae_val ** 2)
            # Slight diversity boost if model belongs to Ridge ML, Gradient Boosting ML, or Holt-Winters Seasonal/Trend
            name_low = r["model_name"].lower()
            if "ridge" in name_low or "holt-winters" in name_low or "gradient boosted" in name_low:
                w *= 1.15
            raw_weights[r["model_name"]] = w

        total = sum(raw_weights.values()) or 1.0
        return {k: round(v / total, 4) for k, v in raw_weights.items()}

    @staticmethod
    def _match_preference(preference: str, comparison_table: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        pref = (preference or "auto").lower().strip()
        if pref in ("auto", "best", "best_of_all"):
            return None
        alias_map = {
            "average": "average of all models",
            "average_all": "average of all models",
            "hybrid": "hybrid model",
            "ridge": "ridge regression",
            "gradient_boosting": "gradient boosted",
            "gbrt": "gradient boosted",
            "holt_winters": "holt-winters",
            "exponential_smoothing": "exponential smoothing",
            "moving_average": "moving average",
            "baseline": "baseline",
            "naive": "baseline",
        }
        target = alias_map.get(pref, pref)
        for c in comparison_table:
            if c.get("success") and target in c["model_name"].lower():
                return c
        return None

    @classmethod
    def evaluate_and_compare(
        cls,
        df: pd.DataFrame,
        horizon: int = 7,
        custom_models: Optional[List[BaseForecaster]] = None,
        selection_strategy: str = "best",
        include_ensembles: bool = False,
        include_holt_winters: bool = False,
    ) -> Dict[str, Any]:
        """Evaluates candidate models on a chronological test split and builds selected model/ensemble."""
        if df.empty or len(df) < 4:
            raise ValueError(
                f"Insufficient historical data ({len(df)} records). At least 4 observations required for evaluation."
            )

        effective_horizon = min(horizon, max(1, len(df) // 3))

        # 1. Time-aware chronological train/test split
        train_df, test_df = time_series_train_test_split(df, horizon=effective_horizon)
        split_info = describe_split(train_df, test_df)
        y_train = train_df["demand"]
        y_test = test_df["demand"].values

        # 2. Instantiate candidate models
        if custom_models is not None:
            models = custom_models
        else:
            models = [
                NaiveForecaster(strategy="last"),
                MovingAverageForecaster(window=min(7, len(train_df))),
                ExponentialSmoothingForecaster(),
            ]
            if include_holt_winters:
                models.append(HoltWintersTrendSeasonalForecaster())
            models.append(RidgeDemandForecaster(alpha=1.0))
            if include_ensembles:
                models.append(GradientBoostingDemandForecaster())

        comparison_results: List[Dict[str, Any]] = []
        fitted_models: Dict[str, BaseForecaster] = {}
        test_preds_by_model: Dict[str, np.ndarray] = {}

        for model in models:
            try:
                if isinstance(model, (RidgeDemandForecaster, HoltWintersTrendSeasonalForecaster, GradientBoostingDemandForecaster)):
                    model.fit(y=y_train, X=train_df)
                    preds = model.predict(horizon=len(test_df), X_future=test_df)
                else:
                    model.fit(y=y_train)
                    preds = model.predict(horizon=len(test_df))

                metrics = evaluate_forecast(y_true=y_test, y_pred=preds)

                comparison_results.append({
                    "model_name": model.name,
                    "model_type": "ml" if isinstance(model, (RidgeDemandForecaster, GradientBoostingDemandForecaster)) else "statistical",
                    "mae": metrics["mae"],
                    "rmse": metrics["rmse"],
                    "mape": metrics["mape"],
                    "smape": metrics["smape"],
                    "r2": metrics["r2"],
                    "bias": metrics["bias"],
                    "predictions": [round(float(p), 2) for p in preds],
                    "params": model.get_params(),
                    "success": True,
                })
                fitted_models[model.name] = model
                test_preds_by_model[model.name] = np.asarray(preds, dtype=float)

            except Exception as exc:
                comparison_results.append({
                    "model_name": model.name,
                    "model_type": "ml" if isinstance(model, RidgeDemandForecaster) else "statistical",
                    "mae": float("inf"),
                    "rmse": float("inf"),
                    "mape": float("inf"),
                    "smape": float("inf"),
                    "r2": 0.0,
                    "bias": 0.0,
                    "predictions": [],
                    "error": str(exc),
                    "success": False,
                })

        successful_base = [r for r in comparison_results if r["success"]]
        if not successful_base:
            raise RuntimeError("All candidate models failed during evaluation.")

        # 3. Compute Ensemble Strategies (Average of All Models & Hybrid Stat+ML Model)
        hybrid_weights: Dict[str, float] = {}
        average_weights: Dict[str, float] = {}
        if include_ensembles and len(successful_base) >= 2:
            # 3A. Average of All Models
            n_models = len(successful_base)
            average_weights = {r["model_name"]: round(1.0 / n_models, 4) for r in successful_base}
            avg_test_preds = np.mean(
                [test_preds_by_model[r["model_name"]] for r in successful_base],
                axis=0,
            )
            avg_metrics = evaluate_forecast(y_true=y_test, y_pred=avg_test_preds)
            comparison_results.append({
                "model_name": "Average of All Models (Ensemble)",
                "model_type": "ensemble_average",
                "mae": avg_metrics["mae"],
                "rmse": avg_metrics["rmse"],
                "mape": avg_metrics["mape"],
                "smape": avg_metrics["smape"],
                "r2": avg_metrics["r2"],
                "bias": avg_metrics["bias"],
                "predictions": [round(float(p), 2) for p in avg_test_preds],
                "params": {"mode": "average", "weights": average_weights},
                "success": True,
            })

            # 3B. Hybrid Model (Error-Weighted Stat + ML)
            hybrid_weights = cls._compute_hybrid_weights(successful_base)
            hybrid_test_preds = np.zeros(len(test_df), dtype=float)
            total_hw = 0.0
            for r in successful_base:
                w = hybrid_weights.get(r["model_name"], 0.0)
                hybrid_test_preds += w * test_preds_by_model[r["model_name"]]
                total_hw += w
            if total_hw > 0:
                hybrid_test_preds = hybrid_test_preds / total_hw
            hyb_metrics = evaluate_forecast(y_true=y_test, y_pred=hybrid_test_preds)
            comparison_results.append({
                "model_name": "Hybrid Model (Stat + ML Weighted)",
                "model_type": "ensemble_hybrid",
                "mae": hyb_metrics["mae"],
                "rmse": hyb_metrics["rmse"],
                "mape": hyb_metrics["mape"],
                "smape": hyb_metrics["smape"],
                "r2": hyb_metrics["r2"],
                "bias": hyb_metrics["bias"],
                "predictions": [round(float(p), 2) for p in hybrid_test_preds],
                "params": {"mode": "hybrid", "weights": hybrid_weights},
                "success": True,
            })

        # 4. Determine Champion / Selected Model according to selection_strategy
        successful_all = [r for r in comparison_results if r["success"]]
        best_base = sorted(successful_base, key=lambda r: (r["mae"], r["rmse"]))[0]
        best_overall = sorted(successful_all, key=lambda r: (r["mae"], r["rmse"]))[0]

        norm_strategy = (selection_strategy or "best").lower().strip()
        matched = cls._match_preference(norm_strategy, comparison_results)

        if matched is not None:
            selected_result = matched
            decision_reason = (
                f"Developer override '{norm_strategy}' selected '{selected_result['model_name']}' "
                f"(MAE {selected_result['mae']:.2f}, RMSE {selected_result['rmse']:.2f})."
            )
        elif norm_strategy == "auto":
            # Smart Auto: benchmark all individual models + Average Ensemble + Hybrid Model and pick the overall winner
            selected_result = best_overall
            decision_reason = (
                f"System automatically evaluated {len(successful_base)} individual models"
                f"{' plus Average Ensemble & Hybrid Model' if include_ensembles else ''} on the chronological test split "
                f"and selected '{selected_result['model_name']}' for achieving the lowest validation error "
                f"(MAE {selected_result['mae']:.2f}, RMSE {selected_result['rmse']:.2f})."
            )
        else:
            # 'best' picks the top single individual model
            selected_result = best_base
            decision_reason = (
                f"Best-of-All strategy selected top individual model '{selected_result['model_name']}' "
                f"(MAE {selected_result['mae']:.2f}, RMSE {selected_result['rmse']:.2f})."
            )

        selected_name = selected_result["model_name"]

        for r in comparison_results:
            r["is_selected"] = (r["model_name"] == selected_name)

        # 5. Refit all successful base models on 100% of historical data for forward forecasting
        refitted_models: List[BaseForecaster] = []
        selected_instance: Optional[BaseForecaster] = None

        for m in models:
            if m.name not in fitted_models:
                continue
            if isinstance(m, (RidgeDemandForecaster, HoltWintersTrendSeasonalForecaster, GradientBoostingDemandForecaster)):
                m.fit(y=df["demand"], X=df)
            else:
                m.fit(y=df["demand"])
            refitted_models.append(m)
            if m.name == selected_name:
                selected_instance = m

        active_weights: Dict[str, float] = {}
        if selected_result.get("model_type") == "ensemble_average":
            selected_instance = EnsembleDemandForecaster(
                models=refitted_models,
                mode="average",
                weights=average_weights,
            )
            active_weights = average_weights
        elif selected_result.get("model_type") == "ensemble_hybrid":
            selected_instance = EnsembleDemandForecaster(
                models=refitted_models,
                mode="hybrid",
                weights=hybrid_weights,
            )
            active_weights = hybrid_weights
        elif selected_instance is not None:
            active_weights = {selected_instance.name: 1.0}

        return {
            "champion_model_name": selected_name,
            "champion_model": selected_instance,
            "selection_strategy": norm_strategy,
            "auto_decision_reason": decision_reason,
            "model_weights": active_weights,
            "hybrid_weights": hybrid_weights,
            "best_metrics": {
                "mae": selected_result["mae"],
                "rmse": selected_result["rmse"],
                "mape": selected_result["mape"],
                "smape": selected_result["smape"],
                "r2": selected_result.get("r2", 0.0),
                "bias": selected_result.get("bias", 0.0),
            },
            "comparison_table": comparison_results,
            "split_info": split_info,
            "metric_definitions": METRIC_DEFINITIONS,
            "test_dates": [pd.to_datetime(d).strftime("%Y-%m-%d") for d in test_df["date"].values],
            "test_actuals": [round(float(a), 2) for a in y_test],
            "test_horizon": effective_horizon,
        }


model_evaluator = ModelComparisonEvaluator()
