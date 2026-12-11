from datetime import datetime, timedelta, timezone
import numpy as np
import pandas as pd

from app.ml.cleaner import data_cleaner
from app.ml.imputer import missing_date_imputer
from app.ml.features import feature_engineer
from app.ml.metrics import evaluate_forecast, calculate_r2
from app.ml.split import time_series_train_test_split, describe_split
from app.ml.models.holt_winters import HoltWintersTrendSeasonalForecaster
from app.ml.models.ridge_regression import RidgeDemandForecaster
from app.ml.evaluator import model_evaluator
from app.services.dataset_service import dataset_service
from app.services.scheduler_service import compute_next_run


def test_cleaner_with_iqr_outlier_capping():
    raw = [
        {"sale_date": "2026-01-01", "product_id": "p1", "quantity": 10, "total_price": 100},
        {"sale_date": "2026-01-02", "product_id": "p1", "quantity": 11, "total_price": 110},
        {"sale_date": "2026-01-03", "product_id": "p1", "quantity": 12, "total_price": 120},
        {"sale_date": "2026-01-04", "product_id": "p1", "quantity": 10, "total_price": 100},
        {"sale_date": "2026-01-05", "product_id": "p1", "quantity": 11, "total_price": 110},
        {"sale_date": "2026-01-06", "product_id": "p1", "quantity": 12, "total_price": 120},
        {"sale_date": "2026-01-07", "product_id": "p1", "quantity": 10, "total_price": 100},
        {"sale_date": "2026-01-08", "product_id": "p1", "quantity": 11, "total_price": 110},
        {"sale_date": "2026-01-09", "product_id": "p1", "quantity": 12, "total_price": 120},
        {"sale_date": "2026-01-10", "product_id": "p1", "quantity": 10, "total_price": 100},
        {"sale_date": "2026-01-11", "product_id": "p1", "quantity": 11, "total_price": 110},
        {"sale_date": "2026-01-12", "product_id": "p1", "quantity": 500, "total_price": 5000},
        {"sale_date": "2026-01-13", "product_id": "p1", "quantity": -5, "total_price": -50},
    ]
    df, report = data_cleaner.clean_with_report(raw, cap_outliers=True, iqr_multiplier=3.0)
    assert report["raw_records"] == 13
    assert report["dropped_null_or_invalid"] == 1
    assert report["outliers_capped"] == 1
    assert df["quantity"].max() < 500


def test_exogenous_seasonality_and_trend_features_without_leakage():
    dates = pd.date_range("2026-02-01", periods=20, freq="D")
    df = pd.DataFrame({
        "date": dates,
        "product_id": "p1",
        "demand": [10.0 + i * 0.5 + (i % 7) for i in range(20)],
    })
    factors = [
        {
            "date": "2026-02-10",
            "product_id": "p1",
            "seasonality_index": 1.4,
            "trend_factor": 1.15,
            "is_holiday": True,
            "is_promotion": True,
            "discount_pct": 15.0,
        },
        {
            "date": "2026-02-11",
            "product_id": None,
            "seasonality_index": 1.2,
            "trend_factor": 1.05,
        },
    ]
    feats = feature_engineer.generate_features(df, by_product=True, external_factors=factors)
    assert feature_engineer.verify_no_data_leakage(feats) is True
    for col in [
        "dow_sin", "dow_cos", "month_sin", "month_cos",
        "trend_time_index", "trend_slope_7d", "seasonal_dow_index",
        "seasonality_index", "trend_factor", "is_holiday", "is_promotion", "discount_pct",
    ]:
        assert col in feats.columns

    row_feb10 = feats[feats["date"] == "2026-02-10"].iloc[0]
    assert row_feb10["seasonality_index"] == 1.4
    assert row_feb10["is_holiday"] == 1
    assert row_feb10["discount_pct"] == 15.0

    row_feb11 = feats[feats["date"] == "2026-02-11"].iloc[0]
    assert row_feb11["seasonality_index"] == 1.2


