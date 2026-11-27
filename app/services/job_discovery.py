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


def check_feed(url):
    """Safe connectivity/feed-format check; never follows redirects."""
    try:
        normalized = normalize_feed_url(url)
        host = urlparse(normalized).hostname
        if not _allowed_feed_url(normalized, {host}):
            return {"ok": False, "message": "Host did not pass public HTTPS/DNS safety checks", "entries": 0}
        entries = _fetch_feed(normalized)
        return {"ok": True, "message": f"Valid RSS/Atom feed ({len(entries)} entries)", "entries": len(entries)}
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
        author = _tag_text(entry, ["name", "creator", "author"])
        published = _parse_date(_tag_text(entry, ["published", "pubDate", "updated", "date"]))
        expires_at = _parse_expiry(_tag_text(entry, ["expirationDate", "expires", "deadline", "closingDate", "closing_date"]))
        profession = classify_profession(title, description, str(feed.get("profession") or ""))
        values = dict(
            title=title[:255], company_name=author[:180] or "See original listing", description=description,
            url=link[:1000], source_name=source_name, source_url=feed_url[:1000],
            country=str(feed.get("country") or "International")[:80],
            location=str(feed.get("location") or "")[:180] or None,
            employment_type=str(feed.get("employment_type") or "")[:60] or None,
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
            "location": source.location, "employment_type": source.employment_type}
    try:
        if not _allowed_feed_url(source.url, _allowed_domains()):
            raise ValueError("Feed URL failed HTTPS/public-host safety checks")
        entries = _fetch_feed(source.url)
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


def sync_job_feeds():
    """Sync active admin-managed sources; legacy environment feeds remain supported."""
    sources = JobFeedSource.query.filter_by(is_active=True).order_by(JobFeedSource.id).all()
    result = {"feeds": len(sources), "fetched": 0, "created": 0, "updated": 0, "deactivated": 0, "skipped": 0, "errors": 0}
    if sources:
        for source in sources:
            one = sync_one_source(source)
            for key in ("fetched", "created", "updated", "deactivated", "skipped", "errors"):
                result[key] += one.get(key, 0)
        return result
    # Backwards compatibility: existing installations may still rely on .env
    # until the administrator imports those sources into the database.
    env_feeds, allowed = _load_env_feed_config()
    result["feeds"] = len(env_feeds)
    for feed in env_feeds:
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
