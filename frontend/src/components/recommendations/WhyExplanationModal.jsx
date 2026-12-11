import React from 'react';
import { Modal } from '../common/Modal';
import { HelpCircle } from 'lucide-react';

const RISK_BADGES = {
  critical: 'bg-rose-50 text-rose-700 border-rose-200',
  high: 'bg-amber-50 text-amber-700 border-amber-200',
  medium: 'bg-slate-100 text-slate-700 border-slate-200',
  low: 'bg-slate-50 text-slate-600 border-slate-200',
};

export function WhyExplanationModal({ isOpen, onClose, recommendation }) {
  if (!recommendation) return null;

  const currentStock = recommendation.current_stock ?? 0;
  const incomingStock = recommendation.incoming_stock ?? 0;
  const forecastDemand = Math.round((recommendation.forecast_demand ?? 0) * 10) / 10;
  const safetyStock = recommendation.safety_stock ?? 0;
  const recommendedOrder = recommendation.suggested_order_quantity ?? 0;
  const urgency = recommendation.urgency || 'medium';
  const fb = recommendation.formula_breakdown || {};

  // Math calculation string
  // (Forecast + Safety Stock) - (Current Stock + Incoming Stock)
  const grossReq = forecastDemand + safetyStock;
  const pipeline = currentStock + incomingStock;
  const netShortfall = Math.max(0, Math.ceil(grossReq - pipeline));

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title="Inventory Management Formula & Restock Calculation"
      maxWidth="max-w-xl"
    >
      <div className="space-y-5 text-sm">
        {/* Product Summary Header */}
        <div className="flex items-start justify-between pb-3 border-b border-slate-100">
          <div>
            <h4 className="text-base font-semibold text-slate-900">
              {recommendation.product_name}
            </h4>
            <div className="text-xs text-slate-500 font-mono mt-0.5">
              SKU: {recommendation.product_sku}
              {recommendation.category_name ? ` • ${recommendation.category_name}` : ''}
              {fb.model_used ? ` • Model: ${fb.model_used}` : ''}
            </div>
          </div>
          <span
            className={`rounded-md border px-2 py-0.5 text-xs font-medium capitalize ${
              RISK_BADGES[urgency] || RISK_BADGES.medium
            }`}
          >
            {urgency} risk
          </span>
        </div>

        {/* Input Variables */}
        <div>
          <h5 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
            Inventory &amp; Demand Inputs
          </h5>
          <div className="rounded-lg border border-slate-200 bg-slate-50/50 p-3.5 grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-600">Current stock:</span>
              <span className="font-semibold text-slate-900">{currentStock} units</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-600">Incoming stock (open POs):</span>
              <span className="font-semibold text-slate-900">{incomingStock} units</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-600">Forecast demand ({fb.planning_window_days || 21}d):</span>
              <span className="font-semibold text-slate-900">{forecastDemand} units</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-600">Configured safety stock:</span>
              <span className="font-semibold text-slate-900">{safetyStock} units</span>
            </div>
            {fb.avg_daily_demand !== undefined && (
              <div className="flex items-center justify-between">
                <span className="text-slate-600">Avg daily demand:</span>
                <span className="font-semibold text-slate-900">{fb.avg_daily_demand} u/day</span>
              </div>
            )}
            {fb.lead_time_demand !== undefined && (
              <div className="flex items-center justify-between">
                <span className="text-slate-600">Lead-time demand ({fb.lead_time_days || recommendation.lead_time_days}d):</span>
                <span className="font-semibold text-slate-900">{fb.lead_time_demand} units</span>
              </div>
            )}
            {fb.reorder_point_calculated !== undefined && (
              <div className="flex items-center justify-between">
                <span className="text-slate-600">Reorder Point (ROP):</span>
                <span className="font-semibold text-indigo-700">{fb.reorder_point_calculated} units</span>
              </div>
            )}
            {fb.dynamic_safety_stock !== undefined && (
              <div className="flex items-center justify-between">
                <span className="text-slate-600">95% Z-Safety Buffer:</span>
                <span className="font-semibold text-slate-900">{fb.dynamic_safety_stock} units</span>
              </div>
            )}
            {fb.eoq_estimate !== undefined && fb.eoq_estimate > 0 && (
              <div className="flex items-center justify-between">
                <span className="text-slate-600">EOQ Reference Batch:</span>
                <span className="font-semibold text-slate-900">{fb.eoq_estimate} units</span>
              </div>
            )}
            {fb.days_of_supply_runway !== undefined && (
              <div className="flex items-center justify-between">
                <span className="text-slate-600">Stock Runway:</span>
                <span className="font-semibold text-slate-900">{fb.days_of_supply_runway} days</span>
              </div>
            )}
          </div>
        </div>

        {/* Transparent Formula Calculation */}
        <div>
          <h5 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
            Replenishment Decision Formula
          </h5>
          <div className="rounded-lg border border-slate-200 bg-white p-3.5 font-mono text-xs text-slate-700 space-y-1.5">
            <div className="text-slate-500">
              Order = max(0, ceil((Forecast Demand + Safety Stock) - (Current Stock + Incoming POs)))
            </div>
            <div className="pt-1.5 border-t border-slate-100 text-slate-900 font-semibold text-sm">
              ({forecastDemand} + {safetyStock}) - ({currentStock} + {incomingStock}) = {netShortfall} units
            </div>
          </div>
        </div>

        {/* Recommended Quantity */}
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 flex items-center justify-between">
          <div>
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Recommended Order
            </span>
            <div className="text-2xl font-bold text-slate-900 mt-0.5">
              {recommendedOrder} <span className="text-sm font-normal text-slate-500">units</span>
            </div>
          </div>
          <div className="text-right text-xs">
            <span className="text-slate-500">Estimated Cost:</span>
            <div className="text-base font-semibold text-slate-900 mt-0.5">
              ₹{(recommendation.estimated_cost ?? 0).toFixed(2)}
            </div>
          </div>
        </div>

        {/* Business Reason */}
        {recommendation.reason && (
          <div>
            <h5 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
              Reason
            </h5>
            <p className="text-sm text-slate-700 leading-relaxed">
              {recommendation.reason}
            </p>
          </div>
        )}

        {/* Footer */}
        <div className="flex justify-end pt-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-200 bg-white px-4 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 transition-colors"
          >
            Close
          </button>
        </div>
      </div>
    </Modal>
  );
}
