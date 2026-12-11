import React, { useState, useEffect, useCallback } from 'react';
import { automationService } from '../../services/automationService';
import { productService } from '../../services/productService';
import {
  CalendarClock,
  Database,
  Sliders,
  Play,
  RefreshCw,
  Plus,
  Trash2,
  CheckCircle2,
  AlertCircle,
  Upload,
  History,
  Activity,
} from 'lucide-react';

const FREQUENCY_OPTIONS = [
  { value: 'monthly', label: 'Monthly (Every 30 Days)' },
  { value: 'quarterly', label: 'Quarterly (Every 90 Days)' },
  { value: 'half_yearly', label: 'Half-Yearly (Every 180 Days)' },
  { value: 'yearly', label: 'Yearly (Every 365 Days)' },
  { value: 'weekly', label: 'Weekly (Every 7 Days)' },
  { value: 'daily', label: 'Daily (Every 24 Hours)' },
];

const STRATEGY_OPTIONS = [
  { value: 'auto', label: 'Smart Auto (Recommended — System Picks Lowest Error Winner)' },
  { value: 'hybrid', label: 'Hybrid Model (Stat + ML Weighted)' },
  { value: 'best', label: 'Best of All Individual Models' },
  { value: 'average', label: 'Average of All Models (Ensemble)' },
];

