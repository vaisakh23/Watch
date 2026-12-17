import asyncio
import unittest
from unittest.mock import patch

from app import create_app
from app.auth import session as auth_session
from app import config


class TelegramClientStub:
    def __init__(self):
        self.authorized = False
        self.sent_phones = []
        self.sign_ins = []

    async def is_user_authorized(self):
        return self.authorized

    async def send_code_request(self, phone):
        self.sent_phones.append(phone)

    async def sign_in(self, *args, **kwargs):
        self.sign_ins.append((args, kwargs))
        self.authorized = True


class AuthenticationRouteTests(unittest.TestCase):
    def setUp(self):
        self.client_stub = TelegramClientStub()
        self.original_client = config.client
        self.original_state = auth_session.state.copy()
        config.client = self.client_stub
        auth_session.state.update(stage="phone", phone=None)
        self.run_session = patch("app.auth.session.run", side_effect=asyncio.run)
        self.run_routes = patch("app.auth.routes.run", side_effect=asyncio.run)
        self.run_session.start()
        self.run_routes.start()
        self.addCleanup(self.run_session.stop)
        self.addCleanup(self.run_routes.stop)
        self.client = create_app().test_client()

    def tearDown(self):
        config.client = self.original_client
        auth_session.state.clear()
        auth_session.state.update(self.original_state)

    def test_login_page_renders_phone_form_from_auth_template(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'action="/login"', response.data)
        self.assertIn(b'name="phone"', response.data)

    def test_login_submission_saves_trimmed_phone_and_advances_to_code(self):
        response = self.client.post("/login", data={"phone": " +15551234567 "})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")
        self.assertEqual(self.client_stub.sent_phones, ["+15551234567"])
        self.assertEqual(auth_session.state["stage"], "code")

    def test_code_submission_signs_in_and_redirects_to_root(self):
        auth_session.state.update(stage="code", phone="+15551234567")

        response = self.client.post("/code", data={"code": " 12345 "})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")
        self.assertEqual(
            self.client_stub.sign_ins,
            [(("+15551234567", "12345"), {})],
        )
        self.assertEqual(auth_session.state["stage"], "main")

    def test_protected_library_redirects_unauthorized_visitors_to_login(self):
        response = self.client.get("/lib")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")


if __name__ == "__main__":
    unittest.main()
