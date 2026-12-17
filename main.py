import os
import re
import time
import json
import random
import pickle
import shutil
import asyncio
import logging
import io
from datetime import datetime
from collections import defaultdict

import yaml
from dotenv import load_dotenv
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    KeyboardButton,
    BotCommand,
    ChatMember,
    LinkPreviewOptions,
)
from telegram.constants import ParseMode, ChatMemberStatus
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

import httpx
from httpx_socks import AsyncProxyTransport
from python_socks.async_.asyncio import Proxy as SocksProxy
import socks
import socket

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException,
    NoSuchElementException,
    WebDriverException,
    StaleElementReferenceException,
)
from webdriver_manager.chrome import ChromeDriverManager

load_dotenv()

with open("config.yml", "r") as _f:
    _raw = _f.read()
for _k, _v in os.environ.items():
    _raw = _raw.replace(f"${{{_k}}}", _v)
CFG = yaml.safe_load(_raw)

TOKEN = CFG["bot"]["token"]
BRAND = CFG["bot"]["name"]
OWNER = CFG["bot"]["author"]
CONTACT = CFG["bot"].get("contact", "admin")
ADMIN_IDS = [int(x) for x in CFG["bot"].get("admin_ids", [])]

FORCE_JOIN_ENABLED = CFG.get("force_join", {}).get("enabled", False)
FORCE_CHANNEL = CFG["force_join"].get("channel", "")
FORCE_GROUP = CFG["force_join"].get("group", "")
FORCE_CHANNEL_URL = CFG["force_join"].get("channel_url", "")
FORCE_GROUP_URL = CFG["force_join"].get("group_url", "")

REFERRAL_ENABLED = CFG.get("referral", {}).get("enabled", True)
POINTS_PER_REF = CFG.get("referral", {}).get("points_per_ref", 100)
POINTS_PER_REPORT = CFG.get("referral", {}).get("points_per_report", 300)
BONUS_REF_COUNT = CFG.get("referral", {}).get("bonus_at_count", 3)
BONUS_REF_POINTS = CFG.get("referral", {}).get("bonus_points", 300)

HEADLESS = CFG["selenium"]["headless"]
WINDOW = CFG["selenium"]["window_size"]
IWAIT = CFG["selenium"]["implicit_wait"]
PLOAD = CFG["selenium"]["page_load_timeout"]
UA = CFG["selenium"]["user_agent"]
SOPTS = CFG["selenium"]["options"]

COOKIE_DIR = CFG["selenium"].get("cookie_dir", "cookies")
EXT_DIR = CFG["selenium"].get("extension_dir", "chrome_extensions")
os.makedirs(COOKIE_DIR, exist_ok=True)
os.makedirs(EXT_DIR, exist_ok=True)

IG_HOME = CFG["instagram"]["base_url"]
IG_LOGIN = CFG["instagram"]["login_url"]

D_MIN = CFG["reporting"]["request_delay_min"]
D_MAX = CFG["reporting"]["request_delay_max"]
RETRY = CFG["reporting"]["retry_delay"]
RETRIES = CFG["reporting"]["max_retries"]
REASONS = CFG["reporting"]["reasons"]
CAP = CFG["reporting"]["max_reports"]

PCFG = CFG.get("proxies", {})
PROXY_ENABLED = PCFG.get("enabled", False)
PROXY_LIST_FILE = PCFG.get("list_file", "proxies.txt")
PROXY_STATE_FILE = PCFG.get("state_file", "igx_proxy_state.json")
PROXY_CHECK_URL = PCFG.get("check_url", "https://api.ipify.org?format=json")
PROXY_CHECK_TIMEOUT = PCFG.get("check_timeout", 15)
PROXY_ROTATE = PCFG.get("rotate", "least_used")
PROXY_MAX_FAILS = PCFG.get("max_fails", 3)
PROXY_COOLDOWN = PCFG.get("cooldown", 600)
PROXY_AUTO_PRUNE = PCFG.get("auto_prune", True)
PROXY_REVALIDATE_EVERY = PCFG.get("revalidate_every", 1800)
PROXY_MAX_CHECK_CONCURRENT = PCFG.get("max_check_concurrent", 20)

