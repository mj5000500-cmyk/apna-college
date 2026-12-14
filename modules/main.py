import os
import re
import sys
import html
import json
import time
import uuid
import asyncio

try:
    asyncio.get_event_loop()
except RuntimeError:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

import logging
import requests
import subprocess
from urllib.parse import quote, urlparse

try:
    import static_ffmpeg
    static_ffmpeg.add_paths()
except Exception:
    pass

import core as helper
import database as db
from utils import progress_bar
from vars import API_ID, API_HASH, BOT_TOKEN, WEBHOOK, PORT, OWNER_ID, ADMINS, FREE_LIMIT, is_admin
from aiohttp import ClientSession, web
from pyromod import listen
from subprocess import getstatusoutput

from pyrogram import Client, filters
from pyrogram.enums import ParseMode
from pyrogram.types import (
    Message,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    BotCommand,
    BotCommandScopeDefault,
    BotCommandScopeChat,
    CallbackQuery
)
from pyrogram.errors import FloodWait
from style import Ashu
from classplus import is_classplus_url, sign_classplus_url, extract_content_id
import cp_extractor
import yt_manager
import pw_manager
import pww_sarkari
import apna_college
import apna2
import yes_officer

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger("main")

# Initialize the bot
bot = Client(
    "bot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    workers=16
)

# Telegram Bot Command definitions
USER_BOT_COMMANDS = [
    BotCommand("start", "Start the bot & check status"),
    BotCommand("upload", "Batch download from .txt or .json file"),
    BotCommand("pwjson", "Set/Check PW JSON credentials"),
    BotCommand("pww", "Browse & Download from pww.sarkarkiiresult.online"),
    BotCommand("apnacollege", "Browse & Download Apna College courses"),
    BotCommand("apna2", "Apna 2 — Browse & Download 44 Apna College batches"),
    BotCommand("yesofficer", "Yes Officer — Browse & Download batches"),
    BotCommand("setchannel", "Set default upload channel/chat"),
    BotCommand("mychannel", "Check current upload channel"),
    BotCommand("clearchannel", "Reset upload channel to DM"),
    BotCommand("cookie", "Set/Upload YouTube cookies.txt"),
    BotCommand("ytdl", "Download YouTube video using cookies"),
    BotCommand("extractcptxt", "Extract Classplus course to .txt (Free & Unlimited)"),
    BotCommand("myplan", "Check subscription & free quota"),
    BotCommand("dl", "Download single video/stream URL"),
    BotCommand("cp", "Classplus DRM downloader"),
    BotCommand("help", "Help guide & supported sites"),
]

ADMIN_BOT_COMMANDS = [
    BotCommand("start", "Start bot & control panel"),
    BotCommand("upload", "Batch download from .txt or .json"),
    BotCommand("pwjson", "Set/Check PW JSON credentials"),
    BotCommand("pww", "Browse & Download from pww.sarkarkiiresult.online"),
    BotCommand("apnacollege", "Browse & Download Apna College courses"),
    BotCommand("apna2", "Apna 2 — Browse & Download 44 Apna College batches"),
    BotCommand("yesofficer", "Yes Officer — Browse & Download batches"),
    BotCommand("setchannel", "Set default upload channel/chat"),
    BotCommand("mychannel", "Check current upload channel"),
    BotCommand("clearchannel", "Reset upload channel to DM"),
    BotCommand("cookie", "Set/Upload YouTube cookies.txt"),
    BotCommand("ytdl", "Download YouTube video using cookies"),
    BotCommand("extractcptxt", "Extract CP course to .txt (Free & Unlimited)"),
    BotCommand("addpaid", "Add paid user: /addpaid <id> [days]"),
    BotCommand("rempaid", "Remove paid user: /rempaid <id>"),
    BotCommand("resetlimit", "Reset download limit: /resetlimit <id>"),
    BotCommand("status", "Inspect user details: /status <id>"),
    BotCommand("paidusers", "List all active paid members"),
    BotCommand("stop", "Restart bot process"),
    BotCommand("myplan", "Check account plan"),
    BotCommand("dl", "Download single video/stream"),
    BotCommand("cp", "Classplus DRM downloader"),
    BotCommand("help", "Help guide & instructions"),
]


async def setup_bot_commands():
    """Configures Telegram Bot Command Menu prompt: User commands for regular users, All commands for admins."""
    try:
        await bot.set_bot_commands(USER_BOT_COMMANDS, scope=BotCommandScopeDefault())
        logger.info("[Commands] Default user commands configured.")
    except Exception as e:
        logger.warning(f"Could not set default user commands: {e}")

    for admin_id in ADMINS:
        if admin_id:
            try:
                await bot.set_bot_commands(ADMIN_BOT_COMMANDS, scope=BotCommandScopeChat(chat_id=admin_id))
                logger.info(f"[Commands] Admin commands configured for ID {admin_id}")
            except Exception as e:
                logger.debug(f"Could not set admin commands for {admin_id}: {e}")


# Define aiohttp routes for 24/7 web service & Render health check
routes = web.RouteTableDef()

@routes.get("/", allow_head=True)
async def root_route_handler(request):
    return web.json_response({
        "status": "online",
        "bot": "Ultimate Video Downloader Bot",
        "message": "Bot is running 24/7"
    })

async def web_server():
    web_app = web.Application(client_max_size=30000000)
    web_app.add_routes(routes)
    return web_app


# =========================================================================
# User Info & Membership Commands
# =========================================================================

@bot.on_message(filters.command(["start"]))
async def start_handler(bot: Client, m: Message):
    user_id = m.from_user.id
    is_adm = is_admin(user_id)

    # Register/update user in database
    db.get_user(
        user_id=user_id,
        first_name=m.from_user.first_name or "",
        username=m.from_user.username or ""
    )

    if is_adm:
        # Dynamically set admin menu for this admin chat in case they just launched bot
        try:
            await bot.set_bot_commands(ADMIN_BOT_COMMANDS, scope=BotCommandScopeChat(chat_id=user_id))
        except Exception:
            pass

        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("⚡ Classplus (/cp)", callback_data="cp_help"),
                InlineKeyboardButton("📑 Batch (.txt)", callback_data="batch_help")
            ],
            [
                InlineKeyboardButton("💎 My Plan (/myplan)", callback_data="my_plan"),
                InlineKeyboardButton("📖 Help & Guide", callback_data="full_help")
            ],
            [
                InlineKeyboardButton("👑 Paid Members (/paidusers)", callback_data="admin_paidusers"),
                InlineKeyboardButton("🛡️ Admin Commands", callback_data="admin_help")
            ]
        ])
        await m.reply_text(Ashu.ADMIN_START_TEXT, reply_markup=keyboard)
    else:
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("⚡ Classplus (/cp)", callback_data="cp_help"),
                InlineKeyboardButton("📑 Batch (.txt)", callback_data="batch_help")
            ],
            [
                InlineKeyboardButton("💎 My Plan (/myplan)", callback_data="my_plan"),
                InlineKeyboardButton("📖 Help & Guide", callback_data="full_help")
            ]
        ])
        await m.reply_text(Ashu.START_TEXT, reply_markup=keyboard)


@bot.on_message(filters.command(["help"]))
async def help_handler(bot: Client, m: Message):
    if is_admin(m.from_user.id):
        await m.reply_text(Ashu.ADMIN_HELP_TEXT)
    else:
        await m.reply_text(Ashu.USER_HELP_TEXT)


PW_JSON_SESSIONS = {}
_PW_ITEMS_PER_PAGE = 40


def _short_btn_label(text: str, max_len: int = 18) -> str:
    clean = re.sub(r'\s+', ' ', str(text or "")).strip()
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 1].rstrip() + "…"


def _create_pw_json_session(user_id: int, orig_msg: Message, data: dict, idx_info: dict, parsed_all: dict, subjects: list) -> str:
    """Stores analyzed PW JSON state briefly for interactive button navigation."""
    while len(PW_JSON_SESSIONS) >= 20:
        oldest_key = next(iter(PW_JSON_SESSIONS))
        PW_JSON_SESSIONS.pop(oldest_key, None)
    tok = uuid.uuid4().hex[:8]
    PW_JSON_SESSIONS[tok] = {
        "user_id": user_id,
        "orig_msg": orig_msg,
        "data": data,
        "batch_name": parsed_all.get("batch_name") or "PW_Batch",
        "batch_id": parsed_all.get("batch_id") or "",
        "token": parsed_all.get("token") or "",
        "stats": parsed_all.get("stats", {}),
        "idx_info": idx_info,
        "subjects": subjects,
        "s_page": 0,
        "t_page": 0,
        "started": False,
    }
    return tok


def _build_mode_rows(
    tok: str,
    subj_idx: int,
    topic_idx: int,
    stats: dict,
    all_label: str = "All",
    include_save: bool = False,
) -> list:
    """Shared action button rows for Batch, Subject, and Topic levels."""
    rows = [
        [
            InlineKeyboardButton(
                f"📦 {all_label} ({stats.get('total', 0)})",
                callback_data=f"pwj:{tok}:d:{subj_idx}:{topic_idx}:all",
            ),
            InlineKeyboardButton(
                f"🎬 Videos ({stats.get('videos', 0)})",
                callback_data=f"pwj:{tok}:d:{subj_idx}:{topic_idx}:videos",
            ),
        ],
        [
            InlineKeyboardButton(
                f"📄 Notes PDF ({stats.get('notes', 0)})",
                callback_data=f"pwj:{tok}:d:{subj_idx}:{topic_idx}:notes",
            ),
            InlineKeyboardButton(
                f"📝 DPP ({stats.get('dpp', 0)})",
                callback_data=f"pwj:{tok}:d:{subj_idx}:{topic_idx}:dpp",
            ),
        ],
    ]
    if include_save:
        rows.append([
            InlineKeyboardButton(
                f"📚 PDF + DPP ({stats.get('pdfs', 0)})",
                callback_data=f"pwj:{tok}:d:{subj_idx}:{topic_idx}:pdfs",
            ),
            InlineKeyboardButton("💾 Save Creds Only", callback_data=f"pwj:{tok}:save"),
        ])
    elif stats.get("pdfs", 0) > 0:
        rows.append([
            InlineKeyboardButton(
                f"📚 All PDF + DPP ({stats.get('pdfs', 0)})",
                callback_data=f"pwj:{tok}:d:{subj_idx}:{topic_idx}:pdfs",
            ),
        ])
    return rows


def _append_grid_and_pagination(
    rows: list,
    tok: str,
    entries: list,
    page: int,
    emoji: str,
    make_item_cb,
    make_page_cb,
    prefix: str = "pwj",
):
    """Appends a 2-column button grid plus optional Prev/Next navigation."""
    total_items = len(entries)
    if total_items == 0:
        return
    total_pages = max(1, (total_items + _PW_ITEMS_PER_PAGE - 1) // _PW_ITEMS_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start_i = page * _PW_ITEMS_PER_PAGE
    page_entries = entries[start_i : start_i + _PW_ITEMS_PER_PAGE]

    for i in range(0, len(page_entries), 2):
        row = []
        for entry in page_entries[i : i + 2]:
            lbl = f"{emoji} {_short_btn_label(entry['name'], 18)} ({entry['total']})"
            row.append(InlineKeyboardButton(lbl, callback_data=make_item_cb(entry, page)))
        rows.append(row)

    if total_pages > 1:
        nav_row = []
        if page > 0:
            nav_row.append(InlineKeyboardButton("⬅️ Prev", callback_data=make_page_cb(page - 1)))
        nav_row.append(InlineKeyboardButton(f"📄 {page + 1}/{total_pages}", callback_data=f"{prefix}:{tok}:noop"))
        if page + 1 < total_pages:
            nav_row.append(InlineKeyboardButton("➡️ Next", callback_data=make_page_cb(page + 1)))
        rows.append(nav_row)


def _build_pw_json_dashboard(
    tok: str,
    sess: dict,
    subject_idx: int = None,
    topic_idx: int = None,
    page: int = 0,
):
    """Builds 3-level interactive Telegram menu: Batch -> Subject (+Topics) -> Topic."""
    batch_name = html.escape(str(sess.get("batch_name") or "PW_Batch"))
    batch_id = html.escape(str(sess.get("batch_id") or ""))
    stats = sess.get("stats", {})
    idx_info = sess.get("idx_info", {})
    subjects = sess.get("subjects", [])

    if subject_idx is not None:
        sub = next((s for s in subjects if s["index"] == subject_idx), None)
        if sub is not None:
            sub_name = html.escape(str(sub["name"]))
            topics = sub.get("topics", [])

            # Level 3: Specific Topic selected inside Subject
            if topic_idx is not None:
                top = next((t for t in topics if t["index"] == topic_idx), None)
                if top is not None:
                    top_name = html.escape(str(top["name"]))
                    text = (
                        f"📂 <b>Topic Selected :</b> <code>{top_name}</code>\n"
                        f"📘 <b>Subject :</b> <code>{sub_name}</code>\n"
                        f"📚 <b>Batch :</b> <code>{batch_name}</code>\n\n"
                        f"🎬 <b>Lectures (Videos) :</b> <code>{top['videos']}</code>\n"
                        f"📄 <b>Notes PDF :</b> <code>{top['notes']}</code>\n"
                        f"📝 <b>DPP PDF :</b> <code>{top['dpp']}</code>\n"
                        f"📦 <b>Total Items :</b> <code>{top['total']}</code>\n\n"
                        f"👇 <b>Choose what to download from this Topic:</b>"
                    )
                    rows = _build_mode_rows(tok, subject_idx, topic_idx, top, all_label="Topic All")
                    t_page = sess.get("t_page", 0)
                    rows.append([
                        InlineKeyboardButton(
                            f"⬅️ {_short_btn_label(sub['name'], 14)} Topics",
                            callback_data=f"pwj:{tok}:s:{subject_idx}:{t_page}",
                        ),
                        InlineKeyboardButton("🏠 All Subjects", callback_data=f"pwj:{tok}:home"),
                        InlineKeyboardButton("❌ Cancel", callback_data=f"pwj:{tok}:cancel"),
                    ])
                    return text, InlineKeyboardMarkup(rows)

            # Level 2: Subject selected (shows Subject All/Video/PDF/DPP + Topic buttons!)
            text = (
                f"📘 <b>Subject Selected :</b> <code>{sub_name}</code>\n"
                f"📚 <b>Batch :</b> <code>{batch_name}</code>\n\n"
                f"🎬 <b>Lectures (Videos) :</b> <code>{sub['videos']}</code>\n"
                f"📄 <b>Notes PDF :</b> <code>{sub['notes']}</code>\n"
                f"📝 <b>DPP PDF :</b> <code>{sub['dpp']}</code>\n"
                f"📂 <b>Topics Found :</b> <code>{len(topics)}</code>\n"
                f"📦 <b>Total Items :</b> <code>{sub['total']}</code>\n\n"
                f"👇 <b>Download poora Subject (All / Videos / PDF / DPP) OR select a Topic below:</b>"
            )
            rows = _build_mode_rows(tok, subject_idx, -1, sub, all_label="Subject All")
            _append_grid_and_pagination(
                rows,
                tok,
                topics,
                page,
                "📂",
                lambda t, _p: f"pwj:{tok}:t:{subject_idx}:{t['index']}",
                lambda p: f"pwj:{tok}:s:{subject_idx}:{p}",
            )
            rows.append([
                InlineKeyboardButton("⬅️ All Subjects", callback_data=f"pwj:{tok}:home"),
                InlineKeyboardButton("❌ Cancel", callback_data=f"pwj:{tok}:cancel"),
            ])
            return text, InlineKeyboardMarkup(rows)

    # Level 1: Full Batch Overview + Subject Grid
    text = (
        f"📦 <b>PW Batch JSON Loaded &amp; Credentials Saved!</b>\n\n"
        f"📚 <b>Batch :</b> <code>{batch_name}</code>\n"
        f"🆔 <b>Batch ID :</b> <code>{batch_id}</code>\n"
        f"🎬 <b>Lectures (Videos) :</b> <code>{stats.get('videos', 0)}</code>\n"
        f"📄 <b>Notes PDF :</b> <code>{stats.get('notes', 0)}</code>\n"
        f"📝 <b>DPP PDF :</b> <code>{stats.get('dpp', 0)}</code>\n"
        f"📖 <b>Subjects Found :</b> <code>{len(subjects)}</code>\n"
        f"🔐 <b>Indexed Credentials :</b> <code>{idx_info.get('total_indexed', 0)} videos</code>\n\n"
        f"👇 <b>Download Full Batch (All / Videos / PDF / DPP) OR select a Subject below:</b>"
    )
    rows = _build_mode_rows(tok, -1, -1, stats, all_label="All", include_save=True)
    _append_grid_and_pagination(
        rows,
        tok,
        subjects,
        page,
        "📘",
        lambda s, _p: f"pwj:{tok}:s:{s['index']}:0",
        lambda p: f"pwj:{tok}:page:{p}",
    )
    rows.append([InlineKeyboardButton("❌ Cancel", callback_data=f"pwj:{tok}:cancel")])
    return text, InlineKeyboardMarkup(rows)


async def _launch_pw_json_download(
    bot: Client,
    orig_msg: Message,
    items: list,
    editable: Message,
    default_batch_name: str,
    default_token: str,
    topic_labels: list = None,
):
    try:
        try:
            await editable.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        await run_batch_items(
            bot,
            orig_msg,
            items,
            editable=editable,
            default_batch_name=default_batch_name,
            default_token=default_token,
            topic_labels=topic_labels,
        )
    except Exception as ex:
        logger.exception(f"PW JSON batch task error: {ex}")
        try:
            await orig_msg.reply_text(f"❌ **Batch download error:**\n`{ex}`")
        except Exception:
            pass


async def _handle_pw_json_callback(bot: Client, query: CallbackQuery):
    parts = (query.data or "").split(":")
    if len(parts) < 3:
        await query.answer("❌ Invalid action.", show_alert=True)
        return

    tok = parts[1]
    action = parts[2]
    sess = PW_JSON_SESSIONS.get(tok)
    if not sess:
        await query.answer("⚠️ Session expired! Please upload the JSON file again.", show_alert=True)
        return

    if query.from_user.id != sess["user_id"]:
        await query.answer("⛔ Yeh menu aapke liye nahi hai.", show_alert=True)
        return

    if action == "noop":
        await query.answer()

        return

    if sess.get("started"):
        await query.answer("⏳ Download is already running for this JSON!", show_alert=True)
        return

    if action == "cancel":
        PW_JSON_SESSIONS.pop(tok, None)
        await query.answer("❌ Cancelled")
        try:
            await query.message.edit_text(
                "❌ <b>Menu closed.</b>\n<i>PW JSON credentials remain saved for later use.</i>",
                parse_mode=ParseMode.HTML,
                reply_markup=None,
            )
        except Exception:
            pass
        return

    if action == "save":
        batch_name = html.escape(str(sess.get("batch_name") or "PW_Batch"))
        indexed_cnt = sess.get("idx_info", {}).get("total_indexed", 0)
        PW_JSON_SESSIONS.pop(tok, None)
        await query.answer("✅ Credentials saved!")
        try:
            await query.message.edit_text(
                f"✅ <b>PW JSON Credentials Saved Successfully!</b>\n\n"
                f"📚 <b>Batch :</b> <code>{batch_name}</code>\n"
                f"🔐 <b>Total Indexed Videos :</b> <code>{indexed_cnt}</code>\n\n"
                f"✨ <i>Now any PW `.txt` file or PW video link you send will automatically resolve via PW Play API!</i>",
                parse_mode=ParseMode.HTML,
                reply_markup=None,
            )
        except Exception:
            pass
        return

    if action in ("home", "page"):
        if action == "page" and len(parts) > 3 and parts[3].lstrip("-").isdigit():
            sess["s_page"] = int(parts[3])
        await query.answer()

        txt, markup = _build_pw_json_dashboard(tok, sess, subject_idx=None, page=sess.get("s_page", 0))
        try:
            await query.message.edit_text(txt, parse_mode=ParseMode.HTML, reply_markup=markup)
        except Exception:
            pass
        return

    if action == "s":
        subj_idx = int(parts[3]) if len(parts) > 3 and parts[3].lstrip("-").isdigit() else -1
        t_page = int(parts[4]) if len(parts) > 4 and parts[4].lstrip("-").isdigit() else 0
        sess["t_page"] = t_page
        await query.answer()

        txt, markup = _build_pw_json_dashboard(tok, sess, subject_idx=subj_idx, topic_idx=None, page=t_page)
        try:
            await query.message.edit_text(txt, parse_mode=ParseMode.HTML, reply_markup=markup)
        except Exception:
            pass
        return

    if action == "t":
        subj_idx = int(parts[3]) if len(parts) > 3 and parts[3].lstrip("-").isdigit() else -1
        topic_idx = int(parts[4]) if len(parts) > 4 and parts[4].lstrip("-").isdigit() else -1
        await query.answer()

        txt, markup = _build_pw_json_dashboard(tok, sess, subject_idx=subj_idx, topic_idx=topic_idx)
        try:
            await query.message.edit_text(txt, parse_mode=ParseMode.HTML, reply_markup=markup)
        except Exception:
            pass
        return

    if action == "d":
        subj_idx = int(parts[3]) if len(parts) > 3 and parts[3].lstrip("-").isdigit() else -1
        # Backward compatible: support d:subj:topic:mode and d:subj:mode
        if len(parts) >= 6:
            topic_idx = int(parts[4]) if parts[4].lstrip("-").isdigit() else -1
            mode = parts[5]
        else:
            topic_idx = -1
            mode = parts[4] if len(parts) > 4 else "all"
        if mode not in ("all", "videos", "pdfs", "notes", "dpp"):
            mode = "all"

        raw_data = sess.get("data")
        if not raw_data:
            await query.answer("⚠️ JSON data cleared. Re-upload file.", show_alert=True)
            return

        parsed = pw_manager.parse_pw_json_items(
            raw_data,
            mode=mode,
            subject_index=(None if subj_idx < 0 else subj_idx),
            topic_index=(None if topic_idx < 0 else topic_idx),
        )
        items = parsed.get("items", [])
        if not items:
            await query.answer(f"❌ Is selection mein koi {mode.upper()} item nahi hai!", show_alert=True)
            return

        user_id = query.from_user.id
        allowed, _, err = db.check_access(user_id)
        if not allowed:
            await query.answer("⛔ Access denied / Free limit reached!", show_alert=True)
            await sess["orig_msg"].reply_text(err)
            return

        sess["started"] = True
        sess.pop("data", None)
        await query.answer(f"🚀 {len(items)} items selected!")

        bname = sess.get("batch_name") or "PW_Batch"
        if parsed.get("selected_subject"):
            bname = f"{bname} - {parsed['selected_subject']}"
        if parsed.get("selected_topic"):
            bname = f"{bname} - {parsed['selected_topic']}"

        asyncio.create_task(
            _launch_pw_json_download(
                bot,
                sess["orig_msg"],
                items,
                query.message,
                bname,
                sess.get("token") or "",
                topic_labels=parsed.get("topic_labels"),
            )
        )
        return

    await query.answer()



TXT_BATCH_SESSIONS = {}


def _create_txt_session(user_id: int, orig_msg: Message, tree: dict) -> str:
    """Stores parsed .txt folder/topic tree briefly for interactive button navigation."""
    while len(TXT_BATCH_SESSIONS) >= 20:
        oldest_key = next(iter(TXT_BATCH_SESSIONS))
        TXT_BATCH_SESSIONS.pop(oldest_key, None)
    tok = uuid.uuid4().hex[:8]
    TXT_BATCH_SESSIONS[tok] = {
        "user_id": user_id,
        "orig_msg": orig_msg,
        "tree": tree,
        "started": False,
    }
    return tok


def _build_txt_dashboard(tok: str, sess: dict, node_id: int = 0, page: int = 0):
    """Builds interactive Telegram menu for Classplus / Batch .txt folders, topics, and All/Videos/PDFs."""
    tree = sess.get("tree", {})
    nodes = tree.get("nodes", {})
    node = nodes.get(node_id) or nodes.get(0)
    if not node:
        return "❌ <b>Empty .txt session.</b>", InlineKeyboardMarkup([])

    course_name = html.escape(str(tree.get("course_name") or "Batch_TXT"))
    child_entries = [
        {"id": cid, "name": nodes[cid]["display_name"], "total": nodes[cid]["total"]}
        for cid in node.get("children", [])
        if cid in nodes and nodes[cid]["total"] > 0
    ]

    if node["id"] == 0:
        header = (
            f"📄 <b>Batch .txt Analyzed!</b>\n\n"
            f"📚 <b>Course :</b> <code>{course_name}</code>\n"
            f"🎬 <b>Videos :</b> <code>{node['videos']}</code>\n"
            f"📄 <b>PDFs / Docs :</b> <code>{node['pdfs']}</code>\n"
        )
        if child_entries:
            header += f"📂 <b>Folders / Topics :</b> <code>{len(child_entries)}</code>\n"
        header += (
            f"📦 <b>Total Links :</b> <code>{node['total']}</code>\n\n"
            f"👇 <b>Download Full Batch (All / Videos / PDFs) OR select a Folder/Topic below:</b>"
        )
        all_lbl = f"📦 All ({node['total']})"
    else:
        _, _, breadcrumb = helper.get_txt_tree_items(tree, node_id=node["id"], mode="all")
        disp = html.escape(str(node["display_name"]))
        path_esc = html.escape(breadcrumb)
        header = (
            f"📂 <b>Selected Topic :</b> <code>{disp}</code>\n"
            f"🧭 <b>Path :</b> <code>{path_esc}</code>\n\n"
            f"🎬 <b>Videos :</b> <code>{node['videos']}</code>\n"
            f"📄 <b>PDFs / Docs :</b> <code>{node['pdfs']}</code>\n"
        )
        if child_entries:
            header += f"📂 <b>Sub-Topics :</b> <code>{len(child_entries)}</code>\n"
        header += (
            f"📦 <b>Total Items :</b> <code>{node['total']}</code>\n\n"
            f"👇 <b>Download this Topic (All / Videos / PDFs)"
            + (" OR pick a Sub-Topic below:</b>" if child_entries else ":</b>")
        )
        all_lbl = f"📦 Folder All ({node['total']})"

    rows = [
        [
            InlineKeyboardButton(all_lbl, callback_data=f"txj:{tok}:d:{node['id']}:all"),
        ],
        [
            InlineKeyboardButton(f"🎬 Videos ({node['videos']})", callback_data=f"txj:{tok}:d:{node['id']}:videos"),
            InlineKeyboardButton(f"📄 PDFs ({node['pdfs']})", callback_data=f"txj:{tok}:d:{node['id']}:pdfs"),
        ],
    ]

    if child_entries:
        emoji = "📘" if node["id"] == 0 else "📂"
        _append_grid_and_pagination(
            rows,
            tok,
            child_entries,
            page,
            emoji,
            lambda e, _p: f"txj:{tok}:n:{e['id']}:0",
            lambda p: f"txj:{tok}:n:{node['id']}:{p}",
            prefix="txj",
        )

    if node["id"] == 0:
        rows.append([InlineKeyboardButton("❌ Cancel", callback_data=f"txj:{tok}:cancel")])
    else:
        parent_id = node.get("parent_id") or 0
        nav = []
        if parent_id != 0:
            nav.append(InlineKeyboardButton("⬅️ Back", callback_data=f"txj:{tok}:n:{parent_id}:0"))
            nav.append(InlineKeyboardButton("🏠 Root", callback_data=f"txj:{tok}:n:0:0"))
        else:
            nav.append(InlineKeyboardButton("⬅️ All Topics", callback_data=f"txj:{tok}:n:0:0"))
        nav.append(InlineKeyboardButton("❌ Cancel", callback_data=f"txj:{tok}:cancel"))
        rows.append(nav)

    return header, InlineKeyboardMarkup(rows)


async def _handle_txt_callback(bot: Client, query: CallbackQuery):
    parts = (query.data or "").split(":")
    if len(parts) < 3:
        await query.answer("❌ Invalid action.", show_alert=True)
        return

    tok = parts[1]
    action = parts[2]
    sess = TXT_BATCH_SESSIONS.get(tok)
    if not sess:
        await query.answer("⚠️ Session expired! Please resend the .txt file.", show_alert=True)
        return

    if query.from_user.id != sess["user_id"]:
        await query.answer("⛔ Yeh menu aapke liye nahi hai.", show_alert=True)
        return

    if action == "noop":
        await query.answer()

        return

    if sess.get("started"):
        await query.answer("⏳ Download is already running for this .txt!", show_alert=True)
        return

    if action == "cancel":
        TXT_BATCH_SESSIONS.pop(tok, None)
        await query.answer("❌ Cancelled")
        try:
            await query.message.edit_text(
                "❌ <b>.txt Menu closed.</b>",
                parse_mode=ParseMode.HTML,
                reply_markup=None,
            )
        except Exception:
            pass
        return

    if action == "n":
        nid = int(parts[3]) if len(parts) > 3 and parts[3].lstrip("-").isdigit() else 0
        page = int(parts[4]) if len(parts) > 4 and parts[4].lstrip("-").isdigit() else 0
        await query.answer()

        txt, markup = _build_txt_dashboard(tok, sess, node_id=nid, page=page)
        try:
            await query.message.edit_text(txt, parse_mode=ParseMode.HTML, reply_markup=markup)
        except Exception:
            pass
        return

    if action == "d":
        nid = int(parts[3]) if len(parts) > 3 and parts[3].lstrip("-").isdigit() else 0
        mode = parts[4] if len(parts) > 4 else "all"
        if mode not in ("all", "videos", "pdfs"):
            mode = "all"

        tree = sess.get("tree")
        if not tree:
            await query.answer("⚠️ .txt data cleared. Please resend file.", show_alert=True)
            return

        items, _, batch_label = helper.get_txt_tree_items(tree, node_id=nid, mode=mode)
        topic_labels = helper.get_txt_tree_topics(tree, node_id=nid, mode=mode)
        if not items:
            await query.answer(f"❌ Is selection mein koi {mode.upper()} item nahi hai!", show_alert=True)
            return

        user_id = query.from_user.id
        allowed, _, err = db.check_access(user_id)
        if not allowed:
            await query.answer("⛔ Access denied / Free limit reached!", show_alert=True)
            await sess["orig_msg"].reply_text(err)
            return

        sess["started"] = True
        sess.pop("tree", None)
        await query.answer(f"🚀 {len(items)} items selected!")

        asyncio.create_task(
            _launch_pw_json_download(
                bot,
                sess["orig_msg"],
                items,
                query.message,
                batch_label,
                "",
                topic_labels=topic_labels,
            )
        )
        return

    await query.answer()



PWW_SESSIONS = {}


def _create_pww_session(user_id: int, orig_msg: Message) -> str:
    """Stores interactive /pww browser state briefly for inline button navigation."""
    while len(PWW_SESSIONS) >= 20:
        oldest_key = next(iter(PWW_SESSIONS))
        PWW_SESSIONS.pop(oldest_key, None)
    tok = uuid.uuid4().hex[:8]
    PWW_SESSIONS[tok] = {
        "user_id": user_id,
        "orig_msg": orig_msg,
        "view": "home",
        "batches": [],
        "batch_tab": "enrolled",
        "batch_page": 1,
        "has_next_batch": False,
        "search_query": "",
        "cur_batch": None,
        "subjects": [],
        "s_page": 0,
        "cur_subject": None,
        "topics": [],
        "t_page": 0,
        "cur_topic": None,
        "busy": False,
        "started": False,
    }
    return tok


def _build_pww_dashboard(tok: str, sess: dict):
    """Builds interactive Telegram message text & buttons for /pww portal views."""
    user_id = sess["user_id"]
    st = pww_sarkari.get_pww_token_status(user_id)
    view = sess.get("view", "home")

    if view == "auth_menu":
        text = (
            "🔐 <b>PWW Portal Login (`pww.sarkarkiiresult.online`)</b>\n\n"
            "Apna account connect karne ke liye method chunein:\n"
            "• <b>Access Token:</b> Browser ka `accessToken` (`eyJ...`) paste karein\n"
            "• <b>Mobile + OTP:</b> 10-digit mobile number + SMS/WhatsApp OTP se login karein"
        )
        rows = [
            [
                InlineKeyboardButton("🔑 Paste accessToken", callback_data=f"pww:{tok}:auth_tok"),
                InlineKeyboardButton("📱 Mobile + OTP", callback_data=f"pww:{tok}:auth_otp"),
            ],
            [
                InlineKeyboardButton("⬅️ Back", callback_data=f"pww:{tok}:home"),
                InlineKeyboardButton("❌ Cancel", callback_data=f"pww:{tok}:cancel"),
            ],
        ]
        return text, InlineKeyboardMarkup(rows)

    if view == "batches":
        batches = sess.get("batches", [])
        tab = sess.get("batch_tab", "enrolled")
        page = sess.get("batch_page", 1)
        if tab == "enrolled":
            hdr = "⭐ <b>My Enrolled Batches</b>"
        elif tab == "search":
            hdr = f"🔍 <b>Search:</b> <code>{html.escape(sess.get('search_query', ''))}</code> (Page {page})"
        else:
            hdr = f"🌐 <b>All Batches</b> (Page {page})"
        text = f"{hdr}\n📚 <b>Showing:</b> <code>{len(batches)}</code> batches\n\n👇 <b>Select a Batch:</b>"
        rows = []
        for idx, b in enumerate(batches[:25]):
            lbl = f"📚 {_short_btn_label(b['name'], 32)}"
            rows.append([InlineKeyboardButton(lbl, callback_data=f"pww:{tok}:b:{idx}")])
        if tab in ("all", "search"):
            nav = []
            if page > 1:
                nav.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"pww:{tok}:tab:{tab}:{page - 1}"))
            nav.append(InlineKeyboardButton(f"📄 Page {page}", callback_data=f"pww:{tok}:noop"))
            if sess.get("has_next_batch"):
                nav.append(InlineKeyboardButton("➡️ Next", callback_data=f"pww:{tok}:tab:{tab}:{page + 1}"))
            rows.append(nav)
        rows.append([
            InlineKeyboardButton("🔍 Search", callback_data=f"pww:{tok}:search"),
            InlineKeyboardButton("🏠 Home", callback_data=f"pww:{tok}:home"),
            InlineKeyboardButton("❌ Cancel", callback_data=f"pww:{tok}:cancel"),
        ])
        return text, InlineKeyboardMarkup(rows)

    if view == "subjects":
        cur_b = sess.get("cur_batch") or {}
        subjs = sess.get("subjects", [])
        s_page = sess.get("s_page", 0)
        bname = html.escape(str(cur_b.get("name") or "Batch"))
        text = (
            f"📚 <b>Batch :</b> <code>{bname}</code>\n"
            f"🆔 <b>ID :</b> <code>{html.escape(str(cur_b.get('id') or ''))}</code>\n"
            f"📖 <b>Subjects Found :</b> <code>{len(subjs)}</code>\n\n"
            f"👇 <b>Select a Subject:</b>"
        )
        entries = [
            {"index": idx, "name": s["name"], "total": s.get("lecture_count", 0)}
            for idx, s in enumerate(subjs)
        ]
        rows = []
        _append_grid_and_pagination(
            rows,
            tok,
            entries,
            s_page,
            "📘",
            lambda e, _p: f"pww:{tok}:s:{e['index']}:0",
            lambda p: f"pww:{tok}:sp:{p}",
            prefix="pww",
        )
        tab = sess.get("batch_tab", "enrolled")
        page = sess.get("batch_page", 1)
        rows.append([
            InlineKeyboardButton("⬅️ Batches", callback_data=f"pww:{tok}:tab:{tab}:{page}"),
            InlineKeyboardButton("🏠 Home", callback_data=f"pww:{tok}:home"),
            InlineKeyboardButton("❌ Cancel", callback_data=f"pww:{tok}:cancel"),
        ])
        return text, InlineKeyboardMarkup(rows)

    if view == "topics":
        cur_b = sess.get("cur_batch") or {}
        cur_s = sess.get("cur_subject") or {}
        topics = sess.get("topics", [])
        t_page = sess.get("t_page", 0)
        bname = html.escape(str(cur_b.get("name") or "Batch"))
        sname = html.escape(str(cur_s.get("name") or "Subject"))
        text = (
            f"📘 <b>Subject :</b> <code>{sname}</code>\n"
            f"📚 <b>Batch :</b> <code>{bname}</code>\n"
            f"📂 <b>Topics Found :</b> <code>{len(topics)}</code>\n\n"
            f"👇 <b>Download poora Subject OR niche se koi Topic chunein:</b>"
        )
        rows = [
            [
                InlineKeyboardButton("📦 Subject All", callback_data=f"pww:{tok}:dl:all"),
                InlineKeyboardButton("🎬 Videos", callback_data=f"pww:{tok}:dl:videos"),
            ],
            [
                InlineKeyboardButton("📄 Notes PDF", callback_data=f"pww:{tok}:dl:notes"),
                InlineKeyboardButton("📝 DPP PDF", callback_data=f"pww:{tok}:dl:dpp"),
            ],
            [
                InlineKeyboardButton("🎥 DPP Videos", callback_data=f"pww:{tok}:dl:dpp_videos"),
                InlineKeyboardButton("📤 Export Subject .txt", callback_data=f"pww:{tok}:txt"),
            ],
        ]
        entries = [
            {"index": idx, "name": t["name"], "total": t.get("total", 0)}
            for idx, t in enumerate(topics)
        ]
        _append_grid_and_pagination(
            rows,
            tok,
            entries,
            t_page,
            "📂",
            lambda e, _p: f"pww:{tok}:t:{e['index']}",
            lambda p: f"pww:{tok}:tp:{p}",
            prefix="pww",
        )
        rows.append([
            InlineKeyboardButton("⬅️ Subjects", callback_data=f"pww:{tok}:subjects"),
            InlineKeyboardButton("🏠 Home", callback_data=f"pww:{tok}:home"),
            InlineKeyboardButton("❌ Cancel", callback_data=f"pww:{tok}:cancel"),
        ])
        return text, InlineKeyboardMarkup(rows)

    if view == "topic_detail":
        cur_b = sess.get("cur_batch") or {}
        cur_s = sess.get("cur_subject") or {}
        cur_t = sess.get("cur_topic") or {}
        bname = html.escape(str(cur_b.get("name") or "Batch"))
        sname = html.escape(str(cur_s.get("name") or "Subject"))
        tname = html.escape(str(cur_t.get("name") or "Topic"))
        text = (
            f"📂 <b>Topic Selected :</b> <code>{tname}</code>\n"
            f"📘 <b>Subject :</b> <code>{sname}</code>\n"
            f"📚 <b>Batch :</b> <code>{bname}</code>\n\n"
            f"🎬 <b>Videos :</b> <code>{cur_t.get('videos', 0)}</code>\n"
            f"📄 <b>Notes PDF :</b> <code>{cur_t.get('notes', 0)}</code>\n"
            f"🧩 <b>Exercises/DPP :</b> <code>{cur_t.get('exercises', 0)}</code>\n\n"
            f"👇 <b>Choose what to download or export from this Topic:</b>"
        )
        rows = [
            [
                InlineKeyboardButton("📦 Topic All", callback_data=f"pww:{tok}:dl:all"),
                InlineKeyboardButton(f"🎬 Videos ({cur_t.get('videos', 0)})", callback_data=f"pww:{tok}:dl:videos"),
            ],
            [
                InlineKeyboardButton(f"📄 Notes PDF ({cur_t.get('notes', 0)})", callback_data=f"pww:{tok}:dl:notes"),
                InlineKeyboardButton("📝 DPP PDF", callback_data=f"pww:{tok}:dl:dpp"),
            ],
            [
                InlineKeyboardButton("🎥 DPP Videos", callback_data=f"pww:{tok}:dl:dpp_videos"),
                InlineKeyboardButton("📤 Export Topic .txt", callback_data=f"pww:{tok}:txt"),
            ],
            [
                InlineKeyboardButton("⬅️ Topics", callback_data=f"pww:{tok}:topics"),
                InlineKeyboardButton("🏠 Subjects", callback_data=f"pww:{tok}:subjects"),
                InlineKeyboardButton("❌ Cancel", callback_data=f"pww:{tok}:cancel"),
            ],
        ]
        return text, InlineKeyboardMarkup(rows)

    # Default: home view
    if st.get("exists"):
        name_esc = html.escape(str(st.get("name") or "User"))
        exp_esc = html.escape(str(st.get("exp_str") or ""))
        status_block = (
            f"✅ <b>Logged In :</b> <code>{name_esc}</code>\n"
            f"⏳ <b>Token Expiry :</b> <code>{exp_esc}</code>"
        )
        if st.get("expired"):
            status_block += " ⚠️ <i>(Expired — update token!)</i>"
        rows = [
            [
                InlineKeyboardButton("⭐ Enrolled Batches", callback_data=f"pww:{tok}:tab:enrolled:1"),
                InlineKeyboardButton("🌐 All Batches", callback_data=f"pww:{tok}:tab:all:1"),
            ],
            [
                InlineKeyboardButton("🔍 Search Batch", callback_data=f"pww:{tok}:search"),
                InlineKeyboardButton("🔑 Update Token / OTP", callback_data=f"pww:{tok}:auth"),
            ],
            [
                InlineKeyboardButton("🗑️ Logout", callback_data=f"pww:{tok}:logout"),
                InlineKeyboardButton("❌ Cancel", callback_data=f"pww:{tok}:cancel"),
            ],
        ]
    else:
        status_block = "❌ <b>Not Logged In</b>\n<i>Login karke batches, subjects, topics & videos access karein.</i>"
        rows = [
            [
                InlineKeyboardButton("🔑 Paste accessToken", callback_data=f"pww:{tok}:auth_tok"),
                InlineKeyboardButton("📱 Mobile + OTP Login", callback_data=f"pww:{tok}:auth_otp"),
            ],
            [InlineKeyboardButton("❌ Cancel", callback_data=f"pww:{tok}:cancel")],
        ]

    text = (
        f"🌐 <b>PWW Portal Explorer</b> (<code>pww.sarkarkiiresult.online</code>)\n\n"
        f"{status_block}\n\n"
        f"💡 <i>Aap direct `/watch?...` ya `/study/batches/...` link bhi bhej sakte hain!</i>"
    )
    return text, InlineKeyboardMarkup(rows)


