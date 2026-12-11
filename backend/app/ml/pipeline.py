from datetime import datetime
from typing import Any, Dict, List, Literal, Optional, Tuple
import pandas as pd
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.ml.extractor import sales_extractor
from app.ml.cleaner import data_cleaner
from app.ml.aggregator import demand_aggregator
from app.ml.imputer import missing_date_imputer
from app.ml.features import feature_engineer
from app.ml.schemas import DatasetValidationSummary, FeatureEngineeredRecord, PreprocessingReport


class DemandForecastingPipeline:
    """Reproducible end-to-end time-series preprocessing and feature engineering pipeline."""

    @staticmethod
    async def _fetch_external_factors(
        db: AsyncIOMotorDatabase,
        product_id: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        """Fetches global and product-specific external parameters (seasonality, trends, holidays, promos)."""
        if db is None:
            return []
        try:
            query: Dict[str, Any] = {}
            if product_id:
                query["$or"] = [{"product_id": str(product_id)}, {"product_id": None}, {"product_id": ""}]
            if start_date or end_date:
                date_filter: Dict[str, Any] = {}
                if start_date:
                    date_filter["$gte"] = start_date.strftime("%Y-%m-%d")
                if end_date:
                    date_filter["$lte"] = end_date.strftime("%Y-%m-%d")
                query["date"] = date_filter
            cursor = db.external_factors.find(query, {"_id": 0})
            return await cursor.to_list(length=5000)
        except Exception:
            return []

    @classmethod
    async def run(
        cls,
        db: AsyncIOMotorDatabase,
        product_id: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        freq: Literal["D", "W"] = "D",
        cap_outliers: bool = True,
        imputation_method: Literal["zero", "ffill", "interpolate"] = "zero",
    ) -> Tuple[pd.DataFrame, DatasetValidationSummary]:
        """Executes extraction, sanitization, aggregation, imputation, exogenous merging, and feature engineering."""
        # 1. Extraction from MongoDB
        raw_records = await sales_extractor.extract_sales_records(
            db=db,
            product_id=product_id,
            start_date=start_date,
            end_date=end_date,
        )

        # 2. Cleaning, type coercion, and IQR outlier winsorization
        clean_df, clean_report = data_cleaner.clean_with_report(
            raw_records,
            cap_outliers=cap_outliers,
        )

        # 3. Period aggregation (daily / weekly demand per product)
        agg_df = demand_aggregator.aggregate_by_period(
            df=clean_df,
            freq=freq,
            by_product=True,
        )

        # 4. Continuous calendar reindexing and missing-date imputation
        imputed_df, missing_filled_count = missing_date_imputer.reindex_and_impute(
            df=agg_df,
            freq=freq,
            start_date=start_date,
            end_date=end_date,
            by_product=True,
            fill_method=imputation_method,
        )

        # 5. Fetch External Parameters (Seasonality, Trends, Holidays, Promotions)
        external_factors = await cls._fetch_external_factors(
            db=db,
            product_id=product_id,
            start_date=start_date,
            end_date=end_date,
        )

        # 6. Non-leaking Feature Engineering (Calendar + Cyclical + Trend/Seasonality + Lags + Rolling + External)
        features_df = feature_engineer.generate_features(
            df=imputed_df,
            by_product=True,
            external_factors=external_factors,
        )

        # 7. Data Validation and Preprocessing Audit
        feature_cols = [
            c for c in features_df.columns
            if c not in {"date", "product_id", "product_sku", "product_name", "demand", "revenue", "order_count"}
        ]
        prep_report = PreprocessingReport(
            raw_records=clean_report["raw_records"],
            dropped_null_or_invalid=clean_report["dropped_null_or_invalid"],
            outliers_capped=clean_report["outliers_capped"],
            outlier_method=clean_report["outlier_method"],
            aggregation_frequency=freq,
            imputation_method=imputation_method,
            missing_dates_imputed=missing_filled_count,
            external_factors_applied=len(external_factors),
            features_generated=feature_cols,
            methods_summary=[
                "1. Schema Validation & Type Coercion (ISO date UTC normalization, numeric casting)",
                "2. Invalid Record Filtering (drops null timestamps/IDs and non-positive quantities)",
                f"3. Outlier Winsorization ({clean_report['outlier_method']} capping extreme demand spikes)",
                f"4. Temporal Aggregation (grouped to regular '{freq}' frequency per SKU)",
                f"5. Calendar Reindexing & Missing-Date Imputation (method='{imputation_method}', {missing_filled_count} dates filled)",
                "6. Non-Leaking Feature Engineering (lags t-1/t-7/t-14, shifted rolling stats, cyclical sin/cos seasonality, past trend slope & weekday seasonal index)",
                "7. Exogenous Parameter Alignment (merges seasonality index, trend factor, holidays, promotions & discounts)",
            ],
        )
        validation = cls.validate_dataset(features_df, missing_filled_count, preprocessing=prep_report)

        return features_df, validation

    @classmethod
    def validate_dataset(
        cls,
        df: pd.DataFrame,
        missing_imputed_count: int = 0,
        preprocessing: Optional[PreprocessingReport] = None,
    ) -> DatasetValidationSummary:
        """Audits data quality, absence of nulls in target, and lack of temporal data leakage."""
        if df.empty:
            return DatasetValidationSummary(
                total_records=0,
                product_count=0,
                date_range_start="",
                date_range_end="",
                days_span=0,
                missing_dates_imputed=missing_imputed_count,
                leakage_check_passed=True,
                has_nulls_in_target=False,
                target_summary={"mean": 0.0, "min": 0.0, "max": 0.0, "std": 0.0},
                preprocessing=preprocessing,
            )

        has_nulls_in_target = bool(df["demand"].isna().any())
        leakage_passed = feature_engineer.verify_no_data_leakage(df)

        min_date_str = pd.to_datetime(df["date"]).min().strftime("%Y-%m-%d")
        max_date_str = pd.to_datetime(df["date"]).max().strftime("%Y-%m-%d")
        days_span = (pd.to_datetime(max_date_str) - pd.to_datetime(min_date_str)).days + 1
        products_covered = df["product_id"].unique().tolist() if "product_id" in df.columns else []

        demand_series = df["demand"].astype(float)
        summary_stats = {
            "mean": round(float(demand_series.mean()), 3),
            "std": round(float(demand_series.std()), 3) if len(demand_series) > 1 else 0.0,
            "min": round(float(demand_series.min()), 3),
            "max": round(float(demand_series.max()), 3),
            "zero_demand_days": int((demand_series == 0).sum()),
        }

        return DatasetValidationSummary(
            total_records=len(df),
            product_count=len(products_covered),
            date_range_start=min_date_str,
            date_range_end=max_date_str,
            days_span=days_span,
            missing_dates_imputed=missing_imputed_count,
            leakage_check_passed=leakage_passed,
            has_nulls_in_target=has_nulls_in_target,
            target_summary=summary_stats,
            preprocessing=preprocessing,
        )


demand_pipeline = DemandForecastingPipeline()
