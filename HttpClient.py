import aiohttp

async def make_request(
    session,
    url,
    method="POST",
    params=None,
    headers=None,
    data=None,
    json_data=None,
    cookies=None
):
    """
    Makes an asynchronous HTTP request using aiohttp.
    """
    timeout = aiohttp.ClientTimeout(total=30)  # 30 second timeout
    async with session.request(
        method,
        url,
        params=params,
        headers=headers,
        data=data,
        json=json_data,
        cookies=cookies,
        ssl=False,
        timeout=timeout
    ) as response:
        return await response.text() 