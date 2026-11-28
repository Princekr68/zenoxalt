"""
================================================================================
👑 ZENOXALT OFFICIAL STORE BOT (@Zenoxalt_bot) — CLEAN ELITE v2.0
================================================================================
Upgraded & Bug-Fixed Edition:
1. Clean Elite UI: Bold title, single divider line, clean blockquote cards,
   and Bot API 9.4+ colored buttons (with safe auto-fallback on older aiogram).
2. 6 Full Store Categories:
   - 🌍 International Telegram Accounts
   - 🎮 Game IDs & Top-Up (BGMI, Free Fire, UC, Diamonds, Valorant/CODM)
   - ₿ Cryptocurrency & USDT Deals (USDT, TON, SOL/TRX, BTC/ETH)
   - 🪙 Telegram Coins, Stars & Premium (Stars, TON/Fragment Coins, Premium)
   - 🚀 SMM Panel Services (Telegram, Instagram, YouTube)
   - 🎬 OTT & Digital Subscriptions (Netflix, Spotify, YT Premium, Canva, AI)
3. Triple Payment System:
   - 📱 UPI Payment (Dynamic NPCI UPI QR + Copyable UPI ID + Screenshot / UTR)
   - ⭐ Telegram Stars (XTR Native Checkout + Instant Auto Star Log)
   - 🪙 Telegram Coin / Crypto (TON / USDT Checkout + TX Hash / Screenshot)
4. Persistent SQLite Database (`zenoxalt_bot.db`):
   - Orders, verified channel users, and active checkouts survive bot restarts.
5. Admin Approval Panel (`/admin`) & Buyer Order Tracking (`/myorders`):
   - Prevents fake proof spam; Admin approves/rejects UPI & Crypto proofs with
     1-tap inline buttons before posting verified proofs to Baba Logs.
================================================================================
"""

from __future__ import annotations

import asyncio
import html
import io
import logging
import os
import re
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, unquote

from aiohttp import web
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatMemberStatus, ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BotCommand,
    BotCommandScopeDefault,
    BufferedInputFile,
    CallbackQuery,
    ChatJoinRequest,
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)

# Optional QR generator for dynamic UPI QR codes
try:
    import qrcode

    HAS_QRCODE = True
except ImportError:
    HAS_QRCODE = False


# ==============================================================================
# 🔐 1. STRICT .ENV LOADER & AUTOMATIC URL CLEANER
# ==============================================================================
BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"
DB_PATH = BASE_DIR / "zenoxalt_bot.db"
load_dotenv(dotenv_path=ENV_PATH)


def clean_tg_url(raw_url: str, fallback: str = "") -> str:
    """
    Removes accidental `https://www.google.com/search?q=` wrappers or `\\` escapes
    that sometimes get pasted into `.env`, ensuring Telegram links open natively.
    """
    val = (raw_url or fallback).strip()
    if "google.com/search?q=" in val:
        val = val.split("google.com/search?q=", 1)[-1]
    val = unquote(val).replace("\\_", "_").strip()
    if val.startswith("@"):
        val = f"https://t.me/{val.lstrip('@')}"
    return val


def get_required_env(key: str) -> str:
    val = os.getenv(key, "").strip()
    if not val or val.startswith("YOUR_"):
        print("\n" + "=" * 72)
        print(f"❌ MISSING PRIVATE CONFIG IN .env FILE: '{key}'")
        print("=" * 72)
        print(f"👉 Please open (or create) the '.env' file in your bot folder:\n   {ENV_PATH}")
        print("👉 You can copy '.env.example' to '.env' and fill in your real values.")
        print(f"👉 Set {key}=... and save (Ctrl+S).")
        print("=" * 72 + "\n")
        sys.exit(1)
    return val


