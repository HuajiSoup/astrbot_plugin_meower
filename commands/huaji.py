import random
import re

import aiohttp

from astrbot.api import logger

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/58.0.3029.110 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.5",
    "Referer": "https://image.baidu.com",
}


async def urlAccessible(session: aiohttp.ClientSession, url: str, timeout: int = 10):
    try:
        timeoutObj = aiohttp.ClientTimeout(timeout)
        async with session.head(
            url, timeout=timeoutObj, allow_redirects=True
        ) as response:
            return response.status == 200
    except Exception:
        return False


async def search_image(keyword: str) -> str | None:
    page = random.randint(0, 300)
    page_len = 10
    url = f"https://image.baidu.com/search/acjson?tn=resultjson_com&ipn=rj&word={keyword}&pn={page}&rn={page_len}"

    async with aiohttp.ClientSession(headers=headers) as session:
        async with session.get(url) as response:
            if response.status != 200:
                logger.error(f"GET失败，状态码：{response.status}")
                return
            data = await response.json(content_type=None)

        # get all available possible images
        images = [
            {
                "low": img.get("middleURL"),
                "high": img.get("replaceUrl")[0].get("ObjUrl", ""),
            }
            for img in data.get("data")
            if img.get("middleURL") and img.get("replaceUrl")
        ]

        result = random.choice(images)
        res_low = result.get("low", "")  # 100% exist, but bad quality
        res_high = result.get("high", "")  # not sure exist, but high quality

        high_access = re.match(r"https?://.+", res_high) and await urlAccessible(
            session, res_high
        )
        if high_access:
            res = res_high
        else:
            res = res_low
        return res
