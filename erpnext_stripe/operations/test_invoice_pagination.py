import datetime
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from erpnext_stripe.operations.create_invoice import _get_invoice_lines, _set_subscription_period


class TestInvoicePagination(unittest.TestCase):
	def test_complete_embedded_page_needs_no_api_request(self):
		lines = [SimpleNamespace(id="il_one")]
		invoice = SimpleNamespace(lines=SimpleNamespace(data=lines, has_more=False))
		with patch("erpnext_stripe.operations.create_invoice.stripe.StripeClient") as client:
			self.assertEqual(_get_invoice_lines(invoice, Mock()), lines)
			client.assert_not_called()

	def test_fetches_all_pages_instead_of_appending_first_page_twice(self):
		lines = [SimpleNamespace(id=f"il_{n}") for n in range(11)]
		invoice = SimpleNamespace(id="in_paged", lines=SimpleNamespace(data=lines[:10], has_more=True))
		with patch("erpnext_stripe.operations.create_invoice.stripe.StripeClient") as client:
			client.return_value.v1.invoices.line_items.list.return_value.auto_paging_iter.return_value = iter(
				lines
			)
			self.assertEqual(_get_invoice_lines(invoice, Mock()), lines)
			client.return_value.v1.invoices.line_items.list.assert_called_once_with(
				"in_paged", {"limit": 100}
			)
		self.assertEqual(len(invoice.lines.data), 10)

	def test_subscription_period_includes_later_pages(self):
		lines = [
			SimpleNamespace(period=SimpleNamespace(start=1704067200, end=1706745600)),
			SimpleNamespace(period=SimpleNamespace(start=1706745600, end=1709251200)),
		]
		invoice = SimpleNamespace(lines=SimpleNamespace(data=lines[:1]))
		doc = SimpleNamespace()
		with patch("erpnext_stripe.operations.create_invoice.get_system_timezone", return_value="UTC"):
			_set_subscription_period(doc, invoice, lines)
		self.assertEqual(doc.to_date, datetime.date(2024, 2, 29))

	def test_page_failure_propagates_instead_of_importing_a_partial_invoice(self):
		invoice = SimpleNamespace(id="in_paged", lines=SimpleNamespace(has_more=True))
		with patch("erpnext_stripe.operations.create_invoice.stripe.StripeClient") as client:
			client.return_value.v1.invoices.line_items.list.side_effect = RuntimeError("page failed")
			with self.assertRaises(RuntimeError):
				_get_invoice_lines(invoice, Mock())
