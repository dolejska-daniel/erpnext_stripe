import datetime
import unittest
from unittest.mock import patch

from erpnext_stripe.operations.test_create_invoice import _run_with_fakes, _SalesInvoiceDoc, _stripe_invoice


class TestInvoiceDates(unittest.TestCase):
	def test_unix_due_date_is_converted_before_saving(self):
		doc = _SalesInvoiceDoc()
		with patch("erpnext_stripe.operations.create_invoice.get_system_timezone", return_value="UTC"):
			_run_with_fakes(_stripe_invoice(due_date=1782777600), doc)
		self.assertEqual(doc.saved_due_date, datetime.date(2026, 6, 30))

	def test_due_date_uses_site_timezone_at_midnight_boundary(self):
		doc = _SalesInvoiceDoc()
		with patch(
			"erpnext_stripe.operations.create_invoice.get_system_timezone", return_value="America/New_York"
		):
			_run_with_fakes(_stripe_invoice(due_date=1782777600), doc)
		self.assertEqual(doc.saved_due_date, datetime.date(2026, 6, 29))

	def test_missing_due_date_keeps_today_fallback(self):
		doc = _SalesInvoiceDoc()
		with patch("erpnext_stripe.operations.create_invoice.today", return_value="2026-06-01"):
			_run_with_fakes(_stripe_invoice(due_date=None), doc)
		self.assertEqual(doc.saved_due_date, "2026-06-01")
