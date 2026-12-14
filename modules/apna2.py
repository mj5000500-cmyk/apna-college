"""
Standalone "Apna 2" module for https://delta-verse.xyz/apnacollege (public Apna College mirror JSON API).

Completely separate from apna_college.py (pwnexus.eu.cc), pw_manager.py, and pww_sarkari.py.
Uses the public mirror catalog & batch endpoints directly (no key/shortener/Turnstile bypass):
  - Catalog: https://ac.lrnt.ccwu.cc/data/batches.json
  - Batch Detail: https://ac.lrnt.ccwu.cc/data/batch/<batchId>.json
  - Video Streams: https://fast.wistia.com/embed/medias/<sourceId>.m3u8 (fallback: embed-ssl.wistia.com)
  - Public Subject Notes PDFs: verified GitHub subject PDFs (OS, DBMS/SQL, CN, OOPs, Interview Puzzles)
"""

import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote, urlparse

import requests

logger = logging.getLogger("apna2")

DELTAVERSE_HOSTS = ("delta-verse.xyz", "www.delta-verse.xyz")
APNA2_MIRROR_BASE = "https://ac.lrnt.ccwu.cc"
APNA2_MIRROR_HOST = "ac.lrnt.ccwu.cc"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": f"{APNA2_MIRROR_BASE}/",
}

# Verified 200 OK Apna College CS subject PDFs referenced in DeltaVerse frontend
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

SERIES_FILTERS: List[Tuple[str, str]] = [
    ("all", "All Batches"),
    ("sigma", "Sigma Series"),
    ("delta", "Delta Series"),
    ("alpha", "Alpha Series"),
    ("aiml", "AI/ML & Prime"),
    ("other", "Placement & Others"),
]

_CHUNK_SIZE = 100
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
    if len(_CACHE) >= 80:
        oldest = next(iter(_CACHE))
        _CACHE.pop(oldest, None)
    _CACHE[key] = (time.monotonic(), val)
    return val


# =========================================================================
# URL Detection & Series Classification
# =========================================================================

def is_apna2_url(url: str) -> bool:
    """Returns True if URL points to delta-verse.xyz/apnacollege or ac.lrnt.ccwu.cc."""
    if not url or not isinstance(url, str):
        return False
    low = url.strip().lower()
    if APNA2_MIRROR_HOST in low:
        return True
    if any(h in low for h in DELTAVERSE_HOSTS):
        parsed = urlparse(low if low.startswith("http") else f"https://{low}")
        return parsed.path.startswith("/apnacollege")
    return False


def parse_apna2_url(url: str) -> Dict[str, str]:
    """Parses https://delta-verse.xyz/apnacollege(/batch/<id>) or mirror URL."""
    raw = (url or "").strip()
    parsed = urlparse(raw if raw.startswith("http") else f"https://{raw}")
    parts = [p for p in (parsed.path or "").split("/") if p]
    if len(parts) >= 3 and parts[0].lower() == "apnacollege" and parts[1].lower() in ("batch", "batches"):
        return {"kind": "batch", "slug": unquote(parts[2])}
    return {"kind": "home", "slug": ""}


def _classify_series(batch: Dict[str, Any]) -> str:
    text = f"{batch.get('id', '')} {batch.get('name', '')}".lower()
    if "sigma" in text:
        return "sigma"
    if "delta" in text:
        return "delta"
    if "alpha" in text:
        return "alpha"
    if "prime" in text or "ai/ml" in text or "ai-batch" in text:
        return "aiml"
    return "other"


def filter_batches_by_series(batches: List[Dict[str, Any]], series_key: str) -> List[Dict[str, Any]]:
    key = (series_key or "all").lower()
    if key == "all":
        return list(batches)
    return [b for b in batches if _classify_series(b) == key]


def search_apna2_batches(batches: List[Dict[str, Any]], query: str) -> List[Dict[str, Any]]:
    q = (query or "").strip().lower()
    if not q:
        return []
    return [
        b for b in batches
        if q in f"{b.get('name', '')} {b.get('id', '')}".lower()
    ]


# =========================================================================
# JSON Catalog & Batch Loaders
# =========================================================================

