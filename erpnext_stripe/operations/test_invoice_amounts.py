import unittest

from erpnext_stripe.operations.create_invoice import _get_quantity_and_rate, _get_rate
from erpnext_stripe.operations.test_create_invoice import _line_item, _rate_precision


class TestInvoiceAmounts(unittest.TestCase):
	def test_discounted_line_uses_net_after_allocated_discounts(self):
		line = _line_item(
			amount=10000,
			quantity=1,
			discount_amounts=[{"amount": 1000}],
			pricing={"unit_amount_decimal": "10000"},
		)
		self.assertEqual(_get_rate(line, 1), 90)

	def test_inclusive_vat_is_removed_before_erpnext_adds_tax(self):
		line = _line_item(amount=12400, taxes=[{"amount": 2400, "tax_behavior": "inclusive"}])
		self.assertEqual(_get_rate(line, 1), 100)

	def test_discount_and_inclusive_tax_are_applied_once(self):
		line = _line_item(
			amount=12400,
			discount_amounts=[{"amount": 1240}],
			taxes=[{"amount": 2160, "tax_behavior": "inclusive"}],
		)
		self.assertEqual(_get_rate(line, 1), 90)

	def test_exclusive_tax_is_not_subtracted_from_net(self):
		line = _line_item(amount=10000, taxes=[{"amount": 2400, "tax_behavior": "exclusive"}])
		self.assertEqual(_get_rate(line, 1), 100)

	def test_legacy_inclusive_tax_shape(self):
		line = _line_item(amount=12400, tax_amounts=[{"amount": 2400, "inclusive": True}])
		self.assertEqual(_get_rate(line, 1), 100)

	def test_zero_amount_does_not_fall_back_to_catalogue_price(self):
		line = _line_item(amount=0, pricing={"unit_amount_decimal": "10000"})
		self.assertEqual(_get_rate(line, 1), 0)

	def test_negative_proration_retains_sign(self):
		line = _line_item(amount=-1702, pricing={"unit_amount_decimal": "10000"})
		self.assertEqual(_get_rate(line, 1), -17.02)

	def test_discounted_fractional_unit_amount_keeps_precision_fallback(self):
		line = _line_item(amount=4000, discount_amounts=[{"amount": 595}], quantity=2)
		with _rate_precision(2):
			self.assertEqual(_get_quantity_and_rate(line), (1, 34.05))