def get_int_env(key: str, default: int) -> int:
    raw = os.getenv(key, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        print(f"❌ INVALID INTEGER IN .env FOR '{key}': {raw!r} (using default {default})")
        return default


BOT_TOKEN = get_required_env("BOT_TOKEN")

# Updates Channel (@tech_babaengineer)
UPDATES_CHANNEL_ID = os.getenv("UPDATES_CHANNEL_ID", "@tech_babaengineer").strip().replace("\\_", "_")
UPDATES_CHANNEL_HANDLE = os.getenv("UPDATES_CHANNEL_HANDLE", "@tech_babaengineer").strip().replace("\\_", "_")
UPDATES_CHANNEL_URL = clean_tg_url(
    os.getenv("UPDATES_CHANNEL_URL", ""),
    fallback=f"https://t.me/{UPDATES_CHANNEL_HANDLE.lstrip('@')}",
)

# Private Payment Proofs Channel (Baba Logs)
PAYMENT_PROOF_CHANNEL_ID = get_int_env("PAYMENT_PROOF_CHANNEL_ID", -1001234567890)
PAYMENT_PROOF_TITLE = os.getenv("PAYMENT_PROOF_TITLE", "Baba Logs").strip() or "Baba Logs"
PAYMENT_PROOF_INVITE_URL = clean_tg_url(
    os.getenv("PAYMENT_PROOF_INVITE_URL", ""),
    fallback="https://t.me/+bXSNHtoZjcw5Y2E1",
)
AUTO_APPROVE_JOIN_REQUEST = os.getenv("AUTO_APPROVE_JOIN_REQUEST", "false").strip().lower() == "true"

# Admin, Support & Payment Details
ADMIN_USER_ID = get_int_env("ADMIN_USER_ID", 1234567890)
SUPPORT_HANDLE = os.getenv("SUPPORT_HANDLE", "@tech_babaengineer").strip().replace("\\_", "_")
UPI_ID = get_required_env("UPI_ID")
UPI_PAYEE_NAME = os.getenv("UPI_PAYEE_NAME", "Zenoxalt Official Store").strip() or "Zenoxalt Official Store"

# Optional TON / USDT Wallet Addresses for Telegram Coin & Crypto Payment
TON_WALLET_ADDRESS = os.getenv("TON_WALLET_ADDRESS", "").strip()
USDT_TRC20_ADDRESS = os.getenv("USDT_TRC20_ADDRESS", "").strip()

# Independent Switches in .env
STRICT_STORE_VERIFICATION = os.getenv("STRICT_STORE_VERIFICATION", "true").strip().lower() == "true"
STRICT_SMM_VERIFICATION = os.getenv("STRICT_SMM_VERIFICATION", "false").strip().lower() == "true"
AUTO_POST_UPI_PROOF = os.getenv("AUTO_POST_UPI_PROOF", "false").strip().lower() == "true"


# ==============================================================================
# 🗄️ 2. PERSISTENT SQLITE DATABASE (USERS, ORDERS & CHECKOUT STATES)
# ==============================================================================
def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_db() -> None:
    with closing(get_db()) as conn, conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                verified_proofs INTEGER DEFAULT 0,
                updated_at TEXT
            );

            CREATE TABLE IF NOT EXISTS pending_checkouts (
                user_id INTEGER PRIMARY KEY,
                order_id TEXT NOT NULL,
                product_key TEXT NOT NULL,
                payment_method TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS orders (
                order_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                username TEXT,
                first_name TEXT,
                product_key TEXT NOT NULL,
                product_name TEXT NOT NULL,
                category TEXT NOT NULL,
                payment_method TEXT NOT NULL,
                amount_inr INTEGER DEFAULT 0,
                amount_stars INTEGER DEFAULT 0,
                amount_crypto TEXT DEFAULT '',
                delivery_info TEXT DEFAULT '',
                utr_or_hash TEXT DEFAULT '',
                proof_file_id TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )


def upsert_user(user_id: int, username: str | None, first_name: str | None, verified_proofs: bool | None = None) -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with closing(get_db()) as conn, conn:
        row = conn.execute("SELECT verified_proofs FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO users (user_id, username, first_name, verified_proofs, updated_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, username or "", first_name or "User", 1 if verified_proofs else 0, now),
            )
        else:
            new_vp = row["verified_proofs"] if verified_proofs is None else (1 if verified_proofs else 0)
            conn.execute(
                "UPDATE users SET username = ?, first_name = ?, verified_proofs = ?, updated_at = ? WHERE user_id = ?",
                (username or "", first_name or "User", new_vp, now, user_id),
            )


def is_user_proof_verified_db(user_id: int) -> bool:
    with closing(get_db()) as conn:
        row = conn.execute("SELECT verified_proofs FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return bool(row and row["verified_proofs"] == 1)


def set_pending_checkout(user_id: int, order_id: str, product_key: str, payment_method: str) -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with closing(get_db()) as conn, conn:
        conn.execute(
            """
            INSERT INTO pending_checkouts (user_id, order_id, product_key, payment_method, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                order_id = excluded.order_id,
                product_key = excluded.product_key,
                payment_method = excluded.payment_method,
                created_at = excluded.created_at
            """,
            (user_id, order_id, product_key, payment_method, now),
        )


def get_pending_checkout(user_id: int) -> sqlite3.Row | None:
    with closing(get_db()) as conn:
        return conn.execute("SELECT * FROM pending_checkouts WHERE user_id = ?", (user_id,)).fetchone()


def clear_pending_checkout(user_id: int) -> None:
    with closing(get_db()) as conn, conn:
        conn.execute("DELETE FROM pending_checkouts WHERE user_id = ?", (user_id,))


def create_order(
    order_id: str,
    user_id: int,
    username: str | None,
    first_name: str | None,
    product_key: str,
    product_name: str,
    category: str,
    payment_method: str,
    amount_inr: int = 0,
    amount_stars: int = 0,
    amount_crypto: str = "",
    delivery_info: str = "",
    utr_or_hash: str = "",
    proof_file_id: str = "",
    status: str = "pending",
) -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with closing(get_db()) as conn, conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO orders (
                order_id, user_id, username, first_name, product_key, product_name,
                category, payment_method, amount_inr, amount_stars, amount_crypto,
                delivery_info, utr_or_hash, proof_file_id, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_id,
                user_id,
                username or "",
                first_name or "User",
                product_key,
                product_name,
                category,
                payment_method,
                amount_inr,
                amount_stars,
                amount_crypto,
                delivery_info,
                utr_or_hash,
                proof_file_id,
                status,
                now,
                now,
            ),
        )


def get_order(order_id: str) -> sqlite3.Row | None:
    with closing(get_db()) as conn:
        return conn.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()


def update_order_status(order_id: str, status: str) -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with closing(get_db()) as conn, conn:
        conn.execute("UPDATE orders SET status = ?, updated_at = ? WHERE order_id = ?", (status, now, order_id))


def get_user_orders(user_id: int, limit: int = 10) -> list[sqlite3.Row]:
    with closing(get_db()) as conn:
        return conn.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()


def get_pending_orders(limit: int = 10) -> list[sqlite3.Row]:
    with closing(get_db()) as conn:
        return conn.execute(
            "SELECT * FROM orders WHERE status = 'pending' ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()


def get_admin_stats() -> dict[str, int]:
    with closing(get_db()) as conn:
        total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        pending_cnt = conn.execute("SELECT COUNT(*) FROM orders WHERE status = 'pending'").fetchone()[0]
        completed_cnt = conn.execute("SELECT COUNT(*) FROM orders WHERE status = 'completed'").fetchone()[0]
        rejected_cnt = conn.execute("SELECT COUNT(*) FROM orders WHERE status = 'rejected'").fetchone()[0]
        rev_inr = conn.execute(
            "SELECT COALESCE(SUM(amount_inr), 0) FROM orders WHERE status = 'completed' AND payment_method != 'stars'"
        ).fetchone()[0]
        rev_stars = conn.execute(
            "SELECT COALESCE(SUM(amount_stars), 0) FROM orders WHERE status = 'completed' AND payment_method = 'stars'"
        ).fetchone()[0]
    return {
        "users": total_users,
        "pending": pending_cnt,
        "completed": completed_cnt,
        "rejected": rejected_cnt,
        "rev_inr": rev_inr,
        "rev_stars": rev_stars,
    }


# ==============================================================================
# 📦 3. MULTI-CATEGORY STORE CATALOG (6 CATEGORIES, 28 PRODUCTS)
# ==============================================================================
CATEGORIES: dict[str, dict] = {
    "accounts": {
        "title": "🌍 International TG Accounts",
        "banner_title": "🌍 ZENOXALT • INTERNATIONAL TG ACCOUNTS",
        "subtitle": "24/7 automated fresh & aged Telegram accounts with instant OTP/session delivery.",
        "assurance": "100% verified physical SIM Telegram accounts",
        "hint": "Optional: Add any note in your payment screenshot caption.",
        "strict_key": "store",
        "items": {
            "acc_usa": {
                "name": "🇺🇸 USA (+1) Fresh Account",
                "desc": "High-trust US physical SIM registered Telegram account with instant session/OTP.",
                "inr": 89,
                "stars": 45,
                "usdt": "1.10 USDT",
                "stock": "42 Units",
            },
            "acc_uk": {
                "name": "🇬🇧 UK (+44) Aged Account",
                "desc": "Aged UK Telegram account with zero spam-block history & 2FA ready.",
                "inr": 119,
                "stars": 60,
                "usdt": "1.45 USDT",
                "stock": "19 Units",
            },
            "acc_ind": {
                "name": "🇮🇳 India (+91) High-Trust Account",
                "desc": "Clean Indian (+91) verified account with high longevity & instant login.",
                "inr": 69,
                "stars": 35,
                "usdt": "0.85 USDT",
                "stock": "85 Units",
            },
            "acc_can": {
                "name": "🇨🇦 Canada (+1) Elite Account",
                "desc": "Premium Canadian account ideal for business & channel management.",
                "inr": 99,
                "stars": 50,
                "usdt": "1.20 USDT",
                "stock": "27 Units",
            },
        },
    },
    "games": {
        "title": "🎮 Game IDs & Top-Up",
        "banner_title": "🎮 ZENOXALT • GAME IDs & TOP-UP STORE",
        "subtitle": "Verified BGMI, Free Fire Max, Valorant & CODM accounts plus instant UC & Diamond top-ups.",
        "assurance": "Safe login handover & instant UID top-up guarantee",
        "hint": "Tip: Include your Game UID / Server in your payment screenshot caption or UTR message.",
        "strict_key": "store",
        "items": {
            "game_bgmi_id": {
                "name": "🔥 BGMI Ranked Account (Lvl 60+)",
                "desc": "Clean BGMI ID with Mythic outfits, gun skins, Ace history & full email/social transfer.",
                "inr": 499,
                "stars": 250,
                "usdt": "5.90 USDT",
                "stock": "6 IDs Left",
            },
            "game_ff_id": {
                "name": "🔫 Free Fire Max Rare ID",
                "desc": "High-level Free Fire Max ID with Evo skins, elite bundles & safe bind transfer.",
                "inr": 399,
                "stars": 200,
                "usdt": "4.75 USDT",
                "stock": "9 IDs Left",
            },
            "game_bgmi_uc": {
                "name": "💎 BGMI 660 UC Instant Top-Up",
                "desc": "Direct official UID top-up — no password needed! Delivered within 5–10 minutes.",
                "inr": 749,
                "stars": 375,
                "usdt": "8.90 USDT",
                "stock": "Instant UID",
            },
            "game_ff_dia": {
                "name": "💠 Free Fire 520 Diamonds Top-Up",
                "desc": "Fast & safe Player UID Diamond top-up with bonus event eligibility.",
                "inr": 380,
                "stars": 190,
                "usdt": "4.50 USDT",
                "stock": "Instant UID",
            },
            "game_val_codm": {
                "name": "🎯 Valorant / CODM Ranked Starter ID",
                "desc": "Competitive-ready account with unlocked agents/skins & full recovery access.",
                "inr": 349,
                "stars": 175,
                "usdt": "4.15 USDT",
                "stock": "11 IDs Left",
            },
        },
    },
    "crypto": {
        "title": "₿ Cryptocurrency & USDT",
        "banner_title": "₿ ZENOXALT • CRYPTOCURRENCY & USDT DESK",
        "subtitle": "Fast, trusted INR-to-Crypto packs for USDT, TON, Solana, TRX gas & micro crypto vouchers.",
        "assurance": "Direct on-chain transfer with live TX hash proof",
        "hint": "Important: Mention your Wallet Address & Network (TRC20/BEP20/TON) in your payment caption!",
        "strict_key": "store",
        "items": {
            "cry_usdt_5": {
                "name": "💵 USDT (TRC20 / BEP20) — $5 Pack",
                "desc": "Instant 5 USDT sent directly to your Binance, Trust Wallet, or Telegram Wallet.",
                "inr": 465,
                "stars": 235,
                "usdt": "5.25 USDT",
                "stock": "Instant On-Chain",
            },
            "cry_usdt_10": {
                "name": "💵 USDT (TRC20 / BEP20) — $10 Pack",
                "desc": "Best-rate 10 USDT direct wallet transfer with zero hidden fee.",
                "inr": 920,
                "stars": 460,
                "usdt": "10.30 USDT",
                "stock": "Instant On-Chain",
            },
            "cry_ton_2": {
                "name": "💎 TON Coin (Telegram Network) — 2 TON",
                "desc": "2 TON sent to your Tonkeeper or @wallet address for Fragment, NFTs & mini-apps.",
                "inr": 899,
                "stars": 450,
                "usdt": "10.50 USDT",
                "stock": "Fast Transfer",
            },
            "cry_gas_pack": {
                "name": "⚡ TRX / Solana (SOL) Gas Fee Pack",
                "desc": "Quick gas-fee top-up in TRX or SOL so your wallet transactions never get stuck.",
                "inr": 299,
                "stars": 150,
                "usdt": "3.55 USDT",
                "stock": "24/7 Live",
            },
            "cry_btc_voucher": {
                "name": "₿ BTC / ETH Micro Top-Up Voucher",
                "desc": "Verified BTC or ETH micro-pack delivered directly to your wallet or exchange ID.",
                "inr": 599,
                "stars": 300,
                "usdt": "7.10 USDT",
                "stock": "Available",
            },
        },
    },
    "tg_coins": {
        "title": "🪙 Telegram Coins & Stars",
        "banner_title": "🪙 ZENOXALT • TELEGRAM COINS, STARS & PREMIUM",
        "subtitle": "Buy Telegram Stars, Fragment/TON Coins & Telegram Premium gifts via UPI — no KYC needed!",
        "assurance": "Official Fragment & Telegram direct gift delivery",
        "hint": "Important: Include your Telegram @username in your payment screenshot caption!",
        "strict_key": "store",
        "items": {
            "coin_stars_100": {
                "name": "⭐ 100 Telegram Stars (Direct Gift)",
                "desc": "100 official Telegram Stars credited directly to your @username via Fragment.",
                "inr": 189,
                "stars": 100,
                "usdt": "2.25 USDT",
                "stock": "Instant Gift",
            },
            "coin_stars_500": {
                "name": "⭐ 500 Telegram Stars (Bulk Discount)",
                "desc": "500 official Telegram Stars for bots, mini-apps, channel boosts & paid posts.",
                "inr": 899,
                "stars": 500,
                "usdt": "10.60 USDT",
                "stock": "Instant Gift",
            },
            "coin_ton_frag": {
                "name": "🪙 Telegram Coin / Fragment Pack (1 TON)",
                "desc": "1 TON Telegram Coin credited directly to your Telegram Wallet / Tonkeeper.",
                "inr": 479,
                "stars": 240,
                "usdt": "5.65 USDT",
                "stock": "Instant",
            },
            "coin_prem_1m": {
                "name": "👑 Telegram Premium (1 Month Gift)",
                "desc": "Official 1-month Telegram Premium gift link — no login required, 100% safe.",
                "inr": 349,
                "stars": 175,
                "usdt": "4.15 USDT",
                "stock": "In Stock",
            },
            "coin_prem_3m": {
                "name": "👑 Telegram Premium (3 Months Gift)",
                "desc": "Official 3-month Telegram Premium gift delivered directly to your @username.",
                "inr": 949,
                "stars": 475,
                "usdt": "11.20 USDT",
                "stock": "Best Value",
            },
        },
    },
    "smm": {
        "title": "🚀 SMM Panel Services",
        "banner_title": "🚀 ZENOXALT • SMM PANEL SERVICES",
        "subtitle": "Boost your Telegram, Instagram & YouTube channels with 24/7 high-retention delivery.",
        "assurance": "30-Day Non-Drop Refill Guarantee",
        "hint": "Tip: Include your Channel / Post / Profile link in your payment screenshot caption!",
        "strict_key": "smm",
        "items": {
            "smm_tg_mem": {
                "name": "📢 1,000 Telegram Non-Drop Members",
                "desc": "High-quality real-looking members for public or private channels (30-Day Refill).",
                "inr": 79,
                "stars": 40,
                "usdt": "0.95 USDT",
                "stock": "Instant Start",
            },
            "smm_tg_views": {
                "name": "⚡ 5,000 Telegram Post Views + Reactions",
                "desc": "Ultra-fast post views + positive emoji reactions on your latest posts.",
                "inr": 49,
                "stars": 25,
                "usdt": "0.60 USDT",
                "stock": "Super Fast",
            },
            "smm_ig_fol": {
                "name": "📸 1,000 Instagram Real HQ Followers",
                "desc": "High-retention Instagram profile followers with profile pictures & stories.",
                "inr": 99,
                "stars": 50,
                "usdt": "1.20 USDT",
                "stock": "30D Refill",
            },
            "smm_yt_pack": {
                "name": "▶️ 1,000 YouTube HQ Views + Likes",
                "desc": "Organic-style watch time views + likes safe for monetized channels.",
                "inr": 89,
                "stars": 45,
                "usdt": "1.10 USDT",
                "stock": "Monetizable",
            },
        },
    },
    "ott": {
        "title": "🎬 OTT & Digital Subs",
        "banner_title": "🎬 ZENOXALT • OTT & DIGITAL SUBSCRIPTIONS",
        "subtitle": "Affordable 4K OTT profiles, music streaming, design tools & AI subscriptions.",
        "assurance": "Full-period replacement warranty on all subscriptions",
        "hint": "Tip: Mention your email ID (for invite-based plans like YT/Canva) in the caption.",
        "strict_key": "store",
        "items": {
            "ott_netflix": {
                "name": "📺 Netflix 4K Private Profile (1 Month)",
                "desc": "PIN-locked Ultra HD 4K private profile on TV, Mobile & Laptop with full warranty.",
                "inr": 149,
                "stars": 75,
                "usdt": "1.80 USDT",
                "stock": "Instant",
            },
            "ott_spotify": {
                "name": "🎵 Spotify Premium (1 Month)",
                "desc": "Ad-free high-quality music streaming upgraded directly on your account.",
                "inr": 79,
                "stars": 40,
                "usdt": "0.95 USDT",
                "stock": "Available",
            },
            "ott_yt_prem": {
                "name": "▶️ YouTube Premium (1 Month Invite)",
                "desc": "Ad-free YouTube + YouTube Music on your own Gmail via official family invite.",
                "inr": 69,
                "stars": 35,
                "usdt": "0.85 USDT",
                "stock": "Instant Invite",
            },
            "ott_canva": {
                "name": "🎨 Canva Pro Team Invite (1 Year)",
                "desc": "Unlock all Pro templates, Brand Kit & Magic Studio on your own Canva email.",
                "inr": 99,
                "stars": 50,
                "usdt": "1.20 USDT",
                "stock": "In Stock",
            },
            "ott_ai_tools": {
                "name": "🤖 AI Productivity Pro Access (1 Month)",
                "desc": "Premium AI writing, coding & study tools access with instant credentials.",
                "inr": 249,
                "stars": 125,
                "usdt": "2.95 USDT",
                "stock": "Limited Slots",
            },
        },
    },
}

# Build flat lookup map: {product_key: {..., "category": cat_key, "strict_key": ...}}
ALL_CATALOG: dict[str, dict] = {}
for _cat_key, _cat_data in CATEGORIES.items():
    for _prod_key, _prod in _cat_data["items"].items():
        ALL_CATALOG[_prod_key] = {
            **_prod,
            "category": _cat_key,
            "strict_key": _cat_data["strict_key"],
        }


# ==============================================================================
# 🎨 4. CLEAN ELITE UI & SAFE HELPERS (ZERO CRASH ON ANY AIOGRAM 3.x)
# ==============================================================================
SUPPORTS_BUTTON_STYLE = "style" in getattr(InlineKeyboardButton, "model_fields", {})


def escape_html(text: str | None) -> str:
    if not text:
        return "User"
    return html.escape(str(text), quote=True)


def mask_name(first_name: str | None) -> str:
    clean = (first_name or "User").strip()
    prefix = clean[:3] if len(clean) >= 3 else clean
    return f"{escape_html(prefix)}***"


def styled_btn(text: str, style: str | None = None, **kwargs) -> InlineKeyboardButton:
    """
    Uses Bot API 9.4+ `style` ('primary' = Blue, 'success' = Green, 'danger' = Red)
    when supported by the installed aiogram version, and safely falls back otherwise.
    """
    if style and SUPPORTS_BUTTON_STYLE:
        try:
            return InlineKeyboardButton(text=text, style=style, **kwargs)
        except Exception:
            pass
    return InlineKeyboardButton(text=text, **kwargs)


async def safe_edit_or_send(
    callback: CallbackQuery,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    disable_web_page_preview: bool = True,
) -> None:
    """
    Safely updates the message on callback clicks:
    - If current message is a photo/media (e.g., UPI QR), deletes it cleanly and sends a new text message.
    - Ignores 'message is not modified' errors instead of crashing.
    """
    msg = callback.message
    if not msg:
        return

    if msg.photo or msg.document or msg.text is None:
        try:
            await msg.delete()
        except Exception:
            pass
        await msg.answer(
            text=text,
            reply_markup=reply_markup,
            disable_web_page_preview=disable_web_page_preview,
        )
        return

    try:
        await msg.edit_text(
            text=text,
            reply_markup=reply_markup,
            disable_web_page_preview=disable_web_page_preview,
        )
    except TelegramBadRequest as exc:
        if "message is not modified" in str(exc).lower():
            return
        await msg.answer(
            text=text,
            reply_markup=reply_markup,
            disable_web_page_preview=disable_web_page_preview,
        )


def get_welcome_text(first_name: str | None) -> str:
    safe_name = escape_html(first_name)
    return (
        "👑 <b>ZENOXALT STORE • OFFICIAL PLATFORM</b> ⚡\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"Welcome, <b>{safe_name}</b>! ⭐\n\n"
        "All-in-one store for <b>Telegram Accounts, Game IDs, Crypto/USDT, "
        "Telegram Coins &amp; Stars, SMM Services &amp; OTT</b> — with instant "
        "<b>UPI, Stars &amp; Crypto</b> checkout!\n\n"
        "<blockquote>"
        f"📢 <b>Official Updates:</b> {UPDATES_CHANNEL_HANDLE}\n"
        f"💳 <b>Payment Proofs:</b> <a href=\"{PAYMENT_PROOF_INVITE_URL}\">{escape_html(PAYMENT_PROOF_TITLE)}</a>\n"
        "🛡️ <b>Quality Assurance:</b> 100% verified digital delivery"
        "</blockquote>\n\n"
        "👉 <i>Join both channels below and tap <b>Verify &amp; Enter Store</b>:</i>"
    )


def get_welcome_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                styled_btn(
                    text="📢 1. Join Updates Channel ↗️",
                    url=UPDATES_CHANNEL_URL,
                    style="primary",
                )
            ],
            [
                styled_btn(
                    text="💳 2. Join Payment Proofs ↗️",
                    url=PAYMENT_PROOF_INVITE_URL,
                    style="primary",
                )
            ],
            [
                styled_btn(
                    text="✅ Verify & Enter Full Store",
                    callback_data="verify_enter_store",
                    style="success",
                )
            ],
            [
                styled_btn(
                    text="🚀 SMM Panel",
                    callback_data="cat_smm",
                    style="primary",
                ),
                styled_btn(
                    text="📦 My Orders",
                    callback_data="my_orders",
                    style="primary",
                ),
            ],
        ]
    )


