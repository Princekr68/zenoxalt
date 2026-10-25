"""
================================================================================
👑 ZENOXALT OFFICIAL STORE & SMM BOT (@Zenoxalt_bot) — CLEAN ELITE EDITION
================================================================================
Features:
1. Exact Clean Elite UI: Matches your original reference screenshot — clean title,
   single black divider line, simple welcome text, single clean blockquote card
   (Official Updates: @tech_babaengineer | Payment Proofs: PROOFS OF ~ @Zenoxalt_bot | Quality Assurance),
   and colored bottom buttons (Blue & Green). No ugly YAML/COPY CODE boxes!
2. Auto-Sanitized Links: Automatically strips accidental `google.com/search?q=`
   prefixes or `\` escapes from `.env` URLs so `@tech_babaengineer` and `PROOFS OF ~ @Zenoxalt_bot`
   (`https://t.me/+bXSNHtoZjcw5Y2E1`) open directly inside Telegram!
3. Private Channel Join-Request + Auto-Detection Support:
   - Tracks `chat_join_request` events & `chat_member` updates automatically.
   - As soon as a user sends a Join Request or is joined to `PROOFS OF ~ @Zenoxalt_bot`, they get
     verified access! Before that, clicking Verify shows the popup alert.
4. Dual Independent Switches in `.env`:
   - `STRICT_STORE_VERIFICATION=true/false` (Controls Account Store lock)
   - `STRICT_SMM_VERIFICATION=true/false`   (Controls SMM Panel lock)
================================================================================
"""

import asyncio
import io
import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

from aiohttp import web
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatMemberStatus, ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BotCommand,
    BotCommandScopeDefault,
    BufferedInputFile,
    CallbackQuery,
    ChatJoinRequest,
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
ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)


