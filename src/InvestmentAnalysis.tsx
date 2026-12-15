import { useEffect, useMemo, useState } from "react";
import { ArrowDownToLine, ArrowUpRight } from "lucide-react";
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import "./investment.css";

type N = number | null;
type History = {
  pref_code: string; pref_name: string; year: number;
  reference_occupancy_pct: N; official_annual_occupancy_pct: N; low3_occupancy_pct: N;
  resort_sold_room_nights: N; required_market_share_at_70_pct: N;
};
type Inbound = {
  inbound_2025: N; actual_growth_2025_pct: N; combined_cv_reduction_pct: N;
  inbound_to_domestic_cv: N; foreign_share_in_domestic_low3_pct: N;
  forecast_comparable_growth_pct: N; forecast_wape_pct: N;
};
type Metric = History & {
  reference_low_2023to2025_pct: N; demand_frontier: boolean;
  inbound_evidence: Inbound;
};
type Source = { source_id: string; title: string; url: string; landing_url: string; downloaded_at: string; sha256: string };
type Data = {
  meta: { baseline_year: number; generated_at: string }; metrics: Metric[]; history: History[];
  monthly: { pref_code: string; year: number; month: number; reference_occupancy_pct: N }[];
  areas: { area_id: string; pref_code: string; area_name: string; total_guest_nights: N; inbound_guest_nights: N; share_of_pref_all_facility_pct: N; municipalities: { name: string }[] }[];
  land_reference_points: { point_id: string; pref_code: string; address: string; price_yen_m2: number; area_m2: number; use_code: string; use_detail: string; neighborhood: string }[];
  land_audit: { all_point_count: number; hospitality_count: number; hospitality_area_ge10000_count: number };
  decision_rules: { question: string; evidence: string; comparison: string; limit: string }[];
  sources: Source[];
};
const n = (v: N | undefined, digits = 1) => v == null ? "—" : v.toLocaleString("ja-JP", { maximumFractionDigits: digits, minimumFractionDigits: digits });
const pct = (v: N, digits = 1) => v == null ? "—" : `${n(v, digits)}%`;
const colors = ["#086f68", "#d78130", "#557aab", "#91639c"];
const annualProfit = (occ: number) => 180 * 365 * 45000 * 0.35 * occ / 100;
const investment = (land: number) => 9e9 + 30000 * land;
const ceiling = (occ: N, rate: number) => occ == null ? null : (annualProfit(occ) / (rate / 100) - 9e9) / 30000;
const required = (land: number, rate: number) => investment(land) * rate / 100 / annualProfit(100) * 100;
type SortKey = "reference_occupancy_pct" | "low3_occupancy_pct" | "required_market_share_at_70_pct" | "reference_low_2023to2025_pct";

