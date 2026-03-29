#!/usr/bin/env python3
"""
interactive.py
--------------
Enhanced interactive CLI with menus, prompts, and live validation.
Run with:  python interactive.py

No extra dependencies — pure Python stdlib + requests (already installed).
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
load_dotenv()

from bot.client import BinanceClient, BinanceAPIError, NetworkError
from bot.logging_config import setup_logging
from bot.orders import place_order, place_stop_market_order
from bot.validators import (
    validate_symbol, validate_side, validate_order_type,
    validate_quantity, validate_price
)

logger = setup_logging(debug=False)

# ── ANSI color helpers ────────────────────────────────────────────────────────

class C:
    RESET   = "\033[0m"
    BOLD    = "\033[1m"
    DIM     = "\033[2m"
    GREEN   = "\033[92m"
    YELLOW  = "\033[93m"
    RED     = "\033[91m"
    CYAN    = "\033[96m"
    BLUE    = "\033[94m"
    MAGENTA = "\033[95m"
    WHITE   = "\033[97m"

def green(t):   return f"{C.GREEN}{t}{C.RESET}"
def red(t):     return f"{C.RED}{t}{C.RESET}"
def yellow(t):  return f"{C.YELLOW}{t}{C.RESET}"
def cyan(t):    return f"{C.CYAN}{t}{C.RESET}"
def bold(t):    return f"{C.BOLD}{t}{C.RESET}"
def dim(t):     return f"{C.DIM}{t}{C.RESET}"
def magenta(t): return f"{C.MAGENTA}{t}{C.RESET}"

# ── UI primitives ─────────────────────────────────────────────────────────────

def clear():
    os.system("cls" if os.name == "nt" else "clear")

def banner():
    print(f"""
{cyan('  ╔══════════════════════════════════════════════════════╗')}
{cyan('  ║')}  {bold('⚡ Binance Futures Testnet — Interactive Bot')}        {cyan('║')}
{cyan('  ║')}     {dim('USDT-M Perpetual Futures  |  Testnet Mode')}        {cyan('║')}
{cyan('  ╚══════════════════════════════════════════════════════╝')}
""")

def divider(char="─", width=54):
    print(f"  {dim(char * width)}")

def section(title: str):
    print(f"\n  {cyan('◆')} {bold(title)}")
    divider()

def success(msg: str):
    print(f"\n  {green('✔')}  {msg}")

def error(msg: str):
    print(f"\n  {red('✘')}  {red(msg)}")

def warn(msg: str):
    print(f"  {yellow('⚠')}  {yellow(msg)}")

def info(msg: str):
    print(f"  {dim('ℹ')}  {dim(msg)}")

def spinner(msg: str, duration: float = 1.2):
    """Simple CLI spinner while waiting for API response."""
    frames = ["⠋","⠙","⠹","⠸","⠼","⠴","⠦","⠧","⠇","⠏"]
    end = time.time() + duration
    i = 0
    while time.time() < end:
        print(f"\r  {cyan(frames[i % len(frames)])}  {msg} ", end="", flush=True)
        time.sleep(0.08)
        i += 1
    print("\r" + " " * 50 + "\r", end="")

# ── Validated prompt helpers ──────────────────────────────────────────────────

def prompt(label: str, hint: str = "", default: str = "") -> str:
    """Simple prompt with optional hint and default."""
    hint_str  = f" {dim(f'({hint})')}" if hint else ""
    def_str   = f" {dim(f'[{default}]')}" if default else ""
    raw = input(f"  {cyan('›')} {bold(label)}{hint_str}{def_str}: ").strip()
    return raw if raw else default

def prompt_choice(label: str, choices: list[str], default: str = "") -> str:
    """Prompt with numbered menu."""
    print(f"\n  {bold(label)}")
    for i, c in enumerate(choices, 1):
        marker = green("●") if c == default else dim("○")
        print(f"    {marker}  {i}. {c}")
    while True:
        raw = input(f"\n  {cyan('›')} Enter number or value [{dim(default)}]: ").strip()
        if not raw and default:
            return default
        if raw.isdigit() and 1 <= int(raw) <= len(choices):
            return choices[int(raw) - 1]
        if raw.upper() in [c.upper() for c in choices]:
            return raw.upper()
        warn(f"Please enter a number 1–{len(choices)} or one of: {', '.join(choices)}")

def prompt_validated(label: str, validator, hint: str = "", default: str = "") -> any:
    """Prompt that loops until the validator passes, showing inline errors."""
    while True:
        raw = prompt(label, hint, default)
        try:
            return validator(raw)
        except ValueError as e:
            error(str(e))
            info("Please try again.")

# ── Screens ───────────────────────────────────────────────────────────────────

def screen_credentials() -> BinanceClient:
    """Credential entry screen — prefers .env, falls back to manual input."""
    section("API Credentials")

    api_key    = os.getenv("BINANCE_API_KEY", "")
    api_secret = os.getenv("BINANCE_API_SECRET", "")

    if api_key and api_secret:
        masked = api_key[:6] + "••••••" + api_key[-4:]
        success(f"Credentials loaded from .env  {dim(f'(key: {masked})')}")
    else:
        warn("No .env found — enter credentials manually.")
        api_key    = prompt("API Key",    hint="from testnet.binancefuture.com")
        api_secret = prompt("API Secret", hint="keep this safe")

    if not api_key or not api_secret:
        error("API key and secret are required.")
        sys.exit(1)

    return BinanceClient(api_key=api_key, api_secret=api_secret)


def screen_account(client: BinanceClient):
    """Show account balances."""
    section("Account Overview")
    spinner("Fetching account data…")

    try:
        account = client.get_account()
    except (BinanceAPIError, NetworkError) as exc:
        error(f"Could not fetch account: {exc}")
        return

    assets    = [a for a in account.get("assets", []) if float(a.get("walletBalance", 0)) > 0]
    positions = [p for p in account.get("positions", []) if float(p.get("positionAmt", 0)) != 0]

    if not assets:
        warn("No funded assets found on testnet.")
    else:
        print(f"\n  {'Asset':<8} {'Wallet Balance':>16}  {'Unrealized PnL':>16}")
        divider()
        for a in assets:
            bal  = float(a["walletBalance"])
            upnl = float(a.get("unrealizedProfit", 0))
            upnl_str = green(f"{upnl:>+.4f}") if upnl >= 0 else red(f"{upnl:>+.4f}")
            print(f"  {cyan(a['asset']):<8} {bal:>16.4f}  {upnl_str:>16}")

    if positions:
        print()
        section("Open Positions")
        print(f"  {'Symbol':<12} {'Qty':>10}")
        divider()
        for p in positions:
            amt = float(p["positionAmt"])
            col = green if amt > 0 else red
            print(f"  {p['symbol']:<12} {col(f'{amt:>+.4f}'):>10}")

    print()


def screen_place_order(client: BinanceClient):
    """Interactive order placement with step-by-step prompts and validation."""
    section("Place New Order")

    # ── Symbol ────────────────────────────────────────────────────────────────
    symbol = prompt_validated(
        "Symbol",
        validate_symbol,
        hint="e.g. BTCUSDT, ETHUSDT",
        default="BTCUSDT",
    )

    # ── Side ──────────────────────────────────────────────────────────────────
    side = prompt_choice("Side", ["BUY", "SELL"], default="BUY")

    # ── Order type ────────────────────────────────────────────────────────────
    order_type = prompt_choice(
        "Order Type",
        ["MARKET", "LIMIT", "STOP_MARKET"],
        default="MARKET",
    )

    # ── Quantity ──────────────────────────────────────────────────────────────
    quantity = prompt_validated(
        "Quantity",
        validate_quantity,
        hint="e.g. 0.01",
    )

    # ── Price (conditional) ───────────────────────────────────────────────────
    price      = None
    stop_price = None

    if order_type == "LIMIT":
        price = prompt_validated(
            "Limit Price",
            lambda v: validate_price(v, "LIMIT"),
            hint="must be above market for SELL, below for BUY",
        )

    elif order_type == "STOP_MARKET":
        stop_price = prompt_validated(
            "Stop Price",
            lambda v: validate_price(v, "LIMIT"),  # same numeric rules
            hint="triggers a market order when price hits this level",
        )

    # ── Confirmation ──────────────────────────────────────────────────────────
    print()
    section("Order Confirmation")
    print(f"  {'Symbol':<16} {cyan(symbol)}")
    print(f"  {'Side':<16} {(green if side=='BUY' else red)(side)}")
    print(f"  {'Type':<16} {yellow(order_type)}")
    print(f"  {'Quantity':<16} {quantity}")
    if price:
        print(f"  {'Limit Price':<16} {price}")
    if stop_price:
        print(f"  {'Stop Price':<16} {stop_price}")

    print()
    confirm = prompt_choice(
        "Confirm and place this order?",
        ["YES — Place Order", "NO — Go Back"],
        default="YES — Place Order",
    )
    if "NO" in confirm:
        warn("Order cancelled. Returning to menu.")
        return

    # ── Place ─────────────────────────────────────────────────────────────────
    print()
    spinner("Sending order to Binance Testnet…", duration=1.5)

    if order_type == "STOP_MARKET":
        result = place_stop_market_order(client, symbol, side, quantity, stop_price)
    else:
        result = place_order(client, symbol, side, order_type, quantity, price)

    # ── Result ────────────────────────────────────────────────────────────────
    if result.success:
        print(f"""
  {green('╔══════════════════════════════════════════════╗')}
  {green('║')}      {bold(green('✔  ORDER PLACED SUCCESSFULLY'))}           {green('║')}
  {green('╠══════════════════════════════════════════════╣')}
  {green('║')}  Order ID      : {str(result.order_id):<28}{green('║')}
  {green('║')}  Symbol        : {str(result.symbol):<28}{green('║')}
  {green('║')}  Side          : {str(result.side):<28}{green('║')}
  {green('║')}  Type          : {str(result.order_type):<28}{green('║')}
  {green('║')}  Status        : {str(result.status):<28}{green('║')}
  {green('║')}  Orig Qty      : {str(result.orig_qty):<28}{green('║')}
  {green('║')}  Executed Qty  : {str(result.executed_qty):<28}{green('║')}
  {green('║')}  Avg Price     : {str(result.avg_price or 'pending'):<28}{green('║')}
  {green('╚══════════════════════════════════════════════╝')}
