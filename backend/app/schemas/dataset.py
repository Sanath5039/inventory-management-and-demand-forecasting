from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ExternalFactorInput(BaseModel):
    """Exogenous parameter record (seasonality, trend, holiday, promotion, weather) for a date."""

    date: str = Field(..., description="Calendar date in YYYY-MM-DD")
    product_id: Optional[str] = Field(default=None, description="Optional product ID (null applies store-wide)")
    seasonality_index: float = Field(default=1.0, ge=0.1, le=5.0, description="Seasonal multiplier (1.0=normal, >1=peak)")
    seasonality_label: Optional[str] = Field(default="Normal", max_length=60, description="E.g. Festive, Summer, Monsoon, Normal")
    trend_factor: float = Field(default=1.0, ge=0.1, le=5.0, description="Macro trend multiplier (1.0=neutral)")
    is_holiday: bool = Field(default=False, description="Public/local holiday or festival flag")
    is_promotion: bool = Field(default=False, description="Active promotional campaign flag")
    discount_pct: float = Field(default=0.0, ge=0.0, le=90.0, description="Discount percentage offered")
    weather_index: float = Field(default=1.0, ge=0.1, le=3.0, description="Weather/footfall demand index")
    notes: Optional[str] = Field(default=None, max_length=300)


class ExternalFactorBulkRequest(BaseModel):
    factors: List[ExternalFactorInput] = Field(..., min_length=1, max_length=1000)


class ExternalFactorCsvRequest(BaseModel):
    csv_text: str = Field(..., min_length=5, description="CSV content with header row")


class ExternalFactorResponse(ExternalFactorInput):
    id: str
    product_name: Optional[str] = None
    updated_at: Optional[datetime] = None


class SalesRecordImportItem(BaseModel):
    """Single historical or live sales record for frequent dataset updates."""

    sale_date: str = Field(..., description="ISO date or datetime (YYYY-MM-DD or ISO8601)")
    product_id: Optional[str] = Field(default=None, description="Product ID (optional if product_sku supplied)")
    product_sku: Optional[str] = Field(default=None, description="Product SKU (used if product_id omitted)")
    quantity: int = Field(..., ge=1, description="Units sold")
    unit_price: Optional[float] = Field(default=None, ge=0.0, description="Optional unit selling price")
    notes: Optional[str] = Field(default=None, max_length=300)


class BulkSalesImportRequest(BaseModel):
    records: List[SalesRecordImportItem] = Field(..., min_length=1, max_length=5000)
    adjust_stock: bool = Field(
        default=False,
        description="If true, deducts current_stock; leave false when importing historical ledger data",
    )
    source: str = Field(default="dataset_upload", max_length=60)


class SalesCsvImportRequest(BaseModel):
    csv_text: str = Field(..., min_length=5, description="CSV text with columns: sale_date,product_sku(or product_id),quantity[,unit_price,notes]")
    adjust_stock: bool = Field(default=False)
    source: str = Field(default="csv_upload", max_length=60)


class DatasetImportResult(BaseModel):
    inserted_records: int
    skipped_records: int
    products_updated: int
    errors: List[str] = Field(default_factory=list)
    updated_at: datetime
    message: str


class DatasetStatusResponse(BaseModel):
    total_sales_orders: int
    latest_sale_date: Optional[str] = None
    earliest_sale_date: Optional[str] = None
    last_dataset_update_at: Optional[datetime] = None
    external_factors_count: int
    active_products_count: int
    products_with_forecast: int
    stale_forecasts_count: int
    recent_updates: List[Dict[str, Any]] = Field(default_factory=list)
