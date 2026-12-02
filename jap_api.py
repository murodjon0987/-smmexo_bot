import aiohttp
import config


async def _post(payload: dict) -> dict | list:
    if not config.JAP_API_KEY:
        raise RuntimeError("JAP_API_KEY topilmadi! .env faylini tekshiring.")
    data = {"key": config.JAP_API_KEY, **payload}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60)) as session:
        async with session.post(config.JAP_API_URL, data=data) as resp:
            resp.raise_for_status()
            return await resp.json()


async def get_balance() -> dict:
    return await _post({"action": "balance"})


async def get_services() -> list[dict]:
    res = await _post({"action": "services"})
    return res if isinstance(res, list) else []


async def add_order(service_id: int, link: str, quantity: int) -> dict:
    return await _post({
        "action": "add",
        "service": service_id,
        "link": link,
        "quantity": quantity,
    })


async def get_order_status(order_id: int) -> dict:
    return await _post({
        "action": "status",
        "order": order_id,
    })


async def refill_order(order_id: int) -> dict:
    return await _post({
        "action": "refill",
        "order": order_id,
    })