ROT_MODE = CFG.get("rotation", {}).get("mode", "round_robin")
ACCOUNT_MAX_FAILS = CFG.get("rotation", {}).get("max_fails", 5)

TYPE_MAP = {
    "profile": ("👤", "Profile"),
    "post": ("🖼", "Post"),
    "reel": ("🎞", "Reel"),
    "story": ("📖", "Story"),
}

logging.basicConfig(
    level=getattr(logging, CFG["logging"]["level"], logging.INFO),
    format=CFG["logging"]["format"],
    datefmt=CFG["logging"]["date_format"],
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(
            f"{CFG['logging']['file_prefix']}_{datetime.now():%Y%m%d}.log"
        ),
    ],
)
log = logging.getLogger("igx")

DB_FILE = "igx_db.json"
USERS_FILE = "igx_users.json"
SESS_FILE = "igx_sess.json"
PRESET_FILE = "igx_presets.json"
ACCOUNT_FILE = "igx_account_state.json"
PROXY_STATE_FILE_FULL = "igx_proxy_state.json"

DB = {"stats": {}, "history": []}
USERS = {}
SESS = {}
PRESETS = defaultdict(dict)
ACCOUNT_STATE = {}
PROXY_STATE = {}


def safe_name(s):
    return re.sub(r"[^a-zA-Z0-9_.-]", "_", str(s))[:64]


def cookie_path(uid, u):
    return os.path.join(COOKIE_DIR, f"{safe_name(uid)}__{safe_name(u)}.pkl")


def persist_json(path, obj):
    try:
        with open(path, "w") as f:
            json.dump(obj, f, indent=2)
    except Exception as e:
        log.warning(f"persist {path} fail: {e}")


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def db_load():
    global DB, USERS, SESS, PRESETS, ACCOUNT_STATE, PROXY_STATE
    DB = load_json(DB_FILE, {"stats": {}, "history": []})
    USERS = load_json(USERS_FILE, {})
    SESS = load_json(SESS_FILE, {})
    PRESETS = defaultdict(dict, load_json(PRESET_FILE, {}))
    ACCOUNT_STATE = load_json(ACCOUNT_FILE, {})
    PROXY_STATE = load_json(PROXY_STATE_FILE_FULL, {})


def db_save():
    persist_json(DB_FILE, {"stats": DB["stats"], "history": DB["history"][-1000:]})
    persist_json(USERS_FILE, USERS)
    persist_json(SESS_FILE, SESS)
    persist_json(PRESET_FILE, dict(PRESETS))
    persist_json(ACCOUNT_FILE, ACCOUNT_STATE)
    persist_json(PROXY_STATE_FILE_FULL, PROXY_STATE)


def ensure_user(tg_user):
    uid = str(tg_user.id)
    if uid not in USERS:
        USERS[uid] = {
            "username": tg_user.username or "",
            "first_name": tg_user.first_name or "",
            "joined_at": time.time(),
            "premium": False,
            "premium_until": 0,
            "points": 0,
            "referred_by": None,
            "referrals": [],
            "verified_join": False,
            "total_reports": 0,
            "success_reports": 0,
            "ig_accounts": {},
            "last_seen": time.time(),
        }
    else:
        USERS[uid]["username"] = tg_user.username or USERS[uid].get("username", "")
        USERS[uid]["first_name"] = tg_user.first_name or USERS[uid].get("first_name", "")
        USERS[uid]["last_seen"] = time.time()
    return USERS[uid]


def is_admin(uid):
    return int(uid) in ADMIN_IDS


def is_premium(uid):
    u = USERS.get(str(uid))
    if not u or not u.get("premium"):
        return False
    if u.get("premium_until", 0) and u["premium_until"] < time.time():
        u["premium"] = False
        return False
    return True


def add_points(uid, amount, reason=""):
    u = USERS.get(str(uid))
    if not u:
        return
    u["points"] = u.get("points", 0) + amount
    log.info(f"user {uid} +{amount} pts ({reason}) → {u['points']}")


