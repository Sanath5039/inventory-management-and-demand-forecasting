import asyncio
import calendar
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from bson import ObjectId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.schemas.automation import (
    AutomationFrequency,
    AutomationStatusResponse,
    MLRunLogResponse,
    MLScheduleCreate,
    MLScheduleResponse,
    MLScheduleUpdate,
)
from app.schemas.forecast import ForecastGenerateRequest
from app.schemas.recommendation import RecommendationGenerateRequest
from app.services.forecast_service import forecast_service
from app.services.recommendation_service import recommendation_service

logger = logging.getLogger("forecastflow.automation")


CADENCE_META: Dict[str, Dict[str, Any]] = {
    "monthly": {"label": "Monthly (Every 1 Month / 30d)", "days": 30, "months": 1},
    "quarterly": {"label": "Quarterly (Every 3 Months / 90d)", "days": 90, "months": 3},
    "half_yearly": {"label": "Half-Yearly (Every 6 Months / 180d)", "days": 180, "months": 6},
    "yearly": {"label": "Yearly (Every 12 Months / 365d)", "days": 365, "months": 12},
    "weekly": {"label": "Weekly (Every 7 Days)", "days": 7, "months": 0},
    "daily": {"label": "Daily (Every 24 Hours)", "days": 1, "months": 0},
}


def _add_months(dt: datetime, months: int) -> datetime:
    month_idx = dt.month - 1 + months
    year = dt.year + month_idx // 12
    month = month_idx % 12 + 1
    day = min(dt.day, calendar.monthrange(year, month)[1])
    return dt.replace(year=year, month=month, day=day)


def compute_next_run(from_dt: datetime, frequency: str) -> datetime:
    meta = CADENCE_META.get(frequency, CADENCE_META["monthly"])
    if meta["months"] > 0:
        return _add_months(from_dt, meta["months"])
    return from_dt + timedelta(days=meta["days"])


