import { useEffect, useMemo, useState } from "react";
import {
  ArrowDownToLine,
  ArrowUpRight,
  Globe2,
  Info,
  TrendingUp,
} from "lucide-react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import "./inbound.css";

type N = number | null;
type Scope = "resort" | "all";
type Month = {
  pref_code: string;
  pref_name: string;
  year: number;
  month: number;
  period: string;
  domestic_guest_nights: N;
  inbound_guest_nights: N;
  total_guest_nights: N;
  resort_domestic_guest_nights: N;
  resort_inbound_guest_nights: N;
  resort_guest_nights: N;
  total_sold_room_nights: N;
  resort_sold_room_nights: N;
  total_occupancy: N;
  resort_occupancy: N;
  status: string;
};
type Seasonal = {
  pref_code: string;
  pref_name: string;
  scope: Scope;
  year: number;
  domestic_cv: N;
  inbound_cv: N;
  total_cv: N;
  inbound_to_domestic_cv: N;
  combined_cv_reduction_pct: N;
  domestic_inbound_correlation: N;
  inbound_share_pct: N;
  foreign_share_in_domestic_low3_pct: N;
};
type Metric = Seasonal & {
  inbound_2025: N;
  inbound_2024: N;
  inbound_2026_ytd: N;
  actual_growth_2025_pct: N;
  share_change_2025_pp: N;
  ytd_growth_2026_pct_including_break: N;
  forecast_next12: N;
  forecast_comparable_growth_pct: N;
  forecast_model: string | null;
  forecast_wape_pct: N;
  twelve_month_wape_pct: N;
  baseline_wape_pct: N;
};
type ForecastPoint = {
  period: string;
  point: number;
  lower_reference: number;
  upper_reference: number;
};
type ModelScore = {
  model: string;
  label: string;
  fold_count: number;
  wape_pct: N;
  mae: N;
  rmse: N;
  twelve_month: { wape_pct: N } | null;
};
type Forecast = {
  pref_code: string;
  scope: Scope;
  available: boolean;
  reason?: string;
  model?: string;
  model_label?: string;
  wape_pct?: N;
  twelve_month_wape_pct?: N;
  current_regime_months?: number;
  points: ForecastPoint[];
  models: ModelScore[];
};
type Summary = {
  scope: Scope;
  year: number;
  foreign_flatter_count: number;
  comparable_cv_count: number;
  combined_smoother_count: number;
  negative_correlation_count: number;
  median_inbound_cv: number;
  median_domestic_cv: number;
  median_wape_pct: N;
};
type Source = {
  source_id: string;
  title: string;
  url: string;
  downloaded_at: string;
  sha256: string;
  usage: string;
  status: string;
};
type Study = {
  meta: {
    latest_period: string;
    first_period: string;
    forecast_first: string;
    forecast_last: string;
    baseline_year: number;
    monthly_rows: number;
    source_count: number;
    generated_at: string;
  };
  monthly: Month[];
  metrics: Metric[];
  seasonality: Seasonal[];
  summary: Summary[];
  forecasts: Forecast[];
  sources: Source[];
  method: { limits: string[]; selection_rule: string };
};

const num = (value: N | undefined, digits = 1) =>
  value == null || !Number.isFinite(value)
    ? "—"
    : value.toLocaleString("ja-JP", {
        maximumFractionDigits: digits,
        minimumFractionDigits: digits,
      });
const pct = (value: N | undefined) =>
  value == null ? "—" : `${value > 0 ? "+" : ""}${num(value)}%`;
const man = (value: N | undefined) =>
  value == null ? "—" : num(value / 10000);
const dayCount = (row: Month) =>
  new Date(Date.UTC(row.year, row.month, 0)).getUTCDate();
const mean = (values: N[]) =>
  values.length && values.every((value) => value != null)
    ? values.reduce<number>((sum, value) => sum + (value ?? 0), 0) /
      values.length
    : null;
const fields = (scope: Scope) =>
  scope === "resort"
    ? ([
        "resort_domestic_guest_nights",
        "resort_inbound_guest_nights",
        "resort_guest_nights",
        "resort_sold_room_nights",
        "resort_occupancy",
      ] as const)
    : ([
        "domestic_guest_nights",
        "inbound_guest_nights",
        "total_guest_nights",
        "total_sold_room_nights",
        "total_occupancy",
      ] as const);
