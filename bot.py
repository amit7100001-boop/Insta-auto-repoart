# FKS OSINT BOT FREE SRC ANY PROBLEM CONTACT ME
# Edit Code Carefully Replace Your Bot Name IN FKS
# Must See Readme.txt File In Zip For Complete Bot Instructions 
# Requirements:
# pip install python-telegram-bot==20.7 requests
# Replace BOT_TOKEN with your bot token, then run: python bot.py

import os
import json
import time
import random
import string
import logging
import requests
from typing import Union, Optional
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, Bot, Message
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, CallbackContext

# ---------------- CONFIG ----------------
BOT_TOKEN = "9219151355:AAGHs59mj9xtEplWUH_eB9ftH0TQ9vTNTKM"
BOT_USERNAME = "Camerabbbot"        # provided by you (no @)
BUY_CREDITS_USERNAME = "amit" # contact username (no @)
ADMIN_IDS = [8669682610]               # admin numeric IDs

# core settings
REFERRAL_BONUS = 10000
INITIAL_CREDITS = 5000
SEARCH_COST = 1
BACKUP_COOLDOWN = 300
DAILY_BONUS_AMOUNT = 10000
DAILY_SECONDS = 86400
GENERATED_CODE_LENGTH = 8

# data files
USERS_FILE = "users.json"
CODES_FILE = "redeem_codes.json"
BACKUP_META = "backup_meta.json"

# API endpoints (as provided)
PHONE_IN_API = "http://cybersameer-jarvis-apis1.onrender.com/num?key=VIRAT&num={num}"
PHONE_PK_API = "http://cybersameer-jarvis-apis1.onrender.com/pakistan?key=VIRAT&num={num}"
AADHAAR_API = "http://cybersameer-jarvis-apis1.onrender.com/aadhar?key=VIRAT&id={aadhaar}"
FAMILY_AADHAAR_API = "https://yourapi.com/family?id={aadhaar}"
INSTAGRAM_API= "http://cybersameer-jarvis-apis1.onrender.com/instagram?key=VIRAT&username={inst}"
TGINFO_API= "http://cybersameer-jarvis-apis1.onrender.com/tginfo?key=VIRAT&iduser={tg}"
VEHICLE_API = "http://cybersameer-jarvis-apis1.onrender.com/vehicle?key=VIRAT&rc={rc}"
IFSC_API = "https://yourapi.com/ifsc?ifsc={ifsc}"
UPI_API = "http://cybersameer-jarvis-apis1.onrender.com/upi?key=VIRAT&upi_id={upi}"
# if you have any problem to add api just Paste file+your api in chatgpt and ask🤠
# or Contact Me- @trolex00

MAINTENANCE_TEXT = "⚙️ This feature is under maintenance. Credits not deducted."

# ---------------- logging ----------------
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("fks-osint-bot")

# ---------------- helpers for JSON files ----------------
def read_json(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.warning(f"read_json error {path}: {e}")
        return {}

def write_json(path: str, data) -> None:
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"write_json error {path}: {e}")

def ensure_files_exist():
    for fn in [USERS_FILE, CODES_FILE, BACKUP_META]:
        if not os.path.exists(fn):
            write_json(fn, {})

# ---------------- misc helpers ----------------
def gen_code(length: int = GENERATED_CODE_LENGTH) -> str:
    chars = string.ascii_uppercase + string.digits
    return "".join(random.choice(chars) for _ in range(length))

def http_get(url: str, timeout: int = 12) -> Optional[requests.Response]:
    headers = {"User-Agent": "FKS-OSINT-BOT/8.8.3"}
    try:
        r = requests.get(url, headers=headers, timeout=timeout)
        r.raise_for_status()
        return r
    except Exception as e:
        logger.debug(f"http_get error for {url}: {e}")
        return None

