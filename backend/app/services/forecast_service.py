import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from bson import ObjectId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
import numpy as np
import pandas as pd

from app.ml.pipeline import demand_pipeline
from app.ml.evaluator import model_evaluator
from app.ml.metrics import METRIC_DEFINITIONS
from app.ml.models.base import BaseForecaster
from app.ml.models.naive import NaiveForecaster
from app.ml.models.moving_average import MovingAverageForecaster
from app.ml.models.exponential_smoothing import ExponentialSmoothingForecaster
from app.ml.models.holt_winters import HoltWintersTrendSeasonalForecaster
from app.ml.models.ridge_regression import RidgeDemandForecaster
from app.ml.models.gradient_boosting import GradientBoostingDemandForecaster
from app.schemas.forecast import (
    BatchForecastItem,
    BatchForecastResponse,
    ForecastGenerateRequest,
    ForecastResponse,
    ForecastPredictionPoint,
    HistoricalDemandPoint,
    ModelComparisonItem,
)

logger = logging.getLogger("forecastflow.forecasting")


def _ensure_utc(dt: Optional[datetime]) -> datetime:
    if dt is None:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class ForecastService:
    """Service layer managing time-series training, backtesting evaluation, demand forecasting, and batch scheduling."""

    CACHE_TTL_HOURS: float = 24.0

    @staticmethod
    def _create_future_date_series(last_date_str: str, horizon: int) -> List[str]:
        """Constructs forward-looking calendar date strings [t+1, ..., t+H]."""
        start = pd.to_datetime(last_date_str) + timedelta(days=1)
        future_dates = pd.date_range(start=start, periods=horizon, freq="D")
        return [d.strftime("%Y-%m-%d") for d in future_dates]

    @staticmethod
    def _normalize_strategy(preference: Optional[str]) -> str:
        pref = (preference or "auto").lower().strip()
        if pref in ("best", "best_of_all"):
            return "best"
        return pref

    async def _build_future_exogenous_df(
        self,
        db: AsyncIOMotorDatabase,
        product_id: str,
        future_dates: List[str],
        request: ForecastGenerateRequest,
    ) -> tuple[pd.DataFrame, Optional[Dict[str, Any]]]:
        """Constructs future calendar + exogenous feature frame from stored external factors and request overrides."""
        rows: List[Dict[str, Any]] = []
        stored_map: Dict[str, Dict[str, Any]] = {}

        if future_dates and db is not None:
            try:
                cursor = db.external_factors.find(
                    {
                        "date": {"$in": future_dates},
                        "$or": [{"product_id": str(product_id)}, {"product_id": None}, {"product_id": ""}],
                    },
                    {"_id": 0},
                )
                docs = await cursor.to_list(length=500)
                # Global first, then product-specific overrides
                for doc in docs:
                    if not doc.get("product_id"):
                        stored_map[doc["date"]] = doc
                for doc in docs:
                    if doc.get("product_id"):
                        stored_map[doc["date"]] = doc
            except Exception:
                pass

        has_override = any(
            v is not None
            for v in (
                request.seasonality_index,
                request.trend_factor,
                request.is_promotion,
                request.is_holiday,
                request.discount_pct,
            )
        )
        applied_scenario: Optional[Dict[str, Any]] = None
        if has_override or stored_map:
            applied_scenario = {
                "seasonality_index": request.seasonality_index if request.seasonality_index is not None else 1.0,
                "trend_factor": request.trend_factor if request.trend_factor is not None else 1.0,
                "is_promotion": bool(request.is_promotion) if request.is_promotion is not None else False,
                "is_holiday": bool(request.is_holiday) if request.is_holiday is not None else False,
                "discount_pct": request.discount_pct if request.discount_pct is not None else 0.0,
                "stored_factor_days": len(stored_map),
            }

        for d_str in future_dates:
            dt = pd.to_datetime(d_str)
            dow = int(dt.dayofweek)
            month = int(dt.month)
            stored = stored_map.get(d_str, {})

            s_idx = (
                float(request.seasonality_index)
                if request.seasonality_index is not None
                else float(stored.get("seasonality_index", 1.0) or 1.0)
            )
            t_fac = (
                float(request.trend_factor)
                if request.trend_factor is not None
                else float(stored.get("trend_factor", 1.0) or 1.0)
            )
            promo = (
                int(bool(request.is_promotion))
                if request.is_promotion is not None
                else int(bool(stored.get("is_promotion", False)))
            )
            holiday = (
                int(bool(request.is_holiday))
                if request.is_holiday is not None
                else int(bool(stored.get("is_holiday", False)))
            )
            disc = (
                float(request.discount_pct)
                if request.discount_pct is not None
                else float(stored.get("discount_pct", 0.0) or 0.0)
            )

            rows.append({
                "date": d_str,
                "day_of_week": dow,
                "is_weekend": 1 if dow in (5, 6) else 0,
                "month": month,
                "dow_sin": round(float(np.sin(2.0 * np.pi * dow / 7.0)), 4),
                "dow_cos": round(float(np.cos(2.0 * np.pi * dow / 7.0)), 4),
                "month_sin": round(float(np.sin(2.0 * np.pi * (month - 1) / 12.0)), 4),
                "month_cos": round(float(np.cos(2.0 * np.pi * (month - 1) / 12.0)), 4),
                "seasonality_index": s_idx,
                "trend_factor": t_fac,
                "is_promotion": promo,
                "is_holiday": holiday,
                "discount_pct": disc,
            })

        return pd.DataFrame(rows), applied_scenario

    async def generate_forecast(
        self,
        db: AsyncIOMotorDatabase,
        request: ForecastGenerateRequest,
    ) -> ForecastResponse:
        """Runs the time-series pipeline, evaluates models on time-split, and produces predictions.

        Leverages MongoDB cache if fresh forecast exists and force_retrain is False,
        matching strategy and no newer dataset/scenario update occurred.
        """
        if not ObjectId.is_valid(request.product_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid product ID: '{request.product_id}'",
            )

        now = datetime.now(timezone.utc)
        strategy = self._normalize_strategy(request.model_preference)
        has_scenario_override = any(
            v is not None
            for v in (
                request.seasonality_index,
                request.trend_factor,
                request.is_promotion,
                request.is_holiday,
                request.discount_pct,
            )
        )

        # 0. Check cache to avoid unnecessary retraining
        if not request.force_retrain and not has_scenario_override:
            cached = await self.get_latest_forecast(db, request.product_id)
            if cached and cached.generated_timestamp:
                gen_time_utc = _ensure_utc(cached.generated_timestamp)
                age_seconds = (now - gen_time_utc).total_seconds()
                same_strategy = (cached.selection_strategy or "auto") == strategy
                # Also verify no newer sales or dataset/factor updates happened after forecast generation
                latest_sale = await db.sales.find_one(
                    {"items.product_id": str(request.product_id)},
                    sort=[("created_at", -1), ("sale_date", -1)],
                    projection={"created_at": 1},
                )
                latest_ds_update = await db.dataset_updates.find_one(
                    {},
                    sort=[("updated_at", -1)],
                    projection={"updated_at": 1},
                )
                sale_after_cache = False
                if latest_sale and latest_sale.get("created_at"):
                    if _ensure_utc(latest_sale["created_at"]) > gen_time_utc:
                        sale_after_cache = True
                if latest_ds_update and latest_ds_update.get("updated_at"):
                    if _ensure_utc(latest_ds_update["updated_at"]) > gen_time_utc:
                        sale_after_cache = True

                if (
                    not sale_after_cache
                    and same_strategy
                    and age_seconds < (self.CACHE_TTL_HOURS * 3600)
                    and cached.forecast_horizon >= request.horizon
                ):
                    logger.info(
                        "Returning fresh cached forecast for product %s (age: %.1f hrs)",
                        request.product_id,
                        age_seconds / 3600.0,
                    )
                    cached.is_cached = True
                    if cached.forecast_horizon > request.horizon:
                        cached.predictions = cached.predictions[:request.horizon]
                        cached.forecast_horizon = request.horizon
                    return cached

        # 1. Fetch Product metadata
        product = await db.products.find_one({"_id": ObjectId(request.product_id)})
        if not product:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Product not found: '{request.product_id}'",
            )

        p_name = product.get("name", "Product")
        p_sku = product.get("sku", "SKU")

        # 2. Extract and preprocess historical sales dataset
        features_df, validation = await demand_pipeline.run(
            db=db,
            product_id=request.product_id,
            freq="D",
        )
        prep_summary = validation.model_dump()

        # Build recent historical demand points (last 45 days) for visual context in UI
        historical_points: List[HistoricalDemandPoint] = []
        if not features_df.empty:
            tail_df = features_df.tail(45)
            for _, row in tail_df.iterrows():
                d_str = row["date"].strftime("%Y-%m-%d") if isinstance(row["date"], pd.Timestamp) else str(row["date"])
                historical_points.append(
                    HistoricalDemandPoint(
                        date=d_str,
                        demand=round(float(row.get("demand", 0.0)), 2),
                    )
                )

        # 3. Handle cold-start / sparse data edge cases (< 4 observations) gracefully
        if features_df.empty or len(features_df) < 4:
            logger.info(
                "Product %s has sparse historical observations (%d rows). Using baseline fallback.",
                request.product_id,
                len(features_df),
            )
            last_date_str = (
                features_df["date"].iloc[-1].strftime("%Y-%m-%d")
                if not features_df.empty
                else now.strftime("%Y-%m-%d")
            )
            future_dates = self._create_future_date_series(last_date_str, request.horizon)

            fallback_val = float(product.get("reorder_point", 5.0)) / max(1, request.horizon)
            if not features_df.empty and features_df["demand"].sum() > 0:
                fallback_val = float(features_df["demand"].mean())

            s_mult = float(request.seasonality_index or 1.0) * float(request.trend_factor or 1.0)
            fallback_val = max(0.5, round(fallback_val * s_mult, 2))

            predictions = [
                ForecastPredictionPoint(
                    date=d,
                    predicted_demand=fallback_val,
                    lower_bound=round(max(0.0, fallback_val * 0.7), 2),
                    upper_bound=round(fallback_val * 1.3, 2),
                )
                for d in future_dates
            ]

            sparse_msg = (
                f"Insufficient historical sales data ({len(features_df)} recorded period(s), minimum 4 required "
                "for backtesting and regression). Conservative baseline fallback applied."
            )

            response = ForecastResponse(
                product_id=request.product_id,
                product_name=p_name,
                product_sku=p_sku,
                model_used="Baseline (Sparse Data Fallback)",
                selection_strategy=strategy,
                model_weights={"Baseline (Sparse Data Fallback)": 1.0},
                forecast_horizon=request.horizon,
                forecast_date=now,
                generated_timestamp=now,
                predictions=predictions,
                historical_data=historical_points,
                evaluation_metrics={"mae": 0.0, "rmse": 0.0, "mape": 0.0, "smape": 0.0, "r2": 0.0},
                model_comparison=[],
                preprocessing_summary=prep_summary,
                metric_definitions=METRIC_DEFINITIONS,
                created_at=now,
                is_cached=False,
                insufficient_data=True,
                message=sparse_msg,
            )

            if request.save:
                doc = {
                    "product_id": ObjectId(request.product_id),
                    "product_name": p_name,
                    "product_sku": p_sku,
                    "model_used": response.model_used,
                    "selection_strategy": strategy,
                    "model_weights": response.model_weights,
                    "forecast_period": "daily",
                    "forecast_date": now,
                    "horizon_days": request.horizon,
                    "predictions": [p.model_dump() for p in predictions],
                    "historical_data": [h.model_dump() for h in historical_points],
                    "evaluation_metrics": response.evaluation_metrics,
                    "model_comparison": [],
                    "preprocessing_summary": prep_summary,
                    "metric_definitions": METRIC_DEFINITIONS,
                    "generated_timestamp": now,
                    "created_at": now,
                    "insufficient_data": True,
                    "message": sparse_msg,
                }
                res = await db.forecasts.insert_one(doc)
                response.id = str(res.inserted_id)

            return response

        # 4. Multi-Model Time-Aware Evaluation and Selection (Best, Average, Hybrid, or Specific)
        eval_result = model_evaluator.evaluate_and_compare(
            df=features_df,
            horizon=request.horizon,
            selection_strategy=strategy,
            include_ensembles=True,
            include_holt_winters=True,
        )

        comparison_items = [
            ModelComparisonItem(
                model_name=c["model_name"],
                model_type=c.get("model_type", "statistical"),
                mae=c["mae"] if np.isfinite(c["mae"]) else 9999.0,
                rmse=c["rmse"] if np.isfinite(c["rmse"]) else 9999.0,
                mape=c["mape"] if np.isfinite(c["mape"]) else 999.0,
                smape=c["smape"] if np.isfinite(c["smape"]) else 200.0,
                r2=c.get("r2", 0.0),
                bias=c.get("bias", 0.0),
                is_selected=c.get("is_selected", False),
                predictions=c.get("predictions", []),
                weights=c.get("params", {}).get("weights") if isinstance(c.get("params"), dict) else None,
            )
            for c in eval_result["comparison_table"]
        ]

        active_model = eval_result["champion_model"]
        chosen_model_name = eval_result["champion_model_name"]
        chosen_metrics = eval_result["best_metrics"]
        model_weights = eval_result.get("model_weights", {})
        auto_decision_reason = eval_result.get("auto_decision_reason")
        split_info = eval_result.get("split_info")
        test_dates = eval_result.get("test_dates", [])
        test_actuals = eval_result.get("test_actuals", [])

        # 5. Generate Forward-Looking Predictions with Exogenous Seasonality/Trend Factors
        last_date_str = features_df["date"].iloc[-1].strftime("%Y-%m-%d")
        future_dates = self._create_future_date_series(last_date_str, request.horizon)
        future_exog_df, applied_scenario = await self._build_future_exogenous_df(
            db=db,
            product_id=request.product_id,
            future_dates=future_dates,
            request=request,
        )

        raw_preds = active_model.predict(horizon=request.horizon, X_future=future_exog_df)

        # For pure statistical baselines (Naive / Moving Average / SES) that don't take X_future natively,
        # modulate by explicit user scenario factors if provided
        if not isinstance(active_model, (RidgeDemandForecaster, HoltWintersTrendSeasonalForecaster, GradientBoostingDemandForecaster)) and applied_scenario:
            if not hasattr(active_model, "models"):  # not ensemble (ensemble already delegates X_future to submodels)
                for i in range(len(raw_preds)):
                    f_row = future_exog_df.iloc[i]
                    mult = float(f_row["seasonality_index"]) * float(f_row["trend_factor"])
                    if int(f_row["is_promotion"]) == 1:
                        mult *= 1.15
                    if int(f_row["is_holiday"]) == 1:
                        mult *= 1.10
                    raw_preds[i] = round(max(0.0, float(raw_preds[i]) * mult), 2)

        std_error = chosen_metrics.get("rmse", 1.0) or 1.0

        predictions = []
        for i, d in enumerate(future_dates):
            pred_val = round(max(0.0, float(raw_preds[i])), 2)
            predictions.append(
                ForecastPredictionPoint(
                    date=d,
                    predicted_demand=pred_val,
                    lower_bound=round(max(0.0, pred_val - 1.28 * std_error), 2),
                    upper_bound=round(pred_val + 1.28 * std_error, 2),
                )
            )

        # 6. Optionally persist forecast to MongoDB
        forecast_id_str = None
        if request.save:
            forecast_doc = {
                "product_id": ObjectId(request.product_id),
                "product_name": p_name,
                "product_sku": p_sku,
                "model_used": chosen_model_name,
                "selection_strategy": strategy,
                "auto_decision_reason": auto_decision_reason,
                "model_weights": model_weights,
                "forecast_period": "daily",
                "forecast_date": now,
                "horizon_days": request.horizon,
                "predictions": [p.model_dump() for p in predictions],
                "historical_data": [h.model_dump() for h in historical_points],
                "evaluation_metrics": chosen_metrics,
                "model_comparison": [c.model_dump() for c in comparison_items],
                "split_info": split_info,
                "preprocessing_summary": prep_summary,
                "metric_definitions": METRIC_DEFINITIONS,
                "test_dates": test_dates,
                "test_actuals": test_actuals,
                "external_scenario_applied": applied_scenario,
                "generated_timestamp": now,
                "created_at": now,
                "insufficient_data": False,
                "message": None,
            }
            res = await db.forecasts.insert_one(forecast_doc)
            forecast_id_str = str(res.inserted_id)

        return ForecastResponse(
            id=forecast_id_str,
            product_id=request.product_id,
            product_name=p_name,
            product_sku=p_sku,
            model_used=chosen_model_name,
            selection_strategy=strategy,
            auto_decision_reason=auto_decision_reason,
            model_weights=model_weights,
            forecast_horizon=request.horizon,
            forecast_date=now,
            generated_timestamp=now,
            predictions=predictions,
            historical_data=historical_points,
            evaluation_metrics=chosen_metrics,
            model_comparison=comparison_items,
            split_info=split_info,
            preprocessing_summary=prep_summary,
            metric_definitions=METRIC_DEFINITIONS,
            test_dates=test_dates,
            test_actuals=test_actuals,
            external_scenario_applied=applied_scenario,
            created_at=now,
            is_cached=False,
            insufficient_data=False,
            message=None,
        )

    async def get_latest_forecast(
        self,
        db: AsyncIOMotorDatabase,
        product_id: str,
    ) -> Optional[ForecastResponse]:
        """Retrieves the most recent persisted forecast without re-running model training."""
        if not ObjectId.is_valid(product_id):
            return None

        doc = await db.forecasts.find_one(
            {"product_id": ObjectId(product_id)},
            sort=[("generated_timestamp", -1), ("created_at", -1)],
        )
        if not doc:
            return None

        product = await db.products.find_one({"_id": doc["product_id"]})
        p_name = doc.get("product_name") or (product.get("name") if product else "Product")
        p_sku = doc.get("product_sku") or (product.get("sku") if product else "SKU")

        historical_points = [HistoricalDemandPoint(**h) for h in doc.get("historical_data", [])] if doc.get("historical_data") else []

        gen_time = doc.get("generated_timestamp") or doc.get("created_at") or datetime.now(timezone.utc)

        return ForecastResponse(
            id=str(doc["_id"]),
            product_id=str(doc["product_id"]),
            product_name=p_name,
            product_sku=p_sku,
            model_used=doc.get("model_used", "Unknown"),
            selection_strategy=doc.get("selection_strategy", "auto"),
            auto_decision_reason=doc.get("auto_decision_reason"),
            model_weights=doc.get("model_weights", {}),
            forecast_horizon=doc.get("horizon_days", len(doc.get("predictions", []))),
            forecast_date=doc.get("forecast_date", gen_time),
            generated_timestamp=gen_time,
            predictions=[ForecastPredictionPoint(**p) for p in doc.get("predictions", [])],
            historical_data=historical_points,
            evaluation_metrics=doc.get("evaluation_metrics", {}),
            model_comparison=[ModelComparisonItem(**c) for c in doc.get("model_comparison", [])],
            split_info=doc.get("split_info"),
            preprocessing_summary=doc.get("preprocessing_summary"),
            metric_definitions=doc.get("metric_definitions") or METRIC_DEFINITIONS,
            test_dates=doc.get("test_dates", []),
            test_actuals=doc.get("test_actuals", []),
            external_scenario_applied=doc.get("external_scenario_applied"),
            created_at=doc.get("created_at", gen_time),
            is_cached=True,
            insufficient_data=doc.get("insufficient_data", False),
            message=doc.get("message"),
        )

    async def run_scheduled_forecasts(
        self,
        db: AsyncIOMotorDatabase,
        horizon: int = 7,
        force_retrain: bool = False,
        max_products: int = 50,
        model_preference: str = "auto",
    ) -> BatchForecastResponse:
        """Executes scheduled / batch forecasting across active products.

        Skips retraining when a fresh forecast within CACHE_TTL_HOURS exists unless force_retrain is True.
        """
        now = datetime.now(timezone.utc)
        cursor = db.products.find({"is_active": True}).limit(max_products)
        products = await cursor.to_list(length=max_products)

        total = len(products)
        successful = 0
        failed = 0
        cached_used = 0
        items: List[BatchForecastItem] = []

        logger.info(
            "Starting scheduled forecast run for %d active products (horizon=%d, strategy=%s)",
            total,
            horizon,
            model_preference,
        )

        for prod in products:
            p_id = str(prod["_id"])
            p_name = prod.get("name", "Unknown")
            p_sku = prod.get("sku", "")

            try:
                result = await self.generate_forecast(
                    db=db,
                    request=ForecastGenerateRequest(
                        product_id=p_id,
                        horizon=horizon,
                        model_preference=model_preference,
                        force_retrain=force_retrain,
                        save=True,
                    ),
                )
                if result.is_cached:
                    cached_used += 1
                successful += 1
                items.append(
                    BatchForecastItem(
                        product_id=p_id,
                        product_name=p_name,
                        product_sku=p_sku,
                        model_used=result.model_used,
                        forecast_horizon=result.forecast_horizon,
                        is_cached=result.is_cached,
                        status="success",
                        error=None,
                    )
                )
            except Exception as exc:
                failed += 1
                logger.error("Failed scheduled forecast for product %s (%s): %s", p_id, p_name, exc)
                items.append(
                    BatchForecastItem(
                        product_id=p_id,
                        product_name=p_name,
                        product_sku=p_sku,
                        model_used="None",
                        forecast_horizon=horizon,
                        is_cached=False,
                        status="error",
                        error=str(exc),
                    )
                )

        logger.info(
            "Scheduled forecast completed: %d total, %d success (%d from cache), %d failed",
            total,
            successful,
            cached_used,
            failed,
        )

        return BatchForecastResponse(
            total_processed=total,
            successful=successful,
            failed=failed,
            cached_used=cached_used,
            executed_at=now,
            results=items,
        )


forecast_service = ForecastService()
