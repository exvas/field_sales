"""The Invoices tab must survive an invoice whose line has no item code."""

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from field_sales.Api import auth


class TestInvoiceListNeverSendsNull(FrappeTestCase):
	"""2026-12-07: no sales person could see a single invoice in the app.
	An opening invoice's line is "Opening Invoice Item" with no item code;
	the app reads item_code as text, and one null made it drop the whole
	list and show "No Invoices Found". 52 such invoices carried a sales
	person, so everybody who had one lost the tab."""

	def tearDown(self):
		frappe.local.request = None

	def _call(self, item):
		invoice = frappe._dict(
			name="OP-SI-TEST-0001",
			customer="C1",
			posting_date="2026-09-13",
			due_date="2026-09-13",
			grand_total=1000,
			outstanding_amount=1000,
			status="Unpaid",
		)

		def get_all(doctype, **kwargs):
			if doctype == "Sales Invoice":
				return [invoice]
			if doctype == "Sales Invoice Item":
				return [frappe._dict(item)]
			return []

		frappe.local.request = SimpleNamespace(args={"sales_person": "Somebody"})
		with (
			patch.object(auth, "_caller_has_view_all_role", return_value=False),
			patch.object(auth, "_dispatch_info_map", return_value={}),
			patch.object(frappe, "get_all", side_effect=get_all),
		):
			return auth.get_sales_invoice_list()

	def test_an_opening_line_comes_back_as_text(self):
		out = self._call(
			{"item_code": None, "item_name": "Opening Invoice Item", "qty": 1, "rate": 1000, "amount": 1000, "description": None}
		)
		self.assertEqual(out["status"], "success")
		item = out["invoices"][0]["items"][0]
		self.assertEqual(item["item_code"], "")
		self.assertEqual(item["description"], "")
		self.assertEqual(item["item_name"], "Opening Invoice Item")

	def test_no_item_field_is_ever_null(self):
		out = self._call(
			{"item_code": None, "item_name": None, "qty": None, "rate": None, "amount": None, "description": None}
		)
		item = out["invoices"][0]["items"][0]
		self.assertTrue(all(value is not None for value in item.values()), item)

	def test_an_ordinary_line_is_untouched(self):
		out = self._call(
			{"item_code": "7546", "item_name": "Hinge", "qty": 2, "rate": 50, "amount": 100, "description": "Hinge 4in"}
		)
		self.assertEqual(
			out["invoices"][0]["items"][0],
			{"item_code": "7546", "item_name": "Hinge", "qty": 2, "rate": 50, "amount": 100, "description": "Hinge 4in"},
		)