def fetch_apna2_batches(use_cache: bool = True) -> Dict[str, Any]:
    """Fetches the full 44-batch catalog from the public Apna College mirror JSON."""
    if use_cache:
        cached = _cache_get("batches")
        if cached is not None:
            return cached

    url = f"{APNA2_MIRROR_BASE}/data/batches.json"
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=20)
        if resp.status_code != 200:
            if resp.status_code == 403:
                return {
                    "success": False,
                    "error": (
                        "Cloudflare blocked Colab/Cloud IP (HTTP 403) on ac.lrnt.ccwu.cc. "
                        "Local PC par /apna2 kaam karega; Colab par CS Subject PDFs ya /apnacollege use karein."
                    ),
                    "batches": [],
                }
            return {"success": False, "error": f"Mirror returned HTTP {resp.status_code}", "batches": []}
        data = resp.json()
        if not isinstance(data, list):
            return {"success": False, "error": "Invalid catalog JSON format", "batches": []}
    except Exception as exc:
        logger.warning(f"Failed fetching apna2 batches: {exc}")
        return {"success": False, "error": str(exc), "batches": []}

    batches: List[Dict[str, Any]] = []
    for row in data:
        if not isinstance(row, dict) or not row.get("id"):
            continue
        batches.append({
            "id": str(row["id"]).strip(),
            "name": re.sub(r"\s+", " ", str(row.get("name") or row["id"])).strip(),
            "videoCount": int(row.get("videoCount") or 0),
            "pdfCount": int(row.get("pdfCount") or 0),
            "series": _classify_series(row),
        })

    result = {"success": True, "batches": batches}
    return _cache_set("batches", result)


def _resolve_lecture_url(lec: Dict[str, Any]) -> str:
    """Builds multi-quality Wistia master HLS URL when sourceId exists, falling back to direct link."""
    sid = str(lec.get("sourceId") or "").strip()
    ltype = str(lec.get("type") or "").strip().lower()
    raw_link = str(lec.get("link") or lec.get("url") or "").strip()
    if sid and re.fullmatch(r"[a-zA-Z0-9_-]{6,32}", sid) and (not raw_link or "wistia" in raw_link.lower() or ltype == "wistia"):
        return f"https://fast.wistia.com/embed/medias/{sid}.m3u8"
    return raw_link


def _parse_apna2_batch_dict(data: Dict[str, Any], bid: str = "") -> Dict[str, Any]:
    """Normalizes a raw Apna 2 batch JSON dict into lectures, notes, and 100-item parts."""
    resolved_id = str(data.get("id") or bid or "apna2_batch").strip()
    raw_lecs = sorted(
        [l for l in (data.get("lectures") or []) if isinstance(l, dict)],
        key=lambda x: int(x.get("orderIdx") or 0),
    )

    lectures: List[Dict[str, str]] = []
    for lec in raw_lecs:
        lurl = _resolve_lecture_url(lec)
        if not lurl or not lurl.startswith(("http://", "https://")):
            continue
        ltitle = re.sub(r"\s+", " ", str(lec.get("title") or "Untitled")).strip()
        lectures.append({
            "id": str(lec.get("id") or ""),
            "title": ltitle,
            "url": lurl,
            "fallback_url": str(lec.get("link") or "").strip(),
        })

    raw_notes = sorted(
        [n for n in (data.get("notes") or []) if isinstance(n, dict)],
        key=lambda x: int(x.get("orderIdx") or 0),
    )
    notes: List[Dict[str, str]] = []
    for note in raw_notes:
        nurl = str(note.get("url") or note.get("link") or "").strip()
        if not nurl or not nurl.startswith(("http://", "https://")):
            continue
        ntitle = re.sub(r"\s+", " ", str(note.get("title") or "Untitled PDF")).strip()
        notes.append({
            "id": str(note.get("id") or ""),
            "title": ntitle,
            "url": nurl,
        })

    # Partition large batches (up to 730+ lectures) into clean selectable parts of 100 lectures
    parts: List[Dict[str, Any]] = []
    for idx in range(0, len(lectures), _CHUNK_SIZE):
        chunk = lectures[idx : idx + _CHUNK_SIZE]
        start_num = idx + 1
        end_num = idx + len(chunk)
        p_idx = len(parts)
        parts.append({
            "index": p_idx,
            "name": f"Part {p_idx + 1} ({start_num}-{end_num})",
            "start": start_num,
            "end": end_num,
            "total": len(chunk),
            "items": chunk,
        })

    return {
        "id": resolved_id,
        "name": re.sub(r"\s+", " ", str(data.get("name") or data.get("title") or resolved_id)).strip(),
        "total_videos": len(lectures),
        "raw_note_count": len(notes),
        "lectures": lectures,
        "notes": notes,
        "parts": parts,
    }


