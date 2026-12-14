"""
CVForge AI - Layout templates added after launch.

Seeded by `flask seed-templates`, which adds any slug not already in the
templates table, so it is safe to run on an existing database.
Each slug must have an entry in SLUG_TO_THEME in pdf_service.py.
"""

LAYOUT_TEMPLATES = [
    dict(slug="centred-classic", name="Centred Classic", category="professional",
         description="Centred name with thin rules between sections. Calm and easy to scan.",
         is_premium=False, sort_order=13, accent_color="#29465E", font_style="classic"),
    dict(slug="banded-sections", name="Banded Sections", category="professional",
         description="Filled section headings so each part of your CV is easy to find at a glance.",
         is_premium=False, sort_order=14, accent_color="#29465E", font_style="modern"),
    dict(slug="sidebar-navy", name="Sidebar Navy", category="professional",
         description="Navy side column for contact, education and skills. Two-column design; for online applications, a single-column template is the safer choice.",
         is_premium=False, sort_order=15, accent_color="#29465E", font_style="modern"),
    dict(slug="sidebar-slate", name="Sidebar Slate", category="professional",
         description="Slate side column in the same two-column design. For online applications, a single-column template is the safer choice.",
         is_premium=False, sort_order=16, accent_color="#526174", font_style="modern"),
    dict(slug="header-band-burgundy", name="Header Band Burgundy", category="professional",
         description="Burgundy band across the top with your name and photo, then a single column of experience.",
         is_premium=False, sort_order=17, accent_color="#81545C", font_style="modern"),
    dict(slug="header-band-forest", name="Header Band Forest", category="professional",
         description="Forest green band across the top with your name and photo, then a single column of experience.",
         is_premium=False, sort_order=18, accent_color="#315F50", font_style="modern"),
    dict(slug="timeline-teal", name="Timeline Teal", category="professional",
         description="Experience and education on a vertical timeline, with a teal accent and a single column.",
         is_premium=False, sort_order=19, accent_color="#477665", font_style="modern"),
    dict(slug="timeline-indigo", name="Timeline Indigo", category="professional",
         description="The same timeline layout in indigo, for a slightly bolder look.",
         is_premium=False, sort_order=20, accent_color="#58627D", font_style="modern"),
]


# Sample-inspired CV layouts requested for the expanded CVForge gallery.
LAYOUT_TEMPLATES.extend([
    dict(slug="sidebar-amber", thumbnail_url="/static/templates/sidebar-amber.png", name="Amber Executive", category="professional",
         description="A warm ivory sidebar with restrained amber accents, balanced spacing and clear contact and skills sections. Best for people-focused and creative roles.",
         is_premium=False, sort_order=21, accent_color="#A8793F", font_style="modern"),
    dict(slug="sidebar-emerald", thumbnail_url="/static/templates/sidebar-emerald.png", name="Emerald Profile", category="professional",
         description="A soft sage-and-ivory two-column layout with a calm corporate finish and clearly separated profile and skills.",
         is_premium=False, sort_order=22, accent_color="#477665", font_style="modern"),
    dict(slug="sidebar-midnight", thumbnail_url="/static/templates/sidebar-midnight.png", name="Midnight Professional", category="professional",
         description="A refined blue-grey sidebar paired with a bright, uncluttered experience column.",
         is_premium=False, sort_order=23, accent_color="#35536A", font_style="modern"),
    dict(slug="header-band-charcoal", thumbnail_url="/static/templates/header-band-charcoal.png", name="Charcoal Header", category="professional",
         description="A restrained charcoal header and single-column structure designed for easy scanning and reliable PDF output.",
         is_premium=False, sort_order=24, accent_color="#34404D", font_style="classic"),
])

# One-time-safe palette refresh for original seeded templates. The seeder only
# applies these values when the database still contains the original default,
# so colours deliberately customised by an administrator are preserved.
DEFAULT_PALETTE_REFRESH = {
    "classic-navy": ("#1e3a5f", "#31536F"),
    "modern-blue": ("#2563eb", "#315A78"),
    "minimal-gray": ("#374151", "#475569"),
    "creative-teal": ("#0d9488", "#397C78"),
    "executive-black": ("#111827", "#273444"),
    "emerald-fresh": ("#059669", "#39745F"),
    "purple-bold": ("#7c3aed", "#625B78"),
    "warm-terracotta": ("#b45309", "#9A684C"),
    "clean-white": ("#1f2937", "#475569"),
    "rose-modern": ("#e11d48", "#95616B"),
    "tech-dark": ("#06b6d4", "#4A7385"),
    "two-column-pro": ("#4f46e5", "#31536F"),
    "centred-classic": ("#1e3a5f", "#29465E"),
    "banded-sections": ("#1e3a5f", "#315A78"),
    "sidebar-navy": ("#1e3a5f", "#31536F"),
    "sidebar-slate": ("#334155", "#526174"),
    "header-band-burgundy": ("#7f1d1d", "#81545C"),
    "header-band-forest": ("#14532d", "#315F50"),
    "timeline-teal": ("#0f766e", "#477665"),
    "timeline-indigo": ("#4338ca", "#58627D"),
    "sidebar-amber": ("#f59e0b", "#A8793F"),
    "sidebar-emerald": ("#0f766e", "#477665"),
    "sidebar-midnight": ("#123047", "#35536A"),
    "header-band-charcoal": ("#1f2937", "#34404D"),
}
