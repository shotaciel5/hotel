import { useEffect, useMemo, useState } from "react";
import { ArrowDownToLine, ExternalLink } from "lucide-react";
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import "./investment.css";
import "./area-feasibility.css";

type N = number | null;
type Rate = { id: string; name: string; fiscal_year: number; period: string; adr_yen: number; occupancy_pct: number; revpar_yen: number; premium_to_45000_pct: number; same_revenue_occupancy_pct: number; source_id: string; source_locator: string };
type Half = { period: string; adr_yen: number; occupancy_pct: number; revpar_yen: number; source_id: string; source_locator: string };
type Property = { id: string; name: string; pref_code: string; rooms: number; period: string; adr_yen: number; occupancy_pct: number; revpar_yen: number; premium_to_45000_pct: number; source_ids: string[]; periods?: Half[]; limit: string };
type Land = { id: string; name: string; pref_code: string; area_m2: number; asking_yen: N; asking_yen_m2: N; area_shortfall_m2: number; status: string; notes: string; source_url: string; source_updated: string | null; source_expiry: string | null; sold: boolean; decision_ready: boolean };
type Source = { source_id: string; title: string; url: string; landing_url: string; downloaded_at: string; sha256: string; format: string };
type Data = {
  meta: { research_date: string }; project: { rooms: number; days: number; construction_yen_per_room: number; adr_yen_per_roomnight: number; operating_cost_ratio: number };
  districts: Rate[]; properties: Property[]; land_listings: Land[]; sources: Source[]; rules: string[];
  kimitsu_recent_partial: { period: string; adr_yen: number; occupancy_pct: number; revpar_yen: number };
  context_source: Source;
  area_context: { area_id: string; area_name: string; total_guest_nights: N; inbound_guest_nights: N; seasonality: { combined_cv_reduction_pct: N; foreign_share_in_domestic_low3_pct: N } }[];
  area_context_monthly: { area_id: string; month: number; total_guest_nights: N; inbound_guest_nights: N }[];
  exclusions: { source_id: string; reason: string }[];
};
const number = (value: N | undefined, digits = 0) => value == null ? "—" : value.toLocaleString("ja-JP", { maximumFractionDigits: digits, minimumFractionDigits: digits });
const pct = (value: N | undefined, digits = 1) => value == null ? "—" : `${number(value, digits)}%`;
const colors = ["#08756a", "#c57d30", "#587bac", "#98689d"];
const shortNames: Record<string, string> = { onna: "恩納村周辺", north_other: "北部・恩納除く", central: "中部", islands: "宮古・八重山" };

