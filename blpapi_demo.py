import argparse
import datetime as dt
import socket
import sys
from pathlib import Path

import blpapi


DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8194
DEFAULT_SECURITIES = ["IBM US Equity", "MSFT US Equity"]
DEFAULT_FIELDS = ["PX_LAST", "PX_OPEN", "SECURITY_NAME"]
BB_COMM_PATH = Path(r"C:\blp\DAPI\bbcomm.exe")


def is_port_open(host: str, port: int, timeout: float = 1.0) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        return sock.connect_ex((host, port)) == 0


def require_desktop_api(host: str, port: int) -> None:
    if is_port_open(host, port):
        return

    hint = f"Bloomberg Desktop API is not listening on {host}:{port}."
    if BB_COMM_PATH.exists() and host == DEFAULT_HOST and port == DEFAULT_PORT:
        hint += f" Start Bloomberg Terminal or run: {BB_COMM_PATH}"
    raise RuntimeError(hint)


def create_session(host: str, port: int) -> blpapi.Session:
    require_desktop_api(host, port)

    options = blpapi.SessionOptions()
    options.setServerHost(host)
    options.setServerPort(port)

    session = blpapi.Session(options)
    if not session.start():
        raise RuntimeError("Failed to start the Bloomberg session.")
    return session


def open_service(session: blpapi.Session, service_name: str) -> blpapi.Service:
    if not session.openService(service_name):
        raise RuntimeError(f"Failed to open service: {service_name}")
    return session.getService(service_name)


def collect_response(session: blpapi.Session) -> list[tuple[int, blpapi.Message]]:
    messages: list[tuple[int, blpapi.Message]] = []

    while True:
        event = session.nextEvent(5000)
        event_type = event.eventType()

        for message in event:
            if event_type == blpapi.Event.SESSION_STATUS:
                message_type = str(message.messageType())
                if message_type in {"SessionStartupFailure", "SessionTerminated"}:
                    raise RuntimeError(message.toString())
            messages.append((event_type, message))

        if event_type == blpapi.Event.RESPONSE:
            return messages


def print_messages(messages: list[tuple[int, blpapi.Message]]) -> None:
    for event_type, message in messages:
        print(f"=== Event {event_type} / {message.messageType()} ===")
        print(message.toString())


def build_reference_request(service: blpapi.Service, args: argparse.Namespace) -> blpapi.Request:
    request = service.createRequest("ReferenceDataRequest")
    for security in args.security:
        request.getElement("securities").appendValue(security)
    for field in args.field:
        request.getElement("fields").appendValue(field)
    return request


def build_historical_request(service: blpapi.Service, args: argparse.Namespace) -> blpapi.Request:
    request = service.createRequest("HistoricalDataRequest")
    request.getElement("securities").appendValue(args.security)
    for field in args.field:
        request.getElement("fields").appendValue(field)
    request.set("startDate", args.start_date)
    request.set("endDate", args.end_date)
    request.set("periodicitySelection", args.periodicity)
    return request


def build_intraday_bar_request(service: blpapi.Service, args: argparse.Namespace) -> blpapi.Request:
    request = service.createRequest("IntradayBarRequest")
    request.set("security", args.security)
    request.set("eventType", args.event_type)
    request.set("interval", args.interval)
    request.set("startDateTime", dt.datetime.fromisoformat(args.start_datetime))
    request.set("endDateTime", dt.datetime.fromisoformat(args.end_datetime))
    return request


def build_instrument_list_request(service: blpapi.Service, args: argparse.Namespace) -> blpapi.Request:
    request = service.createRequest("instrumentListRequest")
    request.set("query", args.query)
    request.set("maxResults", args.max_results)
    return request


def send_and_print(session: blpapi.Session, request: blpapi.Request) -> None:
    print("Submitting request:")
    print(request.toString())
    session.sendRequest(request)
    messages = collect_response(session)
    print_messages(messages)


def add_common_connection_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--host", default=DEFAULT_HOST, help="Bloomberg host")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Bloomberg port")


def build_parser() -> argparse.ArgumentParser:
    today = dt.date.today()

    parser = argparse.ArgumentParser(description="Minimal Bloomberg Desktop API demos.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    reference = subparsers.add_parser("reference", help="ReferenceDataRequest demo")
    add_common_connection_args(reference)
    reference.add_argument(
        "--security",
        action="append",
        default=list(DEFAULT_SECURITIES),
        help="Security to request. Repeat to add more securities.",
    )
    reference.add_argument(
        "--field",
        action="append",
        default=list(DEFAULT_FIELDS),
        help="Field to request. Repeat to add more fields.",
    )

    historical = subparsers.add_parser("historical", help="HistoricalDataRequest demo")
    add_common_connection_args(historical)
    historical.add_argument("--security", default="IBM US Equity", help="Single security")
    historical.add_argument(
        "--field",
        action="append",
        default=["PX_LAST"],
        help="Field to request. Repeat to add more fields.",
    )
    historical.add_argument(
        "--start-date",
        default=(today - dt.timedelta(days=7)).strftime("%Y%m%d"),
        help="Start date in YYYYMMDD format",
    )
    historical.add_argument(
        "--end-date",
        default=today.strftime("%Y%m%d"),
        help="End date in YYYYMMDD format",
    )
    historical.add_argument("--periodicity", default="DAILY", help="DAILY, WEEKLY, MONTHLY")

    intraday_bar = subparsers.add_parser("intraday-bar", help="IntradayBarRequest demo")
    add_common_connection_args(intraday_bar)
    intraday_bar.add_argument("--security", default="IBM US Equity", help="Single security")
    intraday_bar.add_argument("--event-type", default="TRADE", help="TRADE, BID, ASK, BEST_BID, BEST_ASK")
    intraday_bar.add_argument("--interval", type=int, default=60, help="Bar interval in minutes")
    intraday_bar.add_argument(
        "--start-datetime",
        default=(dt.datetime.now() - dt.timedelta(hours=2)).replace(microsecond=0).isoformat(),
        help="Start datetime in ISO format, for example 2026-04-02T09:30:00",
    )
    intraday_bar.add_argument(
        "--end-datetime",
        default=dt.datetime.now().replace(microsecond=0).isoformat(),
        help="End datetime in ISO format, for example 2026-04-02T11:30:00",
    )

    instrument_search = subparsers.add_parser("instrument-search", help="Instrument search demo")
    add_common_connection_args(instrument_search)
    instrument_search.add_argument("query", help="Free text Bloomberg instrument search query")
    instrument_search.add_argument("--max-results", type=int, default=20, help="Maximum results to return")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    session = None
    try:
        session = create_session(args.host, args.port)
        refdata_service = open_service(session, "//blp/refdata")

        if args.command == "reference":
            send_and_print(session, build_reference_request(refdata_service, args))
        elif args.command == "historical":
            send_and_print(session, build_historical_request(refdata_service, args))
        elif args.command == "intraday-bar":
            send_and_print(session, build_intraday_bar_request(refdata_service, args))
        elif args.command == "instrument-search":
            instrument_service = open_service(session, "//blp/instruments")
            send_and_print(session, build_instrument_list_request(instrument_service, args))
        else:
            parser.error(f"Unsupported command: {args.command}")
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    finally:
        if session is not None:
            session.stop()


if __name__ == "__main__":
    raise SystemExit(main())
