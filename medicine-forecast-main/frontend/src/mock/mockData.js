export const MOCK_USER_OWNER = {
  user_id: 1,
  username: "owner",
  full_name: "Dr. Ananya Sharma",
  role: "owner",
  is_active: true,
};

export const MOCK_USER_STAFF = {
  user_id: 2,
  username: "staff",
  full_name: "Ravi Kumar",
  role: "staff",
  is_active: true,
};

export const MOCK_MEDICINES = [
  { medicine_id: 1, name: "Acetic acid NSAIDs (M01AB)", category: "anti-inflammatory", atc_code: "M01AB", unit: "pack", lead_time_days: 3, shelf_life_days: 730, cold_chain: 0, return_eligible: true, cost_price: 65, selling_price: 98, supplier_id: 1, total_unexpired_stock: 204 },
  { medicine_id: 4, name: "Paracetamol-type analgesics (N02BE)", category: "analgesic", atc_code: "N02BE", unit: "pack", lead_time_days: 3, shelf_life_days: 730, cold_chain: 0, return_eligible: true, cost_price: 25, selling_price: 42, supplier_id: 1, total_unexpired_stock: 516 },
  { medicine_id: 7, name: "Obstructive airway disease drugs (R03)", category: "respiratory", atc_code: "R03", unit: "pack", lead_time_days: 3, shelf_life_days: 540, cold_chain: 0, return_eligible: true, cost_price: 140, selling_price: 210, supplier_id: 2, total_unexpired_stock: 7 },
  { medicine_id: 9, name: "Amoxicillin 500mg Caps", category: "antibiotic", atc_code: "J01CA04", unit: "strip", lead_time_days: 3, shelf_life_days: 730, cold_chain: 0, return_eligible: true, cost_price: 62, selling_price: 95, supplier_id: 1, total_unexpired_stock: 84 },
  { medicine_id: 10, name: "Azithromycin 500mg Tabs", category: "antibiotic", atc_code: "J01FA10", unit: "strip", lead_time_days: 3, shelf_life_days: 730, cold_chain: 0, return_eligible: true, cost_price: 78, selling_price: 118, supplier_id: 2, total_unexpired_stock: 7 },
  { medicine_id: 19, name: "Insulin Glargine Pen", category: "diabetes", atc_code: "A10AE04", unit: "pen", lead_time_days: 5, shelf_life_days: 365, cold_chain: 1, return_eligible: false, cost_price: 420, selling_price: 560, supplier_id: 3, total_unexpired_stock: 46 },
];

export const MOCK_SUPPLIERS = [
  {
    supplier_id: 1,
    name: "Shakthi Life Lines",
    contact_person: null,
    phone: "0824-2211758, +91-9844670655",
    email: null,
    address: "#25-2-93/1-7, Opp. Taj Cycle, Kankanady Bypass Road, Kankanady, Mangaluru, Karnataka 575002",
    lead_time_days: 2,
    accepts_expired_returns: true,
    return_window_days: 60,
  },
  {
    supplier_id: 2,
    name: "Radha Medicals (Kankanady Branch)",
    contact_person: null,
    phone: "0824-4288801, +91-9743958885",
    email: null,
    address: "Upper Ground Floor, Essel Wilcon, Father Muller's Road, Bendoorwell, Kankanady, Mangaluru, Karnataka 575002",
    lead_time_days: 2,
    accepts_expired_returns: false,
    return_window_days: 0,
  },
  {
    supplier_id: 3,
    name: "Soorya Life Care",
    contact_person: null,
    phone: "0824-4268484, +91-9448505758",
    email: null,
    address: "No. 4, Ground Floor, D.No. 16-3-202, Impala Building, Kankanady, Mangaluru, Karnataka 575002",
    lead_time_days: 3,
    accepts_expired_returns: true,
    return_window_days: 30,
  },
];

