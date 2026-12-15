import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import {
  ArrowDownToLine,
  ArrowRight,
  ArrowUpRight,
  BarChart3,
  BookOpen,
  Check,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  Globe2,
  MapPin,
  Search,
  SlidersHorizontal,
  Waves,
} from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";

type Nullable = number | null;
type Annual = {
  pref_code: string;
  pref_name: string;
  year: number;
  total_guest_nights: Nullable;
  resort_guest_nights: Nullable;
  domestic_guest_nights: Nullable;
  inbound_guest_nights: Nullable;
  resort_domestic_guest_nights?: Nullable;
  resort_inbound_guest_nights?: Nullable;
  annual_resort_occupancy: Nullable;
};
type Monthly = Omit<Annual, "annual_resort_occupancy"> & {
  month: number;
  resort_occupancy: Nullable;
};
type Metric = Annual & {
  resort_share: Nullable;
  inbound_share: Nullable;
  rank_total: Nullable;
  rank_resort: Nullable;
  rank_shift: Nullable;
  low_month_occupancy: Nullable;
  monthly_cv: Nullable;
  top3_share: Nullable;
  domestic_inbound_correlation: Nullable;
  resort_domestic_inbound_correlation?: Nullable;
  growth_2019: Nullable;
  growth_2023: Nullable;
  monthly_coverage: number;
};
type Hypothesis = {
  id: string;
  title: string;
  status: string;
  summary: string;
  evidence: { label: string; value: string }[];
  limitations: string[];
};
type Source = {
  source_id: string;
  title: string;
  year: number;
  url: string;
  landing_url: string;
  downloaded_at: string;
  sha256: string;
  tables: string[];
  usage?: string;
};
type Dataset = {
  meta: { generated_at: string; years: number[]; baseline_year: number };
  annual: Annual[];
  monthly: Monthly[];
  metrics: Metric[];
  hypotheses: Hypothesis[];
  sources: Source[];
};
const InboundAnalysis = lazy(() => import("./InboundAnalysis"));
const InvestmentAnalysis = lazy(() => import("./InvestmentAnalysis"));
const AreaFeasibility = lazy(() => import("./AreaFeasibility"));
type View = "overview" | "hypotheses" | "sources" | "inbound" | "investment" | "feasibility";
const hashView = (): View => {
  const hash = location.hash.slice(1);
  return ["feasibility", "investment", "inbound", "hypotheses", "sources"].includes(hash) ? hash as View : "overview";
};
const number = (value: Nullable | undefined, digits = 0) =>
  value == null
    ? "—"
    : value.toLocaleString("ja-JP", {
        maximumFractionDigits: digits,
        minimumFractionDigits: digits,
      });
const pct = (value: Nullable | undefined, digits = 1) =>
  value == null ? "—" : `${number(value, digits)}%`;
const man = (value: Nullable | undefined, digits = 1) =>
  value == null ? "—" : number(value / 10000, digits);
const signed = (value: Nullable | undefined) =>
  value == null ? "—" : `${value > 0 ? "+" : ""}${number(value, 1)}%`;
const valid = (value: Nullable | undefined): value is number =>
  value != null && Number.isFinite(value);
const average = (values: Nullable[]) => {
  const filtered = values.filter(valid);
  return filtered.length
    ? filtered.reduce((a, b) => a + b, 0) / filtered.length
    : null;
};
const sum = (values: Nullable[]) => {
  const filtered = values.filter(valid);
  return filtered.length ? filtered.reduce((a, b) => a + b, 0) : null;
};

