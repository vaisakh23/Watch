"""Index and reconcile media items from the configured Telegram forum group."""

import asyncio
import logging
import os
import threading
import time

from telethon import events, functions

from . import config
from .config import loop, _peer
from .persistence.sqlite import db, dbx, dblock
from .media import VIDEO_EXT, apply_alias, make_key, parse
from .settings import settings
from .telegram import invalidate_message

logger = logging.getLogger(__name__)


class SQLiteLibraryRepository:
    """SQLite persistence for indexed media and sync checkpoints."""

    def __init__(self, connection=db, lock=dblock):
        self.connection = connection
        self.lock = lock

    def query(self, sql, args=()):
        with self.lock:
            cur = self.connection.execute(sql, args)
            self.connection.commit()
            return cur.fetchall()

    def save_items(self, rows):
        if not rows:
            return
        with self.lock:
            self.connection.executemany(
                "INSERT OR REPLACE INTO items VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows
            )
            self.connection.commit()

    def aliases(self, chat):
        return {
            a["old_key"]: (a["new_key"], a["new_title"])
            for a in self.query("SELECT * FROM alias WHERE chat=?", (chat,))
        }

    def remove_item(self, chat, mid, source):
        existing = self.query(
            "SELECT title FROM items WHERE chat=? AND mid=?", (chat, mid)
        )
        self.query("DELETE FROM items WHERE chat=? AND mid=?", (chat, mid))
        if existing:
            logger.info(
                "Media removed from library (title=%r, message=%s, source=%s)",
                existing[0]["title"], mid, source,
            )

    def refresh_topics(self, chat, topics):
        rows = [(chat, t.id, t.title) for t in topics if hasattr(t, "title")]
        with self.lock:
            self.connection.executemany(
                "INSERT OR REPLACE INTO topics VALUES (?,?,?)", rows
            )
            self.connection.commit()

    def last_sync(self, chat):
        rows = self.query("SELECT synced_at FROM meta WHERE chat=?", (chat,))
        return rows[0]["synced_at"] if rows else 0

    def last_message_id(self, chat):
        rows = self.query("SELECT last_id FROM meta WHERE chat=?", (chat,))
        return rows[0]["last_id"] if rows else 0

    def indexed_count(self, chat):
        rows = self.query("SELECT COUNT(*) AS total FROM items WHERE chat=?", (chat,))
        return rows[0]["total"] if rows else 0

    def indexed_batch(self, chat, after_mid, limit=100):
        return self.query(
            "SELECT mid FROM items WHERE chat=? AND mid>? ORDER BY mid LIMIT ?",
            (chat, after_mid, limit),
        )

    def finish_sync(self, chat, last_id, synced_at):
        self.query(
            "INSERT OR REPLACE INTO meta VALUES (?,?,?)",
            (chat, last_id, synced_at),
        )


class TelethonLibraryAdapter:
    """Telegram operations used by the library sync module."""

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


def _is_media(file):
    mime = (file.mime_type or "").lower()
    if mime.startswith(("video/", "audio/")):
        return True
    return (file.name or "").lower().endswith(VIDEO_EXT)


def _topic_of(message):
    reply = message.reply_to
    if reply and getattr(reply, "forum_topic", False):
        return reply.reply_to_top_id or reply.reply_to_msg_id or 1
    return 1