def get_store_hub_text() -> str:
    return (
        "👑 <b>ZENOXALT STORE • ALL CATEGORIES</b> ⚡\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "✅ <b>Access Unlocked!</b> Pick a category below to browse live deals.\n\n"
        "<blockquote>"
        "🌍 <b>TG Accounts</b> • 🎮 <b>Game IDs &amp; UC/Diamonds</b>\n"
        "₿ <b>Crypto &amp; USDT</b> • 🪙 <b>Telegram Coins &amp; Stars</b>\n"
        "🚀 <b>SMM Panel</b> • 🎬 <b>OTT &amp; Digital Subs</b>\n"
        "💳 <b>Payments:</b> UPI QR/ID • Telegram Stars • TON/USDT"
        "</blockquote>\n\n"
        "👇 <i>Choose a category below:</i>"
    )


def get_store_hub_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                styled_btn(text="🌍 TG Accounts", callback_data="cat_accounts", style="primary"),
                styled_btn(text="🎮 Game IDs & Top-Up", callback_data="cat_games", style="primary"),
            ],
            [
                styled_btn(text="₿ Crypto & USDT", callback_data="cat_crypto", style="primary"),
                styled_btn(text="🪙 TG Coins & Stars", callback_data="cat_tg_coins", style="success"),
            ],
            [
                styled_btn(text="🚀 SMM Panel", callback_data="cat_smm", style="primary"),
                styled_btn(text="🎬 OTT & Digital", callback_data="cat_ott", style="primary"),
            ],
            [
                styled_btn(text="📦 My Orders", callback_data="my_orders"),
                styled_btn(text="📱 UPI & Pay Info", callback_data="info_qr_pay"),
            ],
            [
                styled_btn(text=f"💳 {PAYMENT_PROOF_TITLE} ↗️", url=PAYMENT_PROOF_INVITE_URL),
                styled_btn(text="🏠 Home", callback_data="back_home"),
            ],
        ]
    )


