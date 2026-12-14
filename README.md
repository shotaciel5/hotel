# リゾートホテル需要分析

公開統計から47都道府県の需要を比較するローカル分析アプリです。React + TypeScript + Viteで表示し、Pythonで観光庁のExcelを取得・検証・加工します。

## 最初に起動する

Node.js 24以降（開発環境は24.22.2）とPython 3.12以降を使用します。取得済みデータを同梱しているので、アプリの閲覧だけならPythonやAPIキーは不要です。

```powershell
npm ci
npm run dev
```

表示されたローカルURLを開きます。サーバーはループバックアドレスのみで待ち受けます。停止はCtrl+Cです。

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
