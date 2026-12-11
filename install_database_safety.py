#!/usr/bin/env python3
"""Install CVForge database safety CLI without overwriting application files."""
from pathlib import Path
import shutil
import sys

root = Path.cwd()
app_init = root / "app" / "__init__.py"
if not app_init.is_file():
    sys.exit("Run this installer from the CVForge project root (the folder containing app/).")
service_dir = root / "app" / "services"
service_dir.mkdir(parents=True, exist_ok=True)
target = service_dir / "database_safety.py"
source = Path(__file__).parent / "app" / "services" / "database_safety.py"
if target.exists():
    backup = target.with_suffix(".py.pre_db_safety.bak")
    if not backup.exists():
        shutil.copy2(target, backup)
if source.resolve() != target.resolve():
        shutil.copy2(source, target)
text = app_init.read_text()
call = "    from app.services.database_safety import register_database_safety_cli\n    register_database_safety_cli(app)\n"
if "register_database_safety_cli(app)" not in text:
    marker = "    _register_cli(app)\n"
    if marker not in text:
        sys.exit("Could not find the expected _register_cli(app) marker. No app factory changes made; install the service module manually.")
    text = text.replace(marker, marker + call, 1)
    app_init.write_text(text)
print("Database safety commands installed.")
print("Next: run python -m py_compile app/services/database_safety.py app/__init__.py")
print("Then test: flask --app run.py db-backup")
print("Install scheduled backups: bash scripts/install_backup_timer.sh")
