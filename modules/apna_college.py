"""
Standalone module for Apna College via PW Nexus (https://pwnexus.eu.cc/apna-college -> https://coursaa-seven.vercel.app/).

Completely independent of PW / Classplus / PWW modules.
Supports:
1. Detecting https://pwnexus.eu.cc/apna-college and https://coursaa-seven.vercel.app/* URLs (home, category, bundle, course).
2. Browsing Categories, Bundles (/batches/<slug>), Courses (/courses/<slug>), and Topics/Sections.
3. Searching courses & bundles across all active categories concurrently.
4. Resolving clean Lesson lists (Wistia HLS .m3u8 & YouTube) and exporting hierarchical Batch .txt files.
"""

import concurrent.futures
import html as _html
import json
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import requests

logger = logging.getLogger("apna_college")

APNA_BASE = "https://coursaa-seven.vercel.app"
APNA_PORTAL_HOSTS = (
    "coursaa-seven.vercel.app",
)
PWNEXUS_HOSTS = (
    "pwnexus.eu.cc",
    "pwnexus.vercel.app",
)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

SUBJECT_NOTE_PDFS: List[Tuple[str, str]] = [
    (
        "Operating Systems Notes PDF",
        "https://raw.githubusercontent.com/arsharaj/tutorial-apna-college-subject-notes/main/operating_systems.pdf",
    ),
    (
        "Databases & SQL (DBMS) Notes PDF",
        "https://raw.githubusercontent.com/arsharaj/tutorial-apna-college-subject-notes/main/databases_and_sql.pdf",
    ),
    (
        "Computer Networks Notes PDF",
        "https://raw.githubusercontent.com/arsharaj/tutorial-apna-college-subject-notes/main/computer_networks.pdf",
    ),
    (
        "Object Oriented Programming (OOPs) Notes PDF",
        "https://raw.githubusercontent.com/arsharaj/tutorial-apna-college-subject-notes/main/object_oriented_programming.pdf",
    ),
    (
        "Interview Puzzles & Solutions PDF",
        "https://raw.githubusercontent.com/arsharaj/tutorial-apna-college-subject-notes/main/interview_puzzles_and_solutions.pdf",
    ),
]

_FALLBACK_CATEGORIES: List[Dict[str, str]] = [
    {"slug": "alpha", "name": "Alpha", "subtitle": "DSA only", "path": "/category/alpha"},
    {"slug": "delta", "name": "Delta", "subtitle": "Web Development only", "path": "/category/delta"},
    {"slug": "alpha-plus", "name": "Alpha Plus", "subtitle": "DSA + Aptitude", "path": "/category/alpha-plus"},
    {"slug": "sigma", "name": "Sigma", "subtitle": "DSA + Web Development + Aptitude", "path": "/category/sigma"},
    {"slug": "prime", "name": "Prime", "subtitle": "AI/ML only", "path": "/category/prime"},
    {"slug": "sigma-prime", "name": "Sigma Prime", "subtitle": "DSA + Web Development + Aptitude + AI/ML", "path": "/category/sigma-prime"},
    {"slug": "aptitude", "name": "Aptitude", "subtitle": "Aptitude preparation only", "path": "/category/aptitude"},
    {"slug": "others", "name": "Others", "subtitle": "All other batches", "path": "/category/others"},
]

_CACHE_TTL_SEC = 600
_CACHE: Dict[str, Tuple[float, Any]] = {}


def _cache_get(key: str) -> Any:
    entry = _CACHE.get(key)
    if not entry:
        return None
    ts, val = entry
    if time.monotonic() - ts > _CACHE_TTL_SEC:
        _CACHE.pop(key, None)
        return None
    return val


def _cache_set(key: str, val: Any) -> Any:
    if len(_CACHE) >= 120:
        oldest = next(iter(_CACHE))
        _CACHE.pop(oldest, None)
    _CACHE[key] = (time.monotonic(), val)
    return val


def _http_get(path_or_url: str, timeout: int = 20) -> Tuple[int, str, str]:
    url = path_or_url if path_or_url.startswith("http") else f"{APNA_BASE}{path_or_url}"
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=timeout)
        return resp.status_code, resp.text, ""
    except Exception as exc:
        logger.warning(f"HTTP GET failed for {url}: {exc}")
        return 0, "", str(exc)


# =========================================================================
# URL Detection & Routing Helpers
# =========================================================================

