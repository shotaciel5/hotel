"""Reproducible descriptive analysis of official prefectural accommodation data.

Run from any directory: python scripts/analyze.py
Unknown cells remain null. Annual occupancy always comes from the annual table.
"""
from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from statistics import fmean, median, pstdev
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
COUNT_FIELDS = (
    "total_guest_nights", "resort_guest_nights", "domestic_guest_nights",
    "inbound_guest_nights", "resort_domestic_guest_nights", "resort_inbound_guest_nights",
)


def safe_ratio(numerator: float | None, denominator: float | None, scale: float = 1) -> float | None:
    if numerator is None or denominator is None or denominator <= 0:
        return None
    return numerator / denominator * scale


def growth(current: float | None, previous: float | None) -> float | None:
    ratio = safe_ratio(current, previous)
    return None if ratio is None else (ratio - 1) * 100


def correlation(left: list[float], right: list[float]) -> float | None:
    """Pearson correlation; undefined for missing or constant series."""
    if len(left) != len(right) or len(left) < 2:
        return None
    if any(value is None for value in left + right):
        return None
    left_mean, right_mean = fmean(left), fmean(right)
    left_ss = sum((value - left_mean) ** 2 for value in left)
    right_ss = sum((value - right_mean) ** 2 for value in right)
    if left_ss == 0 or right_ss == 0:
        return None
    result = sum((a - left_mean) * (b - right_mean) for a, b in zip(left, right)) / math.sqrt(left_ss * right_ss)
    return min(1.0, max(-1.0, result))


def ranks(rows: list[dict[str, Any]], field: str) -> dict[str, int | None]:
    """Descending competition ranks: 10, 10, 5 -> 1, 1, 3."""
    values = sorted((row[field] for row in rows if row.get(field) is not None), reverse=True)
    positions: dict[float, int] = {}
    for position, value in enumerate(values, 1):
        positions.setdefault(value, position)
    return {row["pref_code"]: positions.get(row.get(field)) for row in rows}


def average_ranks(values: list[float]) -> list[float]:
    ordered = sorted(enumerate(values), key=lambda pair: pair[1])
    result = [0.0] * len(values)
    index = 0
    while index < len(ordered):
        end = index + 1
        while end < len(ordered) and ordered[end][1] == ordered[index][1]:
            end += 1
        rank = (index + 1 + end) / 2
        for original, _ in ordered[index:end]:
            result[original] = rank
        index = end
    return result


def spearman(left: list[float], right: list[float]) -> float | None:
    return correlation(average_ranks(left), average_ranks(right))


def seasonality(months: list[dict[str, Any]]) -> dict[str, Any]:
    ordered = sorted(months, key=lambda row: row["month"])
    full_year = len(ordered) == 12 and {row["month"] for row in ordered} == set(range(1, 13))
    occupancies = [row.get("resort_occupancy") for row in ordered]
    resort = [row.get("resort_guest_nights") for row in ordered]
    occupancy_complete = full_year and all(value is not None for value in occupancies)
    resort_complete = full_year and all(value is not None for value in resort)
    annual_nights = sum(resort) if resort_complete else None

    def monthly_correlation(domestic_field: str, inbound_field: str) -> float | None:
        if not full_year:
            return None
        domestic = [row.get(domestic_field) for row in ordered]
        inbound = [row.get(inbound_field) for row in ordered]
        return correlation(domestic, inbound)

    return {
        "monthly_coverage": sum(value is not None for value in occupancies),
        "low_month_occupancy": fmean(sorted(occupancies)[:3]) if occupancy_complete else None,
        "monthly_cv": safe_ratio(pstdev(resort), fmean(resort)) if resort_complete else None,
        "top3_share": safe_ratio(sum(sorted(resort, reverse=True)[:3]), annual_nights, 100) if resort_complete else None,
        "domestic_inbound_correlation": monthly_correlation("domestic_guest_nights", "inbound_guest_nights"),
        "resort_domestic_inbound_correlation": monthly_correlation("resort_domestic_guest_nights", "resort_inbound_guest_nights"),
    }


