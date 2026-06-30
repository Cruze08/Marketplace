"""
marketplace/api/installer.py
Triggers bench get-app, install-app, migrate
as a background job and logs output.
"""

import frappe
import subprocess
import os
from frappe.utils import now_datetime


@frappe.whitelist()
def install_app(app_name, github_url):
    """
    Called from Desk when user clicks Install.
    Enqueues a background job and returns the log name immediately.
    """
    # Only System Manager can install apps
    if "System Manager" not in frappe.get_roles():
        frappe.throw("Only System Manager can install apps.")

    # Check not already installed
    installed = frappe.get_installed_apps()
    repo_slug = github_url.rstrip("/").split("/")[-1].lower().replace("-", "_")
    if repo_slug in installed:
        frappe.throw(f"{app_name} is already installed.")

    # Create install log
    log = frappe.new_doc("App Install Log")
    log.app_name   = app_name
    log.github_url = github_url
    log.action     = "Install"
    log.status     = "In Progress"
    log.started_at = now_datetime()
    log.insert(ignore_permissions=True)
    frappe.db.commit()

    # Enqueue background job
    frappe.enqueue(
        "marketplace.api.installer.run_bench_install",
        app_name   = app_name,
        github_url = github_url,
        log_name   = log.name,
        queue      = "long",
        timeout    = 600   # 10 min max
    )

    return {"success": True, "log_name": log.name}


@frappe.whitelist()
def get_install_status(log_name):
    """
    Called by Desk JS to poll install progress.
    Returns status + last 50 lines of output.
    """
    log = frappe.get_doc("App Install Log", log_name)
    output_lines = (log.output or "").split("\n")
    return {
        "status": log.status,
        "output": "\n".join(output_lines[-50:]),  # last 50 lines
        "error":  log.error,
    }


def run_bench_install(app_name, github_url, log_name):
    """
    Runs in background worker.
    Executes bench get-app → install-app → migrate.
    """
    # Get bench root path (2 levels up from frappe app)
    bench_path = os.path.abspath(
        os.path.join(frappe.get_app_path("frappe"), "..", "..")
    )
    site_name  = frappe.local.site
    output     = []
    error      = []

    def run_command(cmd):
        """Run a command and capture output."""
        result = subprocess.run(
            cmd,
            capture_output = True,
            text           = True,
            cwd            = bench_path
        )
        if result.stdout:
            output.append(result.stdout)
        if result.stderr:
            output.append(result.stderr)  # bench logs go to stderr too
        return result.returncode

    try:
        # --- Step 1: bench get-app ---
        output.append(f">>> bench get-app {github_url}\n")
        code1 = run_command(["bench", "get-app", github_url])

        if code1 != 0:
            raise Exception(f"bench get-app failed with exit code {code1}")

        # --- Step 2: bench install-app ---
        output.append(f"\n>>> bench --site {site_name} install-app {app_name}\n")
        code2 = run_command(["bench", "--site", site_name, "install-app", app_name])

        if code2 != 0:
            raise Exception(f"bench install-app failed with exit code {code2}")

        # --- Step 3: bench migrate ---
        output.append(f"\n>>> bench --site {site_name} migrate\n")
        code3 = run_command(["bench", "--site", site_name, "migrate"])

        if code3 != 0:
            raise Exception(f"bench migrate failed with exit code {code3}")

        # Success
        frappe.db.set_value("App Install Log", log_name, {
            "status":       "Success",
            "output":       "\n".join(output),
            "completed_at": now_datetime(),
        })

        # Mark as installed in Marketplace App
        existing = frappe.db.exists("Marketplace App", {"app_name": app_name})
        if existing:
            frappe.db.set_value("Marketplace App", existing, "is_installed", 1)

        frappe.db.commit()

    except Exception as e:
        frappe.db.set_value("App Install Log", log_name, {
            "status":       "Failed",
            "output":       "\n".join(output),
            "error":        str(e),
            "completed_at": now_datetime(),
        })
        frappe.db.commit()
        frappe.log_error(frappe.get_traceback(), f"Marketplace: Install failed for {app_name}")