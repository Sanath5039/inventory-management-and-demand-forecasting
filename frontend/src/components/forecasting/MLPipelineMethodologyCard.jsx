import React, { useState } from 'react';
import {
  Filter,
  GitBranch,
  BarChart3,
  Layers,
  CheckCircle2,
  ShieldCheck,
} from 'lucide-react';

const TABS = [
  { id: 'preprocessing', label: '1. Data Preprocessing', icon: Filter },
  { id: 'split', label: '2. Train / Test Split', icon: GitBranch },
  { id: 'metrics', label: '3. Evaluation Metrics', icon: BarChart3 },
  { id: 'selection', label: '4. Model Selection Modes', icon: Layers },
];

export function MLPipelineMethodologyCard({ forecast }) {
  const [activeTab, setActiveTab] = useState('preprocessing');
  if (!forecast) return null;

  const prep = forecast.preprocessing_summary || {};
  const prepDetails = prep.preprocessing || {};
  const splitInfo = forecast.split_info || {};
  const metrics = forecast.evaluation_metrics || {};
  const metricDefs = Array.isArray(forecast.metric_definitions) ? forecast.metric_definitions : [];
  const testDates = Array.isArray(forecast.test_dates) ? forecast.test_dates : [];
  const testActuals = Array.isArray(forecast.test_actuals) ? forecast.test_actuals : [];
  const comparison = Array.isArray(forecast.model_comparison) ? forecast.model_comparison : [];

  const selectedRow = comparison.find((c) => c.is_selected) || comparison[0];
  const avgRow = comparison.find((c) => c.model_type === 'ensemble_average');
  const hybridRow = comparison.find((c) => c.model_type === 'ensemble_hybrid');
  const bestBaseRow = comparison
    .filter((c) => c.model_type === 'ml' || c.model_type === 'statistical')
    .sort((a, b) => a.mae - b.mae)[0];

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-b border-slate-100 pb-4 mb-5">
        <div>
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-indigo-600" />
            ML Pipeline Architecture, Preprocessing & Model Selection Transparency
          </h3>
          <p className="text-xs text-slate-500 mt-0.5">
            Live audit of how raw sales + seasonality/trend inputs are preprocessed, split, evaluated, and selected for{' '}
            <strong className="text-slate-700">{forecast.product_name}</strong>.
          </p>
        </div>

        {prep.leakage_check_passed !== undefined && (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 border border-emerald-200 px-3 py-1 text-[11px] font-semibold text-emerald-700 self-start sm:self-auto">
            <CheckCircle2 className="h-3.5 w-3.5" />
            {prep.leakage_check_passed ? 'Zero Temporal Leakage Verified' : 'Audit Warning'}
          </span>
        )}
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 mb-5">
        {TABS.map((t) => {
          const Icon = t.icon;
          const active = activeTab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveTab(t.id)}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-semibold transition-colors ${
                active
                  ? 'bg-indigo-600 text-white shadow-xs'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200/70 hover:text-slate-900'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              <span>{t.label}</span>
            </button>
          );
        })}
      </div>

      {/* Tab 1: Data Preprocessing */}
      {activeTab === 'preprocessing' && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
              <p className="text-[11px] text-slate-500">Raw Transactions</p>
              <p className="text-lg font-bold text-slate-900">{prepDetails.raw_records ?? prep.total_records ?? 0}</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
              <p className="text-[11px] text-slate-500">Invalid Dropped</p>
              <p className="text-lg font-bold text-slate-900">{prepDetails.dropped_null_or_invalid ?? 0}</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
              <p className="text-[11px] text-slate-500">Outliers Capped</p>
              <p className="text-lg font-bold text-slate-900">{prepDetails.outliers_capped ?? 0}</p>
              <p className="text-[10px] text-slate-400">{prepDetails.outlier_method || 'IQR (3.0x)'}</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
              <p className="text-[11px] text-slate-500">Missing Dates Filled</p>
              <p className="text-lg font-bold text-slate-900">{prep.missing_dates_imputed ?? 0}</p>
              <p className="text-[10px] text-slate-400">Method: {prepDetails.imputation_method || 'zero'}</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
              <p className="text-[11px] text-slate-500">External Factors</p>
              <p className="text-lg font-bold text-indigo-700">{prepDetails.external_factors_applied ?? 0}</p>
              <p className="text-[10px] text-slate-400">Seasonality / Trend</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
              <p className="text-[11px] text-slate-500">Features Built</p>
              <p className="text-lg font-bold text-slate-900">{(prepDetails.features_generated || []).length}</p>
              <p className="text-[10px] text-slate-400">Continuous Grid: {prep.days_span ?? 0}d</p>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-slate-50/40 p-4">
            <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider mb-2">
              Preprocessing Methods Executed
            </h4>
            <ul className="space-y-1.5 text-xs text-slate-600">
              {(prepDetails.methods_summary && prepDetails.methods_summary.length > 0
                ? prepDetails.methods_summary
                : [
                    '1. Schema Validation & Type Coercion (UTC date alignment, numeric parsing)',
                    '2. Filtering Invalid Records (removes null dates, non-positive quantities, negative totals)',
                    '3. IQR Outlier Winsorization (caps extreme spikes above Q3 + 3.0 * IQR)',
                    '4. Daily Period Aggregation & Continuous Calendar Grid Reindexing',
                    '5. Missing-Date Zero-Demand Imputation (preserves true zero-sale days)',
                    '6. Non-Leaking Feature Engineering (lags t-1/t-7/t-14, shifted rolling stats, cyclical sin/cos, trend slope, weekday seasonal index)',
                    '7. Exogenous Parameter Join (seasonality_index, trend_factor, is_holiday, is_promotion, discount_pct)',
                  ]
              ).map((step, i) => (
                <li key={i} className="flex items-start gap-2">
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 shrink-0 mt-0.5" />
                  <span>{step}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {/* Tab 2: Train / Test Split */}
      {activeTab === 'split' && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-4">
              <p className="text-[11px] font-semibold uppercase text-slate-400">Split Strategy</p>
              <p className="text-sm font-bold text-slate-900 mt-1">
                {splitInfo.split_method || 'Chronological Holdout (Time-Ordered)'}
              </p>
              <p className="text-xs text-slate-500 mt-1">
                Strict temporal boundary ensures all training observations precede test observations with zero shuffling.
              </p>
            </div>
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-4">
              <p className="text-[11px] font-semibold uppercase text-emerald-700">Training Set</p>
              <p className="text-xl font-bold text-slate-900 mt-1">
                {splitInfo.train_size ?? '—'} periods ({splitInfo.train_ratio_pct ?? '—'}%)
              </p>
              <p className="text-xs text-slate-600 mt-1 font-mono">
                {splitInfo.train_start || '—'} → {splitInfo.train_end || '—'}
              </p>
            </div>
            <div className="rounded-xl border border-indigo-200 bg-indigo-50/40 p-4">
              <p className="text-[11px] font-semibold uppercase text-indigo-700">Holdout Test Set</p>
              <p className="text-xl font-bold text-slate-900 mt-1">
                {splitInfo.test_size ?? '—'} periods ({splitInfo.test_ratio_pct ?? '—'}%)
              </p>
              <p className="text-xs text-slate-600 mt-1 font-mono">
                {splitInfo.test_start || '—'} → {splitInfo.test_end || '—'}
              </p>
            </div>
          </div>

          {testDates.length > 0 && selectedRow && Array.isArray(selectedRow.predictions) && (
            <div className="rounded-xl border border-slate-200 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase">
                  <tr>
                    <th className="py-2.5 px-3">Test Date</th>
                    <th className="py-2.5 px-3 text-right">Actual Demand</th>
                    <th className="py-2.5 px-3 text-right">Predicted ({selectedRow.model_name})</th>
                    <th className="py-2.5 px-3 text-right">Abs Error</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {testDates.map((d, idx) => {
                    const actual = Number(testActuals[idx] ?? 0);
                    const pred = Number(selectedRow.predictions[idx] ?? 0);
                    return (
                      <tr key={d} className="hover:bg-slate-50">
                        <td className="py-2 px-3 font-mono text-slate-700">{d}</td>
                        <td className="py-2 px-3 text-right font-semibold text-slate-900">{actual.toFixed(1)}</td>
                        <td className="py-2 px-3 text-right font-semibold text-indigo-700">{pred.toFixed(1)}</td>
                        <td className="py-2 px-3 text-right font-mono text-slate-600">{Math.abs(actual - pred).toFixed(2)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Tab 3: Evaluation Metrics & Significance */}
      {activeTab === 'metrics' && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {(metricDefs.length > 0
            ? metricDefs
            : [
                { key: 'mae', name: 'MAE (Mean Absolute Error)', formula: 'mean(|y - y_hat|)', significance: 'Average unit forecast error in original units.' },
                { key: 'rmse', name: 'RMSE (Root Mean Squared Error)', formula: 'sqrt(mean((y - y_hat)^2))', significance: 'Penalizes large spikes; used for safety stock sizing.' },
                { key: 'mape', name: 'MAPE (%)', formula: 'mean(|y - y_hat| / y) * 100%', significance: 'Scale-independent relative percentage accuracy.' },
                { key: 'smape', name: 'sMAPE (%)', formula: 'mean(|y - y_hat| / ((|y|+|y_hat|)/2)) * 100%', significance: 'Symmetric percentage error bounded 0%-200%.' },
                { key: 'r2', name: 'R² (Explained Variance)', formula: '1 - SS_res / SS_tot', significance: 'Measures how well trend & seasonality explain demand variance.' },
              ]
          ).map((m) => {
            const val = metrics[m.key];
            const displayVal =
              val === undefined
                ? '—'
                : m.key === 'mape' || m.key === 'smape'
                ? `${Number(val).toFixed(1)}%`
                : Number(val).toFixed(3);
            return (
              <div key={m.key} className="rounded-xl border border-slate-200 bg-slate-50/50 p-4 flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-slate-900">{m.name}</span>
                    <span className="font-mono text-sm font-black text-indigo-700">{displayVal}</span>
                  </div>
                  <p className="font-mono text-[11px] text-slate-500 mt-1">{m.formula}</p>
                </div>
                <p className="text-xs text-slate-600 mt-2.5 leading-relaxed">{m.significance}</p>
              </div>
            );
          })}
        </div>
      )}

      {/* Tab 4: Model Selection Modes */}
      {activeTab === 'selection' && (
        <div className="space-y-4">
          <div className={`rounded-xl border p-4 ${(forecast.selection_strategy || 'auto') === 'auto' ? 'border-emerald-300 bg-emerald-50/50' : 'border-slate-200 bg-slate-50/40'}`}>
            <div className="flex items-center justify-between gap-2 mb-1">
              <h4 className="text-xs font-bold text-slate-900">
                Smart Auto Mode (Recommended Default — System Decides Automatically)
              </h4>
              <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-[10px] font-bold text-emerald-800">
                {(forecast.selection_strategy || 'auto') === 'auto' ? 'Active' : 'Available'}
              </span>
            </div>
            <p className="text-xs text-slate-600 leading-relaxed">
              The shopkeeper never has to guess an algorithm. On every forecast run, the system benchmarks all individual models, Average of All Models, and the Hybrid Model on the holdout test split and automatically picks whichever achieves the lowest prediction error (MAE / RMSE) for that specific product.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className={`rounded-xl border p-4 ${forecast.selection_strategy === 'average' ? 'border-indigo-400 bg-indigo-50/40' : 'border-slate-200 bg-slate-50/40'}`}>
              <div className="flex items-center justify-between mb-1">
                <h4 className="text-xs font-bold text-slate-900">1. Average of All Models</h4>
                {avgRow && (
                  <span className="font-mono text-xs font-bold text-violet-700">
                    MAE {Number(avgRow.mae).toFixed(2)}
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-600 leading-relaxed">
                Computes the equal arithmetic mean across all fitted models (Naive, Moving Average, SES, Holt-Winters, Ridge). Smooths out individual model variance.
              </p>
            </div>

            <div className={`rounded-xl border p-4 ${forecast.selection_strategy === 'best' ? 'border-indigo-400 bg-indigo-50/40' : 'border-slate-200 bg-slate-50/40'}`}>
              <div className="flex items-center justify-between mb-1">
                <h4 className="text-xs font-bold text-slate-900">2. Best of All Individual Models</h4>
                {bestBaseRow && (
                  <span className="font-mono text-xs font-bold text-amber-700">
                    MAE {Number(bestBaseRow.mae).toFixed(2)}
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-600 leading-relaxed">
                Ranks every candidate individual model on the chronological test split by MAE (tie-breaker RMSE) and selects the single top-performing champion, refitted on 100% of history.
              </p>
            </div>

            <div className={`rounded-xl border p-4 ${forecast.selection_strategy === 'hybrid' ? 'border-indigo-400 bg-indigo-50/40' : 'border-slate-200 bg-slate-50/40'}`}>
              <div className="flex items-center justify-between mb-1">
                <h4 className="text-xs font-bold text-slate-900">3. Hybrid Model (Stat + ML)</h4>
                {hybridRow && (
                  <span className="font-mono text-xs font-bold text-emerald-700">
                    MAE {Number(hybridRow.mae).toFixed(2)}
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-600 leading-relaxed">
                Blends Statistical trend/seasonality models (Holt-Winters, SES, MA) with Ridge ML (lags + exogenous factors) using inverse-MAE² weights derived from validation backtesting.
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
