"""
Standalone "Yes Officer" module for https://yes9ffc3r.netlify.app/

Completely separate from apna_college.py, apna2.py, pw_manager.py, and pww_sarkari.py.
Uses the Yes Officer public catalog & folder/video endpoints:
  - Catalog: https://maxxuapiyes.vercel.app/apis/batchess
  - Folder tree: https://maxxapi-yo.vercel.app/api/folder_contentsv3?course_id=...&parent_id=...&start=-1
  - Item details: https://maxxapi-yo.vercel.app/getvideo?course_id=...&video_id=...&folder_wise_course=1&ytflag=0
  - AES-128-CBC decryption for encrypted ClassX/Appx stream & PDF URLs (key: 638udh3829162018)
"""

import base64
import logging
import re
import time
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import requests
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad

logger = logging.getLogger("yes_officer")

YESOFFICER_HOSTS = ("yes9ffc3r.netlify.app",)
BATCHES_API_URL = "https://maxxuapiyes.vercel.app/apis/batchess"
API_BASE = "https://maxxapi-yo.vercel.app"
_AES_KEY = b"638udh3829162018"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://yes9ffc3r.netlify.app/",
}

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


def is_yesofficer_url(url: str) -> bool:
    if not url or not isinstance(url, str):
        return False
    low = url.strip().lower()
    return any(h in low for h in YESOFFICER_HOSTS)


def decrypt_appx_field(val: Any) -> str:
    """Decrypts ClassX/Appx '<base64_ct>:<base64_iv>' string using AES-128-CBC."""
    if not val or not isinstance(val, str):
        return ""
    s = val.strip()
    if s.startswith(("http://", "https://")):
        return s
    if ":" not in s:
        return ""
    try:
        ct_b64, iv_b64 = s.split(":", 1)
        ct = base64.b64decode(ct_b64)
        iv = base64.b64decode(iv_b64)
        cipher = AES.new(_AES_KEY, AES.MODE_CBC, iv)
        plain = unpad(cipher.decrypt(ct), AES.block_size).decode("utf-8", errors="ignore").strip()
        return plain
    except Exception:
        return ""


def _is_valid_pdf_url(url: str) -> bool:
    if not url or not url.startswith(("http://", "https://")):
        return False
    host = (urlparse(url).netloc or "").lower()
    if host in ("pdflink.com", "www.pdflink.com"):
        return False
    return True


def fetch_yesofficer_batches(use_cache: bool = True) -> Dict[str, Any]:
    if use_cache:
        cached = _cache_get("yo_batches")
        if cached is not None:
            return cached

    try:
        resp = requests.get(BATCHES_API_URL, headers=_HEADERS, timeout=20)
        if resp.status_code != 200:
            return {"success": False, "error": f"Catalog returned HTTP {resp.status_code}", "batches": []}
        data = resp.json()
    except Exception as exc:
        logger.warning(f"Failed fetching Yes Officer batches: {exc}")
        return {"success": False, "error": str(exc), "batches": []}

    raw_list = []
    if isinstance(data, dict):
        for key in ("new", "data", "courses", "batches"):
            if isinstance(data.get(key), list):
                raw_list.extend(data[key])
    elif isinstance(data, list):
        raw_list = data

    seen = set()
    batches: List[Dict[str, str]] = []
    for row in raw_list:
        if not isinstance(row, dict):
            continue
        bid = str(row.get("id") or row.get("course_id") or "").strip()
        if not bid or bid in seen:
            continue
        seen.add(bid)
        title = re.sub(r"\s+", " ", str(row.get("title") or row.get("course_name") or bid)).strip()
        batches.append({
            "id": bid,
            "name": title,
            "thumbnail": str(row.get("thumbnail") or row.get("course_thumbnail") or "").strip(),
        })

    return _cache_set("yo_batches", {"success": True, "batches": batches})


def search_yesofficer_batches(batches: List[Dict[str, str]], query: str) -> List[Dict[str, str]]:
    q = (query or "").strip().lower()
    if not q:
        return []
    return [b for b in batches if q in f"{b.get('name', '')} {b.get('id', '')}".lower()]


def fetch_folder_contents(course_id: str, parent_id: str = "-1", use_cache: bool = True) -> Dict[str, Any]:
    cid = str(course_id).strip()
    pid = str(parent_id or "-1").strip()
    ckey = f"yo_folder:{cid}:{pid}"
    if use_cache:
        cached = _cache_get(ckey)
        if cached is not None:
            return cached

    url = f"{API_BASE}/api/folder_contentsv3?course_id={cid}&parent_id={pid}&start=-1"
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=20)
        if resp.status_code != 200:
            return {"success": False, "error": f"Folder API returned HTTP {resp.status_code}"}
        payload = resp.json()
    except Exception as exc:
        logger.warning(f"Failed fetching folder {cid}/{pid}: {exc}")
        return {"success": False, "error": str(exc)}

    rows = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        rows = []

    folders: List[Dict[str, str]] = []
    videos: List[Dict[str, str]] = []
    pdfs: List[Dict[str, str]] = []

    for row in rows:
        if not isinstance(row, dict):
            continue
        rid = str(row.get("id") or "").strip()
        if not rid:
            continue
        title = re.sub(r"\s+", " ", str(row.get("Title") or row.get("title") or rid)).strip()
        mtype = str(row.get("material_type") or "").strip().upper()
        if mtype == "FOLDER":
            folders.append({"id": rid, "title": title})
        elif mtype == "VIDEO":
            videos.append({"id": rid, "title": title, "material_type": "VIDEO"})
        elif mtype == "PDF":
            pdfs.append({"id": rid, "title": title, "material_type": "PDF"})

    res = {"success": True, "folders": folders, "videos": videos, "pdfs": pdfs}
    return _cache_set(ckey, res)