export const MOCK_DASHBOARD = {
  kpis: {
    total_medicines: 20,
    total_unexpired_units: 1894,
    reorder_needed_count: 5,
    sales_units_7d: 612,
    sales_revenue_7d: 48620,
  },
  profit_impact: {
    stock_expiring_90d_value: 18450,
    expired_and_returned_this_month_value: 2030,
    expired_and_returned_by_month: [
      { month: "2026-11", returned_value: 1150, disposed_value: 420, expired_on_shelf_value: 350, total_value: 1920 },
      { month: "2026-12", returned_value: 1680, disposed_value: 0, expired_on_shelf_value: 350, total_value: 2030 },
    ],
    current_total_stock_value: 112840,
  },
  expiry_risk: { red: 3, amber: 4, yellow: 3, expired: 1, ok: 28 },
  replenishment_list: [
    { recommendation_id: 1, medicine_id: 7, medicine_name: "Obstructive airway disease drugs (R03)", stock_position: 7, reorder_point: 52.4, suggested_order_qty: 168, days_of_cover: 0.7, status: "pending" },
    { recommendation_id: 2, medicine_id: 10, medicine_name: "Azithromycin 500mg Tabs", stock_position: 7, reorder_point: 41.2, suggested_order_qty: 112, days_of_cover: 1.2, status: "pending" },
  ],
  model_score: {
    model_version: "v20261217-134825",
    trained_through: "2019-10-08",
    champion_per_class: { erratic: "ma28", intermittent: "sba", smooth: "sba" },
    best_validation_wape_7d: 0.199,
    best_validation_model: "sba",
  },
  top_10_percent: {
    total_medicines: 20,
    top_count: 2,
    window_days: 30,
    total_units_all: 2140,
    items: [
      { rank: 1, medicine_id: 4, medicine_name: "Paracetamol-type analgesics (N02BE)", atc_code: "N02BE", units_sold: 1110, revenue: 46620, share_pct: 51.9 },
      { rank: 2, medicine_id: 5, medicine_name: "Anxiolytics (N05B)", atc_code: "N05B", units_sold: 268, revenue: 38860, share_pct: 12.5 },
    ],
  },
};

export const MOCK_ALERTS = [
  {
    batch_id: 99,
    medicine_id: 4,
    medicine_name: "Paracetamol-type analgesics (N02BE)",
    batch_no: "B0998",
    quantity: 14,
    expiry_date: "2026-12-05",
    days_left: -12,
    band: "expired",
    ui_band: "expired",
    stock_value: 350,
    supplier_id: 1,
    supplier_name: "Shakthi Life Lines",
    supplier_phone: "0824-2211758, +91-9844670655",
    supplier_address: "#25-2-93/1-7, Opp. Taj Cycle, Kankanady Bypass Road, Kankanady, Mangaluru, Karnataka 575002",
    accepts_expired_returns: true,
    return_window_days: 60,
    supplier_missing: false,
    return_eligible: true,
    return_ineligible_reason: null,
  },
  {
    batch_id: 98,
    medicine_id: 2,
    medicine_name: "Propionic acid NSAIDs (M01AE)",
    batch_no: "B0997",
    quantity: 9,
    expiry_date: "2026-12-09",
    days_left: -8,
    band: "expired",
    ui_band: "expired",
    stock_value: 522,
    supplier_id: 2,
    supplier_name: "Radha Medicals (Kankanady Branch)",
    supplier_phone: "0824-4288801, +91-9743958885",
    supplier_address: "Upper Ground Floor, Essel Wilcon, Father Muller's Road, Bendoorwell, Kankanady, Mangaluru, Karnataka 575002",
    accepts_expired_returns: false,
    return_window_days: 0,
    supplier_missing: false,
    return_eligible: false,
    return_ineligible_reason: "Radha Medicals (Kankanady Branch) does not accept already-expired returns.",
  },
  {
    batch_id: 14,
    medicine_id: 7,
    medicine_name: "Obstructive airway disease drugs (R03)",
    batch_no: "B0014",
    quantity: 7,
    expiry_date: "2027-01-02",
    days_left: 16,
    band: "red",
    ui_band: "red",
    stock_value: 980,
    supplier_id: 3,
    supplier_name: "Soorya Life Care",
    supplier_phone: "0824-4268484, +91-9448505758",
    supplier_address: "No. 4, Ground Floor, D.No. 16-3-202, Impala Building, Kankanady, Mangaluru, Karnataka 575002",
    accepts_expired_returns: true,
    return_window_days: 30,
    supplier_missing: false,
    return_eligible: true,
    return_ineligible_reason: null,
  },
];