async def _edit_pww_view(editable: Message, tok: str, sess: dict):
    txt, markup = _build_pww_dashboard(tok, sess)
    try:
        await editable.edit_text(txt, parse_mode=ParseMode.HTML, reply_markup=markup)
    except Exception:
        pass


async def _run_pww_token_prompt(bot: Client, query: CallbackQuery, tok: str, sess: dict):
    user_id = sess["user_id"]
    editable = query.message
    sess["busy"] = True
    try:
        await editable.edit_text(
            "🔑 <b>Paste your `accessToken`</b> (`eyJ...`) from <code>pww.sarkarkiiresult.online</code>:\n\n"
            "*(Send `/cancel` to go back)*",
            parse_mode=ParseMode.HTML,
            reply_markup=None,
        )
        msg: Message = await bot.listen(editable.chat.id)
        raw_tok = (msg.text or "").strip()
        try:
            await msg.delete(True)
        except Exception:
            pass
        if raw_tok.lower() in ("/cancel", "cancel", "no"):
            sess["view"] = "home"
            await _edit_pww_view(editable, tok, sess)
            return
        await editable.edit_text("🔄 <b>Verifying accessToken...</b>", parse_mode=ParseMode.HTML)
        loop = asyncio.get_event_loop()
        chk = await loop.run_in_executor(None, pww_sarkari.verify_pww_token, raw_tok)
        if not chk.get("success"):
            sess["view"] = "home"
            await editable.edit_text(
                f"❌ <b>Token Invalid/Expired:</b> <code>{html.escape(str(chk.get('error', '')))}</code>",
                parse_mode=ParseMode.HTML,
            )
            await asyncio.sleep(2)
            await _edit_pww_view(editable, tok, sess)
            return
        await loop.run_in_executor(None, pww_sarkari.save_pww_token, user_id, raw_tok, chk.get("user"))
        sess["view"] = "home"
        await _edit_pww_view(editable, tok, sess)
    except Exception as exc:
        logger.warning(f"PWW token prompt error: {exc}")
        sess["view"] = "home"
        await _edit_pww_view(editable, tok, sess)
    finally:
        sess["busy"] = False


async def _run_pww_otp_prompt(bot: Client, query: CallbackQuery, tok: str, sess: dict):
    user_id = sess["user_id"]
    editable = query.message
    sess["busy"] = True
    loop = asyncio.get_event_loop()
    try:
        await editable.edit_text(
            "📱 <b>Send your 10-digit Mobile Number</b> registered on PW / AS Multiverse:\n"
            "*(WhatsApp OTP ke liye number ke aage `wa ` likhein, e.g. `wa 9876543210`, ya cancel ke liye `/cancel`)*",
            parse_mode=ParseMode.HTML,
            reply_markup=None,
        )
        m_mob: Message = await bot.listen(editable.chat.id)
        mob_txt = (m_mob.text or "").strip()
        try:
            await m_mob.delete(True)
        except Exception:
            pass
        if mob_txt.lower() in ("/cancel", "cancel", "no"):
            sess["view"] = "home"
            await _edit_pww_view(editable, tok, sess)
            return
        sms_type = 1 if mob_txt.lower().startswith("wa") else 0
        await editable.edit_text("📨 <b>Sending OTP...</b>", parse_mode=ParseMode.HTML)
        otp_req = await loop.run_in_executor(None, pww_sarkari.send_pww_otp, mob_txt, sms_type)
        if not otp_req.get("success"):
            await editable.edit_text(
                f"❌ <b>OTP Failed:</b> <code>{html.escape(str(otp_req.get('error', '')))}</code>",
                parse_mode=ParseMode.HTML,
            )
            await asyncio.sleep(2)
            sess["view"] = "home"
            await _edit_pww_view(editable, tok, sess)
            return

        await editable.edit_text(
            f"🔢 <b>OTP sent to <code>{otp_req['mobile']}</code>!</b>\nSend the 4-digit OTP (or `/cancel`):",
            parse_mode=ParseMode.HTML,
        )
        m_otp: Message = await bot.listen(editable.chat.id)
        otp_txt = (m_otp.text or "").strip()
        try:
            await m_otp.delete(True)
        except Exception:
            pass
        if otp_txt.lower() in ("/cancel", "cancel"):
            sess["view"] = "home"
            await _edit_pww_view(editable, tok, sess)
            return

        ver = await loop.run_in_executor(None, pww_sarkari.verify_pww_otp, user_id, otp_req["mobile"], otp_txt)
        if not ver.get("success"):
            await editable.edit_text(
                f"❌ <b>OTP Verification Failed:</b> <code>{html.escape(str(ver.get('error', '')))}</code>",
                parse_mode=ParseMode.HTML,
            )
            await asyncio.sleep(2)
        sess["view"] = "home"
        await _edit_pww_view(editable, tok, sess)
    except Exception as exc:
        logger.warning(f"PWW OTP login error: {exc}")
        sess["view"] = "home"
        await _edit_pww_view(editable, tok, sess)
    finally:
        sess["busy"] = False


async def _run_pww_search_prompt(bot: Client, query: CallbackQuery, tok: str, sess: dict):
    user_id = sess["user_id"]
    editable = query.message
    sess["busy"] = True
    loop = asyncio.get_event_loop()
    try:
        await editable.edit_text(
            "🔍 <b>Send Batch Name to Search</b> (e.g. `Arjuna`, `Lakshya`, `NIMCET`, `GATE`):\n"
            "*(Send `/cancel` to go back)*",
            parse_mode=ParseMode.HTML,
            reply_markup=None,
        )
        m_q: Message = await bot.listen(editable.chat.id)
        q_txt = (m_q.text or "").strip()
        try:
            await m_q.delete(True)
        except Exception:
            pass
        if q_txt.lower() in ("/cancel", "cancel"):
            sess["view"] = "home"
            await _edit_pww_view(editable, tok, sess)
            return

        token_val = pww_sarkari.get_pww_token(user_id)
        res = await loop.run_in_executor(None, pww_sarkari.fetch_pww_batches, token_val, 1, q_txt)
        if not res.get("success") or not res.get("batches"):
            await editable.edit_text(
                f"❌ <b>No batches found for</b> <code>{html.escape(q_txt)}</code>.",
                parse_mode=ParseMode.HTML,
            )
            await asyncio.sleep(2)
            sess["view"] = "home"
            await _edit_pww_view(editable, tok, sess)
            return

        sess["batches"] = res["batches"]
        sess["batch_tab"] = "search"
        sess["search_query"] = q_txt
        sess["batch_page"] = 1
        sess["has_next_batch"] = res.get("has_next", False)
        sess["view"] = "batches"
        await _edit_pww_view(editable, tok, sess)
    except Exception as exc:
        logger.warning(f"PWW search prompt error: {exc}")
        sess["view"] = "home"
        await _edit_pww_view(editable, tok, sess)
    finally:
        sess["busy"] = False


async def _run_pww_fetch_and_action(bot: Client, query: CallbackQuery, tok: str, sess: dict, action: str, mode: str = "all"):
    user_id = sess["user_id"]
    editable = query.message
    sess["busy"] = True
    loop = asyncio.get_event_loop()
    try:
        token_val = pww_sarkari.get_pww_token(user_id)
        cur_b = sess.get("cur_batch") or {}
        cur_s = sess.get("cur_subject") or {}
        cur_t = sess.get("cur_topic")
        bid = cur_b.get("id", "")
        bname = cur_b.get("name", "PW_Batch")
        sid = cur_s.get("id", "")
        sname = cur_s.get("name", "Subject")
        tid = cur_t["id"] if (cur_t and sess.get("view") == "topic_detail") else "all"
        tname = cur_t["name"] if (cur_t and sess.get("view") == "topic_detail") else ""

        if action == "txt":
            await editable.edit_text("⏳ <b>Extracting items &amp; building `.txt` file...</b>", parse_mode=ParseMode.HTML, reply_markup=None)
            txt_content, counts = await loop.run_in_executor(
                None, pww_sarkari.build_pww_txt_export, token_val, bid, bname, sid, sname, tid, tname
            )
            if counts.get("total", 0) == 0:
                await editable.edit_text("❌ <b>No downloadable items found for `.txt` export!</b>", parse_mode=ParseMode.HTML)
                await asyncio.sleep(2)
                await _edit_pww_view(editable, tok, sess)
                return

            safe_base = re.sub(r'[\\/*?:"<>| ]+', '_', f"{bname}_{tname or sname}").strip("_")[:60] or "pww_batch"
            out_txt = f"{safe_base}.txt"
            with open(out_txt, "w", encoding="utf-8") as f:
                f.write(txt_content)
            try:
                cap = (
                    f"📄 <b>PWW Portal Batch Extracted!</b>\n\n"
                    f"📚 <b>Batch :</b> <code>{html.escape(bname)}</code>\n"
                    f"📘 <b>Subject :</b> <code>{html.escape(sname)}</code>\n"
                    + (f"📂 <b>Topic :</b> <code>{html.escape(tname)}</code>\n" if tname else "")
                    + f"🎬 <b>Videos :</b> <code>{counts['videos']}</code> | 📄 <b>PDFs :</b> <code>{counts['pdfs']}</code>\n\n"
                    f"💡 <i>Is file ko bot mein bhej kar folder/topic-wise download kar sakte hain!</i>"
                )
                await bot.send_document(chat_id=editable.chat.id, document=out_txt, caption=cap, parse_mode=ParseMode.HTML)
            finally:
                if os.path.isfile(out_txt):
                    os.remove(out_txt)
            await _edit_pww_view(editable, tok, sess)
            return

        await editable.edit_text(
            f"⏳ <b>Fetching {html.escape(mode.upper())} links &amp; resolving PDFs...</b>",
            parse_mode=ParseMode.HTML,
            reply_markup=None,
        )
        res = await loop.run_in_executor(None, pww_sarkari.fetch_pww_topic_items, token_val, bid, sid, tid, mode)
        items = res.get("items", [])
        if not items:
            await editable.edit_text(f"❌ <b>No {html.escape(mode.upper())} items found here!</b>", parse_mode=ParseMode.HTML)
            await asyncio.sleep(2)
            await _edit_pww_view(editable, tok, sess)
            return

        allowed, _, err = db.check_access(user_id)
        if not allowed:
            await sess["orig_msg"].reply_text(err)
            await _edit_pww_view(editable, tok, sess)
            return

        sess["started"] = True
        full_bname = f"{bname} - {sname}" + (f" - {tname}" if tname else "")
        await run_batch_items(
            bot,
            sess["orig_msg"],
            items,
            editable=editable,
            default_batch_name=full_bname,
            default_token=token_val,
        )
    except Exception as exc:
        logger.exception(f"PWW download/export error: {exc}")
        try:
            await sess["orig_msg"].reply_text(f"❌ **PWW error:**\n`{exc}`")
        except Exception:
            pass
    finally:
        sess["busy"] = False


async def _open_pww_portal(bot: Client, m: Message, initial_batch_id: str = ""):
    user_id = m.from_user.id
    tok = _create_pww_session(user_id, m)
    sess = PWW_SESSIONS[tok]

    if initial_batch_id:
        token_val = pww_sarkari.get_pww_token(user_id)
        if token_val:
            status_msg = await m.reply_text("🔄 **Loading PWW Batch subjects...**")
            loop = asyncio.get_event_loop()
            res = await loop.run_in_executor(None, pww_sarkari.fetch_pww_subjects, token_val, initial_batch_id)
            if res.get("success") and res.get("subjects"):
                sess["cur_batch"] = {"id": initial_batch_id, "name": res["batch_name"]}
                sess["subjects"] = res["subjects"]
                sess["view"] = "subjects"
                await _edit_pww_view(status_msg, tok, sess)
                return
            await status_msg.delete(True)

    txt, markup = _build_pww_dashboard(tok, sess)
    await m.reply_text(txt, parse_mode=ParseMode.HTML, reply_markup=markup)


