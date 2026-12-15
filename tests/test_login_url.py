import unittest

from earshot.gui.login import login_url


class LoginUrlTest(unittest.TestCase):
    def test_finds_the_address_and_drops_a_trailing_period(self):
        text = "If your browser didn't open, use this link: https://cursor.com/login?a=1."
        self.assertEqual(login_url(text), "https://cursor.com/login?a=1")

    def test_ignores_a_line_without_an_address(self):
        self.assertIsNone(login_url("Waiting for browser authentication…"))
        self.assertIsNone(login_url(""))
