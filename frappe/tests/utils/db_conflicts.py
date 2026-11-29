from contextlib import contextmanager
from unittest import SkipTest

from MySQLdb.constants import ER

import frappe
from frappe.utils import now


@contextmanager
def snapshot_isolation():
	"""MariaDB's innodb_snapshot_isolation for this connection: writing a row that another
	transaction changed after this one read it fails with 1020."""
	frappe.db.rollback()
	try:
		previous = frappe.db.sql("select @@session.innodb_snapshot_isolation")[0][0]
	except frappe.db.OperationalError as e:
		if e.args and e.args[0] == ER.UNKNOWN_SYSTEM_VARIABLE:
			raise SkipTest("the database has no innodb_snapshot_isolation") from e
		raise
	frappe.db.sql("set session innodb_snapshot_isolation = 1")
	try:
		yield
	finally:
		frappe.db.rollback()
		frappe.db.sql("set session innodb_snapshot_isolation = %s", previous)


def commit_a_change_after_this_read(test, user: str):
	"""Read the User row in this transaction, then change it from another connection and commit,
	as another session of the same user does."""
	frappe.db.sql("select last_active from `tabUser` where name = %s", user)
	with test.secondary_connection():
		frappe.db.set_value("User", user, "last_active", now(), update_modified=False)
		frappe.db.commit()


@contextmanager
def user_row_locked(test, user: str, wait: int = 1):
	"""Another connection holds the User row's lock; this connection waits `wait` seconds for it."""
	previous = frappe.db.sql("select @@session.innodb_lock_wait_timeout")[0][0]
	frappe.db.sql("set session innodb_lock_wait_timeout = %s", wait)
	with test.secondary_connection():
		frappe.db.sql("select name from `tabUser` where name = %s for update", user)
	try:
		yield
	finally:
		with test.secondary_connection():
			frappe.db.rollback()
		frappe.db.sql("set session innodb_lock_wait_timeout = %s", previous)
