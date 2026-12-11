from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

AutomationFrequency = Literal["monthly", "quarterly", "half_yearly", "yearly", "weekly", "daily"]
ModelSelectionStrategy = Literal["auto", "best", "average", "hybrid"]


class MLScheduleCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    frequency: AutomationFrequency = Field(default="monthly")
    model_selection_strategy: ModelSelectionStrategy = Field(default="auto")
    forecast_horizon_days: int = Field(default=30, ge=7, le=90)
    planning_horizon_days: int = Field(default=14, ge=7, le=90)
    auto_update_recommendations: bool = Field(default=True)
    force_retrain: bool = Field(default=True)
    is_enabled: bool = Field(default=True)


class MLScheduleUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    frequency: Optional[AutomationFrequency] = None
    model_selection_strategy: Optional[ModelSelectionStrategy] = None
    forecast_horizon_days: Optional[int] = Field(default=None, ge=7, le=90)
    planning_horizon_days: Optional[int] = Field(default=None, ge=7, le=90)
    auto_update_recommendations: Optional[bool] = None
    force_retrain: Optional[bool] = None
    is_enabled: Optional[bool] = None


class MLScheduleResponse(BaseModel):
    id: str
    name: str
    frequency: AutomationFrequency
    frequency_label: str
    interval_days: int
    model_selection_strategy: ModelSelectionStrategy
    forecast_horizon_days: int
    planning_horizon_days: int
    auto_update_recommendations: bool
    force_retrain: bool
    is_enabled: bool
    last_run_at: Optional[datetime] = None
    next_run_at: Optional[datetime] = None
    last_run_status: Optional[str] = None
    last_run_summary: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class MLRunLogResponse(BaseModel):
    id: str
    schedule_id: Optional[str] = None
    schedule_name: str
    frequency: str
    model_selection_strategy: str
    trigger_type: str
    status: str
    products_processed: int = 0
    forecasts_updated: int = 0
    failed_products: int = 0
    recommendations_generated: int = 0
    avg_mae: float = 0.0
    avg_rmse: float = 0.0
    duration_seconds: float = 0.0
    pipeline_steps_completed: List[str] = Field(default_factory=list)
    error: Optional[str] = None
    executed_at: datetime


class AutomationStatusResponse(BaseModel):
    worker_running: bool
    poll_interval_seconds: int
    active_schedules_count: int
    total_schedules_count: int
    total_runs_count: int
    next_scheduled_run_at: Optional[datetime] = None
    supported_frequencies: List[Dict[str, Any]] = Field(default_factory=list)
