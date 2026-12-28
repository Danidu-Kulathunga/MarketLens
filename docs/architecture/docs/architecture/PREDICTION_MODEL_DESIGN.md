# MarketLens Prediction Model Design Document

| Field | Value |
| --- | --- |
| **Card** | M5-06 (Research / Design • P1 • 3 SP) |
| **Owner** | Member 5 (User Accounts, Admin, API Access & Predictive Analytics) |
| **Status** | Draft v1.0 (for review by Member 1 & Member 4) |
| **Depends on** | M1-01 (`CONTRACT_MARKET_DATA_V1.md`), M1-06 (`GET /api/v1/market/history/{symbol}`) |
| **Blocks** | M5-07 (Feature Engineering & Split Pipeline), Sprint 2 Model Training & Prediction APIs |
| **Target Market** | Colombo Stock Exchange (CSE), Base Currency: LKR |
| **Service Location** | `ai/` (FastAPI `:8004`) |

> **Scope note:** This document defines the research design, input contract, leakage-prevention strategy, and evaluation plan for Sprint 2 modeling. **Model training, evaluation execution, prediction persistence, prediction APIs, and UI integration are deferred to Sprint 2.**

---

## 1. Prediction Target & Horizon

### 1.1 Primary Target — Next-Trading-Day Direction (Classification)

For each CSE trading day $t$ and instrument symbol $s$:

- **Next-day simple return:**
  $$r_{t+1} = \frac{\text{close}_{t+1} - \text{close}_{t}}{\text{close}_{t}}$$
- **Binary direction label (primary):**
  $$y^{\text{dir}}_{t} = \begin{cases} 1 & \text{if } r_{t+1} > 0 \quad (\text{UP}) \\ 0 & \text{if } r_{t+1} \le 0 \quad (\text{DOWN / FLAT}) \end{cases}$$

*(Optional Sprint 2 refinement: add a neutral band `|r_{t+1}| < 0.005` for 3-class `UP / FLAT / DOWN` only if sample size permits.)*

### 1.2 Secondary Target — Next-Trading-Day Closing Price / Return (Regression)

- Predict next-trading-day **log return** (preferred for stationarity across stocks with very different LKR prices, e.g., `DIAL.N0000` ≈ LKR 11.50 vs `ASPI` ≈ 11,800):
  $$y^{\text{reg}}_{t} = \ln\left(\frac{\text{close}_{t+1}}{\text{close}_{t}}\right)$$
- Reconstruct implied next-day price for display:
  $$\hat{\text{close}}_{t+1} = \text{close}_{t} \cdot e^{\hat{y}^{\text{reg}}_{t}}$$

### 1.3 Horizon Justification (`1d` primary, `5d` future extension)

| Horizon | Decision | Justification |
| --- | --- | --- |
| **`1d` (next trading day)** | **Selected (Sprint 1/2)** | Directly matches M1's seeded and canonical `interval="1d"` bars (`backend/market-data-service/scripts/seed.py` skips weekends to match CSE trading days). Maximizes usable sample count (~260 trading bars per year per symbol) and provides actionable short-term context for analysts without excessive multi-step compounding error. |
| `5d` (1 trading week) | Future extension | Reduces micro-noise, but with ~260 bars/year it leaves fewer non-overlapping evaluation blocks and requires purge gaps of 5 rows between train/validation/test splits. |
| Intraday (`1m` / `5m` / `1h`) | Out of scope | Not supported by M1's current canonical `1d | 1w | 1mo` contract or seeded dataset. |

---

## 2. Baseline & Candidate Algorithms

All models are compared against **simple, zero-ML baselines** first. A candidate model is only promoted to Sprint 2 serving if it outperforms the relevant baseline on out-of-sample chronological test data.

### 2.1 Baselines

