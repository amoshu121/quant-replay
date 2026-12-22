const form = document.getElementById("run-form");
const runButton = document.getElementById("run-button");
const statusLine = document.getElementById("status-line");
const summaryGrid = document.getElementById("summary-grid");
const chartSurface = document.getElementById("equity-chart");
const tradeTableBody = document.getElementById("trade-table-body");
const runMeta = document.getElementById("run-meta");
const historyList = document.getElementById("history-list");
const configPreview = document.getElementById("config-preview");
const defaultState = window.DEFAULT_FORM_STATE || {};

function applyFormDefaults() {
  Object.entries(defaultState).forEach(([key, value]) => {
    const field = form.elements.namedItem(key);
    if (!field) {
      return;
    }

    if (field.type === "checkbox") {
      field.checked = Boolean(value);
      return;
    }

    field.value = value;
  });
}

function parseForm() {
  const formData = new FormData(form);
  return {
    symbols: String(formData.get("symbols") || ""),
    provider: String(formData.get("provider") || "rule_based"),
    llm_model: String(formData.get("llm_model") || ""),
    bus: String(formData.get("bus") || "memory"),
    market_source: String(formData.get("market_source") || "synthetic"),
    news_source: String(formData.get("news_source") || "synthetic"),
    market_csv_path: String(formData.get("market_csv_path") || ""),
    news_csv_path: String(formData.get("news_csv_path") || ""),
    live_topics: String(formData.get("live_topics") || ""),
    news_providers: String(formData.get("news_providers") || "nasdaq_rss"),
    alpha_vantage_api_key: String(formData.get("alpha_vantage_api_key") || ""),
    live_limit: Number(formData.get("live_limit") || 25),
    align_live_to_market_range: formData.get("align_live_to_market_range") === "on",
    initial_cash: Number(formData.get("initial_cash") || 100000),
    bar_count: Number(formData.get("bar_count") || 100),
    tech_weight: Number(formData.get("tech_weight") || 0.55),
    sentiment_weight: Number(formData.get("sentiment_weight") || 0.45),
    entry_threshold: Number(formData.get("entry_threshold") || 0.25),
    exit_threshold: Number(formData.get("exit_threshold") || 0.08),
    order_size: Number(formData.get("order_size") || 10),
    commission_bps: Number(formData.get("commission_bps") || 2),
    slippage_bps: Number(formData.get("slippage_bps") || 1),
  };
}

