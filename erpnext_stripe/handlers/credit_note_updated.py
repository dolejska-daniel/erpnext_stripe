from erpnext_stripe.operations.create_credit_note import sync


def handle(event):
	sync(event.data.object.id)