def build_metrics(annual: list[dict[str, Any]], monthly: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_year: dict[int, list[dict[str, Any]]] = defaultdict(list)
    by_period: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)
    lookup = {(row["year"], row["pref_code"]): row for row in annual}
    for row in annual:
        by_year[row["year"]].append(row)
    for row in monthly:
        by_period[(row["year"], row["pref_code"])].append(row)
    output = []
    for year in sorted(by_year):
        total_ranks = ranks(by_year[year], "total_guest_nights")
        resort_ranks = ranks(by_year[year], "resort_guest_nights")
        for row in sorted(by_year[year], key=lambda item: item["pref_code"]):
            code = row["pref_code"]
            rank_total, rank_resort = total_ranks[code], resort_ranks[code]
            metric = {
                **row,
                "resort_share": safe_ratio(row.get("resort_guest_nights"), row.get("total_guest_nights"), 100),
                "inbound_share": safe_ratio(row.get("inbound_guest_nights"), row.get("total_guest_nights"), 100),
                "rank_total": rank_total,
                "rank_resort": rank_resort,
                "rank_shift": rank_total - rank_resort if rank_total is not None and rank_resort is not None else None,
                **seasonality(by_period[(year, code)]),
            }
            for base_year in (2019, 2023):
                base = lookup.get((base_year, code), {})
                metric[f"growth_{base_year}"] = growth(row.get("resort_guest_nights"), base.get("resort_guest_nights"))
            output.append(metric)
    return output


def validate_data(annual: list[dict[str, Any]], monthly: list[dict[str, Any]]) -> None:
    """Reject broken joins/periods; retain published suppressed cells as null."""
    if not annual or not monthly:
        raise ValueError("Annual and monthly data must both be nonempty")
    expected_codes = {f"{code:02d}" for code in range(1, 48)}
    annual_lookup: dict[tuple[int, str], dict[str, Any]] = {}
    year_codes: dict[int, set[str]] = defaultdict(set)
    monthly_lookup: dict[tuple[int, str, int], dict[str, Any]] = {}
    groups: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)

    def check_values(row: dict[str, Any], occupancy_field: str) -> None:
        if row.get("pref_code") not in expected_codes or not row.get("pref_name"):
            raise ValueError(f"Invalid prefecture identity: {row}")
        if not isinstance(row.get("year"), int):
            raise ValueError("Year must be an integer")
        for field in (*COUNT_FIELDS, occupancy_field):
            value = row.get(field)
            if value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError(f"Invalid numeric cell {field}: {value}")
            if field == occupancy_field and value > 100:
                raise ValueError(f"Occupancy outside 0..100: {value}")
        for total_field, domestic_field, inbound_field in (
            ("total_guest_nights", "domestic_guest_nights", "inbound_guest_nights"),
            ("resort_guest_nights", "resort_domestic_guest_nights", "resort_inbound_guest_nights"),
        ):
            values = [row.get(field) for field in (total_field, domestic_field, inbound_field)]
            if all(value is not None for value in values) and abs(values[0] - values[1] - values[2]) > 100:
                raise ValueError(f"Domestic + inbound inconsistent with total: {row}")
        total, resort = row.get("total_guest_nights"), row.get("resort_guest_nights")
        if total is not None and resort is not None and resort > total + 100:
            raise ValueError("Resort guest nights exceed all-facility guest nights")

    for row in annual:
        check_values(row, "annual_resort_occupancy")
        key = (row["year"], row["pref_code"])
        if key in annual_lookup:
            raise ValueError(f"Duplicate annual key: {key}")
        annual_lookup[key] = row
        year_codes[row["year"]].add(row["pref_code"])
    for year, codes in year_codes.items():
        if codes != expected_codes:
            raise ValueError(f"Expected all 47 prefectures for {year}; missing {sorted(expected_codes - codes)}")
    for row in monthly:
        check_values(row, "resort_occupancy")
        if not isinstance(row.get("month"), int) or not 1 <= row["month"] <= 12:
            raise ValueError("Month must be in 1..12")
        period = (row["year"], row["pref_code"])
        key = (*period, row["month"])
        if key in monthly_lookup:
            raise ValueError(f"Duplicate monthly key: {key}")
        if period not in annual_lookup:
            raise ValueError(f"Monthly row has no annual counterpart: {period}")
        if row["pref_name"] != annual_lookup[period]["pref_name"]:
            raise ValueError(f"Prefecture name mismatch: {period}")
        monthly_lookup[key] = row
        groups[period].append(row)
    for key, row in annual_lookup.items():
        rows = groups[key]
        if len(rows) != 12 or {item["month"] for item in rows} != set(range(1, 13)):
            raise ValueError(f"Expected 12 distinct months: {key}")
        for field in COUNT_FIELDS:
            values = [item.get(field) for item in rows]
            if row.get(field) is not None and all(value is not None for value in values):
                # Official tables round independently; observed differences <=30 person-nights.
                if abs(sum(values) - row[field]) > 100:
                    raise ValueError(f"Annual/monthly sum mismatch: {key}, {field}")