def is_apna2_batch_json(data: Any) -> bool:
    """Returns True if parsed JSON looks like an Apna 2 batch export/mirror JSON."""
    if not isinstance(data, dict):
        return False
    lecs = data.get("lectures")
    if not isinstance(lecs, list) or not lecs:
        return False
    first = lecs[0] if isinstance(lecs[0], dict) else {}
    return bool(
        data.get("source") == "apna2"
        or "sourceId" in first
        or "orderIdx" in first
        or isinstance(data.get("notes"), list)
    )


def parse_apna2_batch_json(data: Any) -> Optional[Dict[str, Any]]:
    """Parses a local/uploaded Apna 2 batch JSON file into normalized batch dict."""
    if not is_apna2_batch_json(data):
        return None
    return _parse_apna2_batch_dict(data)


def fetch_apna2_batch_detail(batch_id: str, use_cache: bool = True) -> Dict[str, Any]:
    """Fetches all lectures & builds clean 100-lecture part ranges for a batch."""
    bid = (batch_id or "").strip()
    if not bid:
        return {"success": False, "error": "Empty batch ID"}

    cache_key = f"batch:{bid}"
    if use_cache:
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

    url = f"{APNA2_MIRROR_BASE}/data/batch/{bid}.json"
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=25)
        if resp.status_code != 200:
            return {"success": False, "error": f"Batch not found (HTTP {resp.status_code})"}
        data = resp.json()
        if not isinstance(data, dict):
            return {"success": False, "error": "Invalid batch JSON format"}
    except Exception as exc:
        logger.warning(f"Failed fetching apna2 batch {bid}: {exc}")
        return {"success": False, "error": str(exc)}

    batch = _parse_apna2_batch_dict(data, bid=bid)
    return _cache_set(cache_key, {"success": True, "batch": batch})


# =========================================================================
# Extraction & Batch .txt Formatting
# =========================================================================

def collect_apna2_items(
    batch: Dict[str, Any],
    part_index: int = -1,
    include_subject_pdfs: bool = False,
) -> List[Tuple[str, str]]:
    """Returns clean (title, url) tuples ready for run_batch_items."""
    out: List[Tuple[str, str]] = []
    if part_index >= 0:
        parts = batch.get("parts", [])
        target = next((p for p in parts if p["index"] == part_index), None)
        if target:
            out.extend((it["title"], it["url"]) for it in target.get("items", []))
    else:
        out.extend((it["title"], it["url"]) for it in batch.get("lectures", []))

    if include_subject_pdfs:
        out.extend(SUBJECT_NOTE_PDFS)
    return out


def collect_apna2_topics(
    batch: Dict[str, Any],
    part_index: int = -1,
    include_subject_pdfs: bool = False,
) -> List[str]:
    """Returns per-item part/PDF topic labels matching collect_apna2_items()."""
    out: List[str] = []
    parts = batch.get("parts", [])
    if part_index >= 0:
        target = next((p for p in parts if p["index"] == part_index), None)
        if target:
            out.extend([target["name"]] * len(target.get("items", [])))
    else:
        for p in parts:
            out.extend([p["name"]] * len(p.get("items", [])))
    if include_subject_pdfs:
        out.extend(["CS Subject Notes PDF"] * len(SUBJECT_NOTE_PDFS))
    return out


def build_apna2_txt_export(
    batch: Dict[str, Any],
    part_index: int = -1,
    include_notes: bool = False,
) -> Tuple[str, Dict[str, int]]:
    """Builds a hierarchical Batch .txt file compatible with core.parse_batch_txt_tree."""
    parts = batch.get("parts", [])
    if part_index >= 0:
        sel_parts = [p for p in parts if p["index"] == part_index]
        root_title = f"{batch['name']} - {sel_parts[0]['name']}" if sel_parts else batch["name"]
    else:
        sel_parts = parts
        root_title = batch["name"]

    lines = [f"📚 COURSE: {root_title}"]
    vid_cnt = 0
    for p in sel_parts:
        items = p.get("items", [])
        if not items:
            continue
        lines.append(f"📁 Lectures {p['start']} - {p['end']}")
        for it in items:
            lines.append(f"{it['title']} : {it['url']}")
            vid_cnt += 1

    pdf_cnt = 0
    if part_index < 0:
        if include_notes and batch.get("notes"):
            lines.append("📁 Batch Notes PDF")
            for n in batch["notes"]:
                lines.append(f"{n['title']} : {n['url']}")
                pdf_cnt += 1
        lines.append("📁 CS Subject Notes PDF")
        for pdf_title, pdf_url in SUBJECT_NOTE_PDFS:
            lines.append(f"{pdf_title} : {pdf_url}")
            pdf_cnt += 1

    return "\n".join(lines), {"videos": vid_cnt, "pdfs": pdf_cnt, "total": vid_cnt + pdf_cnt}
