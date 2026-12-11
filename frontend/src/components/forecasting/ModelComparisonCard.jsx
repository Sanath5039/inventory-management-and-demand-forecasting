import React from 'react';
import {
  Trophy,
  HelpCircle,
  Cpu,
  Layers,
  Scale,
} from 'lucide-react';

const TYPE_LABELS = {
  ml: { text: 'ML (Exogenous)', cls: 'bg-sky-50 text-sky-700 border-sky-200' },
  statistical: { text: 'Statistical', cls: 'bg-slate-100 text-slate-600 border-slate-200' },
  ensemble_average: { text: 'Avg Ensemble', cls: 'bg-violet-50 text-violet-700 border-violet-200' },
  ensemble_hybrid: { text: 'Hybrid Stat+ML', cls: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
};

export function ModelComparisonCard({
  modelComparison = [],
  championModel = '',
  selectionStrategy = 'auto',
  autoDecisionReason = '',
  modelWeights = {},
}) {
  if (!modelComparison || modelComparison.length === 0) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 mb-2">
          <Cpu className="h-4 w-4 text-indigo-600" />
          Model Evaluation Pipeline
        </h3>
        <p className="text-xs text-slate-500">
          Model backtesting is skipped or using single baseline fallback due to sparse historical records.
        </p>
      </div>
    );
  }

  const weightEntries = Object.entries(modelWeights || {});

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 mb-4">
        <div>
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Trophy className="h-4 w-4 text-amber-500" />
            Time-Aware Model Backtest & Selection Leaderboard
          </h3>
          <p className="text-xs text-slate-500 mt-0.5">
            Evaluated on a strict chronological holdout split. Mode:{' '}
            <strong className="text-slate-700 uppercase">
              {selectionStrategy === 'auto' ? 'Auto (System Selected Winner)' : selectionStrategy}
            </strong>
            .
          </p>
        </div>

        <span className="self-start sm:self-auto rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-semibold text-slate-600">
          {modelComparison.length} Models / Ensembles Tested
        </span>
      </div>

      {autoDecisionReason && (
        <div className="mb-4 rounded-xl border border-emerald-200/80 bg-emerald-50/60 px-3.5 py-2.5 text-xs text-emerald-900">
          <strong className="font-semibold">Automated Selection Decision: </strong>
          <span>{autoDecisionReason}</span>
        </div>
      )}

      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b border-slate-200 bg-slate-50/80 text-xs uppercase tracking-wider text-slate-500 font-semibold">
              <th className="py-3 px-3">Candidate Model</th>
              <th className="py-3 px-3">Family</th>
              <th className="py-3 px-3">Status</th>
              <th className="py-3 px-3 text-right">MAE</th>
              <th className="py-3 px-3 text-right">RMSE</th>
              <th className="py-3 px-3 text-right">MAPE</th>
              <th className="py-3 px-3 text-right">sMAPE</th>
              <th className="py-3 px-3 text-right">R²</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {modelComparison.map((model) => {
              const isSelected = model.is_selected || model.model_name === championModel;
              const typeMeta = TYPE_LABELS[model.model_type] || TYPE_LABELS.statistical;
              return (
                <tr
                  key={model.model_name}
                  className={`transition-colors ${
                    isSelected ? 'bg-indigo-50/50 font-medium' : 'hover:bg-slate-50/60'
                  }`}
                >
                  <td className="py-3 px-3">
                    <div className="flex items-center gap-2">
                      <span
                        className={`h-2.5 w-2.5 shrink-0 rounded-full ${
                          isSelected ? 'bg-indigo-600 ring-2 ring-indigo-200' : 'bg-slate-300'
                        }`}
                      />
                      <span className={`text-xs sm:text-sm font-semibold ${isSelected ? 'text-indigo-950 font-bold' : 'text-slate-800'}`}>
                        {model.model_name}
                      </span>
                    </div>
                  </td>

                  <td className="py-3 px-3">
                    <span className={`inline-block rounded-md border px-2 py-0.5 text-[10px] font-semibold ${typeMeta.cls}`}>
                      {typeMeta.text}
                    </span>
                  </td>

                  <td className="py-3 px-3">
                    {isSelected ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-indigo-100/90 px-2.5 py-0.5 text-[11px] font-bold text-indigo-700">
                        <Trophy className="h-3 w-3 text-amber-500" />
                        Active
                      </span>
                    ) : (
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-500">
                        Evaluated
                      </span>
                    )}
                  </td>

                  <td className="py-3 px-3 text-right font-mono font-semibold text-xs text-slate-800">
                    {Number(model.mae) >= 9000 ? 'N/A' : Number(model.mae).toFixed(2)}
                  </td>
                  <td className="py-3 px-3 text-right font-mono font-semibold text-xs text-slate-800">
                    {Number(model.rmse) >= 9000 ? 'N/A' : Number(model.rmse).toFixed(2)}
                  </td>
                  <td className="py-3 px-3 text-right font-mono font-semibold text-xs text-slate-800">
                    {Number(model.mape) >= 900 ? 'N/A' : `${Number(model.mape).toFixed(1)}%`}
                  </td>
                  <td className="py-3 px-3 text-right font-mono font-semibold text-xs text-slate-800">
                    {Number(model.smape) >= 200 ? 'N/A' : `${Number(model.smape).toFixed(1)}%`}
                  </td>
                  <td className="py-3 px-3 text-right font-mono font-semibold text-xs text-slate-800">
                    {model.r2 !== undefined ? Number(model.r2).toFixed(2) : '0.00'}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Show Active Ensemble / Hybrid Component Weights */}
      {weightEntries.length > 1 && (
        <div className="mt-4 rounded-xl border border-indigo-100 bg-indigo-50/40 p-3">
          <div className="flex items-center gap-1.5 text-[11px] font-bold text-indigo-900 mb-2">
            <Scale className="h-3.5 w-3.5 text-indigo-600" />
            <span>Active Ensemble Component Weights</span>
          </div>
          <div className="flex flex-wrap gap-2">
            {weightEntries.map(([name, w]) => (
              <span
                key={name}
                className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200/70 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700"
              >
                <span className="truncate max-w-[180px]">{name}</span>
                <strong className="text-indigo-700 font-mono">{(Number(w) * 100).toFixed(1)}%</strong>
              </span>
            ))}
          </div>
        </div>
      )}

      <div className="mt-4 pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-3 text-[11px] text-slate-400">
        <div className="flex items-center gap-1">
          <HelpCircle className="h-3.5 w-3.5 text-slate-400" />
          <span>Lower MAE / RMSE / MAPE and higher R² indicate stronger generalization on unseen test periods.</span>
        </div>
        <span>Strict chronological split (zero future leakage)</span>
      </div>
    </div>
  );
}
