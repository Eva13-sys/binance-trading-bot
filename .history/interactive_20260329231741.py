#!/usr/bin/env python3
"""
interactive.py — Friendly trading bot interface
Run with: python interactive.py
"""

from __future__ import annotations
import os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
load_dotenv()

from bot.client import BinanceClient, BinanceAPIError, NetworkError
from bot.logging_config import setup_logging
from bot.orders import place_order, place_stop_market_order
from bot.validators import validate_symbol, validate_quantity, validate_price

logger = setup_logging(debug=False)

GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
BOLD   = "\033[1m"
DIM    = "\033[2m"
RESET  = "\033[0m"

def g(t): return f"{GREEN}{t}{RESET}"
def r(t): return f"{RED}{t}{RESET}"
def y(t): return f"{YELLOW}{t}{RESET}"
def c(t): return f"{CYAN}{t}{RESET}"
def b(t): return f"{BOLD}{t}{RESET}"
def d(t): return f"{DIM}{t}{RESET}"

def clear():
    os.system("cls" if os.name == "nt" else "clear")

def line():
    print(d("  " + "─" * 50))

def ask(question: str, default: str = "") -> str:
    hint = f" {d(f'(default: {default})')}" if default else ""
    val  = input(f"\n  {c('?')} {question}{hint}\n  {c('›')} ").strip()
    return val if val else default

def ask_choice(question: str, options: list[str]) -> str:
    print(f"\n  {b(question)}")
    for i, opt in enumerate(options, 1):
        print(f"    {d(str(i)+'.')}  {opt}")
    while True:
        val = input(f"\n  {c('›')} Pick a number: ").strip()
        if val.isdigit() and 1 <= int(val) <= len(options):
            chosen = options[int(val) - 1]
            print(f"  {g('✔')} Got it — {b(chosen)}")
            return chosen
        print(f"  {r('!')}  Please enter a number between 1 and {len(options)}.")

def ask_validated(question: str, validator, default: str = "") -> any:
    while True:
        raw = ask(question, default)
        try:
            return validator(raw)
        except ValueError as e:
            print(f"  {r('✘')}  {e}")
            print(f"  {d('Try again.')}")

def spin(msg: str, secs: float = 1.2):
    frames = ["⠋","⠙","⠸","⠼","⠴","⠦","⠧","⠇","⠏","⠹"]
    end = time.time() + secs
    i   = 0
    while time.time() < end:
        print(f"\r  {c(frames[i%len(frames)])}  {msg}   ", end="", flush=True)
        time.sleep(0.09)
        i += 1
    print("\r" + " "*55 + "\r", end="")

def show_banner():
    print(f"""
  {c('┌─────────────────────────────────────────────────┐')}
  {c('│')}   {b('Binance Futures Bot')}  {d('· Testnet · USDT-M')}         {c('│')}
  {c('└─────────────────────────────────────────────────┘')}""")

def login() -> BinanceClient:
    api_key    = os.getenv("BINANCE_API_KEY", "")
    api_secret = os.getenv("BINANCE_API_SECRET", "")

    if api_key and api_secret:
        masked = api_key[:4] + "••••" + api_key[-4:]
        print(f"\n  {g('✔')}  Credentials loaded  {d(f'(key: {masked})')}")
    else:
        print(f"\n  {y('!')}  No .env file found. Enter your testnet API credentials.")
        api_key    = ask("API Key")
        api_secret = ask("API Secret")

    if not api_key or not api_secret:
        print(f"\n  {r('✘')}  API key and secret are required. Exiting.")
        sys.exit(1)

    return BinanceClient(api_key=api_key, api_secret=api_secret)