export default function AreaFeasibility() {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState("");
  const [year, setYear] = useState(2025);
  const [selected, setSelected] = useState("islands");
  const [returnPct, setReturnPct] = useState(6);
  const [landOku, setLandOku] = useState(2);
  const [areaId, setAreaId] = useState("130");
  const [landPref, setLandPref] = useState("all");
  useEffect(() => {
    const controller = new AbortController();
    fetch("/data/area_feasibility.json", { signal: controller.signal }).then(r => {
      if (!r.ok) throw new Error(`候補エリアのデータを読み込めません（${r.status}）`);
      return r.json();
    }).then((value: Data) => {
      if (value.districts?.length !== 12 || !value.properties?.length || !value.sources?.length) throw new Error("候補エリアのデータ形式を確認してください");
      setData(value);
    }).catch(e => { if (e.name !== "AbortError") setError(String(e.message)); });
    return () => controller.abort();
  }, []);
  const rates = useMemo(() => data?.districts.filter(r => r.fiscal_year === year) ?? [], [data, year]);
  if (!data) return <div className="panel">{error ? <p role="alert">{error}。データ取得・分析を実行して再読み込みしてください。</p> : "価格帯と用地の証拠を読み込んでいます…"}</div>;
  const p = data.project;
  const fusaki = data.properties.find(r => r.id === "D84")!;
  const benchmark = data.districts.find(r => r.id === selected && r.fiscal_year === 2025)!;
  const investment = p.rooms * p.construction_yen_per_room + landOku * 1e8;
  const neededRevpar = investment * returnPct / 100 / (p.rooms * p.days * (1 - p.operating_cost_ratio));
  const neededOcc = neededRevpar / p.adr_yen_per_roomnight * 100;
  const uplift = (neededRevpar / benchmark.revpar_yen - 1) * 100;
  const parityYield = benchmark.revpar_yen * p.rooms * p.days * (1 - p.operating_cost_ratio) / investment * 100;
  const shownLand = data.land_listings.filter(r => landPref === "all" || r.pref_code === landPref);
  const context = data.area_context.find(r => r.area_id === areaId)!;
  const months = data.area_context_monthly.filter(r => r.area_id === areaId).sort((a, b) => a.month - b.month);
  const days = [31,28,31,30,31,30,31,31,30,31,30,31];
  const daily = months.map(r => ({ month: r.month, domestic: r.total_guest_nights == null || r.inbound_guest_nights == null ? null : (r.total_guest_nights - r.inbound_guest_nights) / days[r.month-1], inbound: r.inbound_guest_nights == null ? null : r.inbound_guest_nights / days[r.month-1] }));
  const mean = (key: "domestic" | "inbound") => daily.length === 12 && daily.every(r => r[key] != null) ? daily.reduce((sum, r) => sum + r[key]!, 0) / 12 : null;
  const domesticMean = mean("domestic"), inboundMean = mean("inbound");
  const indexed = daily.map(r => ({ month: r.month, domestic: domesticMean ? r.domestic! / domesticMean * 100 : null, inbound: inboundMean ? r.inbound! / inboundMean * 100 : null }));
  return <div className="investment-study area-feasibility">
    <section className="inv-brief"><span className="eyebrow">AREA / PRICE / LAND EVIDENCE</span><h2>45,000円の価格帯と、3万㎡の土地を確かめる。</h2><p>県平均の次に確認するのは、その価格で売れた実績と、実際に提示されている用地条件。価格と稼働率を同じ期間で比較し、採用できない証拠も理由を残します。</p><p className="inv-note">分析生成日：{data.meta.research_date}。180室・建設90億円・1室1泊45,000円・運営費65%は固定。目標利回りは未定です。</p></section>

    <div className="inv-kpis af-kpis">
      <Stat label="フサキ｜2025年通年の実現ADR" value={`${number(fusaki.adr_yen)}円`} detail={`${fusaki.rooms}室、稼働${pct(fusaki.occupancy_pct)}。上期・下期の客室収入と室泊分母を合算。`} />
      <Stat label="恩納村周辺｜45,000円との差" value="+18.4%" detail="2025年度のリゾート実現ADR38,009円に対する価格差。稼働維持を仮定しない。" />
      <Stat label="石垣・平久保｜公開された売出総額" value="2億円" detail="38,042.03㎡・6筆。成約価格、3万㎡の分割取得、建築可否は未確認。" />
      <Stat label="房総・君津の森｜比較事例の規模" value="41室" detail="12か月の実現ADR29,960円・稼働91.1%。180室・4.5万円への拡張は未検証。" />
    </div>

    <section className="panel af-findings"><h2>今回、県の選定に寄与する判断</h2><ol><li><b>沖縄は具体的なエリアの比較を優先。</b> 恩納村周辺は目標単価への距離が小さく、石垣には398室で高い単価と稼働が共存する事例があります。</li><li><b>房総は県平均による優位判定を保留。</b> 地元の高稼働は確認できましたが、41室・約3万円から180室・4.5万円への移行を裏付けるものではありません。</li><li><b>石垣の高単価実績と、外国人による平準化を分ける。</b> 石垣・宮古の全施設では2025年の合計CVが国内だけより約8.4%大きく、今回の記述的比較は平準化仮説を支持しません。</li><li><b>土地が安いだけでは決めない。</b> 価格・面積・所在地・掲載時点を組み合わせ、必要な売上水準を逆算します。</li></ol><div className="inv-warning">価格の上昇幅から稼働率を予測していません。既存ホテルの実績と新設ホテルの獲得需要を区別します。</div></section>

    <section className="panel af-district-panel"><div className="panel-heading"><div><h2>同じ沖縄でも、高稼働と高い客室売上は一致しない</h2><p>沖縄公庫のリゾート33ホテル。年度は4月〜翌3月。県内全数ではありません。</p></div><label>観測年度<select aria-label="地区別価格比較の年度" value={year} onChange={e => setYear(Number(e.target.value))}>{[2025,2024,2023].map(y => <option key={y} value={y}>{y}年度</option>)}</select></label></div>
      <div className="af-chart"><ResponsiveContainer width="100%" height="100%"><ScatterChart margin={{ top: 10, right: 20, bottom: 12, left: 4 }}><CartesianGrid strokeDasharray="3 3" /><XAxis type="number" dataKey="adr_yen" domain={[15000,50000]} name="実現ADR" tickFormatter={v => `${v/10000}万`} /><YAxis type="number" dataKey="occupancy_pct" name="稼働率" unit="%" domain={[40,90]} width={48} /><ReferenceLine x={45000} stroke="#85968a" strokeDasharray="4 4" label={{ value:"指定単価45,000円", position:"insideTopRight", fontSize:11 }} /><Tooltip formatter={(v, name) => name === "稼働率" ? pct(Number(v)) : `${number(Number(v))}円`} /><Legend />{rates.map((r,i) => <Scatter key={r.id} name={shortNames[r.id]} data={[r]} fill={colors[i]} isAnimationActive={false} />)}</ScatterChart></ResponsiveContainer></div>
      <p className="inv-note">横軸：実現ADR（円/室泊）、縦軸：客室稼働率。</p>
      <div className="inv-scroll"><table className="af-district-table"><thead><tr><th>リゾート地区</th><th>実現ADR</th><th>稼働率</th><th>実績RevPAR</th><th>45,000円への<br />価格上乗せ</th><th>売上が同じになる<br />45,000円の稼働率</th></tr></thead><tbody>{rates.map(r => <tr key={r.id}><td>{r.name}</td><td>{number(r.adr_yen)}円</td><td>{pct(r.occupancy_pct)}</td><td>{number(r.revpar_yen)}円</td><td>+{pct(r.premium_to_45000_pct)}</td><td>{pct(r.same_revenue_occupancy_pct)}</td></tr>)}</tbody></table></div><p className="inv-note">RevPAR＝販売可能客室1室当たりの宿泊収入。右端＝実績RevPAR÷45,000円。売上等価の算術換算で、将来予測・下限・価格弾力性ではありません。宿泊収入にはサービス料・分離不能な食事を含みます。税・食事の条件は目標単価と未調整です。</p><a className="af-source-link" href={data.sources.find(s => s.source_id === "OFC-2025-hotels")!.url + "#page=12"} target="_blank" rel="noreferrer">PDFの原図・定義を確認<ExternalLink size={13} /></a>
    </section>

    <section className="panel af-properties-panel"><div className="panel-heading"><div><h2>個別施設は、価格・期間・規模を一緒に読む</h2><p>高単価の事例の存在と、その需要を新設ホテルが獲得できることは別の証拠です。</p></div><a className="download-button" href="/data/area_property_rates.csv" download><ArrowDownToLine size={15} />施設CSV</a></div>
      <div className="inv-scroll"><table className="af-properties-table"><thead><tr><th>個別事例</th><th>実績期間</th><th>室数</th><th>実現ADR</th><th>稼働率</th><th>RevPAR</th></tr></thead><tbody>{data.properties.map(r => <tr key={r.id}><td>{r.name}</td><td>{r.period}</td><td>{r.rooms}</td><td>{number(r.adr_yen)}円</td><td>{pct(r.occupancy_pct)}</td><td>{number(r.revpar_yen)}円</td></tr>)}</tbody></table></div>
      <div className="af-halves"><div><h3>フサキ：下期だけなら約5万円、通年では約4.15万円。</h3><p>単純に上期・下期のADRを平均せず、各期の客室収入と販売室泊数から通年値を復元しました。収入の千円未満切捨てにより近似値です。</p></div><div className="inv-scroll"><table><thead><tr><th>2025年</th><th>実現ADR</th><th>稼働率</th></tr></thead><tbody>{fusaki.periods!.map(r => <tr key={r.period}><td>{r.period === "2025-01/06" ? "1〜6月" : "7〜12月"}</td><td>{number(r.adr_yen)}円</td><td>{pct(r.occupancy_pct)}</td></tr>)}<tr className="inv-selected"><td>通年・分母合算</td><td>{number(fusaki.adr_yen)}円</td><td>{pct(fusaki.occupancy_pct)}</td></tr></tbody></table></div></div>
      <p className="inv-note">フサキは既存ブランド・ビーチフロントの実績で、空港から北24kmの平久保へ同じ稼働を割り当てません。アートホテル石垣島は同じ島の価格帯の違う対照例です。君津は内房の41室の補助事例で、南房総市の180室の根拠ではありません。</p><details><summary>君津の森の直近開示を通年にしない理由</summary><p>{data.kimitsu_recent_partial.period}：ADR {number(data.kimitsu_recent_partial.adr_yen)}円、稼働{pct(data.kimitsu_recent_partial.occupancy_pct)}。譲渡後の9〜11月は欠測です。上表は完全な12か月がある2024年6月〜2025年5月を使っています。</p></details>
    </section>

    <section className="panel af-land-panel"><div className="panel-heading"><div><h2>3万㎡を、公開された用地条件で確かめる</h2><p>売出広告を確認。取得可能性や成約価格は確認していません。</p></div><label>掲載地域<select aria-label="用地の掲載地域" value={landPref} onChange={e => setLandPref(e.target.value)}><option value="all">すべて</option><option value="12">千葉</option><option value="47">沖縄</option></select></label></div>
      <div className="inv-scroll"><table className="af-land-table"><thead><tr><th>掲載土地</th><th>面積㎡</th><th>売出総額</th><th>単価円/㎡</th><th>採否・確認状況</th></tr></thead><tbody>{shownLand.map(r => <tr key={r.id}><td><a href={r.source_url} target="_blank" rel="noreferrer">{r.name}</a></td><td>{number(r.area_m2, 2)}</td><td>{r.asking_yen == null ? "非公開" : `${number(r.asking_yen/1e8, 2)}億円`}</td><td>{number(r.asking_yen_m2)}</td><td><b>{r.status}</b>{r.area_shortfall_m2 > 0 && <small>3万㎡に{number(r.area_shortfall_m2)}㎡不足</small>}<details><summary>採否理由・確認時点</summary><p>{r.notes}</p><small>掲載更新：{r.source_updated ?? "不明"} / 掲載期限：{r.source_expiry ?? "不明"}</small></details></td></tr>)}</tbody></table></div><p className="inv-note">白浜の29,861㎡を約3haとして適格にしません。芝山の32,067㎡を房総南部の価格へ代入しません。成約済・価格非公開を0円にしません。どの掲載土地も、指定条件での取得が確定した候補ではありません。</p>
    </section>

    <section className="panel af-requirement-panel"><div className="panel-heading"><div><h2>土地代を入れると、必要な売上はいくらか</h2><p>初期値は平久保の広告総額2億円。3万㎡の分割購入は未確認なので、全体購入を考える参考ケースです。</p></div></div>
      <div className="inv-controls af-controls"><label>土地代の参考ケース（億円）<input aria-label="用地の総額試算" type="number" min="0" max="100" step="0.5" value={landOku} onChange={e => setLandOku(Math.max(0,Math.min(100,Number(e.target.value)||0)))} /></label><label>比較利回り（会社目標は未定）<select aria-label="用地比較の仮定利回り" value={returnPct} onChange={e => setReturnPct(Number(e.target.value))}>{[4,6,8,10].map(r => <option key={r} value={r}>{r}%</option>)}</select></label><label>照合する地域実績<select aria-label="売上水準を照合する地区" value={selected} onChange={e => setSelected(e.target.value)}>{data.districts.filter(r => r.fiscal_year === 2025).map(r => <option key={r.id} value={r.id}>{r.name}</option>)}</select></label></div>
      <div className="inv-evidence"><Stat label="比較利回りに必要な稼働率" value={pct(neededOcc)} detail={`建設90億円＋土地${number(landOku, 1)}億円。固定45,000円×180室。${neededOcc > 100 ? "100%超なので、この条件では達成不可。" : ""}`} /><Stat label="比較利回りに必要なRevPAR" value={`${number(neededRevpar)}円`} detail={`年間利益 ${number(investment*returnPct/100/1e8, 2)}億円に対応。正式な投資基準ではない。`} /><Stat label={`${benchmark.name}の実績から必要な売上差`} value={`${uplift >= 0 ? "+" : ""}${pct(uplift)}`} detail={`観測RevPAR ${number(benchmark.revpar_yen)}円。同じ売上を固定180室へ換算すると単純利回り${pct(parityYield, 2)}。`} /></div>
      <div className="inv-warning">必要な稼働率との差を「実現できる」と仮定していません。{selected === "islands" && landOku === 2 ? "平久保2億円のケースでは、宮古・八重山の観測RevPARより必要な客室売上が高くなります。" : "選択した地区の実際の土地価格ではなく、入力した総額との共通条件比較です。"} 価格・立地・商品の根拠で、この差を埋められるかが判断点です。</div><p className="inv-note">広告の3.8万㎡をそのまま購入するケースは指定の敷地規模と一致しません。土地代だけを3万㎡へ比例縮小せず、総額を使った検討用の境界を出しています。費用率65%・建設費は指定どおりで、未指定費用を追加して順位は変えていません。</p>
    </section>

    <section className="panel af-context-panel"><div className="panel-heading"><div><h2>外国人需要の配分は、候補エリアでも確認する</h2><p>観光庁2025年・全施設の人泊。ホテルの価格・室泊とは混ぜません。</p></div><label>広域エリア<select aria-label="補助需要の広域エリア" value={areaId} onChange={e => setAreaId(e.target.value)}>{data.area_context.map(r => <option key={r.area_id} value={r.area_id}>{r.area_name}</option>)}</select></label></div>
      <p>{context.area_name}の年間全施設宿泊：{number(context.total_guest_nights)}人泊、外国人{number(context.inbound_guest_nights)}人泊（{pct(context.total_guest_nights && context.inbound_guest_nights != null ? context.inbound_guest_nights/context.total_guest_nights*100 : null)}）。</p>
      <div className="inv-evidence"><Stat label="国内閑散3か月への外国人配分" value={pct(context.seasonality?.foreign_share_in_domestic_low3_pct)} detail="国内客の1日平均が少ない3か月に、年間外国人人泊の何%が配分されたか。" /><Stat label="国内だけと比べた合計CV減少率" value={pct(context.seasonality?.combined_cv_reduction_pct)} detail="正なら相対変動が縮小、負なら拡大。客室稼働率の増分や因果効果ではない。" /></div>
      <div className="af-chart"><ResponsiveContainer width="100%" height="100%"><LineChart data={indexed}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="month" unit="月" /><YAxis width={45} /><Tooltip formatter={v => number(Number(v), 1)} /><Legend /><ReferenceLine y={100} stroke="#a4b1a8" strokeDasharray="4 4" /><Line dataKey="domestic" name="国内・平均100" stroke={colors[0]} dot={false} isAnimationActive={false} /><Line dataKey="inbound" name="外国人・平均100" stroke={colors[1]} dot={false} isAnimationActive={false} /></LineChart></ResponsiveContainer></div><p className="inv-note">各月人泊÷月の日数を年内の月次平均100へ指数化。公庫の地区区分とこの広域区分の境界・対象施設・年度は一致しません。補助情報として表示し、外国人人泊から45,000円の稼働率を計算していません。</p>
      <p className="inv-note">県の外国人需要の成長を候補地へ均等配分しません。石垣・宮古の外国人構成比8.3%と、沖縄中部49.8%では現在の需要構成が異なります。出典：D1-area-2025（前段で収集済み）。</p>
    </section>

    <section className="panel af-sources-panel"><h2>比較に採用した証拠と、採用しなかった理由</h2><ul>{data.rules.map(r => <li key={r}>{r}</li>)}</ul><details><summary>地域集計を価格帯の証拠に使わなかった資料</summary>{data.exclusions.map(r => <p key={r.source_id}><b>{r.source_id}</b>：{r.reason}</p>)}</details><div className="inv-downloads">{[["area_feasibility_analysis.md","今回の判断と根拠"],["area_feasibility_sources.md","取得原本と出典"],["area_district_rates.csv","地区別実績CSV"],["area_land_listings.csv","用地条件CSV"]].map(([file,title]) => <a key={file} href={`/data/${file}`} download><ArrowDownToLine size={14} />{title}</a>)}</div><details className="inv-source-details"><summary>原本{data.sources.length}件・取得日時・SHA-256</summary>{data.sources.map(s => <div key={s.source_id}><a href={s.url} target="_blank" rel="noreferrer">{s.title}<ExternalLink size={11} /></a><small>{s.source_id} / {s.downloaded_at}<br />SHA-256：{s.sha256}</small></div>)}</details></section>
  </div>;
}

function Stat({ label, value, detail }: { label: string; value: string; detail: string }) {
  return <div className="inv-stat"><span>{label}</span><strong>{value}</strong><small>{detail}</small></div>;
}
