# 候補エリア・価格帯・用地の追加出典

実現ADR、客室稼働率、売出価格、成約価格を区別する。原本を保存できなかった検索結果を数値データへ採用しない。

|ID|資料・掲載元|取得状態|用途|
|---|---|---|---|
|JHR-2025-data|[JHR 2025年12月期 保有物件データ](https://www.jhrth.co.jp/ja/ir/library.html)|取得済み|地域別の実現ADR・稼働率と開示範囲を確認。関東は成田等、沖縄は那覇を含み、房総・沖縄リゾートの価格比較へは不採用|
|JHR-2025-report|[JHR 2025年12月期 決算説明資料](https://www.jhrth.co.jp/ja/ir/library.html)|取得済み|ADRの定義・商品・ホテル別の運営実績を原表で照合|
|JHR-2025-financial|[JHR 2025年12月期 決算短信](https://www.jhrth.co.jp/ja/ir/library.html)|取得済み|宿泊部門売上・サービス料・料飲別の定義と実績の区別|
|INV-2025-data|[インヴィンシブル2025年12月期 決算データ](https://www.invincible-inv.co.jp/ir/library.html)|取得済み|国内リゾート物件の実現価格と稼働率。期間・対象が合うものだけ比較|
|OFC-2025-hotels|[沖縄振興開発金融公庫 2025年度県内主要ホテルの稼働状況](https://www.okinawakouko.go.jp/report/research/re002/)|取得済み|リゾートホテルの実現ADR・稼働率・月次季節性・標本範囲。暦年2025年とは期間が異なる|
|CHIBA-2025-tourism|[千葉県2025年観光入込 速報資料](https://www.pref.chiba.lg.jp/kankou/press/2026/r7.html)|取得済み|県内エリアの宿泊需要と外国人需要の偏在。日帰り入込を宿泊需要に混ぜない|
|LAND-EBA-index|[エバクラコ 公開土地物件一覧](https://www.eba-kurako.com/category/property/land)|取得済み|価格・面積・地域が公開された土地の一次探索。売出値であり成約・取得可能性・ホテル建築可否は未確認|
|LAND-SHIRAHAMA|[南房総市白浜町滝口29,861㎡ 売地掲載ページ](https://mapfan.com/realestate/buy-land/address/12234%3A034000/properties)|取得済み|3万㎡より小さい土地を丸めて適格扱いしない。原本を取得できなければ検索結果だけから数値を採用しない|
|LAND-ISHIGAKI|[石垣市平久保38,042.03㎡ 売地掲載ページ](https://www.e-uchina.net/bukken/tochi/t-7987-6250610-0565/detail.html)|取得済み|大規模土地の売出総額と面積。全筆一括か分割可か、現況と時点を確認。ホテル建設許可の証明ではない|
|INV-2025H1-data|[インヴィンシブル2025年6月期 決算データ](https://www.invincible-inv.co.jp/ir/library.html)|取得済み|フサキ等の1〜6月実績。下期だけを通年とせず、客室収入と室泊分母から年間を合算|
|NHR-2025-hotel|[日本ホテル＆レジデンシャル投資法人2025年11月期 決算短信](https://nhr-reit.com/ir/library.html)|取得済み|君津の森の個別ADR・客室稼働率・規模・売却で途切れた期間を照合。小規模施設の実績を180室へ直結しない|
|NHR-2025May-hotel|[日本ホテル＆レジデンシャル2025年5月期 決算短信](https://nhr-reit.com/)|取得済み|君津の森の2024年6月〜2025年5月の完全な12か月。2025年暦年とは区別|
|NHR-2024-filing|[日本ホテル＆レジデンシャル2024年11月期 有価証券報告書](https://nhr-reit.com/)|取得済み|君津の森の41室・所在地と敷地を照合。建物込みの取得額を更地価格と扱わない|

## JHR-2025-data

- 原本URL：https://www.jhrth.co.jp/file/term-fbece6506ec162937220ce3de0088f6b962ca0b9.xlsx
- 確認日時UTC：2026-12-15T15:32:32.385236+00:00
- 保存先：`data/raw/area_feasibility/JHR-2025-data.xlsx`
- 取得日時UTC：2026-12-15T15:32:32.385236+00:00
- SHA-256：`90360f064bd946b990e8291fb343bbc8f2fff2d451b01836898795da4e2d57ee`
- bytes：205,699

## JHR-2025-report

- 原本URL：https://www.jhrth.co.jp/file/term-12fa38e3251b4026cafca8eecc1a9333d9b6f4ea.pdf
- 確認日時UTC：2026-12-15T15:32:33.023382+00:00
- 保存先：`data/raw/area_feasibility/JHR-2025-report.pdf`
- 取得日時UTC：2026-12-15T15:32:33.023382+00:00
- SHA-256：`e6d1ce7ee439ca321cbc170b8d90e113accd68d4139259111ec08152013e1265`
- bytes：5,539,862

## JHR-2025-financial

- 原本URL：https://www.jhrth.co.jp/file/term-765462eb8ca03d5352b9c24274dcf914f90e6b4a.pdf
- 確認日時UTC：2026-12-15T15:32:35.779076+00:00
- 保存先：`data/raw/area_feasibility/JHR-2025-financial.pdf`
- 取得日時UTC：2026-12-15T15:32:35.779076+00:00
- SHA-256：`7dedb2438a7c4db24f0a3ddac6174c320668f77d9351a4e43cfde9c608722408`
- bytes：965,139

## INV-2025-data

- 原本URL：https://www.invincible-inv.co.jp/ir/upd/Invincible_Dec2025_JPN_Data_final.xlsx
- 確認日時UTC：2026-12-15T15:39:09.866756+00:00
- 保存先：`data/raw/area_feasibility/INV-2025-data.xlsx`
- 取得日時UTC：2026-12-15T15:39:09.866756+00:00
- SHA-256：`e0b0d174f99fe6968daca8147c578ce00a3ffc425219666c98d5d6231ef1a049`
- bytes：493,358

## OFC-2025-hotels

- 原本URL：https://www.okinawakouko.go.jp/userfiles/files/autoupload/2026/04/1793247928.pdf
- 確認日時UTC：2026-12-15T15:32:36.208240+00:00
- 保存先：`data/raw/area_feasibility/OFC-2025-hotels.pdf`
- 取得日時UTC：2026-12-15T15:32:36.208240+00:00
- SHA-256：`0c99c5ff466fc835b712bfcafbece85b1bfe7677185a24de5032c5a9dc879daf`
- bytes：1,188,583

## CHIBA-2025-tourism

- 原本URL：https://www.pref.chiba.lg.jp/kankou/press/2026/documents/r7sokuhou.pdf
- 確認日時UTC：2026-12-15T15:32:36.773040+00:00
- 保存先：`data/raw/area_feasibility/CHIBA-2025-tourism.pdf`
- 取得日時UTC：2026-12-15T15:32:36.773040+00:00
- SHA-256：`d9ee0a7d170b24c77e60929339757fa4b34a310452d891ee743f432bc0e879ae`
- bytes：220,006

## LAND-EBA-index

- 原本URL：https://www.eba-kurako.com/category/property/land
- 確認日時UTC：2026-12-15T15:32:37.869915+00:00
- 保存先：`data/raw/area_feasibility/LAND-EBA-index.html`
- 取得日時UTC：2026-12-15T15:32:37.869915+00:00
- SHA-256：`14549532bcfc66af12d7d10998d47c34814ce38aa2b69016dd6d8ea5eac0ad67`
- bytes：185,718

## LAND-SHIRAHAMA

- 原本URL：https://mapfan.com/realestate/buy-land/address/12234%3A034000/properties
- 確認日時UTC：2026-12-15T15:32:39.329938+00:00
- 保存先：`data/raw/area_feasibility/LAND-SHIRAHAMA.html`
- 取得日時UTC：2026-12-15T15:32:39.329938+00:00
- SHA-256：`2c492b389d113cdce3c50a6cc5452ed4544a8ae2c1974334b38aebde9938bb88`
- bytes：384,033

## LAND-ISHIGAKI

- 原本URL：https://www.e-uchina.net/bukken/tochi/t-7987-6250610-0565/detail.html
- 確認日時UTC：2026-12-15T15:32:39.618493+00:00
- 保存先：`data/raw/area_feasibility/LAND-ISHIGAKI.html`
- 取得日時UTC：2026-12-15T15:32:39.618493+00:00
- SHA-256：`9ad16aa128b61a8d5455b36242baef2f38a11318d6eef4afb77e0b74a83bf033`
- bytes：76,139

## INV-2025H1-data

- 原本URL：https://www.invincible-inv.co.jp/ir/upd/Invincible_Jun2025_JPN_Data.xlsx
- 確認日時UTC：2026-12-15T15:41:43.121378+00:00
- 保存先：`data/raw/area_feasibility/INV-2025H1-data.xlsx`
- 取得日時UTC：2026-12-15T15:41:43.121378+00:00
- SHA-256：`fdbb844f857210d6265f38b1781e7b1fff7f11fe65bf45b5ff53f5795ef11607`
- bytes：486,008

## NHR-2025-hotel

- 原本URL：https://nhr-reit.com/file/ir_library_term-2fe0a49e6a34e4996bcaf0531e9586c83b5f18e1.pdf
- 確認日時UTC：2026-12-15T15:41:44.311679+00:00
- 保存先：`data/raw/area_feasibility/NHR-2025-hotel.pdf`
- 取得日時UTC：2026-12-15T15:41:44.311679+00:00
- SHA-256：`a920a1b38fbae719d009b56410d2c60c2fd80e567a874e1a11c47ac349b475ee`
- bytes：623,813

## NHR-2025May-hotel

- 原本URL：https://nhr-reit.com/file/news-59331f2215065ea1e63bdb08297af40323b80aa8.pdf
- 確認日時UTC：2026-12-15T15:54:26.356042+00:00
- 保存先：`data/raw/area_feasibility/NHR-2025May-hotel.pdf`
- 取得日時UTC：2026-12-15T15:54:26.356042+00:00
- SHA-256：`af31f5486b620b04a96e7dce379785a2e84830ce3fbb47f9829ea5a2bc336d27`
- bytes：614,494

## NHR-2024-filing

- 原本URL：https://nhr-reit.com/file/ir_library_term-dd26c2f64ca55d216876a2eb02ef4e6f30d9c1f0.pdf
- 確認日時UTC：2026-12-15T15:54:27.509470+00:00
- 保存先：`data/raw/area_feasibility/NHR-2024-filing.pdf`
- 取得日時UTC：2026-12-15T15:54:27.509470+00:00
- SHA-256：`7ddf7389aca1968d7ee196ee231f7c004ce11089adaea1926a71aeafefd7c1f1`
- bytes：3,585,530

## 共通の比較規則

- 補助表示の2025年広域130区分は、前段で取得済みのD1-area-2025を再利用。[原本・取得日時・SHA-256](investment_data_sources.md#d1-area-2025)。新規取得13原本とは区別し、アプリJSONのcontext_sourceに出典を保持する。
- ADRは実際の宿泊部門売上÷販売客室数。予約サイトの提示額・最低価格とは別。税・サービス料・食事・集計期間を照合する。
- 既存ホテルはブランド、規模、開業年、立地、価格決定が異なる。45,000円に固定した場合の稼働率を識別したものではない。
- 一部ホテル・一部物件の開示標本なので、件数の多さや平均値を県の優劣へ変換しない。
- 売出総額÷面積は広告単価。30,000㎡をその単価で購入できるという見積りではない。3万㎡未満・価格非公開・建物込みは条件を明示して区別。
- 掲載継続・取引・まとまった有効敷地・開発許可は未確認。外部への問い合わせや交渉は行っていない。
