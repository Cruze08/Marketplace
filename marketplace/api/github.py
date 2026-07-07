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



GITHUB_SEARCH_API = "https://api.github.com/search/repositories"

# Add a personal access token to avoid the 60/hour rate limit (6000/hour with token)
GITHUB_TOKEN = None  # or frappe.conf.get("github_token") if you store it in site_config.json


@frappe.whitelist()
def fetch_github_topic_apps():
    """
    Searches GitHub directly for repos tagged with Frappe-related topics.
    This catches Marketplace apps too, since every Marketplace app
    must be hosted on a public GitHub repo.
    """
    topics = ["frappe-framework", "frappe", "erpnext", "frappe-app"]
    all_repos = {}

    headers = {"Accept": "application/vnd.github.v3+json"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"token {GITHUB_TOKEN}"

    for topic in topics:
        page = 1
        while page <= 5:  # cap at 5 pages (150 repos) per topic to be safe
            try:
                resp = requests.get(
                    GITHUB_SEARCH_API,
                    params={
                        "q": f"topic:{topic}",
                        "sort": "stars",
                        "order": "desc",
                        "per_page": 30,
                        "page": page,
                    },
                    headers=headers,
                    timeout=10,
                )

                if resp.status_code == 403:
                    frappe.logger().warning("Marketplace: GitHub rate limit hit, stopping")
                    break

                if resp.status_code != 200:
                    break

                data  = resp.json()
                items = data.get("items", [])

                if not items:
                    break

                for repo in items:
                    full_name = repo["full_name"]  # e.g. "frappe/hrms"
                    # Dedupe across topics
                    all_repos[full_name] = {
                        "app_name":    repo["name"],
                        "github_url":  repo["html_url"],
                        "description": (repo.get("description") or "")[:500],
                        "stars":       repo.get("stargazers_count", 0),
                        "last_commit": (repo.get("pushed_at") or "")[:10],
                        "is_archived": 1 if repo.get("archived") else 0,
                    }

                page += 1
                if len(items) < 30:
                    break  # last page

            except Exception as e:
                frappe.log_error(str(e), f"Marketplace: GitHub topic search failed for {topic}")
                break

    frappe.logger().info(f"Marketplace: Found {len(all_repos)} unique repos via GitHub topics")
    return list(all_repos.values())


@frappe.whitelist()
def refresh_full_catalog():
    """
    Combined refresh: awesome-frappe README + GitHub topic search.
    This gives you both curated community apps AND official
    Marketplace apps (since Marketplace requires GitHub hosting).
    """
    installed_apps = frappe.get_installed_apps()
    saved   = 0
    skipped = 0

    # Source 1 — awesome-frappe README (already working)
    readme_apps = parse_awesome_frappe_readme()

    # Source 2 — GitHub topic search (NEW — catches Marketplace apps)
    topic_apps = fetch_github_topic_apps()

    # Merge both sources, GitHub topic data takes priority for stars/dates
    # since it's always fresh from the API
    combined = {}

    for app in readme_apps:
        combined[app["app_name"]] = app

    for app in topic_apps:
        # Overwrite or add — topic search has live stats
        combined[app["app_name"]] = app

    frappe.logger().info(f"Marketplace: Combined catalog has {len(combined)} apps")

    for app_name, app_data in combined.items():
        try:
            category = detect_category(app_data.get("description", ""))
            repo_slug = app_data["github_url"].rstrip("/").split("/")[-1].lower().replace("-", "_")
            is_installed = 1 if repo_slug in installed_apps else 0

            data = {
                "app_name":       app_name,
                "description":    app_data.get("description", "")[:500],
                "github_url":     app_data["github_url"],
                "category":       category,
                "stars":          app_data.get("stars", 0),
                "last_commit":    app_data.get("last_commit"),
                "is_installed":   is_installed,
                "is_archived":    app_data.get("is_archived", 0),
                "last_refreshed": frappe.utils.now_datetime(),
            }

            existing = frappe.db.exists("Marketplace App", {"app_name": app_name})

            if existing:
                frappe.db.set_value("Marketplace App", existing, data)
            else:
                doc = frappe.new_doc("Marketplace App")
                doc.update(data)
                doc.insert(ignore_permissions=True)

            saved += 1
            if saved % 50 == 0:
                frappe.db.commit()
                print(f"Saved {saved}/{len(combined)}...")

        except Exception as e:
            skipped += 1
            frappe.log_error(str(e), f"Marketplace: Failed to save {app_name}")
            continue

    frappe.db.commit()
    result = {"success": True, "total": len(combined), "saved": saved, "skipped": skipped}
    print(result)
    return result


def parse_awesome_frappe_readme():
    """Refactored from your existing refresh_app_catalog — just the parsing part."""
    import re
    RAW_URL = "https://raw.githubusercontent.com/gavindsouza/awesome-frappe/main/README.md"
    resp = requests.get(RAW_URL, timeout=10)
    readme = resp.text

    pattern = r'-\s+\[([^\]]+)\]\((https://github\.com/[^\)]+)\)\s*[-–—]\s*([^\n]+)'
    matches = re.findall(pattern, readme)

    apps = []
    for app_name, github_url, description in matches:
        apps.append({
            "app_name":    app_name.strip(),
            "github_url":  github_url.strip(),
            "description": description.strip()[:500],
            "stars":       0,  # will be overwritten if also found via topic search
            "last_commit": None,
            "is_archived": 0,
        })
    return apps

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