def bar(pct, w=24):
    f = int(pct * w / 100)
    return "▓" * f + "░" * (w - f)


SPIN = ["⣾", "⣽", "⣻", "⢿", "⡿", "⣟", "⣯", "⣷"]


def head(t):
    return (
        f"╭───────────────────────────╮\n"
        f"│  {t.center(23)}  │\n"
        f"╰───────────────────────────╯"
    )


class Proxy:
    def __init__(self, raw):
        self.raw = raw.strip()
        self.scheme = "socks5"
        self.host = ""
        self.port = ""
        self.user = ""
        self.password = ""
        self._parse()

    def _parse(self):
        s = self.raw
        if "://" in s:
            self.scheme, s = s.split("://", 1)
        self.scheme = self.scheme.lower()
        if self.scheme not in ("socks5", "socks5h", "socks4", "http", "https"):
            self.scheme = "socks5"
        if "@" in s:
            creds, host = s.rsplit("@", 1)
            if ":" in creds:
                self.user, self.password = creds.split(":", 1)
            else:
                self.user = creds
        else:
            host = s
        if ":" in host:
            self.host, self.port = host.rsplit(":", 1)
        else:
            self.host = host
        self.port = str(self.port).strip()

    def is_valid(self):
        return bool(self.host and self.port and self.port.isdigit())

    def key(self):
        return f"{self.scheme}://{self.host}:{self.port}"

    def requests_url(self):
        s = "socks5h" if self.scheme.startswith("socks") else "http"
        if self.user and self.password:
            return f"{s}://{self.user}:{self.password}@{self.host}:{self.port}"
        return f"{s}://{self.host}:{self.port}"

    def __repr__(self):
        return self.key()


async def verify_proxy_python_socks(proxy, timeout=10):
    try:
        socks_proxy = SocksProxy.from_url(proxy.requests_url())
        sock = await asyncio.wait_for(
            socks_proxy.connect(dest_host="api.ipify.org", dest_port=80),
            timeout=timeout,
        )
        sock.close()
        return True
    except Exception as e:
        log.debug(f"python_socks check failed for {proxy.key()}: {e}")
        return False


async def verify_proxy_httpx(proxy, timeout=PROXY_CHECK_TIMEOUT):
    try:
        transport = AsyncProxyTransport.from_url(proxy.requests_url())
        async with httpx.AsyncClient(transport=transport, timeout=timeout) as client:
            resp = await client.get(PROXY_CHECK_URL)
            if resp.status_code == 200:
                return True
    except Exception as e:
        log.debug(f"httpx check failed for {proxy.key()}: {e}")
    return False


def socket_check(proxy, timeout=10):
    try:
        s = socks.socksocket()
        s.set_proxy(
            socks.SOCKS5 if proxy.scheme.startswith("socks") else socks.HTTP,
            proxy.host,
            int(proxy.port),
            True,
            proxy.user or None,
            proxy.password or None,
        )
        s.settimeout(timeout)
        s.connect(("1.1.1.1", 80))
        s.close()
        return True
    except Exception as e:
        log.debug(f"socket check fail {proxy.key()}: {e}")
        return False


