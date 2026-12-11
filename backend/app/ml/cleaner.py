from typing import Any, Dict, List, Tuple, Union
import numpy as np
import pandas as pd


class TimeSeriesDataCleaner:
    """Validates, sanitizes, and cleans raw historical transaction data."""

    REQUIRED_COLUMNS = ["sale_date", "product_id", "quantity"]

    @classmethod
    def clean_with_report(
        cls,
        data: Union[List[Dict[str, Any]], pd.DataFrame],
        cap_outliers: bool = True,
        iqr_multiplier: float = 3.0,
    ) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        """Converts raw records into a sanitized DataFrame and returns a preprocessing audit report."""
        report: Dict[str, Any] = {
            "raw_records": len(data) if isinstance(data, list) else int(len(data)),
            "dropped_null_or_invalid": 0,
            "outliers_capped": 0,
            "outlier_method": f"IQR ({iqr_multiplier}x)" if cap_outliers else "None",
            "cleaned_records": 0,
        }

        if isinstance(data, list):
            if not data:
                empty_df = pd.DataFrame(columns=[
                    "sale_date", "product_id", "product_sku", "product_name",
                    "quantity", "unit_price", "total_price"
                ])
                return empty_df, report
            df = pd.DataFrame(data)
        else:
            df = data.copy()

        for col in cls.REQUIRED_COLUMNS:
            if col not in df.columns:
                raise ValueError(f"Missing required time-series column: '{col}'")

        initial_len = len(df)

        # 1. Parse dates and strip timezone for consistent calendar alignment
        df["sale_date"] = pd.to_datetime(df["sale_date"], errors="coerce")
        if df["sale_date"].dt.tz is not None:
            df["sale_date"] = df["sale_date"].dt.tz_convert(None)

        # 2. Drop rows with null dates, null product IDs, or null quantities
        df = df.dropna(subset=["sale_date", "product_id", "quantity"]).copy()

        # 3. Filter valid commercial records (positive quantity and non-negative amounts)
        df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce")
        df = df[df["quantity"] > 0]

        if "total_price" in df.columns:
            df["total_price"] = pd.to_numeric(df["total_price"], errors="coerce").fillna(0.0)
            df = df[df["total_price"] >= 0]
        else:
            df["total_price"] = 0.0

        if "unit_price" in df.columns:
            df["unit_price"] = pd.to_numeric(df["unit_price"], errors="coerce").fillna(0.0)
        else:
            df["unit_price"] = 0.0

        report["dropped_null_or_invalid"] = max(0, initial_len - len(df))

        # 4. IQR-based winsorization for extreme demand spikes (only when enough records exist)
        if cap_outliers and len(df) >= 12:
            q1 = float(df["quantity"].quantile(0.25))
            q3 = float(df["quantity"].quantile(0.75))
            iqr = q3 - q1
            if iqr > 0:
                upper_fence = q3 + iqr_multiplier * iqr
                outlier_mask = df["quantity"] > upper_fence
                outliers_count = int(outlier_mask.sum())
                if outliers_count > 0:
                    df.loc[outlier_mask, "quantity"] = round(upper_fence, 2)
                    report["outliers_capped"] = outliers_count

        # 5. Standardize types
        df["product_id"] = df["product_id"].astype(str)
        if "product_sku" in df.columns:
            df["product_sku"] = df["product_sku"].fillna("UNKNOWN").astype(str)
        if "product_name" in df.columns:
            df["product_name"] = df["product_name"].fillna("Unknown Product").astype(str)

        # 6. Extract normalized date column (without time)
        df["date"] = df["sale_date"].dt.normalize()
        cleaned = df.sort_values(by=["product_id", "date"]).reset_index(drop=True)
        report["cleaned_records"] = len(cleaned)
        return cleaned, report

    @classmethod
    def clean(cls, data: Union[List[Dict[str, Any]], pd.DataFrame]) -> pd.DataFrame:
        """Converts raw transaction dictionaries or DataFrame into a sanitized time-series DataFrame."""
        cleaned, _ = cls.clean_with_report(data=data, cap_outliers=False)
        return cleaned


data_cleaner = TimeSeriesDataCleaner()