export default function App() {
  const [data, setData] = useState<Dataset | null>(null);
  const [error, setError] = useState("");
  const [view, setView] = useState<View>(hashView);
  useEffect(() => {
    const change = () => setView(hashView());
    addEventListener("hashchange", change);
    return () => removeEventListener("hashchange", change);
  }, []);
  useEffect(() => {
    history.replaceState(
      null,
      "",
      view === "overview" ? location.pathname + location.search : `#${view}`,
    );
  }, [view]);
  const [year, setYear] = useState(2025);
  const [selected, setSelected] = useState("47");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<keyof Metric>("resort_guest_nights");
  const [ascending, setAscending] = useState(false);
  const [scope, setScope] = useState<"resort" | "all">("resort");
  const [rooms, setRooms] = useState(100);
  const [adr, setAdr] = useState(20000);
  const [occupancy, setOccupancy] = useState(65);

  useEffect(() => {
    const controller = new AbortController();
    fetch("/data/dashboard.json", { signal: controller.signal })
      .then((response) => {
        if (!response.ok)
          throw new Error(
            `データの読み込みに失敗しました（${response.status}）`,
          );
        return response.json();
      })
      .then((value: Dataset) => {
        if (
          !Array.isArray(value.metrics) ||
          !Array.isArray(value.monthly) ||
          !value.meta
        )
          throw new Error("分析データの形式を確認してください");
        setData(value);
        setYear(value.meta.baseline_year);
      })
      .catch((cause: Error) => {
        if (cause.name !== "AbortError") setError(cause.message);
      });
    return () => controller.abort();
  }, []);

  const rows = useMemo(
    () => data?.metrics.filter((row) => row.year === year) ?? [],
    [data, year],
  );
  const sorted = useMemo(
    () =>
      rows
        .filter((row) => row.pref_name.includes(search.trim()))
        .sort((a, b) => {
          const av = a[sort];
          const bv = b[sort];
          if (av == null && bv == null)
            return a.pref_code.localeCompare(b.pref_code);
          if (av == null) return 1;
          if (bv == null) return -1;
          return (
            (typeof av === "number" && typeof bv === "number"
              ? av - bv
              : String(av).localeCompare(String(bv), "ja")) *
            (ascending ? 1 : -1)
          );
        }),
    [rows, search, sort, ascending],
  );
  const current = rows.find((row) => row.pref_code === selected) ?? rows[0];
  const monthly = useMemo(
    () =>
      data?.monthly
        .filter(
          (row) => row.year === year && row.pref_code === current?.pref_code,
        )
        .sort((a, b) => a.month - b.month)
        .map((row) => ({
          ...row,
          name: `${row.month}月`,
          domestic:
            (scope === "resort"
              ? row.resort_domestic_guest_nights
              : row.domestic_guest_nights) == null
              ? null
              : (scope === "resort"
                  ? row.resort_domestic_guest_nights!
                  : row.domestic_guest_nights!) / 10000,
          inbound:
            (scope === "resort"
              ? row.resort_inbound_guest_nights
              : row.inbound_guest_nights) == null
              ? null
              : (scope === "resort"
                  ? row.resort_inbound_guest_nights!
                  : row.inbound_guest_nights!) / 10000,
        })) ?? [],
    [data, year, current?.pref_code, scope],
  );
  const scatter = useMemo(
    () =>
      rows
        .filter(
          (row) =>
            valid(row.resort_guest_nights) &&
            valid(row.annual_resort_occupancy),
        )
        .map((row) => ({ ...row, demand: row.resort_guest_nights! / 10000 })),
    [rows],
  );
  const resortTotal = sum(rows.map((row) => row.resort_guest_nights));
  const leaders = [...rows]
    .filter((row) => valid(row.resort_guest_nights))
    .sort((a, b) => b.resort_guest_nights! - a.resort_guest_nights!)
    .slice(0, 3);
  const heatRows = [...rows].sort((a, b) =>
    a.pref_code.localeCompare(b.pref_code),
  );
  const heatIndex = useMemo(
    () =>
      new Map(
        data?.monthly
          .filter((row) => row.year === year)
          .map((row) => [
            `${row.pref_code}-${row.month}`,
            row.resort_occupancy,
          ]) ?? [],
      ),
    [data, year],
  );
  const date = data?.meta.generated_at
    ? new Date(data.meta.generated_at)
    : null;
  const scenarioRevenue = ((rooms * 365 * occupancy) / 100) * adr;
  const changeSort = (key: keyof Metric) => {
    if (sort === key) setAscending(!ascending);
    else {
      setSort(key);
      setAscending(key === "pref_name");
    }
  };
  const selectScatterPoint = (point: unknown) => {
    const item = point as {
      pref_code?: string;
      payload?: { pref_code?: string };
    };
    const code = item.pref_code ?? item.payload?.pref_code;
    if (code) setSelected(String(code));
  };

  if (!data)
    return (
      <div className="empty-page">
        <Waves size={38} />
        <h1>Resort Demand Lab</h1>
        {error ? (
          <>
            <p role="alert">{error}</p>
            <p>
              データ収集・分析を実行してから、画面を再読み込みしてください。
            </p>
            <code>npm run data:refresh</code>
            <button onClick={() => location.reload()}>再読み込み</button>
          </>
        ) : (
          <p className="loading">公開統計を読み込んでいます…</p>
        )}
      </div>
    );

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a
          href="#"
          className="brand"
          onClick={(event) => {
            event.preventDefault();
            setView("overview");
          }}
        >
          <span className="brand-icon">
            <Waves size={24} strokeWidth={1.7} />
          </span>
          <span>
            RESORT<span className="brand-sub">DEMAND LAB</span>
          </span>
        </a>
        <div className="workspace">
          <span className="workspace-mark">R</span>
          <div>
            新規出店リサーチ<small>公開データによる需要分析</small>
          </div>
          <ChevronDown size={14} />
        </div>
        <div className="nav-label">ANALYSIS WORKSPACE</div>
        <nav aria-label="メインナビゲーション">
          <button className={view === "feasibility" ? "nav-item active" : "nav-item"} onClick={() => setView("feasibility")}>
            <MapPin size={18} />
            エリア・価格帯を検証
          </button>
          <button className={view === "investment" ? "nav-item active" : "nav-item"} onClick={() => setView("investment")}>
            <SlidersHorizontal size={18} />
            出店条件と県比較
          </button>
          <button
            className={view === "overview" ? "nav-item active" : "nav-item"}
            onClick={() => setView("overview")}
          >
            <BarChart3 size={18} />
            需要ダッシュボード
            <ChevronRight className="nav-arrow" size={14} />
          </button>
          <button
            className={view === "inbound" ? "nav-item active" : "nav-item"}
            onClick={() => setView("inbound")}
          >
            <Globe2 size={18} />
            インバウンド分析
          </button>
          <button
            className={view === "hypotheses" ? "nav-item active" : "nav-item"}
            onClick={() => setView("hypotheses")}
          >
            <CircleHelp size={18} />
            仮説と検証ステータス<span className="nav-count">10</span>
          </button>
          <button
            className={view === "sources" ? "nav-item active" : "nav-item"}
            onClick={() => setView("sources")}
          >
            <BookOpen size={18} />
            データと出典
          </button>
        </nav>
        <div className="sidebar-progress">
          <span className="tiny-label">CURRENT PHASE</span>
          <div>
            <span className="status-dot" />
            {view === "feasibility" ? "04 / エリア・価格・用地" : view === "investment" ? "03 / 出店条件から比較" : view === "inbound"
              ? "02 / インバウンドを深掘り"
              : "01 / 全国の需要を比較"}
          </div>
          <p>
            47都道府県の実績から、
            <br />
            次の検証候補を見つける。
          </p>
          <div className="progress-track">
            <span />
          </div>
          <small>顕在需要・季節性・国内外需要</small>
        </div>
        <div className="sidebar-bottom">
          <Globe2 size={16} />
          <span>
            公的統計のみを使用
            <br />
            <small>ローカル分析ワークスペース</small>
          </span>
        </div>
      </aside>

      <div className="main-shell">
        <header className="topbar">
          <div className="breadcrumb">
            新規出店リサーチ
            <ChevronRight size={13} />
            <span>
              {view === "feasibility" ? "エリア・価格帯を検証" : view === "investment" ? "出店条件と県比較" : view === "overview"
                ? "需要ダッシュボード"
                : view === "inbound"
                  ? "インバウンド分析"
                  : view === "hypotheses"
                    ? "仮説の検証"
                    : "データと出典"}
            </span>
          </div>
          <span className="local-badge">
            <span />
            LOCAL WORKSPACE
          </span>
        </header>
        <main>
          <div className="page-heading">
            <div>
              <div className="eyebrow">
                {view === "feasibility" ? "AREA FEASIBILITY / PHASE 04" : view === "investment" ? "INVESTMENT CONDITIONS / PHASE 03" : view === "inbound"
                  ? "INBOUND DEMAND / PHASE 02"
                  : "JAPAN RESORT MARKET / PHASE 01"}
              </div>
              <h1>
                {view === "feasibility" ? "県平均の先へ。価格と土地の根拠を確かめる。" : view === "investment" ? "180室の出店を、成立条件から考える。" : view === "overview"
                  ? "次のリゾートを、データから。"
                  : view === "inbound"
                    ? "外国人需要は、地域の空室を埋めるか。"
                    : view === "hypotheses"
                      ? "問いを立て、実績で確かめる。"
                      : "すべての数字に、確かな出典を。"}
              </h1>
              <p>
                {view === "feasibility" ? "実際に売れた単価と稼働率、用地の総額と面積を照合し、候補エリアを絞り込む。" : view === "investment" ? "需要規模・通年性・許容地価をつなげ、県選定の根拠と未検証の条件を比較する。" : view === "overview"
                  ? "全国47都道府県の宿泊需要を、規模・稼働率・季節性から読み解く。"
                  : view === "inbound"
                    ? "季節性の検証、県別の成長、1年先の条件付き予測をつなげる。"
                    : view === "hypotheses"
                      ? "検証できた範囲と、これから確かめることを明らかにします。"
                      : "取得した原本・集計の定義・利用上の制約を確認できます。"}
              </p>
            </div>
            <span className="research-badge">
              <span />
              公開データ分析
            </span>
          </div>

          {view !== "inbound" && view !== "investment" && view !== "feasibility" && (
            <div className="toolbar">
              <div className="period-picker">
                <span>分析対象年</span>
                <label>
                  <select
                    aria-label="分析対象年"
                    value={year}
                    onChange={(event) => setYear(Number(event.target.value))}
                  >
                    {[...data.meta.years]
                      .sort((a, b) => b - a)
                      .map((value) => (
                        <option key={value} value={value}>
                          {value}年
                        </option>
                      ))}
                  </select>
                  <ChevronDown size={14} />
                </label>
                <span className="confirmed-badge">年間確定値</span>
              </div>
              <div className="toolbar-right">
                <span className="update-date">
                  データ生成{" "}
                  {date && !Number.isNaN(date.getTime())
                    ? date.toLocaleDateString("ja-JP")
                    : data.meta.generated_at}
                </span>
                <a
                  className="download-button"
                  href="/data/metrics.csv"
                  title="全対象年・全47都道府県の分析指標を出力"
                  download
                >
                  <ArrowDownToLine size={15} />
                  分析CSV
                </a>
              </div>
            </div>
          )}

          {view === "investment" && (
            <Suspense fallback={<p className="panel-footnote">出店条件の比較画面を読み込んでいます…</p>}>
              <InvestmentAnalysis />
            </Suspense>
          )}
          {view === "feasibility" && (
            <Suspense fallback={<p className="panel-footnote">候補エリアの証拠を読み込んでいます…</p>}>
              <AreaFeasibility />
            </Suspense>
          )}
          {view === "inbound" && (
            <Suspense
              fallback={
                <p className="panel-footnote">分析画面を読み込んでいます…</p>
              }
            >
              <InboundAnalysis />
            </Suspense>
          )}

          {view === "hypotheses" && (
            <p className="panel-footnote">
              仮説の要約は{data.meta.baseline_year}
              年確定値（基準年）。画面上部の分析対象年を変更しても、この要約の対象年は変わりません。
            </p>
          )}

          {view === "overview" && (
            <>
              <section className="kpi-grid" aria-label="全国の主要指標">
                <Kpi
                  label="リゾートホテル延べ宿泊者数"
                  value={man(resortTotal, 0)}
                  unit="万人泊"
                  detail={`${rows.filter((row) => valid(row.resort_guest_nights)).length}都道府県の公表値合計`}
                  icon={<Waves size={17} />}
                />
                <Kpi
                  label="都道府県の平均リゾート稼働率"
                  value={number(
                    average(rows.map((row) => row.annual_resort_occupancy)),
                    1,
                  )}
                  unit="%"
                  detail="県別年間値の単純平均・全国稼働率とは異なる"
                  icon={<BarChart3 size={17} />}
                />
                <Kpi
                  label="需要上位3県の構成比"
                  value={
                    resortTotal && leaders.length
                      ? number(
                          (leaders.reduce(
                            (acc, row) => acc + (row.resort_guest_nights ?? 0),
                            0,
                          ) /
                            resortTotal) *
                            100,
                          1,
                        )
                      : "—"
                  }
                  unit="%"
                  detail={leaders.map((row) => row.pref_name).join("・")}
                  icon={<MapPin size={17} />}
                />
                <Kpi
                  label="比較対象・データカバレッジ"
                  value={String(rows.length)}
                  unit="都道府県"
                  detail={`${year}年1月–12月 / 施設タイプ別の公表統計`}
                  icon={<Check size={17} />}
                />
              </section>

              <div className="section-heading">
                <div>
                  <span className="section-number">01</span>
                  <h2>需要の大きさと、稼働の強さ</h2>
                </div>
                <span className="hypothesis-tag">H1 · 顕在需要</span>
              </div>
              <div className="analysis-grid">
                <section className="panel scatter-panel">
                  <div className="panel-heading">
                    <div>
                      <h3>リゾート需要のポジショニング</h3>
                      <p>延べ宿泊者数 × 年間客室稼働率</p>
                    </div>
                    <span className="mini-tag">47 PREFECTURES</span>
                  </div>
                  <div className="scatter-chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <ScatterChart
                        margin={{ top: 12, right: 25, bottom: 22, left: 0 }}
                      >
                        <CartesianGrid strokeDasharray="3 4" stroke="#e7eae7" />
                        <XAxis
                          type="number"
                          dataKey="demand"
                          name="リゾート延べ宿泊者数"
                          unit="万人泊"
                          tick={{ fontSize: 11, fill: "#7d8886" }}
                          tickLine={false}
                          axisLine={false}
                          tickFormatter={(value) => number(value, 0)}
                        />
                        <YAxis
                          type="number"
                          dataKey="annual_resort_occupancy"
                          name="年間稼働率"
                          unit="%"
                          domain={[0, 100]}
                          tick={{ fontSize: 11, fill: "#7d8886" }}
                          tickLine={false}
                          axisLine={false}
                          width={43}
                        />
                        <ZAxis range={[56, 56]} />
                        <Tooltip
                          cursor={{ strokeDasharray: "3 3" }}
                          content={({ active, payload }) => {
                            const point = payload?.[0]?.payload as
                              Metric | undefined;
                            return active && point ? (
                              <div className="chart-tooltip">
                                <strong>{point.pref_name}</strong>
                                <span>
                                  リゾート需要 {man(point.resort_guest_nights)}{" "}
                                  万人泊
                                </span>
                                <span>
                                  年間稼働率{" "}
                                  {pct(point.annual_resort_occupancy)}
                                </span>
                              </div>
                            ) : null;
                          }}
                        />
                        <Scatter
                          isAnimationActive={false}
                          name="都道府県"
                          data={scatter.filter(
                            (row) => row.pref_code !== current?.pref_code,
                          )}
                          fill="#87b3a6"
                          fillOpacity={0.7}
                          onClick={selectScatterPoint}
                          style={{ cursor: "pointer" }}
                        />
                        <Scatter
                          isAnimationActive={false}
                          name="選択中"
                          data={scatter.filter(
                            (row) => row.pref_code === current?.pref_code,
                          )}
                          fill="#d6864a"
                        />
                      </ScatterChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="chart-caption">
                    <span>
                      <i className="legend-dot teal" />
                      都道府県
                      <i className="legend-dot orange" />
                      選択中の地域
                    </span>
                    <small>点をクリックして地域を選択</small>
                  </div>
                </section>
                <section className="panel insight-panel">
                  <div className="panel-heading">
                    <div>
                      <span className="tiny-label">FOCUS AREA</span>
                      <h3>地域の需要を深く見る</h3>
                    </div>
                    <MapPin size={18} />
                  </div>
                  <label className="pref-select">
                    <select
                      aria-label="注目する都道府県"
                      value={current?.pref_code ?? ""}
                      onChange={(event) => setSelected(event.target.value)}
                    >
                      {heatRows.map((row) => (
                        <option key={row.pref_code} value={row.pref_code}>
                          {row.pref_name}
                        </option>
                      ))}
                    </select>
                    <ChevronDown size={17} />
                  </label>
                  <div className="focus-stat">
                    <span>リゾートホテル延べ宿泊者数</span>
                    <strong>
                      {man(current?.resort_guest_nights, 0)}
                      <small>万人泊</small>
                    </strong>
                  </div>
                  <div className="focus-metrics">
                    <div>
                      <span>年間稼働率</span>
                      <strong>{pct(current?.annual_resort_occupancy)}</strong>
                    </div>
                    <div>
                      <span>閑散期3か月の稼働率</span>
                      <strong>{pct(current?.low_month_occupancy)}</strong>
                    </div>
                    <div>
                      <span>2019年比・リゾート人泊</span>
                      <strong
                        className={
                          valid(current?.growth_2019) && current.growth_2019 > 0
                            ? "positive"
                            : ""
                        }
                      >
                        {signed(current?.growth_2019)}
                      </strong>
                    </div>
                  </div>
                  <div className="rank-comparison">
                    <span>
                      全施設の需要順位 <b>{current?.rank_total ?? "—"}位</b>
                    </span>
                    <ArrowRight size={15} />
                    <span>
                      リゾートの需要順位 <b>{current?.rank_resort ?? "—"}位</b>
                    </span>
                  </div>
                  <p className="quiet-note">
                    施設タイプを絞ると、地域の見え方が変わります。観測需要には既存供給の影響が含まれます。
                  </p>
                </section>
              </div>

              <section className="panel ranking-panel">
                <div className="panel-heading">
                  <div>
                    <h3>都道府県を比較する</h3>
                    <p>指標ごとに並べ替えて、地域の強みを見つける</p>
                  </div>
                  <div className="search-field">
                    <Search size={15} />
                    <input
                      aria-label="都道府県を検索"
                      placeholder="都道府県を検索"
                      value={search}
                      onChange={(event) => setSearch(event.target.value)}
                    />
                  </div>
                </div>
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th className="rank-col">リゾート順位</th>
                        <SortTh
                          field="pref_name"
                          current={sort}
                          ascending={ascending}
                          onSort={changeSort}
                        >
                          都道府県
                        </SortTh>
                        <SortTh
                          field="resort_guest_nights"
                          current={sort}
                          ascending={ascending}
                          onSort={changeSort}
                        >
                          リゾート延べ宿泊者数<small>万人泊</small>
                        </SortTh>
                        <SortTh
                          field="annual_resort_occupancy"
                          current={sort}
                          ascending={ascending}
                          onSort={changeSort}
                        >
                          年間稼働率
                        </SortTh>
                        <SortTh
                          field="low_month_occupancy"
                          current={sort}
                          ascending={ascending}
                          onSort={changeSort}
                        >
                          閑散期稼働率<small>下位3か月の平均</small>
                        </SortTh>
                        <SortTh
                          field="resort_share"
                          current={sort}
                          ascending={ascending}
                          onSort={changeSort}
                        >
                          リゾート構成比
                        </SortTh>
                        <SortTh
                          field="growth_2019"
                          current={sort}
                          ascending={ascending}
                          onSort={changeSort}
                        >
                          2019年比<small>リゾート人泊</small>
                        </SortTh>
                      </tr>
                    </thead>
                    <tbody>
                      {sorted.map((row) => (
                        <tr
                          key={row.pref_code}
                          className={
                            row.pref_code === current?.pref_code
                              ? "selected-row"
                              : ""
                          }
                        >
                          <td className="rank-col">
                            {row.rank_resort == null
                              ? "—"
                              : number(row.rank_resort)}
                          </td>
                          <td>
                            <button
                              className="pref-button"
                              onClick={() => setSelected(row.pref_code)}
                            >
                              {row.pref_name}
                              {row.pref_code === current?.pref_code && (
                                <span className="selected-dot" />
                              )}
                            </button>
                          </td>
                          <td className="demand-cell">
                            <span>{man(row.resort_guest_nights)}</span>
                            <i
                              style={{
                                width: `${valid(row.resort_guest_nights) && leaders[0]?.resort_guest_nights ? Math.max(2, (row.resort_guest_nights / leaders[0].resort_guest_nights) * 86) : 0}%`,
                              }}
                            />
                          </td>
                          <td>{pct(row.annual_resort_occupancy)}</td>
                          <td>{pct(row.low_month_occupancy)}</td>
                          <td>{pct(row.resort_share)}</td>
                          <td
                            className={
                              valid(row.growth_2019) && row.growth_2019 > 0
                                ? "positive"
                                : ""
                            }
                          >
                            {signed(row.growth_2019)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {!sorted.length && (
                    <p className="no-results">該当する都道府県はありません。</p>
                  )}
                </div>
                <div className="table-footer">
                  <span>
                    {sorted.length} / {rows.length}都道府県を表示
                  </span>
                  <span>
                    「—」は未公表・欠測。数値のゼロとは区別しています。
                  </span>
                </div>
              </section>

              <div className="section-heading">
                <div>
                  <span className="section-number">02</span>
                  <h2>季節の波と、需要の組み合わせ</h2>
                </div>
                <span className="hypothesis-tag">H6 · H9</span>
              </div>
              <section className="panel">
                <div className="panel-heading">
                  <div>
                    <h3>ひと目で見る、47都道府県の季節性</h3>
                    <p>リゾートホテルの月別客室稼働率 / {year}年</p>
                  </div>
                  <div className="heat-legend">
                    <span>低</span>
                    <i />
                    <span>高</span>
                    <span className="missing-box" />
                    欠測
                  </div>
                </div>
                <div className="heatmap-scroll">
                  <div className="heatmap-grid">
                    <span className="heat-pref">都道府県</span>
                    {Array.from({ length: 12 }, (_, index) => (
                      <span className="heat-month" key={index}>
                        {index + 1}月
                      </span>
                    ))}
                    {heatRows.map((row) => (
                      <div className="heat-row" key={row.pref_code}>
                        <button
                          className={`heat-pref ${row.pref_code === current?.pref_code ? "heat-selected" : ""}`}
                          onClick={() => setSelected(row.pref_code)}
                        >
                          {row.pref_name}
                        </button>
                        {Array.from({ length: 12 }, (_, index) => {
                          const value = heatIndex.get(
                            `${row.pref_code}-${index + 1}`,
                          );
                          return (
                            <button
                              key={index}
                              className="heat-cell"
                              title={`${row.pref_name} ${index + 1}月：${pct(value)}`}
                              aria-label={`${row.pref_name} ${index + 1}月 稼働率 ${pct(value)}`}
                              style={{
                                background: valid(value)
                                  ? `hsl(162 29% ${96 - value * 0.61}%)`
                                  : "#f0efeb",
                                color:
                                  valid(value) && value >= 62
                                    ? "#fff"
                                    : "#3c6960",
                              }}
                              onClick={() => setSelected(row.pref_code)}
                            >
                              {valid(value) ? Math.round(value) : "—"}
                            </button>
                          );
                        })}
                      </div>
                    ))}
                  </div>
                </div>
                <p className="panel-footnote">
                  年稼働率には公式年間値を使用。月次率の単純平均から年間稼働率を算出していません。
                </p>
              </section>

              <section className="panel monthly-panel">
                <div className="panel-heading">
                  <div>
                    <h3>
                      {current?.pref_name ?? "選択地域"}
                      の国内客・外国人客の月次需要
                    </h3>
                    <p>
                      {scope === "resort" ? "リゾートホテル" : "全宿泊施設"}
                      の延べ宿泊者数 / 万人泊
                    </p>
                  </div>
                  <div className="segmented" aria-label="月次需要の施設範囲">
                    <button
                      className={scope === "resort" ? "active" : ""}
                      onClick={() => setScope("resort")}
                    >
                      リゾート
                    </button>
                    <button
                      className={scope === "all" ? "active" : ""}
                      onClick={() => setScope("all")}
                    >
                      全施設
                    </button>
                  </div>
                </div>
                <div className="monthly-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart
                      data={monthly}
                      margin={{ top: 8, right: 18, left: 0, bottom: 0 }}
                    >
                      <CartesianGrid
                        strokeDasharray="3 4"
                        vertical={false}
                        stroke="#e7eae7"
                      />
                      <XAxis
                        dataKey="name"
                        tick={{ fontSize: 11, fill: "#7d8886" }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <YAxis
                        tick={{ fontSize: 11, fill: "#7d8886" }}
                        axisLine={false}
                        tickLine={false}
                        width={43}
                      />
                      <Tooltip
                        formatter={(value, name) => [
                          `${number(typeof value === "number" ? value : null, 1)}万人泊`,
                          name,
                        ]}
                        contentStyle={{
                          border: "1px solid #e6e9e5",
                          borderRadius: 10,
                          fontSize: 12,
                        }}
                      />
                      <Legend
                        iconType="circle"
                        iconSize={7}
                        wrapperStyle={{ fontSize: 12, paddingTop: 10 }}
                      />
                      <Line
                        isAnimationActive={false}
                        type="monotone"
                        dataKey="domestic"
                        name="国内客"
                        stroke="#327b69"
                        strokeWidth={2.5}
                        dot={{
                          r: 3,
                          fill: "#327b69",
                          stroke: "#fff",
                          strokeWidth: 2,
                        }}
                        connectNulls={false}
                      />
                      <Line
                        isAnimationActive={false}
                        type="monotone"
                        dataKey="inbound"
                        name="外国人客"
                        stroke="#d28d58"
                        strokeWidth={2.5}
                        dot={{
                          r: 3,
                          fill: "#d28d58",
                          stroke: "#fff",
                          strokeWidth: 2,
                        }}
                        connectNulls={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
                <div className="monthly-insight">
                  <span className="mini-tag">季節変動の相関</span>
                  <strong>
                    {number(
                      scope === "resort"
                        ? current?.resort_domestic_inbound_correlation
                        : current?.domestic_inbound_correlation,
                      2,
                    )}
                  </strong>
                  <p>
                    12か月の月別人泊数の相関。負の値はピークの補完の手掛かりですが、因果効果や将来の安定性を示すものではありません。
                  </p>
                </div>
              </section>

              <div className="section-heading">
                <div>
                  <span className="section-number">03</span>
                  <h2>仮定を変えて、売上の幅を見る</h2>
                </div>
                <span className="hypothesis-tag">SCENARIO</span>
              </div>
              <section className="panel scenario-panel">
                <div className="scenario-heading">
                  <SlidersHorizontal size={21} />
                  <div>
                    <h3>年間客室売上シミュレーション</h3>
                    <p>
                      新設ホテルの規模・価格・稼働率を任意に設定する計算シナリオ
                    </p>
                  </div>
                </div>
                <div className="scenario-content">
                  <div className="scenario-controls">
                    <label>
                      <span>
                        客室数 <b>{number(rooms)}室</b>
                      </span>
                      <input
                        type="range"
                        aria-label="客室数"
                        min="20"
                        max="300"
                        step="10"
                        value={rooms}
                        onChange={(event) =>
                          setRooms(Number(event.target.value))
                        }
                      />
                      <small>
                        20室<span>300室</span>
                      </small>
                    </label>
                    <label>
                      <span>
                        平均客室単価（ADR）<b>¥{number(adr)}</b>
                      </span>
                      <input
                        type="range"
                        aria-label="平均客室単価 ADR"
                        min="10000"
                        max="100000"
                        step="1000"
                        value={adr}
                        onChange={(event) => setAdr(Number(event.target.value))}
                      />
                      <small>
                        ¥10,000<span>¥100,000</span>
                      </small>
                    </label>
                    <label>
                      <span>
                        仮定する客室稼働率 <b>{occupancy}%</b>
                      </span>
                      <input
                        type="range"
                        aria-label="仮定する客室稼働率"
                        min="10"
                        max="100"
                        step="1"
                        value={occupancy}
                        onChange={(event) =>
                          setOccupancy(Number(event.target.value))
                        }
                      />
                      <small>
                        10%<span>100%</span>
                      </small>
                    </label>
                  </div>
                  <div className="scenario-result">
                    <span>仮定に基づく年間客室売上</span>
                    <strong>
                      {number(scenarioRevenue / 100000000, 2)}
                      <small>億円</small>
                    </strong>
                    <div>
                      {rooms}室 × 365日 × {occupancy}% × ¥{number(adr)}
                    </div>
                    <p>
                      費用・館内売上・市場獲得率は含めていません。地域の観測値から新設ホテルの実績を予測した数値ではありません。
                    </p>
                  </div>
                </div>
              </section>
              <div className="next-step">
                <div>
                  <span className="tiny-label">NEXT RESEARCH</span>
                  <h3>数字の先に、確かめるべき問いがある。</h3>
                  <p>
                    日帰り転換・商圏・消費単価・商品適合性は、追加データで順に検証します。
                  </p>
                </div>
                <button onClick={() => setView("hypotheses")}>
                  検証ロードマップを見る
                  <ArrowRight size={16} />
                </button>
              </div>
            </>
          )}

          {view === "hypotheses" && (
            <div className="hypothesis-list">
              {data.hypotheses.map((hypothesis) => (
                <section key={hypothesis.id} className="panel hypothesis-card">
                  <div className="panel-heading">
                    <div className="hypothesis-title">
                      <span>{hypothesis.id}</span>
                      <h3>{hypothesis.title}</h3>
                    </div>
                    <span
                      className={`status-badge ${hypothesis.status === "pending" ? "pending" : ""}`}
                    >
                      {(
                        {
                          descriptive: "記述分析を実施",
                          partial: "一部を分析",
                          pending: "追加データ待ち",
                        } as Record<string, string>
                      )[hypothesis.status] ?? hypothesis.status}
                    </span>
                  </div>
                  <p className="hypothesis-summary">{hypothesis.summary}</p>
                  {hypothesis.evidence?.length > 0 && (
                    <div className="evidence-grid">
                      {hypothesis.evidence.map((evidence, index) => (
                        <div key={index}>
                          <span>{evidence.label}</span>
                          <strong>{evidence.value}</strong>
                        </div>
                      ))}
                    </div>
                  )}
                  {hypothesis.limitations?.length > 0 && (
                    <div className="limitations">
                      <strong>解釈の範囲</strong>
                      <ul>
                        {hypothesis.limitations.map((limitation, index) => (
                          <li key={index}>{limitation}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </section>
              ))}
            </div>
          )}

          {view === "sources" && (
            <>
              <section className="panel sources-intro">
                <BookOpen size={25} />
                <div>
                  <h3>原本から可視化まで、再現できる分析に。</h3>
                  <p>
                    データは観光庁の公開Excelを取得し、都道府県コードと年月で整形しています。出典Markdown・取得日時・SHA-256を保存し、欠測や秘匿をゼロに置き換えずに扱います。
                  </p>
                </div>
                <a
                  className="download-button"
                  href="/data/prefecture_month.csv"
                  download
                >
                  <ArrowDownToLine size={15} />
                  月次CSV
                </a>
              </section>
              <div className="source-grid">
                {data.sources.map((source, index) => (
                  <section
                    className="panel source-card"
                    key={`${source.source_id}-${source.year}-${index}`}
                  >
                    <div className="source-top">
                      <span className="source-id">{source.source_id}</span>
                      <span className="confirmed-badge">{source.year}年</span>
                    </div>
                    <h3>{source.title}</h3>
                    {source.usage && (
                      <p className="source-usage">{source.usage}</p>
                    )}
                    <p>{source.tables?.join(" / ")}</p>
                    <dl>
                      <div>
                        <dt>取得日時</dt>
                        <dd>{source.downloaded_at}</dd>
                      </div>
                      <div>
                        <dt>SHA-256</dt>
                        <dd className="hash" title={source.sha256}>
                          {source.sha256}
                        </dd>
                      </div>
                    </dl>
                    <div className="source-links">
                      <a href={source.url} target="_blank" rel="noreferrer">
                        取得ファイル
                        <ArrowUpRight size={14} />
                      </a>
                      <a
                        href={source.landing_url}
                        target="_blank"
                        rel="noreferrer"
                      >
                        公表ページ
                        <ArrowUpRight size={14} />
                      </a>
                    </div>
                  </section>
                ))}
              </div>
              <section className="panel definition-panel">
                <h3>比較するときの共通ルール</h3>
                <div>
                  <p>
                    <b>人泊と人数を区別</b>
                    <span>
                      延べ宿泊者数は「人泊」。日帰り旅行者数と直接合算して宿泊転換率にはしません。
                    </span>
                  </p>
                  <p>
                    <b>年間稼働率は公式値</b>
                    <span>
                      販売可能客室泊数が異なるため、月次稼働率の単純平均を年間値の代わりに使いません。
                    </span>
                  </p>
                  <p>
                    <b>支出とADRを区別</b>
                    <span>
                      旅行者1人の宿泊費は、客室1室泊の売上単価とは異なります。
                    </span>
                  </p>
                  <p>
                    <b>観測需要と新規需要を区別</b>
                    <span>
                      公表統計は既存供給下の実績。新設ホテルが獲得できる需要を直接示しません。
                    </span>
                  </p>
                </div>
              </section>
            </>
          )}

          <footer>
            <span className="footer-logo">
              <Waves size={15} />
              RESORT DEMAND LAB
            </span>
            <p>
              需要ポテンシャルの探索。投資採算・個別ホテルの業績を確定する分析ではありません。
            </p>
            <span>
              {view === "feasibility" ? "価格実績・用地原本 / PHASE 04" : view === "investment" ? "2025需要 / 2026地価 / PHASE 03" : view === "inbound"
                ? "2015–2026 / PHASE 02"
                : `${year} / PHASE 01`}
            </span>
          </footer>
        </main>
      </div>
    </div>
  );
}

function Kpi({
  label,
  value,
  unit,
  detail,
  icon,
}: {
  label: string;
  value: string;
  unit: string;
  detail: string;
  icon: React.ReactNode;
}) {
  return (
    <div className="kpi-card">
      <div className="kpi-label">
        {label}
        <span>{icon}</span>
      </div>
      <div className="kpi-value">
        {value}
        <small>{unit}</small>
      </div>
      <p>{detail}</p>
    </div>
  );
}
function SortTh({
  children,
  field,
  current,
  ascending,
  onSort,
}: {
  children: React.ReactNode;
  field: keyof Metric;
  current: keyof Metric;
  ascending: boolean;
  onSort: (key: keyof Metric) => void;
}) {
  return (
    <th>
      <button onClick={() => onSort(field)}>
        {children}
        <span
          className={field === current ? "sort-marker selected" : "sort-marker"}
        >
          {field === current && ascending ? "↑" : "↓"}
        </span>
      </button>
    </th>
  );
}
