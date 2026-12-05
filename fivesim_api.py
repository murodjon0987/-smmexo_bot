import aiohttp
import config

BASE_URL = (config.FIVESIM_BASE_URL or "https://5sim.net/v1").rstrip("/")


async def get_prices(product: str) -> dict:
    url = f"{BASE_URL}/guest/prices?product={product}"
    async with aiohttp.ClientSession() as session:
        async with session.get(url, timeout=15) as resp:
            return await resp.json()


async def buy_number(country: str, product: str) -> dict:
    headers = {
        "Authorization": f"Bearer {config.FIVESIM_API_KEY}",
        "Accept": "application/json",
    }
    url = f"{BASE_URL}/user/buy/activation/{country}/any/{product}"
    async with aiohttp.ClientSession() as session:
        async with session.get(url, headers=headers, timeout=15) as resp:
            if resp.status != 200:
                text = await resp.text()
                return {"error": text or f"HTTP {resp.status}"}
            return await resp.json()


async def check_order(order_id: int) -> dict:
    headers = {
        "Authorization": f"Bearer {config.FIVESIM_API_KEY}",
        "Accept": "application/json",
    }
    url = f"{BASE_URL}/user/check/{order_id}"
    async with aiohttp.ClientSession() as session:
        async with session.get(url, headers=headers, timeout=15) as resp:
            return await resp.json()


async def cancel_order(order_id: int) -> dict:
    headers = {
        "Authorization": f"Bearer {config.FIVESIM_API_KEY}",
        "Accept": "application/json",
    }
    url = f"{BASE_URL}/user/cancel/{order_id}"
    async with aiohttp.ClientSession() as session:
        async with session.get(url, headers=headers, timeout=15) as resp:
            return await resp.json()