export default function InvestmentAnalysis() {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState("47");
  const [comparison, setComparison] = useState("12");
  const [rate, setRate] = useState(6);
  const [land, setLand] = useState(50000);
  const [scenario, setScenario] = useState(70);
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<SortKey>("reference_occupancy_pct");
  useEffect(() => {
    const controller = new AbortController();
    fetch("/data/investment.json", { signal: controller.signal }).then(r => {
      if (!r.ok) throw new Error(`分析データを読み込めません（${r.status}）`);
      return r.json();
    }).then((value: Data) => {
      if (value.metrics?.length !== 47 || !value.meta) throw new Error("投資比較データの形式を確認してください");
      setData(value);
    }).catch(e => { if (e.name !== "AbortError") setError(String(e.message)); });
    return () => controller.abort();
  }, []);
  const rows = useMemo(() => data?.metrics.filter(r => r.pref_name.includes(search.trim())).sort((a, b) => {
    const av = a[sort], bv = b[sort];
    return av == null ? bv == null ? 0 : 1 : bv == null ? -1 : sort === "required_market_share_at_70_pct" ? av - bv : bv - av;
  }) ?? [], [data, search, sort]);
  if (!data) return <div className="panel inv-loading">{error ? <p role="alert">{error}。取得・分析を再実行して再読み込みしてください。</p> : "出店条件と比較データを読み込んでいます…"}</div>;
  const current = data.metrics.find(r => r.pref_code === selected)!;
  const other = data.metrics.find(r => r.pref_code === comparison)!;
  const occ = current.reference_occupancy_pct;
  const need = required(land, rate);
  const allowance = ceiling(occ, rate);
  const evidence = current.inbound_evidence;
  const areaRows = data.areas.filter(r => r.pref_code === selected);
  const points = data.land_reference_points.filter(r => r.pref_code === selected);
  const history = data.history.filter(r => r.pref_code === selected);
  const monthly = Array.from({ length: 12 }, (_, i) => {
    const row: Record<string, number | null> = { month: i + 1 };
    for (const year of [2023, 2024, 2025]) row[String(year)] = data.monthly.find(r => r.pref_code === selected && r.year === year && r.month === i + 1)?.reference_occupancy_pct ?? null;
    return row;
  });
  const comparisonRows = [current, other].filter((r, i, all) => all.findIndex(a => a.pref_code === r.pref_code) === i);
  const curve = Array.from({ length: 21 }, (_, i) => {
    const row: Record<string, number | null> = { price: i };
    for (const county of comparisonRows) row[county.pref_name] = county.reference_occupancy_pct == null ? null : annualProfit(county.reference_occupancy_pct) / investment(i * 10000) * 100;
    return row;
  });
  const parity = occ != null && other.reference_occupancy_pct != null && annualProfit(occ) > 0
    ? (annualProfit(other.reference_occupancy_pct) / annualProfit(occ) * investment(land) - 9e9) / 30000 : null;
  return <div className="investment-study">
    <section className="inv-brief" aria-label="確認済みの事業条件">
      <div><span className="eyebrow">CONFIRMED PROJECT BRIEF</span><h2>県ごとに違うのは、稼働率と地価。</h2><p>全国40施設の運営経験と、自然・食・文化を泊まる体験にする強みを生かす出店先を探します。</p></div>
      <div className="inv-fixed"><span><b>180</b> 室</span><span><b>30,000</b> ㎡</span><span><b>45,000</b> 円 / 室泊</span><span>建設費 <b>90</b> 億円</span><span>運営費 <b>売上の65%</b></span></div>
      <p className="inv-note">土地代を含めた単純利回りを比較。目標利回りは未定です。地域の全価格帯の稼働実績は、新設180室・45,000円の商品が獲得する稼働率の予測ではありません。</p>
    </section>

    <div className="inv-reasoning">{data.decision_rules.map((r, i) => <article key={r.question}><span>0{i + 1}</span><h3>{r.question}</h3><small>根拠：{r.evidence}</small><p>{r.comparison}</p></article>)}</div>
    <section className="panel inv-conclusion">
      <h2>需要面の比較基準は、千葉と沖縄。</h2>
      <p>2025年の年参照稼働率・低い3か月の稼働率・市場の利用室泊数の3軸で、他県がすべて同等以上かつ一つ以上優れる県を除くと、この2県が残ります。地価や商品への適合で、ほかの県が有利になる余地があります。</p>
      <p>千葉は全施設人泊の約77%が北西部・北東部。房総の立地に県平均の高稼働を割り当てず、沖縄も北部・中部・南部・離島を分けて確認します。</p>
      <div className="inv-warning"><b>年間稼働率が同じなら、季節配分だけで年間利益は増えません。</b> 今回は単価固定、費用率65%なので、通年性は下振れと運営の適合を測る別の軸です。</div>
    </section>

    <section className="panel inv-controls" aria-label="投資比較の仮定">
      <label>注目する県<select aria-label="出店比較の都道府県" value={selected} onChange={e => setSelected(e.target.value)}>{data.metrics.map(r => <option key={r.pref_code} value={r.pref_code}>{r.pref_name}</option>)}</select></label>
      <label>比較利回り（仮定）<select aria-label="比較利回り" value={rate} onChange={e => setRate(Number(e.target.value))}>{[4, 6, 8, 10].map(r => <option key={r} value={r}>{r}%</option>)}</select></label>
      <label>共通地価のケース（円/㎡）<input aria-label="仮定の共通地価" type="number" min="0" max="1000000" step="1000" value={land} onChange={e => setLand(Math.max(0, Math.min(1000000, Number(e.target.value) || 0)))} /></label>
      <p>地価は実際の県別取得価格ではありません。全県に同じ仮定を置き、稼働率差を見比べます。</p>
    </section>
    <div className="inv-kpis" aria-label="投資境界の試算">
      <Stat label={`${current.pref_name}｜年参照稼働率`} value={pct(occ)} detail={`公式年間率 ${pct(current.official_annual_occupancy_pct)}。固定室数用に月の日数で加重。`} />
      <Stat label={`${rate}%の比較利回りに必要な稼働率`} value={pct(need)} detail={need > 100 ? "100%を超えるため、この費用・単価では成立しないケース。" : `建設＋仮定の土地代 ${n(investment(land) / 1e8)}億円。`} />
      <Stat label={`${rate}%に対応する許容地価`} value={allowance == null ? "—" : `${n(allowance, 0)} 円/㎡`} detail={allowance != null && allowance < 0 ? "負の値：土地が0円でも、この利回りに届かない。" : "年参照稼働率を仮定した逆算。実際の土地価格ではない。"} />
      <Stat label="共通地価での単純利回り" value={occ == null ? "—" : pct(annualProfit(occ) / investment(land) * 100, 2)} detail={`3年の低位稼働なら ${current.reference_low_2023to2025_pct == null ? "—" : pct(annualProfit(current.reference_low_2023to2025_pct) / investment(land) * 100, 2)}。将来の下限ではない。`} />
    </div>

    <section className="panel inv-table-panel">
      <div className="panel-heading"><div><h2>47都道府県を、同じ事業条件で比較</h2><p>2025年確定値。低3か月＝月次率の低い3値の平均。70%目標は市場規模を見る共通例です。</p></div><a href="/data/investment_metrics.csv" download className="download-button"><ArrowDownToLine size={15} />47県CSV</a></div>
      <div className="inv-table-tools"><input aria-label="出店比較の県名検索" placeholder="都道府県を検索" value={search} onChange={e => setSearch(e.target.value)} /><select aria-label="出店比較の並び順" value={sort} onChange={e => setSort(e.target.value as SortKey)}><option value="reference_occupancy_pct">年参照稼働率が高い順</option><option value="low3_occupancy_pct">低3か月の稼働率が高い順</option><option value="reference_low_2023to2025_pct">3年の低位実績が高い順</option><option value="required_market_share_at_70_pct">必要市場獲得比率が小さい順</option></select></div>
      <div className="inv-scroll"><table className="inv-pref-table"><thead><tr><th>都道府県</th><th>年参照率</th><th>低3か月</th><th>3年の低位年</th><th>70%に必要な<br />市場獲得比率</th><th>{rate}%許容地価<br />円/㎡</th><th>必要な稼働差<br />ポイント</th></tr></thead><tbody>{rows.map(r => <tr key={r.pref_code} className={r.pref_code === selected ? "inv-selected" : ""}><td><button onClick={() => setSelected(r.pref_code)}>{r.pref_name}</button>{r.demand_frontier && <span className="inv-tag">需要非劣位</span>}</td><td>{pct(r.reference_occupancy_pct)}</td><td>{pct(r.low3_occupancy_pct)}</td><td>{pct(r.reference_low_2023to2025_pct)}</td><td>{pct(r.required_market_share_at_70_pct, 2)}</td><td>{n(ceiling(r.reference_occupancy_pct, rate), 0)}</td><td>{r.reference_occupancy_pct == null ? "—" : `${need - r.reference_occupancy_pct >= 0 ? "+" : ""}${n(need - r.reference_occupancy_pct)}`}</td></tr>)}</tbody></table>{!rows.length && <p>一致する県はありません。</p>}</div>
      <p className="inv-note">市場獲得比率＝180室×365日×70%÷既存リゾート利用室泊数。低い値でも獲得可能性は未証明です。100%超は既存市場より大きい必要規模を示します。必要な稼働差＝比較利回りに必要な率−年参照率。</p>
    </section>

    <div className="inv-two-column">
      <section className="panel inv-month-panel"><div className="panel-heading"><div><h2>{current.pref_name}の通年性</h2><p>県全体のリゾート客室稼働率。2023〜2025年、月次確定値。</p></div></div>
        <div className="inv-chart"><ResponsiveContainer width="100%" height="100%"><LineChart data={monthly}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="month" unit="月" /><YAxis domain={[0, 100]} unit="%" width={46} /><Tooltip formatter={v => pct(Number(v))} /><Legend />{[2023, 2024, 2025].map((year, i) => <Line key={year} dataKey={String(year)} name={`${year}年`} stroke={colors[i]} dot={false} isAnimationActive={false} strokeWidth={year === 2025 ? 3 : 1.5} />)}</LineChart></ResponsiveContainer></div>
        <div className="inv-history">{history.map(r => <span key={r.year}>{r.year}年 <b>{pct(r.reference_occupancy_pct)}</b></span>)}</div>
        <p className="inv-note">年参照率は月の日数で加重し、固定180室へ換算。地域の供給量で重みが変わる公式年間率とは一致しない場合があります。2019年はコロナ前の参考です。</p>
      </section>
      <section className="panel inv-parity-panel"><div className="panel-heading"><div><h2>地価で、優位はどこで入れ替わるか</h2><p>各県の年参照稼働率を使う条件付き比較。</p></div></div>
        <label className="inv-inline-select">比較先<select aria-label="地価逆転条件の比較先" value={comparison} onChange={e => setComparison(e.target.value)}>{data.metrics.map(r => <option key={r.pref_code} value={r.pref_code}>{r.pref_name}</option>)}</select></label>
        <div className="inv-chart"><ResponsiveContainer width="100%" height="100%"><LineChart data={curve}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="price" unit="万" /><YAxis unit="%" width={46} /><Tooltip labelFormatter={v => `地価 ${v}万円/㎡`} formatter={v => pct(Number(v), 2)} /><Legend /><ReferenceLine y={rate} stroke="#83948b" strokeDasharray="4 4" />{comparisonRows.map((r, i) => <Line key={r.pref_code} dataKey={r.pref_name} stroke={colors[i]} dot={false} isAnimationActive={false} strokeWidth={2} />)}</LineChart></ResponsiveContainer></div>
        <p className="inv-parity">{current.pref_name}の地価を<b>{n(land, 0)}円/㎡</b>とすると、{other.pref_name}が同じ利回りとなる地価は<b>{n(parity, 0)}円/㎡</b>。</p><p className="inv-note">比較先はこの価格より安ければ利回りで上回ります。負の値なら土地0円でも追いつきません。曲線は両県に同一価格を置いた場合、上の境界値は2県の異なる価格を比較した場合です。</p>
      </section>
    </div>

    <section className="panel inv-scenario-panel"><div className="panel-heading"><div><h2>必要な稼働率から、投資条件を考える</h2><p>地域実績とは別の算術ケース。稼働率を動かし、売上・利益・回収の関係を確認。</p></div><label>仮定の年間稼働率 {scenario}%<input aria-label="新設ホテルの仮定稼働率" type="range" min="0" max="100" step="1" value={scenario} onChange={e => setScenario(Number(e.target.value))} /></label></div>
      <div className="inv-scenario-stats"><Stat label="年間売上" value={`${n(180 * 365 * 45000 * scenario / 100 / 1e8, 3)} 億円`} detail="1室1泊45,000円。付帯売上は追加しない。" /><Stat label="指定運営費控除後の利益" value={`${n(annualProfit(scenario) / 1e8, 3)} 億円`} detail="売上×35%。純利益・キャッシュフローとは異なる。" /><Stat label="単純回収年数" value={scenario > 0 ? `${n(investment(land) / annualProfit(scenario))} 年` : "回収なし"} detail="建設90億円＋仮定の土地代。税・金利・更新投資は別途未設定。" /></div>
      <p className="inv-note">稼働率1ポイントは年間利益約1,035万円。比較利回り{rate}%では地価約{n((ceiling(71, rate)! - ceiling(70, rate)!), 0)}円/㎡の差と交換できます。資本金30億円は調達余力・手元現金とは別です。</p>
    </section>

    <section className="panel inv-inbound-panel"><div className="panel-heading"><div><h2>インバウンドは、年間需要と閑散期に寄与するか</h2><p>{current.pref_name}｜リゾートホテル限定。既存分析を投資判断の補助証拠として接続。</p></div><a href="#inbound" className="download-button">時系列の詳細<ArrowUpRight size={15} /></a></div>
      <div className="inv-evidence"><Stat label="2025年の外国人延べ宿泊" value={`${n(evidence.inbound_2025 == null ? null : evidence.inbound_2025 / 10000)} 万人泊`} detail={`2024年比 ${pct(evidence.actual_growth_2025_pct)}。増加は自社獲得を意味しない。`} /><Stat label="合計需要CVの減少率" value={pct(evidence.combined_cv_reduction_pct)} detail="国内だけと比較。正＝相対変動縮小、負＝拡大。日数調整済み。" /><Stat label="国内閑散3か月の外国人配分" value={pct(evidence.foreign_share_in_domestic_low3_pct)} detail="年間外国人人泊のうち、国内客の少ない3か月に泊まった割合。国内の少なさは1日平均で判定。" /></div>
      <p>2027年1〜9月の外国人需要の条件付き見通し：{pct(evidence.forecast_comparable_growth_pct)}（2026年同期間比）。過去検証WAPE：{pct(evidence.forecast_wape_pct)}。</p>
      <p className="inv-note">外国人の人泊増加を、この新設ホテルの室泊や稼働率へ直接足していません。1室人数・供給変化・自社の獲得比率が必要です。2026年の調査変更後は9か月しかなく、予測誤差もあるため、成長率最大の県を投資先とする根拠には使いません。</p>
    </section>

    <section className="panel inv-area-panel"><div className="panel-heading"><div><h2>{current.pref_name}の県内エリアを照合</h2><p>2025年広域130区分。全施設の延べ宿泊者数で、リゾート限定・45,000円帯ではありません。</p></div></div>
      <div className="inv-scroll"><table><thead><tr><th>広域エリア</th><th>全施設 人泊</th><th>県内構成比</th><th>外国人人泊</th><th>対象市町村</th></tr></thead><tbody>{areaRows.map(r => <tr key={r.area_id}><td>{r.area_name}</td><td>{n(r.total_guest_nights, 0)}</td><td>{pct(r.share_of_pref_all_facility_pct)}</td><td>{n(r.inbound_guest_nights, 0)}</td><td><details><summary>{r.municipalities.length}市町村</summary><p>{r.municipalities.map(c => c.name).join("・")}</p></details></td></tr>)}</tbody></table></div>
      <p className="inv-note">県内構成比は同じ表のエリア合計が分母。全施設の分布から、候補地のリゾート稼働率を推定していません。自然・食・文化を体験にする商品企画と、このエリアの同価格帯の稼働を次に照合します。</p>
    </section>

    <section className="panel inv-land-panel"><div className="panel-heading"><div><h2>地価を収集し、敷地との適合を確認</h2><p>2026年1月1日の公示地価。実際の成約価格や取得可能な売出し情報ではありません。</p></div><a href="/data/investment_land_reference.csv" download className="download-button"><ArrowDownToLine size={15} />地点CSV</a></div>
      <p>全国{n(data.land_audit.all_point_count, 0)}地点中、旅館・ホテル利用は{data.land_audit.hospitality_count}地点。地積1万㎡以上は{data.land_audit.hospitality_area_ge10000_count}件で、3万㎡の敷地代を代表する標本にはできません。</p>
      <p className="inv-note">以下は用途・周辺利用に温泉、観光、ホテル等の記載がある{current.pref_name}の{points.length}地点（先頭12件）。住宅・店舗も含みます。中央値や県平均を敷地価格へ代入しません。該当点がない県も価格0円ではありません。</p>
      <div className="inv-scroll"><table><thead><tr><th>所在地</th><th>公示価格 円/㎡</th><th>地積 ㎡</th><th>現況・周辺利用</th></tr></thead><tbody>{points.slice(0, 12).map(p => <tr key={p.point_id}><td>{p.address}</td><td>{n(p.price_yen_m2, 0)}</td><td>{n(p.area_m2, 0)}</td><td>{p.use_code} / {p.use_detail}<small>{p.neighborhood}</small></td></tr>)}</tbody></table>{!points.length && <p>該当する参考地点がありません。候補地の価格は未取得です。</p>}</div>
      <p className="inv-note">国土交通省「国土数値情報 地価公示2026」を加工（CC BY 4.0）。</p>
    </section>

    <section className="panel inv-next"><h2>次の判断を変える、確認事項</h2><ol><li><b>同価格帯の商品力：</b>候補エリアで1室45,000円・180室を支える需要。地域平均との差を埋める根拠を競合・自社実績で確認。</li><li><b>土地の取得条件：</b>3万㎡の候補地の見積りを許容地価と照合。千葉・沖縄に加え、安い土地で稼働差を補える県を比較。</li><li><b>投資基準：</b>利回り・回収年数を経営判断として定める。4/6/8/10%は合否判定用の会社目標ではない。</li><li><b>通年運営の効果：</b>既存40施設で地域を上回る稼働を得たかを確認。強みを理由に稼働率の上乗せを仮定しない。</li></ol>
      <div className="inv-downloads">{[["project_brief.md", "確認済み課題設定"], ["investment_analysis.md", "比較理由と分析結果"], ["investment_data_sources.md", "追加データの出典"], ["investment_financial_grid.csv", "感度分析CSV"]].map(([file, title]) => <a key={file} href={`/data/${file}`} download><ArrowDownToLine size={14} />{title}</a>)}</div>
      <details className="inv-source-details"><summary>使用した原本・取得日・ハッシュ（{data.sources.length}件）</summary>{data.sources.map(s => <div key={s.source_id}><a href={s.landing_url || s.url} target="_blank" rel="noreferrer">{s.title}</a><small>{s.source_id} / {s.downloaded_at}<br />SHA-256: {s.sha256}</small></div>)}</details>
    </section>
  </div>;
}

function Stat({ label, value, detail }: { label: string; value: string; detail: string }) {
  return <div className="inv-stat"><span>{label}</span><strong>{value}</strong><small>{detail}</small></div>;
}