| Task | Baseline | Rule | Purpose |
| --- | --- | --- | --- |
| **Classification** | **Naive Persistence (Previous Direction)** | $\hat{y}_{t} = y_{t-1}$ (tomorrow moves same direction as today) | Sanity check against autocorrelation bias |
| **Classification** | **Majority Class** | Always predict the most frequent class in the training split | Detects accuracy illusions on imbalanced series |
| **Regression** | **Naive Random Walk (Last Close)** | $\hat{\text{close}}_{t+1} = \text{close}_{t}$ ($\hat{r}_{t+1} = 0$) | Standard financial benchmark; hard to beat on noisy daily returns |

### 2.2 Candidate Algorithms Comparison

| Algorithm | Library (`ai/requirements.txt`) | Task Fit | Pros | Cons / Risks | Sprint 2 Priority |
| --- | --- | --- | --- | --- | --- |
| **Logistic Regression / Ridge Regression** | `scikit-learn` (already installed) | Direction / Return | Fast, deterministic, interpretable coefficients, well-calibrated probabilities (`predict_proba`), low overfitting risk on ~260–500 rows | Linear decision boundary; cannot capture complex non-linear feature interactions | **Candidate 1 (Primary interpretable model)** |
| **Random Forest / HistGradientBoosting** | `scikit-learn` (already installed) | Direction / Return | Captures non-linear interactions (e.g., high volatility + RSI/volume spikes), handles unscaled features well, provides feature importances | Can overfit small daily time series without strict depth/regularization limits; probabilities may need calibration | **Candidate 2 (Primary non-linear model)** |
| **XGBoost** *(optional upgrade)* | Not yet in `requirements.txt` | Direction / Return / Volatility | Strong tabular performance, built-in L1/L2 regularization, early stopping | Adds extra dependency; marginal gain over `HistGradientBoosting` on <1,000 rows | Deferred until larger dataset |
| **LSTM (Sequence Neural Net)** | PyTorch / TensorFlow (not installed) | Multi-step sequence / Trend | Models temporal ordering across sliding windows natively | High overfitting risk on small CSE seed history (~260 bars/symbol), heavy CPU/memory cost, hard to explain, slower CI | **Deferred** (revisit when ≥ 3–5 years of real CSE history per symbol is ingested) |

**Recommended Sprint 2 starting set:**
1. Naive baselines (Persistence + Majority Class + Last Close)
2. **Logistic Regression** (classification) + **Ridge Regression** (regression)
3. **Random Forest** or **HistGradientBoosting** (both classification & regression)

This uses only `numpy` and `scikit-learn` (already in `ai/requirements.txt`), keeping CI lightweight and reproducible.

---

## 3. Required Inputs from Member 1 (Market Data)

### 3.1 Primary API & Canonical Schema (`docs/api/CONTRACT_MARKET_DATA_V1.md`)

Endpoint consumed by M5-07:

```http
GET /api/v1/market/history/{symbol}?interval=1d&start_date=YYYY-MM-DD&end_date=YYYY-MM-DD&limit=1000
Authorization: Bearer <accessToken>
```

Expected response shape (envelope):

```json
{
  "success": true,
  "data": {
    "symbol": "JKH.N0000",
    "interval": "1d",
    "count": 265,
    "bars": [
      {
        "timestamp": "2026-11-18T00:00:00Z",
        "open": 190.0,
        "high": 194.0,
        "low": 189.5,
        "close": 192.5,
        "volume": 980200,
        "turnover": 188688500.0
      }
    ]
  },
  "error": null,
  "timestamp": "2026-11-20T00:00:00Z"
}
```

### 3.2 Field-Level Requirements

