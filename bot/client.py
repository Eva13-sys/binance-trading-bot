from __future__ import annotations

import hashlib
import hmac
import logging
import time
from typing import Any
from urllib.parse import urlencode

import requests

logger = logging.getLogger("trading_bot.client")

class BinanceAPIError(Exception):
    def __init__(self, code:int, message:str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"Binance API Error {code}: {message}")

class NetworkError(Exception):
    def __init__(self, message:str) -> None:
        self.message = message
        super().__init__(f"Network Error: {message}")

class BinanceClient:
    BASE_URL="https://testnet.binancefuture.com"
    def __init__(
        self,
        api_key:str,
        api_secret:str,
        base_url:str | None = None,
        timeout:int = 10
    )-> None:
        if not api_key or not api_secret:
            raise ValueError("API key and secret are required for BinanceClient initialization.")
        self._api_key = api_key
        self._api_secret = api_secret
        self._base_url = (base_url or self.BASE_URL).rstrip("/")
        self._timeout = timeout

        self.session = requests.Session()
        self.session.headers.update({
            "X-MBX-APIKEY": self._api_key,
            "Content-Type": "application/x-www-form-urlencoded",
        })

        logger.debug("BinanceClient initialized with base URL: %s", self._base_url)

    def __sign(self, params:dict) -> str:
        query_string = urlencode(params)
        signature = hmac.new(
            self._api_secret.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()
        return signature
    
    def _build_signed_params(self, params:dict) -> dict:
        params["timestamp"] = int(time.time() * 1000)
        params["signature"] = self.__sign(params)
        return params
    
    def _request(
        self,
        method:str,
        endpoint:str,
        params:dict | None = None,
        signed:bool = False
    ) -> Any:
        params=params or {}
        if signed:
            params = self._build_signed_params(params)

        url = f"{self._base_url}{endpoint}"
        logger.debug(
            "-> %s %s | params=%s",
            method.upper(),
            endpoint,
            {k: v for k, v in params.items() if k != "signature"},
        )

        try:
            response = self.session.request(
                method=method,
                url=url,
                params=params if method.upper() == "GET" else None,
                data=params if method.upper() == "POST" else None,
                timeout=self._timeout
            )
        except requests.exceptions.ConnectionError as exc:
            logger.error("Network error during request: %s", exc)
            raise NetworkError(f"Cannot connect to {url}: {exc}") from exc
        except requests.exceptions.Timeout as exc:
            logger.error("Request timed out after %ss: %s",self._timeout, exc)
            raise NetworkError(f"Request timed out: {exc}") from exc
        except requests.exceptions.RequestException as exc:
            logger.error("Request error: %s", exc)
            raise NetworkError(f"Request error: {exc}") from exc
        
        logger.debug(" HTTPS 5s | body=%s | status=%s", response.text[:500], response.status_code)

        try:
            data=response.json()
        except ValueError:
            logger.error("Non-JSON response (status=%s): %s", response.status_code, response.text)
            raise BinanceAPIError(-1, f"Non-JSON response: {response.text[:200]}")
        
        if isinstance(data, dict) and "code" in data and data["code"] != 200:
            code = data.get("code", -1)
            msg  = data.get("msg", "Unknown error")
            logger.error("Binance API error code=%s msg=%s", code, msg)
            raise BinanceAPIError(code, msg)

        if not response.ok:
            raise BinanceAPIError(response.status_code, response.text[:200])

        return data
    
    def get_server_time(self) -> dict:
        return self._request("GET", "/fapi/v1/time", signed=False)

    def get_exchange_info(self, symbol: str) -> dict:
        return self._request("GET", "/fapi/v1/exchangeInfo", params={"symbol": symbol}, signed=False)

    def get_account(self) -> dict:
        return self._request("GET", "/fapi/v2/account", signed=True)

    def place_order(self, **kwargs) -> dict:
        logger.info("Placing order: %s", kwargs)
        result = self._request("POST", "/fapi/v1/order", params=kwargs, signed=True)
        logger.info("Order accepted: orderId=%s status=%s", result.get("orderId"), result.get("status"))
        return result

    def cancel_order(self, symbol: str, order_id: int) -> dict:
        return self._request(
            "DELETE",
            "/fapi/v1/order",
            params={"symbol": symbol, "orderId": order_id},
        )

    def get_open_orders(self, symbol: str) -> list:
        return self._request("GET", "/fapi/v1/openOrders", params={"symbol": symbol})
