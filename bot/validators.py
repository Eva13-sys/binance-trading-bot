from __future__ import annotations

VALID_SIDES = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP_MARKET"}
VALID_TIME_IN_FORCE = {"GTC", "IOC", "FOK"}

MIN_QUANTITY = 0.001
MAX_QUANTITY= 1_000_000.0
MIN_PRICE= 0.01
MAX_PRICE= 10_000_000.0


def validate_symbol(symbol: str) -> str:
    symbol = symbol.strip().upper()
    if not symbol:
        raise ValueError("Symbol cannot be empty")
    if not symbol.isalnum():
        raise ValueError(f"Symbol '{symbol}' must be alphanumeric")
    return symbol


def validate_side(side: str) -> str:
    side = side.strip().upper()
    if side not in VALID_SIDES:
        raise ValueError(f"Side must be one of {VALID_SIDES}, got '{side}'.")
    return side


def validate_order_type(order_type: str) -> str:
    order_type = order_type.strip().upper()
    if order_type not in VALID_ORDER_TYPES:
        raise ValueError(
            f"Order type must be one of {VALID_ORDER_TYPES}, got '{order_type}'."
        )
    return order_type


def validate_quantity(quantity: float | str) -> float:
    try:
        qty = float(quantity)
    except (TypeError, ValueError):
        raise ValueError(f"Quantity must be a number, got '{quantity}'.")
    if qty <= 0:
        raise ValueError("Quantity must be greater than 0.")
    if qty < MIN_QUANTITY:
        raise ValueError(f"Quantity {qty} is below minimum allowed ({MIN_QUANTITY}).")
    if qty > MAX_QUANTITY:
        raise ValueError(f"Quantity {qty} exceeds maximum allowed ({MAX_QUANTITY}).")
    return round(qty, 8)


def validate_price(price: float | str | None, order_type: str) -> float | None:
    if order_type == "MARKET":
        if price is not None:
            raise ValueError("Price should not be supplied for MARKET orders.")
        return None
    
    if price is None:
        raise ValueError(f"Price is required for {order_type} orders.")
    try:
        p = float(price)
    except (TypeError, ValueError):
        raise ValueError(f"Price must be a number, got '{price}'.")
    if p <= 0:
        raise ValueError("Price must be greater than 0.")
    if p < MIN_PRICE:
        raise ValueError(f"Price {p} is below minimum allowed ({MIN_PRICE}).")
    if p > MAX_PRICE:
        raise ValueError(f"Price {p} exceeds maximum allowed ({MAX_PRICE}).")
    return round(p, 8)


def validate_all(
    symbol: str,
    side: str,
    order_type: str,
    quantity: float | str,
    price: float | str | None = None,
) -> dict:
    symbol = validate_symbol(symbol)
    side = validate_side(side)
    order_type = validate_order_type(order_type)
    quantity= validate_quantity(quantity)
    price= validate_price(price, order_type)

    return {
        "symbol":symbol,
        "side":side,
        "order_type":order_type,
        "quantity":quantity,
        "price":price,
    }
