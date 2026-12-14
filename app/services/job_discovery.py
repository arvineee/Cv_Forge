"""RSS/Atom job-feed ingestion with explicit source allow-listing.

Only operator-configured HTTPS feeds on JOB_FEED_ALLOWED_DOMAINS are fetched.
The importer does not scrape job-board HTML or follow redirects.
"""
import hashlib
import html
import ipaddress
import json
import logging
import socket
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode
import xml.etree.ElementTree as ET

import requests
from flask import current_app

from app.models import db, JobOpportunity, JobFeedSource
from app.services.job_taxonomy import classify_profession, classify_level, classify_work_mode

log = logging.getLogger(__name__)


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        value = data.strip()
        if value:
            self.parts.append(value)


def _plain_text(value, limit=12000):
    parser = _TextExtractor()
    try:
        parser.feed(value or "")
        text = " ".join(parser.parts)
    except Exception:
        text = html.unescape(value or "")
    return " ".join(text.split())[:limit]


def _tag_text(element, names):
    for name in names:
        found = element.find(name)
        if found is not None and found.text:
            return found.text.strip()
        # Namespace-agnostic fallback (RSS/Atom/DC fields).
        for child in element.iter():
            local = child.tag.rsplit("}", 1)[-1].lower()
            full = child.tag.lower()
            if (local == name.lower() or full.endswith("}" + name.lower()) or full.endswith(":" + name.lower())) and child.text:
                return child.text.strip()
    return ""


def _entry_link(entry):
    for child in entry:
        if child.tag.rsplit("}", 1)[-1].lower() == "link":
            href = child.attrib.get("href")
            if href:
                return href.strip()
            if child.text:
                return child.text.strip()
    return ""


def _canonical_link(value):
    """Normalize tracking noise so the same vacancy from multiple feeds dedupes."""
    parsed = urlparse((value or "").strip())
    tracking = {"fbclid", "gclid", "mc_cid", "mc_eid"}
    query = [(key, val) for key, val in parse_qsl(parsed.query, keep_blank_values=True)
             if not key.lower().startswith("utm_") and key.lower() not in tracking]
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path.rstrip("/"),
                       parsed.params, urlencode(query, doseq=True), ""))


def _parse_date(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).replace(tzinfo=None)


def _parse_expiry(value):
    parsed = _parse_date(value)
    # Date-only deadlines normally remain valid through that calendar day.
    if parsed is not None and isinstance(value, str) and len(value.strip()) == 10:
        parsed = parsed.replace(hour=23, minute=59, second=59, microsecond=0)
    return parsed


def _allowed_feed_url(url, allowed_domains):
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme != "https" or not host or parsed.username or parsed.password:
        return False
    if not any(host == domain or host.endswith("." + domain) for domain in allowed_domains):
        return False
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)}
        if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
            return False
    except (OSError, ValueError):
        return False
    return True


def normalize_feed_url(value):
    """Normalize and validate an administrator-entered feed URL."""
    value = (value or "").strip()
    if value and "://" not in value:
        value = "https://" + value
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme != "https" or not host or parsed.username or parsed.password:
        raise ValueError("Enter a valid HTTPS RSS/Atom feed URL.")
    if host in {"localhost", "localhost.localdomain"} or host.endswith((".local", ".internal", ".localhost")):
        raise ValueError("Private or local feed hosts are not allowed.")
    try:
        if not ipaddress.ip_address(host).is_global:
            raise ValueError("Private or non-public feed hosts are not allowed.")
    except ValueError as exc:
        if "not allowed" in str(exc) or "not public" in str(exc):
            raise
    path = parsed.path or "/"
    return urlunparse(("https", parsed.netloc.lower(), path, "", parsed.query, ""))


def _load_env_feed_config():
    raw = current_app.config.get("JOB_FEEDS_JSON", "")
    try:
        feeds = json.loads(raw) if raw else []
    except (TypeError, ValueError):
        log.error("JOB_FEEDS_JSON is invalid JSON")
        feeds = []
    if not isinstance(feeds, list):
        feeds = []
    allowed = {part.strip().lower().lstrip(".") for part in (current_app.config.get("JOB_FEED_ALLOWED_DOMAINS", "") or "").split(",") if part.strip()}
    return [item for item in feeds if isinstance(item, dict)], allowed



def _load_feed_config():
    """Compatibility loader combining environment feeds and active DB sources.

    Older callers expect this name; environment parsing remains isolated so
    DB-backed source records continue to be authoritative in normal syncs.
    """
    feeds, allowed = _load_env_feed_config()
    merged = list(feeds)
    for source in JobFeedSource.query.filter_by(is_active=True).all():
        host = (urlparse(source.url).hostname or "").lower()
        if host:
            allowed.add(host)
        merged.append({
            "name": source.name,
            "url": source.url,
            "country": source.country,
            "location": source.location,
            "employment_type": source.employment_type,
        })
    return merged, allowed