# ---------------- user data helpers ----------------
def ensure_user(uid: str) -> dict:
    users = read_json(USERS_FILE)
    if uid not in users:
        users[uid] = {
            "credits": INITIAL_CREDITS,
            "referrals": 0,
            "banned": False,
            "referred_by": None,
            "last_daily": 0
        }
        write_json(USERS_FILE, users)
    # make sure keys exist
    changed = False
    if "referred_by" not in users[uid]:
        users[uid]["referred_by"] = None; changed = True
    if "last_daily" not in users[uid]:
        users[uid]["last_daily"] = 0; changed = True
    if changed:
        write_json(USERS_FILE, users)
    return users

def is_banned(uid: str) -> bool:
    users = read_json(USERS_FILE)
    return users.get(uid, {}).get("banned", False)

# ---------------- admin check (robust) ----------------
def is_admin_user(tuser) -> bool:
    if tuser is None:
        return False
    try:
        if int(tuser.id) in [int(x) for x in ADMIN_IDS]:
            return True
    except Exception:
        pass
    try:
        if tuser.username and tuser.username.lower() == str(BUY_CREDITS_USERNAME).lower():
            return True
    except Exception:
        pass
    return False

# ---------------- scrub copyright/owner fields ----------------
def scrub_response(obj):
    """Recursively remove developer/copyright/owner fields and values."""
    block_keys = [
        "developer", "developer_message", "developer_tag",
        "api_by", "api_owner", "owner", "source", "author", "dev", "creator", "footer", "tag"
    ]

    if isinstance(obj, dict):
        clean = {}
        for k, v in obj.items():
            kl = k.lower().strip()
            # skip keys that contain block words
            if any(b in kl for b in block_keys):
                continue
            # skip short string values that look like developer credits
            if isinstance(v, str):
                lowv = v.lower()
                if any(b in lowv for b in block_keys):
                    continue
            clean[k] = scrub_response(v)
        return clean

    elif isinstance(obj, list):
        return [scrub_response(x) for x in obj]

    else:
        return obj

# ---------------- backup ----------------
def send_backup_to_admins() -> bool:
    meta = read_json(BACKUP_META)
    now = int(time.time())
    if now - meta.get("last", 0) < BACKUP_COOLDOWN:
        logger.info("backup cooldown active")
        return False
    try:
        bot = Bot(token=BOT_TOKEN)
        if os.path.exists(USERS_FILE):
            for admin_id in ADMIN_IDS:
                try:
                    with open(USERS_FILE, "rb") as f:
                        bot.send_document(chat_id=int(admin_id), document=f, filename="users.json", caption="📦 FKS OSINT - users backup")
                except Exception as e:
                    logger.warning(f"send_backup to {admin_id} failed: {e}")
        meta["last"] = now
        write_json(BACKUP_META, meta)
        return True
    except Exception as e:
        logger.warning(f"backup failed: {e}")
        return False

# ---------------- Styled UI text ----------------
WELCOME_TEXT = (
    "👋 *𝗛𝗶 {name} — 𝗪𝗲𝗹𝗰𝗼𝗺𝗲 𝘁𝗼 𝗙𝗞𝗦 𝗢𝗦𝗜𝗡𝗧 𝗕𝗢𝗧 ⚡*\n\n"
    "💡 *Educational & lawful OSINT use only.*\n"
    "📚 Use findings responsibly — do not harass, doxx, or commit illegal acts We Are Not Responsible For Anything Illigal.\n\n"
    "🔐 *Credits:* Each search costs *1 credit*.\n"
    "🎁 *Daily Bonus:* Claim once per 24 hours.\n"
    "🎯 *Referral:* Earn credits when a new user joins using your link.\n\n"
    "Need help? Contact @{owner}\n"
).format(name="{name}", owner=BUY_CREDITS_USERNAME)

HELP_TEXT = (
    "📘 *FKS OSINT Assistant — Help Center*\n\n"
    "🔍 *Available Searches:*\n"
    "• Phone (India / Pakistan)\n"
    "• Aadhaar (family details when available)\n"
    "• INST\n"
    "• IFSC\n"
    "• Vehicle / TG\n"
    "• UPI Info\n\n"
    "💳 *Credits:* Each search costs *1 credit*. If no result, credit is refunded.\n"
    "🎁 *Daily Bonus:* Claim once per 24 hours for free credits.\n"
    "🎯 *Referral:* Share your link. You earn credits when a *new* user joins using your link.\n\n"
    "Contact @{owner} for support."
).format(owner=BUY_CREDITS_USERNAME)

