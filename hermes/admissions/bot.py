"""Telegram bot for kindergarten admissions & marketing.

Handles inbound messages from prospective parents, routes them through the
AdmissionsAgent (Claude), and persists leads + conversation history.

Commands
--------
/start   — greeting & menu
/tour    — jump straight to tour scheduling
/fees    — show fee schedule
/info    — show programme overview
/contact — show contact details
"""

import asyncio
import logging

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from hermes.admissions.agent import AdmissionsAgent
from hermes.admissions.database import (
    upsert_lead_by_chat_id,
    update_lead,
)
from hermes.admissions.knowledge import SCHOOL, PROGRAMS, FEES, TOUR_SLOTS
from hermes.admissions.models import LeadStatus, Language
from hermes.core.config import settings

logger = logging.getLogger(__name__)

_agent = AdmissionsAgent()

# ── Helpers ───────────────────────────────────────────────────────────────────

def _main_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🏫 About the School", callback_data="cb_about"),
            InlineKeyboardButton("📚 Programmes", callback_data="cb_programmes"),
        ],
        [
            InlineKeyboardButton("💴 Fees", callback_data="cb_fees"),
            InlineKeyboardButton("📅 Book a Tour", callback_data="cb_tour"),
        ],
        [
            InlineKeyboardButton("📍 Location & Hours", callback_data="cb_location"),
            InlineKeyboardButton("📞 Contact Us", callback_data="cb_contact"),
        ],
    ])


def _tour_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(slot, callback_data=f"cb_tour_slot:{slot}")]
        for slot in TOUR_SLOTS
    ]
    buttons.append([InlineKeyboardButton("↩ Back to menu", callback_data="cb_menu")])
    return InlineKeyboardMarkup(buttons)


WELCOME_EN = (
    f"👋 Welcome to *{SCHOOL['name_en']}* — _{SCHOOL['tagline']}_\n\n"
    "I'm *Hana*, your virtual admissions advisor. I'm here to answer all your "
    "questions about our English immersion programmes for children aged 2–6.\n\n"
    "You can:\n"
    "• Ask me *anything* in English or Japanese 🇬🇧🇯🇵\n"
    "• Use the buttons below to explore\n"
    "• Type `/tour` to book a school visit\n\n"
    "How can I help you today? 😊"
)

WELCOME_JA = (
    f"👋 *{SCHOOL['name_ja']}*へようこそ！\n"
    f"_{SCHOOL['tagline']}_\n\n"
    "私はハナ、バーチャル入園アドバイザーです。2〜6歳のお子さまを対象とした英語イマージョンプログラムについて、"
    "何でもお気軽にご質問ください。\n\n"
    "• 日本語または英語でご質問いただけます 🇯🇵🇬🇧\n"
    "• 下のボタンからご案内します\n"
    "• `/tour` で学校見学のご予約もできます\n\n"
    "本日はどのようなことでお手伝いできますか？ 😊"
)


# ── Staff notification ────────────────────────────────────────────────────────

async def _notify_staff(context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    staff_chat = settings.admissions_staff_chat_id
    if not staff_chat:
        return
    try:
        await context.bot.send_message(chat_id=staff_chat, text=text, parse_mode="Markdown")
    except Exception as exc:
        logger.warning("Staff notification failed: %s", exc)


# ── Command handlers ──────────────────────────────────────────────────────────

async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lead = await upsert_lead_by_chat_id(
        chat_id=update.effective_chat.id,
        telegram_user_id=update.effective_user.id if update.effective_user else None,
        telegram_username=update.effective_user.username if update.effective_user else None,
    )
    await update.message.reply_text(
        WELCOME_EN,
        parse_mode="Markdown",
        reply_markup=_main_menu_keyboard(),
    )
    # Notify staff of new lead
    user = update.effective_user
    username_str = f"@{user.username}" if (user and user.username) else "no username"
    asyncio.create_task(
        _notify_staff(
            context,
            f"🆕 *New admissions inquiry*\n"
            f"From: {username_str} (chat {update.effective_chat.id})\n"
            f"Lead ID: `{lead.id}`",
        )
    )


async def tour_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lead = await upsert_lead_by_chat_id(chat_id=update.effective_chat.id)
    if lead.language == Language.ja:
        text = (
            "🗓 *学校見学のご予約*\n\n"
            "以下の日程からご都合の良いお時間をお選びください。\n"
            "ご希望の日程をタップすると、担当者からご連絡いたします。"
        )
    else:
        text = (
            "🗓 *Book a School Tour*\n\n"
            "Choose a time that works for you below.\n"
            "Tap your preferred slot and our team will confirm with you shortly."
        )
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=_tour_keyboard())


