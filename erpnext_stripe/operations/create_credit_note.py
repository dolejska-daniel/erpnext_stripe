import frappe
import stripe
from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return
from frappe.utils import flt

from erpnext_stripe.operations.create_bank_transaction import run as create_bank_transaction
from erpnext_stripe.operations.create_invoice import _get_tax_entries, _get_timestamp_date
from erpnext_stripe.utils import STRIPE_API_VERSION


def _client():
	settings = frappe.get_single("ERPNext Stripe Settings")
	return stripe.StripeClient(settings.get_password("api_key"), stripe_version=STRIPE_API_VERSION)


def sync(credit_id):
	# Events can arrive out of order: act on Stripe's current state, not the event snapshot.
	credit = _client().v1.credit_notes.retrieve(credit_id)
	return void(credit) if credit.status == "void" else run(credit)


def run(credit):
	"""Import an issued full credit as a native return, including its original VAT rows.

	Partial/custom-line credits require line-level mapping and are deliberately rejected.
	A refund bank movement remains separate from the revenue/VAT reversal.
	"""
	if credit.status != "issued":
		return
	if existing := frappe.db.get_value(
		"Sales Invoice", {"stripe_id": credit.id}, ["name", "docstatus"], as_dict=True
	):
		if existing.docstatus != 1:
			frappe.throw("The Stripe credit note has a draft or cancelled return. Review it before retrying.")
		return frappe.get_doc("Sales Invoice", existing.name)

	original = frappe.db.get_value("Sales Invoice", {"stripe_id": credit.invoice, "docstatus": 1}, "name")
	if not original:
		frappe.throw("Import and submit the original Stripe invoice before its credit note.")

	doc = make_sales_return(original)
	precision = doc.precision("grand_total")
	if credit.currency.upper() != doc.currency or flt(credit.amount / 100, precision) != -flt(
		doc.grand_total, precision
	):
		frappe.throw("Only full Stripe credit notes in the original invoice currency are supported.")
	tax = sum(row.amount for row in _get_tax_entries(credit, "total_taxes", "tax_amounts")) / 100
	if (
		credit.total_excluding_tax is None
		or flt(credit.total_excluding_tax / 100, precision) != -flt(doc.net_total, precision)
		or flt(tax, precision) != -flt(doc.total_taxes_and_charges, precision)
	):
		frappe.throw("Stripe credit note net and tax must match the full original invoice reversal.")

	doc.stripe_id = credit.id
	if credit.number:
		doc.name = credit.number
		doc.flags.name_set = True
	doc.set_posting_time = 1
	doc.posting_date = _get_timestamp_date(credit.created)
	doc.due_date = doc.posting_date
	doc.payment_terms_template = ""
	doc.payment_schedule = []
	doc.insert()
	doc.submit()
	return doc


def void(credit):
	if credit.status != "void":
		return
	if name := frappe.db.get_value("Sales Invoice", {"stripe_id": credit.id}, "name"):
		doc = frappe.get_doc("Sales Invoice", name)
		if doc.docstatus == 1:
			# Native cancellation refuses linked payments rather than silently deleting accounting history.
			doc.cancel()


def import_refund(refund):
	if refund.status != "succeeded":
		return
	if not refund.balance_transaction:
		frappe.throw("The successful Stripe refund has no balance transaction yet. Retry the event.")
	balance = _client().v1.balance_transactions.retrieve(refund.balance_transaction)
	return create_bank_transaction(balance, source=refund)


def sync_refund(refund_id):
	return import_refund(_client().v1.refunds.retrieve(refund_id))
