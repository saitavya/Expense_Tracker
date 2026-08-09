"""
bot.py
------
Telegram bot front-end for the expense tracker.

Flow for a plain text message:
    text -> parser.parse_message() -> db.add() -> export.export_data_js()
    -> reply with a confirmation + month total vs budget.

Commands:
    /start   - welcome + quick instructions
    /help    - how to log expenses, examples
    /total   - this month's spend vs budget with a progress bar
    /undo    - delete the last entry you logged
    /budget  - show every category's cap and how much is used

Reads telegram_token + budgets from config.json (next to this file).
Requires: pip install python-telegram-bot
"""

import json
import os
import logging

from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

import parser as msg_parser
import db
import export

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def fmt_money(amount, currency="₹"):
    """Indian-style grouping: ₹12,34,567 (last 3 digits, then groups of 2)."""
    amount = round(amount)
    negative = amount < 0
    amount = abs(amount)
    s = str(amount)
    if len(s) <= 3:
        grouped = s
    else:
        last3 = s[-3:]
        rest = s[:-3]
        parts = []
        while len(rest) > 2:
            parts.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.insert(0, rest)
        grouped = ",".join(parts) + "," + last3
    return f"{'-' if negative else ''}{currency}{grouped}"


def progress_bar(spent, budget, width=14):
    if budget <= 0:
        return "[" + "?" * width + "]"
    ratio = min(spent / budget, 1.5)
    filled = min(int(round(ratio * width)), width)
    bar = "█" * filled + "░" * (width - filled)
    pct = int(round((spent / budget) * 100)) if budget else 0
    return f"[{bar}] {pct}%"


def current_month():
    from datetime import datetime

    return datetime.now().strftime("%Y-%m")


# ---------------------------------------------------------------------------
# Command handlers
# ---------------------------------------------------------------------------

async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "💸 *Expense Tracker* is live.\n\n"
        "Just text me what you spent, plain English:\n"
        "  `spent 500 on ola`\n"
        "  `swiggy 420 dinner`\n"
        "  `1.5k myntra shirt`\n"
        "  `got salary 75000`\n\n"
        "Commands: /total /budget /undo /help",
        parse_mode="Markdown",
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "*How to log things*\n"
        "Just send a normal sentence with an amount in it. I understand:\n"
        "  • `500`, `1,250`, `1.5k` (=1500), `2l` (=200000)\n"
        "  • `rs 500`, `₹500`, `500rs`\n\n"
        "*Examples*\n"
        "  `spent 500 on ola` → travel\n"
        "  `swiggy 420 dinner` → food\n"
        "  `blinkit 800 groceries` → groceries\n"
        "  `1.5k myntra shirt` → clothes\n"
        "  `netflix 199` → luxuries\n"
        "  `sip 5000` → investments\n"
        "  `got salary 75000` → income (won't count against your budget)\n\n"
        "*Commands*\n"
        "  /total — month spend vs budget\n"
        "  /budget — every category's cap\n"
        "  /undo — delete your last entry\n\n"
        "Open `dashboard.html` any time for the full picture — it needs no "
        "internet, just double-click it.",
        parse_mode="Markdown",
    )


async def total_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cfg = load_config()
    month = current_month()
    totals = db.month_total(month)
    spent = totals["expense"]
    budget = cfg.get("monthlyBudget", 0)
    currency = cfg.get("currency", "₹")

    bar = progress_bar(spent, budget)
    remaining = budget - spent
    status = "under" if remaining >= 0 else "over"

    await update.message.reply_text(
        f"*{month} summary*\n"
        f"Spent: {fmt_money(spent, currency)} / {fmt_money(budget, currency)}\n"
        f"{bar}\n"
        f"{'Remaining' if status == 'under' else 'Over by'}: "
        f"{fmt_money(abs(remaining), currency)}\n"
        f"Income logged: {fmt_money(totals['income'], currency)}",
        parse_mode="Markdown",
    )


async def budget_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cfg = load_config()
    currency = cfg.get("currency", "₹")
    month = current_month()
    rows = db.all_rows()

    spent_by_cat = {}
    for r in rows:
        if r["type"] != "expense" or not r["date"].startswith(month):
            continue
        spent_by_cat[r["category"]] = spent_by_cat.get(r["category"], 0) + r["amount"]

    lines = [f"*Budgets for {month}*"]
    for cat, cap in cfg.get("budgets", {}).items():
        spent = spent_by_cat.get(cat, 0)
        bar = progress_bar(spent, cap, width=10)
        flag = " ⚠️" if cap and spent > cap else ""
        lines.append(f"{cat:<12} {bar} {fmt_money(spent, currency)}/{fmt_money(cap, currency)}{flag}")

    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def undo_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    deleted = db.undo_last(chat_id)
    export.export_data_js()

    if deleted is None:
        await update.message.reply_text("Nothing to undo.")
        return

    cfg = load_config()
    currency = cfg.get("currency", "₹")
    await update.message.reply_text(
        f"↩️ Removed: {deleted['category']} — "
        f"{fmt_money(deleted['amount'], currency)} ({deleted['note']})"
    )


# ---------------------------------------------------------------------------
# Plain-text handler: the main "log an expense" flow
# ---------------------------------------------------------------------------

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    chat_id = update.effective_chat.id
    cfg = load_config()
    currency = cfg.get("currency", "₹")

    parsed = msg_parser.parse_message(text)

    if parsed["amount"] is None:
        await update.message.reply_text(
            "Couldn't find an amount in that. Try something like "
            "`swiggy 420 dinner` or `1.5k myntra shirt`.",
            parse_mode="Markdown",
        )
        return

    db.add(
        chat_id=chat_id,
        amount=parsed["amount"],
        category=parsed["category"],
        note=parsed["note"],
        type=parsed["type"],
    )
    export.export_data_js()

    month = current_month()
    totals = db.month_total(month)
    budget = cfg.get("monthlyBudget", 0)
    spent = totals["expense"]
    bar = progress_bar(spent, budget)

    if parsed["type"] == "income":
        emoji = "💰"
        line1 = f"{emoji} Logged income: {fmt_money(parsed['amount'], currency)} ({parsed['note']})"
    else:
        emoji = "🧾"
        line1 = (
            f"{emoji} Logged: {fmt_money(parsed['amount'], currency)} "
            f"→ *{parsed['category']}* ({parsed['note']})"
        )

    await update.message.reply_text(
        f"{line1}\n"
        f"Month total: {fmt_money(spent, currency)} / {fmt_money(budget, currency)}  {bar}",
        parse_mode="Markdown",
    )


async def unknown_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Unknown command. Try /help.")


def main():
    cfg = load_config()
    token = cfg.get("telegram_token", "")
    if not token or token == "PASTE_YOUR_BOTFATHER_TOKEN_HERE":
        raise SystemExit(
            "Set telegram_token in config.json (get one from @BotFather) before running bot.py"
        )

    db.init_db()
    export.export_data_js()

    app = ApplicationBuilder().token(token).build()

    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("total", total_cmd))
    app.add_handler(CommandHandler("budget", budget_cmd))
    app.add_handler(CommandHandler("undo", undo_cmd))
    app.add_handler(MessageHandler(filters.COMMAND, unknown_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    logger.info("Bot starting... (Ctrl+C to stop)")
    app.run_polling()


if __name__ == "__main__":
    main()