async def fees_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lead = await upsert_lead_by_chat_id(chat_id=update.effective_chat.id)
    lines = ["💴 *Fee Schedule*\n"]
    for k, v in FEES.items():
        lines.append(f"• *{k.replace('_', ' ').title()}*: {v}")
    lines.append(
        "\n_All fees are in Japanese Yen. Monthly tuition varies by programme — "
        "type /info to see programme details._"
    )
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def info_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lead = await upsert_lead_by_chat_id(chat_id=update.effective_chat.id)
    lines = [f"📚 *Programmes at {SCHOOL['name_en']}*\n"]
    for p in PROGRAMS:
        note = f"\n  _{p['note']}_" if p.get("note") else ""
        lines.append(
            f"*{p['name']}* ({p['ages']})\n"
            f"  {p['days']} · {p['hours']} · {p['fee_monthly']}/month{note}\n"
        )
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def contact_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        f"📞 *Contact {SCHOOL['name_en']}*\n\n"
        f"📍 {SCHOOL['location_en']}\n"
        f"🚉 {SCHOOL['nearest_station']}\n"
        f"📱 {SCHOOL['phone']}\n"
        f"✉️ {SCHOOL['email']}\n"
        f"🌐 {SCHOOL['website']}\n"
        f"📸 Instagram: {SCHOOL['instagram']}\n\n"
        f"🕐 Office Hours: {SCHOOL['office_hours']}"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


# ── Inline button callbacks ───────────────────────────────────────────────────

_ABOUT_TEXT = (
    f"🏫 *About {SCHOOL['name_en']}*\n\n"
    "We are a premium English immersion kindergarten in the heart of Tokyo, welcoming children "
    "from 35+ countries aged 2–6 years.\n\n"
    "Our play-based curriculum blends authentic English immersion with Japanese cultural learning, "
    "STEM exploration, music, and movement — all in a safe, nurturing environment.\n\n"
    "• Native English-speaking teachers\n"
    "• Child-to-teacher ratio: 5:1 (toddlers), 7:1 (KG)\n"
    "• Accredited by Japan Ministry of Education (認可幼稚園)\n"
    "• CIS associate member\n"
    "• Transition support to international primary schools\n\n"
    "_Ask me anything, or type /tour to visit us!_"
)

_LOCATION_TEXT = (
    f"📍 *Location & Access*\n\n"
    f"*{SCHOOL['name_en']}*\n"
    f"{SCHOOL['location_en']}\n\n"
    f"🚉 {SCHOOL['nearest_station']}\n"
    f"🕐 Office Hours: {SCHOOL['office_hours']}\n\n"
    "_We are a 5-minute walk from Hiroo Station, Exit 1. "
    "A safe drop-off zone is available in front of the school._"
)