def get_category_text(cat_key: str) -> str:
    cat = CATEGORIES[cat_key]
    return (
        f"<b>{cat['banner_title']}</b> ⚡\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{cat['subtitle']}\n\n"
        "<blockquote>"
        f"📢 <b>Official Updates:</b> {UPDATES_CHANNEL_HANDLE}\n"
        f"💳 <b>Payment Proofs:</b> <a href=\"{PAYMENT_PROOF_INVITE_URL}\">{escape_html(PAYMENT_PROOF_TITLE)}</a>\n"
        f"🛡️ <b>Assurance:</b> {cat['assurance']}"
        "</blockquote>\n\n"
        "👇 <i>Select a package below to checkout via UPI, Stars, or Crypto:</i>"
    )


def get_category_keyboard(cat_key: str) -> InlineKeyboardMarkup:
    cat = CATEGORIES[cat_key]
    rows: list[list[InlineKeyboardButton]] = []
    for prod_key, item in cat["items"].items():
        rows.append(
            [
                styled_btn(
                    text=f"{item['name']} • ₹{item['inr']} / ⭐{item['stars']}",
                    callback_data=f"select_{prod_key}",
                    style="primary",
                )
            ]
        )
    rows.append(
        [
            styled_btn(text="🗂️ All Categories", callback_data="enter_verified_store", style="success"),
            styled_btn(text="📦 My Orders", callback_data="my_orders"),
        ]
    )
    rows.append(
        [
            styled_btn(text="⭐ Star Log Info", callback_data="info_star_log"),
            styled_btn(text="📱 UPI Pay Info", callback_data="info_qr_pay"),
        ]
    )
    rows.append(
        [
            styled_btn(text=f"💳 {PAYMENT_PROOF_TITLE} ↗️", url=PAYMENT_PROOF_INVITE_URL),
            styled_btn(text="🏠 Home", callback_data="back_home"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_checkout_keyboard(product_key: str) -> InlineKeyboardMarkup:
    item = ALL_CATALOG[product_key]
    cat_key = item["category"]
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                styled_btn(
                    text=f"📱 Pay via UPI (QR / UPI ID) • ₹{item['inr']}.00",
                    callback_data=f"pay_qr_{product_key}",
                    style="success",
                )
            ],
            [
                styled_btn(
                    text=f"⭐ Pay via Telegram Stars • {item['stars']} Stars",
                    callback_data=f"pay_star_{product_key}",
                    style="primary",
                )
            ],
            [
                styled_btn(
                    text=f"🪙 Pay via Crypto / TON • {item['usdt']}",
                    callback_data=f"pay_crypto_{product_key}",
                    style="primary",
                )
            ],
            [
                styled_btn(text="⬅️ Back to Category", callback_data=f"cat_{cat_key}"),
                styled_btn(text="🗂️ All Categories", callback_data="enter_verified_store"),
            ],
        ]
    )


# ==============================================================================
# 🔍 5. CHANNEL VERIFICATION & NPCI-COMPLIANT UPI QR HELPERS
# ==============================================================================
VALID_MEMBER_STATUSES = {
    ChatMemberStatus.CREATOR,
    ChatMemberStatus.ADMINISTRATOR,
    ChatMemberStatus.MEMBER,
    ChatMemberStatus.RESTRICTED,
}


async def is_user_in_channel(bot: Bot, user_id: int, channel_id: int | str) -> bool:
    try:
        member = await bot.get_chat_member(chat_id=channel_id, user_id=user_id)
        return member.status in VALID_MEMBER_STATUSES
    except Exception as exc:
        logging.warning("Channel check error on %s (Make sure bot is Admin): %s", channel_id, exc)
        return False


async def verify_user_channels(bot: Bot, user_id: int) -> tuple[bool, bool]:
    """
    Returns (joined_proofs, joined_updates).
    Supports both direct membership AND persistent SQLite Join-Request tracking for Baba Logs.
    """
    joined_updates = await is_user_in_channel(bot, user_id, UPDATES_CHANNEL_ID)
    joined_proofs = is_user_proof_verified_db(user_id) or await is_user_in_channel(
        bot, user_id, PAYMENT_PROOF_CHANNEL_ID
    )
    if joined_proofs:
        upsert_user(user_id, None, None, verified_proofs=True)
    return joined_proofs, joined_updates


def build_upi_link(amount_inr: int, order_ref: str) -> str:
    """Builds a properly URL-encoded NPCI-compliant UPI payment URI."""
    encoded_name = quote(UPI_PAYEE_NAME, safe="")
    encoded_note = quote(f"Zenoxalt Order {order_ref}", safe="")
    return f"upi://pay?pa={quote(UPI_ID, safe='@.')}&pn={encoded_name}&am={amount_inr:.2f}&cu=INR&tn={encoded_note}"


def create_upi_qr_image(amount_inr: int, order_ref: str) -> bytes:
    """Generates a clean UPI QR code PNG in memory."""
    if not HAS_QRCODE:
        return b""
    upi_link = build_upi_link(amount_inr, order_ref)
    qr = qrcode.QRCode(version=None, box_size=10, border=4)
    qr.add_data(upi_link)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


def generate_order_id(prefix: str, user_id: int) -> str:
    ts = int(datetime.now().timestamp()) % 100000
    return f"{prefix}{user_id % 10000:04d}{ts:05d}"


async def check_strict_access(
    bot: Bot,
    user_id: int,
    strict_key: str,
    callback: CallbackQuery | None = None,
    message: Message | None = None,
) -> bool:
    """Enforces channel verification based on `.env` switches. Returns True if allowed."""
    requires_check = (strict_key == "store" and STRICT_STORE_VERIFICATION) or (
        strict_key == "smm" and STRICT_SMM_VERIFICATION
    )
    if not requires_check:
        return True

    joined_proofs, joined_updates = await verify_user_channels(bot, user_id)
    if joined_proofs and joined_updates:
        return True

    if callback is not None:
        if not joined_proofs:
            await callback.answer(
                f"🚫 WITHOUT PAYMENT PROOF JOIN — NOT ENTER!\n\n"
                f"You have not joined {PAYMENT_PROOF_TITLE} yet.\n\n"
                f"👉 Tap '2. Join Payment Proofs' first, then click Verify!",
                show_alert=True,
            )
        else:
            await callback.answer(
                f"⚠️ UPDATES CHANNEL REQUIRED!\n\n"
                f"Please also join {UPDATES_CHANNEL_HANDLE} ('1. Join Updates Channel') to unlock.",
                show_alert=True,
            )
    elif message is not None:
        await message.answer(
            text=(
                "🚫 <b>CHANNEL VERIFICATION REQUIRED!</b>\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
                f"Please join <b>{UPDATES_CHANNEL_HANDLE}</b> and <b>{escape_html(PAYMENT_PROOF_TITLE)}</b> "
                "below to unlock full store access:"
            ),
            reply_markup=get_welcome_keyboard(),
            disable_web_page_preview=True,
        )
    return False


# ==============================================================================
# 🤖 6. BOT HANDLERS (CHANNEL TRACKING, STORE, CHECKOUT, PAYMENTS & ADMIN)
# ==============================================================================
router = Router()


@router.chat_join_request()
async def handle_private_channel_join_request(update: ChatJoinRequest, bot: Bot):
    """Triggered when a user taps 'Request to Join' on Baba Logs."""
    if PAYMENT_PROOF_CHANNEL_ID != -1001234567890 and update.chat.id != PAYMENT_PROOF_CHANNEL_ID:
        return

    user = update.from_user
    upsert_user(user.id, user.username, user.first_name, verified_proofs=True)

    if AUTO_APPROVE_JOIN_REQUEST:
        try:
            await update.approve()
        except Exception as exc:
            logging.warning("Could not auto-approve join request for %s: %s", user.id, exc)

    try:
        await bot.send_message(
            chat_id=user.id,
            text=(
                f"✅ <b>{escape_html(PAYMENT_PROOF_TITLE)} Connected!</b>\n\n"
                "Your join request has been registered. Now tap <b>✅ Verify &amp; Enter Full Store</b> to browse all categories!"
            ),
        )
    except Exception:
        pass


