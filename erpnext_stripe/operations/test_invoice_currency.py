import unittest

from erpnext_stripe.operations.test_create_invoice import _run_with_fakes, _SalesInvoiceDoc, _stripe_invoice


class TestInvoiceCurrency(unittest.TestCase):
	def test_copies_stripe_currency_before_customer_defaults(self):
		invoice = _stripe_invoice()
		invoice.currency = "usd"
		doc = _SalesInvoiceDoc()
		_run_with_fakes(invoice, doc)
		self.assertEqual(doc.currency, "USD")

	def test_same_numeric_total_does_not_imply_same_currency(self):
		for currency in ("eur", "gbp"):
			with self.subTest(currency=currency):
				invoice = _stripe_invoice()
				invoice.currency = currency
				doc = _SalesInvoiceDoc()
				_run_with_fakes(invoice, doc)
				self.assertEqual(doc.currency, currency.upper())