def show_account(client: BinanceClient):
    print(f"\n  Hang on, fetching your balance...")
    spin("Talking to Binance...")

    try:
        account = client.get_account()
    except (BinanceAPIError, NetworkError) as e:
        print(f"\n  {r('✘')}  Could not fetch account: {e}")
        return

    assets    = [a for a in account.get("assets", []) if float(a.get("walletBalance", 0)) > 0]
    positions = [p for p in account.get("positions", []) if float(p.get("positionAmt", 0)) != 0]

    print()
    line()
    print(f"  {b('Your Balances')}")
    line()

    if not assets:
        print(f"  {y('!')}  No balance found. Go fund your testnet account first.")
    else:
        for a in assets:
            bal  = float(a["walletBalance"])
            upnl = float(a.get("unrealizedProfit", 0))
            pnl  = g(f"+{upnl:.4f}") if upnl >= 0 else r(f"{upnl:.4f}")
            print(f"  {c(a['asset']):<10}  Balance: {bal:.4f}   PnL: {pnl}")

    if positions:
        print()
        line()
        print(f"  {b('Open Positions')}")
        line()
        for p in positions:
            amt = float(p["positionAmt"])
            col = g if amt > 0 else r
            print(f"  {p['symbol']:<12}  qty: {col(f'{amt:+.4f}')}")
    print()

def place_order_flow(client: BinanceClient):
    print(f"\n  {b('Let us place an order.')}")
    print(f"  {d('Answer a few questions and we will handle the rest.')}\n")

    symbol = ask_validated(
        "What symbol? (e.g. BTCUSDT, ETHUSDT)",
        validate_symbol,
        default="BTCUSDT",
    )

    side_choice = ask_choice("Are you buying or selling?", ["BUY", "SELL"])
    side = side_choice

    type_choice = ask_choice(
        "What kind of order?",
        [
            "MARKET      — execute immediately at current price",
            "LIMIT       — execute only when price hits your target",
            "STOP_MARKET — trigger a market order at a stop price",
        ],
    )
    order_type = type_choice.split()[0]

    quantity = ask_validated(
        "How much quantity? (e.g. 0.01 for BTC)",
        validate_quantity,
    )

    price      = None
    stop_price = None

    if order_type == "LIMIT":
        price = ask_validated(
            "What limit price? (above market for SELL, below for BUY)",
            lambda v: validate_price(v, "LIMIT"),
        )
    elif order_type == "STOP_MARKET":
        stop_price = ask_validated(
            "What stop price should trigger the order?",
            lambda v: validate_price(v, "LIMIT"),
        )

    print()
    line()
    print(f"  {b('Here is your order summary:')}")
    line()
    print(f"  Symbol      {c(symbol)}")
    print(f"  Side        {g(side) if side=='BUY' else r(side)}")
    print(f"  Type        {y(order_type)}")
    print(f"  Quantity    {quantity}")
    if price:      print(f"  Limit Price {price}")
    if stop_price: print(f"  Stop Price  {stop_price}")
    line()

    go = ask_choice("Ready to send this order?", ["Yes, place it!", "No, cancel"])
    if "No" in go:
        print(f"\n  {y('!')}  Order cancelled. No worries.")
        return

    print()
    spin("Sending order to Binance Testnet...", secs=1.5)

    if order_type == "STOP_MARKET":
        result = place_stop_market_order(client, symbol, side, quantity, stop_price)
    else:
        result = place_order(client, symbol, side, order_type, quantity, price)

    print()
    line()
    if result.success:
        print(f"  {g('✔')}  {b('Order placed successfully!')}")
        line()
        print(f"  Order ID    {result.order_id}")
        print(f"  Status      {g(result.status)}")
        print(f"  Executed    {result.executed_qty} / {result.orig_qty}")
        print(f"  Avg Price   {result.avg_price or 'pending (limit order open)'}")
        logger.info("Order success: orderId=%s status=%s", result.order_id, result.status)
    else:
        print(f"  {r('✘')}  {b('Order failed.')}")
        line()
        print(f"  Reason: {r(result.error)}")
        print(f"\n  {d('Tip: Check the price is valid for your order type.')}")
        logger.error("Order failed: %s", result.error)
    line()

def main_menu(client: BinanceClient):
    while True:
        clear()
        show_banner()

        choice = ask_choice(
            "What do you want to do?",
            ["Place an order", "Check my balance", "Exit"],
        )

        if choice == "Place an order":
            place_order_flow(client)
            input(f"\n  {d('Press Enter to go back to the menu...')}")

        elif choice == "Check my balance":
            show_account(client)
            input(f"\n  {d('Press Enter to go back to the menu...')}")

        elif choice == "Exit":
            print(f"\n  {d('Goodbye! Good luck out there.')}\n")
            sys.exit(0)

def main():
    clear()
    show_banner()
    client = login()
    main_menu(client)

if __name__ == "__main__":
    main()