@router.chat_member()
async def handle_chat_member_update(event: ChatMemberUpdated):
    """Automatically tracks joins/leaves on the Payment Proofs channel."""
    if event.chat.id != PAYMENT_PROOF_CHANNEL_ID:
        return
    user = event.new_chat_member.user
    is_member = event.new_chat_member.status in VALID_MEMBER_STATUSES
    upsert_user(user.id, user.username, user.first_name, verified_proofs=is_member)


@router.message(CommandStart())
async def cmd_start(message: Message):
    user = message.from_user
    upsert_user(user.id, user.username, user.first_name)
    await message.answer(
        text=get_welcome_text(user.first_name),
        reply_markup=get_welcome_keyboard(),
        disable_web_page_preview=True,
    )


@router.callback_query(F.data == "back_home")
async def cb_back_home(callback: CallbackQuery):
    await safe_edit_or_send(
        callback,
        text=get_welcome_text(callback.from_user.first_name),
        reply_markup=get_welcome_keyboard(),
        disable_web_page_preview=True,
    )
    await callback.answer()


# ------------------------------------------------------------------------------
# 🗂️ STORE HUB & DIRECT CATEGORY COMMANDS
# ------------------------------------------------------------------------------
@router.message(Command("store"))
async def cmd_store(message: Message, bot: Bot):
    upsert_user(message.from_user.id, message.from_user.username, message.from_user.first_name)
    if not await check_strict_access(bot, message.from_user.id, "store", message=message):
        return
    await message.answer(
        text=get_store_hub_text(),
        reply_markup=get_store_hub_keyboard(),
        disable_web_page_preview=True,
    )


async def _open_category_cmd(message: Message, bot: Bot, cat_key: str):
    upsert_user(message.from_user.id, message.from_user.username, message.from_user.first_name)
    strict_key = CATEGORIES[cat_key]["strict_key"]
    if not await check_strict_access(bot, message.from_user.id, strict_key, message=message):
        return
    await message.answer(
        text=get_category_text(cat_key),
        reply_markup=get_category_keyboard(cat_key),
        disable_web_page_preview=True,
    )


@router.message(Command("accounts"))
async def cmd_accounts(message: Message, bot: Bot):
    await _open_category_cmd(message, bot, "accounts")


@router.message(Command("games"))
async def cmd_games(message: Message, bot: Bot):
    await _open_category_cmd(message, bot, "games")


@router.message(Command("crypto"))
async def cmd_crypto(message: Message, bot: Bot):
    await _open_category_cmd(message, bot, "crypto")


@router.message(Command("coins"))
async def cmd_coins(message: Message, bot: Bot):
    await _open_category_cmd(message, bot, "tg_coins")


@router.message(Command("smm"))
async def cmd_smm(message: Message, bot: Bot):
    await _open_category_cmd(message, bot, "smm")


@router.message(Command("ott"))
async def cmd_ott(message: Message, bot: Bot):
    await _open_category_cmd(message, bot, "ott")


@router.callback_query(F.data.in_({"verify_enter_store", "enter_verified_store"}))
async def cb_verify_and_enter_store(callback: CallbackQuery, bot: Bot):
    upsert_user(callback.from_user.id, callback.from_user.username, callback.from_user.first_name)
    if not await check_strict_access(bot, callback.from_user.id, "store", callback=callback):
        return
    await callback.answer("✅ Verified! Welcome to Zenoxalt Store.", show_alert=False)
    await safe_edit_or_send(
        callback,
        text=get_store_hub_text(),
        reply_markup=get_store_hub_keyboard(),
        disable_web_page_preview=True,
    )


@router.callback_query(F.data.startswith("cat_"))
async def cb_open_category(callback: CallbackQuery, bot: Bot):
    cat_key = callback.data.removeprefix("cat_")
    if cat_key not in CATEGORIES:
        await callback.answer("Category not found!", show_alert=True)
        return
    strict_key = CATEGORIES[cat_key]["strict_key"]
    if not await check_strict_access(bot, callback.from_user.id, strict_key, callback=callback):
        return
    await safe_edit_or_send(
        callback,
        text=get_category_text(cat_key),
        reply_markup=get_category_keyboard(cat_key),
        disable_web_page_preview=True,
    )
    await callback.answer()


# Backward compatibility with old callback_data
@router.callback_query(F.data == "open_smm_panel")
async def cb_open_smm_compat(callback: CallbackQuery, bot: Bot):
    if not await check_strict_access(bot, callback.from_user.id, "smm", callback=callback):
        return
    await safe_edit_or_send(
        callback,
        text=get_category_text("smm"),
        reply_markup=get_category_keyboard("smm"),
        disable_web_page_preview=True,
    )
    await callback.answer()


# ------------------------------------------------------------------------------
# 🛒 PRODUCT SELECTION
# ------------------------------------------------------------------------------
@router.callback_query(F.data.startswith("select_"))
async def cb_select_product(callback: CallbackQuery, bot: Bot):
    product_key = callback.data.removeprefix("select_")
    item = ALL_CATALOG.get(product_key)
    if not item:
        await callback.answer("Item not found!", show_alert=True)
        return

    if not await check_strict_access(bot, callback.from_user.id, item["strict_key"], callback=callback):
        return

    cat_hint = CATEGORIES[item["category"]]["hint"]
    order_text = (
        f"🛒 <b>{item['name']}</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{item['desc']}\n\n"
        "<blockquote>"
        f"📦 <b>Availability:</b> {item['stock']}\n"
        f"📱 <b>UPI Price:</b> ₹{item['inr']}.00 INR (Instant QR &amp; UPI ID)\n"
        f"⭐ <b>Telegram Stars:</b> {item['stars']} Stars (Auto Star Log)\n"
        f"🪙 <b>Crypto / TON:</b> {item['usdt']}"
        "</blockquote>\n\n"
        f"💡 <i>{cat_hint}</i>\n"
        "👇 <i>Choose your preferred payment method below:</i>"
    )
    await safe_edit_or_send(
        callback,
        text=order_text,
        reply_markup=get_checkout_keyboard(product_key),
        disable_web_page_preview=True,
    )
    await callback.answer()


# ------------------------------------------------------------------------------
# ⭐ PAYMENT METHOD 1: TELEGRAM STARS (XTR) & LIVE AUTO STAR LOG
# ------------------------------------------------------------------------------
@router.callback_query(F.data.startswith("pay_star_"))
async def cb_pay_star(callback: CallbackQuery, bot: Bot):
    product_key = callback.data.removeprefix("pay_star_")
    item = ALL_CATALOG.get(product_key)
    if not item:
        await callback.answer("Product not found!", show_alert=True)
        return

    await callback.answer("⚡ Generating Telegram Stars Invoice...")
    try:
        await bot.send_invoice(
            chat_id=callback.from_user.id,
            title=item["name"][:32],
            description=f"{item['desc']} (Auto-logged to {PAYMENT_PROOF_TITLE})"[:255],
            payload=f"zx_star:{product_key}:{callback.from_user.id}",
            provider_token="",  # Required empty string for Telegram Stars (XTR)
            currency="XTR",
            prices=[LabeledPrice(label=item["name"][:32], amount=int(item["stars"]))],
        )
    except Exception as exc:
        logging.exception("Failed to send Stars invoice: %s", exc)
        await callback.message.answer(
            "⚠️ <b>Could not generate Telegram Stars invoice right now.</b>\n"
            "Please try <b>UPI Payment</b> or contact support: "
            f"{SUPPORT_HANDLE}"
        )


@router.pre_checkout_query()
async def handle_pre_checkout(pre_checkout_query: PreCheckoutQuery, bot: Bot):
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)


@router.message(F.successful_payment)
async def handle_successful_star_payment(message: Message, bot: Bot):
    payment = message.successful_payment
    parts = payment.invoice_payload.split(":")
    product_key = parts[1] if len(parts) > 1 else ""
    item = ALL_CATALOG.get(
        product_key,
        {"name": "Zenoxalt Order", "inr": 0, "stars": payment.total_amount, "category": "store"},
    )
    order_id = generate_order_id("ST", message.from_user.id)
    create_order(
        order_id=order_id,
        user_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
        product_key=product_key or "custom",
        product_name=item["name"],
        category=item.get("category", "store"),
        payment_method="stars",
        amount_inr=item.get("inr", 0),
        amount_stars=payment.total_amount,
        utr_or_hash=payment.telegram_payment_charge_id,
        status="completed",
    )

    timestamp = datetime.now().strftime("%d %b %Y • %I:%M %p")
    masked = mask_name(message.from_user.first_name)

    await message.answer(
        "🎉 <b>STAR PAYMENT SUCCESSFUL!</b> ⭐\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<blockquote>"
        f"🔖 <b>Order ID:</b> <code>#{order_id}</code>\n"
        f"📦 <b>Order:</b> {item['name']}\n"
        f"⭐ <b>Amount Paid:</b> {payment.total_amount} Stars\n"
        f"🧾 <b>Charge ID:</b> <code>{escape_html(payment.telegram_payment_charge_id)}</code>"
        "</blockquote>\n\n"
        f"✅ <i>Your Star Log has been posted to {escape_html(PAYMENT_PROOF_TITLE)}! "
        f"Need quick delivery help? Contact {SUPPORT_HANDLE}.</i>"
    )

    star_log = (
        f"⭐ <b>{escape_html(PAYMENT_PROOF_TITLE.upper())} • STAR PAYMENT LOG</b> ⭐\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<blockquote>"
        f"🔖 <b>Order ID:</b> <code>#{order_id}</code>\n"
        f"👤 <b>Buyer:</b> {masked} (ID: <code>{str(message.from_user.id)[:4]}xxxx</code>)\n"
        f"📦 <b>Product:</b> {item['name']}\n"
        f"💰 <b>Method:</b> Telegram Stars ({payment.total_amount} ⭐)\n"
        f"🕒 <b>Time:</b> {timestamp}\n"
        "🛡️ <b>Status:</b> Verified &amp; Auto-Delivered ✅"
        "</blockquote>"
    )
    for target in (PAYMENT_PROOF_CHANNEL_ID, ADMIN_USER_ID):
        try:
            await bot.send_message(chat_id=target, text=star_log)
        except Exception as exc:
            logging.warning("Could not send Star Log to %s: %s", target, exc)


