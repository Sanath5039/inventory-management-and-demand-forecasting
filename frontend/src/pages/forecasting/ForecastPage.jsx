import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { forecastingService } from '../../services/forecastingService';
import { ForecastChart } from '../../components/forecasting/ForecastChart';
import { ModelComparisonCard } from '../../components/forecasting/ModelComparisonCard';
import { ForecastScheduleTable } from '../../components/forecasting/ForecastScheduleTable';
import { MLPipelineMethodologyCard } from '../../components/forecasting/MLPipelineMethodologyCard';
import {
  TrendingUp,
  Cpu,
  RefreshCw,
  AlertCircle,
  CheckCircle2,
  Database,
  Sliders,
  ChevronDown,
  CalendarClock,
} from 'lucide-react';

const HORIZON_OPTIONS = [
  { label: '7 Days (Weekly)', value: 7 },
  { label: '14 Days (Bi-Weekly)', value: 14 },
  { label: '30 Days (Monthly)', value: 30 },
];

const MODEL_PREFERENCES = [
  { label: 'Smart Auto (Recommended — System Decides Winner)', value: 'auto' },
  { label: 'Best of All Individual Models', value: 'best' },
  { label: 'Average of All Models (Equal Ensemble)', value: 'average' },
  { label: 'Hybrid Model (Stat + ML Weighted)', value: 'hybrid' },
  { label: 'Ridge Regression (Lag + Seasonal + Trend)', value: 'ridge' },
  { label: 'Gradient Boosted Trees (Non-Linear ML)', value: 'gradient_boosting' },
  { label: 'Holt-Winters (Trend + Seasonality)', value: 'holt_winters' },
  { label: 'Exponential Smoothing', value: 'exponential_smoothing' },
  { label: 'Moving Average', value: 'moving_average' },
  { label: 'Baseline', value: 'baseline' },
];

