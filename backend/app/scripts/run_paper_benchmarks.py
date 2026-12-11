"""Reproducible multi-seed benchmark, ablation, and inventory simulation script for ForecastFlow.

Evaluates:
1. Live store products from MongoDB (if connected and populated).
2. Controlled 180-day 4-regime retail benchmark across 5 random seeds (20 series total, Mean +/- Std)
   comparing Naive, Moving Average, Exponential Smoothing, Holt-Winters, Ridge Regression,
   Gradient Boosted Trees (GBRT), Average of All Models, Hybrid Stat+ML, and Smart Auto.
3. Exogenous ablation study (with vs. without seasonality/trend/promo factors) across 5 seeds.
4. 60-day rolling inventory replenishment simulation (Static ROP vs. ForecastFlow ML) across 5 seeds.
5. Optional external public CSV benchmark via `--csv-path <file.csv>` (columns: date, sku/product_id, quantity/demand).
"""
import argparse
import asyncio
import json
import math
from typing import Optional
import numpy as np
import pandas as pd

from app.database import mongo_manager
from app.ml.pipeline import demand_pipeline
from app.ml.features import feature_engineer
from app.ml.evaluator import model_evaluator


def generate_controlled_benchmark_series(seed: int = 42, days: int = 180):
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2026-01-01", periods=days, freq="D")

    regimes = {}
    ext_factors = []

    for i, d in enumerate(dates):
        d_str = d.strftime("%Y-%m-%d")
        dow = d.dayofweek
        is_weekend = 1 if dow in (5, 6) else 0
        seasonality_idx = 1.25 if (d.day in (1, 2, 15, 16) or is_weekend) else 1.0
        trend_fac = round(1.0 + 0.002 * i, 3)
        is_promo = 1 if (i % 21 in (10, 11, 12)) else 0
        is_holiday = 1 if (i % 30 == 25) else 0
        ext_factors.append({
            "date": d_str,
            "product_id": None,
            "seasonality_index": seasonality_idx,
            "trend_factor": trend_fac,
            "is_promotion": bool(is_promo),
            "is_holiday": bool(is_holiday),
            "discount_pct": 15.0 if is_promo else 0.0,
        })

    # Regime 1: Fast-Moving Seasonal Staple
    r1 = []
    for i, d in enumerate(dates):
        ef = ext_factors[i]
        weekly = 4.0 if d.dayofweek in (5, 6) else (-1.5 if d.dayofweek == 2 else 0.0)
        promo = 5.0 if ef["is_promotion"] else 0.0
        val = max(1.0, 20.0 * ef["seasonality_index"] + weekly + promo + rng.normal(0, 1.8))
        r1.append(round(float(val), 1))
    regimes["Fast-Seasonal SKU"] = r1

    # Regime 2: Upward-Trending Beverage
    r2 = []
    for i, d in enumerate(dates):
        val = max(1.0, (10.0 + 0.12 * i) * (1.15 if d.dayofweek >= 4 else 0.95) + rng.normal(0, 1.5))
        r2.append(round(float(val), 1))
    regimes["Growing-Trend SKU"] = r2

    # Regime 3: Promotion & Holiday Sensitive Snack
    r3 = []
    for i, d in enumerate(dates):
        ef = ext_factors[i]
        boost = 12.0 if ef["is_promotion"] else (8.0 if ef["is_holiday"] else 0.0)
        val = max(0.0, 12.0 * ef["seasonality_index"] + boost + rng.normal(0, 2.0))
        r3.append(round(float(val), 1))
    regimes["Promo-Driven SKU"] = r3

    # Regime 4: Intermittent Slow-Moving Item
    r4 = []
    for i, d in enumerate(dates):
        ef = ext_factors[i]
        spike = rng.integers(2, 6) if (rng.random() < (0.45 if ef["is_holiday"] or d.dayofweek >= 5 else 0.25)) else 0
        r4.append(float(spike))
    regimes["Intermittent-Slow SKU"] = r4

    return dates, regimes, ext_factors