# ------------------------------------------------------------------------------
# 📱 PAYMENT METHOD 2: UPI PAYMENT (QR CODE + DIRECT UPI ID + UTR / SCREENSHOT)
# ------------------------------------------------------------------------------
@router.callback_query(F.data.startswith("pay_qr_"))
async def cb_pay_qr(callback: CallbackQuery):
    product_key = callback.data.removeprefix("pay_qr_")
    item = ALL_CATALOG.get(product_key)
    if not item:
        await callback.answer("Product not found!", show_alert=True)
        return

    order_ref = generate_order_id("UPI", callback.from_user.id)
    set_pending_checkout(callback.from_user.id, order_ref, product_key, "upi")
    cat_hint = CATEGORIES[item["category"]]["hint"]

    caption = (
        "📱 <b>UPI PAYMENT • QR CODE &amp; DIRECT UPI ID</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<blockquote>"
        f"📦 <b>Item:</b> {item['name']}\n"
        f"💵 <b>Exact Amount:</b> <b>₹{item['inr']}.00 INR</b>\n"
        f"🏦 <b>Merchant UPI ID:</b> <code>{escape_html(UPI_ID)}</code> <i>(Tap to copy)</i>\n"
        f"👤 <b>Payee Name:</b> {escape_html(UPI_PAYEE_NAME)}\n"
        f"🔖 <b>Order ID:</b> <code>#{order_ref}</code>"
        "</blockquote>\n\n"
        f"💡 <i>{cat_hint}</i>\n"
        f"👉 <i>Pay <b>₹{item['inr']}.00</b> via GPay/PhonePe/Paytm/BHIM, then send your "
        "<b>Payment Screenshot</b> OR <b>12-digit UTR Number</b> right here in chat!</i>"
    )

    qr_png = create_upi_qr_image(item["inr"], order_ref)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [styled_btn(text="❌ Cancel Payment", callback_data=f"cancel_pay_{product_key}", style="danger")],
            [styled_btn(text="⬅️ Back to Order Options", callback_data=f"select_{product_key}", style="primary")],
        ]
    )

    if qr_png:
        photo = BufferedInputFile(qr_png, filename=f"{order_ref}_qr.png")
        await callback.message.answer_photo(photo=photo, caption=caption, reply_markup=kb)
    else:
        await callback.message.answer(text=caption, reply_markup=kb, disable_web_page_preview=True)

    await callback.answer("📱 Scan QR or copy UPI ID, then send Screenshot or UTR!")


# ------------------------------------------------------------------------------
# 🪙 PAYMENT METHOD 3: TELEGRAM COIN / CRYPTO (TON / USDT)
# ------------------------------------------------------------------------------
@router.callback_query(F.data.startswith("pay_crypto_"))
async def cb_pay_crypto(callback: CallbackQuery):
    product_key = callback.data.removeprefix("pay_crypto_")
    item = ALL_CATALOG.get(product_key)
    if not item:
        await callback.answer("Product not found!", show_alert=True)
        return

    order_ref = generate_order_id("CRY", callback.from_user.id)
    set_pending_checkout(callback.from_user.id, order_ref, product_key, "crypto")
    cat_hint = CATEGORIES[item["category"]]["hint"]

    wallet_lines = []
    if TON_WALLET_ADDRESS:
        wallet_lines.append(f"💎 <b>TON Wallet:</b> <code>{escape_html(TON_WALLET_ADDRESS)}</code>")
    if USDT_TRC20_ADDRESS:
        wallet_lines.append(f"💵 <b>USDT (TRC20):</b> <code>{escape_html(USDT_TRC20_ADDRESS)}</code>")
    if not wallet_lines:
        wallet_lines.append(
            f"📩 <b>Wallet Address:</b> DM {SUPPORT_HANDLE} for live TON/USDT address, "
            "or use <b>UPI / Telegram Stars</b> for instant checkout."
        )

    text = (
        "🪙 <b>TELEGRAM COIN &amp; CRYPTO PAYMENT (TON / USDT)</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<blockquote>"
        f"📦 <b>Item:</b> {item['name']}\n"
        f"💰 <b>Amount:</b> <b>{item['usdt']}</b> (₹{item['inr']}.00 equiv.)\n"
        f"🔖 <b>Memo / Order ID:</b> <code>#{order_ref}</code>\n"
        + "\n".join(wallet_lines)
        + "</blockquote>\n\n"
        f"💡 <i>{cat_hint}</i>\n"
        "👉 <i>After transferring, send your <b>Payment Screenshot</b> or <b>TX Hash</b> right here in chat!</i>"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [styled_btn(text="❌ Cancel Payment", callback_data=f"cancel_pay_{product_key}", style="danger")],
            [styled_btn(text="⬅️ Back to Order Options", callback_data=f"select_{product_key}", style="primary")],
        ]
    )
    await safe_edit_or_send(callback, text=text, reply_markup=kb, disable_web_page_preview=True)
    await callback.answer("🪙 Send your Crypto TX Hash or Screenshot after payment!")


@router.callback_query(F.data.startswith("cancel_pay_"))
async def cb_cancel_payment(callback: CallbackQuery):
    product_key = callback.data.removeprefix("cancel_pay_")
    clear_pending_checkout(callback.from_user.id)
    await callback.answer("❌ Pending payment cancelled.", show_alert=False)
    if product_key in ALL_CATALOG:
        item = ALL_CATALOG[product_key]
        await safe_edit_or_send(
            callback,
            text=get_category_text(item["category"]),
            reply_markup=get_category_keyboard(item["category"]),
            disable_web_page_preview=True,
        )
    else:
        await safe_edit_or_send(
            callback,
            text=get_store_hub_text(),
            reply_markup=get_store_hub_keyboard(),
            disable_web_page_preview=True,
        )


# ------------------------------------------------------------------------------
# 🧾 PAYMENT PROOF SUBMISSION (SCREENSHOT OR UTR / TX HASH) + ADMIN VERIFICATION
# ------------------------------------------------------------------------------
async def _process_manual_payment_submission(
    message: Message,
    bot: Bot,
    proof_file_id: str = "",
    utr_or_hash: str = "",
    delivery_info: str = "",
) -> None:
    user = message.from_user
    pending = get_pending_checkout(user.id)
    if not pending:
        await message.reply(
            "ℹ️ <b>No Active Payment Found!</b>\n\n"
            "Please select a product from /store first and choose <b>UPI</b> or <b>Crypto</b> before sending a payment screenshot or UTR."
        )
        return

    order_id = pending["order_id"]
    product_key = pending["product_key"]
    pay_method = pending["payment_method"]
    item = ALL_CATALOG.get(product_key)
    clear_pending_checkout(user.id)

    if not item:
        await message.reply("⚠️ Product no longer exists. Please select an item from /store.")
        return

    status = "completed" if AUTO_POST_UPI_PROOF else "pending"
    create_order(
        order_id=order_id,
        user_id=user.id,
        username=user.username,
        first_name=user.first_name,
        product_key=product_key,
        product_name=item["name"],
        category=item["category"],
        payment_method=pay_method,
        amount_inr=item["inr"],
        amount_stars=item["stars"],
        amount_crypto=item["usdt"],
        delivery_info=delivery_info,
        utr_or_hash=utr_or_hash,
        proof_file_id=proof_file_id,
        status=status,
    )

    method_label = "UPI Payment" if pay_method == "upi" else "Crypto / TON Payment"
    amount_label = f"₹{item['inr']}.00 INR" if pay_method == "upi" else item["usdt"]
    timestamp = datetime.now().strftime("%d %b %Y • %I:%M %p")

    await message.reply(
        "✅ <b>PAYMENT PROOF RECEIVED!</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<blockquote>"
        f"🔖 <b>Order ID:</b> <code>#{order_id}</code>\n"
        f"📦 <b>Item:</b> {item['name']}\n"
        f"💵 <b>Amount:</b> {amount_label} ({method_label})\n"
        + (f"🧾 <b>UTR / TX:</b> <code>{escape_html(utr_or_hash)}</code>\n" if utr_or_hash else "")
        + (f"📝 <b>Note / Target:</b> {escape_html(delivery_info)}\n" if delivery_info else "")
        + "⏳ <b>Status:</b> Sent to Admin for verification &amp; fast delivery!"
        "</blockquote>\n\n"
        "<i>Use /myorders anytime to check your live order status.</i>"
    )

    # Notify Admin with 1-tap Approve / Reject buttons
    user_tag = f"@{user.username}" if user.username else f"ID: <code>{user.id}</code>"
    admin_caption = (
        f"🔔 <b>NEW {method_label.upper()} PROOF</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<blockquote>"
        f"🔖 <b>Order ID:</b> <code>#{order_id}</code>\n"
        f"👤 <b>Buyer:</b> {escape_html(user.first_name)} ({user_tag} | <code>{user.id}</code>)\n"
        f"📦 <b>Product:</b> {item['name']}\n"
        f"💵 <b>Amount:</b> {amount_label}\n"
        + (f"🧾 <b>UTR / TX:</b> <code>{escape_html(utr_or_hash)}</code>\n" if utr_or_hash else "")
        + (f"📝 <b>Note / Target:</b> {escape_html(delivery_info)}\n" if delivery_info else "")
        + f"🕒 <b>Time:</b> {timestamp}"
        "</blockquote>"
    )
    admin_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                styled_btn(
                    text="✅ Approve & Post Proof",
                    callback_data=f"adm_approve_{order_id}",
                    style="success",
                ),
                styled_btn(
                    text="❌ Reject",
                    callback_data=f"adm_reject_{order_id}",
                    style="danger",
                ),
            ]
        ]
    )

    try:
        if proof_file_id:
            await bot.send_photo(
                chat_id=ADMIN_USER_ID,
                photo=proof_file_id,
                caption=admin_caption,
                reply_markup=admin_kb,
            )
        else:
            await bot.send_message(
                chat_id=ADMIN_USER_ID,
                text=admin_caption,
                reply_markup=admin_kb,
            )
    except Exception as exc:
        logging.warning("Could not send proof to Admin (%s): %s", ADMIN_USER_ID, exc)

    if AUTO_POST_UPI_PROOF:
        await _post_verified_proof_to_channel(bot, order_id)