async def _handle_pww_callback(bot: Client, query: CallbackQuery):
    parts = (query.data or "").split(":")
    if len(parts) < 3:
        await query.answer("❌ Invalid action.", show_alert=True)
        return

    tok = parts[1]
    action = parts[2]
    sess = PWW_SESSIONS.get(tok)
    if not sess:
        await query.answer("⚠️ Session expired! Run /pww again.", show_alert=True)
        return

    if query.from_user.id != sess["user_id"]:
        await query.answer("⛔ Yeh menu aapke liye nahi hai.", show_alert=True)
        return

    if action == "noop":
        await query.answer()

        return

    if sess.get("started"):
        await query.answer("⏳ Download already started for this session!", show_alert=True)
        return

    if sess.get("busy"):
        await query.answer("⏳ Please finish or /cancel the active prompt first.", show_alert=True)
        return

    user_id = sess["user_id"]
    loop = asyncio.get_event_loop()

    if action == "cancel":
        PWW_SESSIONS.pop(tok, None)
        await query.answer("❌ Closed")
        try:
            await query.message.edit_text("❌ <b>PWW Portal Menu closed.</b>", parse_mode=ParseMode.HTML, reply_markup=None)
        except Exception:
            pass
        return

    if action == "logout":
        await loop.run_in_executor(None, pww_sarkari.clear_pww_token, user_id)
        sess["view"] = "home"
        await query.answer("🗑️ Logged out")
        await _edit_pww_view(query.message, tok, sess)
        return

    if action == "home":
        sess["view"] = "home"
        await query.answer()

        await _edit_pww_view(query.message, tok, sess)
        return

    if action == "auth":
        sess["view"] = "auth_menu"
        await query.answer()

        await _edit_pww_view(query.message, tok, sess)
        return

    if action == "auth_tok":
        await query.answer()

        asyncio.create_task(_run_pww_token_prompt(bot, query, tok, sess))
        return

    if action == "auth_otp":
        await query.answer()

        asyncio.create_task(_run_pww_otp_prompt(bot, query, tok, sess))
        return

    if action == "search":
        await query.answer()

        asyncio.create_task(_run_pww_search_prompt(bot, query, tok, sess))
        return

    token_val = pww_sarkari.get_pww_token(user_id)
    if not token_val:
        sess["view"] = "auth_menu"
        await query.answer("⚠️ Please login / set token first.", show_alert=True)
        await _edit_pww_view(query.message, tok, sess)
        return

    if action == "tab":
        tab = parts[3] if len(parts) > 3 else "enrolled"
        page = int(parts[4]) if len(parts) > 4 and parts[4].lstrip("-").isdigit() else 1
        await query.answer("🔄 Loading batches...")
        if tab == "enrolled":
            ver = await loop.run_in_executor(None, pww_sarkari.verify_pww_token, token_val)
            if not ver.get("success"):
                await query.answer(f"❌ {ver.get('error', 'Auth error')}", show_alert=True)
                return
            batches = ver.get("enrolled", [])
            if not batches:
                # Fallback to All Batches if user hasn't enrolled in any batch yet
                res = await loop.run_in_executor(None, pww_sarkari.fetch_pww_batches, token_val, 1, "")
                sess["batches"] = res.get("batches", [])
                sess["batch_tab"] = "all"
                sess["batch_page"] = 1
                sess["has_next_batch"] = res.get("has_next", False)
            else:
                sess["batches"] = batches
                sess["batch_tab"] = "enrolled"
                sess["batch_page"] = 1
                sess["has_next_batch"] = False
        else:
            q_str = sess.get("search_query", "") if tab == "search" else ""
            res = await loop.run_in_executor(None, pww_sarkari.fetch_pww_batches, token_val, page, q_str)
            if not res.get("success"):
                await query.answer(f"❌ {res.get('error', 'Failed')}", show_alert=True)
                return
            sess["batches"] = res.get("batches", [])
            sess["batch_tab"] = tab
            sess["batch_page"] = page
            sess["has_next_batch"] = res.get("has_next", False)
        sess["view"] = "batches"
        await _edit_pww_view(query.message, tok, sess)
        return

    if action == "b":
        b_idx = int(parts[3]) if len(parts) > 3 and parts[3].lstrip("-").isdigit() else 0
        batches = sess.get("batches", [])
        if b_idx < 0 or b_idx >= len(batches):
            await query.answer("❌ Batch not found.", show_alert=True)
            return
        cur_b = batches[b_idx]
        await query.answer("🔄 Loading subjects...")
        res = await loop.run_in_executor(None, pww_sarkari.fetch_pww_subjects, token_val, cur_b["id"])
        if not res.get("success"):
            await query.answer(f"❌ {res.get('error', 'Failed loading subjects')}", show_alert=True)
            return
        sess["cur_batch"] = cur_b
        sess["subjects"] = res.get("subjects", [])
        sess["s_page"] = 0
        sess["view"] = "subjects"
        await _edit_pww_view(query.message, tok, sess)
        return

    if action == "subjects":
        sess["view"] = "subjects"
        await query.answer()

        await _edit_pww_view(query.message, tok, sess)
        return

    if action == "sp":
        sess["s_page"] = int(parts[3]) if len(parts) > 3 and parts[3].lstrip("-").isdigit() else 0
        sess["view"] = "subjects"
        await query.answer()

        await _edit_pww_view(query.message, tok, sess)
        return

    if action == "s":
        s_idx = int(parts[3]) if len(parts) > 3 and parts[3].lstrip("-").isdigit() else 0
        t_page = int(parts[4]) if len(parts) > 4 and parts[4].lstrip("-").isdigit() else 0
        subjs = sess.get("subjects", [])
        if s_idx < 0 or s_idx >= len(subjs):
            await query.answer("❌ Subject not found.", show_alert=True)
            return
        cur_s = subjs[s_idx]
        cur_b = sess.get("cur_batch") or {}
        await query.answer("🔄 Loading topics...")
        res = await loop.run_in_executor(None, pww_sarkari.fetch_pww_topics, token_val, cur_b.get("id", ""), cur_s["id"])
        if not res.get("success"):
            await query.answer(f"❌ {res.get('error', 'Failed loading topics')}", show_alert=True)
            return
        sess["cur_subject"] = cur_s
        sess["topics"] = res.get("topics", [])
        sess["t_page"] = t_page
        sess["cur_topic"] = None
        sess["view"] = "topics"
        await _edit_pww_view(query.message, tok, sess)
        return

    if action == "topics":
        sess["cur_topic"] = None
        sess["view"] = "topics"
        await query.answer()

        await _edit_pww_view(query.message, tok, sess)
        return

    if action == "tp":
        sess["t_page"] = int(parts[3]) if len(parts) > 3 and parts[3].lstrip("-").isdigit() else 0
        sess["view"] = "topics"
        await query.answer()

        await _edit_pww_view(query.message, tok, sess)
        return

    if action == "t":
        t_idx = int(parts[3]) if len(parts) > 3 and parts[3].lstrip("-").isdigit() else 0
        topics = sess.get("topics", [])
        if t_idx < 0 or t_idx >= len(topics):
            await query.answer("❌ Topic not found.", show_alert=True)
            return
        sess["cur_topic"] = topics[t_idx]
        sess["view"] = "topic_detail"
        await query.answer()

        await _edit_pww_view(query.message, tok, sess)
        return

    if action in ("dl", "txt"):
        mode = parts[3] if (action == "dl" and len(parts) > 3) else "all"
        await query.answer("🚀 Processing...")
        asyncio.create_task(_run_pww_fetch_and_action(bot, query, tok, sess, action, mode=mode))
        return

    await query.answer()



APC_SESSIONS = {}
_APC_LIST_PER_PAGE = 12


def _create_apc_session(user_id: int, orig_msg: Message) -> str:
    """Stores interactive /apnacollege portal browser state briefly for inline navigation."""
    while len(APC_SESSIONS) >= 20:
        oldest_key = next(iter(APC_SESSIONS))
        APC_SESSIONS.pop(oldest_key, None)
    tok = uuid.uuid4().hex[:8]
    APC_SESSIONS[tok] = {
        "user_id": user_id,
        "orig_msg": orig_msg,
        "view": "home",
        "prev_view": "home",
        "categories": [],
        "cur_cat": None,
        "cat_items": [],
        "c_page": 0,
        "search_query": "",
        "search_items": [],
        "cur_bundle": None,
        "bundle_courses": [],
        "b_page": 0,
        "cur_course": None,
        "course_origin": "home",
        "t_page": 0,
        "cur_section_idx": -1,
        "busy": False,
        "started": False,
    }
    return tok


def _append_apc_list_rows(rows: list, tok: str, items: list, page: int, item_cmd: str, page_cmd: str):
    """Appends paginated single-column bundle/course buttons cleanly within Telegram's 64-byte callback limit."""
    total = len(items)
    if total == 0:
        return
    total_pages = max(1, (total + _APC_LIST_PER_PAGE - 1) // _APC_LIST_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start_i = page * _APC_LIST_PER_PAGE
    for idx in range(start_i, min(total, start_i + _APC_LIST_PER_PAGE)):
        it = items[idx]
        icon = "📦" if it.get("kind") == "bundle" else "📘"
        lbl = f"{icon} {_short_btn_label(it.get('title', 'Item'), 36)}"
        rows.append([InlineKeyboardButton(lbl, callback_data=f"apc:{tok}:{item_cmd}:{idx}")])
    if total_pages > 1:
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"apc:{tok}:{page_cmd}:{page - 1}"))
        nav.append(InlineKeyboardButton(f"📄 {page + 1}/{total_pages}", callback_data=f"apc:{tok}:noop"))
        if page + 1 < total_pages:
            nav.append(InlineKeyboardButton("➡️ Next", callback_data=f"apc:{tok}:{page_cmd}:{page + 1}"))
        rows.append(nav)


def _build_apc_dl_rows(tok: str, scope: str, total_cnt: int, vid_cnt: int, yt_cnt: int) -> list:
    """Builds Download + Export .txt action buttons for Bundle, Course, or Topic views."""
    all_lbl = f"📦 {scope.title()} All ({total_cnt})"
    rows = [[InlineKeyboardButton(all_lbl, callback_data=f"apc:{tok}:dl:{scope}:all")]]
    if yt_cnt > 0 and vid_cnt > 0:
        rows.append([
            InlineKeyboardButton(f"🎬 HLS Videos ({vid_cnt})", callback_data=f"apc:{tok}:dl:{scope}:videos"),
            InlineKeyboardButton(f"▶️ YouTube ({yt_cnt})", callback_data=f"apc:{tok}:dl:{scope}:youtube"),
        ])
    rows.append([InlineKeyboardButton("📤 Export Batch .txt", callback_data=f"apc:{tok}:txt:{scope}")])
    return rows


def _build_apc_dashboard(tok: str, sess: dict):
    """Builds interactive Telegram inline menu for pwnexus.eu.cc/apna-college."""
    view = sess.get("view", "home")

    if view == "category":
        cat = sess.get("cur_cat") or {}
        cat_items = sess.get("cat_items", [])
        cname = html.escape(str(cat.get("name") or cat.get("slug") or "Category"))
        sub_txt = html.escape(str(cat.get("subtitle") or ""))
        text = (
            f"🎓 <b>Apna College — {cname}</b>\n"
            + (f"<i>{sub_txt}</i>\n" if sub_txt else "")
            + f"📊 <b>Available Items :</b> <code>{len(cat_items)}</code>\n\n"
            + "👇 <b>Select a Bundle or Course:</b>"
        )
        rows = []
        _append_apc_list_rows(rows, tok, cat_items, sess.get("c_page", 0), "ci", "cp")
        rows.append([
            InlineKeyboardButton("⬅️ Categories", callback_data=f"apc:{tok}:home"),
            InlineKeyboardButton("🔍 Search", callback_data=f"apc:{tok}:search"),
            InlineKeyboardButton("❌ Cancel", callback_data=f"apc:{tok}:cancel"),
        ])
        return text, InlineKeyboardMarkup(rows)

    if view == "search":
        q_esc = html.escape(str(sess.get("search_query") or ""))
        matches = sess.get("search_items", [])
        text = (
            f"🔍 <b>Apna College Search:</b> <code>{q_esc}</code>\n"
            f"📊 <b>Found :</b> <code>{len(matches)}</code> matches\n\n"
            "👇 <b>Select a Bundle or Course:</b>"
        )
        rows = []
        _append_apc_list_rows(rows, tok, matches, sess.get("c_page", 0), "si", "sp")
        rows.append([
            InlineKeyboardButton("🔍 Search Again", callback_data=f"apc:{tok}:search"),
            InlineKeyboardButton("🏠 Home", callback_data=f"apc:{tok}:home"),
            InlineKeyboardButton("❌ Cancel", callback_data=f"apc:{tok}:cancel"),
        ])
        return text, InlineKeyboardMarkup(rows)

    if view == "bundle":
        bundle = sess.get("cur_bundle") or {}
        bcourses = sess.get("bundle_courses", [])
        btitle = html.escape(str(bundle.get("title") or bundle.get("slug") or "Bundle"))
        text = (
            f"📦 <b>Apna College Bundle :</b> <code>{btitle}</code>\n"
            f"📚 <b>Courses Included :</b> <code>{len(bcourses)}</code>\n\n"
            f"👇 <b>Poora Bundle download/export karein OR niche se specific Course chunein:</b>"
        )
        rows = [
            [
                InlineKeyboardButton("📦 Bundle All (Download)", callback_data=f"apc:{tok}:dl:bundle:all"),
                InlineKeyboardButton("📤 Export Bundle .txt", callback_data=f"apc:{tok}:txt:bundle"),
            ]
        ]
        _append_apc_list_rows(rows, tok, bcourses, sess.get("b_page", 0), "bc", "bp")
        back_cb = f"apc:{tok}:cat_cur" if sess.get("prev_view") == "category" else (
            f"apc:{tok}:search_cur" if sess.get("prev_view") == "search" else f"apc:{tok}:home"
        )
        rows.append([
            InlineKeyboardButton("⬅️ Back", callback_data=back_cb),
            InlineKeyboardButton("🏠 Home", callback_data=f"apc:{tok}:home"),
            InlineKeyboardButton("❌ Cancel", callback_data=f"apc:{tok}:cancel"),
        ])
        return text, InlineKeyboardMarkup(rows)

    if view == "course":
        course = sess.get("cur_course") or {}
        sections = course.get("sections", [])
        t_page = sess.get("t_page", 0)
        ctitle = html.escape(str(course.get("title") or "Course"))
        cdesc = html.escape(str(course.get("description") or ""))
        vid_cnt = course.get("total_videos", 0)
        yt_cnt = course.get("total_youtube", 0)
        tot_cnt = course.get("total_items", 0)

        text = f"📘 <b>Course :</b> <code>{ctitle}</code>\n"
        if cdesc:
            text += f"ℹ️ <i>{cdesc}</i>\n"
        text += (
            f"\n🎬 <b>HLS Videos :</b> <code>{vid_cnt}</code>\n"
            + (f"▶️ <b>YouTube :</b> <code>{yt_cnt}</code>\n" if yt_cnt else "")
            + f"📂 <b>Topics / Sections :</b> <code>{len(sections)}</code>\n"
            f"📦 <b>Total Lectures :</b> <code>{tot_cnt}</code>\n\n"
            f"👇 <b>Poora Course download/export karein OR niche se Topic chunein:</b>"
        )
        rows = _build_apc_dl_rows(tok, "course", tot_cnt, vid_cnt, yt_cnt)
        sec_entries = [
            {"index": s["index"], "name": s["title"], "total": s.get("total", 0)}
            for s in sections
        ]
        _append_grid_and_pagination(
            rows,
            tok,
            sec_entries,
            t_page,
            "📂",
            lambda s, _p: f"apc:{tok}:t:{s['index']}",
            lambda p: f"apc:{tok}:tp:{p}",
            prefix="apc",
        )
        origin = sess.get("course_origin", "home")
        back_cb = (
            f"apc:{tok}:bundle_cur" if origin == "bundle"
            else f"apc:{tok}:cat_cur" if origin == "category"
            else f"apc:{tok}:search_cur" if origin == "search"
            else f"apc:{tok}:home"
        )
        rows.append([
            InlineKeyboardButton("⬅️ Back", callback_data=back_cb),
            InlineKeyboardButton("🏠 Home", callback_data=f"apc:{tok}:home"),
            InlineKeyboardButton("❌ Cancel", callback_data=f"apc:{tok}:cancel"),
        ])
        return text, InlineKeyboardMarkup(rows)

    if view == "topic":
        course = sess.get("cur_course") or {}
        sections = course.get("sections", [])
        s_idx = sess.get("cur_section_idx", 0)
        sec = next((s for s in sections if s["index"] == s_idx), None)
        if sec is None:
            return "❌ <b>Topic not found.</b>", InlineKeyboardMarkup([
                [InlineKeyboardButton("⬅️ Back", callback_data=f"apc:{tok}:course_cur")]
            ])
        ctitle = html.escape(str(course.get("title") or "Course"))
        stitle = html.escape(str(sec.get("title") or "Topic"))
        preview_lines = "\n".join(
            f"  {i + 1}. <code>{html.escape(it['title'])}</code>"
            for i, it in enumerate(sec.get("items", [])[:6])
        )
        extra_cnt = max(0, len(sec.get("items", [])) - 6)
        if extra_cnt:
            preview_lines += f"\n  <i>...aur {extra_cnt} lectures</i>"

        text = (
            f"📂 <b>Topic Selected :</b> <code>{stitle}</code>\n"
            f"📘 <b>Course :</b> <code>{ctitle}</code>\n\n"
            f"🎬 <b>HLS Videos :</b> <code>{sec.get('videos', 0)}</code>\n"
            + (f"▶️ <b>YouTube :</b> <code>{sec.get('youtube', 0)}</code>\n" if sec.get("youtube") else "")
            + f"📦 <b>Total Lectures :</b> <code>{sec.get('total', 0)}</code>\n\n"
            + (f"📝 <b>Preview :</b>\n{preview_lines}\n\n" if preview_lines else "")
            + "👇 <b>Choose what to download or export from this Topic:</b>"
        )
        rows = _build_apc_dl_rows(
            tok, "topic", sec.get("total", 0), sec.get("videos", 0), sec.get("youtube", 0)
        )
        rows.append([
            InlineKeyboardButton("⬅️ Topics", callback_data=f"apc:{tok}:course_cur"),
            InlineKeyboardButton("🏠 Home", callback_data=f"apc:{tok}:home"),
            InlineKeyboardButton("❌ Cancel", callback_data=f"apc:{tok}:cancel"),
        ])
        return text, InlineKeyboardMarkup(rows)

    if view == "pdfs":
        text = (
            "📄 <b>Apna College CS Subject PDFs (Live)</b>\n\n"
            "ℹ️ <i>Note: <code>pwnexus / coursaa-seven</code> par courses mein sirf Videos hain (0 PDFs). "
            "Niche diye gaye 5 verified CS Subject PDFs directly download kar sakte hain:</i>"
        )
        rows = [[InlineKeyboardButton("📚 Download All 5 PDFs", callback_data=f"apc:{tok}:dl_pdfs")]]
        for idx, (ptitle, _) in enumerate(apna_college.SUBJECT_NOTE_PDFS):
            rows.append([InlineKeyboardButton(f"📄 {_short_btn_label(ptitle, 34)}", callback_data=f"apc:{tok}:pdf:{idx}")])
        rows.append([
            InlineKeyboardButton("🏠 Home", callback_data=f"apc:{tok}:home"),
            InlineKeyboardButton("❌ Cancel", callback_data=f"apc:{tok}:cancel"),
        ])
        return text, InlineKeyboardMarkup(rows)

    # Default: home categories view
    cats = sess.get("categories", [])
    text = (
        "🎓 <b>Apna College Explorer</b> (<code>pwnexus.eu.cc/apna-college</code>)\n\n"
        f"📂 <b>Categories Available :</b> <code>{len(cats)}</code>\n"
        f"📄 <b>CS Subject PDFs :</b> <code>{len(apna_college.SUBJECT_NOTE_PDFS)}</code>\n"
        "<i>Courses mein video lectures hain; subject notes ke liye niche CS PDFs (5) button use karein.</i>\n\n"
        "👇 <b>Category chunein ya Search karein:</b>"
    )
    rows = []
    for i in range(0, len(cats), 2):
        row = []
        for idx in range(i, min(len(cats), i + 2)):
            c = cats[idx]
            row.append(InlineKeyboardButton(
                f"📂 {_short_btn_label(c['name'], 18)}",
                callback_data=f"apc:{tok}:cat:{idx}",
            ))
        rows.append(row)
    rows.append([
        InlineKeyboardButton("🔍 Search Batch/Course", callback_data=f"apc:{tok}:search"),
        InlineKeyboardButton("📄 CS PDFs (5)", callback_data=f"apc:{tok}:pdfs"),
    ])
    rows.append([InlineKeyboardButton("❌ Cancel", callback_data=f"apc:{tok}:cancel")])
    return text, InlineKeyboardMarkup(rows)


async def _edit_apc_view(editable: Message, tok: str, sess: dict):
    txt, markup = _build_apc_dashboard(tok, sess)
    try:
        await editable.edit_text(txt, parse_mode=ParseMode.HTML, reply_markup=markup)
    except Exception:
        pass


async def _run_apc_search_prompt(bot: Client, query: CallbackQuery, tok: str, sess: dict):
    editable = query.message
    sess["busy"] = True
    loop = asyncio.get_event_loop()
    try:
        await editable.edit_text(
            "🔍 <b>Send Apna College Batch / Course Name to Search</b>\n"
            "(e.g. `Sigma`, `Delta`, `Alpha`, `Prime`, `Aptitude`, `C++`, `Java`)\n\n"
            "*(Send `/cancel` to go back)*",
            parse_mode=ParseMode.HTML,
            reply_markup=None,
        )
        m_q: Message = await bot.listen(editable.chat.id)
        q_txt = (m_q.text or "").strip()
        try:
            await m_q.delete(True)
        except Exception:
            pass
        if q_txt.lower() in ("/cancel", "cancel"):
            sess["view"] = "home"
            await _edit_apc_view(editable, tok, sess)
            return

        await editable.edit_text(
            f"⏳ <b>Searching</b> <code>{html.escape(q_txt)}</code>...",
            parse_mode=ParseMode.HTML,
        )
        res = await loop.run_in_executor(None, apna_college.search_catalog, q_txt)
        if not res.get("success") or not res.get("items"):
            await editable.edit_text(
                f"❌ <b>No batches found for</b> <code>{html.escape(q_txt)}</code>.",
                parse_mode=ParseMode.HTML,
            )
            await asyncio.sleep(2)
            sess["view"] = "home"
            await _edit_apc_view(editable, tok, sess)
            return

        sess["search_query"] = q_txt
        sess["search_items"] = res["items"]
        sess["c_page"] = 0
        sess["view"] = "search"
        await _edit_apc_view(editable, tok, sess)
    except Exception as exc:
        logger.warning(f"Apna College search error: {exc}")
        sess["view"] = "home"
        await _edit_apc_view(editable, tok, sess)
    finally:
        sess["busy"] = False


async def _open_apc_item(editable: Message, tok: str, sess: dict, item: dict, origin: str):
    """Loads either a Bundle or a Course from an item dict into session state."""
    loop = asyncio.get_event_loop()
    kind = item.get("kind")
    slug = item.get("slug", "")
    sess["busy"] = True
    try:
        label = "Bundle" if kind == "bundle" else "Course Syllabus"
        await editable.edit_text(f"⏳ <b>Loading {label}...</b>", parse_mode=ParseMode.HTML, reply_markup=None)
        if kind == "bundle":
            res = await loop.run_in_executor(None, apna_college.fetch_bundle_courses, slug)
            if not res.get("success") or not res.get("courses"):
                await editable.edit_text(
                    f"❌ <b>{html.escape(str(res.get('error', 'Bundle empty')))}</b>",
                    parse_mode=ParseMode.HTML,
                )
                await asyncio.sleep(2)
                await _edit_apc_view(editable, tok, sess)
                return
            sess["prev_view"] = origin
            sess["cur_bundle"] = {"slug": slug, "title": res.get("bundle_title") or item.get("title") or slug}
            sess["bundle_courses"] = res["courses"]
            sess["b_page"] = 0
            sess["view"] = "bundle"
            await _edit_apc_view(editable, tok, sess)
            return

        res = await loop.run_in_executor(None, apna_college.fetch_course_detail, slug)
        if not res.get("success"):
            await editable.edit_text(
                f"❌ <b>{html.escape(str(res.get('error', 'Course load failed')))}</b>",
                parse_mode=ParseMode.HTML,
            )
            await asyncio.sleep(2)
            await _edit_apc_view(editable, tok, sess)
            return
        sess["course_origin"] = origin
        sess["cur_course"] = res["course"]
        sess["t_page"] = 0
        sess["cur_section_idx"] = -1
        sess["view"] = "course"
        await _edit_apc_view(editable, tok, sess)
    finally:
        sess["busy"] = False