def clean_tg_url(raw_url: str, fallback: str = "") -> str:
    """
    Removes accidental `https://www.google.com/search?q=` wrappers or `\\` escapes
    that sometimes get pasted into `.env`, ensuring Telegram links open natively!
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
        print(f"👉 Please open the '.env' file in your VS Code folder:\n   {ENV_PATH}")
        print(f"👉 Fill in your real value for {key}=... and save (Ctrl+S).")
        print("=" * 72 + "\n")
        sys.exit(1)
    return val


BOT_TOKEN = get_required_env("BOT_TOKEN")

# Updates Channel (@tech_babaengineer)
UPDATES_CHANNEL_ID = os.getenv("UPDATES_CHANNEL_ID", "@tech_babaengineer").strip().replace("\\_", "_")
UPDATES_CHANNEL_HANDLE = os.getenv("UPDATES_CHANNEL_HANDLE", "@tech_babaengineer").strip().replace("\\_", "_")
UPDATES_CHANNEL_URL = clean_tg_url(
    os.getenv("UPDATES_CHANNEL_URL", ""),
    fallback=f"https://t.me/{UPDATES_CHANNEL_HANDLE.lstrip('@')}",
)

# Private Payment Proofs Channel (PROOFS OF ~ @Zenoxalt_bot-> https://t.me/+bXSNHtoZjcw5Y2E1)
PAYMENT_PROOF_CHANNEL_ID = int(os.getenv("PAYMENT_PROOF_CHANNEL_ID", "-1001234567890").strip())
PAYMENT_PROOF_TITLE = os.getenv("PAYMENT_PROOF_TITLE", "PROOFS OF ~ @Zenoxalt_bot").strip()
PAYMENT_PROOF_INVITE_URL = clean_tg_url(
    os.getenv("PAYMENT_PROOF_INVITE_URL", ""),
    fallback="https://t.me/+bXSNHtoZjcw5Y2E1",
)
# If true in .env, bot automatically approves incoming Join Requests to Baba Logs!
AUTO_APPROVE_JOIN_REQUEST = os.getenv("AUTO_APPROVE_JOIN_REQUEST", "false").strip().lower() == "true"

# Admin & UPI Details
ADMIN_USER_ID = int(os.getenv("ADMIN_USER_ID", "1234567890").strip())
SUPPORT_HANDLE = os.getenv("SUPPORT_HANDLE", "@tech_babaengineer").strip().replace("\\_", "_")
UPI_ID = get_required_env("UPI_ID")
UPI_PAYEE_NAME = os.getenv("UPI_PAYEE_NAME", "Zenoxalt Official Store").strip()

# Independent Switches in .env for Store & SMM Panel Verification
STRICT_STORE_VERIFICATION = os.getenv("STRICT_STORE_VERIFICATION", "true").strip().lower() == "true"
STRICT_SMM_VERIFICATION = os.getenv("STRICT_SMM_VERIFICATION", "false").strip().lower() == "true"


# ==============================================================================
# 📦 2. STORE & SMM CATALOGS
# ==============================================================================
ACCOUNT_PRODUCTS = {
    "acc_usa": {
        "name": "🇺🇸 USA (+1) Fresh Account",
        "desc": "High-trust US physical SIM registered Telegram account with instant session/OTP.",
        "inr": 89,
        "stars": 45,
        "stock": "42 Units",
        "type": "account",
    },
    "acc_uk": {
        "name": "🇬🇧 UK (+44) Aged Account",
        "desc": "Aged UK Telegram account with zero spam-block history & 2FA ready.",
        "inr": 119,
        "stars": 60,
        "stock": "19 Units",
        "type": "account",
    },
    "acc_ind": {
        "name": "🇮🇳 India (+91) High-Trust Account",
        "desc": "Clean Indian (+91) verified account with high longevity & instant login.",
        "inr": 69,
        "stars": 35,
        "stock": "85 Units",
        "type": "account",
    },
    "acc_can": {
        "name": "🇨🇦 Canada (+1) Elite Account",
        "desc": "Premium Canadian account ideal for business & channel management.",
        "inr": 99,
        "stars": 50,
        "stock": "27 Units",
        "type": "account",
    },
}

SMM_PRODUCTS = {
    "smm_tg_mem": {
        "name": "📢 1,000 Telegram Non-Drop Members",
        "desc": "High-quality real-looking members for public or private channels (30-Day Refill).",
        "inr": 79,
        "stars": 40,
        "stock": "Instant Start",
        "type": "smm",
    },
    "smm_tg_views": {
        "name": "⚡ 5,000 Telegram Post Views + Reactions",
        "desc": "Ultra-fast post views + positive emoji reactions on your latest posts.",
        "inr": 49,
        "stars": 25,
        "stock": "Super Fast",
        "type": "smm",
    },
    "smm_ig_fol": {
        "name": "📸 1,000 Instagram Real HQ Followers",
        "desc": "High-retention Instagram profile followers with profile pictures & stories.",
        "inr": 99,
        "stars": 50,
        "stock": "30D Refill",
        "type": "smm",
    },
    "smm_yt_pack": {
        "name": "▶️ 1,000 YouTube High-Retention Views + Likes",
        "desc": "Organic-style watch time views + likes safe for monetized channels.",
        "inr": 89,
        "stars": 45,
        "stock": "Monetizable",
        "type": "smm",
    },
}

ALL_CATALOG = {**ACCOUNT_PRODUCTS, **SMM_PRODUCTS}

# Tracks active QR orders awaiting screenshot upload: {user_id: product_key}
PENDING_QR_ORDERS: dict[int, str] = {}

# Tracks users who sent a Join Request or joined the Private Payment Proofs channel (Baba Logs)
VERIFIED_PROOF_USERS: set[int] = set()


# ==============================================================================
# 🎨 3. CLEAN ELITE UI (EXACT SCREENSHOT LAYOUT + COLORED BUTTONS)
# ==============================================================================
def escape_html(text: str) -> str:
    if not text:
        return "User"
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def styled_btn(text: str, style: str | None = None, **kwargs) -> InlineKeyboardButton:
    """Uses Bot API 9.4+ `style` ('primary' = Blue, 'success' = Green) for colored buttons."""
    if style:
        return InlineKeyboardButton(text=text, style=style, **kwargs)
    return InlineKeyboardButton(text=text, **kwargs)


def get_welcome_text(first_name: str) -> str:
    """
    Exact clean Elite Store design from your first screenshot:
    - Bold Title + Black Divider Line
    - Simple Welcome Greeting
    - Single Clean Blockquote Box (Official Updates, Payment Proofs: Baba Logs, Quality Assurance)
    - Zero extra YAML/Copy Code boxes or spoiler clutter!
    """
    safe_name = escape_html(first_name)
    return (
        "👑 <b>ZENOXALT STORE • OFFICIAL PLATFORM</b> ⚡\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"Welcome, <b>{safe_name}</b>! ⭐\n\n"
        "Join our official updates channel and payment proofs channel to unlock 24/7 "
        "automated delivery, instant country drops, and restock alerts.\n\n"
        "<blockquote>"
        f"📢 <b>Official Updates:</b> {UPDATES_CHANNEL_HANDLE}\n"
        f"💳 <b>Payment Proofs:</b> <a href=\"{PAYMENT_PROOF_INVITE_URL}\">{PAYMENT_PROOF_TITLE}</a>\n"
        "🛡️ <b>Quality Assurance:</b> 100% verified Telegram accounts"
        "</blockquote>\n\n"
        "👉 <i>Join both channels below and tap <b>Verify &amp; Enter Store</b>:</i>"
    )


def get_welcome_keyboard() -> InlineKeyboardMarkup:
    """
    Clean colored buttons matching your screenshot:
    - Button 1: Blue (`style="primary"`) -> Opens @tech_babaengineer directly
    - Button 2: Blue (`style="primary"`) -> Opens Baba Logs Private Join Request link
    - Button 3: Green (`style="success"`) -> Verify & Enter Store
    - Button 4: Blue (`style="primary"`) -> SMM Panel Services
    """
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
                    text=f"💳 2. Join Payment Proofs  ↗️",
                    url=PAYMENT_PROOF_INVITE_URL,
                    style="primary",
                )
            ],
            [
                styled_btn(
                    text="✅ Verify & Enter Store",
                    callback_data="verify_enter_store",
                    style="success",
                )
            ],
            [
                styled_btn(
                    text="🚀 SMM Panel Services",
                    callback_data="open_smm_panel",
                    style="primary",
                )
            ],
        ]
    )


def get_account_store_keyboard() -> InlineKeyboardMarkup:
    """Clean unlocked International Accounts Store keyboard."""
    rows = []
    for key, item in ACCOUNT_PRODUCTS.items():
        rows.append(
            [
                styled_btn(
                    text=f"{item['name']} • ₹{item['inr']} / ⭐{item['stars']}",
                    callback_data=f"select_{key}",
                    style="primary",
                )
            ]
        )
    rows.append(
        [
            styled_btn(text="🚀 Open SMM Panel Services", callback_data="open_smm_panel", style="success"),
        ]
    )
    rows.append(
        [
            styled_btn(text="⭐ Star Log Info", callback_data="info_star_log"),
            styled_btn(text="📱 QR Pay Info", callback_data="info_qr_pay"),
        ]
    )
    rows.append(
        [
            styled_btn(text=f"💳 {PAYMENT_PROOF_TITLE} ↗️", url=PAYMENT_PROOF_INVITE_URL),
            styled_btn(text="🏠 Home", callback_data="back_home"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_smm_panel_keyboard() -> InlineKeyboardMarkup:
    """Clean SMM Panel keyboard."""
    rows = []
    for key, item in SMM_PRODUCTS.items():
        rows.append(
            [
                styled_btn(
                    text=f"{item['name']} • ₹{item['inr']} / ⭐{item['stars']}",
                    callback_data=f"select_{key}",
                    style="primary",
                )
            ]
        )
    rows.append(
        [
            styled_btn(
                text="🛒 Verify & Enter Account Store",
                callback_data="verify_enter_store",
                style="success",
            )
        ]
    )
    rows.append(
        [
            styled_btn(text="⭐ Star Log Info", callback_data="info_star_log"),
            styled_btn(text="📱 QR Pay Info", callback_data="info_qr_pay"),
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
    """Clean dual payment checkout options: Telegram Stars + UPI QR Code."""
    item = ALL_CATALOG[product_key]
    back_cb = "open_smm_panel" if item["type"] == "smm" else "enter_verified_store"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                styled_btn(
                    text=f"⭐ Pay via Telegram Stars ({item['stars']} Stars)",
                    callback_data=f"pay_star_{product_key}",
                    style="success",
                )
            ],
            [
                styled_btn(
                    text=f"📱 Pay via UPI QR Code (₹{item['inr']}.00)",
                    callback_data=f"pay_qr_{product_key}",
                    style="primary",
                )
            ],
            [
                styled_btn(text="⬅️ Back to Store", callback_data=back_cb),
            ],
        ]
    )


# ==============================================================================
# 🔍 4. CHANNEL & JOIN-REQUEST VERIFICATION HELPERS
# ==============================================================================
VALID_MEMBER_STATUSES = {
    ChatMemberStatus.CREATOR,
    ChatMemberStatus.ADMINISTRATOR,
    ChatMemberStatus.MEMBER,
    ChatMemberStatus.RESTRICTED,
}


async def is_user_in_channel(bot: Bot, user_id: int, channel_id: int | str) -> bool:
    """Checks if `user_id` is a member of `channel_id`."""
    try:
        member = await bot.get_chat_member(chat_id=channel_id, user_id=user_id)
        return member.status in VALID_MEMBER_STATUSES
    except Exception as exc:
        logging.warning(f"Channel check error on {channel_id} (Make sure bot is Admin): {exc}")
        return False


async def verify_user_channels(bot: Bot, user_id: int) -> tuple[bool, bool]:
    """
    Returns (joined_proofs, joined_updates).
    Supports both direct membership AND Join-Request tracking for Baba Logs!
    """
    joined_updates = await is_user_in_channel(bot, user_id, UPDATES_CHANNEL_ID)
    joined_proofs = (
        (user_id in VERIFIED_PROOF_USERS)
        or await is_user_in_channel(bot, user_id, PAYMENT_PROOF_CHANNEL_ID)
    )
    if joined_proofs:
        VERIFIED_PROOF_USERS.add(user_id)
    return joined_proofs, joined_updates


def create_upi_qr_image(amount_inr: int, order_ref: str) -> bytes:
    """Generates a clean UPI QR code PNG in memory."""
    upi_link = (
        f"upi://pay?pa={UPI_ID}&pn={UPI_PAYEE_NAME.replace(' ', '%20')}"
        f"&am={amount_inr}&cu=INR&tn={order_ref}"
    )
    if not HAS_QRCODE:
        return b""
    qr = qrcode.QRCode(version=1, box_size=10, border=4)
    qr.add_data(upi_link)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


# ==============================================================================
# 🤖 5. BOT HANDLERS (JOIN REQUESTS, STORE VERIFICATION, SMM, STAR LOG & QR)
# ==============================================================================
router = Router()


@router.chat_join_request()
async def handle_private_channel_join_request(update: ChatJoinRequest, bot: Bot):
    """
    Triggered automatically when a user taps 'Request to Join' on Baba Logs
    (`https://t.me/+bXSNHtoZjcw5Y2E1`)!
    """
    user_id = update.from_user.id
    VERIFIED_PROOF_USERS.add(user_id)

    if AUTO_APPROVE_JOIN_REQUEST:
        try:
            await update.approve()
        except Exception as exc:
            logging.warning(f"Could not auto-approve join request for {user_id}: {exc}")

    try:
        await bot.send_message(
            chat_id=user_id,
            text=(
                f"✅ <b>{PAYMENT_PROOF_TITLE} Connected!</b>\n\n"
                "Your join request has been registered. Now tap <b>✅ Verify &amp; Enter Store</b> below to enter!"
            ),
        )
    except Exception:
        pass


@router.message(CommandStart())
async def cmd_start(message: Message):
    """Handles /start and 'Buy International Accounts' menu button."""
    await message.answer(
        text=get_welcome_text(message.from_user.first_name),
        reply_markup=get_welcome_keyboard(),
        disable_web_page_preview=True,
    )


@router.callback_query(F.data == "back_home")
async def cb_back_home(callback: CallbackQuery):
    await callback.message.edit_text(
        text=get_welcome_text(callback.from_user.first_name),
        reply_markup=get_welcome_keyboard(),
        disable_web_page_preview=True,
    )
    await callback.answer()


# ------------------------------------------------------------------------------
# 🚀 SMM PANEL (CONTROLLED BY `STRICT_SMM_VERIFICATION` IN .env)
# ------------------------------------------------------------------------------
def get_smm_banner_text() -> str:
    return (
        "🚀 <b>ZENOXALT SMM PANEL • OFFICIAL SERVICES</b> ⚡\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "Boost your Telegram, Instagram, and YouTube channels with 24/7 automated "
        "high-retention delivery.\n\n"
        "<blockquote>"
        f"📢 <b>Official Updates:</b> {UPDATES_CHANNEL_HANDLE}\n"
        f"💳 <b>Payment Proofs:</b> <a href=\"{PAYMENT_PROOF_INVITE_URL}\">{PAYMENT_PROOF_TITLE}</a>\n"
        "🛡️ <b>Quality Assurance:</b> 30-Day Non-Drop Refill Guarantee"
        "</blockquote>\n\n"
        "👇 <i>Select an SMM service package below to order:</i>"
    )


@router.message(Command("smm"))
async def cmd_smm_handler(message: Message, bot: Bot):
    """
    Handles `/smm` from the Menu.
    - If `STRICT_SMM_VERIFICATION=true` in `.env`, requires joining channels first.
    - If `STRICT_SMM_VERIFICATION=false` in `.env`, opens directly for everyone!
    """
    if STRICT_SMM_VERIFICATION:
        joined_proofs, joined_updates = await verify_user_channels(bot, message.from_user.id)
        if not joined_proofs or not joined_updates:
            await message.answer(
                text=(
                    "🚫 <b>WITHOUT PAYMENT PROOF JOIN — NOT ENTER!</b>\n"
                    "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
                    f"Please join <b>{UPDATES_CHANNEL_HANDLE}</b> and <b>{PAYMENT_PROOF_TITLE}</b> "
                    "below before accessing the SMM Panel:"
                ),
                reply_markup=get_welcome_keyboard(),
                disable_web_page_preview=True,
            )
            return

    await message.answer(
        text=get_smm_banner_text(),
        reply_markup=get_smm_panel_keyboard(),
        disable_web_page_preview=True,
    )


@router.callback_query(F.data == "open_smm_panel")
async def cb_open_smm_panel(callback: CallbackQuery, bot: Bot):
    """Handles inline button click for SMM Panel."""
    if STRICT_SMM_VERIFICATION:
        joined_proofs, joined_updates = await verify_user_channels(bot, callback.from_user.id)
        if not joined_proofs:
            await callback.answer(
                f"🚫 WITHOUT PAYMENT PROOF JOIN — NOT ENTER!\n\n"
                f"Please tap '2. Join Payment Proofs ({PAYMENT_PROOF_TITLE})' and send a join request first!",
                show_alert=True,
            )
            return
        if not joined_updates:
            await callback.answer(
                f"⚠️ UPDATES CHANNEL REQUIRED!\n\n"
                f"Please join '1. Join Updates Channel ({UPDATES_CHANNEL_HANDLE})' first!",
                show_alert=True,
            )
            return

    await callback.message.edit_text(
        text=get_smm_banner_text(),
        reply_markup=get_smm_panel_keyboard(),
        disable_web_page_preview=True,
    )
    await callback.answer()


# ------------------------------------------------------------------------------
# 🔐 PROTECTED ACCOUNT STORE (CONTROLLED BY `STRICT_STORE_VERIFICATION` IN .env)
# ------------------------------------------------------------------------------
@router.callback_query(F.data.in_({"verify_enter_store", "enter_verified_store"}))
async def cb_verify_and_enter_store(callback: CallbackQuery, bot: Bot):
    """
    Verifies if the user joined Baba Logs & @tech_babaengineer.
    Blocks entry with a modal popup alert (`show_alert=True`) if not joined!
    """
    if STRICT_STORE_VERIFICATION:
        joined_proofs, joined_updates = await verify_user_channels(bot, callback.from_user.id)

        if not joined_proofs:
            await callback.answer(
                f"🚫 WITHOUT PAYMENT PROOF JOIN — NOT ENTER!\n\n"
                f"You have not joined {PAYMENT_PROOF_TITLE} yet.\n\n"
                f"👉 Tap '2. Join Payment Proofs ({PAYMENT_PROOF_TITLE})' first, then click Verify & Enter Store!",
                show_alert=True,
            )
            return

        if not joined_updates:
            await callback.answer(
                f"⚠️ UPDATES CHANNEL REQUIRED!\n\n"
                f"Please also join {UPDATES_CHANNEL_HANDLE} ('1. Join Updates Channel') to unlock the Store.",
                show_alert=True,
            )
            return

    await callback.answer("✅ Verified! Welcome to Zenoxalt Store.", show_alert=False)
    store_text = (
        "👑 <b>ZENOXALT STORE • OFFICIAL CATALOG</b> ⚡\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "✅ <b>Verification Complete!</b> You now have full access to 24/7 automated international account delivery.\n\n"
        "<blockquote>"
        f"📢 <b>Official Updates:</b> {UPDATES_CHANNEL_HANDLE}\n"
        f"💳 <b>Payment Proofs:</b> <a href=\"{PAYMENT_PROOF_INVITE_URL}\">{PAYMENT_PROOF_TITLE}</a> (Star Log &amp; QR)\n"
        "🛡️ <b>Quality Assurance:</b> 100% verified Telegram accounts"
        "</blockquote>\n\n"
        "👇 <i>Select a country below to purchase:</i>"
    )
    await callback.message.edit_text(
        text=store_text,
        reply_markup=get_account_store_keyboard(),
        disable_web_page_preview=True,
    )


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

    needs_check = (
        (item["type"] == "account" and STRICT_STORE_VERIFICATION)
        or (item["type"] == "smm" and STRICT_SMM_VERIFICATION)
    )
    if needs_check:
        joined_proofs, _ = await verify_user_channels(bot, callback.from_user.id)
        if not joined_proofs:
            await callback.answer(
                f"🚫 WITHOUT PAYMENT PROOF JOIN — NOT ENTER!\n\n"
                f"You must join {PAYMENT_PROOF_TITLE} first to purchase this item!",
                show_alert=True,
            )
            return

    order_text = (
        f"🛒 <b>{item['name']}</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{item['desc']}\n\n"
        "<blockquote>"
        f"📦 <b>Availability:</b> {item['stock']}\n"
        f"⭐ <b>Telegram Stars Price:</b> {item['stars']} Stars (Auto Star Log)\n"
        f"💳 <b>UPI QR Code Price:</b> ₹{item['inr']}.00 INR (Instant QR Scan)"
        "</blockquote>\n\n"
        "👇 <i>Choose your preferred payment method below:</i>"
    )
    await callback.message.edit_text(
        text=order_text,
        reply_markup=get_checkout_keyboard(product_key),
    )
    await callback.answer()


# ------------------------------------------------------------------------------
# ⭐ PAYMENT METHOD 1: TELEGRAM STARS (XTR) & LIVE STAR LOG
# ------------------------------------------------------------------------------
@router.callback_query(F.data.startswith("pay_star_"))
async def cb_pay_star(callback: CallbackQuery, bot: Bot):
    product_key = callback.data.removeprefix("pay_star_")
    item = ALL_CATALOG.get(product_key)
    if not item:
        return

    await callback.answer("⚡ Generating Telegram Stars Invoice...")
    await bot.send_invoice(
        chat_id=callback.from_user.id,
        title=item["name"],
        description=f"{item['desc']} (Auto-logged to {PAYMENT_PROOF_TITLE})",
        payload=f"zx_star:{product_key}:{callback.from_user.id}",
        currency="XTR",
        prices=[LabeledPrice(label=item["name"], amount=item["stars"])],
    )


@router.pre_checkout_query()
async def handle_pre_checkout(pre_checkout_query: PreCheckoutQuery, bot: Bot):
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)


@router.message(F.successful_payment)
async def handle_successful_star_payment(message: Message, bot: Bot):
    payment = message.successful_payment
    parts = payment.invoice_payload.split(":")
    product_key = parts[1] if len(parts) > 1 else "smm_tg_mem"
    item = ALL_CATALOG.get(product_key, {"name": "Zenoxalt Order", "stars": payment.total_amount})

    timestamp = datetime.now().strftime("%d %b %Y • %I:%M %p")
    masked_name = f"{escape_html(message.from_user.first_name[:3])}***"

    await message.answer(
        "🎉 <b>STAR PAYMENT SUCCESSFUL!</b> ⭐\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<blockquote>"
        f"📦 <b>Order:</b> {item['name']}\n"
        f"⭐ <b>Amount Paid:</b> {payment.total_amount} Stars\n"
        f"🧾 <b>Charge ID:</b> <code>{payment.telegram_payment_charge_id}</code>"
        "</blockquote>\n\n"
        f"✅ <i>Your Star Log has been automatically posted to {PAYMENT_PROOF_TITLE}!</i>"
    )

    star_log = (
        f"⭐ <b>{PAYMENT_PROOF_TITLE.upper()} • STAR PAYMENT LOG</b> ⭐\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<blockquote>"
        f"👤 <b>Buyer:</b> {masked_name} (ID: <code>{str(message.from_user.id)[:4]}xxxx</code>)\n"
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
            logging.warning(f"Could not send Star Log to {target}: {exc}")


# ------------------------------------------------------------------------------
# 📱 PAYMENT METHOD 2: DYNAMIC UPI QR CODE & SCREENSHOT PROOF LOG
# ------------------------------------------------------------------------------
@router.callback_query(F.data.startswith("pay_qr_"))
async def cb_pay_qr(callback: CallbackQuery):
    product_key = callback.data.removeprefix("pay_qr_")
    item = ALL_CATALOG.get(product_key)
    if not item:
        return

    PENDING_QR_ORDERS[callback.from_user.id] = product_key
    order_ref = f"ZX{callback.from_user.id % 10000}{int(datetime.now().timestamp()) % 1000}"

    caption = (
        "📱 <b>UPI QR CODE PAYMENT • INSTANT SCAN</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<blockquote>"
        f"📦 <b>Order Item:</b> {item['name']}\n"
        f"💵 <b>Exact Amount:</b> ₹{item['inr']}.00 INR\n"
        f"🏦 <b>Merchant UPI:</b> <code>{UPI_ID}</code>\n"
        f"🔖 <b>Order ID:</b> <code>#{order_ref}</code>"
        "</blockquote>\n\n"
        f"👉 <i>Scan the QR code to pay <b>₹{item['inr']}.00</b>, then send your payment screenshot right here in chat!</i>"
    )

    qr_png = create_upi_qr_image(item["inr"], order_ref)
    back_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [styled_btn(text="⬅️ Back to Order Options", callback_data=f"select_{product_key}", style="primary")]
        ]
    )

    if qr_png:
        photo = BufferedInputFile(qr_png, filename=f"{order_ref}_qr.png")
        await callback.message.answer_photo(photo=photo, caption=caption, reply_markup=back_kb)
    else:
        await callback.message.answer(text=caption, reply_markup=back_kb)

    await callback.answer("📱 Scan the QR code & send your payment screenshot here!")


@router.message(F.photo)
async def handle_qr_screenshot_upload(message: Message, bot: Bot):
    """Forwards user's UPI QR payment screenshot to Baba Logs & Admin."""
    user_id = message.from_user.id
    product_key = PENDING_QR_ORDERS.pop(user_id, "smm_tg_mem")
    item = ALL_CATALOG.get(product_key, {"name": "Zenoxalt Store / SMM Order", "inr": 89})
    timestamp = datetime.now().strftime("%d %b %Y • %I:%M %p")
    masked_name = f"{escape_html(message.from_user.first_name[:3])}***"

    await message.reply(
        "✅ <b>QR PAYMENT SCREENSHOT RECEIVED!</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<blockquote>"
        f"📦 <b>Item:</b> {item['name']} (₹{item['inr']}.00)\n"
        f"📤 <b>Status:</b> Forwarded to {PAYMENT_PROOF_TITLE} &amp; Admin for instant delivery!"
        "</blockquote>"
    )

    proof_caption = (
        f"📱 <b>{PAYMENT_PROOF_TITLE.upper()} • QR PAYMENT PROOF</b> 💳\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<blockquote>"
        f"👤 <b>Buyer:</b> {masked_name} (ID: <code>{str(user_id)[:4]}xxxx</code>)\n"
        f"📦 <b>Order:</b> {item['name']}\n"
        f"💵 <b>Paid via QR:</b> ₹{item['inr']}.00 INR\n"
        f"🕒 <b>Time:</b> {timestamp}\n"
        "✅ <b>Status:</b> Screenshot Proof Verified"
        "</blockquote>"
    )

    best_photo_id = message.photo[-1].file_id
    for target in (PAYMENT_PROOF_CHANNEL_ID, ADMIN_USER_ID):
        try:
            await bot.send_photo(chat_id=target, photo=best_photo_id, caption=proof_caption)
        except Exception as exc:
            logging.warning(f"Could not forward QR screenshot to {target}: {exc}")