def is_apna_url(url: str) -> bool:
    """Returns True if URL points to PW Nexus Apna College portal or its underlying course host."""
    if not url or not isinstance(url, str):
        return False
    low = url.strip().lower()
    if any(host in low for host in APNA_PORTAL_HOSTS):
        return True
    if any(host in low for host in PWNEXUS_HOSTS):
        parsed = urlparse(low if low.startswith("http") else f"https://{low}")
        return parsed.path.rstrip("/") in ("/apna-college", "/ac")
    return False


def parse_apna_url(url: str) -> Dict[str, str]:
    """Parses an Apna College / PW Nexus URL into {'kind', 'slug'}."""
    raw = (url or "").strip()
    parsed = urlparse(raw if raw.startswith("http") else f"https://{raw}")
    host = (parsed.netloc or "").lower()
    path = (parsed.path or "").strip("/")

    if any(h in host for h in APNA_PORTAL_HOSTS) and path:
        parts = [p for p in path.split("/") if p]
        if len(parts) >= 2 and parts[0] == "category":
            return {"kind": "category", "slug": parts[1]}
        if len(parts) >= 2 and parts[0] == "batches":
            return {"kind": "bundle", "slug": parts[1]}
        if len(parts) >= 2 and parts[0] == "courses":
            return {"kind": "course", "slug": parts[1]}

    return {"kind": "home", "slug": ""}


# =========================================================================
# HTML / Next.js RSC Parsers
# =========================================================================

