"""Telegram operations shared by library sync and media streaming."""

from telethon import events, functions

from .. import config
from ..config import _peer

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


class TelegramLibraryAdapter:
    """Telegram operations used by the library synchronization service."""

    @property
    def client(self):
        return config.client

    async def resolve_group(self, chat):
        peer = await _peer(chat)
        return await self.client.get_entity(peer)

    async def forum_topics(self, entity):
        result = await self.client(
            functions.messages.GetForumTopicsRequest(
                peer=entity,
                offset_date=0,
                offset_id=0,
                offset_topic=0,
                limit=100,
            )
        )
        return result.topics

    async def get_messages(self, entity, ids):
        return await self.client.get_messages(entity, ids=ids)

    def iter_messages(self, entity, min_id):
        return self.client.iter_messages(entity, min_id=min_id)

    async def configured_chat(self):
        chat = config._configured_chat_id
        if chat is None:
            chat = await config._resolve_configured_group()
            config._configured_chat_id = chat
        return chat

    def add_handlers(self, on_message, on_deleted):
        self.client.add_event_handler(on_message, events.NewMessage())
        self.client.add_event_handler(on_message, events.MessageEdited())
        self.client.add_event_handler(on_deleted, events.MessageDeleted())