| Field | Type | Required | Used For | Validation Rule |
| --- | --- | :---: | --- | --- |
| `symbol` | `string` | Yes | Instrument key (`JKH.N0000`, `COMB.N0000`, `DIAL.N0000`, `ASPI`) | Non-empty canonical CSE symbol |
| `timestamp` | ISO-8601 UTC | Yes | Chronological sorting, split boundaries, leakage checks | Strictly ascending after sort; no duplicate timestamps per `(symbol, interval)` |
| `open` | `number` | Yes | Intraday range / open-to-close return | `open > 0`, finite |
| `high` | `number` | Yes | Volatility / high-low range | `high > 0`, `high >= max(open, close)` |
| `low` | `number` | Yes | Volatility / high-low range | `low > 0`, `low <= min(open, close)` |
| `close` | `number` | Yes | Returns, moving averages, target label `r_{t+1}` | `close > 0`, finite |
| `volume` | `integer` | Yes | Volume change, liquidity features | `volume >= 0` (flag/handle zero-volume illiquid days) |
| `turnover` | `number \| null` | Optional | Liquidity weighting (LKR value traded) | If present, `turnover >= 0` |

### 3.3 Current Seeded Symbols & Readiness

From `backend/market-data-service/scripts/seed.py`, the following symbols have ≥ 1 year (370 calendar days ≈ 265 weekday bars, `1d`, `CSE_FEED`) seeded for development/testing:
- `JKH.N0000` (John Keells Holdings PLC)
- `COMB.N0000` (Commercial Bank of Ceylon PLC)
- `DIAL.N0000` (Dialog Axiata PLC)
- `ASPI` (All Share Price Index — usable as a market-context benchmark feature)

### 3.4 Technical Indicators (Future M1 Integration)

M1's `GET /api/v1/market/indicators/{symbol}` currently returns stub values (`sma_50`, `sma_200`, `rsi_14`, `macd`, `signal`).
- **In M5-07 (Sprint 1):** compute base rolling features directly from historical OHLCV bars (`returns`, `pct_change`, `volume_change`, `sma_5`, `sma_10`, `sma_20`, `volatility_5`, `volatility_20`).
- **When M1 ships real historical indicators:** add `rsi_14`, `macd`, `signal` (and `sma_50` / `sma_200` once ≥ 200+ training bars exist without excessive warmup loss). Indicators must be provided as a **time series aligned to `timestamp`** (not just a single latest snapshot) to avoid look-ahead leakage during training.

### 3.5 Open Contract Reconciliation Item (M1 / M4 / M5)

Two docs currently describe overlapping historical endpoints:
- `docs/api/CONTRACT_MARKET_DATA_V1.md`: `GET /api/v1/market/history/{symbol}` → wrapped object `{ success, data: { symbol, interval, count, bars: [...] } }` (includes `turnover`).
- `docs/api/CONTRACT_MEMBER4_MEMBER5.md`: `GET /api/v1/pipeline/canonical/market-data/{symbol}` → raw JSON array `[...]` (no `turnover`).

**Decision proposal for M5-07:** standardize on **M1's `GET /api/v1/market/history/{symbol}`** envelope, with a thin adapter so the data source can be swapped cleanly if the gateway routes through pipeline storage. Confirm with Member 1 during PR review.

### 3.6 Optional Future Input (Member 3 — News Sentiment)

Deferred to Sprint 2+: daily aggregated ticker sentiment from `GET /api/v1/news/companies/{symbol}/context` (must strictly use articles with `published_at <= bar_close_utc` to avoid leakage).

---

## 4. Leakage-Prevention Plan

Financial time-series models easily appear artificially accurate if future data leaks into training. M5-07 and Sprint 2 training enforce these non-negotiable rules:

1. **Strict chronological split — NO random shuffle:**
   - Default split ratios (configurable): **70% Train / 15% Validation / 15% Test** ordered strictly by `timestamp` ascending.
   - `train_max_ts < val_min_ts <= val_max_ts < test_min_ts`.
   - `sklearn.model_selection.train_test_split(..., shuffle=True)` is **prohibited**.
2. **Causal features only ($t$ uses data $\le t$):**
   - Every feature at timestamp $t$ (returns, rolling moving averages, rolling volatility, volume change, RSI, MACD) is computed using **trailing** windows only (`bars[0..t]`).
   - Centered rolling windows, backward fill (`bfill`), and global normalization are **prohibited**.