async def _run_apc_action(
    bot: Client,
    query: CallbackQuery,
    tok: str,
    sess: dict,
    action: str,
    scope: str,
    mode: str = "all",
):
    user_id = sess["user_id"]
    editable = query.message
    sess["busy"] = True
    loop = asyncio.get_event_loop()
    try:
        course = sess.get("cur_course") or {}
        bundle = sess.get("cur_bundle") or {}

        if action == "txt":
            await editable.edit_text(
                "⏳ <b>Building Apna College `.txt` file...</b>",
                parse_mode=ParseMode.HTML,
                reply_markup=None,
            )
            if scope == "bundle":
                txt_content, counts = await loop.run_in_executor(
                    None, apna_college.build_bundle_txt_export, bundle.get("slug", ""), "all"
                )
                title_for_file = bundle.get("title") or "ApnaCollege_Bundle"
                label_line = f"📦 <b>Bundle :</b> <code>{html.escape(title_for_file)}</code>"
            elif scope == "topic":
                sec_idx = sess.get("cur_section_idx", 0)
                sec = next((s for s in course.get("sections", []) if s["index"] == sec_idx), None)
                sec_title = sec["title"] if sec else "Topic"
                txt_content, counts = apna_college.build_course_txt_export(course, section_index=sec_idx, mode="all")
                title_for_file = f"{course.get('title', 'Course')}_{sec_title}"
                label_line = (
                    f"📘 <b>Course :</b> <code>{html.escape(course.get('title', ''))}</code>\n"
                    f"📂 <b>Topic :</b> <code>{html.escape(sec_title)}</code>"
                )
            else:
                txt_content, counts = apna_college.build_course_txt_export(course, section_index=-1, mode="all")
                title_for_file = course.get("title") or "ApnaCollege_Course"
                label_line = f"📘 <b>Course :</b> <code>{html.escape(title_for_file)}</code>"

            if counts.get("total", 0) == 0 or not txt_content:
                await editable.edit_text("❌ <b>No downloadable items found for `.txt`!</b>", parse_mode=ParseMode.HTML)
                await asyncio.sleep(2)
                await _edit_apc_view(editable, tok, sess)
                return

            safe_base = re.sub(r'[\\/*?:"<>| ]+', '_', title_for_file).strip("_")[:60] or "apna_college"
            out_txt = f"{safe_base}.txt"
            with open(out_txt, "w", encoding="utf-8") as f:
                f.write(txt_content)
            try:
                cap = (
                    f"📄 <b>Apna College Batch Extracted!</b>\n\n"
                    f"{label_line}\n"
                    f"🎬 <b>Lectures :</b> <code>{counts['videos']}</code>"
                    + (f" | 📄 <b>PDFs :</b> <code>{counts['pdfs']}</code>" if counts.get("pdfs") else "")
                    + "\n\n💡 <i>Is file ko bot mein bhej kar folder/topic-wise bhi download kar sakte hain!</i>"
                )
                await bot.send_document(chat_id=editable.chat.id, document=out_txt, caption=cap, parse_mode=ParseMode.HTML)
            finally:
                if os.path.isfile(out_txt):
                    os.remove(out_txt)
            await _edit_apc_view(editable, tok, sess)
            return

        # Direct Download action via shared run_batch_items (channel select + resume + beautiful captions + error alerts)
        apc_topics = None
        if action == "dl_pdfs":
            items = list(apna_college.SUBJECT_NOTE_PDFS)
            apc_topics = ["CS Subject Notes PDF"] * len(items)
            default_bname = "Apna College CS Subject Notes"
        elif action == "pdf":
            idx = int(scope) if str(scope).isdigit() else -1
            if idx < 0 or idx >= len(apna_college.SUBJECT_NOTE_PDFS):
                await _edit_apc_view(editable, tok, sess)
                return
            items = [apna_college.SUBJECT_NOTE_PDFS[idx]]
            apc_topics = ["CS Subject Notes PDF"]
            default_bname = "Apna College CS Subject Notes"
        elif scope == "bundle":
            await editable.edit_text(
                "⏳ <b>Collecting all courses inside Bundle...</b>",
                parse_mode=ParseMode.HTML,
                reply_markup=None,
            )
            agg = await loop.run_in_executor(None, apna_college.collect_bundle_items, bundle.get("slug", ""), mode)
            items = agg.get("items", []) if agg.get("success") else []
            if agg.get("success"):
                apc_topics = []
                for c_obj in agg.get("courses", []):
                    for sec_t in apna_college.collect_course_topics(c_obj, section_index=-1, mode=mode):
                        apc_topics.append(f"{c_obj.get('title', 'Course')} - {sec_t}"[:120])
            default_bname = bundle.get("title") or "Apna College Bundle"
        elif scope == "topic":
            sec_idx = sess.get("cur_section_idx", 0)
            sec = next((s for s in course.get("sections", []) if s["index"] == sec_idx), None)
            items = apna_college.collect_course_items(course, section_index=sec_idx, mode=mode)
            apc_topics = apna_college.collect_course_topics(course, section_index=sec_idx, mode=mode)
            default_bname = f"{course.get('title', 'Apna College')} - {sec['title'] if sec else 'Topic'}"
        else:
            items = apna_college.collect_course_items(course, section_index=-1, mode=mode)
            apc_topics = apna_college.collect_course_topics(course, section_index=-1, mode=mode)
            default_bname = course.get("title") or "Apna College Course"

        if not items:
            await editable.edit_text("❌ <b>No items found in this selection!</b>", parse_mode=ParseMode.HTML)
            await asyncio.sleep(2)
            await _edit_apc_view(editable, tok, sess)
            return

        allowed, _, err = db.check_access(user_id)
        if not allowed:
            await sess["orig_msg"].reply_text(err)
            await _edit_apc_view(editable, tok, sess)
            return

        sess["started"] = True
        await run_batch_items(
            bot,
            sess["orig_msg"],
            items,
            editable=editable,
            default_batch_name=default_bname,
            default_token="__SKIP_TOKEN__",
            topic_labels=apc_topics,
        )
    except Exception as exc:
        logger.exception(f"Apna College action error: {exc}")
        try:
            await sess["orig_msg"].reply_text(f"❌ **Apna College error:**\n`{exc}`")
        except Exception:
            pass
    finally:
        sess["busy"] = False


async def _open_apna_portal(bot: Client, m: Message, url: str = ""):
    user_id = m.from_user.id
    tok = _create_apc_session(user_id, m)
    sess = APC_SESSIONS[tok]

    status_msg = await m.reply_text("🎓 **Loading Apna College Portal...**")
    loop = asyncio.get_event_loop()
    cats_res = await loop.run_in_executor(None, apna_college.fetch_categories)
    sess["categories"] = cats_res.get("categories", [])

    parsed = apna_college.parse_apna_url(url) if url else {"kind": "home", "slug": ""}
    kind = parsed.get("kind")
    slug = parsed.get("slug", "")

    if kind == "category" and slug:
        res = await loop.run_in_executor(None, apna_college.fetch_category_items, slug)
        if res.get("success"):
            sess["cur_cat"] = {"slug": slug, "name": res.get("category_name") or slug, "subtitle": ""}
            sess["cat_items"] = res.get("items", [])
            sess["view"] = "category"
            await _edit_apc_view(status_msg, tok, sess)
            return
    elif kind == "bundle" and slug:
        await _open_apc_item(status_msg, tok, sess, {"kind": "bundle", "slug": slug, "title": slug}, "home")
        return
    elif kind == "course" and slug:
        await _open_apc_item(status_msg, tok, sess, {"kind": "course", "slug": slug, "title": slug}, "home")
        return

    sess["view"] = "home"
    await _edit_apc_view(status_msg, tok, sess)


async def _handle_apc_callback(bot: Client, query: CallbackQuery):
    parts = (query.data or "").split(":")
    if len(parts) < 3:
        await query.answer("❌ Invalid action.", show_alert=True)
        return

    tok, action = parts[1], parts[2]
    sess = APC_SESSIONS.get(tok)
    if not sess:
        await query.answer("⚠️ Session expired! Run /apnacollege again.", show_alert=True)
        return
    if query.from_user.id != sess["user_id"]:
        await query.answer("⛔ Yeh menu aapke liye nahi hai.", show_alert=True)
        return
    if action == "noop":
        await query.answer()

        return
    if sess.get("started"):
        await query.answer("⏳ Download already running for this session!", show_alert=True)
        return
    if action == "cancel":
        APC_SESSIONS.pop(tok, None)
        await query.answer("❌ Closed")
        try:
            await query.message.edit_text("❌ <b>Apna College Menu closed.</b>", parse_mode=ParseMode.HTML, reply_markup=None)
        except Exception:
            pass
        return
    if sess.get("busy"):
        await query.answer("⏳ Wait, loading in progress...", show_alert=True)
        return

    loop = asyncio.get_event_loop()

    if action == "home":
        await query.answer()

        sess["view"] = "home"
        await _edit_apc_view(query.message, tok, sess)
        return

    if action == "pdfs":
        await query.answer()

        sess["view"] = "pdfs"
        await _edit_apc_view(query.message, tok, sess)
        return

    if action == "search":
        await query.answer()

        asyncio.create_task(_run_apc_search_prompt(bot, query, tok, sess))
        return

    if action == "cat":
        idx = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else -1
        cats = sess.get("categories", [])
        if idx < 0 or idx >= len(cats):
            await query.answer("❌ Category not found.", show_alert=True)
            return
        cat = cats[idx]
        await query.answer()

        sess["busy"] = True
        try:
            await query.message.edit_text(
                f"⏳ <b>Loading {html.escape(cat['name'])}...</b>",
                parse_mode=ParseMode.HTML,
                reply_markup=None,
            )
            res = await loop.run_in_executor(None, apna_college.fetch_category_items, cat["slug"])
            if not res.get("success") or not res.get("items"):
                await query.message.edit_text(
                    f"❌ <b>{html.escape(str(res.get('error', 'No courses found in this category.')))}</b>",
                    parse_mode=ParseMode.HTML,
                )
                await asyncio.sleep(2)
                sess["view"] = "home"
                await _edit_apc_view(query.message, tok, sess)
                return
            sess["cur_cat"] = cat
            sess["cat_items"] = res["items"]
            sess["c_page"] = 0
            sess["view"] = "category"
            await _edit_apc_view(query.message, tok, sess)
        finally:
            sess["busy"] = False
        return

    if action in ("cp", "sp", "bp", "tp"):
        page = int(parts[3]) if len(parts) > 3 and parts[3].lstrip("-").isdigit() else 0
        await query.answer()

        key = "c_page" if action in ("cp", "sp") else ("b_page" if action == "bp" else "t_page")
        sess[key] = max(0, page)
        await _edit_apc_view(query.message, tok, sess)
        return

    if action in ("cat_cur", "search_cur", "bundle_cur", "course_cur"):
        await query.answer()

        sess["view"] = {
            "cat_cur": "category",
            "search_cur": "search",
            "bundle_cur": "bundle",
            "course_cur": "course",
        }[action]
        await _edit_apc_view(query.message, tok, sess)
        return

    if action in ("ci", "si", "bc"):
        idx = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else -1
        pool_key = "cat_items" if action == "ci" else ("search_items" if action == "si" else "bundle_courses")
        origin = "category" if action == "ci" else ("search" if action == "si" else "bundle")
        pool = sess.get(pool_key, [])
        if idx < 0 or idx >= len(pool):
            await query.answer("❌ Item not found.", show_alert=True)
            return
        await query.answer()

        asyncio.create_task(_open_apc_item(query.message, tok, sess, pool[idx], origin))
        return

    if action == "t":
        idx = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else -1
        sections = (sess.get("cur_course") or {}).get("sections", [])
        if idx < 0 or idx >= len(sections):
            await query.answer("❌ Topic not found.", show_alert=True)
            return
        sess["cur_section_idx"] = sections[idx]["index"]
        sess["view"] = "topic"
        await query.answer()

        await _edit_apc_view(query.message, tok, sess)
        return

    if action in ("dl", "txt", "dl_pdfs", "pdf"):
        scope = parts[3] if len(parts) > 3 else "course"
        mode = parts[4] if len(parts) > 4 else "all"
        await query.answer("🚀 Processing...")
        asyncio.create_task(_run_apc_action(bot, query, tok, sess, action, scope, mode))
        return

    await query.answer()



AP2_SESSIONS = {}
_AP2_LIST_PER_PAGE = 12


def _create_ap2_session(user_id: int, orig_msg: Message) -> str:
    """Stores interactive /apna2 (delta-verse.xyz/apnacollege) browser state cleanly."""
    while len(AP2_SESSIONS) >= 20:
        oldest_key = next(iter(AP2_SESSIONS))
        AP2_SESSIONS.pop(oldest_key, None)
    tok = uuid.uuid4().hex[:8]
    AP2_SESSIONS[tok] = {
        "user_id": user_id,
        "orig_msg": orig_msg,
        "view": "home",
        "all_batches": [],
        "list_batches": [],
        "series_key": "all",
        "search_query": "",
        "b_page": 0,
        "cur_batch": None,
        "p_page": 0,
        "cur_part_idx": 0,
        "batch_origin": "home",
        "busy": False,
        "started": False,
    }
    return tok


def _build_ap2_dashboard(tok: str, sess: dict):
    """Builds interactive Telegram inline menu for Apna 2 (delta-verse.xyz/apnacollege)."""
    view = sess.get("view", "home")

    if view == "batches":
        lst = sess.get("list_batches", [])
        page = sess.get("b_page", 0)
        q_str = sess.get("search_query", "")
        s_key = sess.get("series_key", "all")
        if q_str:
            hdr = f"🔍 <b>Apna 2 Search :</b> <code>{html.escape(q_str)}</code>"
        else:
            s_name = next((lbl for k, lbl in apna2.SERIES_FILTERS if k == s_key), "Batches")
            hdr = f"🎓 <b>Apna 2 — {html.escape(s_name)}</b>"
        text = f"{hdr}\n📚 <b>Found :</b> <code>{len(lst)}</code> batches\n\n👇 <b>Select a Batch:</b>"

        total = len(lst)
        total_pages = max(1, (total + _AP2_LIST_PER_PAGE - 1) // _AP2_LIST_PER_PAGE)
        page = max(0, min(page, total_pages - 1))
        start_i = page * _AP2_LIST_PER_PAGE
        rows = []
        for idx in range(start_i, min(total, start_i + _AP2_LIST_PER_PAGE)):
            b = lst[idx]
            lbl = f"📘 {_short_btn_label(b['name'], 28)} ({b.get('videoCount', 0)})"
            rows.append([InlineKeyboardButton(lbl, callback_data=f"ap2:{tok}:b:{idx}")])
        if total_pages > 1:
            nav = []
            if page > 0:
                nav.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"ap2:{tok}:bp:{page - 1}"))
            nav.append(InlineKeyboardButton(f"📄 {page + 1}/{total_pages}", callback_data=f"ap2:{tok}:noop"))
            if page + 1 < total_pages:
                nav.append(InlineKeyboardButton("➡️ Next", callback_data=f"ap2:{tok}:bp:{page + 1}"))
            rows.append(nav)
        rows.append([
            InlineKeyboardButton("🔍 Search", callback_data=f"ap2:{tok}:search"),
            InlineKeyboardButton("🏠 Home", callback_data=f"ap2:{tok}:home"),
            InlineKeyboardButton("❌ Cancel", callback_data=f"ap2:{tok}:cancel"),
        ])
        return text, InlineKeyboardMarkup(rows)

    if view == "batch":
        batch = sess.get("cur_batch") or {}
        parts = batch.get("parts", [])
        bname = html.escape(str(batch.get("name") or "Batch"))
        tot_v = batch.get("total_videos", 0)
        raw_notes = batch.get("raw_note_count", 0)
        note_line = (
            f"\nℹ️ <i>Mirror ke LearnWorlds notes (`{raw_notes}`) upstream par expired hain (`400`), lekin CS Subject PDFs (5) &amp; sabhi Lectures live hain.</i>"
            if raw_notes else ""
        )
        text = (
            f"📘 <b>Apna 2 Batch :</b> <code>{bname}</code>\n"
            f"🆔 <b>ID :</b> <code>{html.escape(str(batch.get('id') or ''))}</code>\n\n"
            f"🎬 <b>Live Lectures (HLS) :</b> <code>{tot_v}</code>\n"
            f"📂 <b>Parts (100 each) :</b> <code>{len(parts)}</code>\n"
            f"📄 <b>CS Subject PDFs :</b> <code>{len(apna2.SUBJECT_NOTE_PDFS)}</code>"
            f"{note_line}\n\n"
            f"👇 <b>Poora Batch download/export karein OR niche se Part chunein:</b>"
        )
        rows = [
            [
                InlineKeyboardButton(f"🎬 All Lectures ({tot_v})", callback_data=f"ap2:{tok}:dl:-1:0"),
                InlineKeyboardButton("📦 Lectures + CS PDFs", callback_data=f"ap2:{tok}:dl:-1:1"),
            ],
            [
                InlineKeyboardButton("📤 Export Batch .txt", callback_data=f"ap2:{tok}:txt:-1"),
                InlineKeyboardButton("📄 CS PDFs Only (5)", callback_data=f"ap2:{tok}:pdfs"),
            ],
        ]
        _append_grid_and_pagination(
            rows,
            tok,
            parts,
            sess.get("p_page", 0),
            "📂",
            lambda p, _pg: f"ap2:{tok}:p:{p['index']}",
            lambda pg: f"ap2:{tok}:pp:{pg}",
            prefix="ap2",
        )
        back_cb = f"ap2:{tok}:batches_cur" if sess.get("batch_origin") == "batches" else f"ap2:{tok}:home"
        rows.append([
            InlineKeyboardButton("⬅️ Back", callback_data=back_cb),
            InlineKeyboardButton("🏠 Home", callback_data=f"ap2:{tok}:home"),
            InlineKeyboardButton("❌ Cancel", callback_data=f"ap2:{tok}:cancel"),
        ])
        return text, InlineKeyboardMarkup(rows)

    if view == "part":
        batch = sess.get("cur_batch") or {}
        parts = batch.get("parts", [])
        p_idx = sess.get("cur_part_idx", 0)
        part = next((p for p in parts if p["index"] == p_idx), None)
        if part is None:
            return "❌ <b>Part not found.</b>", InlineKeyboardMarkup([
                [InlineKeyboardButton("⬅️ Back", callback_data=f"ap2:{tok}:b_cur")]
            ])
        preview_lines = "\n".join(
            f"  {part['start'] + i}. <code>{html.escape(it['title'])}</code>"
            for i, it in enumerate(part.get("items", [])[:6])
        )
        extra = max(0, len(part.get("items", [])) - 6)
        if extra:
            preview_lines += f"\n  <i>...aur {extra} lectures</i>"
        text = (
            f"📂 <b>Selected Range :</b> <code>{html.escape(part['name'])}</code>\n"
            f"📘 <b>Batch :</b> <code>{html.escape(str(batch.get('name') or ''))}</code>\n"
            f"🎬 <b>Lectures :</b> <code>{part.get('total', 0)}</code>\n\n"
            + (f"📝 <b>Preview :</b>\n{preview_lines}\n\n" if preview_lines else "")
            + "👇 <b>Download ya Export karein:</b>"
        )
        rows = [
            [
                InlineKeyboardButton(f"🎬 Download {part['name']}", callback_data=f"ap2:{tok}:dl:{p_idx}:0"),
            ],
            [
                InlineKeyboardButton("📤 Export Part .txt", callback_data=f"ap2:{tok}:txt:{p_idx}"),
            ],
            [
                InlineKeyboardButton("⬅️ Batch", callback_data=f"ap2:{tok}:b_cur"),
                InlineKeyboardButton("🏠 Home", callback_data=f"ap2:{tok}:home"),
                InlineKeyboardButton("❌ Cancel", callback_data=f"ap2:{tok}:cancel"),
            ],
        ]
        return text, InlineKeyboardMarkup(rows)

    if view == "pdfs":
        text = (
            "📄 <b>Apna College CS Subject PDFs (Live)</b>\n\n"
            "👇 <b>Sabhi 5 PDFs ya koi ek select karke download karein:</b>"
        )
        rows = [[InlineKeyboardButton("📚 Download All 5 PDFs", callback_data=f"ap2:{tok}:dl_pdfs")]]
        for idx, (ptitle, _) in enumerate(apna2.SUBJECT_NOTE_PDFS):
            rows.append([InlineKeyboardButton(f"📄 {_short_btn_label(ptitle, 34)}", callback_data=f"ap2:{tok}:pdf:{idx}")])
        back_cb = f"ap2:{tok}:b_cur" if sess.get("cur_batch") else f"ap2:{tok}:home"
        rows.append([
            InlineKeyboardButton("⬅️ Back", callback_data=back_cb),
            InlineKeyboardButton("🏠 Home", callback_data=f"ap2:{tok}:home"),
            InlineKeyboardButton("❌ Cancel", callback_data=f"ap2:{tok}:cancel"),
        ])
        return text, InlineKeyboardMarkup(rows)

    # Default: home view
    all_b = sess.get("all_batches", [])
    tot_vids = sum(b.get("videoCount", 0) for b in all_b)
    text = (
        "🎓 <b>Apna 2 Explorer</b> (<code>delta-verse.xyz/apnacollege</code>)\n\n"
        f"📚 <b>Batches Available :</b> <code>{len(all_b)}</code>\n"
        f"🎬 <b>Total Live Lectures :</b> <code>{tot_vids:,}</code>\n"
        f"📄 <b>CS Subject PDFs :</b> <code>{len(apna2.SUBJECT_NOTE_PDFS)}</code>\n"
        "<i>Sigma 11/12, Sigma Prime 1/2, Delta 5-9, Alpha 2-5, Alpha Plus 1-7 &amp; Prime 1/2 sabhi listed hain.</i>\n\n"
        "👇 <b>Series chunein ya Search karein:</b>"
    )
    rows = []
    for i in range(0, len(apna2.SERIES_FILTERS), 2):
        row = []
        for skey, slabel in apna2.SERIES_FILTERS[i : i + 2]:
            cnt = len(apna2.filter_batches_by_series(all_b, skey))
            row.append(InlineKeyboardButton(
                f"📂 {_short_btn_label(slabel, 16)} ({cnt})",
                callback_data=f"ap2:{tok}:sr:{skey}",
            ))
        rows.append(row)
    rows.append([
        InlineKeyboardButton("🔍 Search Batch", callback_data=f"ap2:{tok}:search"),
        InlineKeyboardButton("📄 CS PDFs (5)", callback_data=f"ap2:{tok}:pdfs"),
    ])
    rows.append([InlineKeyboardButton("❌ Cancel", callback_data=f"ap2:{tok}:cancel")])
    return text, InlineKeyboardMarkup(rows)


async def _edit_ap2_view(editable: Message, tok: str, sess: dict):
    txt, markup = _build_ap2_dashboard(tok, sess)
    try:
        await editable.edit_text(txt, parse_mode=ParseMode.HTML, reply_markup=markup)
    except Exception:
        pass


async def _run_ap2_search_prompt(bot: Client, query: CallbackQuery, tok: str, sess: dict):
    editable = query.message
    sess["busy"] = True
    try:
        await editable.edit_text(
            "🔍 <b>Send Apna 2 Batch Name to Search</b>\n"
            "(e.g. `Sigma 12`, `Sigma Prime`, `Delta 9`, `Prime`, `Alpha Plus`)\n\n"
            "*(Send `/cancel` to go back)*",
            parse_mode=ParseMode.HTML,
            reply_markup=None,
        )
        m_q: Message = await bot.listen(editable.chat.id)
        q_txt = (m_q.text or "").strip()
        try:
            await m_q.delete(True)
        except Exception:
            pass
        if q_txt.lower() in ("/cancel", "cancel"):
            sess["view"] = "home"
            await _edit_ap2_view(editable, tok, sess)
            return

        matches = apna2.search_apna2_batches(sess.get("all_batches", []), q_txt)
        if not matches:
            await editable.edit_text(
                f"❌ <b>No batches found for</b> <code>{html.escape(q_txt)}</code>.",
                parse_mode=ParseMode.HTML,
            )
            await asyncio.sleep(2)
            sess["view"] = "home"
            await _edit_ap2_view(editable, tok, sess)
            return

        sess["search_query"] = q_txt
        sess["list_batches"] = matches
        sess["b_page"] = 0
        sess["view"] = "batches"
        await _edit_ap2_view(editable, tok, sess)
    except Exception as exc:
        logger.warning(f"Apna 2 search error: {exc}")
        sess["view"] = "home"
        await _edit_ap2_view(editable, tok, sess)
    finally:
        sess["busy"] = False


async def _open_ap2_batch(editable: Message, tok: str, sess: dict, batch_id: str, origin: str):
    loop = asyncio.get_event_loop()
    sess["busy"] = True
    try:
        await editable.edit_text("⏳ <b>Loading Apna 2 Batch...</b>", parse_mode=ParseMode.HTML, reply_markup=None)
        res = await loop.run_in_executor(None, apna2.fetch_apna2_batch_detail, batch_id)
        if not res.get("success"):
            await editable.edit_text(
                f"❌ <b>{html.escape(str(res.get('error', 'Batch load failed')))}</b>",
                parse_mode=ParseMode.HTML,
            )
            await asyncio.sleep(2)
            await _edit_ap2_view(editable, tok, sess)
            return
        sess["batch_origin"] = origin
        sess["cur_batch"] = res["batch"]
        sess["p_page"] = 0
        sess["cur_part_idx"] = 0
        sess["view"] = "batch"
        await _edit_ap2_view(editable, tok, sess)
    finally:
        sess["busy"] = False


async def _run_ap2_action(bot: Client, query: CallbackQuery, tok: str, sess: dict, action: str, arg1: int = -1, arg2: int = 0):
    user_id = sess["user_id"]
    editable = query.message
    sess["busy"] = True
    try:
        batch = sess.get("cur_batch") or {}

        if action == "txt":
            txt_content, counts = apna2.build_apna2_txt_export(batch, part_index=arg1)
            if counts.get("total", 0) == 0 or not txt_content:
                await editable.edit_text("❌ <b>No items found to export!</b>", parse_mode=ParseMode.HTML)
                await asyncio.sleep(2)
                await _edit_ap2_view(editable, tok, sess)
                return
            suffix = f"_Part_{arg1 + 1}" if arg1 >= 0 else ""
            safe_base = re.sub(r'[\\/*?:"<>| ]+', '_', f"{batch.get('name', 'Apna2')}{suffix}").strip("_")[:60] or "apna2"
            out_txt = f"{safe_base}.txt"
            with open(out_txt, "w", encoding="utf-8") as f:
                f.write(txt_content)
            try:
                cap = (
                    f"📄 <b>Apna 2 Batch Extracted!</b>\n\n"
                    f"📘 <b>Batch :</b> <code>{html.escape(str(batch.get('name') or ''))}</code>\n"
                    f"🎬 <b>Lectures :</b> <code>{counts['videos']}</code>"
                    + (f" | 📄 <b>CS PDFs :</b> <code>{counts['pdfs']}</code>" if counts.get("pdfs") else "")
                    + "\n\n💡 <i>Is `.txt` file ko bot mein bhej kar part-wise bhi download kar sakte hain!</i>"
                )
                await bot.send_document(chat_id=editable.chat.id, document=out_txt, caption=cap, parse_mode=ParseMode.HTML)
            finally:
                if os.path.isfile(out_txt):
                    os.remove(out_txt)
            await _edit_ap2_view(editable, tok, sess)
            return

        ap2_topics = None
        if action == "dl_pdfs":
            items = list(apna2.SUBJECT_NOTE_PDFS)
            ap2_topics = ["CS Subject Notes PDF"] * len(items)
            default_bname = "Apna College CS Subject Notes"
        elif action == "pdf":
            if arg1 < 0 or arg1 >= len(apna2.SUBJECT_NOTE_PDFS):
                await _edit_ap2_view(editable, tok, sess)
                return
            items = [apna2.SUBJECT_NOTE_PDFS[arg1]]
            ap2_topics = ["CS Subject Notes PDF"]
            default_bname = "Apna College CS Subject Notes"
        else:
            include_pdfs = bool(arg2)
            items = apna2.collect_apna2_items(batch, part_index=arg1, include_subject_pdfs=include_pdfs)
            ap2_topics = apna2.collect_apna2_topics(batch, part_index=arg1, include_subject_pdfs=include_pdfs)
            if arg1 >= 0:
                part = next((p for p in batch.get("parts", []) if p["index"] == arg1), None)
                default_bname = f"{batch.get('name', 'Apna 2')} - {part['name'] if part else 'Part'}"
            else:
                default_bname = batch.get("name") or "Apna 2 Batch"

        if not items:
            await editable.edit_text("❌ <b>No items found!</b>", parse_mode=ParseMode.HTML)
            await asyncio.sleep(2)
            await _edit_ap2_view(editable, tok, sess)
            return

        allowed, _, err = db.check_access(user_id)
        if not allowed:
            await sess["orig_msg"].reply_text(err)
            await _edit_ap2_view(editable, tok, sess)
            return

        sess["started"] = True
        await run_batch_items(
            bot,
            sess["orig_msg"],
            items,
            editable=editable,
            default_batch_name=default_bname,
            default_token="__SKIP_TOKEN__",
            topic_labels=ap2_topics,
        )
    except Exception as exc:
        logger.exception(f"Apna 2 action error: {exc}")
        try:
            await sess["orig_msg"].reply_text(f"❌ **Apna 2 error:**\n`{exc}`")
        except Exception:
            pass
    finally:
        sess["busy"] = False


