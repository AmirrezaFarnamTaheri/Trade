"""Bounded socket read-ahead with receipt timestamps and no concurrent reads."""

import asyncio

import aiohttp

from ..domain.model import now_utc

MAX_FRAME_BATCH = 64


async def receive_text_messages(socket, *, timeout):
    """Yield public text frames, propagating timeout and stopping on terminal frames."""
    while True:
        async with asyncio.timeout(timeout):
            message = await socket.receive()
        if message.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
            return
        if message.type == aiohttp.WSMsgType.TEXT:
            yield message


async def receive_batches(messages, *, limit=MAX_FRAME_BATCH, linger=0.004, max_bytes=4_194_304):
    async def receive():
        item = await anext(messages)
        return item, now_utc()

    loop = asyncio.get_running_loop()
    pending = carry = None
    try:
        while True:
            try:
                first = carry or (await pending if pending is not None else await receive())
            except StopAsyncIteration:
                return
            pending = carry = None
            deadline = loop.time() + linger
            batch = [first]
            size = _text_bytes(first[0])
            while len(batch) < limit and size < max_bytes:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    break
                pending = asyncio.create_task(receive())
                done, _ = await asyncio.wait((pending,), timeout=remaining)
                if not done or pending.cancelled() or pending.exception() is not None:
                    # Publish messages already received before delivering a socket exception.
                    break
                item = pending.result()
                pending = None
                added = _text_bytes(item[0])
                if size + added > max_bytes:
                    carry = item
                    break
                batch.append(item)
                size += added
            yield batch
    finally:
        if pending is not None:
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)


def _text_bytes(message):
    data = message.data
    return len(data.encode("utf-8")) if isinstance(data, str) else 0
