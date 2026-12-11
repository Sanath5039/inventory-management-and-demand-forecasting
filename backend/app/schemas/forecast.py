from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ForecastPredictionPoint(BaseModel):
    date: str = Field(..., description="Target date in YYYY-MM-DD")
    predicted_demand: float = Field(..., ge=0.0, description="Projected units demanded")
    lower_bound: Optional[float] = Field(default=None, ge=0.0, description="Estimated lower bound")
    upper_bound: Optional[float] = Field(default=None, ge=0.0, description="Estimated upper bound")


class HistoricalDemandPoint(BaseModel):
    date: str = Field(..., description="Date in YYYY-MM-DD")
    demand: float = Field(..., ge=0.0, description="Actual observed sales demand")


class ModelComparisonItem(BaseModel):
    model_name: str
    model_type: str = "statistical"
    mae: float
    rmse: float
    mape: float
    smape: float
    r2: float = 0.0
    bias: float = 0.0
    is_selected: bool
    predictions: List[float] = Field(default_factory=list)
    weights: Optional[Dict[str, float]] = None


class ForecastGenerateRequest(BaseModel):
    product_id: str = Field(..., description="Target product ID")
    horizon: int = Field(default=7, ge=1, le=90, description="Forecast horizon in days (1 to 90)")
    model_preference: str = Field(
        default="auto",
        description=(
            "Model selection strategy: 'auto' (System evaluates all individual models, Average & Hybrid and picks winner), "
            "'best' (Best individual model), 'average' (Average of all models), 'hybrid' (Error-weighted Stat+ML hybrid), "
            "or specific model ('ridge', 'holt_winters', 'exponential_smoothing', 'moving_average', 'baseline')"
        ),
    )
    force_retrain: bool = Field(default=False, description="Force re-running ML training even if recent cache exists")
    save: bool = Field(default=True, description="Whether to persist forecast document to database")
    # Optional future exogenous scenario parameters (Seasonality, Trend, Promotions, Holidays)
    seasonality_index: Optional[float] = Field(default=None, ge=0.1, le=5.0, description="Future seasonality multiplier (1.0=normal)")
    trend_factor: Optional[float] = Field(default=None, ge=0.1, le=5.0, description="Future trend multiplier (1.0=neutral)")
    is_promotion: Optional[bool] = Field(default=None, description="Whether promotional campaign is active in horizon")
    is_holiday: Optional[bool] = Field(default=None, description="Whether festive/holiday demand applies in horizon")
    discount_pct: Optional[float] = Field(default=None, ge=0.0, le=90.0, description="Planned discount percentage")


class ForecastResponse(BaseModel):
    id: Optional[str] = None
    product_id: str
    product_name: Optional[str] = None
    product_sku: Optional[str] = None
    model_used: str
    selection_strategy: str = "auto"
    auto_decision_reason: Optional[str] = None
    model_weights: Dict[str, float] = Field(default_factory=dict)
    forecast_horizon: int
    forecast_date: datetime
    generated_timestamp: Optional[datetime] = None
    predictions: List[ForecastPredictionPoint] = Field(default_factory=list)
    historical_data: List[HistoricalDemandPoint] = Field(default_factory=list)
    evaluation_metrics: Dict[str, float] = Field(default_factory=dict)
    model_comparison: List[ModelComparisonItem] = Field(default_factory=list)
    split_info: Optional[Dict[str, Any]] = None
    preprocessing_summary: Optional[Dict[str, Any]] = None
    metric_definitions: List[Dict[str, str]] = Field(default_factory=list)
    test_dates: List[str] = Field(default_factory=list)
    test_actuals: List[float] = Field(default_factory=list)
    external_scenario_applied: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None
    is_cached: bool = False
    insufficient_data: bool = False
    message: Optional[str] = None


class BatchForecastRequest(BaseModel):
    horizon: int = Field(default=7, ge=1, le=90, description="Forecast horizon in days")
    model_preference: str = Field(default="auto", description="Selection strategy: 'auto' (recommended), 'best', 'average', or 'hybrid'")
    force_retrain: bool = Field(default=False, description="Whether to re-evaluate models if fresh forecast already exists")
    max_products: int = Field(default=50, ge=1, le=200, description="Maximum number of active products to process")


class BatchForecastItem(BaseModel):
    product_id: str
    product_name: str
    product_sku: Optional[str] = None
    model_used: str
    forecast_horizon: int
    is_cached: bool
    status: str
    error: Optional[str] = None


class BatchForecastResponse(BaseModel):
    total_processed: int
    successful: int
    failed: int
    cached_used: int
    executed_at: datetime
    results: List[BatchForecastItem]