class LibrarySync:
    """Own library indexing, repair, live updates and observable sync progress."""

    def __init__(self, telegram, repository, cache_invalidator, interval, schedule=None):
        self.telegram = telegram
        self.repository = repository
        self.cache_invalidator = cache_invalidator
        self.interval = interval
        self.schedule = schedule or (
            lambda coroutine: asyncio.run_coroutine_threadsafe(coroutine, loop)
        )
        self.sync_state = {}
        self._state_lock = threading.RLock()
        self._handlers_registered = False

    def _item_row(self, chat, message, aliases=None):
        file = message.file
        if not file or not _is_media(file):
            return None
        name = file.name or (message.text or "").split("\n")[0].strip() or f"file_{message.id}"
        if not os.path.splitext(name)[1]:
            name += file.ext or ""
        info = parse(name, message.text or "")
        aliases = aliases if aliases is not None else self.repository.aliases(chat)
        key, title = apply_alias(aliases, make_key(info), info["title"])
        return (
            chat,
            message.id,
            _topic_of(message),
            name,
            file.size or 0,
            int(message.date.timestamp()),
            title,
            key,
            info["season"],
            info["episode"],
            info["year"],
        )

    def register_message_handlers(self):
        """Listen for live library changes after the Telegram client connects."""
        if self._handlers_registered:
            return

        async def on_message(event):
            try:
                chat = await self.telegram.configured_chat()
                if event.chat_id != int(chat):
                    return
                message = event.message
                row = self._item_row(chat, message)
                if row:
                    self.repository.save_items([row])
                    logger.info(
                        "Media arrived or updated (title=%r, year=%s, message=%s)",
                        row[6], row[10] or "unknown", row[1],
                    )
                else:
                    self.repository.remove_item(chat, message.id, "Telegram edit")
                self.cache_invalidator(chat, message.id)
            except Exception:  # noqa: BLE001
                logger.exception("Telegram message event failed")

        async def on_deleted(event):
            if event.chat_id is None:
                return
            try:
                chat = await self.telegram.configured_chat()
                if event.chat_id != int(chat):
                    return
                for mid in event.deleted_ids:
                    self.repository.remove_item(chat, mid, "Telegram deletion")
                    self.cache_invalidator(chat, mid)
            except Exception:  # noqa: BLE001
                logger.exception("Telegram deletion event failed")

        self.telegram.add_handlers(on_message, on_deleted)
        self._handlers_registered = True
        logger.info("Telegram media arrival, edit, and deletion handlers registered")

    def start(self, chat, changes=False):
        with self._state_lock:
            state = self.sync_state.setdefault(chat, {})
            if state.get("running"):
                logger.info("Library sync already running (chat=%s)", chat)
                return
            state.update(
                running=True, scanned=0, found=0, total=0,
                error=None, phase="starting",
            )
        logger.info("Library sync queued (chat=%s, checking_changes=%s)", chat, changes)
        self.schedule(self._sync(chat, changes))

    def maybe_start(self, chat):
        state = self.sync_state.get(chat, {})
        if state.get("running"):
            return
        now = time.time()
        if (
            now - self.repository.last_sync(chat) > self.interval
            and now - state.get("done_at", 0) > self.interval
        ):
            self.start(chat)

    def status(self, chat):
        return self.sync_state.get(chat, {})

    async def _sync(self, chat, changes=False):
        started = time.monotonic()
        last_progress_log = 0
        state = self.sync_state.setdefault(chat, {})
        state.update(
            running=True,
            scanned=0,
            found=0,
            total=0,
            error=None,
            phase="checking existing messages" if changes else "scanning new messages",
        )
        logger.info(
            "Library sync started (chat=%s, mode=%s)",
            chat,
            "repair and new media" if changes else "new media",
        )

        def log_progress():
            nonlocal last_progress_log
            scanned = state.get("scanned", 0)
            if scanned - last_progress_log >= 500:
                logger.info(
                    "Library sync progress (chat=%s, phase=%s, scanned=%s, media=%s)",
                    chat, state.get("phase"), scanned, state.get("found", 0),
                )
                last_progress_log = scanned

        try:
            entity = await self.telegram.resolve_group(chat)
            # A forum topic lookup is a precondition: a non-forum group must not
            # be indexed as a library.
            topics = await self.telegram.forum_topics(entity)
            self.repository.refresh_topics(chat, topics)

            last = self.repository.last_message_id(chat)
            aliases = self.repository.aliases(chat)

            if changes:
                state["total"] = self.repository.indexed_count(chat)
                last_mid = 0
                while True:
                    rows = self.repository.indexed_batch(chat, last_mid)
                    batch_ids = [row["mid"] for row in rows]
                    if not batch_ids:
                        break
                    last_mid = batch_ids[-1]
                    messages = await self.telegram.get_messages(entity, batch_ids)
                    by_id = {message.id: message for message in messages if message}
                    for mid in batch_ids:
                        message = by_id.get(mid)
                        if message:
                            row = self._item_row(chat, message, aliases)
                            if row:
                                self.repository.save_items([row])
                                state["found"] += 1
                                logger.info(
                                    "Media processed from sync (title=%r, year=%s, message=%s)",
                                    row[6], row[10] or "unknown", row[1],
                                )
                            else:
                                self.repository.remove_item(chat, mid, "sync repair")
                        else:
                            self.repository.remove_item(chat, mid, "sync repair")
                        self.cache_invalidator(chat, mid)
                        state["scanned"] += 1
                        log_progress()

            state["phase"] = "scanning new messages"
            newmax, batch = last, []
            async for message in self.telegram.iter_messages(entity, min_id=last):
                state["scanned"] += 1
                newmax = max(newmax, message.id)
                row = self._item_row(chat, message, aliases)
                if not row:
                    log_progress()
                    continue
                batch.append(row)
                state["found"] += 1
                if len(batch) >= 200:
                    self.repository.save_items(batch)
                    self._log_saved(batch)
                    batch = []
                log_progress()
            self.repository.save_items(batch)
            self._log_saved(batch)
            self.repository.finish_sync(chat, newmax, int(time.time()))
        except Exception as error:  # noqa: BLE001
            state["error"] = str(error)
            logger.exception("Library sync failed (chat=%s, phase=%s)", chat, state.get("phase"))
        finally:
            state["running"] = False
            state["phase"] = "done"
            state["done_at"] = time.time()
            logger.info(
                "Library sync finished (chat=%s, scanned=%s, media=%s, duration=%.1fs, error=%s)",
                chat, state.get("scanned", 0), state.get("found", 0),
                time.monotonic() - started, bool(state.get("error")),
            )

    @staticmethod
    def _log_saved(rows):
        for row in rows:
            logger.info(
                "Media processed from sync (title=%r, year=%s, message=%s)",
                row[6], row[10] or "unknown", row[1],
            )


library_sync = LibrarySync(
    TelethonLibraryAdapter(),
    SQLiteLibraryRepository(),
    invalidate_message,
    settings.sync_every,
)
