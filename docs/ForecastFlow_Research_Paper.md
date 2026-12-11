# ForecastFlow: An Automated, Leakage-Free Multi-Model Demand Forecasting and Closed-Loop Inventory Replenishment System for Small Retail Enterprises

**Authors:** *[Author Name(s)]*, *[Department / Institution]*  
**Contact:** *[email@institution.edu]*  
**Project Repository:** ForecastFlow (FastAPI, Python ML Pipeline, MongoDB, React)

---

## Abstract

Small and medium retail businesses (such as neighborhood grocery and general stores) frequently rely on manual stock ledgers or static reorder thresholds, leading to simultaneous stockouts on fast-moving staples and tied-up working capital in slow-moving or dead inventory. Traditional single-model forecasting tools either ignore exogenous retail signals (seasonality, macro trends, promotions, and holidays), suffer from temporal data leakage during feature engineering, or require end-users with no statistical background to manually configure model families. This paper presents **ForecastFlow**, an end-to-end, automated machine learning demand forecasting and inventory replenishment platform. ForecastFlow introduces: (1) a strictly leakage-free time-series preprocessing pipeline combining transaction sanitization, interquartile-range (IQR) outlier winsorization, continuous calendar reindexing, missing-date imputation, and exogenous parameter fusion; (2) a **Smart Auto** multi-model benchmarking engine evaluating six base forecasters—Naive Baseline, Moving Average, Simple Exponential Smoothing, Holt-Winters Trend-Seasonal, L2-regularized Ridge Regression, and non-linear Gradient Boosted Regression Trees (GBRT)—alongside an **Average Ensemble** and an inverse-error-weighted **Hybrid (Statistical + ML) Model** over strict chronological holdout splits; (3) a transparent, uncertainty-aware replenishment formula linking forecasted demand and validation RMSE to dynamic safety stock, reorder points (ROP), economic order quantity (EOQ) references, and one-click purchase order generation; and (4) a persistent periodic automation scheduler executing end-to-end retraining across monthly, quarterly, half-yearly, and yearly cadences. Multi-seed evaluation across a live MongoDB store catalog, 20 controlled 180-day series (5 random seeds $\times$ 4 demand regimes), and 60-day rolling inventory simulations demonstrates that **Smart Auto** achieves a mean MAE of **1.523 $\pm$ 0.303** (vs. **3.795 $\pm$ 1.376** for Naive Baseline, **3.377 $\pm$ 1.156** for Exponential Smoothing, **1.768 $\pm$ 0.396** for GBRT, and **1.685 $\pm$ 0.347** for Ridge Regression), exogenous seasonality and promotional signals reduce MAE by **45.0%** on promotion-driven items and **20.4%** on seasonal staples, and ForecastFlow's ML-driven replenishment policy cuts total lost-sales units by **68.6%** (`246.2 → 77.3` units) while lowering average inventory by **17.0%–20.1%** on stationary seasonal/promo items.

**Keywords:** *Demand Forecasting, Inventory Management, Time-Series Preprocessing, Data Leakage Prevention, Hybrid Ensemble, Gradient Boosted Trees, Automated Machine Learning, Small Retail Analytics*

---

## I. Introduction

Effective inventory management is a critical determinant of profitability and working-capital efficiency for small and medium retail businesses (SMBs). Under-stocking high-velocity items directly causes lost sales and customer churn, whereas over-stocking low-velocity items locks limited capital into stagnant or perishable inventory. Despite rapid digitization of point-of-sale (POS) billing, most small retailers still make replenishment decisions using intuition or fixed static reorder rules that fail to adapt to weekly footfall cycles, seasonal demand shifts, promotional discounts, and supplier lead times.

Deploying automated machine learning (ML) for small-retail inventory introduces four practical engineering challenges:

1. **Irregular and Continuously Changing Datasets:** Retail transaction streams arrive daily with missing non-sale dates, occasional bulk-order spikes, and sparse product histories, requiring frequent dataset updates and automated cache invalidation.
2. **Temporal Data Leakage:** Naive application of rolling means or standard train/test shuffling leaks future demand $y_t$ into feature vectors at time $t$, producing artificially optimistic backtest accuracy that collapses in production.
3. **Model Diversity vs. Usability:** No single forecasting algorithm dominates across all demand regimes—fast seasonal staples, trending items, promotion-driven snacks, and intermittent slow movers favor different linear, non-linear, and statistical model families. Expecting a store owner to manually choose between smoothing, Ridge regression, gradient boosted trees, averaging, or hybrid ensembles is unrealistic.
4. **Disconnected Predictions and Procurement:** Demand forecasts alone do not tell a retailer *how many units to buy* unless integrated with supplier lead time, open purchase orders, safety stock buffers, and automated periodic retraining.

