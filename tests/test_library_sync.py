import unittest
from unittest.mock import Mock

from telethon import events

from app.integrations.telegram import TelegramLibraryAdapter
from app.library.sync import LibrarySync
from app import config


class LibrarySyncTests(unittest.TestCase):
    def test_registers_live_handlers_once_on_the_shared_telegram_client(self):
        client = Mock()
        previous_client = config.client
        config.client = client
        self.addCleanup(setattr, config, "client", previous_client)
        telegram = TelegramLibraryAdapter()
        sync = LibrarySync(telegram, Mock(), Mock(), interval=60, schedule=Mock())

        sync.register_message_handlers()
        sync.register_message_handlers()

        self.assertEqual(client.add_event_handler.call_count, 3)
        event_types = [call.args[1] for call in client.add_event_handler.call_args_list]
        self.assertIsInstance(event_types[0], events.NewMessage)
        self.assertIsInstance(event_types[1], events.MessageEdited)
        self.assertIsInstance(event_types[2], events.MessageDeleted)
        self.assertIs(client, telegram.client)


if __name__ == "__main__":
    unittest.main()