def _allowed_domains():
    _, configured = _load_env_feed_config()
    for source in JobFeedSource.query.filter_by(is_active=True).all():
        host = (urlparse(source.url).hostname or "").lower()
        if host:
            configured.add(host)
    return configured


def _fetch_feed(url):
    response = requests.get(url, timeout=(5, 15), headers={"User-Agent": "CVForgeJobDiscovery/1.0 (+https://cvforge.site)"}, allow_redirects=False, stream=True)
    if response.status_code != 200:
        raise ValueError(f"Feed returned HTTP {response.status_code}")
    chunks, total = [], 0
    for chunk in response.iter_content(16384):
        total += len(chunk)
        if total > 2_000_000:
            raise ValueError("Feed exceeds 2 MB limit")
        chunks.append(chunk)
    root = ET.fromstring(b"".join(chunks))
    entries = [node for node in root.iter() if node.tag.rsplit("}", 1)[-1].lower() in ("item", "entry")]
    if not entries:
        raise ValueError("The URL did not return an RSS or Atom feed with entries")
    return entries




def _json_value(node, *keys):
    for key in keys:
        value = node.get(key) if isinstance(node, dict) else None
        if value not in (None, ""):
            if isinstance(value, dict):
                if value.get("name") or value.get("url"):
                    return value.get("name") or value.get("url") or ""
                address = value.get("address") if isinstance(value.get("address"), dict) else value
                parts = [address.get(k) for k in ("streetAddress", "addressLocality", "addressRegion", "postalCode", "addressCountry") if address.get(k)]
                return ", ".join(str(part) for part in parts)
            if isinstance(value, list):
                return ", ".join(str(x.get("name", x)) if isinstance(x, dict) else str(x) for x in value)
            return str(value)
    return ""


def _dict_to_entry(item):
    """Convert common JSON job schemas into the XML-like shape used by the importer."""
    entry = ET.Element("item")
    mapping = {
        "title": ("title", "name", "job_title"),
        "link": ("url", "link", "apply_url", "application_url"),
        "description": ("description", "summary", "content", "job_description"),
        "author": ("company", "company_name", "employer", "hiringOrganization"),
        "pubDate": ("published_at", "datePosted", "published", "created_at", "date"),
        "expirationDate": ("validThrough", "expires_at", "deadline", "application_deadline"),
        "employmentType": ("employmentType", "employment_type", "job_type"),
        "location": ("location", "jobLocation", "city"),
    }
    for tag, keys in mapping.items():
        value = _json_value(item, *keys)
        if value:
            child = ET.SubElement(entry, tag)
            child.text = value
    return entry


def _json_job_items(data):
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if not isinstance(data, dict):
        return []
    for key in ("jobs", "data", "results", "items", "vacancies", "records"):
        if isinstance(data.get(key), list):
            return [x for x in data[key] if isinstance(x, dict)]
    if data.get("title") or data.get("job_title") or data.get("name"):
        return [data]
    return []


class _JobPostingHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_jsonld = False
        self.parts = []
        self.documents = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "script" and dict(attrs).get("type", "").lower() == "application/ld+json":
            self.in_jsonld = True
            self.parts = []

    def handle_endtag(self, tag):
        if tag.lower() == "script" and self.in_jsonld:
            self.documents.append("".join(self.parts))
            self.in_jsonld = False

    def handle_data(self, data):
        if self.in_jsonld:
            self.parts.append(data)


def _walk_job_postings(value):
    if isinstance(value, list):
        for item in value:
            yield from _walk_job_postings(item)
    elif isinstance(value, dict):
        kind = value.get("@type", [])
        kinds = [kind] if isinstance(kind, str) else kind
        if "JobPosting" in kinds:
            yield value
        for key in ("@graph", "mainEntity", "itemListElement"):
            if key in value:
                yield from _walk_job_postings(value[key])