export function ForecastPage() {
  // Products and Selection
  const [products, setProducts] = useState([]);
  const [selectedProductId, setSelectedProductId] = useState('');
  const [isLoadingProducts, setIsLoadingProducts] = useState(true);

  // Forecast Configurations
  const [horizon, setHorizon] = useState(7);
  const [modelPreference, setModelPreference] = useState('auto');
  const [showDeveloperOverride, setShowDeveloperOverride] = useState(false);
  const [forceRetrain, setForceRetrain] = useState(false);

  // Additional Exogenous Scenario Inputs (Seasonality, Trend, Promo, Holiday)
  const [showScenarioInputs, setShowScenarioInputs] = useState(false);
  const [seasonalityIndex, setSeasonalityIndex] = useState('');
  const [trendFactor, setTrendFactor] = useState('');
  const [isPromotion, setIsPromotion] = useState(false);
  const [isHoliday, setIsHoliday] = useState(false);

  // Forecast State
  const [forecast, setForecast] = useState(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');
  const [successMessage, setSuccessMessage] = useState('');

  // Batch Job State
  const [isBatchRunning, setIsBatchRunning] = useState(false);

  // 1. Fetch available products with forecasting status
  const fetchProducts = async () => {
    setIsLoadingProducts(true);
    try {
      const data = await forecastingService.getProductsOverview();
      setProducts(data || []);
      if (!selectedProductId && data && data.length > 0) {
        setSelectedProductId(data[0].id);
      }
    } catch (err) {
      console.error('Failed to load products for forecasting:', err);
      setErrorMessage('Could not load products catalogue.');
    } finally {
      setIsLoadingProducts(false);
    }
  };

  useEffect(() => {
    fetchProducts();
  }, []);

  // 2. Fetch or load forecast when selected product / horizon / strategy changes
  const loadProductForecast = async (productId, retrain = false) => {
    if (!productId) return;
    setIsGenerating(true);
    setErrorMessage('');
    setSuccessMessage('');
    try {
      const hasScenarioOverride =
        seasonalityIndex !== '' || trendFactor !== '' || isPromotion || isHoliday;

      let res = null;
      if (!retrain && !hasScenarioOverride) {
        res = await forecastingService.getLatestForecast(productId);
      }

      const cachedMatchesStrategy =
        res && ((res.selection_strategy || 'auto') === modelPreference);

      if (!res || retrain || res.forecast_horizon < horizon || !cachedMatchesStrategy || hasScenarioOverride) {
        res = await forecastingService.generateForecast({
          productId,
          horizon,
          modelPreference,
          forceRetrain: retrain || hasScenarioOverride,
          save: true,
          seasonalityIndex: seasonalityIndex !== '' ? seasonalityIndex : null,
          trendFactor: trendFactor !== '' ? trendFactor : null,
          isPromotion: isPromotion ? true : null,
          isHoliday: isHoliday ? true : null,
        });
        if (res.is_cached) {
          setSuccessMessage('Loaded fresh cached forecast (generated within last 24h).');
        } else {
          setSuccessMessage(
            `Forecasting pipeline executed (${modelPreference.toUpperCase()} strategy) and models evaluated.`
          );
        }
      } else {
        setSuccessMessage('Loaded latest persisted forecast without retraining.');
      }

      setForecast(res);
    } catch (err) {
      console.error('Forecast generation failed:', err);
      setErrorMessage(err.message || 'Failed to generate demand forecast.');
      setForecast(null);
    } finally {
      setIsGenerating(false);
    }
  };

  useEffect(() => {
    if (selectedProductId) {
      loadProductForecast(selectedProductId, false);
    }
  }, [selectedProductId, horizon, modelPreference]);

  // Handle manual forecast trigger
  const handleGenerate = (e) => {
    e?.preventDefault();
    if (selectedProductId) {
      loadProductForecast(selectedProductId, forceRetrain || true);
    }
  };

  // Handle batch scheduled job trigger
  const handleRunBatch = async () => {
    setIsBatchRunning(true);
    setErrorMessage('');
    try {
      const res = await forecastingService.runBatchForecast({
        horizon,
        modelPreference,
        forceRetrain,
        maxProducts: 30,
      });
      setSuccessMessage(
        `Batch job (${modelPreference}) finished: ${res.successful} processed (${res.cached_used} reused cache, ${res.failed} errors).`
      );
      fetchProducts();
    } catch (err) {
      setErrorMessage(err.message || 'Scheduled batch forecasting job failed.');
    } finally {
      setIsBatchRunning(false);
    }
  };

  const selectedProduct = products.find((p) => p.id === selectedProductId);

  return (
    <div className="space-y-8">
      {/* Page Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between border-b border-slate-200/80 pb-5">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Demand Forecast
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Time-series preprocessing, seasonality/trend modeling, and Best / Average / Hybrid model selection.
          </p>
        </div>

        {/* Global Action Buttons */}
        <div className="flex flex-wrap items-center gap-2">
          <Link
            to="/automation"
            className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50/70 px-3 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-100 transition-colors"
          >
            <CalendarClock className="h-3.5 w-3.5" />
            <span>Dataset &amp; Automated Schedules</span>
          </Link>

          <button
            type="button"
            onClick={handleRunBatch}
            disabled={isBatchRunning}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 transition-colors shadow-xs disabled:opacity-50"
            title="Triggers batch pipeline across all active products"
          >
            <RefreshCw className={`h-3.5 w-3.5 text-slate-500 ${isBatchRunning ? 'animate-spin' : ''}`} />
            <span>{isBatchRunning ? 'Running Batch...' : 'Run Batch Forecast'}</span>
          </button>

          <button
            type="button"
            onClick={() => handleGenerate()}
            disabled={isGenerating || !selectedProductId}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-slate-800 transition-colors shadow-xs disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isGenerating ? 'animate-spin' : ''}`} />
            <span>{isGenerating ? 'Calculating...' : 'Run Forecast'}</span>
          </button>
        </div>
      </div>

      {/* Notification Banners */}
      {errorMessage && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-3.5 flex items-center justify-between text-xs text-rose-800">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 text-rose-600 shrink-0" />
            <span>{errorMessage}</span>
          </div>
          <button
            onClick={() => setErrorMessage('')}
            className="text-rose-500 hover:text-rose-700 font-bold ml-4"
          >
            ✕
          </button>
        </div>
      )}

      {successMessage && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3.5 flex items-center justify-between text-xs text-emerald-800">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
            <span>{successMessage}</span>
          </div>
          <button
            onClick={() => setSuccessMessage('')}
            className="text-emerald-500 hover:text-emerald-700 font-bold ml-4"
          >
            ✕
          </button>
        </div>
      )}

      {/* Control Panel: Product, Horizon, Model Strategy & Exogenous Parameters */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-4 gap-4 items-end">
          {/* 1. Product Selector */}
          <div className="md:col-span-2 space-y-1.5">
            <label className="block text-xs font-semibold text-slate-700">
              Select Inventory Product
            </label>
            <div className="relative">
              <select
                value={selectedProductId}
                onChange={(e) => setSelectedProductId(e.target.value)}
                disabled={isLoadingProducts}
                className="w-full appearance-none rounded-xl border border-slate-200 bg-white py-2.5 pl-3.5 pr-10 text-xs font-medium text-slate-800 shadow-xs focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500 disabled:opacity-50"
              >
                {products.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.sku}) — Stock: {p.current_stock} units {p.has_forecast ? '✓' : ''}
                  </option>
                ))}
              </select>
              <ChevronDown className="pointer-events-none absolute right-3.5 top-3 h-4 w-4 text-slate-400" />
            </div>
          </div>

          {/* 2. Forecast Horizon */}
          <div className="space-y-1.5">
            <label className="block text-xs font-semibold text-slate-700">
              Forecast Horizon
            </label>
            <div className="grid grid-cols-3 gap-1 bg-slate-100 p-1 rounded-xl">
              {HORIZON_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setHorizon(opt.value)}
                  className={`py-1.5 text-xs font-semibold rounded-lg transition-colors ${
                    horizon === opt.value
                      ? 'bg-white text-indigo-700 shadow-xs'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {opt.value}d
                </button>
              ))}
            </div>
          </div>

          {/* 3. Retrain Toggle */}
          <div className="flex items-center gap-2 pb-2">
            <label className="flex items-center gap-2 cursor-pointer select-none text-xs text-slate-700 font-medium">
              <input
                type="checkbox"
                checked={forceRetrain}
                onChange={(e) => setForceRetrain(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
              />
              <span>Force Retrain (Bypass Cache)</span>
            </label>
          </div>
        </div>

        {/* Model Selection Strategy + Scenario Toggle */}
        <div className="pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-3 text-xs text-slate-500">
          <div className="flex flex-wrap items-center gap-3">
            <div className="inline-flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50/70 px-2.5 py-1.5 text-xs font-medium text-emerald-900">
              <Cpu className="h-3.5 w-3.5 text-emerald-600" />
              <span>
                {modelPreference === 'auto'
                  ? 'Smart Auto: System benchmarks all models & picks the best automatically'
                  : `Developer Override: ${MODEL_PREFERENCES.find((m) => m.value === modelPreference)?.label || modelPreference}`}
              </span>
            </div>

            <button
              type="button"
              onClick={() => setShowDeveloperOverride((prev) => !prev)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50 transition-colors"
            >
              <span>{showDeveloperOverride ? 'Hide Developer Override' : 'Advanced / Developer Override'}</span>
            </button>

            <button
              type="button"
              onClick={() => setShowScenarioInputs((prev) => !prev)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 transition-colors"
            >
              <Sliders className="h-3.5 w-3.5 text-indigo-600" />
              <span>{showScenarioInputs ? 'Hide Seasonality & Trend Inputs' : 'Seasonality & Trend Scenario'}</span>
            </button>
          </div>

          {selectedProduct && (
            <div className="flex items-center gap-4 text-[11px] text-slate-500">
              <span>
                Current Stock: <strong className="text-slate-800">{selectedProduct.current_stock}</strong>
              </span>
              <span>
                Reorder Level: <strong className="text-slate-800">{selectedProduct.reorder_level}</strong>
              </span>
            </div>
          )}
        </div>

        {/* Optional Developer / Manual Model Strategy Override */}
        {showDeveloperOverride && (
          <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="font-semibold text-slate-700">Manual Model Strategy Override:</span>
              <select
                value={modelPreference}
                onChange={(e) => setModelPreference(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white py-1.5 px-2.5 text-xs font-semibold text-slate-800 focus:outline-none focus:ring-1 focus:ring-indigo-500"
              >
                {MODEL_PREFERENCES.map((m) => (
                  <option key={m.value} value={m.value}>
                    {m.label}
                  </option>
                ))}
              </select>
            </div>
            {modelPreference !== 'auto' && (
              <button
                type="button"
                onClick={() => setModelPreference('auto')}
                className="text-xs font-semibold text-indigo-600 hover:text-indigo-800"
              >
                Reset to Smart Auto
              </button>
            )}
          </div>
        )}

        {/* Collapsible Exogenous Seasonality & Trend Inputs */}
        {showScenarioInputs && (
          <div className="rounded-xl border border-indigo-100 bg-indigo-50/40 p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
            <div>
              <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                Seasonality Index (1.0 = Normal)
              </label>
              <input
                type="number"
                step="0.05"
                min="0.2"
                max="3.0"
                placeholder="e.g. 1.25 for festive"
                value={seasonalityIndex}
                onChange={(e) => setSeasonalityIndex(e.target.value)}
                className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                Trend Factor (1.0 = Neutral)
              </label>
              <input
                type="number"
                step="0.05"
                min="0.2"
                max="3.0"
                placeholder="e.g. 1.10 for +10%"
                value={trendFactor}
                onChange={(e) => setTrendFactor(e.target.value)}
                className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800"
              />
            </div>
            <label className="flex items-center gap-2 text-xs font-medium text-slate-700 pb-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={isPromotion}
                onChange={(e) => setIsPromotion(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 text-indigo-600"
              />
              <span>Promotion Active</span>
            </label>
            <label className="flex items-center gap-2 text-xs font-medium text-slate-700 pb-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={isHoliday}
                onChange={(e) => setIsHoliday(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 text-indigo-600"
              />
              <span>Holiday / Festive Period</span>
            </label>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={handleGenerate}
                disabled={isGenerating}
                className="flex-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700 transition-colors"
              >
                Apply &amp; Forecast
              </button>
              <button
                type="button"
                onClick={() => {
                  setSeasonalityIndex('');
                  setTrendFactor('');
                  setIsPromotion(false);
                  setIsHoliday(false);
                }}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-600 hover:bg-slate-50"
              >
                Clear
              </button>
            </div>
          </div>
        )}
      </div>

      {/* KPI Cards Row */}
      {forecast && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between text-slate-400">
              <span className="text-xs font-medium text-slate-500">Total Projected Demand</span>
              <TrendingUp className="h-4 w-4 text-slate-400" />
            </div>
            <p className="text-2xl font-bold tracking-tight text-slate-900 mt-2">
              {(Array.isArray(forecast.predictions) ? forecast.predictions : [])
                .reduce((sum, p) => sum + (p.predicted_demand || 0), 0)
                .toFixed(1)}{' '}
              <span className="text-sm font-medium text-slate-400">units</span>
            </p>
            <p className="text-xs text-slate-500 mt-1">Across next {forecast.forecast_horizon || 7} days</p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between text-slate-400">
              <span className="text-xs font-medium text-slate-500">Selected Model / Strategy</span>
              <Cpu className="h-4 w-4 text-slate-400" />
            </div>
            <p className="text-base font-bold text-slate-900 mt-2 truncate" title={forecast.model_used || 'Champion Model'}>
              {forecast.model_used || 'Champion Model'}
            </p>
            <div className="flex items-center gap-2 mt-1">
              <span className="rounded-md bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold text-indigo-700 border border-indigo-200 uppercase">
                {forecast.selection_strategy || 'best'}
              </span>
              {forecast.is_cached ? (
                <span className="rounded-md bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700 border border-emerald-200">
                  Cached
                </span>
              ) : (
                <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700 border border-slate-200">
                  Fresh Run
                </span>
              )}
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between text-slate-400">
              <span className="text-xs font-medium text-slate-500">Validation Error (MAE / R²)</span>
              <CheckCircle2 className="h-4 w-4 text-slate-400" />
            </div>
            <p className="text-2xl font-bold tracking-tight text-slate-900 mt-2">
              {forecast.evaluation_metrics?.mae !== undefined
                ? Number(forecast.evaluation_metrics.mae).toFixed(2)
                : '0.00'}
              <span className="text-xs font-semibold text-indigo-600 ml-2">
                R² {Number(forecast.evaluation_metrics?.r2 || 0).toFixed(2)}
              </span>
            </p>
            <p className="text-xs text-slate-500 mt-1">
              RMSE: {Number(forecast.evaluation_metrics?.rmse || 0).toFixed(2)} • MAPE: {Number(forecast.evaluation_metrics?.mape || 0).toFixed(1)}%
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between text-slate-400">
              <span className="text-xs font-medium text-slate-500">Historical Observations</span>
              <Database className="h-4 w-4 text-slate-400" />
            </div>
            <p className="text-2xl font-bold tracking-tight text-slate-900 mt-2">
              {Array.isArray(forecast.historical_data) ? forecast.historical_data.length : 0}{' '}
              <span className="text-sm font-medium text-slate-400">periods</span>
            </p>
            <p className="text-xs text-slate-500 mt-1">
              {forecast.insufficient_data ? 'Limited history (< 4 periods)' : 'Chronological train/test split'}
            </p>
          </div>
        </div>
      )}

      {/* Main Interactive Forecast Chart */}
      <ForecastChart forecast={forecast} product={selectedProduct} />

      {/* Model Backtesting Comparison Table & Day-by-Day Forecast Schedule */}
      {forecast && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
          <ModelComparisonCard
            modelComparison={forecast.model_comparison}
            championModel={forecast.model_used}
            selectionStrategy={forecast.selection_strategy}
            autoDecisionReason={forecast.auto_decision_reason}
            modelWeights={forecast.model_weights}
          />

          <ForecastScheduleTable
            predictions={forecast.predictions}
            currentStock={selectedProduct?.current_stock || 0}
            reorderLevel={selectedProduct?.reorder_level || 10}
          />
        </div>
      )}

      {/* Preprocessing, Train/Test Split, Evaluation Metrics & Model Selection Transparency */}
      {forecast && <MLPipelineMethodologyCard forecast={forecast} />}
    </div>
  );
}
