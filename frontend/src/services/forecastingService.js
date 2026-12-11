import { api } from './api';

export const forecastingService = {
  /**
   * Retrieves active products list with forecast metadata for the selector.
   */
  async getProductsOverview() {
    return api.get(`${api.versionPath}/forecasting/products`);
  },

  /**
   * Retrieves latest persisted forecast without retraining (fast sub-10ms response).
   */
  async getLatestForecast(productId) {
    if (!productId) return null;
    return api.get(`${api.versionPath}/forecasting/latest/${productId}`);
  },

  /**
   * Triggers forecast generation / backtesting for a product.
   */
  async generateForecast({
    productId,
    horizon = 7,
    modelPreference = 'best',
    forceRetrain = false,
    save = true,
    seasonalityIndex = null,
    trendFactor = null,
    isPromotion = null,
    isHoliday = null,
    discountPct = null,
  }) {
    const payload = {
      product_id: productId,
      horizon: Number(horizon),
      model_preference: modelPreference,
      force_retrain: Boolean(forceRetrain),
      save: Boolean(save),
    };
    if (seasonalityIndex !== null && seasonalityIndex !== '') {
      payload.seasonality_index = Number(seasonalityIndex);
    }
    if (trendFactor !== null && trendFactor !== '') {
      payload.trend_factor = Number(trendFactor);
    }
    if (isPromotion !== null) {
      payload.is_promotion = Boolean(isPromotion);
    }
    if (isHoliday !== null) {
      payload.is_holiday = Boolean(isHoliday);
    }
    if (discountPct !== null && discountPct !== '') {
      payload.discount_pct = Number(discountPct);
    }
    return api.post(`${api.versionPath}/forecasting/generate`, payload);
  },

  /**
   * Triggers batch scheduled forecasting across active catalog products.
   */
  async runBatchForecast({
    horizon = 7,
    modelPreference = 'best',
    forceRetrain = false,
    maxProducts = 50,
  } = {}) {
    return api.post(`${api.versionPath}/forecasting/batch`, {
      horizon: Number(horizon),
      model_preference: modelPreference,
      force_retrain: Boolean(forceRetrain),
      max_products: Number(maxProducts),
    });
  },

  /**
   * Extracts historical preprocessed time-series dataset.
   */
  async getDataset({ productId = null, freq = 'D', limit = 1000 } = {}) {
    const params = new URLSearchParams();
    if (productId) params.append('product_id', productId);
    if (freq) params.append('freq', freq);
    if (limit) params.append('limit', limit);
    return api.get(`${api.versionPath}/forecasting/dataset?${params.toString()}`);
  },
};
