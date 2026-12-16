"""Telegram message retrieval shared by sync and media streaming."""

from . import config
from .config import _peer

msg_cache = {}  # (chat, mid) -> message (so seeking doesn't refetch every time)


def invalidate_message(chat, mid):
    msg_cache.pop((chat, mid), None)


async def _get_msg(chat, mid, fresh=False):
    key = (chat, mid)
    if fresh or key not in msg_cache:
        message = await config.client.get_messages(await _peer(chat), ids=mid)
        if not message:
            return None
        msg_cache[key] = message
        if len(msg_cache) > 50:
            msg_cache.pop(next(iter(msg_cache)))
    return msg_cache[key]


async def _next(iterator):
    return await iterator.__anext__()