def _fetch_source_entries(url, source_type="rss"):
    """Fetch a source using its configured format; all requests retain SSRF protections."""
    response = requests.get(url, timeout=(5, 15),
        headers={"User-Agent": "CVForgeJobDiscovery/2.0 (+https://cvforge.site)", "Accept": "application/rss+xml, application/atom+xml, application/json, text/html;q=0.9, */*;q=0.8"},
        allow_redirects=False, stream=True)
    if response.status_code != 200:
        raise ValueError(f"Source returned HTTP {response.status_code}")
    chunks, total = [], 0
    for chunk in response.iter_content(16384):
        total += len(chunk)
        if total > 2_000_000:
            raise ValueError("Source exceeds 2 MB limit")
        chunks.append(chunk)
    raw = b"".join(chunks)
    if source_type == "json":
        try:
            data = json.loads(raw.decode(getattr(response, "encoding", None) or "utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise ValueError("The URL did not return valid JSON") from exc
        entries = [_dict_to_entry(x) for x in _json_job_items(data)]
    elif source_type == "html":
        parser = _JobPostingHTMLParser()
        parser.feed(raw.decode(getattr(response, "encoding", None) or "utf-8", errors="replace"))
        entries = []
        for document in parser.documents:
            try:
                data = json.loads(document)
            except ValueError:
                continue
            entries.extend(_dict_to_entry(x) for x in _walk_job_postings(data))
    else:
        try:
            root = ET.fromstring(raw)
        except ET.ParseError as exc:
            raise ValueError("The URL did not return valid RSS/Atom XML") from exc
        entries = [node for node in root.iter() if node.tag.rsplit("}", 1)[-1].lower() in ("item", "entry")]
    if not entries:
        expected = "JobPosting structured data" if source_type == "html" else "job records" if source_type == "json" else "RSS/Atom entries"
        raise ValueError(f"No {expected} were found at this URL")
    return entries[:200]


def check_feed(url, source_type="rss"):
    """Safe connectivity/feed-format check; never follows redirects."""
    try:
        normalized = normalize_feed_url(url)
        host = urlparse(normalized).hostname
        if not _allowed_feed_url(normalized, {host}):
            return {"ok": False, "message": "Host did not pass public HTTPS/DNS safety checks", "entries": 0}
        entries = _fetch_source_entries(normalized, source_type)
        return {"ok": True, "message": f"Valid {source_type.upper()} source ({len(entries)} jobs)", "entries": len(entries)}
    except Exception as exc:
        return {"ok": False, "message": str(exc)[:280], "entries": 0}


def _upsert_entries(feed, entries, result):
    feed_url = str(feed.get("url") or "").strip()
    source_name = str(feed.get("name") or "Verified source").strip()[:120]
    sync_started_at = datetime.utcnow()
    for entry in entries[:200]:
        title = _tag_text(entry, ["title"])
        link = _entry_link(entry)
        description = _plain_text(_tag_text(entry, ["description", "summary", "content:encoded", "content"]))
        if not title or not link or not description:
            result["skipped"] += 1
            continue
        link_parsed = urlparse(link)
        if link_parsed.scheme not in ("https", "http") or not link_parsed.netloc:
            result["skipped"] += 1
            continue
        canonical_link = _canonical_link(link)
        digest = hashlib.sha256((canonical_link or link).encode("utf-8")).hexdigest()
        item = JobOpportunity.query.filter_by(external_key=digest).first()
        author = _tag_text(entry, ["name", "creator", "author", "hiringOrganization", "company", "company_name"])
        published = _parse_date(_tag_text(entry, ["published", "pubDate", "updated", "date", "datePosted"]))
        expires_at = _parse_expiry(_tag_text(entry, ["expirationDate", "expires", "deadline", "closingDate", "closing_date", "validThrough"]))
        profession = classify_profession(title, description, str(feed.get("profession") or ""))
        values = dict(
            title=title[:255], company_name=author[:180] or "See original listing", description=description,
            url=link[:1000], source_name=source_name, source_url=feed_url[:1000],
            country=str(feed.get("country") or "International")[:80],
            location=str(feed.get("location") or _tag_text(entry, ["location", "jobLocation"]) or "")[:180] or None,
            employment_type=(str(feed.get("employment_type") or _tag_text(entry, ["employmentType", "employment_type"]) or "")[:60] or None),
            profession=profession, employment_level=classify_level(title, description),
            work_mode=classify_work_mode(title, description), expires_at=expires_at,
            published_at=published, is_active=(expires_at is None or expires_at.date() >= datetime.utcnow().date()),
            last_seen_at=datetime.utcnow(),
        )
        if item:
            previous_source = item.source_name or ""
            for key, value in values.items():
                setattr(item, key, value)
            if previous_source and source_name not in previous_source.split(" / "):
                item.source_name = (previous_source + " / " + source_name)[:120]
            result["updated"] += 1
        else:
            db.session.add(JobOpportunity(external_key=digest, **values))
            result["created"] += 1
    if feed.get("complete_snapshot") is True and len(entries) <= 200:
        stale_count = JobOpportunity.query.filter_by(source_url=feed_url, is_active=True).filter(
            JobOpportunity.last_seen_at < sync_started_at
        ).update({JobOpportunity.is_active: False}, synchronize_session=False)
        result["deactivated"] += stale_count
    result["deactivated"] += JobOpportunity.query.filter_by(source_url=feed_url, is_active=True).filter(
        JobOpportunity.expires_at.isnot(None), JobOpportunity.expires_at < datetime.utcnow()
    ).update({JobOpportunity.is_active: False}, synchronize_session=False)


def sync_one_source(source):
    """Synchronize one database-managed source and update its health record."""
    result = {"feeds": 1, "fetched": 0, "created": 0, "updated": 0, "deactivated": 0, "skipped": 0, "errors": 0}
    if not source or not source.is_active:
        result["skipped"] = 1
        return result
    feed = {"url": source.url, "name": source.name, "country": source.country,
            "location": source.location, "employment_type": source.employment_type,
            "profession": getattr(source, "profession", None)}
    try:
        if not _allowed_feed_url(source.url, _allowed_domains()):
            raise ValueError("Feed URL failed HTTPS/public-host safety checks")
        entries = _fetch_source_entries(source.url, getattr(source, "source_type", "rss") or "rss")
        result["fetched"] = len(entries)
        _upsert_entries(feed, entries, result)
        source.last_synced_at = datetime.utcnow()
        source.last_status = "ok"
        source.last_message = f"Imported feed successfully ({len(entries)} entries)"
        source.last_entry_count = len(entries)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        source = db.session.get(JobFeedSource, source.id)
        if source:
            source.last_synced_at = datetime.utcnow()
            source.last_status = "blocked" if "safety" in str(exc).lower() else "error"
            source.last_message = str(exc)[:300]
            db.session.commit()
        log.warning("Job feed sync failed for %s: %s", feed["name"], exc)
        result["errors"] = 1
    return result


def import_env_sources():
    """One-time, idempotent import of legacy JOB_FEEDS_JSON sources."""
    feeds, _ = _load_env_feed_config()
    added = 0
    for feed in feeds:
        try:
            url = normalize_feed_url(feed.get("url"))
        except ValueError:
            continue
        if JobFeedSource.query.filter_by(url=url).first():
            continue
        host = urlparse(url).hostname or "Job source"
        db.session.add(JobFeedSource(name=str(feed.get("name") or host)[:120], url=url,
            country=str(feed.get("country") or "International")[:80],
            location=str(feed.get("location") or "")[:180] or None,
            employment_type=str(feed.get("employment_type") or "")[:60] or None,
            is_active=True))
        added += 1
    db.session.commit()
    return added


def sync_job_feeds(force=False, limit=None):
    """Sync due active sources, optionally limiting each run to a batch."""
    sources = JobFeedSource.query.filter_by(is_active=True).all()
    now = datetime.utcnow()
    due_sources = []

    for source in sources:
        interval = max(
            5,
            min(1440, int(getattr(source, "sync_interval_minutes", 60) or 60))
        )
        due_at = (
            source.last_synced_at
            + __import__("datetime").timedelta(minutes=interval)
            if source.last_synced_at else None
        )
        if force or due_at is None or due_at <= now:
            due_sources.append(source)

    # Prioritise never-synced and oldest-synced sources.
    due_sources.sort(
        key=lambda source: (
            source.last_synced_at is not None,
            source.last_synced_at or datetime.min,
            source.id,
        )
    )

    if limit is not None:
        limit = max(1, int(limit))
        selected_sources = due_sources[:limit]
    else:
        selected_sources = due_sources

    result = {
        "feeds": len(selected_sources),
        "fetched": 0,
        "created": 0,
        "updated": 0,
        "deactivated": 0,
        "skipped": len(sources) - len(due_sources),
        "deferred": len(due_sources) - len(selected_sources),
        "errors": 0,
    }

    if JobFeedSource.query.count():
        for source in selected_sources:
            one = sync_one_source(source)
            for key in (
                "fetched", "created", "updated",
                "deactivated", "skipped", "errors"
            ):
                result[key] += one.get(key, 0)
        return result

    # Backwards compatibility for installations using .env feed configuration.
    env_feeds, allowed = _load_env_feed_config()
    selected_feeds = env_feeds[:limit] if limit is not None else env_feeds
    result["feeds"] = len(selected_feeds)
    result["deferred"] = len(env_feeds) - len(selected_feeds)

    for feed in selected_feeds:
        url = str(feed.get("url") or "").strip()
        if not _allowed_feed_url(url, allowed):
            result["skipped"] += 1
            continue
        try:
            entries = _fetch_feed(url)
            result["fetched"] += len(entries)
            _upsert_entries(feed, entries, result)
            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            log.warning("Legacy job feed sync failed: %s", exc)
            result["errors"] += 1

    return result