3. **Target alignment:**
   - Row $t$ pairs features computed at $\le t$ with target $y_t$ derived from `close_{t+1}` (i.e., `shift(-1)` on the target column only).
   - The final bar of each symbol has no `close_{t+1}` and must be dropped from labeled training/evaluation datasets (used only for live inference).
4. **Fit preprocessors inside training split only:**
   - Scalers (`StandardScaler`), imputers, and encoders are `fit()` strictly on **train** and `transform()`ed on **validation** and **test**.
5. **Purge gap for multi-day horizons:**
   - For horizon $h > 1$ (e.g., future `5d` predictions), drop at least $h$ rows at each split boundary so training labels cannot overlap validation/test feature windows.
6. **Cross-validation:**
   - When tuning hyperparameters in Sprint 2, use **expanding-window walk-forward CV** (`TimeSeriesSplit`), never standard k-fold CV.
7. **Automated leakage test (implemented in M5-07):**
   - Mutate/perturb OHLCV bars strictly **after** index $t$ and assert that all engineered feature values at indices $\le t$ remain **bit-for-bit identical**.
8. **Separation of training and inference code (implemented in M5-07):**
   - Keep dataset construction/splitting/training modules separate from single-row/latest-bar inference modules so target generation cannot accidentally run in inference.

---

## 5. Evaluation Plan (Sprint 2)

### 5.1 Metrics

| Task | Metric | Formula / Meaning | Why Included |
| --- | --- | --- | --- |
| **Regression** | **MAE** | $\frac{1}{n}\sum \|y_i - \hat{y}_i\|$ | Directly interpretable average error in return units or LKR |
| **Regression** | **RMSE** | $\sqrt{\frac{1}{n}\sum (y_i - \hat{y}_i)^2}$ | Penalizes large forecast misses (important during market spikes) |
| **Classification** | **Accuracy** | Correct predictions / total | High-level summary (always compared against Majority Class baseline) |
| **Classification** | **Precision** | $TP / (TP + FP)$ | Measures how often an `UP` call is actually `UP` (reduces false alarms) |
| **Classification** | **Recall** | $TP / (TP + FN)$ | Measures how many actual `UP` days the model captures |
| **Classification** | **F1-Score** | $2 \cdot \frac{\text{Precision} \cdot \text{Recall}}{\text{Precision} + \text{Recall}}$ | Balanced metric under UP/DOWN class imbalance |
| **Classification** | **Confusion Matrix** | 2×2 matrix (`TN, FP, FN, TP`) | Shows directional bias (e.g., always predicting `UP`) |

### 5.2 Evaluation Protocol

1. Report **both** the candidate model metric and the baseline metric side-by-side on the exact same test window.
2. Report results **per symbol** and **macro-averaged** across symbols (do not hide poor performance on illiquid tickers like `DIAL.N0000` inside an aggregate score).
3. Record exact **evaluation metadata** with every run: `model_version`, `feature_config_version`, `random_seed`, `train_date_range`, `val_date_range`, `test_date_range`, and `data_source` (`SEED_SYNTHETIC` vs `CSE_FEED`).
4. Flag any model that fails to beat the baseline clearly as `DO_NOT_SERVE` / `BASELINE_BETTER`.

---

## 6. Limitations & Uncertainty Communication

### 6.1 Known Limitations

1. **Synthetic / short historical data:** Current M1 seed data contains ~1 year (~265 weekday bars) of synthetic random-walk prices (`seed.py`). Models trained on synthetic data validate the **pipeline mechanics only** — they cannot predict real CSE prices.
2. **Low-liquidity & market-structure effects:** CSE stocks can have zero-volume or thinly traded sessions, price bands, holidays, and corporate actions (splits/dividends) not captured in unadjusted OHLCV.
3. **Unobserved exogenous shocks:** Pure price/volume models cannot anticipate earnings surprises, Central Bank policy rate changes, IMF announcements, or geopolitical events.
4. **Non-stationarity & regime shifts:** Market behavior changes over time; historical relationships learned in one period may degrade in another.
5. **No guaranteed profitability:** Transaction costs, slippage, and bid-ask spreads are not modeled; this is strictly an **analytical decision-support** system, not an automated trading bot.

