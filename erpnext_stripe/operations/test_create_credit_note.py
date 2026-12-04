import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import frappe

from erpnext_stripe.operations import create_credit_note as operation


def credit(**values):
	return SimpleNamespace(
		id="cn_test",
		invoice="in_test",
		status="issued",
		number="CN-TEST",
		created=1782777600,
		currency="eur",
		amount=12400,
		total_excluding_tax=10000,
		total_taxes=[SimpleNamespace(amount=2400)],
		**values,
	)


class TestCreateCreditNote(unittest.TestCase):
	def test_out_of_order_created_event_uses_current_void_state(self):
		current = credit()
		current.status = "void"
		with (
			patch.object(operation, "_client") as client,
			patch.object(operation, "run") as create,
			patch.object(operation, "void") as cancel,
		):
			client.return_value.v1.credit_notes.retrieve.return_value = current
			operation.sync(current.id)
			cancel.assert_called_once_with(current)
			create.assert_not_called()

	def reverse(self, source):
		doc = Mock(currency="EUR", grand_total=-124, net_total=-100, total_taxes_and_charges=-24)
		doc.precision.return_value = 2
		with (
			patch.object(frappe.db, "get_value", side_effect=[None, "SI-ORIGINAL"]),
			patch.object(operation, "make_sales_return", return_value=doc),
		):
			operation.run(source)
		return doc

	def test_issued_full_credit_submits_native_return(self):
		doc = self.reverse(credit())
		self.assertEqual(doc.stripe_id, "cn_test")
		doc.insert.assert_called_once()
		doc.submit.assert_called_once()

	def test_partial_or_wrong_currency_credit_is_rejected(self):
		for field, value in (("amount", 6200), ("currency", "usd"), ("total_excluding_tax", 9900)):
			with self.subTest(field=field):
				source = credit()
				setattr(source, field, value)
				with self.assertRaises(frappe.ValidationError):
					self.reverse(source)

	def test_duplicate_credit_returns_existing_submitted_return(self):
		with (
			patch.object(frappe.db, "get_value", return_value=SimpleNamespace(name="CN-TEST", docstatus=1)),
			patch.object(frappe, "get_doc", return_value="existing"),
			patch.object(operation, "make_sales_return") as factory,
		):
			self.assertEqual(operation.run(credit()), "existing")
			factory.assert_not_called()

	def test_out_of_order_credit_requires_original_invoice(self):
		with patch.object(frappe.db, "get_value", return_value=None):
			with self.assertRaises(frappe.ValidationError):
				operation.run(credit())

	def test_void_cancels_submitted_return_once(self):
		source = credit()
		source.status = "void"
		doc = Mock(docstatus=1)
		with (
			patch.object(frappe.db, "get_value", return_value="CN-TEST"),
			patch.object(frappe, "get_doc", return_value=doc),
		):
			operation.void(source)
			doc.cancel.assert_called_once()
			doc.docstatus = 2
			operation.void(source)
			doc.cancel.assert_called_once()

	def test_only_successful_refunds_create_bank_movements(self):
		for status in ("pending", "failed", "canceled"):
			with patch.object(operation, "create_bank_transaction") as create:
				operation.import_refund(SimpleNamespace(status=status))
				create.assert_not_called()

	def test_successful_refund_reuses_existing_balance_mapper(self):
		refund = SimpleNamespace(status="succeeded", balance_transaction="txn_refund")
		with (
			patch.object(frappe, "get_single"),
			patch.object(operation.stripe, "StripeClient") as client,
			patch.object(operation, "create_bank_transaction") as create,
		):
			operation.import_refund(refund)
			create.assert_called_once_with(
				client.return_value.v1.balance_transactions.retrieve.return_value, source=refund
			)