export function AutomationPage() {
  const [activeTab, setActiveTab] = useState('schedules');
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  // Status & Data
  const [automationStatus, setAutomationStatus] = useState(null);
  const [datasetStatus, setDatasetStatus] = useState(null);
  const [schedules, setSchedules] = useState([]);
  const [runs, setRuns] = useState([]);
  const [factors, setFactors] = useState([]);
  const [products, setProducts] = useState([]);

  // Busy flags
  const [runningScheduleId, setRunningScheduleId] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  // New Schedule Form
  const [schedName, setSchedName] = useState('');
  const [schedFreq, setSchedFreq] = useState('monthly');
  const [schedStrategy, setSchedStrategy] = useState('auto');
  const [showAdvancedStrategy, setShowAdvancedStrategy] = useState(false);
  const [schedHorizon, setSchedHorizon] = useState(30);
  const [schedPlanningHorizon, setSchedPlanningHorizon] = useState(14);
  const [schedAutoRecs, setSchedAutoRecs] = useState(true);

  // External Factor Form
  const [factorDate, setFactorDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [factorProductId, setFactorProductId] = useState('');
  const [factorSeasonality, setFactorSeasonality] = useState('1.25');
  const [factorLabel, setFactorLabel] = useState('Festive');
  const [factorTrend, setFactorTrend] = useState('1.10');
  const [factorDiscount, setFactorDiscount] = useState('0');
  const [factorHoliday, setFactorHoliday] = useState(false);
  const [factorPromo, setFactorPromo] = useState(false);
  const [factorNotes, setFactorNotes] = useState('');

  // Sales CSV Import Form
  const [salesCsv, setSalesCsv] = useState('');
  const [adjustStockOnImport, setAdjustStockOnImport] = useState(false);

  const loadAll = useCallback(async () => {
    setIsLoading(true);
    setError('');
    try {
      const [autoSt, dsSt, scheds, runLogs, extFactors, prodData] = await Promise.all([
        automationService.getAutomationStatus(),
        automationService.getDatasetStatus(),
        automationService.listSchedules(),
        automationService.listRuns(20),
        automationService.listFactors(),
        productService.list({ page: 1, pageSize: 200 }),
      ]);
      setAutomationStatus(autoSt);
      setDatasetStatus(dsSt);
      setSchedules(scheds || []);
      setRuns(runLogs || []);
      setFactors(extFactors || []);
      setProducts(prodData?.items || []);
    } catch (err) {
      setError(err.message || 'Failed to load ML automation & dataset data.');
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleRunScheduleNow = async (sched) => {
    setRunningScheduleId(sched.id);
    setError('');
    setSuccess('');
    try {
      const res = await automationService.runScheduleNow(sched.id);
      setSuccess(
        `Completed "${sched.name}" (${res.frequency}): ${res.forecasts_updated} forecasts updated, ${res.recommendations_generated} restock recommendations refreshed (Avg MAE: ${res.avg_mae}).`
      );
      await loadAll();
    } catch (err) {
      setError(err.message || 'Failed to execute schedule.');
    } finally {
      setRunningScheduleId('');
    }
  };

  const handleToggleSchedule = async (sched) => {
    try {
      await automationService.updateSchedule(sched.id, { is_enabled: !sched.is_enabled });
      setSuccess(`Schedule "${sched.name}" ${!sched.is_enabled ? 'enabled' : 'paused'}.`);
      await loadAll();
    } catch (err) {
      setError(err.message || 'Failed to update schedule.');
    }
  };

  const handleCreateSchedule = async (e) => {
    e.preventDefault();
    if (!schedName.trim()) return;
    setIsSubmitting(true);
    setError('');
    try {
      await automationService.createSchedule({
        name: schedName.trim(),
        frequency: schedFreq,
        model_selection_strategy: schedStrategy,
        forecast_horizon_days: Number(schedHorizon),
        planning_horizon_days: Number(schedPlanningHorizon),
        auto_update_recommendations: schedAutoRecs,
        force_retrain: true,
        is_enabled: true,
      });
      setSchedName('');
      setSuccess('Automated periodic ML schedule created.');
      await loadAll();
    } catch (err) {
      setError(err.message || 'Could not create schedule.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDeleteSchedule = async (id) => {
    try {
      await automationService.deleteSchedule(id);
      setSuccess('Schedule removed.');
      await loadAll();
    } catch (err) {
      setError(err.message || 'Could not delete schedule.');
    }
  };

  const handleSaveFactor = async (e) => {
    e.preventDefault();
    setIsSubmitting(true);
    setError('');
    try {
      await automationService.upsertFactor({
        date: factorDate,
        product_id: factorProductId || null,
        seasonality_index: Number(factorSeasonality || 1.0),
        seasonality_label: factorLabel || 'Normal',
        trend_factor: Number(factorTrend || 1.0),
        discount_pct: Number(factorDiscount || 0),
        is_holiday: factorHoliday,
        is_promotion: factorPromo,
        notes: factorNotes || null,
      });
      setSuccess(`Saved seasonality/trend parameter for ${factorDate}.`);
      setFactorNotes('');
      await loadAll();
    } catch (err) {
      setError(err.message || 'Failed to save external parameter.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDeleteFactor = async (id) => {
    try {
      await automationService.deleteFactor(id);
      setSuccess('External parameter deleted.');
      await loadAll();
    } catch (err) {
      setError(err.message || 'Failed to delete parameter.');
    }
  };

  const handleImportSalesCsv = async (e) => {
    e.preventDefault();
    if (!salesCsv.trim()) return;
    setIsSubmitting(true);
    setError('');
    try {
      const res = await automationService.importSalesCsv({
        csvText: salesCsv,
        adjustStock: adjustStockOnImport,
        source: 'csv_manual_update',
      });
      setSuccess(res.message || `Imported ${res.inserted_records} sales records.`);
      setSalesCsv('');
      await loadAll();
    } catch (err) {
      setError(err.message || 'CSV import failed.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const loadSampleCsv = () => {
    const sampleSku = products[0]?.sku || 'SKU-001';
    const today = new Date().toISOString().slice(0, 10);
    setSalesCsv(
      `sale_date,product_sku,quantity,notes\n${today},${sampleSku},12,Frequent daily dataset sync`
    );
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between border-b border-slate-200/80 pb-5">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            ML Pipeline, Dataset &amp; Automation
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Frequent dataset updates, seasonality/trend parameters, and automated Monthly / Quarterly / Half-Yearly / Yearly ML runs.
          </p>
        </div>

        <button
          type="button"
          onClick={loadAll}
          disabled={isLoading}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 shadow-xs"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? 'animate-spin' : ''}`} />
          <span>Refresh Status</span>
        </button>
      </div>

      {/* Alerts */}
      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-3.5 flex items-center justify-between text-xs text-rose-800">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 text-rose-600 shrink-0" />
            <span>{error}</span>
          </div>
          <button onClick={() => setError('')} className="font-bold ml-4">✕</button>
        </div>
      )}
      {success && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3.5 flex items-center justify-between text-xs text-emerald-800">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
            <span>{success}</span>
          </div>
          <button onClick={() => setSuccess('')} className="font-bold ml-4">✕</button>
        </div>
      )}

      {/* KPI Summary */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-slate-400">
            <span className="text-xs font-medium text-slate-500">Dataset Records</span>
            <Database className="h-4 w-4" />
          </div>
          <p className="text-2xl font-bold text-slate-900 mt-2">
            {datasetStatus?.total_sales_orders ?? 0}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            Latest Sale: {datasetStatus?.latest_sale_date || 'N/A'}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-slate-400">
            <span className="text-xs font-medium text-slate-500">External Signals</span>
            <Sliders className="h-4 w-4" />
          </div>
          <p className="text-2xl font-bold text-indigo-700 mt-2">
            {datasetStatus?.external_factors_count ?? 0}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            Seasonality, trend &amp; promo entries
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-slate-400">
            <span className="text-xs font-medium text-slate-500">Active Periodic Schedules</span>
            <CalendarClock className="h-4 w-4" />
          </div>
          <p className="text-2xl font-bold text-slate-900 mt-2">
            {automationStatus?.active_schedules_count ?? 0}{' '}
            <span className="text-sm font-medium text-slate-400">
              / {automationStatus?.total_schedules_count ?? 0}
            </span>
          </p>
          <p className="text-xs text-slate-500 mt-1">
            Worker: {automationStatus?.worker_running ? 'Active (Auto-Polling)' : 'Ready'}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-slate-400">
            <span className="text-xs font-medium text-slate-500">Automated Runs Completed</span>
            <Activity className="h-4 w-4" />
          </div>
          <p className="text-2xl font-bold text-emerald-700 mt-2">
            {automationStatus?.total_runs_count ?? 0}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            Stale Forecasts: {datasetStatus?.stale_forecasts_count ?? 0}
          </p>
        </div>
      </div>

      {/* Navigation Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        {[
          { id: 'schedules', label: 'Periodic ML Schedules (Monthly / Quarterly / Half-Yearly / Yearly)', icon: CalendarClock },
          { id: 'factors', label: 'External Parameters (Seasonality & Trends)', icon: Sliders },
          { id: 'dataset', label: 'Frequent Dataset Updates (CSV Import)', icon: Upload },
        ].map((t) => {
          const Icon = t.icon;
          const active = activeTab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveTab(t.id)}
              className={`inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-xs font-semibold transition-colors ${
                active
                  ? 'bg-slate-900 text-white shadow-xs'
                  : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              <span>{t.label}</span>
            </button>
          );
        })}
      </div>

      {/* TAB 1: PERIODIC AUTOMATION SCHEDULES */}
      {activeTab === 'schedules' && (
        <div className="space-y-6">
          {/* Create Schedule Form */}
          <form onSubmit={handleCreateSchedule} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Plus className="h-4 w-4 text-indigo-600" />
              Create Automated ML Pipeline Schedule
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-end">
              <div className="lg:col-span-2">
                <label className="block text-[11px] font-semibold text-slate-600 mb-1">Schedule Name</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Monthly Full Catalog Retrain"
                  value={schedName}
                  onChange={(e) => setSchedName(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-600 mb-1">Cadence / Period</label>
                <select
                  value={schedFreq}
                  onChange={(e) => setSchedFreq(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-2.5 py-2 text-xs bg-white"
                >
                  {FREQUENCY_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>{o.label}</option>
                  ))}
                </select>
              </div>
              <button
                type="submit"
                disabled={isSubmitting}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                Add Schedule
              </button>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <div className="inline-flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50/70 px-2.5 py-1 text-[11px] font-medium text-emerald-900">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                <span>
                  {schedStrategy === 'auto'
                    ? 'Model Selection: Smart Auto (System benchmarks all models + Average + Hybrid and selects the winner automatically)'
                    : `Developer Override: ${STRATEGY_OPTIONS.find((o) => o.value === schedStrategy)?.label || schedStrategy}`}
                </span>
              </div>
              <button
                type="button"
                onClick={() => setShowAdvancedStrategy((prev) => !prev)}
                className="text-[11px] font-semibold text-slate-500 hover:text-slate-800"
              >
                {showAdvancedStrategy ? 'Hide Advanced Override' : 'Advanced / Developer Override'}
              </button>
            </div>
            {showAdvancedStrategy && (
              <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 flex flex-wrap items-center gap-3 text-xs">
                <span className="font-semibold text-slate-700">Manual Model Strategy:</span>
                <select
                  value={schedStrategy}
                  onChange={(e) => setSchedStrategy(e.target.value)}
                  className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs bg-white font-medium"
                >
                  {STRATEGY_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>{o.label}</option>
                  ))}
                </select>
                {schedStrategy !== 'auto' && (
                  <button
                    type="button"
                    onClick={() => setSchedStrategy('auto')}
                    className="text-xs font-semibold text-indigo-600 hover:text-indigo-800"
                  >
                    Reset to Smart Auto
                  </button>
                )}
              </div>
            )}
            <div className="flex flex-wrap items-center gap-4 text-xs text-slate-600">
              <label className="flex items-center gap-2">
                <span>Forecast Horizon (days):</span>
                <input
                  type="number"
                  min={7}
                  max={90}
                  value={schedHorizon}
                  onChange={(e) => setSchedHorizon(e.target.value)}
                  className="w-16 rounded border border-slate-200 px-2 py-1 text-xs"
                />
              </label>
              <label className="flex items-center gap-2">
                <span>Restock Review Window (days):</span>
                <input
                  type="number"
                  min={7}
                  max={90}
                  value={schedPlanningHorizon}
                  onChange={(e) => setSchedPlanningHorizon(e.target.value)}
                  className="w-16 rounded border border-slate-200 px-2 py-1 text-xs"
                />
              </label>
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={schedAutoRecs}
                  onChange={(e) => setSchedAutoRecs(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                />
                <span>Auto-Update Inventory Restock Recommendations</span>
              </label>
            </div>
          </form>

          {/* Schedules List */}
          <div className="rounded-2xl border border-slate-200 bg-white overflow-hidden shadow-xs">
            <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">Configured Automation Schedules</h3>
              <span className="text-[11px] text-slate-500">Runs Preprocessing → Split/Train → Model Selection → Inventory Formula</span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase">
                  <tr>
                    <th className="py-3 px-4">Schedule Name</th>
                    <th className="py-3 px-4">Period</th>
                    <th className="py-3 px-4">Selection Mode</th>
                    <th className="py-3 px-4">Next Run</th>
                    <th className="py-3 px-4">Last Status</th>
                    <th className="py-3 px-4">Enabled</th>
                    <th className="py-3 px-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {schedules.map((s) => (
                    <tr key={s.id} className="hover:bg-slate-50/70">
                      <td className="py-3 px-4 font-semibold text-slate-900">{s.name}</td>
                      <td className="py-3 px-4">
                        <span className="rounded-md bg-indigo-50 border border-indigo-200 px-2 py-0.5 font-semibold text-indigo-700 capitalize">
                          {s.frequency.replace('_', '-')}
                        </span>
                      </td>
                      <td className="py-3 px-4 font-mono text-slate-700">
                        {s.model_selection_strategy === 'auto' ? (
                          <span className="rounded bg-emerald-50 border border-emerald-200 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                            AUTO (System Decides)
                          </span>
                        ) : (
                          <span className="uppercase">{s.model_selection_strategy}</span>
                        )}
                      </td>
                      <td className="py-3 px-4 text-slate-600">
                        {s.next_run_at ? new Date(s.next_run_at).toLocaleDateString() : 'Paused'}
                      </td>
                      <td className="py-3 px-4">
                        <span className={`rounded-full px-2 py-0.5 font-semibold ${
                          s.last_run_status === 'success'
                            ? 'bg-emerald-50 text-emerald-700'
                            : s.last_run_status === 'failed'
                            ? 'bg-rose-50 text-rose-700'
                            : 'bg-slate-100 text-slate-600'
                        }`}>
                          {s.last_run_status || 'scheduled'}
                        </span>
                      </td>
                      <td className="py-3 px-4">
                        <button
                          type="button"
                          onClick={() => handleToggleSchedule(s)}
                          className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                            s.is_enabled ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-200 text-slate-600'
                          }`}
                        >
                          {s.is_enabled ? 'Active' : 'Paused'}
                        </button>
                      </td>
                      <td className="py-3 px-4 text-right space-x-2 whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() => handleRunScheduleNow(s)}
                          disabled={runningScheduleId === s.id}
                          className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
                        >
                          <Play className="h-3 w-3" />
                          <span>{runningScheduleId === s.id ? 'Running...' : 'Run Now'}</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteSchedule(s.id)}
                          className="inline-flex items-center rounded-lg border border-rose-200 p-1 text-rose-600 hover:bg-rose-50"
                          title="Delete schedule"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Automation Execution History */}
          <div className="rounded-2xl border border-slate-200 bg-white overflow-hidden shadow-xs">
            <div className="px-5 py-4 border-b border-slate-100 flex items-center gap-2">
              <History className="h-4 w-4 text-slate-500" />
              <h3 className="text-sm font-bold text-slate-900">Automated Pipeline Execution Log</h3>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase">
                  <tr>
                    <th className="py-3 px-4">Executed At</th>
                    <th className="py-3 px-4">Schedule</th>
                    <th className="py-3 px-4">Period / Mode</th>
                    <th className="py-3 px-4 text-right">Forecasts</th>
                    <th className="py-3 px-4 text-right">Restocks</th>
                    <th className="py-3 px-4 text-right">Avg MAE</th>
                    <th className="py-3 px-4 text-right">Duration</th>
                    <th className="py-3 px-4">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {runs.length === 0 ? (
                    <tr>
                      <td colSpan="8" className="py-8 text-center text-slate-400">
                        No automated runs executed yet. Click &ldquo;Run Now&rdquo; on any schedule above to trigger the full ML pipeline.
                      </td>
                    </tr>
                  ) : (
                    runs.map((r) => (
                      <tr key={r.id} className="hover:bg-slate-50">
                        <td className="py-3 px-4 font-mono text-slate-600">
                          {new Date(r.executed_at).toLocaleString()}
                        </td>
                        <td className="py-3 px-4 font-semibold text-slate-900">{r.schedule_name}</td>
                        <td className="py-3 px-4 uppercase text-slate-600">
                          {r.frequency.replace('_', '-')} • {r.model_selection_strategy}
                        </td>
                        <td className="py-3 px-4 text-right font-semibold">{r.forecasts_updated}</td>
                        <td className="py-3 px-4 text-right font-semibold">{r.recommendations_generated}</td>
                        <td className="py-3 px-4 text-right font-mono">{Number(r.avg_mae).toFixed(2)}</td>
                        <td className="py-3 px-4 text-right font-mono">{Number(r.duration_seconds).toFixed(2)}s</td>
                        <td className="py-3 px-4">
                          <span className={`rounded-full px-2 py-0.5 font-semibold ${
                            r.status === 'success' ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-700'
                          }`}>
                            {r.status}
                          </span>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: EXTERNAL PARAMETERS (SEASONALITY, TRENDS, PROMOTIONS, HOLIDAYS) */}
      {activeTab === 'factors' && (
        <div className="space-y-6">
          <form onSubmit={handleSaveFactor} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
            <h3 className="text-sm font-bold text-slate-900">
              Add / Update Seasonality, Trend &amp; Event Parameters
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <div>
                <label className="block text-[11px] font-semibold text-slate-600 mb-1">Date</label>
                <input
                  type="date"
                  required
                  value={factorDate}
                  onChange={(e) => setFactorDate(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-600 mb-1">Scope (Product or Store-Wide)</label>
                <select
                  value={factorProductId}
                  onChange={(e) => setFactorProductId(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-2.5 py-2 text-xs bg-white"
                >
                  <option value="">All Products (Store-Wide)</option>
                  {products.map((p) => (
                    <option key={p.id} value={p.id}>{p.name} ({p.sku})</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-600 mb-1">Seasonality Index (e.g. 1.25)</label>
                <input
                  type="number"
                  step="0.05"
                  min="0.1"
                  max="5.0"
                  value={factorSeasonality}
                  onChange={(e) => setFactorSeasonality(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-600 mb-1">Trend Factor (e.g. 1.10)</label>
                <input
                  type="number"
                  step="0.05"
                  min="0.1"
                  max="5.0"
                  value={factorTrend}
                  onChange={(e) => setFactorTrend(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-600 mb-1">Season Label</label>
                <input
                  type="text"
                  placeholder="Festive / Summer / Winter"
                  value={factorLabel}
                  onChange={(e) => setFactorLabel(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-600 mb-1">Discount %</label>
                <input
                  type="number"
                  min="0"
                  max="90"
                  value={factorDiscount}
                  onChange={(e) => setFactorDiscount(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                />
              </div>
              <div className="flex items-center gap-4 pt-4">
                <label className="flex items-center gap-1.5 text-xs text-slate-700">
                  <input type="checkbox" checked={factorHoliday} onChange={(e) => setFactorHoliday(e.target.checked)} />
                  <span>Holiday</span>
                </label>
                <label className="flex items-center gap-1.5 text-xs text-slate-700">
                  <input type="checkbox" checked={factorPromo} onChange={(e) => setFactorPromo(e.target.checked)} />
                  <span>Promotion</span>
                </label>
              </div>
              <div className="flex items-end">
                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="w-full rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                >
                  Save External Parameter
                </button>
              </div>
            </div>
          </form>

          <div className="rounded-2xl border border-slate-200 bg-white overflow-hidden shadow-xs">
            <div className="px-5 py-4 border-b border-slate-100">
              <h3 className="text-sm font-bold text-slate-900">Active External Seasonality &amp; Trend Signals</h3>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase">
                  <tr>
                    <th className="py-3 px-4">Date</th>
                    <th className="py-3 px-4">Scope</th>
                    <th className="py-3 px-4">Seasonality</th>
                    <th className="py-3 px-4">Trend</th>
                    <th className="py-3 px-4">Flags</th>
                    <th className="py-3 px-4 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {factors.length === 0 ? (
                    <tr>
                      <td colSpan="6" className="py-8 text-center text-slate-400">
                        No external factors saved yet. Add seasonality or trend signals above to incorporate them into ML training &amp; forecasts.
                      </td>
                    </tr>
                  ) : (
                    factors.map((f) => (
                      <tr key={f.id} className="hover:bg-slate-50">
                        <td className="py-3 px-4 font-mono font-semibold text-slate-800">{f.date}</td>
                        <td className="py-3 px-4 text-slate-700">{f.product_name}</td>
                        <td className="py-3 px-4">
                          <span className="font-mono font-bold text-indigo-700">{f.seasonality_index}x</span>{' '}
                          <span className="text-slate-500">({f.seasonality_label})</span>
                        </td>
                        <td className="py-3 px-4 font-mono font-bold text-slate-800">{f.trend_factor}x</td>
                        <td className="py-3 px-4 space-x-1">
                          {f.is_holiday && <span className="rounded bg-amber-50 border border-amber-200 px-1.5 py-0.5 text-[10px] text-amber-700">Holiday</span>}
                          {f.is_promotion && <span className="rounded bg-emerald-50 border border-emerald-200 px-1.5 py-0.5 text-[10px] text-emerald-700">Promo ({f.discount_pct}%)</span>}
                        </td>
                        <td className="py-3 px-4 text-right">
                          <button
                            type="button"
                            onClick={() => handleDeleteFactor(f.id)}
                            className="rounded p-1 text-rose-600 hover:bg-rose-50"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: FREQUENT DATASET UPDATES (CSV IMPORT) */}
      {activeTab === 'dataset' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <form onSubmit={handleImportSalesCsv} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">Bulk Sales Dataset Update (CSV)</h3>
              <button
                type="button"
                onClick={loadSampleCsv}
                className="text-xs font-semibold text-indigo-600 hover:text-indigo-800"
              >
                Load Sample CSV
              </button>
            </div>
            <p className="text-xs text-slate-500">
              Columns: <code className="bg-slate-100 px-1 rounded">sale_date,product_sku,quantity,unit_price,notes</code>.
              New records automatically invalidate stale forecast caches.
            </p>
            <textarea
              rows={7}
              required
              placeholder="sale_date,product_sku,quantity,notes"
              value={salesCsv}
              onChange={(e) => setSalesCsv(e.target.value)}
              className="w-full rounded-xl border border-slate-200 p-3 font-mono text-xs text-slate-800 focus:border-indigo-500 focus:outline-none"
            />
            <div className="flex items-center justify-between">
              <label className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={adjustStockOnImport}
                  onChange={(e) => setAdjustStockOnImport(e.target.checked)}
                />
                <span>Also deduct current stock on import</span>
              </label>
              <button
                type="submit"
                disabled={isSubmitting}
                className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
              >
                <Upload className="h-3.5 w-3.5" />
                <span>Ingest Sales Dataset</span>
              </button>
            </div>
          </form>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
            <h3 className="text-sm font-bold text-slate-900">Recent Dataset Updates</h3>
            <div className="space-y-2 max-h-72 overflow-y-auto">
              {(datasetStatus?.recent_updates || []).length === 0 ? (
                <p className="text-xs text-slate-400 py-6 text-center">No bulk dataset updates logged yet.</p>
              ) : (
                datasetStatus.recent_updates.map((u) => (
                  <div key={u.id} className="rounded-xl border border-slate-100 bg-slate-50/70 p-3 text-xs">
                    <div className="flex items-center justify-between font-semibold text-slate-800">
                      <span className="uppercase">{u.update_type}</span>
                      <span className="font-mono text-[11px] text-slate-500">
                        {u.updated_at ? new Date(u.updated_at).toLocaleString() : ''}
                      </span>
                    </div>
                    <p className="text-slate-600 mt-1">{u.notes}</p>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
