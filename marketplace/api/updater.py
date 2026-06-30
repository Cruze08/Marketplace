"""
marketplace/api/updater.py
Checks GitHub for newer commits on installed apps
and triggers bench update.
"""

import frappe
import subprocess
import os
from frappe.utils import now_datetime


@frappe.whitelist()
def check_updates():
    """
    Returns list of installed apps that have
    newer commits on GitHub than last_commit in our cache.
    """
    installed = frappe.get_all(
        "Marketplace App",
        filters={"is_installed": 1},
        fields=["name", "app_name", "github_url", "last_commit", "stars"]
    )

    updates_available = []
    for app in installed:
        from marketplace.api.github import get_github_stats
        stars, latest_commit, _ = get_github_stats(app.github_url)

        if latest_commit and latest_commit != str(app.last_commit or ""):
            updates_available.append({
                "app_name":      app.app_name,
                "github_url":    app.github_url,
                "our_commit":    str(app.last_commit or "Unknown"),
                "latest_commit": latest_commit,
            })

    return updates_available


@frappe.whitelist()
def update_app(app_name):
    """Triggers bench update for a specific app."""
    if "System Manager" not in frappe.get_roles():
        frappe.throw("Only System Manager can update apps.")

    log = frappe.new_doc("App Install Log")
    log.app_name   = app_name
    log.action     = "Update"
    log.status     = "In Progress"
    log.started_at = now_datetime()
    log.insert(ignore_permissions=True)
    frappe.db.commit()

    frappe.enqueue(
        "marketplace.api.updater.run_bench_update",
        app_name = app_name,
        log_name = log.name,
        queue    = "long",
        timeout  = 600
    )

    return {"success": True, "log_name": log.name}


def run_bench_update(app_name, log_name):
    """Runs bench update --apps {app_name} in background."""
    bench_path = os.path.abspath(
        os.path.join(frappe.get_app_path("frappe"), "..", "..")
    )
    site_name = frappe.local.site

    try:
        result = subprocess.run(
            ["bench", "update", "--apps", app_name],
            capture_output=True,
            text=True,
            cwd=bench_path
        )
        success = result.returncode == 0
        frappe.db.set_value("App Install Log", log_name, {
            "status":       "Success" if success else "Failed",
            "output":       result.stdout,
            "error":        result.stderr if not success else "",
            "completed_at": now_datetime(),
        })
        frappe.db.commit()

    except Exception as e:
        frappe.db.set_value("App Install Log", log_name, {
            "status":       "Failed",
            "error":        str(e),
            "completed_at": now_datetime(),
        })
        frappe.db.commit()