def simulate_inventory_policies(feats_df: pd.DataFrame, start_idx: int = 120, lead_time: int = 3, review_cycle: int = 7):
    """Compares Static ROP policy vs. ForecastFlow ML-driven formula over a 60-day rolling simulation."""
    demands = feats_df["demand"].values.astype(float)
    n = len(demands)
    init_mean = float(np.mean(demands[:start_idx]))
    static_ss = max(2, math.ceil(init_mean * 1.5))
    static_rop = math.ceil(init_mean * lead_time + static_ss)
    static_target = math.ceil(init_mean * (lead_time + review_cycle) + static_ss)

    def _run_policy(mode: str):
        on_hand = float(max(20, math.ceil(init_mean * (lead_time + 2))))
        pending_deliveries = {}
        stockout_days = 0
        unmet_units = 0.0
        total_demand = 0.0
        on_hand_history = []
        orders_placed = 0

        cached_daily_forecast = None
        cached_rmse = 1.5

        for t in range(start_idx, n):
            if t in pending_deliveries:
                on_hand += pending_deliveries.pop(t)

            incoming_po = sum(pending_deliveries.values())

            if mode == "static":
                if (t - start_idx) % review_cycle == 0 or (on_hand + incoming_po) <= static_rop:
                    if (on_hand + incoming_po) <= static_rop:
                        qty = max(0, math.ceil(static_target - (on_hand + incoming_po)))
                        if qty > 0:
                            pending_deliveries[t + lead_time] = pending_deliveries.get(t + lead_time, 0) + qty
                            orders_placed += 1
            else:
                if (t - start_idx) % review_cycle == 0 or cached_daily_forecast is None:
                    hist_df = feats_df.iloc[:t].copy()
                    ev = model_evaluator.evaluate_and_compare(
                        hist_df,
                        horizon=lead_time + review_cycle,
                        selection_strategy="auto",
                        include_ensembles=True,
                        include_holt_winters=True,
                    )
                    future_slice = feats_df.iloc[t : min(n, t + lead_time + review_cycle)].copy()
                    preds = ev["champion_model"].predict(
                        horizon=lead_time + review_cycle,
                        X_future=future_slice if len(future_slice) > 0 else None,
                    )
                    cached_daily_forecast = float(np.sum(preds))
                    cached_rmse = max(0.5, float(ev["best_metrics"].get("rmse", 1.5) or 1.5))

                dyn_ss = max(2, math.ceil(1.65 * cached_rmse * math.sqrt(lead_time)))
                gross_req = cached_daily_forecast + dyn_ss
                if (t - start_idx) % review_cycle == 0 or (on_hand + incoming_po) < dyn_ss:
                    qty = max(0, math.ceil(gross_req - (on_hand + incoming_po)))
                    if qty > 0:
                        pending_deliveries[t + lead_time] = pending_deliveries.get(t + lead_time, 0) + qty
                        orders_placed += 1

            d_t = float(demands[t])
            total_demand += d_t
            if on_hand >= d_t:
                on_hand -= d_t
            else:
                unmet_units += (d_t - on_hand)
                on_hand = 0.0
                stockout_days += 1

            on_hand_history.append(on_hand)

        fill_rate = ((total_demand - unmet_units) / max(1.0, total_demand)) * 100.0
        return {
            "stockout_days": stockout_days,
            "unmet_demand_units": round(unmet_units, 1),
            "fill_rate_pct": round(fill_rate, 2),
            "avg_on_hand_units": round(float(np.mean(on_hand_history)), 1),
            "orders_placed": orders_placed,
        }

    return {"static_rop": _run_policy("static"), "forecastflow_ml": _run_policy("ml")}


def evaluate_external_csv(csv_path: str, horizon: int = 14, max_skus: int = 10):
    """Evaluates any public retail CSV (columns: date/sale_date, product_id/sku/item, demand/quantity/sales)."""
    raw_df = pd.read_csv(csv_path)
    cols = {c.lower().strip(): c for c in raw_df.columns}
    date_col = cols.get("date") or cols.get("sale_date")
    sku_col = cols.get("product_id") or cols.get("sku") or cols.get("product_sku") or cols.get("item")
    qty_col = cols.get("demand") or cols.get("quantity") or cols.get("sales")
    if not (date_col and qty_col):
        raise ValueError("CSV must contain date/sale_date and demand/quantity/sales columns.")

    work = pd.DataFrame({
        "date": pd.to_datetime(raw_df[date_col]).dt.normalize(),
        "product_id": raw_df[sku_col].astype(str) if sku_col else "ALL",
        "demand": pd.to_numeric(raw_df[qty_col], errors="coerce").fillna(0.0).clip(lower=0.0),
    })
    work = work.groupby(["product_id", "date"], as_index=False)["demand"].sum()

    sku_results = []
    for pid, grp in list(work.groupby("product_id"))[:max_skus]:
        if len(grp) < 12:
            continue
        feats = feature_engineer.generate_features(grp.sort_values("date"), by_product=True)
        ev = model_evaluator.evaluate_and_compare(
            feats, horizon=horizon, selection_strategy="auto", include_ensembles=True, include_holt_winters=True
        )
        sku_results.append({
            "sku": pid,
            "observations": len(feats),
            "auto_winner": ev["champion_model_name"],
            "auto_mae": ev["best_metrics"]["mae"],
            "auto_rmse": ev["best_metrics"]["rmse"],
            "auto_r2": ev["best_metrics"]["r2"],
        })
    return sku_results


