# リゾートホテル需要分析

公開統計から47都道府県の需要を比較するローカル分析アプリです。React + TypeScript + Viteで表示し、Pythonで観光庁のExcelを取得・検証・加工します。

[総括レポート：データサイエンスサイクル](docs/data_science_cycle_report.md) ／ [共有・印刷用PDF](docs/data_science_cycle_report.pdf) ／ [ブラウザ閲覧版](docs/data_science_cycle_report.html)

総括レポートはPPDACに沿って、課題と比較方法、原本38件の理解、検証結果、結論の更新、次の検証課題を整理した2026年12月16日の固定スナップショットです。Markdownを編集後、HTMLは`python -X utf8 scripts/export_summary_report.py`、PDFも出す場合は`--pdf`で再出力できます。PDF出力にはPython PlaywrightとGoogle Chromeを使用します。

## 最初に起動する

Node.js 24以降（開発環境は24.22.2）とPython 3.12以降を使用します。取得済みデータを同梱しているので、アプリの閲覧だけならPythonやAPIキーは不要です。

```powershell
npm ci
npm run dev
```

表示されたローカルURLを開きます。サーバーはループバックアドレスのみで待ち受けます。停止はCtrl+Cです。

今回の課題設定に沿った画面は、メニューの「出店条件と県比較」、または [180室の投資・需要比較](http://127.0.0.1:5173/#investment) です。

## 候補エリアの価格帯と用地を検証（追加段階）

[エリア・価格帯を検証](http://127.0.0.1:5173/#feasibility)では、既存ホテルの実現ADR・稼働率と、個別の土地売出総額・面積を比較します。

- 公的調査・REIT・物件掲載の13原本（Excel3、PDF7、HTML3）を保存。PDF表はpypdfで欠落した場合にPDFiumで再抽出し、地区グラフは原図と照合。
- 沖縄4地区×3年度の実現価格と稼働率、フサキ・アートホテル石垣島の2025年通年、君津の森の完全12か月を比較。上期・下期は客室収入と販売室泊・販売可能室泊の分母から合算。
- 6つの土地掲載例について、面積不足・成約済・地域の違いを記録。石垣平久保の全体購入を考えるケースでは、売出総額2億円を3万㎡へ比例縮小しない。
- 既存の広域統計から房総2・沖縄4エリアの国内外構成と季節性を照合。公庫の地区区分や施設範囲とは混ぜない。

```powershell
python -m pip install -r requirements.txt
npm run area:refresh
npm run test:data
npm run build
```

`area:refresh`はキャッシュを利用します。新たに原本を取り直す場合は`python -X utf8 scripts/collect_area_feasibility.py --refresh`。取得価格・PDFのグラフ原本が変わった場合は、転記・採否理由との不一致を検出して停止するので原本を再確認します。Windowsではデータ更新前に開発サーバーを停止します。

[今回の分析結果](docs/area_feasibility_analysis.md) / [13原本の出典と再利用統計](docs/area_feasibility_sources.md) / [検証記録](docs/area_feasibility_validation.md)。原本は`data/raw/area_feasibility/`、抽出テキストは`data/processed/area_sources/`、照合済みグラフと土地採否理由は`data/curated/area_feasibility.json`に保存します。

`RevPAR÷45,000円`は同じ売上になる稼働率の算術換算で、需要予測・下限・価格弾力性ではありません。税・食事の調整、商品・ブランド差、3万㎡の取得条件は未確定です。個別資料の開示件数を県の優劣スコアには使いません。

## 180室・1室45,000円の出店比較（現在の課題）

確認済みの条件は建設90億円、敷地30,000㎡、運営費65%。目標利回りは未定です。[課題設定と比較方針](docs/project_brief.md)を現在の判断基準とし、元の計画で対象外だった土地代と投資採算の条件付き比較を追加しました。

1. 2025年のリゾート稼働率、低3か月、市場利用室泊数で47県を比較。2023〜2025年の低位年と2019年も照合。
2. 県の月次率を固定180室の参照ケースに換算し、仮定利回り4/6/8/10%の許容地価と必要稼働率を逆算。
3. 2026地価公示25,565地点と2025年広域130エリア表を追加収集。地点の利用現況・地積を確認し、敷地価格に使えるかを判定。
4. 県内需要分布と既存インバウンド分析を接続。新設ホテルの稼働予測へ外国人人泊の成長を直接代入しない。

需要3軸の比較基準は千葉・沖縄。ただし最終的な投資先の決定ではありません。適合する3万㎡の候補地価格が未取得なので、県平均地価による確定ROIランキングは作らず、価格による順位逆転条件を表示します。

```powershell
npm run investment:refresh
npm run test:data
npm run build
```

再生成には既存の県別・インバウンド加工データが必要です。全データを初めから取得する場合は、後述の`data:collect`→`data:analyze`、`inbound:refresh`、`investment:refresh`の順に実行します。通常の再収集はキャッシュを使い、登録済み原本を更新する場合のみ`python -X utf8 scripts/collect_investment.py --refresh`を使用します。

WindowsではVite起動中に配信用JSONの置換がアクセス拒否になることを確認しました。データ更新時はサーバーをCtrl+Cで停止し、再生成後に`npm run dev`で起動します。

[比較の根拠と結果](docs/investment_analysis.md) / [追加収集の出典](docs/investment_data_sources.md) / [検証記録](docs/investment_validation.md)。生成物は`public/data/investment.json`、47県CSV、金融感度CSV、参考地価CSV、広域エリアCSVです。アプリからMarkdownとCSVを保存できます。

単純利回りは「指定運営費控除後利益÷（建設費＋土地代）」で、純利益・CF・IRRではありません。同じ年間稼働率なら、今回の比例費用条件では季節配分だけで年間利益は変わりません。企業の通年運営の強みは別途実績で確かめます。

## ステップ1：原本を収集して出典を記録

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -X utf8 scripts/collect.py
```

観光庁の2019・2023・2024・2025年の宿泊旅行統計調査（年間確定値、月次を含む）を使用します。2025年の旅行・観光消費動向調査参考表も取得し、表章を確認していますが、宿泊・日帰り合算のため今回の指標には使用していません。

原本は`data/raw/`、取得URL・取得日時・SHA-256は同ディレクトリのreceipt JSONと[出典記録](docs/data_sources.md)に保存します。通常はキャッシュを再利用します。

公式ファイルの改訂を反映するときだけ、次を実行します。取得済み原本と出典記録を新しい版で更新します。

```powershell
.venv\Scripts\python -X utf8 scripts/collect.py --refresh
```

対象年と原本URLは`scripts/collect.py`の`STAY_FILES`で明示しています。`--refresh`は登録済みファイルの再取得です。新しい対象年や公開URLの変更は、公式ページと表構造を確認してから設定を追加します。

## ステップ2：仮説の指標を再計算

```powershell
.venv\Scripts\python -X utf8 scripts/analyze.py
.venv\Scripts\python -m unittest discover -s tests -v
```

第1段階の対象はH1（全施設とリゾート需要の順位比較）、H6（月次季節性）、H9（国内・外国人需要構成と同年12か月の相関）、H10の過去実績比較です。H10の将来人口分析、およびH2・H3・H4・H5・H7・H8は追加データが必要です。仮説カードで進捗と制約を表示します。

分析結果は[分析レポート](docs/analysis_results.md)、アプリ用データは`public/data/dashboard.json`に出力します。画面の「分析CSV」は全対象年・全47県の指標を含む`public/data/metrics.csv`です。正規化した年次・月次データは`public/data/prefecture_year.csv`と`public/data/prefecture_month.csv`に出力します。CSVはExcel向けのUTF-8 BOM付きです。欠測をゼロ補完せず、比較可能な指標だけを計算します。

各フィールドの母集団・単位・計算式は[データ辞書](docs/data_dictionary.md)を参照してください。

## ステップ3：画面で比較する

- 年を切り替え、全47県の宿泊規模・公式年間稼働率・閑散期稼働率を比較します。
- 散布図と順位差から、全施設の宿泊需要とリゾート需要の違いを確認します。
- 月次ヒートマップと県別時系列で、需要の季節差を確認します。
- 客室数・ADR・稼働率を変え、仮定による年間客室売上を試算します。
- 出典・仮説の進捗とCSVで、観測値と解釈を照合します。

全国の単一の「出店推奨スコア」はまだ作成しません。消費・商圏・将来人口などが未収集のため、元計画の5軸を同等に評価できないからです。ランキングは選択した観測指標の順位です。

## インバウンドの深掘り（第2段階）

アプリの「インバウンド分析」、または`http://127.0.0.1:5173/#inbound`を開きます。

- 2015年1月〜2026年9月の連続月次6,627行を取得。2025年までは確定値、2026年は詳細が揃う第2次速報を使用。
- 月の日数を調整したCVと平均100の指数で、外国人客の相対変動と合計需要の平準化を別々に検証。
- 県ごとの2025年成長・全国シェア変化・2027年1〜9月の増減見通しと、予測誤差を比較。
- 季節ナイーブを含む3モデルを時間順に検証。予測は2026年10月〜2027年9月。2026年の調査変更後の水準へ調整し、将来の条件付きシナリオとして扱う。
- 2025年の供給固定・1室人数・ADRを仮定し、外国人増加の月別配分と空室上限による稼働率・地域全体の客室売上差額を試算。

```powershell
npm run inbound:refresh
```

上記は原本のキャッシュを利用します。公式ファイルの登録済みURLから再取得する場合：

```powershell
python -X utf8 scripts/collect_inbound.py --refresh
python -X utf8 scripts/analyze_inbound.py
```

[インバウンドの分析結果](docs/inbound_analysis.md)と[取得原本・PDF・出典記録](docs/inbound_data_sources.md)に詳細を記載しています。分析指標・月次・季節性・予測・モデル比較のCSVは`public/data/inbound_*.csv`に保存します。アプリから分析結果と出典のMarkdownもダウンロードできます。

[追加実装の検証記録](docs/inbound_validation.md)には集計照合・36件のテスト・ブラウザの操作確認を記載しています。予測CSVの`kind`は、2026年10〜12月の未公表月・当月推計が`nowcast`、2027年1〜9月の将来予測が`forecast`です。

外国人が常に平坦という一般的な仮説は2025年データでは支持されません。一方、合計需要の相対変動は多くの県で小さくなっています。将来の需要増は施策の因果効果や新設ホテルの売上保証ではありません。帯は過去誤差に基づく参考幅で、被覆率を保証した予測区間ではありません。

## 構成と検証

```text
docs/       分析計画、出典、結果、段階別の進捗
data/raw/   公開Excelの原本と取得履歴
data/processed/ 正規化JSON・指標CSV・品質記録
scripts/    取得と分析（外部APIキー不要）
tests/      欠測・秘匿・定義・集計整合の検証
public/data/ アプリに渡す生成データ
src/        React + TypeScript画面
```

```powershell
npm run build
npm run preview
```

`dist/`が静的アプリの成果物です。Python処理は閲覧時には実行されません。原本の抽出列や単位が変更された場合は取得処理が停止するため、元表を確認してから対応してください。

初回実装のテスト・ブラウザ確認の結果は[検証記録](docs/validation.md)にまとめています。

需要の集計値は実際の新設ホテルが獲得できる需要ではありません。売上シナリオは365日営業の客室売上の算術計算で、採算・最適ADR・将来予測を意味しません。県単位の観測結果から市町村や個別ホテルの実績を割り当てません。