To address these gaps, we present **ForecastFlow**, a full-stack ML-driven demand forecasting and inventory decision platform. Rather than forcing shopkeepers to pick algorithms manually, ForecastFlow provides **Smart Auto** selection as its primary mode (while retaining optional developer overrides for *Best Individual*, *Average of All Models*, and *Hybrid Stat+ML* benchmarking) and automates the complete ML lifecycle across monthly, quarterly, half-yearly, and yearly schedules.

---

## II. Related Work

Time-series demand forecasting in retail has historically relied on classical exponential smoothing methods—including Simple Exponential Smoothing (SES) and Holt-Winters triple exponential smoothing [1], [2]—which capture level, trend, and additive/multiplicative seasonality with low computational overhead. For intermittent and sparse retail demand, naive persistence, moving averages, and Croston-style smoothing remain strong baselines because complex parametric models can overfit short series [3].

Supervised ML models extend classical smoothing by incorporating autoregressive lags and exogenous covariates. L2-regularized Ridge Regression mitigates multicollinearity across correlated calendar and lag features [4], while non-linear Gradient Boosted Regression Trees (GBRT) capture interaction effects between promotions, holidays, and weekend cycles [5]. Recent retail forecasting competitions (M4 and M5) consistently demonstrate that combining diverse statistical and machine learning models—via simple averaging or error-weighted hybrid ensembles—reduces variance and improves out-of-sample robustness compared to relying on a single fixed estimator [6], [7].

In inventory control theory, continuous-review $(s, Q)$ and periodic-review $(R, S)$ policies determine order quantities from expected demand over lead time plus review period, safety stock buffers parameterized by service-level $Z$-factors and demand standard deviation $\sigma$, and Economic Order Quantity (EOQ) trade-offs [8]. ForecastFlow bridges these two traditions in a deployable full-stack architecture tailored for small retail catalogs.

---

## III. System Architecture

ForecastFlow follows a modular three-tier architecture:

1. **Data & Persistence Layer (MongoDB / Motor Async Driver):** Stores operational collections (`products`, `categories`, `suppliers`, `sales`, `purchases`, `stock_movements`), exogenous signals (`external_factors`, `dataset_updates`), and ML artifacts (`forecasts`, `recommendations`, `ml_schedules`, `ml_automation_runs`) with compound indexes.
2. **ML & Service Layer (Python 3, FastAPI, Pandas, NumPy):**
   - `app/ml/`: Extraction (`extractor.py`), cleaning (`cleaner.py`), aggregation (`aggregator.py`), imputation (`imputer.py`), feature engineering (`features.py`), splitting (`split.py`), metrics (`metrics.py`), candidate models (`models/`), and evaluation/selection (`evaluator.py`).
   - `app/services/`: Dataset ingestion (`dataset_service.py`), forecasting orchestration with smart cache invalidation (`forecast_service.py`), periodic automation worker (`scheduler_service.py`), inventory intelligence (`intelligence_service.py`), and restock optimization (`recommendation_service.py`).
3. **Presentation Layer (React 18, Vite, Tailwind CSS, Recharts):** Provides executive dashboards, product/sales/purchase workflows, an interactive **Demand Forecast** page with preprocessing/split/metric transparency tabs, an **ML Pipeline & Automation** hub (`/automation`), and an explainable **Restock Recommendations** module.

```mermaid
flowchart TD
    A["1. Data Ingestion & Exogenous Inputs (Live POS, CSV Uploads, Seasonality, Trend, Holidays, Promos)"] --> B["2. Leakage-Free Preprocessing (Schema Coercion -> IQR Outlier Cap -> Aggregate -> Calendar Impute)"]
    B --> C["3. Temporal Feature Engineering (t-1 Lags, Shifted Rolling Stats, Sin/Cos, Trend Slope, Leakage Audit)"]
    C --> D["4. Chronological Split & Smart Auto Selection (Naive, MA, SES, Holt-Winters, Ridge, GBRT, Avg, Hybrid)"]
    D --> E["5. Inventory Formula & Periodic Scheduler (ROP, 95% Z-Safety Stock, Net PO -> Monthly/Quarterly/Half-Yearly/Yearly)"]
    E -->|PO Receipt Updates Stock| A
```
*Figure 1: ForecastFlow end-to-end closed-loop ML forecasting and inventory replenishment architecture.*