async def _post_verified_proof_to_channel(bot: Bot, order_id: str) -> None:
    order = get_order(order_id)
    if not order:
        return
    method_label = "UPI QR / ID" if order["payment_method"] == "upi" else "Crypto / TON"
    amount_label = f"₹{order['amount_inr']}.00 INR" if order["payment_method"] == "upi" else order["amount_crypto"]
    masked = mask_name(order["first_name"])
    timestamp = datetime.now().strftime("%d %b %Y • %I:%M %p")

    proof_text = (
        f"💳 <b>{escape_html(PAYMENT_PROOF_TITLE.upper())} • VERIFIED PAYMENT PROOF</b> ✅\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<blockquote>"
        f"🔖 <b>Order ID:</b> <code>#{order['order_id']}</code>\n"
        f"👤 <b>Buyer:</b> {masked} (ID: <code>{str(order['user_id'])[:4]}xxxx</code>)\n"
        f"📦 <b>Order:</b> {order['product_name']}\n"
        f"💵 <b>Paid via {method_label}:</b> {amount_label}\n"
        f"🕒 <b>Time:</b> {timestamp}\n"
        "🛡️ <b>Status:</b> Admin Verified &amp; Delivered ✅"
        "</blockquote>"
    )
    try:
        if order["proof_file_id"]:
            await bot.send_photo(
                chat_id=PAYMENT_PROOF_CHANNEL_ID,
                photo=order["proof_file_id"],
                caption=proof_text,
            )
        else:
            await bot.send_message(chat_id=PAYMENT_PROOF_CHANNEL_ID, text=proof_text)
    except Exception as exc:
        logging.warning("Could not post verified proof to channel %s: %s", PAYMENT_PROOF_CHANNEL_ID, exc)


@router.message(F.photo)
async def handle_payment_screenshot_upload(message: Message, bot: Bot):
    """Handles UPI / Crypto payment screenshots only when the user has a pending checkout."""
    best_photo_id = message.photo[-1].file_id
    caption = (message.caption or "").strip()
    utr_match = re.search(r"\b\d{12}\b", caption)
    utr = utr_match.group(0) if utr_match else ""
    await _process_manual_payment_submission(
        message=message,
        bot=bot,
        proof_file_id=best_photo_id,
        utr_or_hash=utr,
        delivery_info=caption,
    )


@router.message(F.text & ~F.text.startswith("/"))
async def handle_utr_or_tx_text(message: Message, bot: Bot):
    """Accepts 12-digit UPI UTR numbers or Crypto TX hashes when user has an active pending payment."""
    pending = get_pending_checkout(message.from_user.id)
    if not pending:
        return  # Ignore normal chat messages when no checkout is active

    text = (message.text or "").strip()
    if len(text) < 6:
        await message.reply(
            "⚠️ Please send your <b>Payment Screenshot</b> or a valid <b>12-digit UTR / TX Hash</b> "
            "(or tap <b>❌ Cancel Payment</b>)."
        )
        return

    await _process_manual_payment_submission(
        message=message,
        bot=bot,
        proof_file_id="",
        utr_or_hash=text[:80],
        delivery_info=text,
    )


# ------------------------------------------------------------------------------
# 🛡️ ADMIN APPROVAL & DASHBOARD (/admin)
# ------------------------------------------------------------------------------
@router.callback_query(F.data.startswith("adm_approve_"))
async def cb_admin_approve(callback: CallbackQuery, bot: Bot):
    if callback.from_user.id != ADMIN_USER_ID:
        await callback.answer("⛔ Admin only!", show_alert=True)
        return

    order_id = callback.data.removeprefix("adm_approve_")
    order = get_order(order_id)
    if not order:
        await callback.answer("Order not found!", show_alert=True)
        return
    if order["status"] == "completed":
        await callback.answer("Already approved!", show_alert=True)
        return

    update_order_status(order_id, "completed")
    await _post_verified_proof_to_channel(bot, order_id)

    try:
        await bot.send_message(
            chat_id=order["user_id"],
            text=(
                "🎉 <b>ORDER APPROVED &amp; VERIFIED!</b> ✅\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
                "<blockquote>"
                f"🔖 <b>Order ID:</b> <code>#{order_id}</code>\n"
                f"📦 <b>Item:</b> {order['product_name']}\n"
                "🛡️ <b>Status:</b> Payment Verified ✅"
                "</blockquote>\n\n"
                f"📩 <i>Your order is confirmed! Our team ({SUPPORT_HANDLE}) is delivering your item now.</i>"
            ),
        )
    except Exception:
        pass

    done_kb = InlineKeyboardMarkup(
        inline_keyboard=[[styled_btn(text="✅ Approved & Posted", callback_data="noop", style="success")]]
    )
    try:
        await callback.message.edit_reply_markup(reply_markup=done_kb)
    except Exception:
        pass
    await callback.answer(f"✅ Order #{order_id} approved & posted to {PAYMENT_PROOF_TITLE}!")


@router.callback_query(F.data.startswith("adm_reject_"))
async def cb_admin_reject(callback: CallbackQuery, bot: Bot):
    if callback.from_user.id != ADMIN_USER_ID:
        await callback.answer("⛔ Admin only!", show_alert=True)
        return

    order_id = callback.data.removeprefix("adm_reject_")
    order = get_order(order_id)
    if not order:
        await callback.answer("Order not found!", show_alert=True)
        return

    update_order_status(order_id, "rejected")
    try:
        await bot.send_message(
            chat_id=order["user_id"],
            text=(
                "❌ <b>PAYMENT VERIFICATION FAILED</b>\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
                "<blockquote>"
                f"🔖 <b>Order ID:</b> <code>#{order_id}</code>\n"
                f"📦 <b>Item:</b> {order['product_name']}\n"
                "📌 <b>Status:</b> Rejected (Payment not matched)"
                "</blockquote>\n\n"
                f"<i>If you already paid, please message {SUPPORT_HANDLE} with your Order ID &amp; UTR.</i>"
            ),
        )
    except Exception:
        pass

    rej_kb = InlineKeyboardMarkup(
        inline_keyboard=[[styled_btn(text="❌ Rejected", callback_data="noop", style="danger")]]
    )
    try:
        await callback.message.edit_reply_markup(reply_markup=rej_kb)
    except Exception:
        pass
    await callback.answer(f"❌ Order #{order_id} rejected.")


@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery):
    await callback.answer()


@router.message(Command("admin"))
async def cmd_admin(message: Message):
    if message.from_user.id != ADMIN_USER_ID:
        await message.answer("⛔ This command is restricted to the Store Admin.")
        return

    stats = get_admin_stats()
    pending = get_pending_orders(limit=5)
    lines = [
        "🛡️ <b>ZENOXALT ADMIN DASHBOARD</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n",
        "<blockquote>",
        f"👥 <b>Total Users:</b> {stats['users']}",
        f"⏳ <b>Pending Orders:</b> {stats['pending']}",
        f"✅ <b>Completed Orders:</b> {stats['completed']}",
        f"❌ <b>Rejected Orders:</b> {stats['rejected']}",
        f"💵 <b>Verified UPI/Crypto Revenue:</b> ₹{stats['rev_inr']}",
        f"⭐ <b>Verified Stars Revenue:</b> {stats['rev_stars']} Stars",
        "</blockquote>",
    ]
    kb_rows: list[list[InlineKeyboardButton]] = []
    if pending:
        lines.append("\n<b>⏳ Latest Pending Orders:</b>")
        for row in pending:
            lines.append(f"• <code>#{row['order_id']}</code> — {row['product_name']} (₹{row['amount_inr']})")
            kb_rows.append(
                [
                    styled_btn(
                        text=f"✅ Approve #{row['order_id']}",
                        callback_data=f"adm_approve_{row['order_id']}",
                        style="success",
                    ),
                    styled_btn(
                        text=f"❌ Reject #{row['order_id']}",
                        callback_data=f"adm_reject_{row['order_id']}",
                        style="danger",
                    ),
                ]
            )
    else:
        lines.append("\n✅ <i>No pending orders right now.</i>")

    await message.answer(
        text="\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows) if kb_rows else None,
    )


