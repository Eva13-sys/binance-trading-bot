from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from bot.client import BinanceClient
from bot.validators import validate_all

logger = logging.getLogger("trading_bot.orders")

@dataclass
class OrderResult:
    success: bool
    order_id:int | None = None
    client_order_id: str | None= None
    symbol:str | None = None
    side:str | None = None
    order_type:str | None = None
    status:str | None = None
    orig_qty:str | None = None
    executed_qty: str | None = None
    avg_price:str | None= None
    price: str | None = None
    time_in_force: str | None = None
    raw:dict = field(default_factory=dict)
    error:str | None= None

    def display(self) -> str:
        if not self.success:
            return f"\n Order FAILED — {self.error}\n"

        lines = [
            "",
            "           ORDER PLACED SUCCESSFULLY          ",
            f"  │  Order ID      : {self.order_id:<27}│",
            f"  │  Symbol        : {self.symbol:<27}│",
            f"  │  Side          : {self.side:<27}│",
            f"  │  Type          : {self.order_type:<27}│",
            f"  │  Status        : {self.status:<27}│",
            f"  │  Orig Qty      : {self.orig_qty:<27}│",
            f"  │  Executed Qty  : {self.executed_qty:<27}│",
            f"  │  Avg Price     : {(self.avg_price or 'N/A'):<27}│",
        ]
        if self.price and self.order_type != "MARKET":
            lines.append(f"  │  Limit Price   : {self.price:<27}│")
        lines += [
            "",
        ]
        return "\n".join(lines)

def _parse_response(raw: dict) -> OrderResult:
    avg_price = raw.get("avgPrice") or raw.get("price") or "0"
    if avg_price == "0":
        avg_price = "pending"

    return OrderResult(
        success=True,
        order_id=raw.get("orderId"),
        client_order_id=raw.get("clientOrderId"),
        symbol=raw.get("symbol"),
        side=raw.get("side"),
        order_type=raw.get("type"),
        status=raw.get("status"),
        orig_qty=raw.get("origQty"),
        executed_qty=raw.get("executedQty"),
        avg_price=avg_price,
        price=raw.get("price"),
        time_in_force=raw.get("timeInForce"),
        raw=raw,
    )

def place_order(
    client: BinanceClient,
    symbol: str,
    side: str,
    order_type: str,
    quantity: float | str,
    price: float | str | None = None,
    time_in_force: str = "GTC",
    stop_price: float | str | None = None,
) -> OrderResult:
    try:
        params = validate_all(symbol, side, order_type, quantity, price)
    except ValueError as exc:
        logger.warning("Validation error: %s", exc)
        return OrderResult(success=False, error=str(exc))
    payload: dict[str, Any] = {
        "symbol":   params["symbol"],
        "side":     params["side"],
        "type":     params["order_type"],
        "quantity": params["quantity"],
    }

    if params["order_type"] == "LIMIT":
        payload["price"]       = params["price"]
        payload["timeInForce"] = time_in_force

    if params["order_type"] == "STOP_MARKET":
        if stop_price is None:
            return OrderResult(success=False, error="stopPrice is required for STOP_MARKET orders.")
        payload["stopPrice"] = round(float(stop_price), 8)

    logger.info(
        "Order request | symbol=%s side=%s type=%s qty=%s price=%s",
        payload["symbol"],
        payload["side"],
        payload["type"],
        payload["quantity"],
        payload.get("price", "MARKET"),
    )

    try:
        raw = client.place_order(**payload)
    except Exception as exc:       
        logger.error("Order placement failed: %s", exc)
        return OrderResult(success=False, error=str(exc))

    result = _parse_response(raw)
    logger.info(
        "Order result  | orderId=%s status=%s executedQty=%s avgPrice=%s",
        result.order_id,
        result.status,
        result.executed_qty,
        result.avg_price,
    )
    return result

def place_market_order(
    client: BinanceClient,
    symbol: str,
    side: str,
    quantity: float,
) -> OrderResult:
    """Shortcut for placing a MARKET order."""
    return place_order(client, symbol, side, "MARKET", quantity)


def place_limit_order(
    client: BinanceClient,
    symbol: str,
    side: str,
    quantity: float,
    price: float,
    time_in_force: str = "GTC",
) -> OrderResult:
    return place_order(client, symbol, side, "LIMIT", quantity, price, time_in_force)


def place_stop_market_order(
    client: BinanceClient,
    symbol: str,
    side: str,
    quantity: float,
    stop_price: float,
) -> OrderResult:
    return place_order(
        client, symbol, side, "STOP_MARKET", quantity,
        stop_price=stop_price,
    )