function formatNumber(value, digits = 2) {
  return Number(value || 0).toLocaleString(undefined, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function renderSummary(summary, meta) {
  const cards = [
    ["Final Equity", `$${formatNumber(summary.final_equity)}`],
    ["Total Return", `${formatNumber(summary.total_return_pct)}%`],
    ["Max Drawdown", `${formatNumber(summary.max_drawdown_pct)}%`],
    ["Sharpe Ratio", formatNumber(summary.sharpe_ratio, 3)],
    ["Trades", String(summary.trade_count ?? 0)],
    ["LLM", `${summary.llm_provider} / ${summary.llm_model}`],
  ];

  summaryGrid.innerHTML = cards
    .map(
      ([label, value]) => `
        <article class="metric-card">
          <span class="metric-label">${label}</span>
          <span class="metric-value">${value}</span>
        </article>
      `,
    )
    .join("");

  runMeta.innerHTML = `
    <div>${meta.market_rows} market rows</div>
    <div>${meta.news_count} news events</div>
    <div>${meta.output_dir}</div>
  `;
}

function renderConfig(config) {
  if (!config || !Object.keys(config).length) {
    configPreview.innerHTML = '<div class="history-empty">Run or load a backtest to inspect its saved configuration.</div>';
    return;
  }

  const chips = [
    ["Market", `${config.market?.source || "?"} | ${(config.market?.symbols || []).join(", ")}`],
    ["News", `${config.news?.source || "?"}`],
    ["Bus", `${config.event_bus?.backend || "memory"}`],
    ["LLM", `${config.llm?.provider || "?"} / ${config.llm?.model || "default"}`],
    ["Weights", `tech ${config.strategy?.tech_weight ?? "?"} | sent ${config.strategy?.sentiment_weight ?? "?"}`],
    ["Thresholds", `entry ${config.strategy?.entry_threshold ?? "?"} | exit ${config.strategy?.exit_threshold ?? "?"}`],
  ];

  configPreview.innerHTML = chips
    .map(
      ([label, value]) => `
        <article class="config-chip">
          <span class="config-chip-label">${label}</span>
          <span class="config-chip-value">${value}</span>
        </article>
      `,
    )
    .join("");
}

function renderTrades(trades) {
  if (!trades.length) {
    tradeTableBody.innerHTML = '<tr class="table-empty"><td colspan="6">No trades produced by this run.</td></tr>';
    return;
  }

  tradeTableBody.innerHTML = trades
    .slice(0, 100)
    .map(
      (trade) => `
        <tr>
          <td>${trade.timestamp}</td>
          <td>${trade.symbol}</td>
          <td class="${trade.direction === "BUY" ? "side-buy" : "side-sell"}">${trade.direction}</td>
          <td>${formatNumber(trade.quantity, 0)}</td>
          <td>${formatNumber(trade.execution_price)}</td>
          <td>${formatNumber(trade.fused_score, 3)}</td>
        </tr>
      `,
    )
    .join("");
}

function buildPath(points, width, height, padding) {
  const values = points.map((point) => Number(point.equity));
  const min = Math.min(...values);
  const max = Math.max(...values);
  const innerWidth = width - padding.left - padding.right;
  const innerHeight = height - padding.top - padding.bottom;
  const range = max - min || 1;

  return points
    .map((point, index) => {
      const x = padding.left + (index / Math.max(points.length - 1, 1)) * innerWidth;
      const y = padding.top + innerHeight - ((Number(point.equity) - min) / range) * innerHeight;
      return `${index === 0 ? "M" : "L"} ${x.toFixed(2)} ${y.toFixed(2)}`;
    })
    .join(" ");
}

function renderChart(points) {
  if (!points.length) {
    chartSurface.innerHTML = '<div class="chart-empty">No equity observations available.</div>';
    return;
  }

  const width = 960;
  const height = 280;
  const padding = { top: 16, right: 22, bottom: 26, left: 58 };
  const values = points.map((point) => Number(point.equity));
  const min = Math.min(...values);
  const max = Math.max(...values);
  const path = buildPath(points, width, height, padding);
  const end = points[points.length - 1];

  chartSurface.innerHTML = `
    <svg class="chart-svg" viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" role="img" aria-label="Equity curve">
      <defs>
        <linearGradient id="equity-fill" x1="0%" x2="0%" y1="0%" y2="100%">
          <stop offset="0%" stop-color="rgba(44,125,160,0.35)"></stop>
          <stop offset="100%" stop-color="rgba(44,125,160,0.02)"></stop>
        </linearGradient>
      </defs>
      <line x1="${padding.left}" x2="${width - padding.right}" y1="${padding.top}" y2="${padding.top}" stroke="rgba(17,36,63,0.08)" />
      <line x1="${padding.left}" x2="${width - padding.right}" y1="${height - padding.bottom}" y2="${height - padding.bottom}" stroke="rgba(17,36,63,0.12)" />
      <line x1="${padding.left}" x2="${padding.left}" y1="${padding.top}" y2="${height - padding.bottom}" stroke="rgba(17,36,63,0.12)" />
      <path d="${path}" fill="none" stroke="#2c7da0" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"></path>
      <circle cx="${width - padding.right}" cy="${padding.top + (height - padding.top - padding.bottom) - ((Number(end.equity) - min) / ((max - min) || 1)) * (height - padding.top - padding.bottom)}" r="5" fill="#ff6b35"></circle>
      <text x="${padding.left}" y="${height - 8}" class="axis-label">${points[0].timestamp}</text>
      <text x="${width - padding.right - 145}" y="${height - 8}" class="axis-label">${end.timestamp}</text>
      <text x="10" y="${padding.top + 8}" class="axis-label">$${formatNumber(max)}</text>
      <text x="10" y="${height - padding.bottom}" class="axis-label">$${formatNumber(min)}</text>
    </svg>
  `;
}

function applyHistoryRecord(record) {
  renderSummary(record.summary, record);
  renderChart(record.equity_curve || []);
  renderTrades(record.trades || []);
  renderConfig(record.config || {});
}

function renderHistory(runs) {
  if (!runs.length) {
    historyList.innerHTML = '<div class="history-empty">No archived runs yet.</div>';
    return;
  }

  historyList.innerHTML = runs
    .map(
      (run) => `
        <button class="history-item" type="button" data-run-id="${run.run_id}">
          <span class="history-title">${run.run_id}</span>
          <span class="history-subtitle">${(run.summary.symbols || []).join(", ")} | ${formatNumber(run.summary.total_return_pct)}%</span>
        </button>
      `,
    )
    .join("");
}

async function refreshHistory() {
  const response = await fetch("/api/history");
  if (!response.ok) {
    return;
  }
  const payload = await response.json();
  renderHistory(payload.runs || []);
}

async function loadHistoryRun(runId) {
  statusLine.textContent = `Loading archived run ${runId}...`;
  const response = await fetch(`/api/history/${encodeURIComponent(runId)}`);
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `Unable to load run ${runId}`);
  }
  const payload = await response.json();
  applyHistoryRecord(payload);
  statusLine.textContent = `Loaded archived run ${runId}.`;
}

async function runBacktest(event) {
  event.preventDefault();
  runButton.disabled = true;
  statusLine.textContent = "Running event replay, LLM sentiment, and portfolio simulation...";

  try {
    const response = await fetch("/api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(parseForm()),
    });

    if (!response.ok) {
      const text = await response.text();
      throw new Error(text || `Request failed with ${response.status}`);
    }

    const payload = await response.json();
    applyHistoryRecord(payload);
    await refreshHistory();
    statusLine.textContent = "Backtest completed successfully.";
  } catch (error) {
    console.error(error);
    statusLine.textContent = `Run failed: ${error.message}`;
  } finally {
    runButton.disabled = false;
  }
}

form.addEventListener("submit", runBacktest);

historyList.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-run-id]");
  if (!button) {
    return;
  }

  try {
    await loadHistoryRun(button.dataset.runId);
  } catch (error) {
    console.error(error);
    statusLine.textContent = `Failed to load archived run: ${error.message}`;
  }
});

applyFormDefaults();
refreshHistory().catch((error) => console.error(error));