class ProxyManager:
    def __init__(self):
        self.active = []
        self.dead = []
        self.index = 0
        self.last_revalidate = 0
        self.lock = asyncio.Lock()

    def load_from_file(self):
        if not os.path.exists(PROXY_LIST_FILE):
            log.warning(f"proxy file missing: {PROXY_LIST_FILE}")
            return []
        out = []
        with open(PROXY_LIST_FILE) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                p = Proxy(line)
                if p.is_valid():
                    out.append(p)
                else:
                    log.warning(f"invalid proxy line: {line[:60]}")
        return out

    def prune_dead(self):
        pruned = [
            p
            for p in self.active
            if p.key() in PROXY_STATE and not PROXY_STATE[p.key()].get("dead", False)
        ]
        removed = len(self.active) - len(pruned)
        self.active = pruned
        return removed

    def persist_dead(self, proxy):
        key = proxy.key()
        PROXY_STATE.setdefault(key, {})
        PROXY_STATE[key]["dead"] = True
        PROXY_STATE[key]["died_at"] = time.time()
        persist_json(PROXY_STATE_FILE_FULL, PROXY_STATE)

    def persist_active(self, proxy, latency=None):
        key = proxy.key()
        s = PROXY_STATE.setdefault(key, {})
        s["dead"] = False
        s["fails"] = 0
        s["last_verified"] = time.time()
        if latency is not None:
            s["latency"] = latency
        s["banned_until"] = 0

    def persist_fail(self, proxy):
        key = proxy.key()
        s = PROXY_STATE.setdefault(key, {})
        s["fails"] = s.get("fails", 0) + 1
        if s["fails"] >= PROXY_MAX_FAILS:
            s["banned_until"] = time.time() + PROXY_COOLDOWN
            s["fails"] = 0

    async def refresh_all(self, force=False):
        async with self.lock:
            if not force and time.time() - self.last_revalidate < PROXY_REVALIDATE_EVERY:
                return
            log.info("revalidating all proxies...")
            raw = self.load_from_file()
            if not raw:
                self.active = []
                return
            sem = asyncio.Semaphore(PROXY_MAX_CHECK_CONCURRENT)

            async def check(p):
                async with sem:
                    if await verify_proxy_httpx(p):
                        return p, True, None
                    if await verify_proxy_python_socks(p):
                        return p, True, None
                    if socket_check(p):
                        return p, True, None
                    return p, False, None

            results = await asyncio.gather(*[check(p) for p in raw])
            alive, dead = [], []
            for proxy, ok, latency in results:
                if ok:
                    alive.append(proxy)
                    self.persist_active(proxy, latency)
                    log.info(f"✔ proxy {proxy.key()}")
                else:
                    dead.append(proxy)
                    self.persist_dead(proxy)
                    log.warning(f"✘ dead proxy {proxy.key()}")
            self.active = alive
            self.dead = dead
            self.last_revalidate = time.time()
            log.info(f"proxy refresh done: {len(alive)} alive, {len(dead)} dead")
            persist_json(PROXY_STATE_FILE_FULL, PROXY_STATE)

    def available(self):
        now = time.time()
        return [
            p
            for p in self.active
            if PROXY_STATE.get(p.key(), {}).get("banned_until", 0) <= now
        ]

    def get(self):
        if not self.active:
            return None
        avail = self.available()
        if not avail:
            return None
        if PROXY_ROTATE == "random":
            return random.choice(avail)
        if PROXY_ROTATE == "least_used":
            return min(
                avail,
                key=lambda p: PROXY_STATE.get(p.key(), {}).get("last_used", 0),
            )
        self.index = self.index % len(avail)
        chosen = avail[self.index]
        self.index += 1
        return chosen

    def mark_ok(self, proxy):
        if proxy is None:
            return
        s = PROXY_STATE.setdefault(proxy.key(), {})
        s["last_used"] = time.time()
        s["last_success"] = time.time()
        s["fails"] = 0

    def mark_fail(self, proxy):
        if proxy is None:
            return
        self.persist_fail(proxy)

    def stats(self):
        out = []
        for p in self.active:
            s = PROXY_STATE.get(p.key(), {})
            cd = max(int(s.get("banned_until", 0) - time.time()), 0)
            out.append(
                {
                    "key": p.key(),
                    "latency": s.get("latency", 0),
                    "fails": s.get("fails", 0),
                    "cooldown": cd,
                }
            )
        return out

    def __len__(self):
        return len(self.active)


PM = ProxyManager()