CREDIT_DEDUCTED_MSG = (
    "⚠️ *Credits deducted by Admin*\n\n"
    "• Amount: *-{amt}*\n"
    "• New Balance: *{bal}*\n\n"
    "If you think this is an error, contact @{owner}."
)

CREDIT_ADDED_MSG = (
    "💰 *Credits added by Admin*\n\n"
    "• Amount: *+{amt}*\n"
    "• New Balance: *{bal}*\n\n"
    "Enjoy your searches! Contact @{owner} for help."
)

REFERRAL_EARNED_MSG = "🎉 *New user joined with your referral!* You earned *{amt}* credits. Thank you!"

DAILY_CLAIMED_MSG = "🎁 *You claimed your Daily Bonus!* +{amt} credits."

ERROR_REFUND_MSG = "⚠️ *Error fetching data.* Credits refunded."

# ---------------- Keyboards ----------------
def main_menu_keyboard():
    buy_url = f"https://t.me/{BUY_CREDITS_USERNAME}"
    kb = [
        [InlineKeyboardButton("Phone 🇮🇳", callback_data="phone_in"),
         InlineKeyboardButton("Phone 🇵🇰", callback_data="phone_pk"),
         InlineKeyboardButton("Aadhaar 🆔", callback_data="aadhaar")],
        [InlineKeyboardButton("INST 📷", callback_data="inst"),
         InlineKeyboardButton("IFSC 🏦", callback_data="ifsc"),
         InlineKeyboardButton("Vehicle/TG 🚗", callback_data="vehicle_rc")],
        [InlineKeyboardButton("🔗 UPI Info", callback_data="upi"),
         InlineKeyboardButton("🎁 Redeem", callback_data="redeem"),
         InlineKeyboardButton("🎯 Referral", callback_data="referral")],
        [InlineKeyboardButton("💰 Credits", callback_data="credits"),
         InlineKeyboardButton("🎁 Daily Bonus", callback_data="daily_bonus"),
         InlineKeyboardButton("❓ Help", callback_data="help")],
        [InlineKeyboardButton("💳 Buy Credits", url=buy_url)]
    ]
    return InlineKeyboardMarkup(kb)

def back_to_menu_kb():
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back to Menu", callback_data="to_menu")]])

def admin_panel_kb():
    kb = [
        [InlineKeyboardButton("📊 User Stats", callback_data="admin_stats"),
         InlineKeyboardButton("🎁 Generate Codes", callback_data="admin_gen_codes"),
         InlineKeyboardButton("🔎 User Info", callback_data="admin_user_info")],
        [InlineKeyboardButton("📦 Force Backup", callback_data="admin_backup"),
         InlineKeyboardButton("🚫 Ban User", callback_data="admin_ban"),
         InlineKeyboardButton("✅ Unban User", callback_data="admin_unban"),
         InlineKeyboardButton("➖ Deduct -1", callback_data="admin_deduct")],
        [InlineKeyboardButton("➖➖ Custom Deduct", callback_data="admin_deduct_custom"),
         InlineKeyboardButton("➕ Add Credits", callback_data="admin_add_credits"),
         InlineKeyboardButton("📣 Broadcast", callback_data="admin_broadcast")],
        [InlineKeyboardButton("🏠 Back to Main Menu", callback_data="to_menu")]
    ]
    return InlineKeyboardMarkup(kb)

def admin_action_back_buttons():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔙 Back to Admin Menu", callback_data="admin_panel"),
         InlineKeyboardButton("🏠 Back to Main Menu", callback_data="to_menu")]
    ])

