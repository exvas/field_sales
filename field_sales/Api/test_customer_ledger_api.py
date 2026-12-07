"""The app's customer ledger: a salesman's own customers and nobody else's."""

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from field_sales.Api import auth

LEDGER = {"customer": "C1", "opening": 0, "closing": 500, "entries": [{"voucher_no": "SI-1"}]}


class TestCustomerLedgerApi(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		try:
			from chundakadan.chundakadan.api import customer_ledger
		except ImportError:
			self.skipTest("chundakadan is not installed on this site")
		self.cl = customer_ledger
		self.customer = frappe.db.get_value("Customer", {"disabled": 0}, "name", order_by="name asc")
		if not self.customer:
			self.skipTest("no customer on this bench")

	def tearDown(self):
		frappe.local.request = None

	def _call(self, fn, view_all=False, own="Me", owns=True, **args):
		frappe.local.request = SimpleNamespace(args={"company": "Co", **args})
		frappe.local.response = frappe._dict()
		self.asked = {}

		def ledger(customer, company, from_date=None, to_date=None):
			self.asked = {"customer": customer, "from_date": from_date, "to_date": to_date}
			return dict(LEDGER)

		def customers(company, sales_person=None, search=None, **kw):
			self.asked = {"sales_person": sales_person, "search": search}
			return [{"customer": "C1", "balance": 500}, {"customer": "C2", "balance": 250}]

		with (
			patch.object(auth, "_caller_has_view_all_role", return_value=view_all),
			patch.object(auth, "_resolve_caller_sales_person", return_value=own),
			patch.object(self.cl, "owns", return_value=owns),
			patch.object(self.cl, "ledger", side_effect=ledger),
			patch.object(self.cl, "customers", side_effect=customers),
		):
			fn()
		return frappe.local.response

	# -- the ledger itself --------------------------------------------------

	def test_a_salesman_opens_their_own_customer(self):
		out = self._call(auth.get_customer_ledger, customer=self.customer)
		self.assertEqual(out["http_status_code"], 200)
		self.assertEqual(out["data"]["closing"], 500)

	def test_somebody_else_s_customer_is_refused(self):
		"""Refused, not emptied: an empty ledger would say the customer owes
		nothing."""
		out = self._call(auth.get_customer_ledger, owns=False, customer=self.customer)
		self.assertEqual(out["http_status_code"], 403)
		self.assertIsNone(out["data"])
		self.assertEqual(self.asked, {}, "the ledger must not even be read")

	def test_a_manager_opens_anybody_s(self):
		out = self._call(auth.get_customer_ledger, view_all=True, owns=False, customer=self.customer)
		self.assertEqual(out["http_status_code"], 200)

	def test_a_login_with_no_sales_person_is_refused(self):
		out = self._call(auth.get_customer_ledger, own=None, customer=self.customer)
		self.assertEqual(out["http_status_code"], 404)

	def test_the_customer_is_required(self):
		self.assertEqual(self._call(auth.get_customer_ledger)["http_status_code"], 400)

	def test_an_unknown_customer_is_not_found(self):
		out = self._call(auth.get_customer_ledger, view_all=True, customer="no-such-customer-xyz")
		self.assertEqual(out["http_status_code"], 404)

	def test_the_dates_are_passed_through(self):
		self._call(auth.get_customer_ledger, customer=self.customer, from_date="2026-10-01", to_date="2026-10-31")
		self.assertEqual(self.asked["from_date"], "2026-10-01")
		self.assertEqual(self.asked["to_date"], "2026-10-31")

	# -- the list of customers ----------------------------------------------

	def test_a_salesman_s_list_is_forced_to_themselves(self):
		"""Passing another name changes nothing."""
		self._call(auth.get_ledger_customers, own="Me", sales_person="Somebody Else")
		self.assertEqual(self.asked["sales_person"], "Me")

	def test_a_manager_sees_everybody_or_one_executive(self):
		self._call(auth.get_ledger_customers, view_all=True)
		self.assertIsNone(self.asked["sales_person"])
		self._call(auth.get_ledger_customers, view_all=True, sales_person="Anshaf")
		self.assertEqual(self.asked["sales_person"], "Anshaf")

	def test_the_list_totals_the_balances(self):
		out = self._call(auth.get_ledger_customers)
		self.assertEqual(out["data"]["total_balance"], 750)
		self.assertEqual(len(out["data"]["customers"]), 2)

	def test_the_list_refuses_a_login_with_no_sales_person(self):
		self.assertEqual(self._call(auth.get_ledger_customers, own=None)["http_status_code"], 404)