def resolve_item_urls(course_id: str, item_id: str, title: str = "") -> Dict[str, Optional[Tuple[str, str]]]:
    """Resolves a VIDEO or PDF item via getvideo and decrypts its stream & PDF URLs."""
    ckey = f"yo_item:{course_id}:{item_id}"
    cached = _cache_get(ckey)
    if cached is not None:
        return cached

    url = f"{API_BASE}/getvideo?course_id={course_id}&video_id={item_id}&folder_wise_course=1&ytflag=0"
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=20)
        if resp.status_code != 200:
            return {"video": None, "pdf": None}
        data = (resp.json() or {}).get("data") or {}
    except Exception as exc:
        logger.debug(f"getvideo failed {course_id}/{item_id}: {exc}")
        return {"video": None, "pdf": None}

    resolved_title = re.sub(r"\s+", " ", str(data.get("Title") or title or item_id)).strip()

    # Video candidates: prefer file_link (transcoded-videos-v2 returns 200 directly), then download_links / download_link / encrypted_links
    vid_url = ""
    for raw_cand in (data.get("file_link"), data.get("video_player_url"), data.get("download_link"), data.get("embed_url")):
        dec = decrypt_appx_field(raw_cand) or (raw_cand.strip() if isinstance(raw_cand, str) and raw_cand.strip().startswith("http") else "")
        if dec.startswith(("http://", "https://")):
            vid_url = dec
            break

    if not vid_url:
        for arr_key in ("download_links", "encrypted_links"):
            arr = data.get(arr_key)
            if not isinstance(arr, list):
                continue
            for entry in arr:
                if not isinstance(entry, dict):
                    continue
                dec = decrypt_appx_field(entry.get("path"))
                if dec.startswith(("http://", "https://")):
                    vid_url = dec
                    break
            if vid_url:
                break

    # PDF candidates
    pdf_url = ""
    for raw_pdf in (data.get("pdf_link"), data.get("pdf_link2"), data.get("decrypted_pdf_link"), data.get("decrypted_pdf_link2")):
        dec = decrypt_appx_field(raw_pdf) or (raw_pdf.strip() if isinstance(raw_pdf, str) and raw_pdf.strip().startswith("http") else "")
        if _is_valid_pdf_url(dec):
            pdf_url = dec
            break

    out = {
        "video": (resolved_title, vid_url) if vid_url else None,
        "pdf": (f"{resolved_title} (Notes PDF)", pdf_url) if pdf_url else None,
    }
    return _cache_set(ckey, out)


def collect_folder_items(
    course_id: str,
    folder_id: str = "-1",
    folder_name: str = "Root",
    mode: str = "all",
    recursive: bool = True,
    max_folders: int = 40,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> Tuple[List[Tuple[str, str]], List[str], Dict[str, int]]:
    """
    Collects (title, url) items & matching topic labels for a Yes Officer folder.
    mode: 'all' | 'videos' | 'pdfs'
    """
    items: List[Tuple[str, str]] = []
    topics: List[str] = []
    vid_cnt = 0
    pdf_cnt = 0

    queue: List[Tuple[str, str]] = [(str(folder_id or "-1"), folder_name or "Root")]
    visited = set()

    while queue and len(visited) < max_folders:
        pid, fname = queue.pop(0)
        if pid in visited:
            continue
        visited.add(pid)

        if progress_cb:
            progress_cb(f"Scanning folder: {fname}...")

        fc = fetch_folder_contents(course_id, pid)
        if not fc.get("success"):
            continue

        if recursive:
            for sub in fc.get("folders", []):
                if sub["id"] not in visited:
                    queue.append((sub["id"], sub["title"]))

        targets = list(fc.get("videos", [])) + list(fc.get("pdfs", []))
        for idx, entry in enumerate(targets, 1):
            if progress_cb and idx % 5 == 1:
                progress_cb(f"Resolving {fname}: {idx}/{len(targets)}...")
            resolved = resolve_item_urls(course_id, entry["id"], entry["title"])
            if mode in ("all", "videos") and resolved.get("video"):
                items.append(resolved["video"])
                topics.append(fname)
                vid_cnt += 1
            if mode in ("all", "pdfs") and resolved.get("pdf"):
                items.append(resolved["pdf"])
                topics.append(fname)
                pdf_cnt += 1

    return items, topics, {"videos": vid_cnt, "pdfs": pdf_cnt, "total": len(items)}


def build_yesofficer_txt_export(
    batch_name: str,
    folder_name: str,
    items: List[Tuple[str, str]],
    topics: List[str],
) -> str:
    """Builds a hierarchical Batch .txt file compatible with core.parse_batch_txt_tree."""
    lines = [f"📚 COURSE: {batch_name} - {folder_name}"]
    cur_topic = None
    for (title, url), topic in zip(items, topics):
        if topic != cur_topic:
            cur_topic = topic
            lines.append(f"📁 {topic}")
        lines.append(f"{title} : {url}")
    return "\n".join(lines)
