cat > apps/marketplace/README.md << 'EOF'
# Frappe Marketplace Connector

Browse and install 470+ Frappe community apps directly from inside Frappe Desk.

## Features

- 🔍 Search 470+ apps from awesome-frappe + GitHub topic search
- 📦 One-click install commands (copy & run in terminal)
- ⭐ Sorted by GitHub stars
- 🏷️ Category filters (HR, Finance, POS, Healthcare, Education...)
- 🔄 Daily auto-refresh from GitHub
- ✅ Shows which apps are already installed on your site

## Installation

```bash
bench get-app https://github.com/Cruze08/marketplace
bench --site yoursite install-app marketplace
bench --site yoursite migrate
bench restart
```

## First Run

After installation, refresh the app catalog:

```bash
bench --site yoursite console
```

```python
import marketplace.api.github as g
g.refresh_full_catalog()
```

## Usage

Awesome Bar → **App Marketplace**

## Tech Stack

- Python (Frappe Framework)
- GitHub REST API + awesome-frappe
- Vanilla JS (Frappe Page)

## License

MIT
EOF