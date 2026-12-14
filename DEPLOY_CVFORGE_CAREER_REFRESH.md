# CVForge career platform + premium template refresh

This release combines the public job-discovery/application-preparation flow with a refreshed CV design studio.

## Included

- Public `/jobs` vacancy browsing and public job detail pages.
- Job-specific optional CV match, CV improvement, cover-letter and interview-preparation entry points.
- A visible route to the employer's original application URL; CVForge purchases are not required to reach it.
- Searchable public and authenticated `/templates/` galleries.
- Consistent, restrained template cards and matching previews in the CV template picker.
- 24 generated PDF template previews, including four new layouts: Amber Executive, Emerald Profile, Midnight Professional and Charcoal Header.
- Refined PDF typography, whitespace, sidebar proportions and muted colour palette.
- Safe palette refresh: `flask seed-templates` updates only known original default colours, preserving administrator-customised colours.
- No database schema migration.

## Important product behaviour

Job browsing and the original employer application link remain free. The preparation services are optional and contextual. The current links reuse existing CVForge tools; this release does not create new standalone paid SKUs or change checkout rules.

For online application portals, recommend a clean single-column layout first. Sidebar designs are available as visual alternatives, with the gallery explaining the trade-off.

## Safe deployment on the existing VPS

Production project path: `/home/cvforge/Cv_Forge`  
Virtual environment: `/home/cvforge/venv`  
Service: `cvforge.service`

Upload `cvforge_update_patch.zip` to the server, then run:

```bash
cd /home/cvforge/Cv_Forge

# Create a timestamped backup of the application tree before replacing files.
BACKUP="$HOME/cvforge-career-refresh-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP"
tar -czf "$BACKUP/app-before.tar.gz" app
cp -a README.md "$BACKUP/README.md.before" 2>/dev/null || true

# Extract to a staging directory first.
mkdir -p /tmp/cvforge-career-refresh
unzip -o /tmp/cvforge_update_patch.zip -d /tmp/cvforge-career-refresh

# Copy the staged application files into the existing project.
cp -a /tmp/cvforge-career-refresh/app/. /home/cvforge/Cv_Forge/app/
cp -a /tmp/cvforge-career-refresh/README.md /home/cvforge/Cv_Forge/README.md

cd /home/cvforge/Cv_Forge
source /home/cvforge/venv/bin/activate

# Add missing templates, refine only known default colours, and link previews.
flask --app run.py seed-templates
flask --app run.py set-thumbnails

# Verify syntax and the focused layout/gallery tests.
python -m compileall -q app
python -m unittest tests.test_layout_templates tests.test_templates -v

# Restart only after checks pass.
sudo systemctl restart cvforge.service
sudo systemctl status cvforge.service --no-pager

# Public route checks.
curl -I https://cvforge.site/jobs
curl -I https://cvforge.site/templates/
```

## Manual acceptance checks

1. Open `/jobs` in a private browser window. Search and open a listing without signing in.
2. Open a job detail page. Confirm preparation tools are optional and the employer application link opens the original source URL.
3. Open `/templates/` on mobile and desktop. Search for a design, switch categories and inspect previews.
4. Sign in and open the CV builder. Confirm all template previews load and a selected template is applied.
5. Create a test CV with short and long content. Download PDF and Word, and check for clipping, missing sections and unreadable text.
6. Confirm M-Pesa/card checkout, existing user accounts, job feeds and existing CV records remain unaffected.

## Rollback

If the application fails after restart:

```bash
cd /home/cvforge/Cv_Forge
# Replace BACKUP with the actual timestamped folder created above.
tar -xzf "$HOME/BACKUP/app-before.tar.gz" -C /home/cvforge/Cv_Forge
sudo systemctl restart cvforge.service
sudo systemctl status cvforge.service --no-pager
```

The release does not modify `.env`, PostgreSQL data, uploads or persistent instance files. It does not run a database migration.