async def run_benchmarks(csv_path: Optional[str] = None):
    seeds = [42, 101, 202, 303, 404]
    results = {
        "live_store": [],
        "seeds": seeds,
        "multi_seed_summary": [],
        "per_regime_multi_seed": {},
        "ablation_multi_seed": [],
        "inventory_simulation_multi_seed": [],
        "external_csv": [],
    }

    # 1. Live Store Evaluation
    connected = await mongo_manager.connect()
    if connected and mongo_manager.db is not None:
        db = mongo_manager.db
        products = await db.products.find({"is_active": True}).limit(10).to_list(length=10)
        for p in products:
            pid = str(p["_id"])
            df, val = await demand_pipeline.run(db=db, product_id=pid, freq="D")
            if len(df) >= 10:
                ev = model_evaluator.evaluate_and_compare(
                    df,
                    horizon=7,
                    selection_strategy="auto",
                    include_ensembles=True,
                    include_holt_winters=True,
                )
                results["live_store"].append({
                    "sku": p.get("sku"),
                    "name": p.get("name"),
                    "records": len(df),
                    "imputed": val.missing_dates_imputed,
                    "auto_winner": ev["champion_model_name"],
                    "auto_mae": ev["best_metrics"]["mae"],
                    "auto_rmse": ev["best_metrics"]["rmse"],
                    "auto_r2": ev["best_metrics"]["r2"],
                })
        await mongo_manager.disconnect()

    # 2. Multi-Seed 180-Day 4-Regime Benchmark (5 seeds x 4 regimes = 20 runs)
    horizon = 14
    all_model_runs = {}
    regime_runs = {}
    ablation_runs = {}
    inv_runs = {}

    for seed in seeds:
        dates, regimes, ext_factors = generate_controlled_benchmark_series(seed=seed, days=180)
        for regime_name, demands in regimes.items():
            base_df = pd.DataFrame({"date": dates, "product_id": regime_name, "demand": demands})
            feats_ext = feature_engineer.generate_features(base_df, by_product=True, external_factors=ext_factors)
            feats_no_ext = feature_engineer.generate_features(base_df, by_product=True, external_factors=None)

            ev_auto = model_evaluator.evaluate_and_compare(
                feats_ext, horizon=horizon, selection_strategy="auto", include_ensembles=True, include_holt_winters=True
            )
            ev_no_ext = model_evaluator.evaluate_and_compare(
                feats_no_ext, horizon=horizon, selection_strategy="auto", include_ensembles=True, include_holt_winters=True
            )

            # Collect per-model metrics
            for c in ev_auto["comparison_table"]:
                all_model_runs.setdefault(c["model_name"], []).append(c)
            all_model_runs.setdefault("Smart Auto (Per-SKU Winner)", []).append({
                "mae": ev_auto["best_metrics"]["mae"],
                "rmse": ev_auto["best_metrics"]["rmse"],
                "mape": ev_auto["best_metrics"]["mape"],
                "smape": ev_auto["best_metrics"]["smape"],
                "r2": ev_auto["best_metrics"]["r2"],
            })

            base_entry = next(c for c in ev_auto["comparison_table"] if "Baseline" in c["model_name"])
            regime_runs.setdefault(regime_name, []).append({
                "winner": ev_auto["champion_model_name"],
                "mae": ev_auto["best_metrics"]["mae"],
                "rmse": ev_auto["best_metrics"]["rmse"],
                "r2": ev_auto["best_metrics"]["r2"],
                "baseline_mae": base_entry["mae"],
            })

            ablation_runs.setdefault(regime_name, []).append({
                "auto_no_ext_mae": ev_no_ext["best_metrics"]["mae"],
                "auto_with_ext_mae": ev_auto["best_metrics"]["mae"],
            })

            inv_sim = simulate_inventory_policies(feats_ext, start_idx=120, lead_time=3, review_cycle=7)
            inv_runs.setdefault(regime_name, []).append(inv_sim)

    # Aggregate 5-seed Mean +/- Std per model
    for m_name, rows in all_model_runs.items():
        results["multi_seed_summary"].append({
            "model": m_name,
            "mae_mean": round(float(np.mean([r["mae"] for r in rows])), 3),
            "mae_std": round(float(np.std([r["mae"] for r in rows])), 3),
            "rmse_mean": round(float(np.mean([r["rmse"] for r in rows])), 3),
            "rmse_std": round(float(np.std([r["rmse"] for r in rows])), 3),
            "mape_mean": round(float(np.mean([r["mape"] for r in rows])), 2),
            "smape_mean": round(float(np.mean([r["smape"] for r in rows])), 2),
            "r2_mean": round(float(np.mean([r["r2"] for r in rows])), 3),
        })
    results["multi_seed_summary"].sort(key=lambda x: x["mae_mean"])

    # Per-regime 5-seed summary
    for regime_name, rows in regime_runs.items():
        winners = {}
        for r in rows:
            winners[r["winner"]] = winners.get(r["winner"], 0) + 1
        results["per_regime_multi_seed"][regime_name] = {
            "winner_counts": winners,
            "auto_mae_mean": round(float(np.mean([r["mae"] for r in rows])), 3),
            "auto_mae_std": round(float(np.std([r["mae"] for r in rows])), 3),
            "auto_rmse_mean": round(float(np.mean([r["rmse"] for r in rows])), 3),
            "auto_r2_mean": round(float(np.mean([r["r2"] for r in rows])), 3),
            "baseline_mae_mean": round(float(np.mean([r["baseline_mae"] for r in rows])), 3),
        }

    # Ablation 5-seed summary
    for regime_name, rows in ablation_runs.items():
        no_m = float(np.mean([r["auto_no_ext_mae"] for r in rows]))
        wi_m = float(np.mean([r["auto_with_ext_mae"] for r in rows]))
        pct = ((wi_m - no_m) / max(1e-6, no_m)) * 100.0
        results["ablation_multi_seed"].append({
            "regime": regime_name,
            "no_ext_mae_mean": round(no_m, 3),
            "no_ext_mae_std": round(float(np.std([r["auto_no_ext_mae"] for r in rows])), 3),
            "with_ext_mae_mean": round(wi_m, 3),
            "with_ext_mae_std": round(float(np.std([r["auto_with_ext_mae"] for r in rows])), 3),
            "mae_change_pct": round(pct, 1),
        })

    # Inventory 5-seed summary
    for regime_name, rows in inv_runs.items():
        results["inventory_simulation_multi_seed"].append({
            "regime": regime_name,
            "static_unmet_mean": round(float(np.mean([r["static_rop"]["unmet_demand_units"] for r in rows])), 1),
            "static_fill_mean": round(float(np.mean([r["static_rop"]["fill_rate_pct"] for r in rows])), 2),
            "static_stock_mean": round(float(np.mean([r["static_rop"]["avg_on_hand_units"] for r in rows])), 1),
            "static_stockout_days_mean": round(float(np.mean([r["static_rop"]["stockout_days"] for r in rows])), 1),
            "ml_unmet_mean": round(float(np.mean([r["forecastflow_ml"]["unmet_demand_units"] for r in rows])), 1),
            "ml_fill_mean": round(float(np.mean([r["forecastflow_ml"]["fill_rate_pct"] for r in rows])), 2),
            "ml_stock_mean": round(float(np.mean([r["forecastflow_ml"]["avg_on_hand_units"] for r in rows])), 1),
            "ml_stockout_days_mean": round(float(np.mean([r["forecastflow_ml"]["stockout_days"] for r in rows])), 1),
        })

    if csv_path:
        results["external_csv"] = evaluate_external_csv(csv_path, horizon=horizon)

    print(json.dumps(results, indent=2, default=str))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ForecastFlow Research Benchmark Runner")
    parser.add_argument("--csv-path", type=str, default=None, help="Optional path to external retail CSV dataset")
    args = parser.parse_args()
    asyncio.run(run_benchmarks(csv_path=args.csv_path))