def fmt(value: float | None, digits: int = 1, suffix: str = "") -> str:
    return "欠測・算出不可" if value is None else f"{value:,.{digits}f}{suffix}"


def build_hypotheses(metrics: list[dict[str, Any]], year: int) -> list[dict[str, Any]]:
    rows = [row for row in metrics if row["year"] == year]
    paired = [row for row in rows if row.get("total_guest_nights") is not None and row.get("resort_guest_nights") is not None]
    rho = spearman([row["total_guest_nights"] for row in paired], [row["resort_guest_nights"] for row in paired])
    total_top = {row["pref_code"] for row in rows if row["rank_total"] is not None and row["rank_total"] <= 10}
    resort_top = {row["pref_code"] for row in rows if row["rank_resort"] is not None and row["rank_resort"] <= 10}
    shifts = sorted((row for row in rows if row["rank_shift"] is not None), key=lambda row: (-row["rank_shift"], row["pref_code"]))
    shift_text = "、".join(f"{row['pref_name']} {row['rank_total']}→{row['rank_resort']}位" for row in shifts[:3])
    low = [row["low_month_occupancy"] for row in rows if row["low_month_occupancy"] is not None]
    cvs = [row["monthly_cv"] for row in rows if row["monthly_cv"] is not None]
    concentration = [row["top3_share"] for row in rows if row["top3_share"] is not None]
    resort_corr = [row["resort_domestic_inbound_correlation"] for row in rows if row["resort_domestic_inbound_correlation"] is not None]
    all_corr = [row["domestic_inbound_correlation"] for row in rows if row["domestic_inbound_correlation"] is not None]
    growth_19 = [row["growth_2019"] for row in rows if row["growth_2019"] is not None]
    growth_23 = [row["growth_2023"] for row in rows if row["growth_2023"] is not None]
    def evidence(label: str, value: str) -> dict[str, str]:
        return {"label": label, "value": value}
    results = {
        "H1": {
            "id": "H1", "title": "総宿泊需要とリゾート需要の順位差", "status": "descriptive",
            "summary": f"{year}年の全施設とリゾートの需要順位を比較。上位10位以内の共通県は{len(total_top & resort_top)}県。順位の違いを確認する記述分析であり、新設ホテルの成功を検証した結果ではありません。",
            "evidence": [evidence("順位相関（Spearman）", fmt(rho, 3)), evidence("比較可能な都道府県", str(len(paired))), evidence("リゾート需要で順位が上昇する例", shift_text)],
            "limitations": ["観測宿泊数と稼働率には既存供給の影響があります。", "施設タイプは公式統計のリゾートホテル区分で、観光旅行全体ではありません。", "需要順位の差から『総数より重要』という収益上の優位性や因果関係は判定できません。"],
        },
        "H6": {
            "id": "H6", "title": "閑散期と季節集中度", "status": "descriptive",
            "summary": f"{year}年の12か月から、リゾート客室稼働率の下位3か月平均とリゾート人泊の季節性を算出。年間値と閑散期の両方を比較できます。",
            "evidence": [evidence("下位3か月平均稼働率の県別範囲", f"{fmt(min(low) if low else None)}〜{fmt(max(low) if low else None)}%"), evidence("月別リゾート人泊CVの中央値", fmt(median(cvs) if cvs else None, 3)), evidence("上位3か月の年間人泊比率の中央値", fmt(median(concentration) if concentration else None, 1, "%"))],
            "limitations": ["月別人泊数のCVは月の日数差も含む暦月ベースの季節性です。", "年間客室稼働率は公式年間値を用い、月次率の単純平均で置き換えません。", "季節変動と固定費負担・利益の関係は費用や月別単価がなく検証していません。"],
        },
        "H9": {
            "id": "H9", "title": "国内客・外国人客の季節補完", "status": "descriptive",
            "summary": f"{year}年の国内・外国人の月次リゾート人泊に負の相関が見られるのは、算出可能{len(resort_corr)}県中{sum(value < 0 for value in resort_corr)}県。全施設の指標も別に収録しています。",
            "evidence": [evidence("リゾート：国内外月次相関の中央値", fmt(median(resort_corr) if resort_corr else None, 3)), evidence("全施設：国内外月次相関の中央値", fmt(median(all_corr) if all_corr else None, 3)), evidence("リゾート：負の相関の県数", f"{sum(value < 0 for value in resort_corr)} / {len(resort_corr)}")],
            "limitations": ["12か月の水準相関で、旅行行動の因果効果・将来の安定性・統計的有意性を示しません。", "正の相関や相関ゼロもあり、外国人需要が必ず閑散期を補うとは限りません。", "外国人は統計の外国人宿泊者区分であり、国籍別の集中リスクは別途検証が必要です。"],
        },
        "H10": {
            "id": "H10", "title": "過去の需要変化と将来性", "status": "partial",
            "summary": f"{year}年のリゾート人泊を2019年・2023年の確定値と比較。観測済みの増減のみを算出し、2030〜2040年の人口・旅行需要予測は未着手です。",
            "evidence": [evidence("2019年比増減率の県別中央値", fmt(median(growth_19) if growth_19 else None, 1, "%")), evidence("2023年比増減率の県別中央値", fmt(median(growth_23) if growth_23 else None, 1, "%")), evidence("2019年より増加した県", f"{sum(value > 0 for value in growth_19)} / {len(growth_19)}")],
            "limitations": ["コロナ禍からの回復、供給の変化と構造的な成長を識別していません。", "発地人口・交通網・旅行頻度を考慮した将来需要の検証は未実施です。", "過去の成長率をそのまま将来に外挿しません。"],
        },
    }
    pending = {
        "H2": ("日帰り需要と宿泊転換", "同一定義の観光目的・日帰り／宿泊の県別旅行回数が未整備。取得したD2参考表は宿泊と日帰りを合算しており、宿泊転換率に流用しません。"),
        "H3": ("時間距離圏と商圏人口", "人口メッシュ、OD、交通ネットワークの取得・結合後に検証。直線距離を移動時間として代用しません。"),
        "H4": ("ホテルコンセプトとの適合", "旅行目的・同行者と観光資源の県別比較可能な集計を確認後に検証。全国属性を各県の実測値に置き換えません。"),
        "H5": ("宿泊支出と高単価需要", "旅行区分・目的地・費目を一致させた宿泊費集計が未整備。宿泊＋日帰り合算の旅行消費額をADRや1人1泊宿泊費に換算しません。"),
        "H7": ("観光資源と需要の関連", "温泉・自然公園等の資源データと面積・アクセス条件を整備後に検証。"),
        "H8": ("旅行関心度と潜在需要", "共通アンカーで比較可能な検索関心度を未取得。別条件の0〜100指数を直接比較しません。"),
    }
    for key, (title, explanation) in pending.items():
        results[key] = {"id": key, "title": title, "status": "pending", "summary": explanation, "evidence": [], "limitations": ["未検証。欠測をゼロで補完したスコアやランキングは作成しません。"]}
    return [results[f"H{number}"] for number in range(1, 11)]


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def write_report(dashboard: dict[str, Any], path: Path) -> None:
    meta = dashboard["meta"]
    year = meta["baseline_year"]
    rows = sorted((row for row in dashboard["metrics"] if row["year"] == year), key=lambda row: (row["rank_resort"] is None, row["rank_resort"] or 999, row["pref_code"]))
    lines = ["# 公開データによる需要分析：第1段階", "", f"生成日時：{meta['generated_at']}。比較年：{', '.join(map(str, meta['years']))}。基準年：{year}（年間確定値）。", "", "本結果は地域の観測需要の記述比較です。新設ホテルの獲得需要、利益、最適出店先を実証した結果ではありません。欠測は未観測として保持します。", "", "## 検証状況", ""]
    for hypothesis in dashboard["hypotheses"]:
        status = {"descriptive": "記述分析済み", "partial": "一部実施", "pending": "未検証"}[hypothesis["status"]]
        lines.extend([f"### {hypothesis['id']} {hypothesis['title']}（{status}）", "", hypothesis["summary"], ""])
        for item in hypothesis["evidence"]:
            lines.append(f"- {item['label']}：{item['value']}")
        if hypothesis["evidence"]:
            lines.append("")
        for item in hypothesis["limitations"]:
            lines.append(f"- 制約：{item}")
        lines.append("")
    lines.extend(["## 都道府県比較", "", "リゾート延べ宿泊者数の順序で掲載。複数軸を合算した出店推奨順位ではありません。", "", "|リゾート順位|都道府県|リゾート人泊|全施設順位|公式年間リゾート稼働率|下位3か月平均稼働率|月別人泊CV|上位3か月比率|", "|---:|---|---:|---:|---:|---:|---:|---:|"])
    for row in rows:
        lines.append(f"|{row['rank_resort'] or '—'}|{row['pref_name']}|{fmt(row['resort_guest_nights'], 0)}|{row['rank_total'] or '—'}|{fmt(row['annual_resort_occupancy'], 1, '%')}|{fmt(row['low_month_occupancy'], 1, '%')}|{fmt(row['monthly_cv'], 3)}|{fmt(row['top3_share'], 1, '%')}|")
    lines.extend(["", "## 計算方法と再現手順", "", "- リゾート比率＝リゾート人泊÷全施設人泊。全施設とリゾートの母集団を混同しません。", "- 下位3か月稼働率＝12か月のうち稼働率が低い3か月の単純平均。年間稼働率とは別の指標です。", "- 月別CV＝12か月リゾート人泊の母標準偏差÷平均。上位3か月比率はその人泊合計÷12か月人泊合計です。", "- 国内外相関＝同一年12か月の国内・外国人人泊のPearson相関。全施設・リゾートを別々に計算します。", "- 順位は降順・同値同順位（1,1,3方式）。Spearman相関のみ同順位に平均順位を用います。", "- 12か月が揃わない系列、分母がゼロ、定数系列の相関は算出不可。年次値と月次合計の丸め差は100人泊まで許容します。", "- 再計算：`python scripts/analyze.py`。元データ取得からの手順はREADMEを参照してください。", "", "## データ出典", "", "Excelの原本、取得時刻、SHA-256、使用表の詳細は[出典台帳](data_sources.md)とデータカタログにも保存します。", "", "|ID|年|資料|確認・抽出した表|利用状況|", "|---|---:|---|---|---|"])
    for source in dashboard["sources"]:
        tables = "、".join(source.get("tables", []))
        lines.append(f"|{source.get('source_id', '')}|{source.get('year', '')}|[{source.get('title', '統計資料')}]({source.get('url', '')})|{tables}|{source.get('usage', '')}|")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    processed = ROOT / "data" / "processed"
    annual = json.loads((processed / "prefecture_year.json").read_text(encoding="utf-8"))
    monthly = json.loads((processed / "prefecture_month.json").read_text(encoding="utf-8"))
    sources = json.loads((processed / "data_catalog.json").read_text(encoding="utf-8"))
    validate_data(annual, monthly)
    metrics = build_metrics(annual, monthly)
    years = sorted({row["year"] for row in annual})
    baseline_year = max(years)
    dashboard = {
        "meta": {"generated_at": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"), "years": years, "baseline_year": baseline_year, "analysis_version": "1.0.0", "annual_rows": len(annual), "monthly_rows": len(monthly)},
        "annual": annual, "monthly": monthly, "metrics": metrics,
        "hypotheses": build_hypotheses(metrics, baseline_year), "sources": sources,
    }
    output = ROOT / "public" / "data"
    output.mkdir(parents=True, exist_ok=True)
    (output / "dashboard.json").write_text(json.dumps(dashboard, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    write_csv(output / "prefecture_year.csv", annual)
    write_csv(output / "prefecture_month.csv", monthly)
    write_csv(processed / "metrics.csv", metrics)
    write_csv(output / "metrics.csv", metrics)
    write_report(dashboard, ROOT / "docs" / "analysis_results.md")
    print(f"Analysis complete: {len(years)} years, {len(annual)} annual rows, {len(monthly)} monthly rows; baseline {baseline_year}.")


if __name__ == "__main__":
    main()