# ------------------------------------------------------------------------------
# 📦 BUYER ORDER HISTORY (/myorders)
# ------------------------------------------------------------------------------
def _format_user_orders(user_id: int) -> str:
    orders = get_user_orders(user_id, limit=8)
    if not orders:
        return (
            "📦 <b>MY ORDERS</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
            "<i>You haven't placed any orders yet. Tap below to explore all categories!</i>"
        )

    status_badge = {
        "completed": "✅ Verified",
        "pending": "⏳ Pending Verification",
        "rejected": "❌ Rejected",
    }
    lines = ["📦 <b>YOUR RECENT ORDERS</b>", "━━━━━━━━━━━━━━━━━━━━━━━━━━\n", "<blockquote>"]
    for row in orders:
        badge = status_badge.get(row["status"], row["status"])
        amt = f"⭐{row['amount_stars']}" if row["payment_method"] == "stars" else f"₹{row['amount_inr']}"
        lines.append(f"• <code>#{row['order_id']}</code> | {row['product_name']} ({amt}) — <b>{badge}</b>")
    lines.append("</blockquote>")
    return "\n".join(lines)


@router.message(Command("myorders"))
async def cmd_myorders(message: Message):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [styled_btn(text="🗂️ Open Full Store", callback_data="enter_verified_store", style="success")],
            [styled_btn(text="🏠 Home", callback_data="back_home")],
        ]
    )
    await message.answer(text=_format_user_orders(message.from_user.id), reply_markup=kb)


@router.callback_query(F.data == "my_orders")
async def cb_myorders(callback: CallbackQuery):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [styled_btn(text="🗂️ Open Full Store", callback_data="enter_verified_store", style="success")],
            [styled_btn(text="🏠 Home", callback_data="back_home")],
        ]
    )
    await safe_edit_or_send(callback, text=_format_user_orders(callback.from_user.id), reply_markup=kb)
    await callback.answer()


# ------------------------------------------------------------------------------
# ℹ️ PAYMENT PROOFS & SUPPORT COMMANDS / CALLBACKS
# ------------------------------------------------------------------------------
@router.message(Command("proofs"))
async def cmd_proofs(message: Message):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [styled_btn(text=f"💳 Join {PAYMENT_PROOF_TITLE} ↗️", url=PAYMENT_PROOF_INVITE_URL, style="primary")],
            [styled_btn(text="🗂️ Open Full Store", callback_data="enter_verified_store", style="success")],
        ]
    )
    await message.answer(
        f"💳 <b>{escape_html(PAYMENT_PROOF_TITLE.upper())} • PAYMENT PROOFS</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<blockquote>"
        "Every verified <b>UPI</b>, <b>Telegram Stars (XTR)</b>, and <b>Crypto/TON</b> "
        f"transaction is logged in <b>{escape_html(PAYMENT_PROOF_TITLE)}</b>."
        "</blockquote>\n\n"
        "👉 <i>Tap below to view live payment logs:</i>",
        reply_markup=kb,
    )


@router.message(Command("support"))
async def cmd_support(message: Message):
    await message.answer(
        "🛎️ <b>ZENOXALT • 24/7 OFFICIAL SUPPORT</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<blockquote>"
        f"👤 <b>Official Support:</b> {SUPPORT_HANDLE}\n"
        f"📢 <b>Updates Channel:</b> {UPDATES_CHANNEL_HANDLE}\n"
        f"💳 <b>Payment Proofs:</b> <a href=\"{PAYMENT_PROOF_INVITE_URL}\">{escape_html(PAYMENT_PROOF_TITLE)}</a>"
        "</blockquote>\n\n"
        "<i>Message our official support desk anytime for help with orders.</i>",
        disable_web_page_preview=True,
    )


@router.callback_query(F.data == "info_star_log")
async def cb_info_star_log(callback: CallbackQuery):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [styled_btn(text=f"💳 Open {PAYMENT_PROOF_TITLE} ↗️", url=PAYMENT_PROOF_INVITE_URL, style="primary")],
            [styled_btn(text="🗂️ All Categories", callback_data="enter_verified_store", style="success")],
            [styled_btn(text="🏠 Back Home", callback_data="back_home")],
        ]
    )
    await safe_edit_or_send(
        callback,
        text=(
            "⭐ <b>TELEGRAM STARS • AUTO LOG SYSTEM</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
            "<blockquote>"
            "• Pay directly inside Telegram using <b>Telegram Stars (XTR)</b>.\n"
            "• Instant automated verification with zero manual wait time.\n"
            f"• Automatically posts a verified Star Log receipt to <b>{escape_html(PAYMENT_PROOF_TITLE)}</b>!"
            "</blockquote>"
        ),
        reply_markup=kb,
    )
    await callback.answer()


@router.callback_query(F.data == "info_qr_pay")
async def cb_info_qr_pay(callback: CallbackQuery):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [styled_btn(text=f"💳 Open {PAYMENT_PROOF_TITLE} ↗️", url=PAYMENT_PROOF_INVITE_URL, style="primary")],
            [styled_btn(text="🗂️ All Categories", callback_data="enter_verified_store", style="success")],
            [styled_btn(text="🏠 Back Home", callback_data="back_home")],
        ]
    )
    await safe_edit_or_send(
        callback,
        text=(
            "📱 <b>UPI &amp; CRYPTO PAYMENT SYSTEM</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
            "<blockquote>"
            f"🏦 <b>Merchant UPI ID:</b> <code>{escape_html(UPI_ID)}</code>\n\n"
            "• Select any item across all 6 categories and tap <b>Pay via UPI</b>.\n"
            "• Scan the dynamic QR code (or copy UPI ID) via GPay / PhonePe / Paytm.\n"
            "• Send your <b>Payment Screenshot</b> or <b>12-digit UTR</b> right in chat!"
            "</blockquote>"
        ),
        reply_markup=kb,
    )
    await callback.answer()


# ==============================================================================
# 🌐 7. 24/7 KEEP-ALIVE SERVER & PERSISTENT MENU SETUP
# ==============================================================================
async def health_check_handler(request):
    return web.Response(text="👑 Zenoxalt Bot v2.0 is Running 24/7!", status=200)


async def start_keep_alive_server() -> web.AppRunner | None:
    port = get_int_env("PORT", 8080)
    app = web.Application()
    app.router.add_get("/", health_check_handler)
    app.router.add_get("/health", health_check_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    try:
        site = web.TCPSite(runner, "0.0.0.0", port)
        await site.start()
        print(f"🌐 Keep-Alive Server active on port {port}")
        return runner
    except OSError as exc:
        logging.warning("Keep-Alive Server skipped (port %s busy): %s", port, exc)
        await runner.cleanup()
        return None


async def setup_bot_menu(bot: Bot):
    """Registers the persistent bottom-left Menu commands."""
    commands = [
        BotCommand(command="start", description="👑 Home & Verification"),
        BotCommand(command="store", description="🗂️ Open All Store Categories"),
        BotCommand(command="games", description="🎮 Game IDs & UC/Diamonds"),
        BotCommand(command="crypto", description="₿ Cryptocurrency & USDT"),
        BotCommand(command="coins", description="🪙 Telegram Coins, Stars & Premium"),
        BotCommand(command="smm", description="🚀 SMM Panel Services"),
        BotCommand(command="ott", description="🎬 OTT & Digital Subs"),
        BotCommand(command="myorders", description="📦 My Orders & Status"),
        BotCommand(command="proofs", description=f"💳 {PAYMENT_PROOF_TITLE[:30]} (Proofs)"),
        BotCommand(command="support", description="🛎️ 24/7 Official Support"),
    ]
    await bot.set_my_commands(commands=commands, scope=BotCommandScopeDefault())


async def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        stream=sys.stdout,
    )
    init_db()

    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    dp.include_router(router)

    runner = await start_keep_alive_server()

    try:
        print("🚀 Initializing @Zenoxalt_bot v2.0 from .env configuration...")
        await setup_bot_menu(bot)
        me = await bot.get_me()
        print(f"✅ Bot is LIVE as @{me.username} (ID: {me.id})!")
        print(f"   • Categories Loaded    : {len(CATEGORIES)} ({len(ALL_CATALOG)} products)")
        print(f"   • Official Updates URL : {UPDATES_CHANNEL_URL}")
        print(f"   • Payment Proofs URL   : {PAYMENT_PROOF_INVITE_URL} ({PAYMENT_PROOF_TITLE})")
        print(f"   • Account Store Lock   : {STRICT_STORE_VERIFICATION}")
        print(f"   • SMM Panel Lock       : {STRICT_SMM_VERIFICATION}")
        print(f"   • Colored Buttons API  : {SUPPORTS_BUTTON_STYLE}")
        print(f"   • SQLite Database      : {DB_PATH}")

        await dp.start_polling(
            bot,
            allowed_updates=[
                "message",
                "callback_query",
                "pre_checkout_query",
                "chat_join_request",
                "chat_member",
            ],
        )
    finally:
        await bot.session.close()
        if runner is not None:
            await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