async def _open_apna2_portal(bot: Client, m: Message, url: str = ""):
    user_id = m.from_user.id
    tok = _create_ap2_session(user_id, m)
    sess = AP2_SESSIONS[tok]

    status_msg = await m.reply_text("🎓 **Loading Apna 2 (`delta-verse.xyz/apnacollege`)...**")
    loop = asyncio.get_event_loop()
    res = await loop.run_in_executor(None, apna2.fetch_apna2_batches)
    if not res.get("success"):
        err_msg = html.escape(str(res.get("error", "Unknown error")))
        await status_msg.edit_text(
            f"❌ <b>Apna 2 Batch Catalog Blocked / Unavailable:</b>\n"
            f"<code>{err_msg}</code>\n\n"
            f"💡 <i>Colab par Cloudflare mirror block hone par aap niche se 5 CS Subject PDFs download kar sakte hain, ya video batches ke liye <code>/apnacollege</code> use karein.</i>",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📄 CS Subject PDFs (5)", callback_data=f"ap2:{tok}:pdfs")],
                [InlineKeyboardButton("❌ Cancel", callback_data=f"ap2:{tok}:cancel")],
            ]),
        )
        return

    sess["all_batches"] = res.get("batches", [])
    parsed = apna2.parse_apna2_url(url) if url else {"kind": "home", "slug": ""}
    if parsed.get("kind") == "batch" and parsed.get("slug"):
        await _open_ap2_batch(status_msg, tok, sess, parsed["slug"], "home")
        return

    sess["view"] = "home"
    await _edit_ap2_view(status_msg, tok, sess)


async def _open_apna2_json_batch(bot: Client, m: Message, parsed_json: dict):
    """Opens the Apna 2 Batch Dashboard directly from a local-extracted .json file (works on Colab too)."""
    batch = apna2.parse_apna2_batch_json(parsed_json)
    if not batch:
        await m.reply_text("❌ **Invalid Apna 2 Batch JSON file.**")
        return
    tok = _create_ap2_session(m.from_user.id, m)
    sess = AP2_SESSIONS[tok]
    sess["all_batches"] = []
    sess["batch_origin"] = "home"
    sess["cur_batch"] = batch
    sess["p_page"] = 0
    sess["cur_part_idx"] = 0
    sess["view"] = "batch"
    status_msg = await m.reply_text("🎓 **Loading Apna 2 JSON Batch...**")
    await _edit_ap2_view(status_msg, tok, sess)


async def _handle_ap2_callback(bot: Client, query: CallbackQuery):
    parts = (query.data or "").split(":")
    if len(parts) < 3:
        await query.answer("❌ Invalid action.", show_alert=True)
        return

    tok, action = parts[1], parts[2]
    sess = AP2_SESSIONS.get(tok)
    if not sess:
        await query.answer("⚠️ Session expired! Run /apna2 again.", show_alert=True)
        return
    if query.from_user.id != sess["user_id"]:
        await query.answer("⛔ Yeh menu aapke liye nahi hai.", show_alert=True)
        return
    if action == "noop":
        await query.answer()

        return
    if sess.get("started"):
        await query.answer("⏳ Download already running for this session!", show_alert=True)
        return
    if action == "cancel":
        AP2_SESSIONS.pop(tok, None)
        await query.answer("❌ Closed")
        try:
            await query.message.edit_text("❌ <b>Apna 2 Menu closed.</b>", parse_mode=ParseMode.HTML, reply_markup=None)
        except Exception:
            pass
        return
    if sess.get("busy"):
        await query.answer("⏳ Wait, loading in progress...", show_alert=True)
        return

    if action == "home":
        await query.answer()

        sess["view"] = "home"
        await _edit_ap2_view(query.message, tok, sess)
        return

    if action == "pdfs":
        await query.answer()

        sess["view"] = "pdfs"
        await _edit_ap2_view(query.message, tok, sess)
        return

    if action == "search":
        await query.answer()

        asyncio.create_task(_run_ap2_search_prompt(bot, query, tok, sess))
        return

    if action == "sr":
        skey = parts[3] if len(parts) > 3 else "all"
        filtered = apna2.filter_batches_by_series(sess.get("all_batches", []), skey)
        if not filtered:
            await query.answer("❌ Is series mein koi batch nahi mila.", show_alert=True)
            return
        await query.answer()

        sess["series_key"] = skey
        sess["search_query"] = ""
        sess["list_batches"] = filtered
        sess["b_page"] = 0
        sess["view"] = "batches"
        await _edit_ap2_view(query.message, tok, sess)
        return

    if action in ("bp", "pp"):
        page = int(parts[3]) if len(parts) > 3 and parts[3].lstrip("-").isdigit() else 0
        await query.answer()

        sess["b_page" if action == "bp" else "p_page"] = max(0, page)
        await _edit_ap2_view(query.message, tok, sess)
        return

    if action in ("batches_cur", "b_cur"):
        await query.answer()

        sess["view"] = "batches" if action == "batches_cur" else "batch"
        await _edit_ap2_view(query.message, tok, sess)
        return

    if action == "b":
        idx = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else -1
        lst = sess.get("list_batches", [])
        if idx < 0 or idx >= len(lst):
            await query.answer("❌ Batch not found.", show_alert=True)
            return
        await query.answer()

        asyncio.create_task(_open_ap2_batch(query.message, tok, sess, lst[idx]["id"], "batches"))
        return

    if action == "p":
        idx = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else -1
        parts_list = (sess.get("cur_batch") or {}).get("parts", [])
        if idx < 0 or idx >= len(parts_list):
            await query.answer("❌ Part not found.", show_alert=True)
            return
        sess["cur_part_idx"] = parts_list[idx]["index"]
        sess["view"] = "part"
        await query.answer()

        await _edit_ap2_view(query.message, tok, sess)
        return

    if action in ("dl", "txt", "pdf", "dl_pdfs"):
        arg1 = int(parts[3]) if len(parts) > 3 and parts[3].lstrip("-").isdigit() else -1
        arg2 = int(parts[4]) if len(parts) > 4 and parts[4].lstrip("-").isdigit() else 0
        await query.answer("🚀 Processing...")
        asyncio.create_task(_run_ap2_action(bot, query, tok, sess, action, arg1, arg2))
        return

    await query.answer()



# =========================================================================
# YES OFFICER PORTAL (/yesofficer & yes9ffc3r.netlify.app)
# =========================================================================

YO_SESSIONS: Dict[str, Dict[str, Any]] = {}
_YO_PAGE_SIZE = 10


def _create_yo_session(user_id: int, orig_msg: Message) -> str:
    if len(YO_SESSIONS) > 80:
        for old_k in list(YO_SESSIONS.keys())[:20]:
            YO_SESSIONS.pop(old_k, None)
    tok = uuid.uuid4().hex[:10]
    YO_SESSIONS[tok] = {
        "user_id": user_id,
        "orig_msg": orig_msg,
        "view": "batches",
        "all_batches": [],
        "list_batches": [],
        "b_page": 0,
        "cur_batch": None,
        "folder_stack": [],
        "cur_folder_data": {},
        "busy": False,
        "started": False,
    }
    return tok


def _build_yo_dashboard(tok: str, sess: dict):
    view = sess.get("view", "batches")
    rows = []

    if view == "batches":
        lst = sess.get("list_batches", [])
        page = sess.get("b_page", 0)
        total_pages = max(1, (len(lst) + _YO_PAGE_SIZE - 1) // _YO_PAGE_SIZE)
        page = max(0, min(page, total_pages - 1))
        sess["b_page"] = page
        chunk = lst[page * _YO_PAGE_SIZE : (page + 1) * _YO_PAGE_SIZE]
        q_label = f" (Search: <code>{html.escape(sess['search_q'])}</code>)" if sess.get("search_q") else ""
        text = (
            f"🛡️ <b>Yes Officer Portal</b>{q_label}\n\n"
            f"📚 <b>Batches :</b> <code>{len(lst)}</code> | 📄 <b>Page :</b> <code>{page + 1}/{total_pages}</code>\n"
            f"👇 <i>Batch select karein ya Search karein:</i>"
        )
        for offset, b in enumerate(chunk):
            idx = page * _YO_PAGE_SIZE + offset
            lbl = b["name"][:44] + ("…" if len(b["name"]) > 44 else "")
            rows.append([InlineKeyboardButton(f"📘 {lbl}", callback_data=f"yo:{tok}:b:{idx}")])
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"yo:{tok}:bpage:{page - 1}"))
        if page + 1 < total_pages:
            nav.append(InlineKeyboardButton("Next ➡️", callback_data=f"yo:{tok}:bpage:{page + 1}"))
        if nav:
            rows.append(nav)
        ctrl = [InlineKeyboardButton("🔍 Search", callback_data=f"yo:{tok}:search")]
        if sess.get("search_q"):
            ctrl.append(InlineKeyboardButton("🔄 All Batches", callback_data=f"yo:{tok}:reset"))
        ctrl.append(InlineKeyboardButton("❌ Cancel", callback_data=f"yo:{tok}:cancel"))
        rows.append(ctrl)
        return text, InlineKeyboardMarkup(rows)

    # view == "folder"
    batch = sess.get("cur_batch") or {}
    stack = sess.get("folder_stack") or [{"id": "-1", "title": "Root"}]
    cur_folder = stack[-1]
    fdata = sess.get("cur_folder_data") or {}
    subfolders = fdata.get("folders", [])
    videos = fdata.get("videos", [])
    pdfs = fdata.get("pdfs", [])
    breadcrumb = " / ".join(s["title"][:20] for s in stack[-3:])

    text = (
        f"📘 <b>{html.escape(str(batch.get('name') or 'Yes Officer Batch'))}</b>\n"
        f"📂 <b>Folder :</b> <code>{html.escape(breadcrumb)}</code>\n\n"
        f"📁 <b>Subfolders :</b> <code>{len(subfolders)}</code> | "
        f"🎬 <b>Videos :</b> <code>{len(videos)}</code> | "
        f"📄 <b>PDFs :</b> <code>{len(pdfs)}</code>"
    )
    for idx, sf in enumerate(subfolders[:20]):
        lbl = sf["title"][:44] + ("…" if len(sf["title"]) > 44 else "")
        rows.append([InlineKeyboardButton(f"📁 {lbl}", callback_data=f"yo:{tok}:f:{idx}")])
    if len(subfolders) > 20:
        rows.append([InlineKeyboardButton(f"ℹ️ Showing first 20/{len(subfolders)} subfolders", callback_data=f"yo:{tok}:noop")])

    rows.append([
        InlineKeyboardButton("📦 Download All", callback_data=f"yo:{tok}:dl:all"),
        InlineKeyboardButton("🎬 Videos Only", callback_data=f"yo:{tok}:dl:videos"),
    ])
    rows.append([
        InlineKeyboardButton("📄 PDFs Only", callback_data=f"yo:{tok}:dl:pdfs"),
        InlineKeyboardButton("📝 Export .txt", callback_data=f"yo:{tok}:txt:all"),
    ])
    nav = []
    if len(stack) > 1:
        nav.append(InlineKeyboardButton("⬅️ Up Folder", callback_data=f"yo:{tok}:up"))
    else:
        nav.append(InlineKeyboardButton("⬅️ All Batches", callback_data=f"yo:{tok}:batches"))
    nav.append(InlineKeyboardButton("❌ Cancel", callback_data=f"yo:{tok}:cancel"))
    rows.append(nav)
    return text, InlineKeyboardMarkup(rows)


async def _edit_yo_view(msg: Message, tok: str, sess: dict):
    text, markup = _build_yo_dashboard(tok, sess)
    try:
        await msg.edit_text(text, parse_mode=ParseMode.HTML, reply_markup=markup)
    except Exception:
        pass


async def _open_yo_folder(editable: Message, tok: str, sess: dict, folder_id: str, folder_title: str, push: bool = True):
    loop = asyncio.get_event_loop()
    sess["busy"] = True
    try:
        await editable.edit_text(f"⏳ <b>Loading {html.escape(folder_title)}...</b>", parse_mode=ParseMode.HTML, reply_markup=None)
        cid = (sess.get("cur_batch") or {}).get("id", "")
        res = await loop.run_in_executor(None, yes_officer.fetch_folder_contents, cid, folder_id)
        if not res.get("success"):
            await editable.edit_text(f"❌ <b>{html.escape(str(res.get('error', 'Folder load failed')))}</b>", parse_mode=ParseMode.HTML)
            await asyncio.sleep(2)
            await _edit_yo_view(editable, tok, sess)
            return
        if push:
            sess["folder_stack"].append({"id": folder_id, "title": folder_title})
        sess["cur_folder_data"] = res
        sess["view"] = "folder"
        await _edit_yo_view(editable, tok, sess)
    finally:
        sess["busy"] = False


async def _run_yo_action(bot: Client, query: CallbackQuery, tok: str, sess: dict, action: str, mode: str = "all"):
    user_id = sess["user_id"]
    editable = query.message
    sess["busy"] = True
    try:
        batch = sess.get("cur_batch") or {}
        stack = sess.get("folder_stack") or [{"id": "-1", "title": "Root"}]
        cur_f = stack[-1]
        loop = asyncio.get_event_loop()
        last_upd = [0.0]

        def _prog(status_line: str):
            now = time.monotonic()
            if now - last_upd[0] < 2.5:
                return
            last_upd[0] = now
            try:
                asyncio.run_coroutine_threadsafe(
                    editable.edit_text(f"⏳ <b>{html.escape(status_line)}</b>", parse_mode=ParseMode.HTML),
                    loop,
                )
            except Exception:
                pass

        await editable.edit_text(f"⏳ <b>Resolving {html.escape(cur_f['title'])}...</b>", parse_mode=ParseMode.HTML, reply_markup=None)
        items, yo_topics, stats = await loop.run_in_executor(
            None,
            lambda: yes_officer.collect_folder_items(
                batch["id"],
                folder_id=cur_f["id"],
                folder_name=cur_f["title"],
                mode=mode,
                recursive=True,
                progress_cb=_prog,
            ),
        )
        if not items:
            await editable.edit_text("❌ <b>No downloadable videos/PDFs found in this folder!</b>", parse_mode=ParseMode.HTML)
            await asyncio.sleep(2)
            await _edit_yo_view(editable, tok, sess)
            return

        if action == "txt":
            txt_content = yes_officer.build_yesofficer_txt_export(batch.get("name", "YesOfficer"), cur_f["title"], items, yo_topics)
            safe_base = re.sub(r'[\\/*?:"<>| ]+', '_', f"{batch.get('name', 'YesOfficer')}_{cur_f['title']}").strip("_")[:60] or "yesofficer"
            out_txt = f"{safe_base}.txt"
            with open(out_txt, "w", encoding="utf-8") as f:
                f.write(txt_content)
            try:
                cap = (
                    f"📄 <b>Yes Officer Batch Extracted!</b>\n\n"
                    f"📘 <b>Batch :</b> <code>{html.escape(str(batch.get('name') or ''))}</code>\n"
                    f"📂 <b>Folder :</b> <code>{html.escape(cur_f['title'])}</code>\n"
                    f"🎬 <b>Videos :</b> <code>{stats['videos']}</code> | 📄 <b>PDFs :</b> <code>{stats['pdfs']}</code>"
                )
                await bot.send_document(editable.chat.id, document=out_txt, caption=cap, parse_mode=ParseMode.HTML)
            finally:
                try:
                    os.remove(out_txt)
                except Exception:
                    pass
            await _edit_yo_view(editable, tok, sess)
            return

        sess["started"] = True
        YO_SESSIONS.pop(tok, None)
        default_bname = f"{batch.get('name', 'Yes Officer')} - {cur_f['title']}" if cur_f["id"] != "-1" else batch.get("name", "Yes Officer")
        await run_batch_items(
            bot,
            sess["orig_msg"],
            items,
            editable=editable,
            default_batch_name=default_bname,
            default_token="__SKIP_TOKEN__",
            topic_labels=yo_topics,
        )
    except Exception as exc:
        logger.exception(f"Yes Officer action error: {exc}")
        try:
            await sess["orig_msg"].reply_text(f"❌ **Yes Officer error:**\n`{exc}`")
        except Exception:
            pass
    finally:
        sess["busy"] = False


async def _open_yesofficer_portal(bot: Client, m: Message):
    tok = _create_yo_session(m.from_user.id, m)
    sess = YO_SESSIONS[tok]
    status_msg = await m.reply_text("🛡️ **Loading Yes Officer (`yes9ffc3r.netlify.app`)...**")
    loop = asyncio.get_event_loop()
    res = await loop.run_in_executor(None, yes_officer.fetch_yesofficer_batches)
    if not res.get("success"):
        await status_msg.edit_text(f"❌ **Yes Officer load failed:** `{res.get('error', 'Unknown error')}`")
        return
    sess["all_batches"] = res.get("batches", [])
    sess["list_batches"] = list(sess["all_batches"])
    sess["view"] = "batches"
    await _edit_yo_view(status_msg, tok, sess)


async def _handle_yo_callback(bot: Client, query: CallbackQuery):
    parts = (query.data or "").split(":")
    if len(parts) < 3:
        await query.answer("❌ Invalid action.", show_alert=True)
        return
    tok, action = parts[1], parts[2]
    sess = YO_SESSIONS.get(tok)
    if not sess:
        await query.answer("⚠️ Session expired! Run /yesofficer again.", show_alert=True)
        return
    if query.from_user.id != sess["user_id"]:
        await query.answer("⛔ Yeh menu aapke liye nahi hai.", show_alert=True)
        return
    if action == "noop":
        await query.answer()
        return
    if sess.get("started"):
        await query.answer("⏳ Download already running for this session!", show_alert=True)
        return
    if action == "cancel":
        YO_SESSIONS.pop(tok, None)
        await query.answer("❌ Closed")
        try:
            await query.message.edit_text("❌ <b>Yes Officer Menu closed.</b>", parse_mode=ParseMode.HTML, reply_markup=None)
        except Exception:
            pass
        return
    if sess.get("busy"):
        await query.answer("⏳ Wait, loading in progress...", show_alert=True)
        return

    if action == "batches":
        sess["view"] = "batches"
        await query.answer()
        await _edit_yo_view(query.message, tok, sess)
        return

    if action == "reset":
        sess["search_q"] = ""
        sess["list_batches"] = list(sess.get("all_batches", []))
        sess["b_page"] = 0
        await query.answer()
        await _edit_yo_view(query.message, tok, sess)
        return

    if action == "bpage":
        sess["b_page"] = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0
        await query.answer()
        await _edit_yo_view(query.message, tok, sess)
        return

    if action == "search":
        await query.answer()
        sess["busy"] = True
        try:
            prompt = await query.message.reply_text("🔍 **Yes Officer Batch search ke liye keyword bhejein (e.g. `perfection` ya `ankush`):**")
            try:
                ans = await bot.listen(query.message.chat.id, timeout=60)
                q_txt = (ans.text or "").strip()
                try:
                    await ans.delete(True)
                except Exception:
                    pass
            except Exception:
                q_txt = ""
            try:
                await prompt.delete(True)
            except Exception:
                pass
            if q_txt:
                sess["search_q"] = q_txt
                sess["list_batches"] = yes_officer.search_yesofficer_batches(sess.get("all_batches", []), q_txt)
                sess["b_page"] = 0
            await _edit_yo_view(query.message, tok, sess)
        finally:
            sess["busy"] = False
        return

    if action == "b":
        idx = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else -1
        lst = sess.get("list_batches", [])
        if idx < 0 or idx >= len(lst):
            await query.answer("❌ Batch not found.", show_alert=True)
            return
        sess["cur_batch"] = lst[idx]
        sess["folder_stack"] = []
        await query.answer()
        asyncio.create_task(_open_yo_folder(query.message, tok, sess, "-1", "Root", push=True))
        return

    if action == "f":
        idx = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else -1
        sfs = (sess.get("cur_folder_data") or {}).get("folders", [])
        if idx < 0 or idx >= len(sfs):
            await query.answer("❌ Folder not found.", show_alert=True)
            return
        await query.answer()
        asyncio.create_task(_open_yo_folder(query.message, tok, sess, sfs[idx]["id"], sfs[idx]["title"], push=True))
        return

    if action == "up":
        stack = sess.get("folder_stack") or []
        if len(stack) > 1:
            stack.pop()
            top = stack[-1]
            await query.answer()
            asyncio.create_task(_open_yo_folder(query.message, tok, sess, top["id"], top["title"], push=False))
            return
        sess["view"] = "batches"
        await query.answer()
        await _edit_yo_view(query.message, tok, sess)
        return

    if action in ("dl", "txt"):
        mode = parts[3] if len(parts) > 3 else "all"
        await query.answer("🚀 Processing...")
        asyncio.create_task(_run_yo_action(bot, query, tok, sess, action, mode))
        return

    await query.answer()

@bot.on_callback_query()
async def callback_handler(bot: Client, query: CallbackQuery):
    data = query.data
    user_id = query.from_user.id
    is_adm = is_admin(user_id)

    if data and data.startswith("pwj:"):
        await _handle_pw_json_callback(bot, query)
        return
    if data and data.startswith("txj:"):
        await _handle_txt_callback(bot, query)
        return
    if data and data.startswith("pww:"):
        await _handle_pww_callback(bot, query)
        return
    if data and data.startswith("apc:"):
        await _handle_apc_callback(bot, query)
        return
    if data and data.startswith("ap2:"):
        await _handle_ap2_callback(bot, query)
        return
    if data and data.startswith("yo:"):
        await _handle_yo_callback(bot, query)
        return

    if data == "cp_help":
        await query.answer()

        await query.message.reply_text(
            "⚡ **Classplus Video Downloader (/cp)**\n\n"
            "• Use `/cp` command to launch the Classplus downloader.\n"
            "• Enter your `x-access-token` (or send `no` if course/video is public).\n"
            "• Provide any Classplus video link or `contentHashId`.\n"
            "• The bot decrypts Widevine DRM automatically and uploads the video!"
        )
    elif data == "batch_help":
        await query.answer()

        await query.message.reply_text(
            "📑 **Batch .txt Downloader (/upload)**\n\n"
            "• Use `/upload` or directly send a `.txt` file into this chat.\n"
            "• Supported line formats in your `.txt` file:\n"
            "  `Title 1 : https://link1.m3u8`\n"
            "  `Title 2 : https://link2.mpd`\n"
            "  `https://link3.mp4`\n"
            "• Bot will sequentially download and upload every video to Telegram!"
        )
    elif data == "my_plan":
        await query.answer()

        u = db.get_user(user_id)
        is_pd = u.get("is_paid", False)
        used = int(u.get("downloads_used", 0))
        if is_adm:
            txt = "👑 **Plan:** Admin / Owner (Unlimited Access)\n⏳ **Validity:** Permanent (Lifetime)"
        elif is_pd:
            _, exp_t, _ = db.get_expiry_info(u.get("expiry_date", ""))
            txt = f"⭐ **Plan:** Paid / Premium Member\n⏳ **Validity:** {exp_t}\n📊 **Downloads:** Unlimited"
        else:
            rem = max(0, FREE_LIMIT - used)
            txt = f"🆓 **Plan:** Free Tier\n📊 **Used:** `{used} / {FREE_LIMIT}` ({rem} free downloads left)\n💳 Contact Admin for Unlimited Membership!"
        await query.message.reply_text(f"👤 **Account Status**\n\n🆔 User ID: `{user_id}`\n{txt}")
    elif data == "full_help":
        await query.answer()

        if is_adm:
            await query.message.reply_text(Ashu.ADMIN_HELP_TEXT)
        else:
            await query.message.reply_text(Ashu.USER_HELP_TEXT)
    elif data == "admin_paidusers":
        if not is_adm:
            await query.answer("⛔ Admin only!", show_alert=True)
            return
        await query.answer()

        users = db.get_all_paid_users()
        if not users:
            await query.message.reply_text("📋 **No active paid users in database.**")
            return
        lines = ["👑 **Active Paid Members:**\n"]
        for u in users:
            _, exp_t, _ = db.get_expiry_info(u.get("expiry_date", ""))
            lines.append(f"• `{u['user_id']}` (@{u.get('username') or 'N/A'}) - {exp_t}")
        await query.message.reply_text("\n".join(lines))
    elif data == "admin_help":
        if not is_adm:
            await query.answer("⛔ Admin only!", show_alert=True)
            return
        await query.answer()

        await query.message.reply_text(
            "👑 **Admin Control Commands:**\n\n"
            "• `/addpaid <user_id> [days]` - Grant paid membership (e.g. `/addpaid 123456789 30`)\n"
            "• `/rempaid <user_id>` - Remove paid membership\n"
            "• `/resetlimit <user_id>` - Reset user download counter back to 0\n"
            "• `/status <user_id>` - Inspect user stats & expiry date\n"
            "• `/paidusers` - View all active paid members\n"
            "• `/stop` - Restart the bot process\n\n"
            "💡 *Tip: You can also reply to any user's message with `/addpaid 30` or `/status`!*"
        )
    else:
        await query.answer()



@bot.on_message(filters.command(["myplan", "plan"]))
async def myplan_handler(bot: Client, m: Message):
    """Displays current subscription status, downloads used, and remaining free quota."""
    user_id = m.from_user.id
    is_adm = is_admin(user_id)
    u = db.get_user(user_id, m.from_user.first_name or "", m.from_user.username or "")
    is_pd = u.get("is_paid", False)
    used = int(u.get("downloads_used", 0))

    if is_adm:
        plan_name = "👑 **Admin / Owner** (Unlimited Access)"
        validity_text = "♾️ **Permanent (Lifetime)**"
        quota_text = "♾️ **Unlimited**"
    elif is_pd:
        plan_name = "⭐ **Paid / Premium Member**"
        _, exp_text, _ = db.get_expiry_info(u.get("expiry_date", ""))
        validity_text = exp_text
        quota_text = "♾️ **Unlimited**"
    else:
        plan_name = "🆓 **Free Plan**"
        validity_text = "N/A"
        remaining = max(0, FREE_LIMIT - used)
        quota_text = f"`{used} / {FREE_LIMIT}` ({remaining} free downloads remaining)"

    msg = (
        f"👤 **Account Subscription Details**\n\n"
        f"🆔 **User ID:** `{user_id}`\n"
        f"📛 **Name:** {m.from_user.first_name}\n"
        f"💎 **Plan:** {plan_name}\n"
        f"⏳ **Validity:** {validity_text}\n"
        f"📊 **Downloads:** {quota_text}\n"
    )

    if not (is_adm or is_pd):
        msg += (
            f"\n⚠️ *Free limit is {FREE_LIMIT} videos.*\n"
            f"💳 **Want Unlimited Downloads?** Contact Admin to purchase Paid Membership!"
        )

    await m.reply_text(msg)


# =========================================================================
# Admin Management Commands
# =========================================================================

def clean_num_arg(val: str) -> str:
    """Strips brackets, braces, and non-digit wrappers like {123}, (30), <123>, @username, 30days."""
    if not val:
        return ""
    cleaned = val.strip().strip("{}()[]<>,@:; \t\n")
    for suffix in ["days", "day", "d"]:
        if cleaned.lower().endswith(suffix) and len(cleaned) > len(suffix):
            cleaned = cleaned[:-len(suffix)].strip()
            break
    return cleaned