def _strip_tags(fragment: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", fragment or "")
    return re.sub(r"\s+", " ", _html.unescape(clean)).strip()


def _parse_cards_from_html(page_html: str, allowed_prefixes: Tuple[str, ...]) -> List[Dict[str, str]]:
    """Extracts unique bundle/course cards preserving page order."""
    seen = set()
    items: List[Dict[str, str]] = []
    prefix_pat = "|".join(re.escape(p) for p in allowed_prefixes)
    card_re = re.compile(
        rf'<a[^>]+href="(/(?:{prefix_pat})/([^"/?#]+))"[^>]*>(.*?)</a>',
        flags=re.S | re.I,
    )
    for m in card_re.finditer(page_html or ""):
        href, slug, inner = m.group(1), m.group(2), m.group(3)
        if href in seen:
            continue
        seen.add(href)

        kind = "bundle" if href.startswith("/batches/") else "course"
        title = ""
        h_match = re.search(r"<h[1-4][^>]*>(.*?)</h[1-4]>", inner, flags=re.S | re.I)
        if h_match:
            title = _strip_tags(h_match.group(1))
        if not title:
            alt_match = re.search(r'<img[^>]+alt="([^"]+)"', inner, flags=re.I)
            if alt_match:
                title = _html.unescape(alt_match.group(1)).strip()
        if not title:
            raw_txt = _strip_tags(inner)
            raw_txt = re.sub(r"^(?:Course|Bundle)\s+", "", raw_txt, flags=re.I)
            raw_txt = re.sub(r"\s*Start Learning\s*→?\s*$", "", raw_txt, flags=re.I)
            title = raw_txt.strip() or slug.replace("-", " ").title()

        thumb = ""
        img_match = re.search(r'<img[^>]+src="([^"]+)"', inner, flags=re.I)
        if img_match:
            thumb = _html.unescape(img_match.group(1)).strip()

        items.append({
            "kind": kind,
            "slug": slug,
            "path": href,
            "title": title,
            "thumb": thumb,
        })
    return items


def _extract_course_content_json(page_html: str) -> Optional[Dict[str, Any]]:
    """Extracts the course `content` dict embedded in Next.js App Router RSC payload."""
    decoder = json.JSONDecoder()

    # Pattern 1: Escaped strings pushed into self.__next_f.push([1,"..."])
    for raw in re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', page_html or "", flags=re.S):
        if "sections" not in raw:
            continue
        try:
            decoded = json.loads('"' + raw + '"')
        except Exception:
            continue
        idx = decoded.find('{"content":')
        if idx == -1:
            continue
        try:
            obj, _ = decoder.raw_decode(decoded[idx:])
            if isinstance(obj, dict) and isinstance(obj.get("content"), dict):
                return obj["content"]
        except Exception:
            continue

    # Pattern 2: Fallback if rendered directly as unescaped JSON in HTML
    idx2 = (page_html or "").find('{"content":{"id":')
    if idx2 != -1:
        try:
            obj, _ = decoder.raw_decode(page_html[idx2:])
            if isinstance(obj, dict) and isinstance(obj.get("content"), dict):
                return obj["content"]
        except Exception:
            pass

    return None


def _classify_lesson(les: Dict[str, Any]) -> Tuple[str, str]:
    """Normalizes lesson type ('video' | 'youtube' | 'pdf') and URL."""
    url = str(les.get("url") or "").strip()
    ltype = str(les.get("type") or "").strip().lower()
    low_u = url.lower()
    if "youtube.com/embed/" in low_u:
        m = re.search(r"youtube\.com/embed/([a-zA-Z0-9_-]+)", url)
        if m:
            url = f"https://www.youtube.com/watch?v={m.group(1)}"
            low_u = url.lower()
    if "youtu.be/" in low_u or "youtube.com" in low_u or ltype == "youtube":
        return "youtube", url
    if ltype == "pdf" or low_u.split("?")[0].endswith(".pdf"):
        return "pdf", url
    return "video", url


# =========================================================================
# Public Fetch & Search API
# =========================================================================

def fetch_categories(use_cache: bool = True) -> Dict[str, Any]:
    """Fetches Apna College categories from the root portal page."""
    if use_cache:
        cached = _cache_get("categories")
        if cached is not None:
            return {"success": True, "categories": cached}

    status, body, err = _http_get("/")
    categories: List[Dict[str, str]] = []
    if status == 200 and body:
        seen = set()
        cat_re = re.compile(r'<a[^>]+href="(/category/([^"/?#]+))"[^>]*>(.*?)</a>', flags=re.S | re.I)
        for m in cat_re.finditer(body):
            path, slug, inner = m.group(1), m.group(2), m.group(3)
            if slug in seen:
                continue
            seen.add(slug)
            tokens = [_html.unescape(t).strip() for t in re.split(r"<[^>]+>", inner) if t.strip()]
            tokens = [t for t in tokens if not t.startswith("Start Learning") and t != "→"]
            name = tokens[0] if tokens else slug.replace("-", " ").title()
            subtitle = tokens[1] if len(tokens) > 1 else ""
            categories.append({
                "slug": slug,
                "name": name,
                "subtitle": subtitle,
                "path": path,
            })

    if not categories:
        if status != 200 and err:
            logger.warning(f"Using fallback Apna College categories after error: {err}")
        categories = [dict(c) for c in _FALLBACK_CATEGORIES]

    _cache_set("categories", categories)
    return {"success": True, "categories": categories}


def fetch_category_items(cat_slug: str, use_cache: bool = True) -> Dict[str, Any]:
    """Lists all Bundles and Courses under a specific Category slug."""
    slug = (cat_slug or "").strip().strip("/")
    cache_key = f"cat:{slug}"
    if use_cache:
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

    status, body, err = _http_get(f"/category/{slug}")
    if status != 200:
        msg = err or f"Upstream returned HTTP {status} (is category mein abhi koi course available nahi hai)."
        return {"success": False, "error": msg, "category": slug, "items": []}

    items = _parse_cards_from_html(body, ("batches", "courses"))
    cat_name = slug.replace("-", " ").title()
    cats_res = fetch_categories(use_cache=True)
    for c in cats_res.get("categories", []):
        if c["slug"] == slug:
            cat_name = c["name"]
            break

    result = {
        "success": True,
        "category": slug,
        "category_name": cat_name,
        "items": items,
    }
    return _cache_set(cache_key, result)


def fetch_bundle_courses(bundle_slug: str, use_cache: bool = True) -> Dict[str, Any]:
    """Lists all Courses inside a Bundle (/batches/<bundle_slug>)."""
    slug = (bundle_slug or "").strip().strip("/")
    cache_key = f"bundle:{slug}"
    if use_cache:
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

    status, body, err = _http_get(f"/batches/{slug}")
    if status != 200:
        return {
            "success": False,
            "error": err or f"Bundle load failed (HTTP {status})",
            "bundle_slug": slug,
            "courses": [],
        }

    bundle_title = ""
    h1_m = re.search(r"<h1[^>]*>(.*?)</h1>", body, flags=re.S | re.I)
    if h1_m:
        bundle_title = _strip_tags(h1_m.group(1))
    if not bundle_title:
        bundle_title = slug.replace("-", " ").title()

    courses = _parse_cards_from_html(body, ("courses",))
    result = {
        "success": True,
        "bundle_slug": slug,
        "bundle_title": bundle_title,
        "courses": courses,
    }
    return _cache_set(cache_key, result)


def fetch_course_detail(course_slug: str, use_cache: bool = True) -> Dict[str, Any]:
    """Fetches full course syllabus (sections & downloadable lessons) from /courses/<slug>."""
    slug = (course_slug or "").strip().strip("/")
    cache_key = f"course:{slug}"
    if use_cache:
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

    status, body, err = _http_get(f"/courses/{slug}")
    if status != 200:
        return {
            "success": False,
            "error": err or f"Course load failed (HTTP {status})",
        }

    content = _extract_course_content_json(body)
    if not content:
        return {
            "success": False,
            "error": "Course syllabus JSON not found on page.",
        }

    sections: List[Dict[str, Any]] = []
    tot_vid = 0
    tot_yt = 0
    tot_pdf = 0

    for sec in content.get("sections") or []:
        if not isinstance(sec, dict):
            continue
        raw_lessons = sec.get("lessons") or []
        norm_items: List[Dict[str, Any]] = []
        s_vid = 0
        s_yt = 0
        s_pdf = 0

        for les in raw_lessons:
            if not isinstance(les, dict):
                continue
            ltype, lurl = _classify_lesson(les)
            if not lurl or not lurl.startswith(("http://", "https://")):
                continue
            ltitle = re.sub(r"\s+", " ", str(les.get("title") or "Untitled")).strip()
            if ltype == "youtube":
                s_yt += 1
            elif ltype == "pdf":
                s_pdf += 1
            else:
                s_vid += 1
            norm_items.append({
                "id": str(les.get("id") or ""),
                "title": ltitle,
                "url": lurl,
                "type": ltype,
                "duration": les.get("duration") or 0,
            })

        if not norm_items:
            continue

        sec_idx = len(sections)
        sec_title = re.sub(r"\s+", " ", str(sec.get("title") or f"Section {sec_idx + 1}")).strip()
        sections.append({
            "index": sec_idx,
            "id": str(sec.get("id") or ""),
            "title": sec_title,
            "videos": s_vid,
            "youtube": s_yt,
            "pdfs": s_pdf,
            "total": len(norm_items),
            "items": norm_items,
        })
        tot_vid += s_vid
        tot_yt += s_yt
        tot_pdf += s_pdf

    course = {
        "id": str(content.get("id") or slug),
        "slug": slug,
        "title": re.sub(r"\s+", " ", str(content.get("title") or slug)).strip(),
        "description": re.sub(r"\s+", " ", str(content.get("description") or "")).strip(),
        "sections": sections,
        "total_videos": tot_vid,
        "total_youtube": tot_yt,
        "total_pdfs": tot_pdf,
        "total_items": tot_vid + tot_yt + tot_pdf,
    }
    return _cache_set(cache_key, {"success": True, "course": course})


def search_catalog(query: str) -> Dict[str, Any]:
    """Searches Bundles & Courses across all Apna College categories."""
    q = (query or "").strip().lower()
    if not q:
        return {"success": False, "error": "Empty search query", "items": []}

    cats_res = fetch_categories(use_cache=True)
    cats = cats_res.get("categories", [])

    def _load(cat_dict):
        return fetch_category_items(cat_dict["slug"], use_cache=True)

    seen_paths = set()
    matches: List[Dict[str, str]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for res in pool.map(_load, cats):
            if not res.get("success"):
                continue
            cat_name = res.get("category_name") or ""
            for item in res.get("items", []):
                if item["path"] in seen_paths:
                    continue
                hay = f"{item['title']} {item['slug']} {cat_name}".lower()
                if q in hay:
                    seen_paths.add(item["path"])
                    enriched = dict(item)
                    enriched["category_name"] = cat_name
                    matches.append(enriched)

    return {"success": True, "query": query.strip(), "items": matches}


# =========================================================================
# Extraction & Batch .txt Formatting
# =========================================================================

def _item_matches_mode(item: Dict[str, Any], mode: str) -> bool:
    m = (mode or "all").lower()
    itype = item.get("type", "video")
    if m == "videos":
        return itype in ("video", "youtube")
    if m == "youtube":
        return itype == "youtube"
    if m == "pdfs":
        return itype == "pdf"
    return True


def collect_course_items(
    course: Dict[str, Any],
    section_index: int = -1,
    mode: str = "all",
    prefix_section: Optional[bool] = None,
) -> List[Tuple[str, str]]:
    """Extracts (title, url) tuples from a parsed course dict."""
    sections = course.get("sections", [])
    if section_index >= 0:
        sec_list = [s for s in sections if s["index"] == section_index]
        should_prefix = False if prefix_section is None else prefix_section
    else:
        sec_list = sections
        should_prefix = True if prefix_section is None else prefix_section

    out: List[Tuple[str, str]] = []
    for sec in sec_list:
        sec_title = sec["title"]
        for item in sec.get("items", []):
            if not _item_matches_mode(item, mode):
                continue
            title = f"{item['title']} - {sec_title}" if should_prefix else item["title"]
            out.append((title, item["url"]))
    return out


def collect_course_topics(
    course: Dict[str, Any],
    section_index: int = -1,
    mode: str = "all",
) -> List[str]:
    """Returns per-item section topic titles matching collect_course_items()."""
    sections = course.get("sections", [])
    sec_list = [s for s in sections if s["index"] == section_index] if section_index >= 0 else sections
    out: List[str] = []
    for sec in sec_list:
        sec_title = re.sub(r"\s+", " ", str(sec.get("title") or "Topic")).strip()[:120]
        for item in sec.get("items", []):
            if _item_matches_mode(item, mode):
                out.append(sec_title)
    return out


def collect_bundle_items(bundle_slug: str, mode: str = "all") -> Dict[str, Any]:
    """Concurrently fetches every course in a Bundle and aggregates downloadable items."""
    b_res = fetch_bundle_courses(bundle_slug, use_cache=True)
    if not b_res.get("success"):
        return {"success": False, "error": b_res.get("error", "Bundle load failed"), "items": []}

    courses_meta = b_res.get("courses", [])
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        details = list(pool.map(lambda c: fetch_course_detail(c["slug"], use_cache=True), courses_meta))

    all_items: List[Tuple[str, str]] = []
    parsed_courses: List[Dict[str, Any]] = []
    for d in details:
        if not d.get("success"):
            continue
        c = d["course"]
        parsed_courses.append(c)
        c_title = c["title"]
        for sec in c.get("sections", []):
            sec_title = sec["title"]
            for item in sec.get("items", []):
                if _item_matches_mode(item, mode):
                    all_items.append((f"{item['title']} - {c_title}", item["url"]))

    return {
        "success": True,
        "bundle_title": b_res.get("bundle_title") or bundle_slug,
        "courses": parsed_courses,
        "items": all_items,
    }


def build_course_txt_export(
    course: Dict[str, Any],
    section_index: int = -1,
    mode: str = "all",
) -> Tuple[str, Dict[str, int]]:
    """Formats a Course or Section as a hierarchical Batch .txt compatible with parse_batch_txt_tree."""
    sections = course.get("sections", [])
    if section_index >= 0:
        sec_list = [s for s in sections if s["index"] == section_index]
        root_name = f"{course['title']} - {sec_list[0]['title']}" if sec_list else course["title"]
    else:
        sec_list = sections
        root_name = course["title"]

    lines = [f"📚 COURSE: {root_name}"]
    vid_cnt = 0
    pdf_cnt = 0

    for sec in sec_list:
        matched = [it for it in sec.get("items", []) if _item_matches_mode(it, mode)]
        if not matched:
            continue
        lines.append(f"📁 {sec['title']}")
        for it in matched:
            lines.append(f"{it['title']} : {it['url']}")
            if it.get("type") == "pdf":
                pdf_cnt += 1
            else:
                vid_cnt += 1

    counts = {"videos": vid_cnt, "pdfs": pdf_cnt, "total": vid_cnt + pdf_cnt}
    return "\n".join(lines), counts


def build_bundle_txt_export(bundle_slug: str, mode: str = "all") -> Tuple[str, Dict[str, int]]:
    """Formats an entire Bundle (Courses -> Sections -> Lessons) as a nested Batch .txt file."""
    agg = collect_bundle_items(bundle_slug, mode=mode)
    if not agg.get("success"):
        return "", {"videos": 0, "pdfs": 0, "total": 0}

    lines = [f"📚 COURSE: {agg['bundle_title']}"]
    vid_cnt = 0
    pdf_cnt = 0

    for c in agg.get("courses", []):
        c_lines = [f"📁 {c['title']}"]
        has_any = False
        for sec in c.get("sections", []):
            matched = [it for it in sec.get("items", []) if _item_matches_mode(it, mode)]
            if not matched:
                continue
            has_any = True
            c_lines.append(f"  📁 {sec['title']}")
            for it in matched:
                c_lines.append(f"{it['title']} : {it['url']}")
                if it.get("type") == "pdf":
                    pdf_cnt += 1
                else:
                    vid_cnt += 1
        if has_any:
            lines.extend(c_lines)

    counts = {"videos": vid_cnt, "pdfs": pdf_cnt, "total": vid_cnt + pdf_cnt}
    return "\n".join(lines), counts
