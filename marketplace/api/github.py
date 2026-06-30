"""
marketplace/api/github.py
Fetches app list from awesome-frappe GitHub repo
and enriches each app with GitHub API data.
"""

import frappe
import requests
from frappe.utils import now_datetime

# Raw README from awesome-frappe — we parse this for app list
AWESOME_FRAPPE_API = "https://api.github.com/repos/gavindsouza/awesome-frappe/contents/README.md"
GITHUB_API_BASE    = "https://api.github.com/repos"

# Category keywords — used to auto-detect category from description
CATEGORY_KEYWORDS = {
    "HR":          ["hr", "hrms", "payroll", "attendance", "leave", "employee"],
    "Finance":     ["banking", "finance", "accounting", "payment", "loan", "invoice"],
    "POS":         ["pos", "point of sale", "retail", "billing"],
    "Healthcare":  ["health", "medical", "hospital", "clinic", "patient"],
    "Education":   ["education", "school", "lms", "learning", "course"],
    "Integration": ["integration", "whatsapp", "telegram", "zapier", "api", "webhook"],
    "Utility":     ["utility", "tool", "backup", "alert", "task", "scheduler"],
}


@frappe.whitelist()
def get_app_list(search=None, category=None, installed_only=0):
    """
    Returns cached app list from Marketplace App DocType.
    Called by the Desk page JS.
    """
    filters = {}

    if category and category != "All":
        filters["category"] = category

    if int(installed_only):
        filters["is_installed"] = 1

    apps = frappe.get_all(
        "Marketplace App",
        filters=filters,
        fields=[
            "name", "app_name", "description", "github_url",
            "category", "stars", "last_commit",
            "is_installed", "is_archived", "last_refreshed"
        ],
        order_by="stars desc",
        limit=200
    )

    # Apply search filter manually (case-insensitive across name + description)
    if search:
        search_lower = search.lower()
        apps = [
            a for a in apps
            if search_lower in (a.app_name or "").lower()
            or search_lower in (a.description or "").lower()
        ]

    return apps


@frappe.whitelist()
def refresh_app_catalog():
    """
    Pulls latest data from awesome-frappe and GitHub API.
    """
    import re

    frappe.logger().info("Marketplace: Starting app catalog refresh")

    RAW_URL = "https://raw.githubusercontent.com/gavindsouza/awesome-frappe/main/README.md"

    try:
        resp = requests.get(RAW_URL, timeout=10)
        resp.raise_for_status()
        readme = resp.text
    except Exception as e:
        frappe.log_error(str(e), "Marketplace: Failed to fetch README")
        return {"error": str(e)}

    # Parse lines like:
    # - [App Name](https://github.com/owner/repo) - Description
    pattern = r'-\s+\[([^\]]+)\]\((https://github\.com/[^\)]+)\)\s*[-–—]\s*([^\n]+)'
    matches  = re.findall(pattern, readme)

    frappe.logger().info(f"Marketplace: Found {len(matches)} apps")

    # Get currently installed apps on this site
    installed_apps = frappe.get_installed_apps()

    updated  = 0
    skipped  = 0
    failed   = 0

    for app_name, github_url, description in matches:
        try:
            app_name    = app_name.strip()
            github_url  = github_url.strip()
            description = description.strip()[:500]

            # Detect category
            category = detect_category(description)

            # Get GitHub stats
            stars, last_commit, is_archived = get_github_stats(github_url)

            # Check if installed
            repo_slug    = github_url.rstrip("/").split("/")[-1].lower().replace("-", "_")
            is_installed = 1 if repo_slug in installed_apps else 0

            data = {
                "app_name":       app_name,
                "description":    description,
                "github_url":     github_url,
                "category":       category,
                "stars":          stars,
                "last_commit":    last_commit,
                "is_installed":   is_installed,
                "is_archived":    is_archived,
                "last_refreshed": now_datetime(),
            }

            existing = frappe.db.exists("Marketplace App", {"app_name": app_name})

            if existing:
                frappe.db.set_value("Marketplace App", existing, data)
            else:
                doc = frappe.new_doc("Marketplace App")
                doc.update(data)
                doc.insert(ignore_permissions=True)

            updated += 1

            # Print progress every 20 apps
            if updated % 20 == 0:
                frappe.db.commit()
                print(f"Progress: {updated}/{len(matches)} saved...")

        except Exception as e:
            failed += 1
            frappe.log_error(str(e), f"Marketplace: Failed to save {app_name}")
            continue

    frappe.db.commit()

    result = {
        "success":  True,
        "total":    len(matches),
        "updated":  updated,
        "skipped":  skipped,
        "failed":   failed,
    }
    print(result)
    return result


def get_github_stats(github_url):
    """
    Calls GitHub API for a repo and returns:
    (stars, last_commit_date, is_archived)
    """
    try:
        # Extract owner/repo from URL
        parts = github_url.rstrip("/").split("/")
        if len(parts) < 2:
            return 0, None, 0

        owner, repo = parts[-2], parts[-1]

        resp = requests.get(
            f"{GITHUB_API_BASE}/{owner}/{repo}",
            headers={"Accept": "application/vnd.github.v3+json"},
            timeout=5
        )

        if resp.status_code == 200:
            data        = resp.json()
            stars       = data.get("stargazers_count", 0)
            pushed_at   = data.get("pushed_at", "")
            is_archived = 1 if data.get("archived") else 0

            # Convert "2025-06-01T12:00:00Z" → "2025-06-01"
            last_commit = pushed_at[:10] if pushed_at else None
            return stars, last_commit, is_archived

        elif resp.status_code == 404:
            return 0, None, 1  # treat missing repos as archived

    except Exception as e:
        frappe.log_error(str(e), f"Marketplace: GitHub API error for {github_url}")

    return 0, None, 0


def detect_category(description):
    """Auto-detect category from description keywords."""
    desc_lower = description.lower()
    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(kw in desc_lower for kw in keywords):
            return category
    return "Utility"  # default