async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "cb_menu":
        await query.edit_message_text(
            "What would you like to know?",
            reply_markup=_main_menu_keyboard(),
        )
    elif data == "cb_about":
        await query.edit_message_text(_ABOUT_TEXT, parse_mode="Markdown")
    elif data == "cb_programmes":
        lines = [f"📚 *Programmes at {SCHOOL['name_en']}*\n"]
        for p in PROGRAMS:
            note = f"\n  _{p['note']}_" if p.get("note") else ""
            lines.append(
                f"*{p['name']}* ({p['ages']})\n"
                f"  {p['days']} · {p['hours']} · {p['fee_monthly']}/month{note}\n"
            )
        lines.append("_Type /tour to book a visit, or ask me any questions!_")
        await query.edit_message_text("\n".join(lines), parse_mode="Markdown")
    elif data == "cb_fees":
        lines = ["💴 *Fee Schedule*\n"]
        for k, v in FEES.items():
            lines.append(f"• *{k.replace('_', ' ').title()}*: {v}")
        await query.edit_message_text("\n".join(lines), parse_mode="Markdown")
    elif data == "cb_tour":
        lead = await upsert_lead_by_chat_id(chat_id=query.message.chat_id)
        if lead.language == Language.ja:
            text = (
                "🗓 *学校見学のご予約*\n\n"
                "ご都合の良いお時間をお選びください："
            )
        else:
            text = (
                "🗓 *Book a School Tour*\n\n"
                "Choose your preferred time:"
            )
        await query.edit_message_text(
            text, parse_mode="Markdown", reply_markup=_tour_keyboard()
        )
    elif data == "cb_location":
        await query.edit_message_text(_LOCATION_TEXT, parse_mode="Markdown")
    elif data == "cb_contact":
        text = (
            f"📞 *Contact Us*\n\n"
            f"📱 {SCHOOL['phone']}\n"
            f"✉️ {SCHOOL['email']}\n"
            f"🌐 {SCHOOL['website']}\n"
            f"📸 {SCHOOL['instagram']}\n\n"
            f"🕐 {SCHOOL['office_hours']}"
        )
        await query.edit_message_text(text, parse_mode="Markdown")
    elif data.startswith("cb_tour_slot:"):
        slot = data.split(":", 1)[1]
        lead = await upsert_lead_by_chat_id(chat_id=query.message.chat_id)
        await update_lead(lead.id, {
            "preferred_tour_date": slot,
            "tour_requested": 1,
            "status": LeadStatus.tour_requested.value,
        })
        if lead.language == Language.ja:
            confirmation = (
                f"✅ *{slot}* のご見学リクエストを受け付けました！\n\n"
                "担当スタッフより確認のご連絡をさしあげますので、お名前とご連絡先をお知らせいただけますか？"
            )
        else:
            confirmation = (
                f"✅ Tour request received for *{slot}*!\n\n"
                "Our admissions team will be in touch to confirm. "
                "Could you share your name and best contact details?"
            )
        await query.edit_message_text(confirmation, parse_mode="Markdown")
        # Alert staff
        asyncio.create_task(
            _notify_staff(
                context,
                f"🗓 *Tour requested*\n"
                f"Slot: {slot}\n"
                f"Lead: `{lead.id}`\n"
                f"Parent: {lead.parent_name or 'unknown'}\n"
                f"Contact: {lead.parent_email or lead.parent_phone or 'not yet collected'}",
            )
        )


# ── Free-text message handler ─────────────────────────────────────────────────

async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    if not msg or not msg.text:
        return

    chat_id = msg.chat_id
    user_text = msg.text.strip()

    # Get or create the lead record
    lead = await upsert_lead_by_chat_id(
        chat_id=chat_id,
        telegram_user_id=msg.from_user.id if msg.from_user else None,
        telegram_username=msg.from_user.username if msg.from_user else None,
    )

    # Show typing indicator
    await context.bot.send_chat_action(chat_id=chat_id, action="typing")

    try:
        reply = await _agent.reply(lead, user_text)
    except Exception as exc:
        logger.error("AdmissionsAgent error for lead %s: %s", lead.id, exc, exc_info=True)
        if lead.language == Language.ja:
            reply = (
                "申し訳ありません、一時的な問題が発生しました。\n"
                f"直接ご連絡いただけますか？\n"
                f"📧 {SCHOOL['email']}\n📱 {SCHOOL['phone']}"
            )
        else:
            reply = (
                "Sorry, I'm having a momentary hiccup. 😔\n"
                f"Please reach us directly at:\n"
                f"📧 {SCHOOL['email']}\n📱 {SCHOOL['phone']}"
            )

    await msg.reply_text(reply, parse_mode="Markdown")


# ── Bot factory ────────────────────────────────────────────────────────────────

def build_admissions_application() -> Application:
    token = settings.admissions_bot_token
    if not token:
        raise ValueError("ADMISSIONS_BOT_TOKEN is not configured")

    app = Application.builder().token(token).build()

    app.add_handler(CommandHandler("start", start_handler))
    app.add_handler(CommandHandler("tour", tour_command_handler))
    app.add_handler(CommandHandler("fees", fees_command_handler))
    app.add_handler(CommandHandler("info", info_command_handler))
    app.add_handler(CommandHandler("contact", contact_command_handler))
    app.add_handler(CallbackQueryHandler(callback_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))

    return app
