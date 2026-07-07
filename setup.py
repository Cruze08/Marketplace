from setuptools import setup, find_packages

with open("requirements.txt") as f:
    install_requires = f.read().strip().split("\n")

setup(
    name="marketplace",
    version="1.0.0",
    description="Browse and install 470+ Frappe community apps from Frappe Desk",
    author="Ankit Malviya",
    author_email="ankit.m0720@gmail.com",
    packages=find_packages(),
    zip_safe=False,
    include_package_data=True,
    install_requires=install_requires,
    entry_points={
        "frappe": [
            "marketplace = marketplace"
        ]
    }
)