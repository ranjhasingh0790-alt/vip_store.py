
import os
import sqlite3
import threading
import math
import telebot

from datetime import datetime, timedelta
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton

# =================================
# CONFIGURATION
# =================================

TOKEN = os.getenv("BOT_TOKEN")

if not TOKEN:
    raise ValueError("BOT_TOKEN is missing!")

bot = telebot.TeleBot(TOKEN)

ADMIN_ID = 8280336928
UPI_ID = "paytm.s3f4ais@pty"
QR_IMAGE_PATH = "qr.png"
DB_PATH = "subscriptions.db"

conn = sqlite3.connect(
    DB_PATH,
    check_same_thread=False,
    timeout=30
)

conn.row_factory = sqlite3.Row
db_lock = threading.Lock()

# =================================
# DATABASE SETUP
# =================================

with db_lock:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS subscriptions (
            user_id INTEGER PRIMARY KEY,
            plan TEXT NOT NULL,
            expiry TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS drafts (
            user_id INTEGER PRIMARY KEY,
            plan TEXT,
            price INTEGER,
            days INTEGER
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            plan TEXT NOT NULL,
            price INTEGER NOT NULL,
            days INTEGER NOT NULL,
            screenshot_file_id TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            created_at TEXT
        )
    """)

    conn.commit()


# =================================
# WELCOME MESSAGE
# =================================

WELCOME_MESSAGE = """
🔥 WELCOME TO VIP STORE 🔥

Welcome! We're glad to have you here.

✨ Explore our subscription plans.
🎯 Check out the demo.
⚡ Get support whenever you need assistance.

👇 Select an option below:
"""


# =================================
# VIP MESSAGE
# =================================

VIP_MESSAGE = """
⚡ VIP
━━━━━━━━━━━━━━━━━━━━━━━

🔒 Choose your VIP plan and step into exclusive content ✔️

💎 1 Month — ₹199
💎 3 Months — ₹499 (16% cheaper)
💎 12 Months — ₹999 (58% cheaper)

💎 Access our premium video collection
⚡ Instant activation after payment approval
🔒 Upgrade now and enjoy a true VIP experience.
"""


# =================================
# MAIN MENU
# =================================

def main_menu():

    keyboard = InlineKeyboardMarkup(row_width=2)

    keyboard.add(
        InlineKeyboardButton(
            "🛒 Buy Now (UPI)",
            callback_data="buy"
        ),
        InlineKeyboardButton(
            "📺 DEMO",
            callback_data="demo"
        ),
        InlineKeyboardButton(
            "🔎 My Plan",
            callback_data="plan"
        ),
        InlineKeyboardButton(
            "💬 Contact Support",
            callback_data="support"
        )
    )

    return keyboard


# =================================
# VIP PLANS
# =================================

def vip_menu():

    keyboard = InlineKeyboardMarkup(row_width=1)

    keyboard.add(
        InlineKeyboardButton(
            "🎁 Monthly (30 days) ₹199",
            callback_data="monthly"
        ),
        InlineKeyboardButton(
            "🎁 3 Monthly (90 days) ₹499",
            callback_data="three_months"
        ),
        InlineKeyboardButton(
            "🎁 1 Yearly (365 days) ₹999",
            callback_data="yearly"
        ),
        InlineKeyboardButton(
            "⬅️ Back",
            callback_data="back"
        )
    )

    return keyboard


# =================================
# ADMIN PAYMENT BUTTONS
# =================================

def admin_payment_menu(payment_id):

    keyboard = InlineKeyboardMarkup(row_width=2)

    keyboard.add(
        InlineKeyboardButton(
            "✅ APPROVE",
            callback_data=f"approve:{payment_id}"
        ),
        InlineKeyboardButton(
            "❌ REJECT",
            callback_data=f"reject:{payment_id}"
        )
    )

    return keyboard


# =================================
# START COMMAND
# =================================

@bot.message_handler(commands=["start"])
def start(message):

    bot.send_message(
        message.chat.id,
        WELCOME_MESSAGE,
        reply_markup=main_menu()
    )


# =================================
# CANCEL PAYMENT
# =================================

@bot.message_handler(commands=["cancel"])
def cancel(message):

    with db_lock:
        conn.execute(
            "DELETE FROM drafts WHERE user_id = ?",
            (message.from_user.id,)
        )
        conn.commit()

    bot.send_message(
        message.chat.id,
        "❌ Payment process cancelled."
    )


# =================================
# PLAN SELECTION
# =================================

def select_plan(user_id, chat_id, plan, price, days):

    with db_lock:
        conn.execute("""
            INSERT OR REPLACE INTO drafts
            (user_id, plan, price, days)
            VALUES (?, ?, ?, ?)
        """, (user_id, plan, price, days))

        conn.commit()

    caption = (
        "💳 VIP STORE PAYMENT\n\n"
        f"💎 Plan: {plan}\n"
        f"💰 Amount: ₹{price}\n"
        f"📅 Duration: {days} days\n\n"
        f"UPI ID: {UPI_ID}\n\n"
        "1. Scan the QR code or pay using the UPI ID.\n"
        "2. Pay the exact amount.\n"
        "3. Send your payment screenshot here.\n\n"
        "⚠️ Your subscription activates only after admin verification.\n\n"
        "Send /cancel to cancel."
    )

    if os.path.exists(QR_IMAGE_PATH):

        with open(QR_IMAGE_PATH, "rb") as qr:
            bot.send_photo(
                chat_id,
                qr,
                caption=caption
            )

    else:

        bot.send_message(
            chat_id,
            caption + "\n\n⚠️ QR image not uploaded yet."
        )


# =================================
# RECEIVE PAYMENT SCREENSHOT
# =================================

@bot.message_handler(content_types=["photo"])
def receive_screenshot(message):

    user_id = message.from_user.id
    chat_id = message.chat.id

    with db_lock:

        draft = conn.execute(
            "SELECT * FROM drafts WHERE user_id = ?",
            (user_id,)
        ).fetchone()

        if not draft:
            bot.send_message(
                chat_id,
                "❌ Please select a subscription plan first."
            )
            return

        screenshot_id = message.photo[-1].file_id

        cursor = conn.execute("""
            INSERT INTO payments
            (user_id, plan, price, days,
             screenshot_file_id, status, created_at)
            VALUES (?, ?, ?, ?, ?, 'pending', ?)
        """, (
            user_id,
            draft["plan"],
            draft["price"],
            draft["days"],
            screenshot_id,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ))

        payment_id = cursor.lastrowid

        conn.execute(
            "DELETE FROM drafts WHERE user_id = ?",
            (user_id,)
        )

        conn.commit()

    username = (
        "@" + message.from_user.username
        if message.from_user.username
        else "Not available"
    )

    admin_caption = (
        "🔔 NEW PAYMENT REQUEST\n\n"
        f"🆔 Payment ID: #{payment_id}\n"
        f"👤 User: {message.from_user.first_name}\n"
        f"🔗 Username: {username}\n"
        f"🆔 User ID: {user_id}\n\n"
        f"💎 Plan: {draft['plan']}\n"
        f"💰 Amount: ₹{draft['price']}\n"
        f"📅 Duration: {draft['days']} days\n\n"
        "⚠️ Verify the actual UPI transaction before approving."
    )

    try:

        bot.send_photo(
            ADMIN_ID,
            screenshot_id,
            caption=admin_caption,
            reply_markup=admin_payment_menu(payment_id)
        )

        bot.send_message(
            chat_id,
            "✅ PAYMENT SCREENSHOT SUBMITTED!\n\n"
            f"🆔 Request ID: #{payment_id}\n"
            "⏳ Waiting for admin verification.\n\n"
            "Your subscription will activate after approval."
        )

    except Exception as e:

        print("Admin notification error:", e)

        bot.send_message(
            chat_id,
            "⚠️ Your request was saved, but admin notification failed. "
            "Please contact support."
        )


# =================================
# BUTTON CALLBACKS
# =================================

@bot.callback_query_handler(func=lambda call: True)
def callbacks(call):

    chat_id = call.message.chat.id
    message_id = call.message.message_id

    # BUY NOW

    if call.data == "buy":

        bot.answer_callback_query(call.id)

        bot.edit_message_text(
            VIP_MESSAGE,
            chat_id,
            message_id,
            reply_markup=vip_menu()
        )

    # BACK

    elif call.data == "back":

        bot.answer_callback_query(call.id)

        bot.edit_message_text(
            WELCOME_MESSAGE,
            chat_id,
            message_id,
            reply_markup=main_menu()
        )

    # PLAN SELECTION

    elif call.data in ["monthly", "three_months", "yearly"]:

        bot.answer_callback_query(call.id)

        plans = {
            "monthly": ("Monthly", 199, 30),
            "three_months": ("3 Monthly", 499, 90),
            "yearly": ("1 Yearly", 999, 365)
        }

        name, price, days = plans[call.data]

        select_plan(
            call.from_user.id,
            chat_id,
            name,
            price,
            days
        )

    # DEMO

    elif call.data == "demo":

        bot.answer_callback_query(
            call.id,
            url="https://t.me/+YbsAOLv2JJEwZGE1"
        )

    # CONTACT SUPPORT

    elif call.data == "support":

        bot.answer_callback_query(
            call.id,
            url="https://t.me/VIPSUPPORRTBOT"
        )

    # MY PLAN

    elif call.data == "plan":

        bot.answer_callback_query(call.id)

        with db_lock:

            result = conn.execute(
                "SELECT plan, expiry FROM subscriptions WHERE user_id = ?",
                (call.from_user.id,)
            ).fetchone()

        if result:

            expiry = datetime.strptime(
                result["expiry"],
                "%Y-%m-%d %H:%M:%S"
            )

            remaining = expiry - datetime.now()

            if remaining.total_seconds() > 0:

                days_left = math.ceil(
                    remaining.total_seconds() / 86400
                )

                bot.send_message(
                    chat_id,
                    "✅ ACTIVE SUBSCRIPTION\n\n"
                    f"💎 Plan: {result['plan']}\n"
                    f"📅 Expiry: {result['expiry']}\n"
                    f"⏳ Remaining: {days_left} days"
                )

            else:

                bot.send_message(
                    chat_id,
                    "❌ YOUR SUBSCRIPTION HAS EXPIRED."
                )

        else:

            bot.send_message(
                chat_id,
                "❌ NO ACTIVE SUBSCRIPTION FOUND.\n\n"
                "🛒 Buy a plan to get VIP access."
            )

    # ADMIN APPROVE / REJECT

    elif call.data.startswith(("approve:", "reject:")):

        if call.from_user.id != ADMIN_ID:

            bot.answer_callback_query(
                call.id,
                "⛔ Admin only!",
                show_alert=True
            )
            return

        action, payment_id_text = call.data.split(":", 1)

        try:
            payment_id = int(payment_id_text)
        except ValueError:
            bot.answer_callback_query(call.id, "Invalid payment ID!")
            return

        with db_lock:

            payment = conn.execute(
                "SELECT * FROM payments WHERE id = ?",
                (payment_id,)
            ).fetchone()

            if not payment or payment["status"] != "pending":

                bot.answer_callback_query(
                    call.id,
                    "Already processed or not found!",
                    show_alert=True
                )
                return

            if action == "approve":

                now = datetime.now()

                existing = conn.execute(
                    "SELECT expiry FROM subscriptions WHERE user_id = ?",
                    (payment["user_id"],)
                ).fetchone()

                base = now

                if existing:

                    old_expiry = datetime.strptime(
                        existing["expiry"],
                        "%Y-%m-%d %H:%M:%S"
                    )

                    if old_expiry > now:
                        base = old_expiry

                new_expiry = base + timedelta(
                    days=payment["days"]
                )

                expiry_text = new_expiry.strftime(
                    "%Y-%m-%d %H:%M:%S"
                )

                conn.execute("""
                    INSERT OR REPLACE INTO subscriptions
                    (user_id, plan, expiry)
                    VALUES (?, ?, ?)
                """, (
                    payment["user_id"],
                    payment["plan"],
                    expiry_text
                ))

                conn.execute(
                    "UPDATE payments SET status = 'approved' WHERE id = ? AND status = 'pending'",
                    (payment_id,)
                )

                conn.commit()

            else:

                conn.execute(
                    "UPDATE payments SET status = 'rejected' WHERE id = ? AND status = 'pending'",
                    (payment_id,)
                )

                conn.commit()

        bot.answer_callback_query(call.id, "Payment processed!")

        try:

            if action == "approve":

                bot.send_message(
                    payment["user_id"],
                    "🎉 PAYMENT APPROVED!\n\n"
                    "✅ Your VIP subscription is now active.\n\n"
                    f"💎 Plan: {payment['plan']}\n"
                    f"💰 Paid: ₹{payment['price']}\n"
                    f"📅 Expiry: {expiry_text}\n\n"
                    "Thank you for purchasing VIP!"
                )

                new_caption = (
                    f"✅ PAYMENT APPROVED\n\n"
                    f"Payment ID: #{payment_id}\n"
                    f"User ID: {payment['user_id']}\n"
                    f"Plan: {payment['plan']}\n"
                    f"Amount: ₹{payment['price']}\n"
                    f"Expiry: {expiry_text}"
                )

            else:

                bot.send_message(
                    payment["user_id"],
                    "❌ PAYMENT REJECTED.\n\n"
                    "Please contact support if you believe this is a mistake."
                )

                new_caption = (
                    f"❌ PAYMENT REJECTED\n\n"
                    f"Payment ID: #{payment_id}\n"
                    f"User ID: {payment['user_id']}"
                )

            bot.edit_message_caption(
                new_caption,
                chat_id=chat_id,
                message_id=message_id,
                reply_markup=None
            )

        except Exception as e:

            print("Notification error:", e)

    else:

        bot.answer_callback_query(
            call.id,
            "Invalid option!"
        )


# =================================
# RUN BOT
# =================================

print("🔥 VIP STORE BOT STARTED SUCCESSFULLY!")

bot.infinity_polling(skip_pending=True)
