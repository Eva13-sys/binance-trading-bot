from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()  

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from bot.client import BinanceClient, BinanceAPIError, NetworkError
from bot.logging_config import setup_logging
from bot.orders import place_order, place_stop_market_order

BANNER = r"""
  ╔══════════════════════════════════════════════════════╗
  ║       Binance Futures Testnet — Trading Bot          ║
  ║             USDT-M Perpetual Futures                 ║
  ╚══════════════════════════════════════════════════════╝
"""

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trading_bot",
        description="Place orders on Binance Futures Testnet (USDT-M).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    creds = parser.add_argument_group("API Credentials (or set env vars)")
    creds.add_argument(
        "--api-key",
        default=os.getenv("BINANCE_API_KEY"),
        help="Binance Futures Testnet API key  [env: BINANCE_API_KEY]",
    )
    creds.add_argument(
        "--api-secret",
        default=os.getenv("BINANCE_API_SECRET"),
        help="Binance Futures Testnet API secret [env: BINANCE_API_SECRET]",
    )

    order = parser.add_argument_group("Order Parameters")
    order.add_argument("--symbol",   type=str, help="Trading pair, e.g. BTCUSDT")
    order.add_argument("--side",     type=str, choices=["BUY", "SELL"], help="Order side")
    order.add_argument(
        "--type",
        dest="order_type",
        type=str,
        choices=["MARKET", "LIMIT", "STOP_MARKET"],
        help="Order type",
    )
    order.add_argument("--quantity",   type=float, help="Asset quantity")
    order.add_argument("--price",      type=float, default=None, help="Limit price (LIMIT orders only)")
    order.add_argument("--stop-price", type=float, default=None, dest="stop_price",
                       help="Stop price (STOP_MARKET orders only)")
    order.add_argument(
        "--tif",
        default="GTC",
        choices=["GTC", "IOC", "FOK"],
        help="Time-in-force for LIMIT orders (default: GTC)",
    )
    util = parser.add_argument_group("Utility")
    util.add_argument("--account", action="store_true", help="Show account balances and exit")
    util.add_argument("--debug",   action="store_true", help="Enable DEBUG logging to console")

    return parser   

def _require_credentials(args: argparse.Namespace, logger) -> tuple[str, str]:
    api_key    = args.api_key
    api_secret = args.api_secret
    if not api_key or not api_secret:
        logger.error("API credentials are required. Provide via --api-key and --api-secret or set BINANCE_API_KEY and BINANCE_API_SECRET environment variables.")
        sys.exit(1)
    return api_key, api_secret


def _show_account(client: BinanceClient, logger) -> None:
    logger.info("Fetching account information …")
    try:
        account = client.get_account()
    except (BinanceAPIError, NetworkError) as exc:
        logger.error("Failed to fetch account: %s", exc)
        sys.exit(1)

    assets = [a for a in account.get("assets", []) if float(a.get("walletBalance", 0)) > 0]
    positions = [p for p in account.get("positions", []) if float(p.get("positionAmt", 0)) != 0]

    print("         Account Overview       ")

    for a in assets:
        bal  = float(a["walletBalance"])
        upnl = float(a.get("unrealizedProfit", 0))
        print(f" {a['asset']:<6}  Balance: {bal:>12.4f} ")
        if upnl != 0:
            print(f"       UPnL:   {upnl:>12.4f} ")
    if not assets:
        print("    No non-zero balances found.     ")

    if positions:
        print("      Open Positions         ")
        for p in positions:
            print(f"    {p['symbol']:<10} qty={float(p['positionAmt']):>8.4f}  ")


def _print_request_summary(args: argparse.Namespace) -> None:
    print(f"\n  Order Request Summary")
    print(f"  {'─' * 35}")
    print(f"  Symbol      : {args.symbol.upper()}")
    print(f"  Side        : {args.side.upper()}")
    print(f"  Type        : {args.order_type.upper()}")
    print(f"  Quantity    : {args.quantity}")
    if args.order_type == "LIMIT":
        print(f"  Price       : {args.price}")
        print(f"  TimeInForce : {args.tif}")
    if args.order_type == "STOP_MARKET":
        print(f"  Stop Price  : {args.stop_price}")
    print(f"  {'─' * 35}\n")


def main() -> None:
    parser = build_parser()
    args   = parser.parse_args()

    logger = setup_logging(debug=args.debug)

    print(BANNER)
    api_key, api_secret = _require_credentials(args, logger)
    client = BinanceClient(api_key=api_key, api_secret=api_secret)

    if args.account:
        _show_account(client, logger)
        return

    missing = [f for f in ("symbol", "side", "order_type", "quantity") if not getattr(args, f, None)]
    if missing:
        parser.error(
            f"The following arguments are required for order placement: "
            + ", ".join(f"--{f.replace('_', '-')}" for f in missing)
        )

    _print_request_summary(args)
    logger.info(
        "User request | symbol=%s side=%s type=%s qty=%s price=%s stop=%s",
        args.symbol, args.side, args.order_type, args.quantity,
        args.price, args.stop_price,
    )

    if args.order_type == "STOP_MARKET":
        if args.stop_price is None:
            logger.error("--stop-price is required for STOP_MARKET orders.")
            sys.exit(1)
        result = place_stop_market_order(
            client, args.symbol, args.side, args.quantity, args.stop_price
        )
    else:
        result = place_order(
            client,
            symbol=args.symbol,
            side=args.side,
            order_type=args.order_type,
            quantity=args.quantity,
            price=args.price,
            time_in_force=args.tif,
        )

    print(result.display())

    if result.success:
        logger.info("Order completed successfully (orderId=%s)", result.order_id)
        sys.exit(0)
    else:
        logger.error("Order failed: %s", result.error)
        sys.exit(1)


if __name__ == "__main__":
    main()