def build_chrome_extension(proxy):
    ext_id = f"igx_{int(time.time()*1000)}_{random.randint(1000,9999)}"
    path = os.path.join(EXT_DIR, ext_id)
    os.makedirs(path, exist_ok=True)
    manifest = {
        "version": "1.0.0",
        "manifest_version": 2,
        "name": "IG Proxy Auth",
        "permissions": [
            "proxy",
            "tabs",
            "unlimitedStorage",
            "storage",
            "<all_urls>",
            "webRequest",
            "webRequestBlocking",
        ],
        "background": {"scripts": ["background.js"]},
        "minimum_chrome_version": "22.0.0",
    }
    with open(os.path.join(path, "manifest.json"), "w") as f:
        json.dump(manifest, f)
    bg = (
        "var config = {\n"
        "  mode: 'fixed_servers',\n"
        "  rules: {\n"
        "    singleProxy: {\n"
        f"      scheme: '{proxy.scheme}',\n"
        f"      host: '{proxy.host}',\n"
        f"      port: parseInt({proxy.port})\n"
        "    },\n"
        "    bypassList: ['localhost']\n"
        "  }\n"
        "};\n"
        "chrome.proxy.settings.set({value: config, scope: 'regular'}, function() {});\n"
        "function callbackFn(details) {\n"
        "  return {\n"
        "    authCredentials: {\n"
        f"      username: '{proxy.user}',\n"
        f"      password: '{proxy.password}'\n"
        "    }\n"
        "  };\n"
        "}\n"
        "chrome.webRequest.onAuthRequired.addListener(\n"
        "  callbackFn,\n"
        "  {urls: ['<all_urls>']},\n"
        "  ['blocking']\n"
        ");\n"
    )
    with open(os.path.join(path, "background.js"), "w") as f:
        f.write(bg)
    return path


def cleanup_extension(path):
    try:
        shutil.rmtree(path, ignore_errors=True)
    except Exception:
        pass


def build_driver(proxy=None):
    o = Options()
    if HEADLESS:
        o.add_argument("--headless=new")
    o.add_argument(f"--window-size={WINDOW}")
    for opt in SOPTS:
        o.add_argument(opt)
    o.add_experimental_option("excludeSwitches", ["enable-automation"])
    o.add_experimental_option("useAutomationExtension", False)
    o.add_argument(f"user-agent={UA}")
    o.add_argument("--disable-gpu")
    o.add_argument("--log-level=3")
    ext_path = None
    if proxy and proxy.scheme.startswith("socks"):
        ext_path = build_chrome_extension(proxy)
        o.add_argument(f"--load-extension={ext_path}")
    elif proxy:
        auth = ""
        if proxy.user and proxy.password:
            auth = f"{proxy.user}:{proxy.password}@"
        o.add_argument(f"--proxy-server={proxy.scheme}://{auth}{proxy.host}:{proxy.port}")
        o.add_argument("--ignore-certificate-errors")
    d = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=o)
    d.implicitly_wait(IWAIT)
    d.set_page_load_timeout(PLOAD)
    d._igx_ext = ext_path
    return d


def close_driver(d):
    try:
        d.quit()
    except Exception:
        pass
    ext = getattr(d, "_igx_ext", None)
    if ext:
        cleanup_extension(ext)


def pause(a=D_MIN, b=D_MAX):
    time.sleep(random.uniform(a, b))


def click(d, by, val, t=10, r=2):
    for i in range(r):
        try:
            el = WebDriverWait(d, t).until(EC.element_to_be_clickable((by, val)))
            d.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
            time.sleep(random.uniform(0.3, 0.8))
            try:
                el.click()
            except WebDriverException:
                d.execute_script("arguments[0].click();", el)
            return True
        except (TimeoutException, NoSuchElementException, StaleElementReferenceException):
            if i == r - 1:
                return False
            time.sleep(0.4)
    return False


def click_any(d, sels, t=8):
    for by, val in sels:
        try:
            els = WebDriverWait(d, t).until(
                EC.presence_of_all_elements_located((by, val))
            )
            for el in els:
                try:
                    if el.is_displayed():
                        d.execute_script(
                            "arguments[0].scrollIntoView({block:'center'});", el
                        )
                        time.sleep(random.uniform(0.3, 0.7))
                        try:
                            el.click()
                        except WebDriverException:
                            d.execute_script("arguments[0].click();", el)
                        return True
                except Exception:
                    continue
        except (TimeoutException, NoSuchElementException):
            continue
    retur