### 6.2 How Uncertainty Must Be Communicated to Users

Every prediction response and UI display must include:
- **Probability / confidence score** (e.g., `p_up = 0.62`, calibrated on validation data) rather than a bare binary label.
- **Estimated error band** for regression outputs (e.g., `± 1.8%` based on rolling validation RMSE).
- **Mandatory disclaimer** matching Member 4's existing AI Chat contract (`docs/api/MEMBER4_SPRINT_API_CONTRACTS.md`):
  > *"This is decision-support information based on historical data, not financial advice or a guarantee of future performance."*
- **Provenance & freshness metadata:** `as_of_date`, `horizon`, `model_version`, `data_source` (explicitly mark `SYNTHETIC_DEMO` when running on seed fixtures), and `baseline_comparison`.
- **Stale / low-data guardrail:** If fewer than `min_bars` (e.g., 60) clean bars are available, return `INSUFFICIENT_DATA` instead of generating a misleading forecast.

---

## 7. Integration Contract with Member 4 (How AI Will Consume Predictions)

Per `docs/api/AUTH_CONTRACT.md` §1.1:
- Prediction endpoints (`/api/v1/ai/predict/**`, `/api/v1/ai/predictions/**`) are owned by **Member 5** and restricted to **`ROLE_ANALYST`**.
- Member 4 owns `POST /api/v1/ai/chat` and `GET /api/v1/dashboard` (`ai_insights` widget).

Per `docs/api/MEMBER4_SPRINT_API_CONTRACTS.md`, Member 4 separates `actual_data`, `calculated_values`, `ai_interpretation`, and `context_sources`. Sprint 2 prediction responses will plug directly into that structure:

```json
{
  "status": "success",
  "data": {
    "symbol": "JKH.N0000",
    "as_of": "2026-11-18T00:00:00Z",
    "horizon": "1d",
    "prediction": {
      "direction": "UP",
      "probability_up": 0.61,
      "expected_log_return": 0.0042,
      "predicted_close_lkr": 193.31,
      "error_band_pct": 1.65
    },
    "model": {
      "name": "logistic_regression_v1",
      "version": "1.0.0",
      "data_source": "CSE_FEED",
      "validation_f1": 0.56,
      "baseline_f1": 0.50
    },
    "disclaimer": "This is decision-support information based on historical data, not financial advice or a guarantee of future performance."
  },
  "meta": {
    "timestamp": "2026-11-18T10:30:00Z",
    "version": "v1"
  }
}
```

- Member 4 forwards the user's `Authorization: Bearer <accessToken>` header unchanged (`AUTH_CONTRACT.md` §5.5).
- If the prediction service times out or returns `INSUFFICIENT_DATA`, Member 4's dashboard isolates that widget as `"status": "unavailable"` or `"error"` without failing the full dashboard response (`200 OK`).

---

## 8. Review & Acknowledgement (Required Before Merge)

Reply on the PR with **"Acknowledged"** once you have checked your section.

| Member | Module | Confirms | Acknowledged |
| --- | --- | --- | :---: |
| Member 1 | Market Data (`backend/market-data-service/`) | `GET /api/v1/market/history/{symbol}` payload fields, chronological order, `turnover` optionality, and future historical indicator series | [ ] |
| Member 4 | AI Chat & Dashboard (`ai/`) | Sprint 2 prediction payload shape, disclaimer separation, widget fallback behavior | [ ] |

---

## 9. Change Log

| Version | Date | Change |
| --- | --- | --- |
| 1.0 | 2026-12-21 | Initial prediction design document (M5-06) |