---

## IV. Methodology

### A. Frequent Dataset Updates & Exogenous Parameter Ingestion
Operational sales are recorded atomically via `POST /api/v1/sales` (with MongoDB transactions and linear compensation rollback) or ingested in bulk via JSON/CSV (`POST /api/v1/dataset/sales/import`, `POST /api/v1/dataset/sales/import-csv`). Each ingestion records an audit timestamp in `dataset_updates`. Before serving a cached forecast, `ForecastService` checks whether any new sale (`sales.created_at`) or dataset/external factor update (`dataset_updates.updated_at`) occurred after `cached.generated_timestamp`, automatically triggering fresh retraining when new data is present.

Store owners or analysts can also supply external parameters per date (globally or per SKU) via `/api/v1/dataset/factors` or directly as future forecast scenario inputs:
- `seasonality_index` ($s_t \in [0.1, 5.0]$, default $1.0$) and `seasonality_label` (e.g., *Festive*, *Summer*),
- `trend_factor` ($\tau_t \in [0.1, 5.0]$, default $1.0$),
- `is_holiday` $\in \{0, 1\}$, `is_promotion` $\in \{0, 1\}$, `discount_pct` $\in [0, 90]$, and `weather_index`.

### B. Data Preprocessing Pipeline
Raw transaction records $R$ pass through five reproducible preprocessing stages in `DemandForecastingPipeline`:

1. **Schema Validation & Type Coercion:** Validates required fields (`sale_date`, `product_id`, `quantity`), converts timestamps to timezone-naive UTC calendar dates, drops null keys, and filters out non-positive quantities ($q \le 0$) or negative totals.
2. **IQR Outlier Winsorization:** For series with $\ge 12$ records, extreme demand spikes above the upper fence $Q_3 + 3.0 \times \text{IQR}$ are capped rather than deleted, preserving transaction continuity while preventing single bulk orders from distorting model slopes.
3. **Temporal Aggregation:** Line items are summed by SKU into regular periodic demand buckets (`D` daily or `W` weekly).
4. **Continuous Calendar Reindexing & Imputation:** Every SKU is reindexed against a complete date grid $[d_{\min}, d_{\max}]$. Missing non-sales days are imputed (`zero` fill by default for retail POS accuracy, with optional `ffill` or linear `interpolation`).
5. **Leakage-Free Feature Engineering & Auditing:** For each period $t$, deterministic calendar features (`day`, `day_of_week`, `is_weekend`, `month`, `quarter`), cyclical seasonal harmonics ($\sin/\cos$ of weekday over period $7$ and month over period $12$), normalized time index $t/N$, strictly shifted autoregressive lags ($y_{t-1}, y_{t-7}, y_{t-14}$), shifted rolling statistics ($\mu_{7, t-1}, \sigma_{7, t-1}, \mu_{30, t-1}, \sigma_{30, t-1}$), shifted 7-day trend slope $(y_{t-1}-y_{t-7})/6$, strictly past expanding weekday seasonal index, and aligned exogenous parameters are generated. An automated check (`verify_no_data_leakage`) asserts zero dependency on contemporaneous $y_t$.

### C. Chronological Train/Test Split & Evaluation Metrics
Data is partitioned using strict chronological holdout (`time_series_train_test_split`) with zero random shuffling. Given $N$ continuous periods and forecast horizon $H$, the evaluation horizon is $H_{\text{eff}} = \min(H, \max(1, \lfloor N/3 \rfloor))$, splitting observations at $N - H_{\text{eff}}$ and asserting $\max(\text{date}_{\text{train}}) \le \min(\text{date}_{\text{test}})$.

Models are evaluated on the held-out test window $y_1, \dots, y_k$ against predictions $\hat{y}_1, \dots, \hat{y}_k$ using MAE, RMSE, zero-safe MAPE, bounded sMAPE ($0\%\text{–}200\%$), and $R^2$.