export const MOCK_RETURNS = [
  {
    return_id: 1,
    batch_no: "B0999",
    medicine_name: "Obstructive airway disease drugs (R03)",
    supplier_name: "Shakthi Life Lines",
    supplier_phone: "0824-2211758, +91-9844670655",
    supplier_address: "#25-2-93/1-7, Opp. Taj Cycle, Kankanady Bypass Road, Kankanady, Mangaluru, Karnataka 575002",
    quantity: 12,
    total_value: 1680,
    status: "completed",
  },
];

export const MOCK_RECOMMENDATIONS = [
  { recommendation_id: 1, medicine_id: 7, medicine_name: "Obstructive airway disease drugs (R03)", category: "respiratory", supplier_name: "Shakthi Life Lines", supplier_phone: "0824-2211758, +91-9844670655", avg_daily_demand: 10.4, reorder_point: 52.4, safety_stock: 21.2, stock_position: 7, reorder_needed: true, suggested_order_qty: 168, capped_by_shelf_life: false, days_of_cover: 0.7, model_name: "sba", model_version: "v20261217-134825", status: "accepted", sent_to_staff: true, staff_acknowledged: false },
  { recommendation_id: 2, medicine_id: 10, medicine_name: "Azithromycin 500mg Tabs", category: "antibiotic", supplier_name: "Radha Medicals (Kankanady Branch)", supplier_phone: "0824-4288801, +91-9743958885", avg_daily_demand: 5.8, reorder_point: 31.4, safety_stock: 14.0, stock_position: 7, reorder_needed: true, suggested_order_qty: 106, capped_by_shelf_life: false, days_of_cover: 1.2, model_name: "ma28", model_version: "v20261217-134825", status: "pending", sent_to_staff: false, staff_acknowledged: false },
];

export const MOCK_METRICS = {
  model_card: MOCK_DASHBOARD.model_score,
  metrics: [
    { scope: "all", split: "validation", model: "sba", n_series: 8, mae: 2.963, rmse: 4.65, wape: 0.447, bias: -0.008, wape_7d: 0.199, model_version: "v20261217-134825" },
    { scope: "all", split: "validation", model: "croston", n_series: 8, mae: 3.015, rmse: 4.695, wape: 0.455, bias: 0.044, wape_7d: 0.209, model_version: "v20261217-134825" },
    { scope: "all", split: "validation", model: "rf", n_series: 8, mae: 3.018, rmse: 4.651, wape: 0.455, bias: 0.054, wape_7d: 0.215, model_version: "v20261217-134825" },
    { scope: "all", split: "validation", model: "ma28", n_series: 8, mae: 3.014, rmse: 4.68, wape: 0.455, bias: 0.044, wape_7d: 0.217, model_version: "v20261217-134825" },
    { scope: "all", split: "test", model: "ridge", n_series: 8, mae: 3.948, rmse: 7.911, wape: 0.479, bias: -0.199, wape_7d: 0.322, model_version: "v20261217-134825" },
    { scope: "all", split: "test", model: "rf", n_series: 8, mae: 4.083, rmse: 8.577, wape: 0.495, bias: -0.293, wape_7d: 0.355, model_version: "v20261217-134825" },
  ],
};