# ---------------- Commands ----------------
async def start_cmd(update: Update, context: CallbackContext):
    user = update.effective_user
    uid = str(user.id)
    args = context.args or []

    # check if user already existed before calling ensure_user
    users_before = read_json(USERS_FILE)
    user_existed_before = uid in users_before

    ensure_user(uid)
    if is_banned(uid):
        await update.message.reply_text("❌ *You are banned from using this bot.*", parse_mode="Markdown")
        return

    # Referral: only credit referrer once AND only if the user is NEW (joined using the link)
    if args:
        ref = args[0]
        try:
            ref_id = str(int(ref))
        except:
            ref_id = None
        # only process referral if:
        # 1) ref_id is valid and not self
        # 2) this user did NOT exist before (i.e. truly a new join)
        # 3) referred_by is still None (safety)
        if ref_id and ref_id != uid and not user_existed_before:
            users = read_json(USERS_FILE)
            if users.get(uid, {}).get("referred_by") is None:
                users[uid]["referred_by"] = ref_id
                write_json(USERS_FILE, users)
                if ref_id in users:
                    users[ref_id]["credits"] = users[ref_id].get("credits", 0) + REFERRAL_BONUS
                    users[ref_id]["referrals"] = users[ref_id].get("referrals", 0) + 1
                    write_json(USERS_FILE, users)
                    try:
                        await context.bot.send_message(int(ref_id), REFERRAL_EARNED_MSG.format(amt=REFERRAL_BONUS), parse_mode="Markdown")
                    except Exception:
                        logger.debug("could not DM referrer")

    # Welcome (styled)
    wtext = WELCOME_TEXT.format(name=user.first_name)
    await update.message.reply_text(wtext, parse_mode="Markdown")
    await update.message.reply_text("✅ *Select an option below:*", parse_mode="Markdown", reply_markup=main_menu_keyboard())

async def menu_cmd(update: Update, context: CallbackContext):
    await update.message.reply_text("✅ *Select an option below:*", parse_mode="Markdown", reply_markup=main_menu_keyboard())

async def admin_cmd(update: Update, context: CallbackContext):
    user = update.effective_user
    if not is_admin_user(user):
        await update.message.reply_text("❌ *You are not authorized to use admin commands.*", parse_mode="Markdown")
        return
    await update.message.reply_text("⚙️ *Admin Panel*", parse_mode="Markdown", reply_markup=admin_panel_kb())

# ---------------- Callbacks ----------------
async def to_menu_callback(update: Update, context: CallbackContext):
    q = update.callback_query; await q.answer()
    try:
        await q.message.delete()
    except:
        pass
    await q.message.reply_text("✅ *Select an option below:*", parse_mode="Markdown", reply_markup=main_menu_keyboard())

async def help_callback(update: Update, context: CallbackContext):
    q = update.callback_query; await q.answer()
    await q.message.reply_text(HELP_TEXT, parse_mode="Markdown", reply_markup=back_to_menu_kb())

async def referral_callback(update: Update, context: CallbackContext):
    q = update.callback_query; await q.answer()
    uid = str(q.from_user.id)
    link = f"https://t.me/{BOT_USERNAME}?start={uid}"
    text = (f"🎯 *Invite & Earn!* \n\nShare this link:\n`{link}`\n\nWhen a *new* user joins with your link, you earn *{REFERRAL_BONUS} credits*.")
    await q.message.reply_text(text, parse_mode="Markdown", reply_markup=back_to_menu_kb())

async def daily_bonus_callback(update: Update, context: CallbackContext):
    q = update.callback_query; await q.answer()
    uid = str(q.from_user.id)
    users = ensure_user(uid)
    now = int(time.time())
    if now - users[uid].get("last_daily", 0) >= DAILY_SECONDS:
        users[uid]["credits"] = users[uid].get("credits", 0) + DAILY_BONUS_AMOUNT
        users[uid]["last_daily"] = now
        write_json(USERS_FILE, users)
        await q.message.reply_text(DAILY_CLAIMED_MSG.format(amt=DAILY_BONUS_AMOUNT), parse_mode="Markdown")
    else:
        await q.message.reply_text("⏰ *You already claimed your daily bonus today.* Try again tomorrow.", parse_mode="Markdown")
    await q.message.reply_text("🔙 Back to Menu", reply_markup=back_to_menu_kb())

