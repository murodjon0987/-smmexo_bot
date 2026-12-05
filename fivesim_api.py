"""5SIM virtual raqamlar API klienti.

Hujjat: https://docs.5sim.net
Muhim: 5SIM narxlari **rubl (RUB)** da keladi, kod esa so'mga aylantiradi.
"""

import aiohttp

import config

BASE_URL = (config.FIVESIM_BASE_URL or "https://5sim.net/v1").rstrip("/")


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {config.FIVESIM_API_KEY}",
        "Accept": "application/json",
    }


async def _get(url: str, with_auth: bool = False, timeout: int = 20):
    headers = _headers() if with_auth else {"Accept": "application/json"}
    async with aiohttp.ClientSession() as session:
        async with session.get(url, headers=headers, timeout=timeout) as resp:
            text = await resp.text()
            try:
                data = await resp.json(content_type=None)
            except Exception:
                data = {"error": text[:300] or f"HTTP {resp.status}"}
            if resp.status != 200 and isinstance(data, dict) and "error" not in data:
                data["error"] = text[:300] or f"HTTP {resp.status}"
            return data


async def get_prices(product: str) -> dict:
    """Mahsulot narxlari (davlat/operator bo'yicha)."""
    return await _get(f"{BASE_URL}/guest/prices?product={product}")


async def get_products() -> dict:
    """Mavjud barcha mahsulotlar."""
    return await _get(f"{BASE_URL}/guest/products/any/any")


async def get_countries() -> dict:
    """Mavjud davlatlar ro'yxati."""
    return await _get(f"{BASE_URL}/guest/countries")


async def get_balance() -> dict:
    return await _get(f"{BASE_URL}/user/profile", with_auth=True)


async def buy_number(country: str, product: str, operator: str = "any") -> dict:
    return await _get(
        f"{BASE_URL}/user/buy/activation/{country}/{operator}/{product}",
        with_auth=True,
    )


async def check_order(order_id: int) -> dict:
    return await _get(f"{BASE_URL}/user/check/{order_id}", with_auth=True)


async def finish_order(order_id: int) -> dict:
    return await _get(f"{BASE_URL}/user/finish/{order_id}", with_auth=True)


async def cancel_order(order_id: int) -> dict:
    return await _get(f"{BASE_URL}/user/cancel/{order_id}", with_auth=True)
