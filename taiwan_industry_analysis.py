import argparse
import csv
import datetime as dt
import math
import statistics
from pathlib import Path

import blpapi

from blpapi_demo import collect_response, create_session, open_service


DEFAULT_START_DATE = "20010101"
DEFAULT_END_DATE = "20251231"
DEFAULT_PRICE_FIELD = "PX_LAST"

CANDIDATE_UNIVERSE = [
    {"security": "TWSEELEC Index", "industry_en": "Electronics", "industry_zh": "電子工業"},
    {"security": "TWSESCI Index", "industry_en": "Semiconductors", "industry_zh": "半導體"},
    {"security": "TWSEECI Index", "industry_en": "Electronic Components", "industry_zh": "電子零組件"},
    {"security": "TWSEBKI Index", "industry_en": "Financial & Insurance", "industry_zh": "金融保險"},
    {"security": "TWSECPE Index", "industry_en": "Computer & Peripheral Equipment", "industry_zh": "電腦及週邊設備"},
    {"security": "TWSECII Index", "industry_en": "Communications & Internet", "industry_zh": "通信網路"},
    {"security": "TWSEOPE Index", "industry_en": "Optoelectronics", "industry_zh": "光電"},
    {"security": "TWSEOEI Index", "industry_en": "Other Electronics", "industry_zh": "其他電子"},
    {"security": "TWSEEPD Index", "industry_en": "Electronic Products Distribution", "industry_zh": "電子通路"},
    {"security": "TWSETRAN Index", "industry_en": "Shipping & Transportation", "industry_zh": "航運"},
    {"security": "TWSECON Index", "industry_en": "Building Materials & Construction", "industry_zh": "建材營造"},
    {"security": "TWSEDEPT Index", "industry_en": "Trading & Consumer Goods", "industry_zh": "貿易百貨"},
    {"security": "TWSEBMC Index", "industry_en": "Biotechnology & Medical Care", "industry_zh": "生技醫療"},
    {"security": "TWSESTEE Index", "industry_en": "Iron & Steel", "industry_zh": "鋼鐵"},
    {"security": "TWSEMACH Index", "industry_en": "Electric Machinery", "industry_zh": "電機機械"},
    {"security": "TWSEAUTO Index", "industry_en": "Automobile", "industry_zh": "汽車"},
    {"security": "TWSEOEG Index", "industry_en": "Oil, Gas & Electricity", "industry_zh": "油電燃氣"},
    {"security": "TWSECHI Index", "industry_en": "Chemical Industry", "industry_zh": "化學工業"},
    {"security": "TWSEPLAS Index", "industry_en": "Plastics", "industry_zh": "塑膠工業"},
    {"security": "TWSEFOOD Index", "industry_en": "Food", "industry_zh": "食品工業"},
    {"security": "TWSETEXT Index", "industry_en": "Textiles", "industry_zh": "紡織纖維"},
    {"security": "TWSECEM Index", "industry_en": "Cement", "industry_zh": "水泥工業"},
    {"security": "TWSEPP Index", "industry_en": "Paper & Pulp", "industry_zh": "造紙工業"},
    {"security": "TWSEGLP Index", "industry_en": "Glass & Ceramic", "industry_zh": "玻璃陶瓷"},
    {"security": "TWSEEAW Index", "industry_en": "Electrical & Cable", "industry_zh": "電器電纜"},
    {"security": "TWSERUB Index", "industry_en": "Rubber", "industry_zh": "橡膠工業"},
    {"security": "TWSEISI Index", "industry_en": "Information Service", "industry_zh": "資訊服務"},
    {"security": "TWSETOUR Index", "industry_en": "Tourism", "industry_zh": "觀光餐旅"},
]