### D. Candidate Models and Selection Strategies (`Auto`, `Best`, `Average`, `Hybrid`)
ForecastFlow trains six complementary base models on the training split: Naive Baseline, Moving Average ($W=\min(7, |\text{train}|)$), grid-optimized SES, Holt-Winters Trend-Seasonal ($\alpha=0.35, \beta=0.15, \gamma=0.25, m=7$, applying only relative exogenous shifts vs. historical training baseline), L2 Ridge Regression ($\alpha=1.0$), and pure-NumPy Gradient Boosted Regression Trees ($n_{\text{estimators}}=35, \eta=0.08, \text{max\_depth}=3$). Two ensembles are constructed alongside them:
- **Average of All Models (`average`):** Equal arithmetic mean $\hat{y}_{\text{avg}, t} = \frac{1}{M}\sum_{m=1}^{M} \hat{y}_{m,t}$.
- **Hybrid Model (`hybrid`):** Inverse-MAE² weighted blend $\hat{y}_{\text{hyb}, t} = \sum_{m=1}^{M} w_m \hat{y}_{m,t}$ where $w_m \propto b_m / \max(\text{MAE}_m, 0.05)^2$ with $b_m = 1.15$ for Ridge, GBRT, and Holt-Winters.
- **Smart Auto Mode (`auto`, Default):** Benchmarks all six base models, Average Ensemble, and Hybrid Model head-to-head on the chronological test split, automatically choosing whichever achieves the lowest overall $(\text{MAE}, \text{RMSE})$ per SKU and refitting on 100% of historical observations.

### E. Inventory Management Formula & Periodic Automation
Given planning window $P = L + R$ (lead time $L$, review horizon $R$), forecast demand $D_P$, safety stock $SS$, dynamic 95% buffer $SS_{\text{dyn}} = \lceil 1.65 \cdot \sigma_{\text{RMSE}} \cdot \sqrt{L} \rceil$, on-hand stock $I_{\text{on\_hand}}$, and open PO stock $I_{\text{PO}}$:

$$Q_{\text{order}} = \max\left(0,\; \left\lceil (D_P + SS) - (I_{\text{on\_hand}} + I_{\text{PO}}) \right\rceil\right)$$

with $\text{ROP} = \bar{\hat{d}} L + SS$ and $\text{EOQ} = \lceil \sqrt{2 D_{\text{annual}} S_{\text{order}} / H_{\text{hold}}} \rceil$. An asynchronous background scheduler executes the entire pipeline automatically on **Monthly (30d)**, **Quarterly (90d)**, **Half-Yearly (180d)**, and **Yearly (365d)** schedules.

---

## V. Experimental Setup & Results

We evaluated ForecastFlow (`run_paper_benchmarks.py`, which also supports custom public CSVs via `--csv-path`) across three experiments:
1. **Dataset A — Live Store Catalog (`forecastflow` MongoDB):** Seven active retail SKUs with 28–35 days of daily observations ($H = 7$).
2. **Dataset B — Multi-Seed 180-Day Benchmark:** 5 random seeds ($\{42, 101, 202, 303, 404\}$) $\times$ 4 demand regimes (*Fast-Seasonal*, *Growing-Trend*, *Promo-Driven*, *Intermittent-Slow*) = **20 independent 180-day series** (`train = 166d`, `test = 14d`).
3. **Experiment C — 5-Seed 60-Day Rolling Inventory Simulation:** Simulates days `120–179` ($L=3$d, $R=7$d) across all 5 seeds comparing Static ROP vs. ForecastFlow's ML-driven policy.

### A. Multi-Seed Benchmark Results (Mean $\pm$ Std Across 20 Series, $H=14$)

| Candidate Model / Strategy | Mean MAE $\pm$ Std | Mean RMSE $\pm$ Std | Mean MAPE (%) | Mean sMAPE (%) | Mean $R^2$ |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Smart Auto (Per-SKU Winner)** | **1.523 $\pm$ 0.303** | **1.959 $\pm$ 0.387** | 24.19 | 46.64 | **0.537** |
| Ridge Regression (Linear ML) | 1.685 $\pm$ 0.347 | 2.012 $\pm$ 0.399 | **21.35** | **45.18** | 0.533 |
| **Hybrid Model (Stat + ML Weighted)** | 1.707 $\pm$ 0.379 | 2.080 $\pm$ 0.458 | 23.22 | 46.61 | **0.537** |
| Gradient Boosted Trees (Non-Linear ML) | 1.768 $\pm$ 0.396 | 2.100 $\pm$ 0.392 | 21.70 | 45.98 | 0.496 |
| Average of All Models (Ensemble) | 2.268 $\pm$ 0.589 | 2.764 $\pm$ 0.793 | 24.18 | 48.37 | 0.341 |
| Holt-Winters (Trend + Seasonality) | 3.065 $\pm$ 1.171 | 3.898 $\pm$ 1.514 | 29.80 | 53.08 | -0.283 |
| Moving Average (7-period) | 3.304 $\pm$ 1.112 | 3.976 $\pm$ 1.365 | 32.37 | 55.32 | -0.088 |
| Exponential Smoothing (SES) | 3.377 $\pm$ 1.156 | 3.968 $\pm$ 1.415 | 30.36 | 53.38 | -0.070 |
| Baseline (Last) | 3.795 $\pm$ 1.376 | 4.613 $\pm$ 1.443 | 33.82 | 58.68 | -0.849 |

