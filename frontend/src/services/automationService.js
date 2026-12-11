import { api } from './api';

export const automationService = {
  // Dataset Freshness & Bulk Ingestion
  async getDatasetStatus() {
    return api.get(`${api.versionPath}/dataset/status`);
  },

  async importSalesCsv({ csvText, adjustStock = false, source = 'csv_upload' }) {
    return api.post(`${api.versionPath}/dataset/sales/import-csv`, {
      csv_text: csvText,
      adjust_stock: Boolean(adjustStock),
      source,
    });
  },

  async importSalesJson({ records, adjustStock = false, source = 'json_upload' }) {
    return api.post(`${api.versionPath}/dataset/sales/import`, {
      records,
      adjust_stock: Boolean(adjustStock),
      source,
    });
  },

  // External Parameters (Seasonality, Trends, Holidays, Promotions)
  async listFactors({ productId = null, startDate = null, endDate = null } = {}) {
    const params = new URLSearchParams();
    if (productId) params.append('product_id', productId);
    if (startDate) params.append('start_date', startDate);
    if (endDate) params.append('end_date', endDate);
    const qs = params.toString();
    return api.get(`${api.versionPath}/dataset/factors${qs ? `?${qs}` : ''}`);
  },

  async upsertFactor(factor) {
    return api.post(`${api.versionPath}/dataset/factors`, factor);
  },

  async importFactorsCsv(csvText) {
    return api.post(`${api.versionPath}/dataset/factors/import-csv`, {
      csv_text: csvText,
    });
  },

  async deleteFactor(factorId) {
    return api.delete(`${api.versionPath}/dataset/factors/${factorId}`);
  },

  // Automated ML Periodic Schedules (Monthly, Quarterly, Half-Yearly, Yearly)
  async getAutomationStatus() {
    return api.get(`${api.versionPath}/automation/status`);
  },

  async listSchedules() {
    return api.get(`${api.versionPath}/automation/schedules`);
  },

  async createSchedule(payload) {
    return api.post(`${api.versionPath}/automation/schedules`, payload);
  },

  async updateSchedule(scheduleId, payload) {
    return api.patch(`${api.versionPath}/automation/schedules/${scheduleId}`, payload);
  },

  async deleteSchedule(scheduleId) {
    return api.delete(`${api.versionPath}/automation/schedules/${scheduleId}`);
  },

  async runScheduleNow(scheduleId) {
    return api.post(`${api.versionPath}/automation/schedules/${scheduleId}/run`, {});
  },

  async listRuns(limit = 25) {
    return api.get(`${api.versionPath}/automation/runs?limit=${limit}`);
  },
};