def chunked(items: list[str], size: int) -> list[list[str]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def send_request(session: blpapi.Session, request: blpapi.Request) -> list[tuple[int, blpapi.Message]]:
    session.sendRequest(request)
    return collect_response(session)


def fetch_reference_data(
    session: blpapi.Session, service: blpapi.Service, securities: list[str], fields: list[str]
) -> dict[str, dict[str, object]]:
    results: dict[str, dict[str, object]] = {}

    for security_chunk in chunked(securities, 20):
        request = service.createRequest("ReferenceDataRequest")
        for security in security_chunk:
            request.getElement("securities").appendValue(security)
        for field in fields:
            request.getElement("fields").appendValue(field)

        for _, message in send_request(session, request):
            if not message.hasElement("securityData"):
                continue
            security_data = message.getElement("securityData")
            for idx in range(security_data.numValues()):
                security_entry = security_data.getValueAsElement(idx)
                security = security_entry.getElementAsString("security")
                field_data = security_entry.getElement("fieldData")
                row: dict[str, object] = {}
                for field in fields:
                    if field_data.hasElement(field):
                        element = field_data.getElement(field)
                        row[field] = element.getValue()
                results[security] = row
    return results


def fetch_historical_prices(
    session: blpapi.Session,
    service: blpapi.Service,
    security: str,
    start_date: str,
    end_date: str,
    field: str,
) -> list[dict[str, object]]:
    request = service.createRequest("HistoricalDataRequest")
    request.getElement("securities").appendValue(security)
    request.getElement("fields").appendValue(field)
    request.set("startDate", start_date)
    request.set("endDate", end_date)
    request.set("periodicitySelection", "DAILY")
    request.set("periodicityAdjustment", "ACTUAL")

    rows: list[dict[str, object]] = []

    for _, message in send_request(session, request):
        if not message.hasElement("securityData"):
            continue

        security_data = message.getElement("securityData")
        field_data_array = security_data.getElement("fieldData")
        for idx in range(field_data_array.numValues()):
            entry = field_data_array.getValueAsElement(idx)
            price = entry.getElementAsFloat(field) if entry.hasElement(field) else None
            if price is None:
                continue
            date_value = entry.getElement("date").getValue()
            if isinstance(date_value, dt.datetime):
                normalized_date = date_value.date()
            else:
                normalized_date = date_value
            rows.append(
                {
                    "date": normalized_date,
                    field: float(price),
                }
            )

    rows.sort(key=lambda row: row["date"])
    return rows


def compute_long_rows(
    history_rows: list[dict[str, object]],
    market_cap_rank: int,
    selection_market_cap: float,
    industry_en: str,
    industry_zh: str,
    security: str,
    field: str,
) -> list[dict[str, object]]:
    if not history_rows:
        return []

    long_rows: list[dict[str, object]] = []
    base_price = history_rows[0][field]
    previous_price = None

    for row in history_rows:
        price = row[field]
        daily_return = None if previous_price is None else (price / previous_price) - 1.0
        cumulative_return = (price / base_price) - 1.0
        long_rows.append(
            {
                "date": row["date"],
                "market_cap_rank": market_cap_rank,
                "selection_market_cap": selection_market_cap,
                "industry_en": industry_en,
                "industry_zh": industry_zh,
                "security": security,
                "px_last": price,
                "daily_return": daily_return,
                "cumulative_return": cumulative_return,
            }
        )
        previous_price = price

    return long_rows


def compute_summary(long_rows: list[dict[str, object]]) -> dict[str, object]:
    prices = [row["px_last"] for row in long_rows]
    dates = [row["date"] for row in long_rows]
    daily_returns = [row["daily_return"] for row in long_rows if row["daily_return"] is not None]

    start_price = prices[0]
    end_price = prices[-1]
    total_return = (end_price / start_price) - 1.0
    elapsed_years = max((dates[-1] - dates[0]).days / 365.25, 0.0)
    cagr = (end_price / start_price) ** (1 / elapsed_years) - 1.0 if elapsed_years > 0 else None
    annualized_vol = (
        statistics.stdev(daily_returns) * math.sqrt(252) if len(daily_returns) >= 2 else None
    )

    peak_price = start_price
    max_drawdown = 0.0
    for price in prices:
        peak_price = max(peak_price, price)
        drawdown = (price / peak_price) - 1.0
        max_drawdown = min(max_drawdown, drawdown)

    best_day_return = max(daily_returns) if daily_returns else None
    worst_day_return = min(daily_returns) if daily_returns else None

    first_row = long_rows[0]
    return {
        "market_cap_rank": first_row["market_cap_rank"],
        "selection_market_cap": first_row["selection_market_cap"],
        "industry_en": first_row["industry_en"],
        "industry_zh": first_row["industry_zh"],
        "security": first_row["security"],
        "history_start_date": dates[0],
        "history_end_date": dates[-1],
        "observations": len(long_rows),
        "start_price": start_price,
        "end_price": end_price,
        "total_return": total_return,
        "cagr": cagr,
        "annualized_volatility": annualized_vol,
        "max_drawdown": max_drawdown,
        "best_day_return": best_day_return,
        "worst_day_return": worst_day_return,
    }


def compute_annual_return_rows(long_rows: list[dict[str, object]]) -> list[dict[str, object]]:
    by_year: dict[int, list[dict[str, object]]] = {}
    for row in long_rows:
        by_year.setdefault(row["date"].year, []).append(row)

    annual_rows: list[dict[str, object]] = []
    for year, rows in sorted(by_year.items()):
        start_row = rows[0]
        end_row = rows[-1]
        annual_rows.append(
            {
                "year": year,
                "market_cap_rank": start_row["market_cap_rank"],
                "industry_en": start_row["industry_en"],
                "industry_zh": start_row["industry_zh"],
                "security": start_row["security"],
                "year_start_date": start_row["date"],
                "year_end_date": end_row["date"],
                "year_start_price": start_row["px_last"],
                "year_end_price": end_row["px_last"],
                "annual_return": (end_row["px_last"] / start_row["px_last"]) - 1.0,
            }
        )
    return annual_rows


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_wide_price_csv(path: Path, all_long_rows: list[dict[str, object]]) -> None:
    ordered_series: dict[str, list[dict[str, object]]] = {}
    ordered_labels: dict[str, str] = {}

    for row in all_long_rows:
        security = row["security"]
        ordered_series.setdefault(security, []).append(row)
        ordered_labels[security] = row["industry_en"]

    unique_dates = sorted({row["date"] for row in all_long_rows})
    column_order = [
        security
        for security, _ in sorted(
            ordered_labels.items(),
            key=lambda item: min(row["market_cap_rank"] for row in ordered_series[item[0]]),
        )
    ]

    lookup = {
        (row["date"], row["security"]): row["px_last"]
        for row in all_long_rows
    }

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        fieldnames = ["date"] + [f"{ordered_labels[security]} | {security}" for security in column_order]
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        for current_date in unique_dates:
            row = {"date": current_date}
            for security in column_order:
                row[f"{ordered_labels[security]} | {security}"] = lookup.get((current_date, security))
            writer.writerow(row)


def build_candidate_ranking_rows(
    candidate_map: dict[str, dict[str, str]],
    reference_data: dict[str, dict[str, object]],
    top_n: int,
    selection_date: dt.date,
) -> list[dict[str, object]]:
    rows = []
    for security, meta in candidate_map.items():
        market_cap = float(reference_data.get(security, {}).get("CUR_MKT_CAP", 0.0))
        rows.append(
            {
                "security": security,
                "industry_en": meta["industry_en"],
                "industry_zh": meta["industry_zh"],
                "selection_market_cap": market_cap,
                "selection_as_of_date": selection_date.isoformat(),
                "bloomberg_name": reference_data.get(security, {}).get("NAME"),
            }
        )

    rows.sort(key=lambda row: row["selection_market_cap"], reverse=True)
    for idx, row in enumerate(rows, start=1):
        row["market_cap_rank"] = idx
        row["selected_top_n"] = idx <= top_n
    return rows


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Download Taiwan top industry historical prices from Bloomberg.")
    parser.add_argument("--host", default="127.0.0.1", help="Bloomberg host")
    parser.add_argument("--port", type=int, default=8194, help="Bloomberg port")
    parser.add_argument("--start-date", default=DEFAULT_START_DATE, help="History start date in YYYYMMDD format")
    parser.add_argument("--end-date", default=DEFAULT_END_DATE, help="History end date in YYYYMMDD format")
    parser.add_argument("--top-n", type=int, default=12, help="How many industries to keep after market-cap ranking")
    parser.add_argument("--output-dir", default="output", help="Directory for CSV exports")
    return parser.parse_args()


def build_period_label(start_date: str, end_date: str) -> str:
    return f"{start_date[:4]}_{end_date[:4]}"


def main() -> int:
    args = parse_args()
    output_dir = Path(args.output_dir)
    selection_date = dt.date.today()
    period_label = build_period_label(args.start_date, args.end_date)
    session = None

    try:
        session = create_session(args.host, args.port)
        refdata_service = open_service(session, "//blp/refdata")

        candidate_map = {item["security"]: item for item in CANDIDATE_UNIVERSE}
        reference_data = fetch_reference_data(
            session,
            refdata_service,
            list(candidate_map),
            ["CUR_MKT_CAP", "NAME"],
        )
        candidate_ranking_rows = build_candidate_ranking_rows(
            candidate_map,
            reference_data,
            args.top_n,
            selection_date,
        )
        selected_rows = [row for row in candidate_ranking_rows if row["selected_top_n"]]

        all_long_rows: list[dict[str, object]] = []
        all_summary_rows: list[dict[str, object]] = []
        all_annual_rows: list[dict[str, object]] = []

        for selected in selected_rows:
            security = selected["security"]
            history = fetch_historical_prices(
                session,
                refdata_service,
                security=security,
                start_date=args.start_date,
                end_date=args.end_date,
                field=DEFAULT_PRICE_FIELD,
            )
            long_rows = compute_long_rows(
                history_rows=history,
                market_cap_rank=selected["market_cap_rank"],
                selection_market_cap=selected["selection_market_cap"],
                industry_en=selected["industry_en"],
                industry_zh=selected["industry_zh"],
                security=security,
                field=DEFAULT_PRICE_FIELD,
            )
            if not long_rows:
                continue

            all_long_rows.extend(long_rows)
            all_summary_rows.append(compute_summary(long_rows))
            all_annual_rows.extend(compute_annual_return_rows(long_rows))

        write_csv(
            output_dir / f"taiwan_industry_candidate_ranking_{selection_date.isoformat()}.csv",
            [
                "market_cap_rank",
                "selected_top_n",
                "security",
                "industry_en",
                "industry_zh",
                "selection_market_cap",
                "selection_as_of_date",
                "bloomberg_name",
            ],
            candidate_ranking_rows,
        )
        write_csv(
            output_dir / f"taiwan_top12_industry_prices_long_{period_label}.csv",
            [
                "date",
                "market_cap_rank",
                "selection_market_cap",
                "industry_en",
                "industry_zh",
                "security",
                "px_last",
                "daily_return",
                "cumulative_return",
            ],
            all_long_rows,
        )
        write_wide_price_csv(output_dir / f"taiwan_top12_industry_prices_wide_{period_label}.csv", all_long_rows)
        write_csv(
            output_dir / f"taiwan_top12_industry_summary_{period_label}.csv",
            [
                "market_cap_rank",
                "selection_market_cap",
                "industry_en",
                "industry_zh",
                "security",
                "history_start_date",
                "history_end_date",
                "observations",
                "start_price",
                "end_price",
                "total_return",
                "cagr",
                "annualized_volatility",
                "max_drawdown",
                "best_day_return",
                "worst_day_return",
            ],
            all_summary_rows,
        )
        write_csv(
            output_dir / f"taiwan_top12_industry_annual_returns_{period_label}.csv",
            [
                "year",
                "market_cap_rank",
                "industry_en",
                "industry_zh",
                "security",
                "year_start_date",
                "year_end_date",
                "year_start_price",
                "year_end_price",
                "annual_return",
            ],
            all_annual_rows,
        )

        print(f"Selection date: {selection_date.isoformat()}")
        print(f"Analysis window: {args.start_date} to {args.end_date}")
        print("Selected top industries by current market cap:")
        for row in selected_rows:
            print(
                f"{row['market_cap_rank']:>2}. {row['industry_en']} ({row['industry_zh']}) | "
                f"{row['security']} | market cap={row['selection_market_cap']:.2f}"
            )
        print(f"CSV files written to: {output_dir.resolve()}")
        return 0
    finally:
        if session is not None:
            session.stop()


if __name__ == "__main__":
    raise SystemExit(main())