const tooltipFormat = (value: unknown) =>
  Array.isArray(value)
    ? `${num(Number(value[0]))}〜${num(Number(value[1]))}`
    : num(typeof value === "number" ? value : null);

export default function InboundAnalysis() {
  const [study, setStudy] = useState<Study | null>(null);
  const [error, setError] = useState("");
  const [scope, setScope] = useState<Scope>("resort");
  const [pref, setPref] = useState("47");
  const [seasonYear, setSeasonYear] = useState(2025);
  const [normalized, setNormalized] = useState(true);
  const [historyRange, setHistoryRange] = useState("recent");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<
    | "inbound_2025"
    | "actual_growth_2025_pct"
    | "forecast_comparable_growth_pct"
    | "combined_cv_reduction_pct"
    | "forecast_wape_pct"
  >("inbound_2025");
  const [increase, setIncrease] = useState(20);
  const [partySize, setPartySize] = useState(2);
  const [adr, setAdr] = useState(20000);
  const [allocation, setAllocation] = useState("current");

  useEffect(() => {
    const controller = new AbortController();
    fetch("/data/inbound.json", { signal: controller.signal })
      .then((response) => {
        if (!response.ok)
          throw new Error(
            `インバウンドデータを読めません（${response.status}）`,
          );
        return response.json();
      })
      .then((data: Study) => {
        if (
          !Array.isArray(data.metrics) ||
          !Array.isArray(data.forecasts) ||
          !data.meta
        )
          throw new Error("インバウンドデータの形式を確認してください");
        setStudy(data);
      })
      .catch((cause: Error) => {
        if (cause.name !== "AbortError") setError(cause.message);
      });
    return () => controller.abort();
  }, []);

  const metrics = useMemo(
    () => study?.metrics.filter((row) => row.scope === scope) ?? [],
    [study, scope],
  );
  const selected = metrics.find((row) => row.pref_code === pref);
  const summary = study?.summary.find((row) => row.scope === scope);
  const history = useMemo(
    () => study?.monthly.filter((row) => row.pref_code === pref) ?? [],
    [study, pref],
  );
  const [domesticKey, inboundKey, totalKey, soldKey, occKey] = fields(scope);
  const seasonalMetric = study?.seasonality.find(
    (row) =>
      row.pref_code === pref && row.scope === scope && row.year === seasonYear,
  );
  const seasonalData = useMemo(() => {
    const rows = history.filter((row) => row.year === seasonYear);
    const domesticMean = mean(
      rows.map((row) =>
        row[domesticKey] == null ? null : row[domesticKey]! / dayCount(row),
      ),
    );
    const inboundMean = mean(
      rows.map((row) =>
        row[inboundKey] == null ? null : row[inboundKey]! / dayCount(row),
      ),
    );
    const totalMean = mean(
      rows.map((row) =>
        row[totalKey] == null ? null : row[totalKey]! / dayCount(row),
      ),
    );
    return rows.map((row) => {
      const transform = (value: N, base: N) =>
        value == null
          ? null
          : normalized
            ? base != null && base > 0
              ? (value / dayCount(row) / base) * 100
              : null
            : value / 10000;
      return {
        month: `${row.month}月`,
        domestic: transform(row[domesticKey], domesticMean),
        inbound: transform(row[inboundKey], inboundMean),
        total: transform(row[totalKey], totalMean),
      };
    });
  }, [history, seasonYear, normalized, domesticKey, inboundKey, totalKey]);
  const forecast = study?.forecasts.find(
    (row) => row.pref_code === pref && row.scope === scope,
  );
  const timeData = useMemo(() => {
    const actual = history
      .filter((row) => historyRange === "all" || row.period >= "2023-01")
      .map((row) => ({
        period: row.period,
        actual: row[inboundKey] == null ? null : row[inboundKey]! / 10000,
        prediction: null as N,
        band: null as [number, number] | null,
      }));
    if (actual.length && forecast?.available)
      actual[actual.length - 1].prediction = actual[actual.length - 1].actual;
    return [
      ...actual,
      ...(forecast?.points ?? []).map((point) => ({
        period: point.period,
        actual: null,
        prediction: point.point / 10000,
        band: [
          point.lower_reference / 10000,
          point.upper_reference / 10000,
        ] as [number, number],
      })),
    ];
  }, [history, historyRange, inboundKey, forecast]);
  const sorted = useMemo(
    () =>
      metrics
        .filter((row) => row.pref_name.includes(search.trim()))
        .sort((a, b) => {
          const left = a[sort],
            right = b[sort];
          if (left == null) return 1;
          if (right == null) return -1;
          return (
            (left - right) * (sort === "forecast_wape_pct" ? 1 : -1) ||
            a.pref_code.localeCompare(b.pref_code)
          );
        }),
    [metrics, search, sort],
  );
  const scenario = useMemo(() => {
    const rows = history.filter((row) => row.year === 2025);
    if (
      rows.length !== 12 ||
      partySize <= 0 ||
      rows.some(
        (row) =>
          row[inboundKey] == null ||
          row[soldKey] == null ||
          row[occKey] == null ||
          row[occKey]! <= 0,
      )
    )
      return null;
    const totalForeign = rows.reduce((sum, row) => sum + row[inboundKey]!, 0);
    const low = [...rows]
      .sort(
        (a, b) =>
          (a[domesticKey] ?? 0) / dayCount(a) -
          (b[domesticKey] ?? 0) / dayCount(b),
      )
      .slice(0, 3)
      .map((row) => row.month);
    let capacity = 0,
      baseline = 0,
      additional = 0,
      requested = 0;
    const monthPoints: { month: string; baseline: number; scenario: number }[] =
      [];
    for (const row of rows) {
      const available = row[soldKey]! / (row[occKey]! / 100);
      const weight =
        allocation === "uniform"
          ? dayCount(row) / 365
          : allocation === "low"
            ? low.includes(row.month)
              ? 1 / 3
              : 0
            : totalForeign > 0
              ? row[inboundKey]! / totalForeign
              : 0;
      const delta = (((totalForeign * increase) / 100) * weight) / partySize;
      const absorbed = Math.min(
        Math.max(delta, -row[soldKey]!),
        Math.max(0, available - row[soldKey]!),
      );
      capacity += available;
      baseline += row[soldKey]!;
      requested += delta;
      additional += absorbed;
      monthPoints.push({
        month: `${row.month}月`,
        baseline: row[occKey]!,
        scenario: ((row[soldKey]! + absorbed) / available) * 100,
      });
    }
    return {
      baseline: (baseline / capacity) * 100,
      future: ((baseline + additional) / capacity) * 100,
      uplift: (additional / capacity) * 100,
      additional,
      revenue: additional * adr,
      blocked: Math.max(0, requested - additional),
      low,
      monthPoints,
    };
  }, [
    history,
    scope,
    increase,
    partySize,
    adr,
    allocation,
    inboundKey,
    soldKey,
    occKey,
    domesticKey,
  ]);

  if (!study || !selected || !summary)
    return (
      <section className="panel ib-loading" role={error ? "alert" : "status"}>
        {error ? (
          <>
            <p>{error}</p>
            <code>npm run inbound:refresh</code>
            <button onClick={() => location.reload()}>再読み込み</button>
          </>
        ) : (
          "インバウンドの月次分析を読み込んでいます…"
        )}
      </section>
    );

  return (
    <div className="inbound-study">
      <div className="ib-toolbar">
        <label>
          施設範囲
          <select
            aria-label="インバウンドの施設範囲"
            value={scope}
            onChange={(event) => setScope(event.target.value as Scope)}
          >
            <option value="resort">リゾートホテル</option>
            <option value="all">全宿泊施設</option>
          </select>
        </label>
        <label>
          注目する地域
          <select
            aria-label="インバウンドの都道府県"
            value={pref}
            onChange={(event) => setPref(event.target.value)}
          >
            {metrics.map((row) => (
              <option value={row.pref_code} key={row.pref_code}>
                {row.pref_name}
              </option>
            ))}
          </select>
        </label>
        <div className="ib-period">
          <span className="status-dot" />
          詳細統計 {study.meta.latest_period}まで
          <small>2025年まで確定・2026年は第2次速報</small>
        </div>
        <a
          className="download-button"
          href="/data/inbound_metrics.csv"
          download
        >
          <ArrowDownToLine size={15} />
          県別指標CSV
        </a>
      </div>

      <section className="ib-findings" aria-label="インバウンド仮説の検証結果">
        <div>
          <span className="tiny-label">HYPOTHESIS CHECK / 2025</span>
          <h2>「平坦か」と「平準化に役立つか」は、別の問い。</h2>
          <p>
            {scope === "resort" ? "リゾートホテル" : "全宿泊施設"}
            では、外国人の相対変動が国内客より小さいのは
            {summary.foreign_flatter_count}
            県。一方、国内客と外国人客を合わせた変動は
            {summary.combined_smoother_count}県で小さくなりました。
          </p>
        </div>
        <Globe2 size={38} strokeWidth={1.2} />
      </section>
      <div className="ib-kpis">
        <div>
          <span>外国人の相対変動が小さい</span>
          <strong>
            {summary.foreign_flatter_count}
            <small> / {summary.comparable_cv_count}県</small>
          </strong>
          <p>月の日数調整後のCVで比較</p>
        </div>
        <div>
          <span>合計需要の相対変動が低下</span>
          <strong>
            {summary.combined_smoother_count}
            <small> / 47県</small>
          </strong>
          <p>国内客だけのCVと比較・因果効果ではない</p>
        </div>
        <div>
          <span>{selected.pref_name}の2025年外国人人泊</span>
          <strong>
            {man(selected.inbound_2025)}
            <small>万人泊</small>
          </strong>
          <p>2024年比 {pct(selected.actual_growth_2025_pct)}</p>
        </div>
        <div>
          <span>{selected.pref_name}の同月範囲の増減見通し</span>
          <strong
            className={
              selected.forecast_comparable_growth_pct != null &&
              selected.forecast_comparable_growth_pct < 0
                ? "ib-negative"
                : ""
            }
          >
            {pct(selected.forecast_comparable_growth_pct)}
          </strong>
          <p>2027年1〜9月予測／2026年1〜9月観測</p>
        </div>
      </div>

      <div className="section-heading">
        <div>
          <span className="section-number">01</span>
          <h2>同じ尺度で、季節の波を確かめる</h2>
        </div>
        <span className="hypothesis-tag">SEASONALITY</span>
      </div>
      <section className="panel ib-season-panel">
        <div className="panel-heading">
          <div>
            <h3>{selected.pref_name}の国内客・外国人客・合計需要</h3>
            <p>
              {normalized
                ? "1日当たり人泊を各系列の年平均＝100に揃えた指数"
                : "月別の延べ宿泊者数・万人泊"}{" "}
              / {seasonYear}年
            </p>
          </div>
          <div className="ib-chart-controls">
            <label>
              <span className="sr-only">季節比較年</span>
              <select
                aria-label="インバウンドの季節比較年"
                value={seasonYear}
                onChange={(event) => setSeasonYear(Number(event.target.value))}
              >
                {Array.from({ length: 11 }, (_, index) => 2025 - index).map(
                  (year) => (
                    <option key={year} value={year}>
                      {year}年
                      {year >= 2020 && year <= 2022 ? "（コロナ期）" : ""}
                    </option>
                  ),
                )}
              </select>
            </label>
            <div className="segmented">
              <button
                aria-pressed={normalized}
                className={normalized ? "active" : ""}
                onClick={() => setNormalized(true)}
              >
                平均＝100
              </button>
              <button
                aria-pressed={!normalized}
                className={!normalized ? "active" : ""}
                onClick={() => setNormalized(false)}
              >
                人泊
              </button>
            </div>
          </div>
        </div>
        <div className="ib-chart">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={seasonalData}
              margin={{ top: 12, right: 20, left: 0, bottom: 5 }}
            >
              <CartesianGrid
                vertical={false}
                stroke="#e5eae4"
                strokeDasharray="3 4"
              />
              <XAxis
                dataKey="month"
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 12 }}
              />
              <YAxis
                tickLine={false}
                axisLine={false}
                width={48}
                tick={{ fontSize: 12 }}
              />
              <Tooltip
                formatter={tooltipFormat}
                contentStyle={{ borderRadius: 8, fontSize: 13 }}
              />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              {normalized && (
                <ReferenceLine y={100} stroke="#a9b7aa" strokeDasharray="5 5" />
              )}
              <Line
                name="国内客"
                dataKey="domestic"
                stroke="#347e6b"
                strokeWidth={2.3}
                dot={false}
                isAnimationActive={false}
                connectNulls={false}
              />
              <Line
                name="外国人客"
                dataKey="inbound"
                stroke="#d48b52"
                strokeWidth={2.3}
                dot={false}
                isAnimationActive={false}
                connectNulls={false}
              />
              <Line
                name="合計"
                dataKey="total"
                stroke="#304752"
                strokeWidth={1.7}
                strokeDasharray="4 3"
                dot={false}
                isAnimationActive={false}
                connectNulls={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
        <div className="ib-stat-strip">
          <span>
            国内CV <b>{num(seasonalMetric?.domestic_cv, 3)}</b>
          </span>
          <span>
            外国人CV <b>{num(seasonalMetric?.inbound_cv, 3)}</b>
          </span>
          <span>
            合計CV <b>{num(seasonalMetric?.total_cv, 3)}</b>
          </span>
          <span>
            合計CVの低下率{" "}
            <b>{pct(seasonalMetric?.combined_cv_reduction_pct)}</b>
          </span>
          <span>
            国内外相関{" "}
            <b>{num(seasonalMetric?.domestic_inbound_correlation, 2)}</b>
          </span>
        </div>
        <p className="panel-footnote">
          CV＝標準偏差÷平均。小さな人数の線が平坦に見える問題を避け、月の日数を調整して比較します。年内の成長やイベントの影響も含み、季節成分だけの変動ではありません。
        </p>
      </section>

      <div className="section-heading">
        <div>
          <span className="section-number">02</span>
          <h2>観測最終月から12か月を見通す</h2>
        </div>
        <span className="hypothesis-tag">CONDITIONAL FORECAST</span>
      </div>
      <section className="panel ib-forecast-panel">
        <div className="panel-heading">
          <div>
            <h3>{selected.pref_name}の外国人延べ宿泊者数</h3>
            <p>
              観測値と{study.meta.forecast_first}〜{study.meta.forecast_last}
              の推計・条件付き予測 / 万人泊
            </p>
          </div>
          <div className="segmented">
            <button
              className={historyRange === "recent" ? "active" : ""}
              onClick={() => setHistoryRange("recent")}
            >
              2023年〜
            </button>
            <button
              className={historyRange === "all" ? "active" : ""}
              onClick={() => setHistoryRange("all")}
            >
              2015年〜
            </button>
          </div>
        </div>
        <div className="ib-chart ib-history-chart">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart
              data={timeData}
              margin={{ top: 25, right: 24, left: 0, bottom: 8 }}
            >
              <CartesianGrid
                vertical={false}
                stroke="#e5eae4"
                strokeDasharray="3 4"
              />
              <XAxis
                dataKey="period"
                minTickGap={35}
                tickFormatter={(value) => String(value).replace("-", "/")}
                tick={{ fontSize: 11 }}
                tickLine={false}
                axisLine={false}
              />
              <YAxis
                width={48}
                tick={{ fontSize: 12 }}
                tickLine={false}
                axisLine={false}
              />
              <Tooltip
                formatter={tooltipFormat}
                contentStyle={{ borderRadius: 8, fontSize: 13 }}
              />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              {historyRange === "all" && (
                <ReferenceArea
                  x1="2020-01"
                  x2="2022-12"
                  fill="#a9b3b3"
                  fillOpacity={0.16}
                  label={{
                    value: "コロナ期（現モデルの学習から除外）",
                    fontSize: 10,
                  }}
                />
              )}
              <ReferenceLine
                x="2026-01"
                stroke="#c2976a"
                strokeDasharray="4 4"
                label={{
                  value: "調査基準変更",
                  position: "insideTopLeft",
                  fontSize: 10,
                }}
              />
              <ReferenceLine
                x={study.meta.latest_period}
                stroke="#547b6c"
                strokeDasharray="4 4"
                label={{
                  value: "観測最終月",
                  position: "insideTopLeft",
                  fontSize: 10,
                }}
              />
              <Area
                name="参考幅（確率保証なし）"
                dataKey="band"
                stroke="none"
                fill="#e0b98a"
                fillOpacity={0.28}
                isAnimationActive={false}
                connectNulls={false}
              />
              <Line
                name="観測値"
                dataKey="actual"
                stroke="#347e6b"
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
                connectNulls={false}
              />
              <Line
                name="条件付き予測"
                dataKey="prediction"
                stroke="#bd7f42"
                strokeWidth={2.4}
                strokeDasharray="5 3"
                dot={false}
                isAnimationActive={false}
                connectNulls={false}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
        <div className="ib-stat-strip">
          <span>
            採用モデル <b>{forecast?.model_label ?? "算出不可"}</b>
          </span>
          <span>
            6か月WAPE <b>{num(selected.forecast_wape_pct)}%</b>
          </span>
          <span>
            12か月WAPE <b>{num(selected.twelve_month_wape_pct)}%</b>
          </span>
          <span>
            前年同月基準の6か月WAPE <b>{num(selected.baseline_wape_pct)}%</b>
          </span>
        </div>
        <div className="ib-method-note">
          <Info size={17} />
          <p>
            2026年は調査変更後の{forecast?.current_regime_months ?? "—"}
            か月で水準を調整し、季節パターンを過去年から借りています。2026年10〜12月は詳細統計未公表月・当月の推計です。帯は過去誤差による参考幅で、80%予測区間ではありません。為替・航空便・政策の変化は予測に含みません。
          </p>
        </div>
        <details className="ib-details">
          <summary>モデルの比較と、検証できた範囲</summary>
          <p>
            学習起点を2024年12月・2025年3月・6月と動かし、その先6か月を予測。未来の値は学習に使いません。WAPEは絶対誤差の合計÷実績の合計で、小さい方が良好です。
          </p>
          <div className="ib-table-scroll">
            <table>
              <thead>
                <tr>
                  <th>候補</th>
                  <th>6か月WAPE</th>
                  <th>MAE（人泊）</th>
                  <th>RMSE（人泊）</th>
                  <th>12か月WAPE</th>
                </tr>
              </thead>
              <tbody>
                {forecast?.models.map((model) => (
                  <tr key={model.model}>
                    <td>
                      {model.label}
                      {model.model === forecast.model && (
                        <span className="ib-selected-model">採用</span>
                      )}
                    </td>
                    <td>{num(model.wape_pct)}%</td>
                    <td>{num(model.mae, 0)}</td>
                    <td>{num(model.rmse, 0)}</td>
                    <td>{num(model.twelve_month?.wape_pct)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>{study.method.selection_rule}</p>
          <ul>
            {study.method.limits.map((limit) => (
              <li key={limit}>{limit}</li>
            ))}
          </ul>
          <a
            href="/data/inbound_model_scores.csv"
            download
            className="ib-text-link"
          >
            <ArrowDownToLine size={14} />
            全県のモデル比較CSV
          </a>
        </details>
      </section>

      <div className="section-heading">
        <div>
          <span className="section-number">03</span>
          <h2>伸び・規模・安定性を、県ごとに比べる</h2>
        </div>
        <span className="hypothesis-tag">47 PREFECTURES</span>
      </div>
      <section className="panel ib-comparison">
        <div className="panel-heading">
          <div>
            <h3>外国人需要の地域差</h3>
            <p>
              実績成長と条件付き予測を分けて表示。出店推奨順位ではありません。
            </p>
          </div>
          <div className="ib-chart-controls">
            <input
              aria-label="インバウンドの県名検索"
              placeholder="県名で絞り込み"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
            <select
              aria-label="インバウンド比較の並び順"
              value={sort}
              onChange={(event) => setSort(event.target.value as typeof sort)}
            >
              <option value="inbound_2025">需要規模の大きい順</option>
              <option value="actual_growth_2025_pct">2025年の成長順</option>
              <option value="forecast_comparable_growth_pct">
                2027年の増減見通し順
              </option>
              <option value="combined_cv_reduction_pct">
                合計変動の低下率順
              </option>
              <option value="forecast_wape_pct">予測誤差の小さい順</option>
            </select>
          </div>
        </div>
        <div className="ib-table-scroll ib-pref-table">
          <table>
            <thead>
              <tr>
                <th>都道府県</th>
                <th>
                  2025年外国人<small>万人泊</small>
                </th>
                <th>2025前年比</th>
                <th>
                  全国シェア変化<small>2025年・%ポイント</small>
                </th>
                <th>
                  外／内のCV比<small>1未満なら外国人が安定</small>
                </th>
                <th>合計CV低下率</th>
                <th>
                  2027年1〜9月<small>同月範囲の増減見通し</small>
                </th>
                <th>6か月WAPE</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((row) => (
                <tr
                  key={row.pref_code}
                  className={row.pref_code === pref ? "selected-row" : ""}
                >
                  <td>
                    <button onClick={() => setPref(row.pref_code)}>
                      {row.pref_name}
                    </button>
                  </td>
                  <td>{man(row.inbound_2025)}</td>
                  <td>{pct(row.actual_growth_2025_pct)}</td>
                  <td>{num(row.share_change_2025_pp, 2)}</td>
                  <td>{num(row.inbound_to_domestic_cv, 2)}</td>
                  <td>{pct(row.combined_cv_reduction_pct)}</td>
                  <td>{pct(row.forecast_comparable_growth_pct)}</td>
                  <td>{num(row.forecast_wape_pct)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
          {!sorted.length && (
            <p className="ib-empty">該当する県はありません。</p>
          )}
        </div>
        <div className="table-footer">
          <span>{sorted.length} / 47県</span>
          <span>
            小さな母数からの高成長に注意。予測の増減は2027年1〜9月／2026年1〜9月。
          </span>
        </div>
        <p className="panel-footnote">
          2026年1〜9月の参考前年比（調査変更を含む）：選択地域{" "}
          {pct(selected.ytd_growth_2026_pct_including_break)}
          。実需だけの増減とは解釈しません。表は横にスクロールできます。
        </p>
      </section>

      <div className="section-heading">
        <div>
          <span className="section-number">04</span>
          <h2>増加が空室を埋める条件を試す</h2>
        </div>
        <span className="hypothesis-tag">ASSUMPTIONS</span>
      </div>
      <section className="panel ib-capacity">
        <div className="panel-heading">
          <div>
            <h3>{selected.pref_name}：供給を固定した地域全体の試算</h3>
            <p>2025年の月別利用室泊・稼働率を基準に、外国人人泊の増減を仮定</p>
          </div>
          <TrendingUp size={20} />
        </div>
        <div className="ib-scenario-inputs">
          <label>
            外国人人泊の仮定増減
            <input
              aria-label="外国人人泊の仮定増減率"
              type="number"
              min={-50}
              max={100}
              step={5}
              value={increase}
              onChange={(event) =>
                setIncrease(
                  Math.min(100, Math.max(-50, Number(event.target.value))),
                )
              }
            />
            <small>%（予測値を自動適用した値ではない）</small>
          </label>
          <label>
            増減1室泊当たりの人数
            <input
              aria-label="外国人の仮定1室人数"
              type="number"
              min={1}
              max={4}
              step={0.1}
              value={partySize}
              onChange={(event) =>
                setPartySize(
                  Math.max(1, Math.min(4, Number(event.target.value))),
                )
              }
            />
            <small>人／室泊</small>
          </label>
          <label>
            仮定の客室単価
            <input
              aria-label="地域シナリオの仮定ADR"
              type="number"
              min={5000}
              max={100000}
              step={1000}
              value={adr}
              onChange={(event) =>
                setAdr(
                  Math.max(5000, Math.min(100000, Number(event.target.value))),
                )
              }
            />
            <small>円／販売室泊</small>
          </label>
          <label>
            増減の月別配分
            <select
              aria-label="外国人増減の季節配分"
              value={allocation}
              onChange={(event) => setAllocation(event.target.value)}
            >
              <option value="current">現状の外国人構成</option>
              <option value="uniform">1日当たり均等</option>
              <option value="low">国内客の閑散期3か月</option>
            </select>
            <small>合計増減人泊を同じにして比較</small>
          </label>
        </div>
        {scenario ? (
          <div className="ib-scenario-results">
            <div>
              <span>地域全体の参考稼働率</span>
              <strong>
                {num(scenario.baseline)} → {num(scenario.future)}
                <small>%</small>
              </strong>
              <p>変化 {num(scenario.uplift)} %ポイント</p>
            </div>
            <div>
              <span>吸収する増減客室泊数</span>
              <strong>
                {num(scenario.additional, 0)}
                <small>室泊</small>
              </strong>
              <p>空室上限で吸収できない増加：{num(scenario.blocked, 0)}室泊</p>
            </div>
            <div>
              <span>地域全体の年間客室売上差額</span>
              <strong>
                {num(scenario.revenue / 100000000, 2)}
                <small>億円</small>
              </strong>
              <p>増減室泊数 × 仮定ADR。利益ではない。</p>
            </div>
          </div>
        ) : (
          <p className="panel-footnote">
            必要な利用室泊数・稼働率が揃わないため試算しません。
          </p>
        )}
        {scenario && (
          <div className="ib-scenario-curve">
            <h3>月別稼働率：基準と仮定後</h3>
            <div className="ib-chart">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart
                  data={scenario.monthPoints}
                  margin={{ top: 12, right: 20, bottom: 5, left: 0 }}
                >
                  <CartesianGrid
                    vertical={false}
                    stroke="#e5eae4"
                    strokeDasharray="3 4"
                  />
                  <XAxis
                    dataKey="month"
                    tickLine={false}
                    axisLine={false}
                    tick={{ fontSize: 11 }}
                  />
                  <YAxis
                    domain={[0, 100]}
                    tickFormatter={(value) => `${value}%`}
                    width={48}
                    tickLine={false}
                    axisLine={false}
                    tick={{ fontSize: 11 }}
                  />
                  <Tooltip formatter={(value) => `${tooltipFormat(value)}%`} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Line
                    name="2025年の基準"
                    dataKey="baseline"
                    stroke="#9bad9b"
                    strokeWidth={2}
                    strokeDasharray="4 3"
                    dot={false}
                    isAnimationActive={false}
                  />
                  <Line
                    name="仮定後"
                    dataKey="scenario"
                    stroke="#347e6b"
                    strokeWidth={2.4}
                    dot={false}
                    isAnimationActive={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
        <p className="panel-footnote">
          国内需要と供給を固定し、各月の空室上限を適用。販売可能室泊数は丸められた稼働率からの逆算参考値で、公式年間稼働率とは異なります。これは地域全体の算術シナリオで、新設ホテルの獲得売上ではありません。
        </p>
      </section>

      <section className="panel ib-study-sources">
        <div className="panel-heading">
          <div>
            <h3>原本・PDF・分析結果を確認する</h3>
            <p>
              {study.meta.first_period}〜{study.meta.latest_period} /{" "}
              {study.meta.monthly_rows.toLocaleString()}行 / 原本
              {study.meta.source_count}件
            </p>
          </div>
          <div className="ib-downloads">
            <a
              href="/data/inbound_report.md"
              download
              className="download-button"
            >
              <ArrowDownToLine size={14} />
              分析MD
            </a>
            <a
              href="/data/inbound_sources.md"
              download
              className="download-button"
            >
              <ArrowDownToLine size={14} />
              出典MD
            </a>
            <a
              href="/data/inbound_forecasts.csv"
              download
              className="download-button"
            >
              <ArrowDownToLine size={14} />
              予測CSV
            </a>
          </div>
        </div>
        <details className="ib-details">
          <summary>取得済み資料とハッシュ（PDFの方法説明を含む）</summary>
          <p>
            数値表は対応するExcelを取得できたためExcelから抽出。PDFだけの調査変更説明は本文を閲覧し、原本も保存しました。欠測や読めない値を推測で補完しません。
          </p>
          <div className="ib-source-list">
            {study.sources.map((source) => (
              <div key={source.source_id}>
                <a href={source.url} target="_blank" rel="noreferrer">
                  {source.title}
                  <ArrowUpRight size={13} />
                </a>
                <small>{source.usage}</small>
                <code>{source.sha256}</code>
                <small>取得 {source.downloaded_at}</small>
              </div>
            ))}
          </div>
          <a className="ib-text-link" href="/data/inbound_monthly.csv" download>
            <ArrowDownToLine size={14} />
            全月次データCSV
          </a>
        </details>
      </section>
    </div>
  );
}
