from erpnext_stripe.operations.create_credit_note import sync_refund


def handle(event):
	sync_refund(event.data.object.id)