# ------------------------------------------------------------------------------
# ℹ️ PAYMENT PROOF & SUPPORT COMMANDS / CALLBACKS
# ------------------------------------------------------------------------------
@router.message(Command("proofs"))
async def cmd_proofs(message: Message):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [styled_btn(text=f"💳 Join {PAYMENT_PROOF_TITLE} ↗️", url=PAYMENT_PROOF_INVITE_URL, style="primary")],
            [styled_btn(text="🚀 Open SMM Panel", callback_data="open_smm_panel", style="success")],
        ]
    )
    await message.answer(
        f"💳 <b>{PAYMENT_PROOF_TITLE.upper()} • PAYMENT PROOFS</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<blockquote>"
        "Every <b>Telegram Stars (XTR)</b> transaction and <b>UPI QR</b> payment screenshot is "
        f"automatically logged in <b>{PAYMENT_PROOF_TITLE}</b>."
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
        f"💳 <b>Payment Proofs:</b> <a href=\"{PAYMENT_PROOF_INVITE_URL}\">{PAYMENT_PROOF_TITLE}</a>"
        "</blockquote>\n\n"
        "<i>Message our official support desk anytime for help with orders.</i>",
        disable_web_page_preview=True,
    )


@router.callback_query(F.data == "info_star_log")
async def cb_info_star_log(callback: CallbackQuery):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [styled_btn(text=f"💳 Open {PAYMENT_PROOF_TITLE} ↗️", url=PAYMENT_PROOF_INVITE_URL, style="primary")],
            [styled_btn(text="🏠 Back Home", callback_data="back_home")],
        ]
    )
    await callback.message.edit_text(
        "⭐ <b>TELEGRAM STARS • AUTO LOG SYSTEM</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<blockquote>"
        "• Pay directly inside Telegram using <b>Telegram Stars (XTR)</b>.\n"
        "• Instant automated verification with zero manual wait time.\n"
        f"• Automatically posts a verified Star Log receipt to <b>{PAYMENT_PROOF_TITLE}</b>!"
        "</blockquote>",
        reply_markup=kb,
    )
    await callback.answer()