# ---------------- Generic callback handler ----------------
async def generic_callback(update: Update, context: CallbackContext):
    q = update.callback_query; await q.answer()
    data = q.data

    if data in ("phone_in", "phone_pk", "aadhaar", "inst", "ifsc", "vehicle_rc", "upi"):
        context.user_data["mode"] = data
        label = "RC/Vehicle" if data == "vehicle_rc" else data.upper()
        if data == "upi": label = "UPI ID (e.g. 9693331989@ybl)"
        await q.message.reply_text(f"➡️ *Send the {label} to search now.*", parse_mode="Markdown")
        return

    if data == "redeem":
        context.user_data["mode"] = "redeem_code"
        await q.message.reply_text("🎁 *Send your redeem code now.*", parse_mode="Markdown")
        return

    if data == "credits":
        users = read_json(USERS_FILE)
        cr = users.get(str(q.from_user.id), {}).get("credits", 0)
        if is_admin_user(q.from_user):
            await q.message.reply_text("💳 *Credits:* Unlimited (Admin)", parse_mode="Markdown")
        else:
            await q.message.reply_text(f"💳 *Your Credits:* *{cr}*", parse_mode="Markdown")
        return

    if data == "referral":
        await referral_callback(update, context); return
    if data == "help":
        await help_callback(update, context); return
    if data == "daily_bonus":
        await daily_bonus_callback(update, context); return
    if data == "admin_panel":
        if not is_admin_user(q.from_user):
            await q.message.reply_text("❌ *You are not authorized to use admin commands.*", parse_mode="Markdown")
            return
        await q.message.reply_text("⚙️ *Admin Panel*", parse_mode="Markdown", reply_markup=admin_panel_kb())
        return

    await q.message.reply_text("⚠️ *Unknown action.*", parse_mode="Markdown")

# ---------------- Message handler (search + admin states) ----------------
async def message_handler(update: Update, context: CallbackContext):
    user = update.effective_user; uid = str(user.id)
    ensure_user(uid)

    # admin interactive state machine
    admin_state = context.user_data.get("admin_state")
    if admin_state:
        if not is_admin_user(user):
            await update.message.reply_text("❌ *You are not authorized for admin actions.*", parse_mode="Markdown")
            context.user_data.pop("admin_state", None)
            return
        text = update.message.text.strip()

        # BAN
        if admin_state == "ban_waiting":
            try:
                target = str(int(text)); users = read_json(USERS_FILE)
                if target not in users:
                    await update.message.reply_text("❌ *User not found.*", parse_mode="Markdown", reply_markup=admin_action_back_buttons())
                else:
                    users[target]["banned"] = True; write_json(USERS_FILE, users)
                    await update.message.reply_text(f"🚫 *User `{target}` has been BANNED.*", parse_mode="Markdown", reply_markup=admin_action_back_buttons())
                    try: await context.bot.send_message(int(target), "🚫 You have been banned by the admin.")
                    except: pass
            except:
                await update.message.reply_text("❌ *Invalid user id.*", parse_mode="Markdown", reply_markup=admin_action_back_buttons())
            context.user_data.pop("admin_state", None); return

        # UNBAN
        if admin_state == "unban_waiting":
            try:
                target = str(int(text)); users = read_json(USERS_FILE)
                if target not in users:
                    await update.message.reply_text("❌ *User not found.*", parse_mode="Markdown", reply_markup=admin_action_back_buttons())
                else:
                    users[target]["banned"] = False; write_json(USERS_FILE, users)
                    await update.message.reply_text(f"✅ *User `{target}` has been UNBANNED.*", parse_mode="Markdown", reply_markup=admin_action_back_buttons())
                    try: await context.bot.send_message(int(target), "✅ You have been unbanned by the admin.")
                    except: pass
            except:
                await update.message.reply_text("❌ *Invalid user id.*", parse_mode="Markdown", reply_markup=admin_action_back_buttons())
            context.user_data.pop("admin_state", None); return

        # DEDUCT -1
        if admin_state == "deduct_waiting":
            try:
                target = str(int(text)); users = read_json(USERS_FILE)
                if target not in users:
                    await update.message.reply_text("❌ *User not found.*", parse_mode="Markdown", reply_markup=admin_action_back_buttons())
                else:
                    users[target]["credits"] = max(0, users[target].get("c