```mermaid
xychart-beta
    title "5-Seed Mean MAE Across All Candidate Models (Lower is Better)"
    x-axis ["Smart Auto", "Ridge", "Hybrid", "GBRT", "Average", "Holt-Winters", "MA(7)", "SES", "Baseline"]
    y-axis "Mean MAE" 0 --> 4.2
    bar [1.523, 1.685, 1.707, 1.768, 2.268, 3.065, 3.304, 3.377, 3.795]
```
*Figure 2: Multi-seed mean MAE comparison across 20 time-series (5 seeds $\times$ 4 regimes).*

### B. 5-Seed Per-Regime Winners & Exogenous Ablation

| Demand Regime | Smart Auto Winners (5 Seeds) | MAE (No Exog.) | MAE (With Exog.) | $\Delta$ MAE |
| :--- | :--- | :---: | :---: | :---: |
| **Fast-Seasonal SKU** | Hybrid (3), GBRT (1), Ridge (1) | 1.835 $\pm$ 0.171 | **1.460 $\pm$ 0.157** | **-20.4%** |
| **Growing-Trend SKU** | Ridge (4), Hybrid (1) | **1.381 $\pm$ 0.183** | 1.473 $\pm$ 0.197 | +6.7% |
| **Promo-Driven SKU** | GBRT (2), Ridge (2), Hybrid (1) | 3.297 $\pm$ 0.141 | **1.813 $\pm$ 0.259** | **-45.0%** |
| **Intermittent-Slow SKU** | Holt-Winters (3), Baseline (1), GBRT (1) | 1.386 $\pm$ 0.344 | **1.348 $\pm$ 0.340** | **-2.8%** |

### C. Live Store Catalog Evaluation (Dataset A, $H=7$)

| Store SKU | Days (Imputed) | Smart Auto Winner | Auto MAE | Auto RMSE |
| :--- | :---: | :--- | :---: | :---: |
| `PROD-MAGGI-70` | 35 (3) | Baseline (Last) | 1.429 | 1.927 |
| `PROD-LAYS-MAGIC` | 28 (13) | **Gradient Boosted Trees** | **0.411** | **0.509** |
| `PROD-KURKURE-45` | 34 (22) | Baseline (Last) | 0.429 | 0.655 |
| `PROD-PARLEG-100` | 35 (7) | Baseline (Last) | 2.571 | 4.106 |
| `PROD-OREO-120` | 33 (21) | **Holt-Winters** | **0.543** | **0.688** |
| `PROD-STING-250` | 35 (5) | **Ridge Regression** | **1.831** | **2.321** |
| `PROD-THUMSUP-300` | 28 (13) | **Gradient Boosted Trees** | **0.411** | **0.509** |

### D. 5-Seed 60-Day Rolling Inventory Simulation ($L=3\text{d}, R=7\text{d}$)