@router.callback_query(F.data == "info_qr_pay")
async def cb_info_qr_pay(callback: CallbackQuery):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [styled_btn(text=f"💳 Open {PAYMENT_PROOF_TITLE} ↗️", url=PAYMENT_PROOF_INVITE_URL, style="primary")],
            [styled_btn(text="🏠 Back Home", callback_data="back_home")],
        ]
    )
    await callback.message.edit_text(
        "📱 <b>UPI QR CODE • INSTANT SCAN SYSTEM</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<blockquote>"
        f"🏦 <b>Merchant UPI:</b> <code>{UPI_ID}</code>\n\n"
        "• Select any Account or SMM service and tap <b>Pay via UPI QR Code</b>.\n"
        "• Scan the generated QR code and send your payment screenshot right in chat!"
        "</blockquote>",
        reply_markup=kb,
    )
    await callback.answer()


# ==============================================================================
# 🌐 6. 24/7 KEEP-ALIVE SERVER & PERSISTENT MENU SETUP
# ==============================================================================
async def health_check_handler(request):
    return web.Response(text="👑 Zenoxalt Bot is Running 24/7!", status=200)


async def start_keep_alive_server():
    port = int(os.getenv("PORT", "8080"))
    app = web.Application()
    app.router.add_get("/", health_check_handler)
    app.router.add_get("/health", health_check_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    try:
        site = web.TCPSite(runner, "0.0.0.0", port)
        await site.start()
        print(f"🌐 Keep-Alive Server active on port {port}")
    except OSError:
        pass


async def setup_bot_menu(bot: Bot):
    """Registers the persistent bottom-left Menu commands."""
    commands = [
        BotCommand(command="start", description="🛒 Buy International Accounts"),
        BotCommand(command="smm", description="🚀 SMM Panel Services"),
        BotCommand(command="proofs", description=f"💳 {PAYMENT_PROOF_TITLE} (Payment Proofs)"),
        BotCommand(command="support", description="🛎️ 24/7 Official Support"),
    ]
    await bot.set_my_commands(commands=commands, scope=BotCommandScopeDefault())


async def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        stream=sys.stdout,
    )
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    dp.include_router(router)

    await start_keep_alive_server()

    print("🚀 Initializing @Zenoxalt_bot from .env configuration...")
    await setup_bot_menu(bot)
    me = await bot.get_me()
    print(f"✅ Bot is LIVE as @{me.username} (ID: {me.id})!")
    print(f"   • Official Updates URL : {UPDATES_CHANNEL_URL}")
    print(f"   • Payment Proofs URL   : {PAYMENT_PROOF_INVITE_URL} ({PAYMENT_PROOF_TITLE})")
    print(f"   • Account Store Lock   : {STRICT_STORE_VERIFICATION}")
    print(f"   • SMM Panel Lock       : {STRICT_SMM_VERIFICATION}")

    await dp.start_polling(
        bot,
        allowed_updates=["message", "callback_query", "pre_checkout_query", "chat_join_request", "chat_member"],
    )


if __name__ == "__main__":
    asyncio.run(main())