@bot.on_message(filters.command(["addpaid", "addpremium", "add"]))
async def add_paid_handler(bot: Client, m: Message):
    """Admin command: /addpaid {user tg id} (days count numeric) or reply to user with /addpaid [days]"""
    if not is_admin(m.from_user.id):
        await m.reply_text("⛔ **You are not authorized to use admin commands.**")
        return

    parts = m.text.split()
    target_id = None
    days = 30

    if m.reply_to_message and m.reply_to_message.from_user:
        target_id = m.reply_to_message.from_user.id
        if len(parts) >= 2:
            clean_days = clean_num_arg(parts[1])
            if clean_days.isdigit():
                days = int(clean_days)
    else:
        if len(parts) >= 2:
            clean_id = clean_num_arg(parts[1])
            if clean_id.isdigit():
                target_id = int(clean_id)
            if len(parts) >= 3:
                clean_days = clean_num_arg(parts[2])
                if clean_days.isdigit():
                    days = int(clean_days)

    if not target_id:
        await m.reply_text(
            "⚠️ **Usage:** `/addpaid {user tg id} (days count numeric)`\n\n"
            "📌 **Examples:**\n"
            "• `/addpaid 123456789 30` *(For 30 Days)*\n"
            "• `/addpaid 123456789 7` *(For 7 Days)*\n"
            "• `/addpaid 123456789 365` *(For 1 Year)*\n"
            "• `/addpaid 123456789` *(Default: 30 Days)*\n"
            "• Or **reply to any user's message:** `/addpaid 30`"
        )
        return

    days = max(1, days)
    success, expiry_str = db.add_paid_user(target_id, days=days)
    if success:
        await m.reply_text(
            f"✅ **Paid Membership Activated!**\n\n"
            f"👤 **User ID:** `{target_id}`\n"
            f"⏳ **Duration Added:** `{days} Days`\n"
            f"📅 **Expiry Date:** `{expiry_str} UTC`\n"
            f"⚡ **Status:** Unlimited Downloads Allowed"
        )

        # Notify the user directly if possible
        try:
            await bot.send_message(
                chat_id=target_id,
                text=(
                    f"🎉 **Congratulations! Your account has been upgraded to Paid Membership!**\n\n"
                    f"⏳ **Validity Added:** `{days} Days`\n"
                    f"📅 **Valid Until:** `{expiry_str} UTC`\n"
                    f"⚡ You now have **Unlimited Video & Batch Downloads**!"
                )
            )
        except Exception:
            pass
    else:
        await m.reply_text("❌ **Failed to update user status.**")


@bot.on_message(filters.command(["rempaid", "rempremium", "remove"]))
async def rem_paid_handler(bot: Client, m: Message):
    """Admin command: /rempaid <user_id> removes paid membership."""
    if not is_admin(m.from_user.id):
        await m.reply_text("⛔ **You are not authorized to use admin commands.**")
        return

    parts = m.text.split()
    target_id = None
    if m.reply_to_message and m.reply_to_message.from_user:
        target_id = m.reply_to_message.from_user.id
    elif len(parts) >= 2:
        clean_id = clean_num_arg(parts[1])
        if clean_id.isdigit():
            target_id = int(clean_id)

    if not target_id:
        await m.reply_text("⚠️ **Usage:** `/rempaid <user_id>`\nExample: `/rempaid 123456789` (or reply with `/rempaid`)")
        return

    db.remove_paid_user(target_id)
    await m.reply_text(f"❌ **User `{target_id}` has been removed from Paid Membership.**")


@bot.on_message(filters.command(["resetlimit", "reset"]))
async def reset_limit_handler(bot: Client, m: Message):
    """Admin command: /resetlimit <user_id> resets download count to 0."""
    if not is_admin(m.from_user.id):
        await m.reply_text("⛔ **You are not authorized to use admin commands.**")
        return

    parts = m.text.split()
    target_id = None
    if m.reply_to_message and m.reply_to_message.from_user:
        target_id = m.reply_to_message.from_user.id
    elif len(parts) >= 2:
        clean_id = clean_num_arg(parts[1])
        if clean_id.isdigit():
            target_id = int(clean_id)

    if not target_id:
        await m.reply_text("⚠️ **Usage:** `/resetlimit <user_id>`\nExample: `/resetlimit 123456789` (or reply with `/resetlimit`)")
        return

    db.reset_user_limit(target_id)
    await m.reply_text(f"🔄 **User `{target_id}` download count has been reset to 0.**")


@bot.on_message(filters.command(["status", "user"]))
async def status_user_handler(bot: Client, m: Message):
    """Admin command: /status <user_id> checks details and validity of any user."""
    if not is_admin(m.from_user.id):
        await m.reply_text("⛔ **You are not authorized to use admin commands.**")
        return

    parts = m.text.split()
    target_id = None
    if m.reply_to_message and m.reply_to_message.from_user:
        target_id = m.reply_to_message.from_user.id
    elif len(parts) >= 2:
        clean_id = clean_num_arg(parts[1])
        if clean_id.isdigit():
            target_id = int(clean_id)

    if not target_id:
        await m.reply_text("⚠️ **Usage:** `/status <user_id>` (or reply to user with `/status`)")
        return

    u = db.get_user(target_id)
    is_pd = u.get("is_paid", False)
    used = u.get("downloads_used", 0)
    status_str = "⭐ Paid Member" if is_pd else "🆓 Free User"

    if is_pd:
        _, exp_text, _ = db.get_expiry_info(u.get("expiry_date", ""))
        validity_line = f"⏳ **Validity:** {exp_text}\n"
    else:
        validity_line = "⏳ **Validity:** Free Tier\n"

    await m.reply_text(
        f"📊 **User Details for `{target_id}`:**\n\n"
        f"📛 **Name:** {u.get('first_name', 'N/A')}\n"
        f"🔗 **Username:** @{u.get('username', 'N/A')}\n"
        f"💎 **Plan:** {status_str}\n"
        f"{validity_line}"
        f"📥 **Downloads Used:** `{used} / {FREE_LIMIT}`\n"
        f"🕒 **Last Active:** `{u.get('updated_at', 'N/A')}`"
    )


@bot.on_message(filters.command(["paidusers", "users"]))
async def list_paid_users_handler(bot: Client, m: Message):
    """Admin command: /paidusers lists all active paid members with expiry."""
    if not is_admin(m.from_user.id):
        await m.reply_text("⛔ **You are not authorized to use admin commands.**")
        return

    users = db.get_all_paid_users()
    if not users:
        await m.reply_text("📋 **No active paid users found in the database.**")
        return

    msg = f"🌟 **Total Active Paid Members ({len(users)}):**\n\n"
    for idx, u in enumerate(users, 1):
        name = u.get("first_name") or "User"
        user_id = u["user_id"]
        used = u["downloads_used"]
        _, exp_text, days_left = db.get_expiry_info(u.get("expiry_date", ""))
        msg += f"{idx}. `{user_id}` — {name} | DLs: `{used}` | Left: `{days_left}d`\n"
    await m.reply_text(msg)


@bot.on_message(filters.command("stop"))
async def restart_handler(_, m: Message):
    await m.reply_text("♦ **Bot is restarting...**", quote=True)
    os.execl(sys.executable, sys.executable, *sys.argv)


# =========================================================================
# Channel Destination Settings (/setchannel, /mychannel, /clearchannel)
# =========================================================================

@bot.on_message(filters.command(["setchannel", "setdump", "channel"]))
async def set_channel_handler(bot: Client, m: Message):
    """Sets a default dump channel/chat for uploading batches and videos."""
    user_id = m.from_user.id
    parts = m.text.split(maxsplit=1)

    if len(parts) < 2:
        curr_ch = db.get_user_dump_channel(user_id)
        curr_text = f"<code>{curr_ch}</code>" if curr_ch else "<i>Not set (Default: This chat)</i>"
        await m.reply_text(
            f"📢 <b>Default Upload Channel Settings</b>\n\n"
            f"📌 <b>Current Channel:</b> {curr_text}\n\n"
            f"👉 <b>How to set a Channel:</b>\n"
            f"1. Add this bot as an <b>Admin</b> in your channel with <b>Post Messages</b> permission.\n"
            f"2. Send: <code>/setchannel -100xxxxxxxxxx</code> (Channel ID)\n"
            f"   or <code>/setchannel @YourChannel</code> (Public Username)\n\n"
            f"💡 To reset back to private chat, use <code>/clearchannel</code>"
        )
        return

    raw_ch = parts[1].strip()
    try:
        target_val = int(raw_ch) if (raw_ch.startswith("-100") or raw_ch.startswith("-") or raw_ch.isdigit()) else raw_ch
        test_chat = await bot.get_chat(target_val)
        db.set_user_dump_channel(user_id, str(test_chat.id))
        title = test_chat.title or test_chat.username or str(test_chat.id)
        await m.reply_text(
            f"✅ <b>Default Upload Channel Saved!</b>\n\n"
            f"📢 <b>Channel:</b> <b>{title}</b>\n"
            f"🆔 <b>ID:</b> <code>{test_chat.id}</code>\n\n"
            f"✨ <i>All batches and single downloads will now be uploaded to this channel!</i>"
        )
    except Exception as ex:
        await m.reply_text(
            f"❌ <b>Failed to set channel:</b> <code>{ex}</code>\n\n"
            f"Please ensure:\n"
            f"1. Bot is added to the channel as an <b>Admin</b>.\n"
            f"2. Bot has <b>Post Messages</b> permission."
        )


@bot.on_message(filters.command(["mychannel", "getchannel"]))
async def my_channel_handler(bot: Client, m: Message):
    """View current default upload channel."""
    curr_ch = db.get_user_dump_channel(m.from_user.id)
    if not curr_ch:
        await m.reply_text("ℹ️ <b>No default channel set.</b> Uploads will be sent directly to this chat.\nUse <code>/setchannel <id></code> to configure.")
        return
    try:
        target_val = int(curr_ch) if (curr_ch.startswith("-100") or curr_ch.startswith("-") or curr_ch.isdigit()) else curr_ch
        ch = await bot.get_chat(target_val)
        await m.reply_text(f"📢 <b>Current Upload Channel:</b>\n\n📛 <b>Title:</b> <b>{ch.title}</b>\n🆔 <b>ID:</b> <code>{ch.id}</code>")
    except Exception:
        await m.reply_text(f"📢 <b>Current Upload Channel ID:</b> <code>{curr_ch}</code>")


@bot.on_message(filters.command(["clearchannel", "remchannel", "delchannel"]))
async def clear_channel_handler(bot: Client, m: Message):
    """Clears default upload channel, reverting uploads back to private chat."""
    db.set_user_dump_channel(m.from_user.id, "")
    await m.reply_text("🗑️ <b>Default upload channel cleared!</b> Future downloads will be uploaded directly in this chat.")


# =========================================================================
# Core Downloader & Video Processor
# =========================================================================

async def process_single_video(
    bot: Client,
    m: Message,
    raw_url: str,
    raw_name: str,
    raw_q: str,
    token: str = "no",
    thumb: str = "no",
    caption_extra: str = "",
    target_chat_id = None
):
    """
    Core downloader & uploader for any single stream or video link:
    Enforces membership & free limits, and downloads Classplus DRM, PW, YouTube, etc.
    """
    user_id = m.from_user.id
    dest_chat = target_chat_id if target_chat_id else (db.get_user_dump_channel(user_id) or m.chat.id)

    # 1. Check membership access
    allowed, rem, msg = db.check_access(user_id, count=1)
    if not allowed:
        await m.reply_text(msg)
        return

    status_msg = await m.reply_text("🔄 **Analyzing URL and stream configuration...**")
    
    clean_url, manual_keys = helper.extract_keys_from_url_string(raw_url)
    resolved_url = clean_url
    cp_keys = list(manual_keys)
    pw_fallback_url = ""
    media_type = "Direct Stream / Video"

    # Format Name & Captions
    clean_name = re.sub(r'[\\/*?:"<>|]', '', raw_name).strip().rstrip(". ")[:65]
    if not clean_name:
        clean_name = "Download"
    filename_base = f"001) {clean_name}"

    caption_video = Ashu.format_video_caption("001", clean_name, "Single Download", caption_extra, media_type)
    caption_doc = Ashu.format_doc_caption("001", clean_name, "Single Download", caption_extra)

    # Handle direct PDFs / documents FIRST (before video platform checks)
    is_doc = (
        ".pdf" in resolved_url.lower()
        or urlparse(resolved_url).path.lower().endswith(('.pdf', '.epub', '.zip', '.doc', '.docx', '.xlsx', '.ppt', '.pptx'))
        or clean_name.lower().endswith(('.pdf', '.epub', '.zip', '.doc', '.docx'))
    ) and "youtu" not in resolved_url.lower()

    if is_doc:
        try:
            await status_msg.edit(f"📥 **Downloading Document:** `{clean_name}`...")
            ka = await helper.download(resolved_url, filename_base)
            await helper.send_doc(bot, m, caption_doc, ka, caption_doc, status_msg, 1, clean_name, target_chat_id=dest_chat)
            await status_msg.delete(True)
            
            # Increment downloads if free user
            if not db.is_paid(user_id):
                new_used = db.increment_downloads(user_id, 1)
                rem_left = max(0, FREE_LIMIT - new_used)
                await m.reply_text(f"✅ **Document Uploaded!**\n📊 **Free Quota:** `{new_used} / {FREE_LIMIT}` used ({rem_left} free downloads left).")
            else:
                await m.reply_text("✅ **Document Downloaded & Uploaded Successfully!**")
            return
        except Exception as e:
            await status_msg.edit(f"❌ **Document download failed:**\n`{str(e)}`")
            return

    # 1. Google Drive handling
    if "drive.google.com" in resolved_url:
        resolved_url = resolved_url.replace("file/d/", "uc?export=download&id=").replace("/view?usp=sharing", "").replace("/view", "")
        media_type = "Google Drive"

    # 2. VisionIAS handling
    elif "visionias" in resolved_url:
        media_type = "VisionIAS Stream"
        try:
            async with ClientSession() as session:
                headers = {
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                    'Referer': 'http://www.visionias.in/',
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
                }
                async with session.get(resolved_url, headers=headers) as resp:
                    text = await resp.text()
                    m3u8_match = re.search(r'(https://[^\s"\']+playlist\.m3u8[^\s"\']*)', text)
                    if m3u8_match:
                        resolved_url = m3u8_match.group(1)
        except Exception as e:
            logger.warning(f"VisionIAS playlist extraction error: {e}")

    # 3. Classplus / contentHashId handling
    elif not pw_manager.is_pw_url(resolved_url) and (is_classplus_url(resolved_url) or 'contenthashid' in resolved_url.lower() or 'contenthashidl' in resolved_url.lower() or extract_content_id(resolved_url)):
        await status_msg.edit("🔑 **Signing Classplus URL and resolving DRM keys...**")
        loop = asyncio.get_event_loop()
        sign_res = await loop.run_in_executor(None, sign_classplus_url, resolved_url, token)
        if not sign_res["success"]:
            await status_msg.edit(f"❌ **Classplus API Signing Failed:**\n`{sign_res.get('error', 'Unknown error')}`")
            return
        resolved_url = sign_res["url"]
        cp_keys.extend(sign_res.get("keys", []))
        media_type = sign_res.get("media_type", "ClassPlus Video")

    # 4. PWW Portal (pww.sarkarkiiresult.online/watch?...) handling
    elif pww_sarkari.is_pww_url(resolved_url):
        media_type = "PWW Portal"
        loop = asyncio.get_event_loop()
        pww_res = await loop.run_in_executor(None, pww_sarkari.resolve_pww_stream, resolved_url, user_id, token)
        if pww_res.get("success"):
            resolved_url = pww_res["url"]
            pw_fallback_url = pww_res.get("fallback_url", "")
            cp_keys.extend(pww_res.get("keys", []))
            media_type = pww_res.get("media_type", "PWW Portal")
        else:
            await status_msg.edit(f"❌ **PWW Portal Error:**\n`{pww_res.get('error', 'Unknown error')}`")
            return

    # 5. PhysicsWallah (PW) handling
    elif pw_manager.is_pw_url(resolved_url):
        media_type = "PhysicsWallah (PW)"
        original_pw_url = resolved_url
        if token and token.lower() != "no":
            encoded_url = quote(resolved_url, safe='')
            resolved_url = f"https://anonymouspwplayer-907e62cf4891.herokuapp.com/pw?url={encoded_url}&token={token}"
        # PW Play API (pw.sarkarkiiresult.online/play.php) using JSON credentials / IDs
        loop = asyncio.get_event_loop()
        pw_res = await loop.run_in_executor(None, pw_manager.resolve_pw_play_api, original_pw_url, user_id)
        if pw_res.get("success"):
            resolved_url = pw_res["url"]
            pw_fallback_url = pw_res.get("fallback_url", "")
            cp_keys.extend(pw_res.get("keys", []))
            media_type = "PhysicsWallah (Play API)"
        elif "pw.sarkarkiiresult.online" in original_pw_url.lower():
            await status_msg.edit(f"❌ **PW Play API Failed:**\n`{pw_res.get('error', 'Unknown error')}`")
            return

    # 5. Careerwill handling
    elif '/master.mpd' in resolved_url and "cloudfront.net" in resolved_url:
        media_type = "Careerwill / CloudFront"
        cid = resolved_url.split("/")[-2]
        resolved_url = f"https://d26g5bnklkwsh4.cloudfront.net/{cid}/master.m3u8"

    # Check quality formatting for yt-dlp & YouTube
    is_yt = yt_manager.is_youtube_url(resolved_url)
    if is_yt:
        ytf = yt_manager.build_yt_format_string(raw_q)
        extra_yt_flags = yt_manager.build_yt_dlp_flags(resolved_url)
        cmd = f'yt-dlp{extra_yt_flags} -f "{ytf}" --merge-output-format mp4 "{resolved_url}" -o "{filename_base}.mp4"'
    else:
        if raw_q and raw_q.lower() != "best" and raw_q.lower() != "un":
            ytf = f"b[height<={raw_q}]/bv[height<={raw_q}]+ba/b/bv+ba"
        else:
            ytf = "b/bv+ba"

        extra_headers = ""
        if is_classplus_url(resolved_url) or "classplusapp" in resolved_url or "media-cdn" in resolved_url:
            extra_headers = ' --add-header "Referer: https://web.classplusapp.com/" --add-header "Origin: https://web.classplusapp.com"'

        c_flag = f' --cookies "{yt_manager.get_cookies_path()}"' if yt_manager.has_cookies() else ""

        if "jw-prod" in resolved_url:
            cmd = f'yt-dlp{c_flag}{extra_headers} -o "{filename_base}.mp4" "{resolved_url}"'
        else:
            cmd = f'yt-dlp{c_flag}{extra_headers} -f "{ytf}" "{resolved_url}" -o "{filename_base}.mp4"'

    show_text = (
        f"❊⟱ **Downloading Stream** ⟱❊\n\n"
        f"📝 **Name:** `{clean_name}`\n"
        f"⌨ **Quality:** `{raw_q}`\n"
        f"🏷️ **Type:** `{media_type}`\n"
        f"🔑 **DRM Keys:** `{len(cp_keys)} keys detected`\n\n"
        f"🔗 **URL:** `{resolved_url[:120]}...`"
    )
    await status_msg.edit(show_text)

    # Use N_m3u8DL-RE for M3U8, MPD, DRM (with keys), and Classplus/Testbook streams
    use_n_m3u8dl = (
        bool(cp_keys)
        or ".m3u8" in resolved_url.lower()
        or ".mpd" in resolved_url.lower()
        or is_classplus_url(resolved_url)
        or "classplusapp" in resolved_url.lower()
        or "media-cdn" in resolved_url.lower()
        or "testbook" in resolved_url.lower()
        or "playlist" in resolved_url.lower()
    ) and "youtu" not in resolved_url.lower()

    try:
        if use_n_m3u8dl:
            res_file = await helper.download_drm_mpd(resolved_url, filename_base, keys=cp_keys, quality=raw_q, fallback_url=pw_fallback_url)
        else:
            res_file = await helper.download_video(resolved_url, cmd, filename_base)

        caption_video = Ashu.format_video_caption("001", clean_name, "Single Download", caption_extra, media_type)
        await helper.send_vid(bot, m, caption_video, res_file, thumb, filename_base, status_msg, target_chat_id=dest_chat)

        # Increment downloads count for free users
        if not db.is_paid(user_id):
            new_used = db.increment_downloads(user_id, 1)
            rem_left = max(0, FREE_LIMIT - new_used)
            await m.reply_text(
                f"✅ **Successfully Done!**\n\n"
                f"📊 **Free Quota:** `{new_used} / {FREE_LIMIT}` used ({rem_left} free downloads left).\n"
                f"💳 Upgrade to **Paid Membership** for unlimited downloads!"
            )
        else:
            await m.reply_text("✅ **Successfully Done!**")

    except Exception as e:
        await m.reply_text(
            f"⚠️ **Downloading Interrupted:**\n`{str(e)}`\n\n"
            f"📝 **Name:** `{clean_name}`\n"
            f"🔗 **Link:** `{resolved_url[:120]}`"
        )

    except Exception as e:
        await m.reply_text(
            f"⚠️ **Downloading Interrupted:**\n`{str(e)}`\n\n"
            f"📝 **Name:** `{clean_name}`\n"
            f"🔗 **Link:** `{resolved_url[:120]}`"
        )


@bot.on_message(filters.command(["cp", "classplus"]))
async def classplus_wizard_handler(bot: Client, m: Message):
    """Interactive wizard specifically for Classplus streams and contentHashId."""
    # Check permission first
    allowed, rem, err = db.check_access(m.from_user.id)
    if not allowed:
        await m.reply_text(err)
        return

    # Step 1: Token
    editable = await m.reply_text(
        "**⚡ ᴄʟᴀssᴘʟᴜs ᴠɪᴅᴇᴏ ᴅᴏᴡɴʟᴏᴀᴅᴇʀ ⚡**\n\n"
        "🔑 **Please send your Classplus Working Token (x-access-token):**\n\n"
        "*(If no token required or public video, send `no`)*"
    )
    input_token: Message = await bot.listen(editable.chat.id)
    raw_token = input_token.text.strip()
    await input_token.delete(True)

    # Step 2: Stream URL or contentHashId
    await editable.edit(
        "🔗 **Now please send Classplus Stream URL or contentHashId:**\n\n"
        "*(e.g., https://media-cdn.classplusapp.com/drm/... or raw contentHashId)*"
    )
    input_url: Message = await bot.listen(editable.chat.id)
    raw_url = input_url.text.strip()
    await input_url.delete(True)

    # Step 3: Video / Batch Name
    await editable.edit("📝 **Now please send your Video / Batch Name:**")
    input_name: Message = await bot.listen(editable.chat.id)
    raw_name = input_name.text.strip()
    await input_name.delete(True)

    # Step 4: Quality
    await editable.edit(Ashu.Q1_TEXT)
    input_q: Message = await bot.listen(editable.chat.id)
    raw_q = input_q.text.strip()
    await input_q.delete(True)

    # Step 5: Caption
    await editable.edit(Ashu.C1_TEXT)
    input_c: Message = await bot.listen(editable.chat.id)
    raw_c = input_c.text.strip()
    await input_c.delete(True)

    # Step 6: Thumbnail
    await editable.edit(Ashu.T1_TEXT)
    input_t: Message = await bot.listen(editable.chat.id)
    raw_t = input_t.text.strip()
    await input_t.delete(True)
    await editable.delete()

    thumb = raw_t
    if thumb.startswith("http://") or thumb.startswith("https://"):
        getstatusoutput(f"wget '{thumb}' -O 'thumb.jpg'")
        thumb = "thumb.jpg"
    else:
        thumb = "no"

    await process_single_video(
        bot=bot,
        m=m,
        raw_url=raw_url,
        raw_name=raw_name,
        raw_q=raw_q,
        token=raw_token,
        thumb=thumb,
        caption_extra=raw_c
    )


@bot.on_message(filters.command(["extractcptxt", "cptxt", "extractcp"]))
async def extract_cp_txt_handler(bot: Client, m: Message):
    """
    Extracts complete Classplus course into .txt file with master.m3u8 and contentHashId.
    100% Free & Unlimited for all users (does not consume free limit).
    Captures token and stores it in the database via API/Cloudflare.
    """
    editable = await m.reply_text(
        "⚡ **ᴄʟᴀssᴘʟᴜs ᴄᴏᴜʀsᴇ ᴛxᴛ ᴇxᴛʀᴀᴄᴛᴏʀ** ⚡\n\n"
        "🔑 **Please send your Classplus User Token (`x-access-token`):**\n\n"
        "*(This feature is 100% Free & Unlimited for everyone!)*\n\n"
        "*(To cancel anytime, send `/cancel`)*"
    )
    input_token: Message = await bot.listen(editable.chat.id)
    raw_token = (input_token.text or "").strip()
    await input_token.delete(True)

    if raw_token.lower() in ("/cancel", "cancel"):
        await editable.edit("❌ **Extraction cancelled.**")
        return

    if len(raw_token) < 20:
        await editable.edit("⚠️ **Invalid token!** Please provide a valid Classplus `x-access-token`.")
        return

    await editable.edit("🔍 **Validating token & fetching your courses...**")

    loop = asyncio.get_event_loop()
    try:
        courses = await loop.run_in_executor(None, cp_extractor.fetch_courses, raw_token)
    except Exception as e:
        logger.error(f"Error fetching courses: {e}")
        courses = []

    # Step 2: Store token into database via API (in background)
    cp_extractor.capture_and_store_token(raw_token, courses_count=len(courses))

    if not courses:
        await editable.edit(
            "❌ **No purchased courses or batches found!**\n\n"
            "Please ensure that:\n"
            "1. Token is correct and currently active.\n"
            "2. Your account is enrolled in at least one course/batch."
        )
        return

    # Step 3: Present course list to user
    msg_lines = [f"📚 **Found {len(courses)} Courses/Batches:**\n"]
    for idx, c in enumerate(courses[:25], 1):
        c_name = c.get("name", "Untitled")
        msg_lines.append(f"**{idx}.** {c_name} `(ID: {c.get('id')})`")

    if len(courses) > 25:
        msg_lines.append(f"\n_...and {len(courses) - 25} more._")

    msg_lines.append("\n🔢 **Send the Course Number (e.g., `1`, `2`) or Course ID to extract:**\n*(Send `/cancel` to abort)*")

    await editable.edit("\n".join(msg_lines))
    input_choice: Message = await bot.listen(editable.chat.id)
    raw_choice = (input_choice.text or "").strip()
    await input_choice.delete(True)

    if raw_choice.lower() in ("/cancel", "cancel"):
        await editable.edit("❌ **Extraction cancelled.**")
        return

    # Resolve course
    selected_course = None
    if raw_choice.isdigit():
        idx_val = int(raw_choice)
        if 1 <= idx_val <= len(courses):
            selected_course = courses[idx_val - 1]
        else:
            for c in courses:
                if str(c.get("id")) == raw_choice:
                    selected_course = c
                    break

    if not selected_course:
        await editable.edit(f"❌ **Invalid selection `{raw_choice}`.** Please run `/extractcptxt` again.")
        return

    course_id = selected_course.get("id")
    course_name = selected_course.get("name", "Course")

    await editable.edit(
        f"⏳ **Extracting Course Content...**\n\n"
        f"📚 **Batch:** `{course_name}`\n"
        f"🆔 **ID:** `{course_id}`\n\n"
        f"🔄 Traversing folders, fetching live lectures & DRM hashes...\n"
        f"*(This may take 10-30 seconds depending on size)*"
    )

    try:
        filepath, filename, stats = await loop.run_in_executor(
            None, cp_extractor.generate_course_txt, raw_token, int(course_id), course_name
        )

        if not os.path.exists(filepath) or stats.get("total", 0) == 0:
            await editable.edit(f"⚠️ **No content found in course `{course_name}`.**")
            return

        await editable.edit("📤 **Uploading your extracted TXT file to Telegram...**")

        caption = (
            f"✅ **Extracted Successfully!**\n\n"
            f"📚 **Course:** `{course_name}`\n"
            f"🆔 **Course ID:** `{course_id}`\n"
            f"🎬 **Total Videos:** `{stats['videos']}` (DRM Protected: `{stats['drm']}`)\n"
            f"📄 **PDFs / Notes:** `{stats['pdfs']}`\n\n"
            f"💡 **Tip:** You can download all videos automatically by sending this file using `/upload`!"
        )

        await bot.send_document(
            chat_id=m.chat.id,
            document=filepath,
            file_name=filename,
            caption=caption
        )
        await editable.delete()

        try:
            if os.path.exists(filepath):
                os.remove(filepath)
        except Exception:
            pass

    except Exception as err:
        logger.error(f"Error in extractcptxt: {err}", exc_info=True)
        await editable.edit(f"❌ **Extraction failed:** `{err}`")