""")
        logger.info("Interactive order success: orderId=%s", result.order_id)
    else:
        print(f"""
  {red('╔══════════════════════════════════════════════╗')}
  {red('║')}      {bold(red('✘  ORDER FAILED'))}                        {red('║')}
  {red('╠══════════════════════════════════════════════╣')}
  {red('║')}  {str(result.error)[:44]:<44}{red('║')}
  {red('╚══════════════════════════════════════════════╝')}
""")
        logger.error("Interactive order failed: %s", result.error)


def screen_main_menu(client: BinanceClient):
    """Main navigation menu."""
    while True:
        clear()
        banner()

        choice = prompt_choice(
            "What would you like to do?",
            [
                "📋  Place New Order",
                "💰  View Account Balance",
                "📄  View Log File Path",
                "🚪  Exit",
            ],
        )

        if "Place" in choice:
            screen_place_order(client)
            input(f"\n  {dim('Press Enter to return to menu…')}")

        elif "Account" in choice:
            screen_account(client)
            input(f"\n  {dim('Press Enter to return to menu…')}")

        elif "Log" in choice:
            from bot.logging_config import LOG_FILE
            print()
            info(f"Log file: {cyan(str(LOG_FILE))}")
            input(f"\n  {dim('Press Enter to return to menu…')}")

        elif "Exit" in choice:
            print(f"\n  {dim('Goodbye. Stay profitable. 📈')}\n")
            sys.exit(0)


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    clear()
    banner()
    client = screen_credentials()
    screen_main_menu(client)


if __name__ == "__main__":
    main()