def test_evaluation_metrics_include_r2_and_split_info():
    y_true = np.array([10.0, 20.0, 30.0, 40.0])
    y_pred = np.array([10.0, 20.0, 30.0, 40.0])
    m = evaluate_forecast(y_true, y_pred)
    assert m["mae"] == 0.0
    assert m["r2"] == 1.0
    assert calculate_r2(y_true, np.array([25.0, 25.0, 25.0, 25.0])) == 0.0

    dates = pd.date_range("2026-01-01", periods=25, freq="D")
    df = pd.DataFrame({"date": dates, "demand": range(25)})
    tr, te = time_series_train_test_split(df, horizon=5)
    info = describe_split(tr, te)
    assert info["train_size"] == 20
    assert info["test_size"] == 5
    assert info["temporal_leakage_free"] is True


def test_holt_winters_and_three_selection_strategies():
    dates = pd.date_range("2026-01-01", periods=35, freq="D")
    base_df = pd.DataFrame({
        "date": dates,
        "product_id": "p1",
        "demand": [float(15 + i * 0.4 + (3 if i % 7 in (5, 6) else 0)) for i in range(35)],
    })
    feats = feature_engineer.generate_features(base_df, by_product=True)

    # Default call remains backward compatible (4 models)
    compat = model_evaluator.evaluate_and_compare(feats, horizon=7)
    assert len(compat["comparison_table"]) == 4

    # Test Auto (Smart System Decides), Best, Average, and Hybrid selection strategies
    for strat in ("auto", "best", "average", "hybrid"):
        res = model_evaluator.evaluate_and_compare(
            feats,
            horizon=7,
            selection_strategy=strat,
            include_ensembles=True,
            include_holt_winters=True,
        )
        assert res["selection_strategy"] == strat
        assert len(res["comparison_table"]) == 8  # 6 base models (incl. GBRT) + Average + Hybrid
        assert res.get("auto_decision_reason")
        selected = [c for c in res["comparison_table"] if c["is_selected"]]
        assert len(selected) == 1

        if strat == "auto":
            min_mae = min(c["mae"] for c in res["comparison_table"] if c["success"])
            assert selected[0]["mae"] == min_mae
        elif strat == "average":
            assert "Average of All Models" in res["champion_model_name"]
            assert len(res["model_weights"]) == 6
        elif strat == "hybrid":
            assert "Hybrid Model" in res["champion_model_name"]
            assert abs(sum(res["model_weights"].values()) - 1.0) < 0.02

        preds = res["champion_model"].predict(horizon=7)
        assert len(preds) == 7
        assert np.all(preds >= 0)


def test_csv_parsers_and_periodic_schedule_cadences():
    sales_csv = "sale_date,product_sku,quantity,notes\n2026-05-01,SKU-1,10,Daily sync\n2026-05-02,SKU-1,14,Daily sync"
    parsed_sales = dataset_service.parse_sales_csv(sales_csv)
    assert len(parsed_sales) == 2
    assert parsed_sales[0].product_sku == "SKU-1"
    assert parsed_sales[1].quantity == 14

    factors_csv = "date,seasonality_index,trend_factor,is_holiday,is_promotion\n2026-05-10,1.35,1.10,true,false"
    parsed_factors = dataset_service.parse_factors_csv(factors_csv)
    assert len(parsed_factors) == 1
    assert parsed_factors[0].seasonality_index == 1.35
    assert parsed_factors[0].is_holiday is True
    assert parsed_factors[0].is_promotion is False

    base = datetime(2026, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
    assert compute_next_run(base, "monthly") == datetime(2026, 2, 15, 0, 0, 0, tzinfo=timezone.utc)
    assert compute_next_run(base, "quarterly") == datetime(2026, 4, 15, 0, 0, 0, tzinfo=timezone.utc)
    assert compute_next_run(base, "half_yearly") == datetime(2026, 7, 15, 0, 0, 0, tzinfo=timezone.utc)
    assert compute_next_run(base, "yearly") == datetime(2027, 1, 15, 0, 0, 0, tzinfo=timezone.utc)