@bot.on_message(filters.command(["cookie", "cookies", "setcookie", "ytcookie"]))
async def cookie_handler(bot: Client, m: Message):
    """View, upload, or paste YouTube cookies (cookies.txt)."""
    st = yt_manager.get_cookies_status()
    status_str = f"✅ **ACTIVE** (`{st['lines']} cookies`, `{st['size']} bytes`, updated `{st['updated_at']}`)" if st["exists"] else "❌ **NOT SET**"

    # If user provided cookie text inline with command: /cookie <text>
    parts = m.text.split(maxsplit=1)
    if len(parts) > 1:
        raw_cookie_text = parts[1].strip()
        saved = yt_manager.save_cookies_text(raw_cookie_text)
        if saved:
            new_st = yt_manager.get_cookies_status()
            await m.reply_text(
                f"🍪 **YouTube Cookies Saved Successfully!**\n\n"
                f"📊 **Active Cookies:** `{new_st['lines']}`\n"
                f"💾 **Size:** `{new_st['size']} bytes`\n\n"
                f"✨ *Now all YouTube videos sent via `/ytdl`, `/dl`, or direct link will download without bot blocks!*"
            )
            return

    editable = await m.reply_text(
        f"🍪 **ʏᴏᴜᴛᴜʙᴇ ᴄᴏᴏᴋɪᴇs ᴍᴀɴᴀɢᴇʀ** 🍪\n\n"
        f"📌 **Current Status:** {status_str}\n\n"
        f"📤 **Please upload your `cookies.txt` file (as a document) or paste the cookie text directly in chat:**\n\n"
        f"💡 **How to export cookies:**\n"
        f"1. Install **'Get cookies.txt locally'** extension on Chrome / Kiwi / Firefox.\n"
        f"2. Log in to `youtube.com`.\n"
        f"3. Click the extension and export `cookies.txt`.\n"
        f"4. Send that file here!\n\n"
        f"*(Send `/cancel` to abort, or `/clearcookie` to delete current cookies)*"
    )

    input_msg: Message = await bot.listen(editable.chat.id)

    if input_msg.text and input_msg.text.strip().lower() in ("/cancel", "cancel"):
        await input_msg.delete(True)
        await editable.edit("❌ **Cookies setup cancelled.**")
        return

    saved = False
    if input_msg.document:
        downloaded = await input_msg.download()
        await input_msg.delete(True)
        saved = yt_manager.save_cookies_from_file(downloaded)
        try:
            os.remove(downloaded)
        except Exception:
            pass
    elif input_msg.text:
        cookie_text = input_msg.text.strip()
        await input_msg.delete(True)
        saved = yt_manager.save_cookies_text(cookie_text)

    if saved:
        new_st = yt_manager.get_cookies_status()
        await editable.edit(
            f"✅ **YouTube Cookies Successfully Saved & Activated!**\n\n"
            f"📊 **Active Cookies:** `{new_st['lines']}`\n"
            f"💾 **Size:** `{new_st['size']} bytes`\n"
            f"🕒 **Last Updated:** `{new_st['updated_at']}`\n\n"
            f"🎯 *All YouTube videos sent via `/ytdl`, `/dl`, or direct link will now be downloaded using your cookies!*"
        )
    else:
        await editable.edit("❌ **Failed to save cookies.** Please verify your input and try again.")


@bot.on_message(filters.command(["clearcookie", "delcookie", "remcookie"]))
async def clear_cookie_handler(bot: Client, m: Message):
    """Deletes existing YouTube cookies."""
    deleted = yt_manager.delete_cookies()
    if deleted:
        await m.reply_text("🗑️ **YouTube cookies removed successfully.**")
    else:
        await m.reply_text("ℹ️ **No active cookies file found.**")


@bot.on_message(filters.command(["ytdl", "yt"]))
async def ytdl_command_handler(bot: Client, m: Message):
    """Dedicated interactive YouTube Video Downloader command."""
    allowed, rem, err = db.check_access(m.from_user.id)
    if not allowed:
        await m.reply_text(err)
        return

    # Check if URL was passed as argument: /ytdl <url>
    parts = m.text.split(maxsplit=1)
    raw_url = parts[1].strip() if len(parts) > 1 else ""

    c_status = "🍪 **Cookies:** `Active`" if yt_manager.has_cookies() else "⚠️ **Cookies:** `Not Set (Use /cookie to add)`"

    if not raw_url or not yt_manager.is_youtube_url(raw_url):
        editable = await m.reply_text(
            f"🎬 **ʏᴏᴜᴛᴜʙᴇ ᴠɪᴅᴇᴏ ᴅᴏᴡɴʟᴏᴀᴅᴇʀ** 🎬\n\n"
            f"{c_status}\n\n"
            f"🔗 **Please send the YouTube Video URL:**\n\n"
            f"*(Send `/cancel` to abort)*"
        )
        input_url: Message = await bot.listen(editable.chat.id)
        raw_url = (input_url.text or "").strip()
        await input_url.delete(True)

        if raw_url.lower() in ("/cancel", "cancel"):
            await editable.edit("❌ **Download cancelled.**")
            return

        if not yt_manager.is_youtube_url(raw_url):
            await editable.edit("❌ **Invalid YouTube URL!** Please provide a valid `youtube.com` or `youtu.be` link.")
            return
    else:
        editable = await m.reply_text(f"🎯 **YouTube Link Received!**\n`{raw_url[:80]}...`")

    # Ask for Quality
    await editable.edit(
        f"🎬 **YouTube Video:** `{raw_url[:70]}...`\n\n"
        f"{c_status}\n\n"
        f"<b>❏ SELECT QUALITY:</b>\n"
        f"➤ 𝟷𝟶𝟾𝟶ᴘ - send `1080`\n"
        f"➤ 𝟽𝟸𝟶ᴘ - send `720`\n"
        f"➤ 𝟺𝟾𝟶ᴘ - send `480`\n"
        f"➤ 𝟹𝟼𝟶ᴘ - send `360`\n"
        f"➤ ʙᴇsᴛ - send `best`"
    )
    input_q: Message = await bot.listen(editable.chat.id)
    raw_q = (input_q.text or "best").strip()
    await input_q.delete(True)

    # Ask for Title
    await editable.edit("📝 **Send Video Name (or send `default` for original YouTube title):**")
    input_name: Message = await bot.listen(editable.chat.id)
    raw_name = (input_name.text or "default").strip()
    if raw_name.lower() == "default":
        raw_name = "YouTube_Video"
    await input_name.delete(True)
    await editable.delete()

    await process_single_video(
        bot=bot,
        m=m,
        raw_url=raw_url,
        raw_name=raw_name,
        raw_q=raw_q,
        token="no",
        thumb="no",
        caption_extra="🎬 YouTube Download"
    )


async def handle_direct_link(bot: Client, m: Message, raw_url: str):
    """Handles any direct URL pasted into chat automatically without command."""
    # Check permission first
    allowed, rem, err = db.check_access(m.from_user.id)
    if not allowed:
        await m.reply_text(err)
        return

    clean_url, _ = helper.extract_keys_from_url_string(raw_url)

    pww_bid = pww_sarkari.extract_pww_batch_url_id(clean_url)
    if pww_bid:
        await _open_pww_portal(bot, m, initial_batch_id=pww_bid)
        return

    if apna_college.is_apna_url(clean_url):
        await _open_apna_portal(bot, m, url=clean_url)
        return

    if apna2.is_apna2_url(clean_url):
        await _open_apna2_portal(bot, m, url=clean_url)
        return

    if yes_officer.is_yesofficer_url(clean_url):
        await _open_yesofficer_portal(bot, m)
        return

    # Check if token is required (Classplus or PW)
    token = "no"
    extra_hint = ""
    if pww_sarkari.is_pww_url(clean_url) and pww_sarkari.get_pww_token(m.from_user.id):
        extra_hint = "\n*(PWW token saved — send `ok` or `no` to use it)*"
    editable = await m.reply_text(
        f"🎯 **Link Detected!**\n`{clean_url[:90]}...`\n\n"
        f"🔑 **Enter Working Token (Classplus / PW / PWW), or send `no`:**{extra_hint}"
    )
    input_token: Message = await bot.listen(editable.chat.id)
    token = input_token.text.strip()
    await input_token.delete(True)

    # Ask for Quality
    await editable.edit(Ashu.Q1_TEXT)
    input_q: Message = await bot.listen(editable.chat.id)
    raw_q = input_q.text.strip()
    await input_q.delete(True)

    # Ask for Video Name
    default_title = "Video"
    try:
        path = urlparse(clean_url).path
        base = os.path.basename(path)
        default_title = os.path.splitext(base)[0] or "Video"
    except Exception:
        pass

    await editable.edit(f"📝 **Send Video Name (or send `default` for `{default_title}`):**")
    input_name: Message = await bot.listen(editable.chat.id)
    raw_name = input_name.text.strip()
    if raw_name.lower() == "default":
        raw_name = default_title
    await input_name.delete(True)

    # Ask for Caption
    await editable.edit(Ashu.C1_TEXT)
    input_c: Message = await bot.listen(editable.chat.id)
    raw_c = input_c.text.strip()
    await input_c.delete(True)

    # Ask for Thumbnail
    await editable.edit(Ashu.T1_TEXT)
    input_t: Message = await bot.listen(editable.chat.id)
    raw_t = input_t.text.strip()
    await input_t.delete(True)
    await editable.delete()

    thumb = raw_t
    if thumb.startswith("http://") or thumb.startswith("https://"):
        getstatusoutput(f"wget '{thumb}' -O 'thumb.jpg'")
        thumb = "thumb.jpg"
    else:
        thumb = "no"

    await process_single_video(
        bot=bot,
        m=m,
        raw_url=raw_url,
        raw_name=raw_name,
        raw_q=raw_q,
        token=token,
        thumb=thumb,
        caption_extra=raw_c
    )


@bot.on_message(filters.command(["dl", "download"]))
async def download_command_handler(bot: Client, m: Message):
    """Command /dl or /download <url>."""
    # Check permission first
    allowed, rem, err = db.check_access(m.from_user.id)
    if not allowed:
        await m.reply_text(err)
        return

    parts = m.text.split(None, 1)
    if len(parts) > 1:
        raw_url = parts[1].strip()
        await handle_direct_link(bot, m, raw_url)
    else:
        editable = await m.reply_text("🔗 **Please send the video/stream URL to download:**")
        input_url: Message = await bot.listen(editable.chat.id)
        raw_url = input_url.text.strip()
        await input_url.delete(True)
        await editable.delete()
        await handle_direct_link(bot, m, raw_url)


async def _is_forum_chat(bot: Client, chat_obj, dest_chat) -> bool:
    """Detects whether dest_chat is a Telegram Supergroup with Topics (Forum) enabled."""
    if isinstance(dest_chat, int) and dest_chat > 0:
        return False
    if chat_obj is not None:
        if getattr(chat_obj, "is_forum", False):
            return True
        ctype = str(getattr(chat_obj, "type", "")).lower()
        if ctype.endswith("channel") and "supergroup" not in ctype:
            return False

    # Bot API fallback for older Pyrogram versions that omit Chat.is_forum
    if not BOT_TOKEN:
        return False
    try:
        async with ClientSession() as session:
            async with session.get(
                f"https://api.telegram.org/bot{BOT_TOKEN}/getChat",
                params={"chat_id": str(dest_chat)},
                timeout=15,
            ) as resp:
                data = await resp.json()
        if data.get("ok") and isinstance(data.get("result"), dict):
            return bool(data["result"].get("is_forum", False))
    except Exception as exc:
        logger.debug(f"getChat forum check error for {dest_chat}: {exc}")
    return False


async def _create_forum_topic_api(dest_chat, title: str) -> int:
    """Creates a Telegram Forum Topic via Bot API and returns its exact message_thread_id."""
    clean_title = re.sub(r"\s+", " ", str(title or "Topic")).strip()[:128] or "Topic"
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/createForumTopic"
    last_err = "Unknown error"
    async with ClientSession() as session:
        for _ in range(4):
            async with session.post(url, json={"chat_id": dest_chat, "name": clean_title}, timeout=20) as resp:
                data = await resp.json()
            if data.get("ok") and isinstance(data.get("result"), dict) and data["result"].get("message_thread_id"):
                return int(data["result"]["message_thread_id"])
            if data.get("error_code") == 429:
                wait_sec = int((data.get("parameters") or {}).get("retry_after") or 5)
                await asyncio.sleep(min(wait_sec + 1, 60))
                continue
            last_err = data.get("description") or f"HTTP {resp.status}"
            break
    raise RuntimeError(last_err)


def _is_topic_thread_error(err: Exception) -> bool:
    up = str(err).upper()
    return any(tok in up for tok in ("TOPIC_DELETED", "TOPIC_CLOSED", "TOPIC_ID_INVALID", "MESSAGE_THREAD_NOT_FOUND", "THREAD NOT FOUND"))


def _is_topic_perm_error(err: Exception) -> bool:
    up = str(err).upper()
    return any(tok in up for tok in ("NOT ENOUGH RIGHTS", "CHAT_ADMIN_REQUIRED", "RIGHT_FORBIDDEN", "ADMINISTRATOR"))


async def _ensure_forum_topic_thread(
    bot: Client,
    m: Message,
    dest_chat,
    user_id: int,
    topic_title: str,
    session_cache: dict,
    force_refresh: bool = False,
) -> tuple[int | None, bool]:
    """Resolves or creates a Forum Topic thread_id, caching in memory and SQLite across resumes."""
    t_key = db.normalize_topic_key(topic_title)
    if not force_refresh:
        if t_key in session_cache:
            return session_cache[t_key], True
        saved_tid = db.get_forum_topic_id(user_id, str(dest_chat), topic_title)
        if saved_tid:
            session_cache[t_key] = saved_tid
            return saved_tid, True
    else:
        session_cache.pop(t_key, None)
        db.delete_forum_topic_id(user_id, str(dest_chat), topic_title)

    while True:
        try:
            tid = await _create_forum_topic_api(dest_chat, topic_title)
            session_cache[t_key] = tid
            db.save_forum_topic_id(user_id, str(dest_chat), topic_title, tid)
            await asyncio.sleep(0.25)
            return tid, True
        except Exception as exc:
            if not _is_topic_perm_error(exc):
                logger.warning(f"Topic creation failed for '{topic_title}' in {dest_chat}: {exc}")
                return None, True
            try:
                warn_msg = await m.reply_text(
                    f"⚠️ <b>Topic Create Nahi Ho Paya (<code>{html.escape(topic_title)}</code>)</b>\n"
                    f"<i>Error: {html.escape(str(exc))}</i>\n\n"
                    f"Bot ko Group Admin mein <b>'Manage Topics'</b> permission dein:\n"
                    f"• Permission ON karke <code>retry</code> bhejein\n"
                    f"• Ya <code>skip</code> bhejein General chat mein upload karne ke liye",
                    parse_mode=ParseMode.HTML,
                )
                ans: Message = await bot.listen(m.chat.id)
                ans_txt = (ans.text or "").strip().lower()
                await ans.delete(True)
                await warn_msg.delete(True)
                if ans_txt in ("retry", "ok", "yes", "ha", "haan"):
                    continue
            except Exception:
                pass
            return None, False


async def _upload_with_topic_recovery(
    send_coro_factory,
    bot: Client,
    m: Message,
    dest_chat,
    user_id: int,
    topic_title: str,
    session_cache: dict,
    thread_id: int | None,
    topic_mode: bool,
    local_file_path: str,
) -> tuple[int | None, bool]:
    """Runs a Telegram upload with FloodWait handling and deleted-Forum-Topic recovery."""
    curr_tid = thread_id
    curr_mode = topic_mode
    for attempt in range(3):
        try:
            await send_coro_factory(curr_tid)
            return curr_tid, curr_mode
        except FloodWait as fw:
            if attempt >= 2:
                raise
            await asyncio.sleep(fw.value)
        except Exception as send_err:
            if (
                attempt == 0
                and curr_mode
                and curr_tid
                and _is_topic_thread_error(send_err)
                and local_file_path
                and os.path.isfile(local_file_path)
            ):
                curr_tid, curr_mode = await _ensure_forum_topic_thread(
                    bot, m, dest_chat, user_id, topic_title, session_cache, force_refresh=True
                )
                continue
            raise
    return curr_tid, curr_mode


async def notify_failure(
    bot: Client,
    m: Message,
    dest_chat,
    index: int,
    title: str,
    batch_name: str,
    url: str,
    reason: str,
    message_thread_id: int = None,
):
    """Sends a formatted failure alert to BOTH user's DM and target channel/topic with index and URL."""
    fail_text = (
        f"⚠️ <b>[ DOWNLOAD FAILED ALERT ]</b> ⚠️\n\n"
        f"🔢 <b>Index No :</b> <code>{str(index).zfill(3)}</code>\n"
        f"📝 <b>Title :</b> <code>{html.escape(str(title))}</code>\n"
        f"📚 <b>Batch :</b> <code>{html.escape(str(batch_name))}</code>\n"
        f"❌ <b>Reason :</b> <code>{html.escape(str(reason)[:250])}</code>\n\n"
        f"🔗 <b>Failed URL :</b>\n<code>{html.escape(str(url))}</code>"
    )

    # 1. Send to user's private bot chat
    try:
        await m.reply_text(fail_text, parse_mode=ParseMode.HTML, disable_web_page_preview=True)
    except Exception as err:
        logger.warning(f"Failed to send failure alert to DM: {err}")

    # 2. Send to target channel/group (and inside Topic if enabled) if different from DM
    if dest_chat and str(dest_chat) != str(m.chat.id):
        try:
            await bot.send_message(
                chat_id=dest_chat,
                text=fail_text,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
                **helper.thread_reply_kwargs(message_thread_id),
            )
        except Exception as err:
            if message_thread_id and _is_topic_thread_error(err):
                try:
                    await bot.send_message(
                        chat_id=dest_chat,
                        text=fail_text,
                        parse_mode=ParseMode.HTML,
                        disable_web_page_preview=True,
                    )
                    return
                except Exception:
                    pass
            logger.warning(f"Failed to send failure alert to channel {dest_chat}: {err}")


async def handle_batch_txt(bot: Client, m: Message, file_path: str):
    """Processes a batch .txt file containing links and names."""
    user_id = m.from_user.id

    # Check permission first
    allowed, rem, err = db.check_access(user_id)
    if not allowed:
        if os.path.isfile(file_path):
            os.remove(file_path)
        await m.reply_text(err)
        return

    editable = await m.reply_text("🔍 **Analyzing .txt file...**")

    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.read().splitlines()
        os.remove(file_path)
    except Exception as e:
        await editable.edit(f"❌ **Invalid file or cannot read:**\n`{e}`")
        return

    raw_fname = getattr(getattr(m, "document", None), "file_name", None) or os.path.basename(file_path)
    default_bname = os.path.splitext(raw_fname)[0].replace("_", " ").strip() or "Batch_TXT"

    loop = asyncio.get_event_loop()
    tree = await loop.run_in_executor(None, helper.parse_batch_txt_tree, lines, default_bname)

    if tree["nodes"][0]["total"] == 0:
        await editable.edit("❌ **No valid links found in the .txt file!**")
        return

    tok = _create_txt_session(user_id, m, tree)
    dash_text, dash_markup = _build_txt_dashboard(tok, TXT_BATCH_SESSIONS[tok], node_id=0, page=0)
    await editable.edit(
        dash_text,
        parse_mode=ParseMode.HTML,
        reply_markup=dash_markup,
    )


async def handle_batch_json(bot: Client, m: Message, file_path: str):
    """
    Processes a PW batch .json file:
    1) Saves batchId, subjectId, childId, UUID & token credentials for PW Play API.
    2) Lets the user download All / Videos Only / PDFs Only, or just Save credentials.
    """
    user_id = m.from_user.id
    editable = await m.reply_text("🔍 **Analyzing PW JSON file...**")

    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            data = json.load(f)
    except Exception as e:
        if os.path.isfile(file_path):
            os.remove(file_path)
        await editable.edit(f"❌ **Invalid JSON file:**\n`{e}`")
        return

    if os.path.isfile(file_path):
        try:
            os.remove(file_path)
        except Exception:
            pass

    if not pw_manager.is_pw_batch_json(data):
        await editable.edit("❌ **Unrecognized JSON format!** Please upload a valid PW batch JSON file.")
        return

    loop = asyncio.get_event_loop()
    idx_info = await loop.run_in_executor(None, pw_manager.save_pw_json_index, user_id, data)
    parsed_all = await loop.run_in_executor(None, pw_manager.parse_pw_json_items, data, "all")
    subjects = await loop.run_in_executor(None, pw_manager.analyze_pw_json_subjects, data)

    tok = _create_pw_json_session(user_id, m, data, idx_info, parsed_all, subjects)
    dash_text, dash_markup = _build_pw_json_dashboard(tok, PW_JSON_SESSIONS[tok])

    await editable.edit(
        dash_text,
        parse_mode=ParseMode.HTML,
        reply_markup=dash_markup,
    )
    return