class MLAutomationSchedulerService:
    """Manages periodic automated end-to-end ML training, evaluation, model selection, and restock updates."""

    POLL_INTERVAL_SECONDS: int = 60

    def __init__(self) -> None:
        self._task: Optional[asyncio.Task] = None
        self._stop_event: Optional[asyncio.Event] = None
        self._running: bool = False

    @staticmethod
    def _doc_to_schedule(doc: Dict[str, Any]) -> MLScheduleResponse:
        freq = doc.get("frequency", "monthly")
        meta = CADENCE_META.get(freq, CADENCE_META["monthly"])
        return MLScheduleResponse(
            id=str(doc["_id"]),
            name=doc.get("name", "Automated ML Pipeline"),
            frequency=freq,
            frequency_label=meta["label"],
            interval_days=meta["days"],
            model_selection_strategy=doc.get("model_selection_strategy", "hybrid"),
            forecast_horizon_days=int(doc.get("forecast_horizon_days", 30)),
            planning_horizon_days=int(doc.get("planning_horizon_days", 14)),
            auto_update_recommendations=bool(doc.get("auto_update_recommendations", True)),
            force_retrain=bool(doc.get("force_retrain", True)),
            is_enabled=bool(doc.get("is_enabled", True)),
            last_run_at=doc.get("last_run_at"),
            next_run_at=doc.get("next_run_at"),
            last_run_status=doc.get("last_run_status"),
            last_run_summary=doc.get("last_run_summary"),
            created_at=doc.get("created_at"),
            updated_at=doc.get("updated_at"),
        )

    async def ensure_default_schedules(self, db: AsyncIOMotorDatabase) -> None:
        """Seeds standard Monthly, Quarterly, Half-Yearly, and Yearly schedules if none exist."""
        try:
            count = await db.ml_schedules.count_documents({})
            if count > 0:
                return

            now = datetime.now(timezone.utc)
            defaults = [
                {
                    "name": "Monthly Demand Retrain & Restock Cycle",
                    "frequency": "monthly",
                    "model_selection_strategy": "hybrid",
                    "forecast_horizon_days": 30,
                    "planning_horizon_days": 14,
                    "auto_update_recommendations": True,
                    "force_retrain": True,
                    "is_enabled": True,
                    "next_run_at": compute_next_run(now, "monthly"),
                },
                {
                    "name": "Quarterly Seasonal & Trend Recalibration",
                    "frequency": "quarterly",
                    "model_selection_strategy": "best",
                    "forecast_horizon_days": 60,
                    "planning_horizon_days": 30,
                    "auto_update_recommendations": True,
                    "force_retrain": True,
                    "is_enabled": True,
                    "next_run_at": compute_next_run(now, "quarterly"),
                },
                {
                    "name": "Half-Yearly Ensemble Benchmark Audit",
                    "frequency": "half_yearly",
                    "model_selection_strategy": "average",
                    "forecast_horizon_days": 90,
                    "planning_horizon_days": 30,
                    "auto_update_recommendations": True,
                    "force_retrain": True,
                    "is_enabled": False,
                    "next_run_at": compute_next_run(now, "half_yearly"),
                },
                {
                    "name": "Yearly Macro Demand & Safety Buffer Review",
                    "frequency": "yearly",
                    "model_selection_strategy": "hybrid",
                    "forecast_horizon_days": 90,
                    "planning_horizon_days": 60,
                    "auto_update_recommendations": True,
                    "force_retrain": True,
                    "is_enabled": False,
                    "next_run_at": compute_next_run(now, "yearly"),
                },
            ]
            for d in defaults:
                d["last_run_at"] = None
                d["last_run_status"] = "scheduled"
                d["last_run_summary"] = None
                d["created_at"] = now
                d["updated_at"] = now

            await db.ml_schedules.insert_many(defaults)
            logger.info("Initialized default ML automation schedules (monthly/quarterly/half-yearly/yearly).")
        except Exception as exc:
            logger.warning("Could not initialize default ML schedules: %s", exc)

    async def list_schedules(self, db: AsyncIOMotorDatabase) -> List[MLScheduleResponse]:
        await self.ensure_default_schedules(db)
        docs = await db.ml_schedules.find({}).sort("created_at", 1).to_list(length=100)
        return [self._doc_to_schedule(d) for d in docs]

    async def create_schedule(self, db: AsyncIOMotorDatabase, payload: MLScheduleCreate) -> MLScheduleResponse:
        now = datetime.now(timezone.utc)
        doc = {
            "name": payload.name.strip(),
            "frequency": payload.frequency,
            "model_selection_strategy": payload.model_selection_strategy,
            "forecast_horizon_days": payload.forecast_horizon_days,
            "planning_horizon_days": payload.planning_horizon_days,
            "auto_update_recommendations": payload.auto_update_recommendations,
            "force_retrain": payload.force_retrain,
            "is_enabled": payload.is_enabled,
            "last_run_at": None,
            "next_run_at": compute_next_run(now, payload.frequency) if payload.is_enabled else None,
            "last_run_status": "scheduled",
            "last_run_summary": None,
            "created_at": now,
            "updated_at": now,
        }
        res = await db.ml_schedules.insert_one(doc)
        doc["_id"] = res.inserted_id
        return self._doc_to_schedule(doc)

    async def update_schedule(
        self,
        db: AsyncIOMotorDatabase,
        schedule_id: str,
        payload: MLScheduleUpdate,
    ) -> MLScheduleResponse:
        if not ObjectId.is_valid(schedule_id):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid schedule ID.")
        existing = await db.ml_schedules.find_one({"_id": ObjectId(schedule_id)})
        if not existing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found.")

        now = datetime.now(timezone.utc)
        updates: Dict[str, Any] = {"updated_at": now}
        for field in (
            "name",
            "frequency",
            "model_selection_strategy",
            "forecast_horizon_days",
            "planning_horizon_days",
            "auto_update_recommendations",
            "force_retrain",
            "is_enabled",
        ):
            val = getattr(payload, field)
            if val is not None:
                updates[field] = val.strip() if isinstance(val, str) else val

        new_freq = updates.get("frequency", existing.get("frequency", "monthly"))
        new_enabled = updates.get("is_enabled", existing.get("is_enabled", True))
        if new_enabled and (payload.frequency is not None or payload.is_enabled is True or not existing.get("next_run_at")):
            updates["next_run_at"] = compute_next_run(now, new_freq)
        elif not new_enabled:
            updates["next_run_at"] = None

        await db.ml_schedules.update_one({"_id": ObjectId(schedule_id)}, {"$set": updates})
        updated = await db.ml_schedules.find_one({"_id": ObjectId(schedule_id)})
        return self._doc_to_schedule(updated)

    async def delete_schedule(self, db: AsyncIOMotorDatabase, schedule_id: str) -> Dict[str, str]:
        if not ObjectId.is_valid(schedule_id):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid schedule ID.")
        res = await db.ml_schedules.delete_one({"_id": ObjectId(schedule_id)})
        if res.deleted_count == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found.")
        return {"status": "deleted", "id": schedule_id}

    async def execute_schedule(
        self,
        db: AsyncIOMotorDatabase,
        schedule_id: str,
        trigger_type: str = "manual",
    ) -> MLRunLogResponse:
        """Executes the full automated ML pipeline (preprocess -> split/train -> evaluate/select -> restock) for a schedule."""
        if not ObjectId.is_valid(schedule_id):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid schedule ID.")
        schedule = await db.ml_schedules.find_one({"_id": ObjectId(schedule_id)})
        if not schedule:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found.")

        started = time.perf_counter()
        now = datetime.now(timezone.utc)
        freq = schedule.get("frequency", "monthly")
        strategy = schedule.get("model_selection_strategy", "hybrid")
        horizon = int(schedule.get("forecast_horizon_days", 30))
        planning_horizon = int(schedule.get("planning_horizon_days", 14))
        force_retrain = bool(schedule.get("force_retrain", True))
        auto_recs = bool(schedule.get("auto_update_recommendations", True))

        steps_completed: List[str] = []
        products = await db.products.find({"is_active": {"$ne": False}}).to_list(length=200)
        products_processed = len(products)
        forecasts_updated = 0
        failed_products = 0
        maes: List[float] = []
        rmses: List[float] = []
        recs_generated = 0
        run_status = "success"
        error_msg: Optional[str] = None

        try:
            steps_completed.append("1. Dataset Extraction & External Parameters Sync")
            steps_completed.append("2. Preprocessing (Cleaning, Outlier Capping, Calendar Imputation, Feature Engineering)")

            for prod in products:
                p_id = str(prod["_id"])
                try:
                    fc = await forecast_service.generate_forecast(
                        db=db,
                        request=ForecastGenerateRequest(
                            product_id=p_id,
                            horizon=horizon,
                            model_preference=strategy,
                            force_retrain=force_retrain,
                            save=True,
                        ),
                    )
                    forecasts_updated += 1
                    if fc.evaluation_metrics:
                        if "mae" in fc.evaluation_metrics:
                            maes.append(float(fc.evaluation_metrics["mae"]))
                        if "rmse" in fc.evaluation_metrics:
                            rmses.append(float(fc.evaluation_metrics["rmse"]))
                except Exception as prod_exc:
                    failed_products += 1
                    logger.warning("Automation forecast failed for product %s: %s", p_id, prod_exc)

            steps_completed.append(
                f"3. Chronological Train/Test Split, Evaluation & '{strategy.upper()}' Model Selection"
            )

            if auto_recs:
                recs = await recommendation_service.generate_recommendations(
                    db=db,
                    request=RecommendationGenerateRequest(
                        planning_horizon_days=planning_horizon,
                        save=True,
                    ),
                )
                recs_generated = len(recs)
                steps_completed.append(
                    f"4. Inventory Formula Execution & Restock Update ({recs_generated} recommendations)"
                )

            if failed_products > 0 and forecasts_updated == 0 and products_processed > 0:
                run_status = "failed"
            elif failed_products > 0:
                run_status = "partial"

        except Exception as exc:
            run_status = "failed"
            error_msg = str(exc)
            logger.exception("Schedule %s execution failed: %s", schedule_id, exc)

        duration = round(time.perf_counter() - started, 2)
        avg_mae = round(sum(maes) / len(maes), 3) if maes else 0.0
        avg_rmse = round(sum(rmses) / len(rmses), 3) if rmses else 0.0

        run_doc = {
            "schedule_id": schedule_id,
            "schedule_name": schedule.get("name", "Automated ML Pipeline"),
            "frequency": freq,
            "model_selection_strategy": strategy,
            "trigger_type": trigger_type,
            "status": run_status,
            "products_processed": products_processed,
            "forecasts_updated": forecasts_updated,
            "failed_products": failed_products,
            "recommendations_generated": recs_generated,
            "avg_mae": avg_mae,
            "avg_rmse": avg_rmse,
            "duration_seconds": duration,
            "pipeline_steps_completed": steps_completed,
            "error": error_msg,
            "executed_at": now,
        }
        res = await db.ml_automation_runs.insert_one(run_doc)

        next_run = compute_next_run(now, freq) if schedule.get("is_enabled", True) else None
        await db.ml_schedules.update_one(
            {"_id": ObjectId(schedule_id)},
            {
                "$set": {
                    "last_run_at": now,
                    "next_run_at": next_run,
                    "last_run_status": run_status,
                    "last_run_summary": {
                        "forecasts_updated": forecasts_updated,
                        "recommendations_generated": recs_generated,
                        "avg_mae": avg_mae,
                        "avg_rmse": avg_rmse,
                        "duration_seconds": duration,
                    },
                    "updated_at": now,
                }
            },
        )

        return MLRunLogResponse(id=str(res.inserted_id), **run_doc)

    async def list_runs(self, db: AsyncIOMotorDatabase, limit: int = 25) -> List[MLRunLogResponse]:
        docs = await db.ml_automation_runs.find({}).sort("executed_at", -1).limit(limit).to_list(length=limit)
        return [
            MLRunLogResponse(
                id=str(d["_id"]),
                schedule_id=d.get("schedule_id"),
                schedule_name=d.get("schedule_name", "Automated ML Pipeline"),
                frequency=d.get("frequency", "monthly"),
                model_selection_strategy=d.get("model_selection_strategy", "hybrid"),
                trigger_type=d.get("trigger_type", "scheduled"),
                status=d.get("status", "success"),
                products_processed=int(d.get("products_processed", 0)),
                forecasts_updated=int(d.get("forecasts_updated", 0)),
                failed_products=int(d.get("failed_products", 0)),
                recommendations_generated=int(d.get("recommendations_generated", 0)),
                avg_mae=float(d.get("avg_mae", 0.0)),
                avg_rmse=float(d.get("avg_rmse", 0.0)),
                duration_seconds=float(d.get("duration_seconds", 0.0)),
                pipeline_steps_completed=d.get("pipeline_steps_completed", []),
                error=d.get("error"),
                executed_at=d.get("executed_at") or datetime.now(timezone.utc),
            )
            for d in docs
        ]

    async def get_status(self, db: AsyncIOMotorDatabase) -> AutomationStatusResponse:
        await self.ensure_default_schedules(db)
        schedules = await db.ml_schedules.find({}).to_list(length=100)
        enabled = [s for s in schedules if s.get("is_enabled", True)]
        next_times = [s["next_run_at"] for s in enabled if s.get("next_run_at")]
        next_run = min(next_times) if next_times else None
        total_runs = await db.ml_automation_runs.count_documents({})

        return AutomationStatusResponse(
            worker_running=self._running,
            poll_interval_seconds=self.POLL_INTERVAL_SECONDS,
            active_schedules_count=len(enabled),
            total_schedules_count=len(schedules),
            total_runs_count=total_runs,
            next_scheduled_run_at=next_run,
            supported_frequencies=[
                {"key": k, "label": v["label"], "interval_days": v["days"]}
                for k, v in CADENCE_META.items()
            ],
        )

    async def run_due_schedules(self, db: AsyncIOMotorDatabase) -> int:
        """Checks for enabled schedules whose next_run_at <= now and runs them."""
        now = datetime.now(timezone.utc)
        due = await db.ml_schedules.find({
            "is_enabled": True,
            "next_run_at": {"$lte": now},
        }).to_list(length=20)
        executed = 0
        for sched in due:
            try:
                await self.execute_schedule(db, str(sched["_id"]), trigger_type="scheduled")
                executed += 1
            except Exception as exc:
                logger.error("Due schedule %s failed: %s", sched.get("_id"), exc)
        return executed

    async def _worker_loop(self, db_getter) -> None:
        self._running = True
        logger.info("ML Automation background scheduler started (poll every %ds).", self.POLL_INTERVAL_SECONDS)
        try:
            while self._stop_event and not self._stop_event.is_set():
                try:
                    db = db_getter()
                    if db is not None:
                        await self.ensure_default_schedules(db)
                        await self.run_due_schedules(db)
                except Exception as exc:
                    logger.warning("ML Automation scheduler tick error: %s", exc)

                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=self.POLL_INTERVAL_SECONDS)
                except asyncio.TimeoutError:
                    continue
        finally:
            self._running = False
            logger.info("ML Automation background scheduler stopped.")

    def start_background_worker(self, db_getter) -> None:
        if self._task and not self._task.done():
            return
        self._stop_event = asyncio.Event()
        self._task = asyncio.create_task(self._worker_loop(db_getter))

    async def stop_background_worker(self) -> None:
        if self._stop_event:
            self._stop_event.set()
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=3.0)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                self._task.cancel()
            self._task = None


scheduler_service = MLAutomationSchedulerService()