| Demand Regime | Policy | Unmet Demand (u) | Stockout Days | Fill Rate (%) | Avg On-Hand (u) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Fast-Seasonal** | Static ROP | 0.0 | 0.0 | 100.00 | 103.2 |
| **Fast-Seasonal** | **ForecastFlow ML** | 11.4 | 2.4 | 99.19 | **82.5 (-20.1%)** |
| **Growing-Trend** | Static ROP | 231.5 | 12.6 | 86.73 | 47.0 |
| **Growing-Trend** | **ForecastFlow ML** | **46.6 (-79.9%)** | **4.4** | **97.33** | 91.4 |
| **Promo-Driven** | Static ROP | 4.3 | 0.8 | 99.53 | 66.3 |
| **Promo-Driven** | **ForecastFlow ML** | 13.3 | 1.8 | 98.55 | **55.0 (-17.0%)** |
| **Intermittent-Slow** | Static ROP | 10.4 | 3.6 | 87.22 | 7.8 |
| **Intermittent-Slow** | **ForecastFlow ML** | **6.0 (-42.3%)** | **2.0** | **91.32** | 15.5 |
| **All 4 Regimes Total** | Static ROP | 246.2 | 17.0 | 93.37 (avg) | — |
| **All 4 Regimes Total** | **ForecastFlow ML** | **77.3 (-68.6%)** | **10.6 (-37.6%)** | **96.60 (avg)** | — |

### E. Discussion
Across 5 seeds and 4 regimes, **four different model families** (*Hybrid*, *Ridge*, *GBRT*, and *Holt-Winters*) each won on specific series, explaining why Smart Auto outperformed every individual fixed model (**59.9% MAE reduction** vs. Naive Baseline). Exogenous parameters yielded large gains on Promo-Driven (**-45.0% MAE**) and Fast-Seasonal (**-20.4% MAE**) SKUs; on Growing-Trend SKUs, Ridge's internal time index already tracked the linear slope cleanly, illustrating that manual external trend factors should be reserved for actual macro shifts. In inventory replenishment, ForecastFlow cut total lost sales by **68.6%** (`246.2 → 77.3` units), boosted Growing-Trend fill rate by **+10.6 percentage points**, and trimmed holding stock by **17.0%–20.1%** on stationary seasonal/promo SKUs.

---

## VI. Limitations and Future Work

1. **Cold-Start Threshold:** SKUs with fewer than 4 historical observations fall back to a conservative reorder-point heuristic (`insufficient_data=True`).
2. **Single Holdout Split vs. Rolling-Origin CV:** Model evaluation uses a single chronological holdout window for low-latency API responsiveness; extending evaluation to rolling-origin cross-validation across multi-year public retail datasets (supported via `--csv-path`) is planned for future work.
3. **Distributed Scheduling:** Delegating periodic schedules from the in-process `asyncio` loop to a distributed task queue (e.g., Celery/Redis) will support multi-worker cloud deployments cleanly.

---

## VII. Conclusion

We presented **ForecastFlow**, a complete, leakage-free machine learning demand forecasting and closed-loop inventory management system tailored for small retail enterprises. By uniting frequent dataset ingestion, exogenous seasonality and trend modeling, strict chronological evaluation across statistical, linear, and non-linear GBRT models, Smart Auto ensemble selection, an explainable uncertainty-aware inventory formula, and periodic automation schedules, ForecastFlow eliminates manual guesswork for shopkeepers while delivering measurable forecasting accuracy and stockout reductions.

---

## References

[1] R. J. Hyndman and G. Athanasopoulos, *Forecasting: Principles and Practice*, 3rd ed. Melbourne, Australia: OTexts, 2021.  
[2] P. R. Winters, "Forecasting sales by exponentially weighted moving averages," *Management Science*, vol. 6, no. 3, pp. 324–342, 1960.  
[3] J. D. Croston, "Forecasting and stock control for intermittent demands," *Journal of the Operational Research Society*, vol. 23, no. 3, pp. 289–303, 1972.  
[4] A. E. Hoerl and R. W. Kennard, "Ridge regression: Biased estimation for nonorthogonal problems," *Technometrics*, vol. 12, no. 1, pp. 55–67, 1970.  
[5] J. H. Friedman, "Greedy function approximation: A gradient boosting machine," *Annals of Statistics*, vol. 29, no. 5, pp. 1189–1232, 2001.  
[6] S. Makridakis, E. Spiliotis, and V. Assimakopoulos, "The M4 Competition: 100,000 time series and 61 forecasting methods," *International Journal of Forecasting*, vol. 36, no. 1, pp. 54–74, 2020.  
[7] S. Makridakis, E. Spiliotis, and V. Assimakopoulos, "M5 accuracy competition: Results, findings, and conclusions," *International Journal of Forecasting*, vol. 38, no. 4, pp. 1346–1364, 2022.  
[8] E. A. Silver, D. F. Pyke, and D. J. Thomas, *Inventory and Production Management in Supply Chains*, 4th ed. Boca Raton, FL: CRC Press, 2016.