async def run_batch_items(
    bot: Client,
    m: Message,
    items: list,
    editable: Message = None,
    default_batch_name: str = "",
    default_token: str = "",
    topic_labels: list = None,
):
    """Shared interactive wizard & downloader for batch items (from .txt, .json, or portals)."""
    user_id = m.from_user.id
    allowed, rem, err = db.check_access(user_id)
    if not allowed:
        if editable:
            await editable.delete()
        await m.reply_text(err)
        return

    if not editable:
        editable = await m.reply_text("🔍 **Preparing batch downloader...**")

    # Check free user quota against batch length
    is_pd = db.is_paid(user_id)
    if not is_pd:
        if len(items) > rem:
            await m.reply_text(
                f"ℹ️ **Free User Quota Notice:**\n\n"
                f"This file has **{len(items)} links**, but you have only **{rem} free downloads remaining** (out of {FREE_LIMIT}).\n"
                f"The bot will download the first **{rem} items**.\n\n"
                f"💳 Upgrade to **Paid Membership** for unlimited downloads!"
            )
            items = items[:rem]

    # 1. Upload Destination (Target Channel)
    saved_ch = db.get_user_dump_channel(user_id)
    ch_prompt = (
        f"📢 <b>Upload Destination (Target Channel) :</b>\n\n"
        f"Where would you like to upload the downloaded batch?\n"
    )
    if saved_ch:
        ch_prompt += (
            f"📌 <b>Saved Default Channel:</b> <code>{saved_ch}</code>\n"
            f"• Send <code>ok</code> (or <code>yes</code>) to use this saved channel\n"
        )
    ch_prompt += (
        f"• Send <b>Channel ID</b> (e.g. <code>-100xxxxxxxxxx</code>)\n"
        f"• Send <b>Channel Username</b> (e.g. <code>@MyBatchChannel</code>)\n"
        f"• Or send <code>this</code> (or <code>here</code>) to upload right here in this chat!\n\n"
        f"<i>💡 Note: If you choose a Channel, make sure this bot is added as an <b>Admin</b> with <b>Post Messages</b> permission!</i>"
    )

    await editable.edit(ch_prompt)
    input_ch: Message = await bot.listen(editable.chat.id)
    raw_ch = (input_ch.text or "").strip()
    await input_ch.delete(True)

    dest_chat = m.chat.id
    dest_name = "This Chat"
    target_chat_obj = m.chat

    if raw_ch.lower() in ("ok", "yes", "default", "saved") and saved_ch:
        raw_ch = saved_ch

    if raw_ch.lower() not in ("this", "here", "no", "me", "0", "self", "chat", ""):
        try:
            target_val = int(raw_ch) if (raw_ch.startswith("-100") or raw_ch.startswith("-") or raw_ch.isdigit()) else raw_ch
            test_chat = await bot.get_chat(target_val)
            dest_chat = test_chat.id
            dest_name = test_chat.title or test_chat.username or str(dest_chat)
            target_chat_obj = test_chat
            db.set_user_dump_channel(user_id, str(dest_chat))
            await m.reply_text(f"✅ <b>Target Channel Selected:</b> <b>{dest_name}</b> (<code>{dest_chat}</code>)")
        except Exception as ex:
            await m.reply_text(
                f"⚠️ <b>Could not access channel <code>{raw_ch}</code>!</b>\n"
                f"<i>Error: {ex}</i>\n\n"
                f"👉 <b>Defaulting to upload in this chat.</b>"
            )
            dest_chat = m.chat.id
            dest_name = "This Chat"
            target_chat_obj = m.chat

    # 1B. Forum Group Topics option (NEVER saved permanently; always defaults to NO and asks every time!)
    # Compute numbered topics over the full batch BEFORE start_idx slicing so resume matches existing topics.
    numbered_topics = helper.number_topic_labels(topic_labels) if topic_labels else []
    use_forum_topics = False
    is_forum_target = await _is_forum_chat(bot, target_chat_obj, dest_chat)
    if is_forum_target:
        unique_topics = list(dict.fromkeys(numbered_topics))

        if unique_topics:
            preview = "\n".join(f"  <code>{html.escape(t)}</code>" for t in unique_topics[:5])
            if len(unique_topics) > 5:
                preview += f"\n  <i>...aur {len(unique_topics) - 5} topics</i>"
            topic_prompt = (
                f"🗂️ <b>Forum Group Topics Detected (<code>{html.escape(str(dest_name))}</code>)</b>\n\n"
                f"Is batch mein <b>{len(unique_topics)} Topics/Folders</b> mile hain (numbered order):\n"
                f"{preview}\n\n"
                f"Kya aap chahte hain ki bot group mein <b>alag-alag Topics create kare</b> aur har video/PDF uske Topic mein upload kare?\n\n"
                f"• Send <code>yes</code> (ya <code>ha</code> / <code>topic</code>) — Numbered Topics create karke upload karein\n"
                f"• Send <code>no</code> (ya <code>skip</code>) — Bina Topics banaye normal upload karein\n\n"
                f"<i>(Default: <code>no</code> — ye option kabhi permanent enable nahi rehta, har baar aapse poocha jayega)</i>"
            )
        else:
            topic_prompt = (
                f"🗂️ <b>Forum Group Topics Detected (<code>{html.escape(str(dest_name))}</code>)</b>\n\n"
                f"Kya aap Batch Name ka <b>ek separate Topic</b> group mein create karke sabhi files usme upload karna chahte hain?\n\n"
                f"• Send <code>yes</code> (ya <code>ha</code> / <code>topic</code>) — Topic create karke upload karein\n"
                f"• Send <code>no</code> (ya <code>skip</code>) — General mein normal upload karein\n\n"
                f"<i>(Default: <code>no</code> — ye option har baar aapse poocha jayega)</i>"
            )

        await editable.edit(topic_prompt, parse_mode=ParseMode.HTML)
        input_tp: Message = await bot.listen(editable.chat.id)
        ans_tp = (input_tp.text or "").strip().lower()
        await input_tp.delete(True)
        use_forum_topics = ans_tp in ("yes", "y", "ha", "haan", "topic", "topics", "on", "enable")
        mode_note = (
            "🗂️ <b>Topic Mode: ON</b> (is batch ke liye separate Topics banenge)"
            if use_forum_topics
            else "➡️ <b>Topic Mode: OFF</b> (normal upload hoga)"
        )
        await m.reply_text(mode_note, parse_mode=ParseMode.HTML)

    # Check for previous progress on this batch & channel
    batch_hash = helper.compute_batch_hash(items)
    prev_prog = db.get_batch_progress(user_id, str(dest_chat), batch_hash)

    default_start = 1
    if prev_prog:
        last_done = prev_prog["last_index"]
        default_start = min(last_done + 1, len(items))
        saved_batch_name = prev_prog.get("batch_name", "")
        await m.reply_text(
            f"🔄 <b>Previous Batch Progress Detected!</b>\n\n"
            f"📚 <b>Batch :</b> <code>{saved_batch_name or 'Previous Batch'}</code>\n"
            f"📍 <b>Channel :</b> <b>{dest_name}</b> (<code>{dest_chat}</code>)\n"
            f"📊 <b>Already Uploaded :</b> <b>{last_done} / {len(items)}</b> items completed!\n"
            f"🕒 <b>Last Activity :</b> <code>{prev_prog.get('updated_at', '')} UTC</code>\n\n"
            f"👉 <b>Recommended Resume Index :</b> <code>{default_start}</code>",
            parse_mode=ParseMode.HTML
        )

    # 2. Starting Index
    start_prompt = (
        f"📋 <b>Found {len(items)} Links to process!</b>\n\n"
        f"🔢 <b>Send the number from where you want to start downloading:</b>\n"
    )
    if default_start > 1:
        start_prompt += (
            f"• Send <code>ok</code> (or <code>resume</code>) to continue from <b>Index {default_start}</b>\n"
            f"• Or send <code>1</code> to restart from the beginning\n"
            f"*(Default is <code>{default_start}</code>)*"
        )
    else:
        start_prompt += f"*(Default is <code>1</code>)*"

    await editable.edit(start_prompt)
    input0: Message = await bot.listen(editable.chat.id)
    raw_start = (input0.text or "").strip()
    await input0.delete(True)

    if raw_start.lower() in ("ok", "yes", "resume", "default", ""):
        start_idx = default_start
    else:
        try:
            start_idx = int(raw_start)
            if start_idx < 1 or start_idx > len(items):
                start_idx = default_start
        except Exception:
            start_idx = default_start

    # 3. Batch Name
    suggested_bname = (prev_prog.get("batch_name") if prev_prog else "") or default_batch_name
    b_prompt = "📝 <b>Please send your Batch Name:</b>"
    if suggested_bname:
        b_prompt += f"\n*(Send <code>ok</code> to keep <code>{suggested_bname}</code>)*"
    await editable.edit(b_prompt)
    input1: Message = await bot.listen(editable.chat.id)
    raw_bname = (input1.text or "").strip()
    await input1.delete(True)
    if raw_bname.lower() in ("ok", "default", "") and suggested_bname:
        batch_name = suggested_bname
    else:
        batch_name = raw_bname or "Batch_Download"

    # 4. Quality
    await editable.edit(Ashu.Q1_TEXT)
    input2: Message = await bot.listen(editable.chat.id)
    raw_q = input2.text.strip()
    await input2.delete(True)

    # 5. Caption
    await editable.edit(Ashu.C1_TEXT)
    input3: Message = await bot.listen(editable.chat.id)
    raw_c = input3.text.strip()
    await input3.delete(True)
    mr_suffix = f" {raw_c}" if raw_c and raw_c.lower() != "default" and raw_c != "Robin" else ""

    # 6. Token for Classplus / PW
    if default_token == "__SKIP_TOKEN__":
        working_token = "no"
    else:
        tok_prompt = "🔑 **Enter Your PW/Classplus Working Token (or send `no`):**"
        if default_token:
            tok_prompt += "\n*(JSON token detected — send `ok` to use it or `no`)*"
        await editable.edit(tok_prompt)
        input4: Message = await bot.listen(editable.chat.id)
        raw_tok = (input4.text or "").strip()
        await input4.delete(True)
        if raw_tok.lower() in ("ok", "default", "") and default_token:
            working_token = default_token
        else:
            working_token = raw_tok or "no"

    # 7. Thumbnail
    await editable.edit(Ashu.T1_TEXT)
    input6: Message = await bot.listen(editable.chat.id)
    thumb_input = input6.text.strip()
    await input6.delete(True)
    await editable.delete()

    thumb = thumb_input
    if thumb.startswith("http://") or thumb.startswith("https://"):
        getstatusoutput(f"wget '{thumb}' -O 'thumb.jpg'")
        thumb = "thumb.jpg"
    else:
        thumb = "no"

    count = start_idx
    success_count = 0
    fail_count = 0
    loop = asyncio.get_event_loop()
    session_topic_cache = {}

    for i in range(count - 1, len(items)):
        # Check quota again before each download for free users
        if not db.is_paid(user_id):
            allowed_now, rem_now, err_now = db.check_access(user_id)
            if not allowed_now:
                await m.reply_text(
                    f"⛔ **Free Limit Reached!**\n"
                    f"You have reached your free limit of {FREE_LIMIT} videos.\n"
                    f"Batch stopped. Contact Admin to purchase Paid Membership."
                )
                break

        raw_title, raw_link = items[i]
        clean_url, manual_keys = helper.extract_keys_from_url_string(raw_link)
        url = clean_url
        cp_keys = list(manual_keys)
        pw_fallback_url = ""
        media_type = "Stream / Video"

        clean_title = re.sub(r'[\\/*?:"<>|]', '', raw_title).strip().rstrip(". ")[:65]
        if not clean_title:
            clean_title = f"Item_{str(count).zfill(3)}"
        name = f"{str(count).zfill(3)}) {clean_title}"

        curr_thread_id = None
        curr_topic_title = ""
        if use_forum_topics:
            raw_tp = numbered_topics[i] if (numbered_topics and i < len(numbered_topics)) else ""
            curr_topic_title = re.sub(r"\s+", " ", str(raw_tp or batch_name or "1. General")).strip()[:128] or "1. General"
            curr_thread_id, use_forum_topics = await _ensure_forum_topic_thread(
                bot, m, dest_chat, user_id, curr_topic_title, session_topic_cache
            )

        cc1 = Ashu.format_doc_caption(str(count).zfill(3), clean_title, batch_name, raw_c)

        # Handling PDFs / Docs FIRST (before any video platform checks)
        is_doc = helper.is_doc_item(clean_title, url)

        if is_doc:
            ka = None
            try:
                ka = await helper.download(url, name)
                curr_thread_id, use_forum_topics = await _upload_with_topic_recovery(
                    lambda tid: bot.send_document(
                        chat_id=dest_chat,
                        document=ka,
                        caption=cc1,
                        parse_mode=ParseMode.HTML,
                        **helper.thread_reply_kwargs(tid),
                    ),
                    bot, m, dest_chat, user_id, curr_topic_title, session_topic_cache,
                    curr_thread_id, use_forum_topics, ka,
                )
                success_count += 1
                db.save_batch_progress(user_id, str(dest_chat), batch_hash, batch_name, count, len(items))
                count += 1
                if not db.is_paid(user_id):
                    db.increment_downloads(user_id, 1)
            except Exception as e:
                await notify_failure(bot, m, dest_chat, count, clean_title, batch_name, url, str(e), message_thread_id=curr_thread_id)
                fail_count += 1
                db.save_batch_progress(user_id, str(dest_chat), batch_hash, batch_name, count, len(items))
                count += 1
            finally:
                if ka and os.path.isfile(ka):
                    try:
                        os.remove(ka)
                    except Exception:
                        pass
                await asyncio.sleep(0.1)
            continue

        # 1. Drive
        if "drive.google.com" in url or "file/d/" in url:
            url = url.replace("file/d/", "uc?export=download&id=").replace("/view?usp=sharing", "").replace("/view", "")
            media_type = "Google Drive"

        # 2. VisionIAS
        elif "visionias" in url:
            media_type = "VisionIAS"
            try:
                async with ClientSession() as session:
                    headers = {
                        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                        'Referer': 'http://www.visionias.in/',
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
                    }
                    async with session.get(url, headers=headers) as resp:
                        text = await resp.text()
                        m3u8_m = re.search(r'(https://[^\s"\']+playlist\.m3u8[^\s"\']*)', text)
                        if m3u8_m:
                            url = m3u8_m.group(1)
            except Exception as e:
                logger.warning(f"VisionIAS playlist fetch error: {e}")

        # 3. Classplus
        elif not pw_manager.is_pw_url(url) and (is_classplus_url(url) or 'contenthashid' in url.lower() or 'contenthashidl' in url.lower() or extract_content_id(url)):
            media_type = "Classplus"
            cp_tok = working_token if working_token.lower() != "no" else None
            sign_res = await loop.run_in_executor(None, sign_classplus_url, url, cp_tok)
            if sign_res["success"]:
                url = sign_res["url"]
                cp_keys.extend(sign_res.get("keys", []))
                media_type = sign_res.get("media_type", "Classplus Video")
            elif cp_tok:
                await notify_failure(bot, m, dest_chat, count, clean_title, batch_name, url, sign_res.get('error', 'Signing failed'), message_thread_id=curr_thread_id)
                fail_count += 1
                db.save_batch_progress(user_id, str(dest_chat), batch_hash, batch_name, count, len(items))
                count += 1
                continue

        # 4. PWW Portal (pww.sarkarkiiresult.online/watch?...)
        elif pww_sarkari.is_pww_url(url):
            media_type = "PWW Portal"
            pww_res = await loop.run_in_executor(None, pww_sarkari.resolve_pww_stream, url, user_id, working_token)
            if pww_res.get("success"):
                url = pww_res["url"]
                pw_fallback_url = pww_res.get("fallback_url", "")
                cp_keys.extend(pww_res.get("keys", []))
                media_type = pww_res.get("media_type", "PWW Portal")
            else:
                await notify_failure(bot, m, dest_chat, count, clean_title, batch_name, url, pww_res.get("error", "PWW resolve failed"), message_thread_id=curr_thread_id)
                fail_count += 1
                db.save_batch_progress(user_id, str(dest_chat), batch_hash, batch_name, count, len(items))
                count += 1
                continue

        # 5. PW
        elif pw_manager.is_pw_url(url):
            media_type = "PhysicsWallah"
            original_pw_url = url
            if working_token.lower() != "no":
                encoded_url = quote(url, safe='')
                url = f"https://anonymouspwplayer-907e62cf4891.herokuapp.com/pw?url={encoded_url}&token={working_token}"
            # PW Play API (pw.sarkarkiiresult.online/play.php) using JSON credentials / IDs
            pw_res = await loop.run_in_executor(None, pw_manager.resolve_pw_play_api, original_pw_url, user_id)
            if pw_res.get("success"):
                url = pw_res["url"]
                pw_fallback_url = pw_res.get("fallback_url", "")
                cp_keys.extend(pw_res.get("keys", []))
                media_type = "PhysicsWallah (Play API)"
            elif "pw.sarkarkiiresult.online" in original_pw_url.lower():
                await notify_failure(bot, m, dest_chat, count, clean_title, batch_name, original_pw_url, pw_res.get("error", "PW Play API failed"), message_thread_id=curr_thread_id)
                fail_count += 1
                db.save_batch_progress(user_id, str(dest_chat), batch_hash, batch_name, count, len(items))
                count += 1
                continue

        # 5. Careerwill
        elif '/master.mpd' in url and "cloudfront.net" in url:
            media_type = "Careerwill"
            cid = url.split("/")[-2]
            url = f"https://d26g5bnklkwsh4.cloudfront.net/{cid}/master.m3u8"

        # 6. Apna College / Wistia HLS
        elif "wistia.com" in url.lower() or "wistia.net" in url.lower():
            media_type = "Apna College (HLS)"

        cc = Ashu.format_video_caption(str(count).zfill(3), clean_title, batch_name, raw_c, media_type)

        # Handling Videos (including YouTube with cookies)
        if yt_manager.is_youtube_url(url):
            ytf = yt_manager.build_yt_format_string(raw_q)
            extra_yt_flags = yt_manager.build_yt_dlp_flags(url)
            cmd = f'yt-dlp{extra_yt_flags} -f "{ytf}" --merge-output-format mp4 "{url}" -o "{name}.mp4"'
        else:
            if raw_q and raw_q.lower() != "best" and raw_q.lower() != "un":
                ytf = f"b[height<={raw_q}]/bv[height<={raw_q}]+ba/b/bv+ba"
            else:
                ytf = "b/bv+ba"

            extra_headers = ""
            if is_classplus_url(url) or "classplusapp" in url or "media-cdn" in url or "testbook" in url:
                extra_headers = ' --add-header "Referer: https://web.classplusapp.com/" --add-header "Origin: https://web.classplusapp.com"'

            c_flag = f' --cookies "{yt_manager.get_cookies_path()}"' if yt_manager.has_cookies() else ""

            if "jw-prod" in url:
                cmd = f'yt-dlp{c_flag}{extra_headers} -o "{name}.mp4" "{url}"'
            else:
                cmd = f'yt-dlp{c_flag}{extra_headers} -f "{ytf}" "{url}" -o "{name}.mp4"'

        show_text = (
            f"❊⟱ **Downloading Batch Item [{count}/{len(items)}]** ⟱❊\n\n"
            f"📝 **Name:** `{name}`\n"
            f"⌨ **Quality:** `{raw_q}`\n"
            f"🏷️ **Type:** `{media_type}`\n"
            f"🔗 **URL:** `{url[:100]}...`"
        )
        prog = await m.reply_text(show_text)

        use_n_m3u8dl = (
            bool(cp_keys)
            or ".m3u8" in url.lower()
            or ".mpd" in url.lower()
            or is_classplus_url(url)
            or "classplusapp" in url.lower()
            or "media-cdn" in url.lower()
            or "testbook" in url.lower()
            or "playlist" in url.lower()
        ) and "youtu" not in url.lower()

        res_file = ""
        try:
            if use_n_m3u8dl:
                res_file = await helper.download_drm_mpd(url, name, keys=cp_keys, quality=raw_q, fallback_url=pw_fallback_url)
            else:
                res_file = await helper.download_video(url, cmd, name)

            curr_thread_id, use_forum_topics = await _upload_with_topic_recovery(
                lambda tid: helper.send_vid(
                    bot, m, cc, res_file, thumb, name, prog,
                    target_chat_id=dest_chat, message_thread_id=tid,
                ),
                bot, m, dest_chat, user_id, curr_topic_title, session_topic_cache,
                curr_thread_id, use_forum_topics, res_file,
            )
            success_count += 1
            db.save_batch_progress(user_id, str(dest_chat), batch_hash, batch_name, count, len(items))
            count += 1

            # Increment downloads count for free users
            if not db.is_paid(user_id):
                db.increment_downloads(user_id, 1)

            await asyncio.sleep(0.1)
        except FloodWait as e:
            await asyncio.sleep(e.value)
            continue
        except Exception as e:
            try:
                await prog.delete(True)
            except Exception:
                pass
            if res_file and os.path.isfile(res_file):
                try:
                    os.remove(res_file)
                except Exception:
                    pass
            await notify_failure(bot, m, dest_chat, count, clean_title, batch_name, url, str(e), message_thread_id=curr_thread_id)
            fail_count += 1
            db.save_batch_progress(user_id, str(dest_chat), batch_hash, batch_name, count, len(items))
            count += 1
            continue

    # If the batch completed entirely to the end, clear the saved progress
    if count > len(items):
        db.clear_batch_progress(user_id, str(dest_chat), batch_hash)

    dest_display = f"Channel/Group <b>{dest_name}</b> (<code>{dest_chat}</code>)" if dest_chat != m.chat.id else "This Chat"
    topic_summary = f"\n🗂️ <b>Forum Topics Mode :</b> <code>{'Enabled (' + str(len(session_topic_cache)) + ' topics)' if use_forum_topics else 'Off'}</code>" if is_forum_target else ""
    await m.reply_text(
        f"✅ <b>Batch Processing Completed!</b>\n\n"
        f"📍 <b>Uploaded To:</b> {dest_display}{topic_summary}\n"
        f"📊 <b>Total Processed:</b> <code>{len(items)}</code>\n"
        f"✨ <b>Successful:</b> <code>{success_count}</code>\n"
        f"❌ <b>Failed/Skipped:</b> <code>{fail_count}</code>",
        parse_mode=ParseMode.HTML
    )


@bot.on_message(filters.command(["pww", "pwwlogin", "pwwbatches"]))
async def pww_command_handler(bot: Client, m: Message):
    """Interactive browser, batch/subject/topic extractor & downloader for pww.sarkarkiiresult.online."""
    allowed, _, err = db.check_access(m.from_user.id)
    if not allowed:
        await m.reply_text(err)
        return
    await _open_pww_portal(bot, m)


@bot.on_message(filters.command(["apnacollege", "apna", "pwnexus"]))
async def apnacollege_command_handler(bot: Client, m: Message):
    """Interactive browser, extractor & downloader for Apna College (pwnexus.eu.cc/apna-college)."""
    allowed, _, err = db.check_access(m.from_user.id)
    if not allowed:
        await m.reply_text(err)
        return
    await _open_apna_portal(bot, m)


@bot.on_message(filters.command(["apna2", "apnacollege2", "deltaverse"]))
async def apna2_command_handler(bot: Client, m: Message):
    """Interactive browser, extractor & downloader for Apna 2 (delta-verse.xyz/apnacollege)."""
    allowed, _, err = db.check_access(m.from_user.id)
    if not allowed:
        await m.reply_text(err)
        return
    await _open_apna2_portal(bot, m)


@bot.on_message(filters.command(["yesofficer", "yo"]))
async def yesofficer_command_handler(bot: Client, m: Message):
    """Interactive browser, extractor & downloader for Yes Officer (yes9ffc3r.netlify.app)."""
    allowed, _, err = db.check_access(m.from_user.id)
    if not allowed:
        await m.reply_text(err)
        return
    await _open_yesofficer_portal(bot, m)


@bot.on_message(filters.command(["pwjson", "setpwjson"]))
async def pw_json_command_handler(bot: Client, m: Message):
    """View or upload PW batch JSON credentials for pw.sarkarkiiresult.online/play.php."""
    user_id = m.from_user.id
    st = pw_manager.get_pw_json_status(user_id)
    if st.get("exists"):
        status_str = (
            f"✅ <b>ACTIVE</b>\n"
            f"📚 <b>Last Batch :</b> <code>{st.get('batch_name')}</code>\n"
            f"🆔 <b>Batch ID :</b> <code>{st.get('batch_id')}</code>\n"
            f"🎬 <b>Indexed Videos :</b> <code>{st.get('child_count')}</code>\n"
            f"🕒 <b>Updated :</b> <code>{st.get('updated_at')} UTC</code>"
        )
    else:
        status_str = "❌ <b>NOT SET</b>"

    editable = await m.reply_text(
        f"🔐 <b>PW JSON Credentials Manager</b>\n\n"
        f"📌 <b>Status :</b>\n{status_str}\n\n"
        f"📤 <b>Send your PW Batch `.json` file here to save/update credentials</b>\n"
        f"*(Used automatically for `pw.sarkarkiiresult.online/play.php`! Send `/cancel` to abort)*",
        parse_mode=ParseMode.HTML
    )
    input_msg: Message = await bot.listen(editable.chat.id)
    if input_msg.text and input_msg.text.strip().lower() in ("/cancel", "cancel"):
        await input_msg.delete(True)
        await editable.edit("❌ **Cancelled.**")
        return

    if not input_msg.document or not (input_msg.document.file_name or "").lower().endswith(".json"):
        await input_msg.delete(True)
        await editable.edit("❌ **Invalid file! Please send a valid `.json` file.**")
        return

    x = await input_msg.download()
    await input_msg.delete(True)
    await editable.delete()
    await handle_batch_json(bot, m, x)


@bot.on_message(filters.command(["upload"]))
async def upload_command_handler(bot: Client, m: Message):
    """Command /upload asking user to send .txt or .json file."""
    # Check permission first
    allowed, rem, err = db.check_access(m.from_user.id)
    if not allowed:
        await m.reply_text(err)
        return

    editable = await m.reply_text("📂 **Please send your `.txt` or PW `.json` file with video links:**")
    input_file: Message = await bot.listen(editable.chat.id)
    fname = (input_file.document.file_name or "").lower() if input_file.document else ""
    if not input_file.document or not (fname.endswith(".txt") or fname.endswith(".json")):
        await input_file.delete(True)
        await editable.edit("❌ **Invalid file! Please upload a valid `.txt` or `.json` file.**")
        return

    x = await input_file.download()
    await input_file.delete(True)
    await editable.delete()
    if fname.endswith(".json"):
        try:
            with open(x, "r", encoding="utf-8", errors="ignore") as f:
                parsed_json = json.load(f)
        except Exception:
            parsed_json = None
        if apna2.is_apna2_batch_json(parsed_json):
            try:
                os.remove(x)
            except Exception:
                pass
            await _open_apna2_json_batch(bot, m, parsed_json)
        else:
            await handle_batch_json(bot, m, x)
    else:
        await handle_batch_txt(bot, m, x)


@bot.on_message(filters.document)
async def auto_document_handler(bot: Client, m: Message):
    """Automatically detects when a user uploads a .txt or .json file (batch or cookies)!"""
    if m.caption and m.caption.startswith("/"):
        return

    file_name = (m.document.file_name or "").lower()
    if file_name.endswith(".json"):
        downloaded = await m.download()
        try:
            with open(downloaded, "r", encoding="utf-8", errors="ignore") as f:
                parsed_json = json.load(f)
        except Exception:
            parsed_json = None

        if apna2.is_apna2_batch_json(parsed_json):
            try:
                os.remove(downloaded)
            except Exception:
                pass
            await _open_apna2_json_batch(bot, m, parsed_json)
            return

        if pw_manager.is_pw_batch_json(parsed_json):
            await handle_batch_json(bot, m, downloaded)
            return

        # Check if user uploaded JSON-format YouTube cookies
        if "cookie" in file_name or (isinstance(parsed_json, list) and parsed_json and isinstance(parsed_json[0], dict) and "domain" in parsed_json[0]):
            saved = yt_manager.save_cookies_from_file(downloaded)
            try:
                os.remove(downloaded)
            except Exception:
                pass
            if saved:
                st = yt_manager.get_cookies_status()
                await m.reply_text(
                    f"🍪 **YouTube Cookies (JSON) Activated!**\n\n"
                    f"📊 **Active Cookie Lines:** `{st['lines']}`"
                )
            else:
                await m.reply_text("❌ **Could not process JSON file.**")
            return

        try:
            os.remove(downloaded)
        except Exception:
            pass
        await m.reply_text("⚠️ **Unrecognized `.json` file.** Please upload a valid PW Batch JSON.")
        return

    if file_name.endswith(".txt"):
        # Check if user uploaded a cookies file
        if "cookie" in file_name:
            downloaded = await m.download()
            saved = yt_manager.save_cookies_from_file(downloaded)
            try:
                os.remove(downloaded)
            except Exception:
                pass

            if saved:
                st = yt_manager.get_cookies_status()
                await m.reply_text(
                    f"🍪 **YouTube Cookies File Detected & Activated!**\n\n"
                    f"📊 **File Size:** `{st['size']} bytes`\n"
                    f"📄 **Active Cookie Lines:** `{st['lines']}`\n"
                    f"🕒 **Saved At:** `{st['updated_at']}`\n\n"
                    f"✨ *All YouTube videos sent via `/ytdl`, `/dl`, or direct link will now use these cookies!*"
                )
            else:
                await m.reply_text("❌ **Could not process cookies file.** Please verify it is a valid text file.")
            return

        # Otherwise standard batch .txt
        allowed, rem, err = db.check_access(m.from_user.id)
        if not allowed:
            await m.reply_text(err)
            return

        status_msg = await m.reply_text("📄 **Detected .txt batch file! Initializing batch downloader...**")
        x = await m.download()
        await status_msg.delete(True)
        await handle_batch_txt(bot, m, x)


@bot.on_message(filters.text)
async def auto_link_handler(bot: Client, m: Message):
    """Automatically detects when a user sends any stream/video URL directly in chat!"""
    if not m.text or m.text.startswith("/"):
        return
    text = m.text.strip()
    
    # Check if text contains URL or Classplus contentHashId
    has_url = "http://" in text or "https://" in text
    is_cp_hash = (
        ("contenthashid" in text.lower() or "contenthashidl" in text.lower() or extract_content_id(text))
        and len(text) > 10
    )

    if has_url or is_cp_hash:
        await handle_direct_link(bot, m, text)
    else:
        await m.reply_text(
            "👋 **Hi! Send me any Video/Stream URL or upload a `.txt` file to start downloading!**\n\n"
            "Use `/myplan` to check your membership status, or `/help` for instructions."
        )


async def main():
    if WEBHOOK:
        app = await web_server()
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "0.0.0.0", PORT)
        await site.start()
        print(f"[Web Server] Started HTTP server on port {PORT} for Render uptime")


if __name__ == "__main__":
    print("""
    ========================================================
       🚀 ULTIMATE VIDEO & STREAM DOWNLOADER BOT STARTED 🚀
       Supported: YouTube, Classplus DRM, PW, VisionIAS,
                  Careerwill, M3U8, MPD, MP4, Batch .txt
       Auth: Built-in 5 Free Downloads limit + Paid Tier
    ========================================================
    """)

    async def start_bot():
        await bot.start()
        print("[Telegram Bot] Connected to Telegram API successfully!")
        await setup_bot_commands()

    async def start_web():
        await main()

    loop = asyncio.get_event_loop()
    try:
        loop.create_task(start_bot())
        loop.create_task(start_web())
        loop.run_forever()
    except KeyboardInterrupt:
        pass
    finally:
        loop.stop()
