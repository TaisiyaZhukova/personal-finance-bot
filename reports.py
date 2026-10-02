"""
Автоматические финансовые отчёты

Здесь находятся функции, которые собирают данные
за неделю и формируют еженедельный отчёт
"""

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from telegram.ext import ContextTypes

from config import ALLOWED_USER_ID, MOSCOW_TZ
from google_sheets import get_all_operations
from utils import format_money
from impulsivity import get_impulsivity_summary

def get_weekly_data(
    start_date,
    end_date,
):
    """Считает доходы, расходы и категории за период."""

    operations = get_all_operations()

    total_income = Decimal("0")
    total_expenses = Decimal("0")
    categories = defaultdict(Decimal)

    for row in operations:
        if len(row) < 6:
            continue

        operation_type = row[2]
        category = row[3]
        amount = row[4]

        try:
            operation_date = datetime.strptime(
                row[1],
                "%d.%m.%Y",
            ).date()

            amount = Decimal(
                str(amount).replace(",", ".").replace(" ", "")
            )

        except (ValueError, InvalidOperation):
            continue

        if not start_date <= operation_date <= end_date:
            continue

        if operation_type == "Доход":
            total_income += amount

        elif operation_type == "Расход":
            total_expenses += amount
            categories[category] += amount

    return total_income, total_expenses, categories

def format_weekly_change(
    current,
    previous,
):
    """Показывает изменение показателя относительно прошлой недели."""

    difference = current - previous

    if difference > 0:
        return f"↑ {format_money(difference)} ₽"

    if difference < 0:
        return f"↓ {format_money(abs(difference))} ₽"

    return "→ без изменений"

def format_week_range(
    start_date,
    end_date,
):
    """Форматирует диапазон дат недели."""

    months = [
        "января",
        "февраля",
        "марта",
        "апреля",
        "мая",
        "июня",
        "июля",
        "августа",
        "сентября",
        "октября",
        "ноября",
        "декабря",
    ]

    if (
        start_date.month == end_date.month
        and start_date.year == end_date.year
    ):
        return (
            f"{start_date.day}–"
            f"{end_date.day} "
            f"{months[start_date.month - 1]}"
        )

    if start_date.year == end_date.year:
        return (
            f"{start_date.day} "
            f"{months[start_date.month - 1]}–"
            f"{end_date.day} "
            f"{months[end_date.month - 1]}"
        )

    return (
        f"{start_date.day} "
        f"{months[start_date.month - 1]} "
        f"{start_date.year}–"
        f"{end_date.day} "
        f"{months[end_date.month - 1]} "
        f"{end_date.year}"
    )

def build_weekly_report():
    """Формирует еженедельный финансовый отчет."""

    today = datetime.now(MOSCOW_TZ).date()

    # Текущая неделя: понедельник–воскресенье
    current_week_start = (
        today - timedelta(days=today.weekday())
    )
    current_week_end = current_week_start + timedelta(days=6)

    # Предыдущая неделя
    previous_week_start = current_week_start - timedelta(days=7)
    previous_week_end = current_week_start - timedelta(days=1)

    (
        current_income,
        current_expenses,
        current_categories,
    ) = get_weekly_data(
        current_week_start,
        current_week_end,
    )

    (
        previous_income,
        previous_expenses,
        _,
    ) = get_weekly_data(
        previous_week_start,
        previous_week_end,
    )

    current_impulsivity = get_impulsivity_summary(
        current_week_start,
        current_week_end,
    )

    previous_impulsivity = get_impulsivity_summary(
        previous_week_start,
        previous_week_end,
    )

    # Итог недели
    weekly_result = current_income - current_expenses

    income_change = format_weekly_change(
        current_income,
        previous_income,
    )

    expense_change = format_weekly_change(
        current_expenses,
        previous_expenses,
    )

    current_impulsive_count = current_impulsivity["count"]
    previous_impulsive_count = previous_impulsivity["count"]

    impulsive_difference = (
            current_impulsive_count
            - previous_impulsive_count
    )

    if previous_impulsive_count > 0:
        impulsive_percent = (
                abs(impulsive_difference)
                / previous_impulsive_count
                * 100
        )
    else:
        impulsive_percent = None

    if impulsive_difference > 0:
        if impulsive_percent is None:
            impulsivity_change = (
                f"↑ {impulsive_difference} покупок (новое)"
            )
        else:
            impulsivity_change = (
                f"↑ {impulsive_difference} покупок "
                f"({impulsive_percent:.1f}%)"
            )

    elif impulsive_difference < 0:
        if impulsive_percent is None:
            impulsivity_change = (
                f"↓ {abs(impulsive_difference)} покупок"
            )
        else:
            impulsivity_change = (
                f"↓ {abs(impulsive_difference)} покупок "
                f"({impulsive_percent:.1f}%)"
            )

    else:
        impulsivity_change = "→ без изменений"

    date_range = format_week_range(
        current_week_start,
        current_week_end,
    )

    lines = [
        "📅 Итоги недели",
        date_range,
        "────────────────",
        "",
        "📌 Итог недели",
        f"{'+' if weekly_result >= 0 else ''}"
        f"{format_money(weekly_result)} ₽",
        "────────────────",
        "",
        "💰 Доходы",
        f"{format_money(current_income)} ₽ "
        f"{income_change}",
        "────────────────",
        "",
        "💸 Расходы",
        f"{format_money(current_expenses)} ₽ "
        f"{expense_change}",
    ]

    if current_categories:
        lines.extend([
            "",
            "Расходы по категориям",
        ])

        # Сначала самые большие расходы
        for category, amount in sorted(
            current_categories.items(),
            key=lambda item: item[1],
            reverse=True,
        ):
            lines.append(
                f"• {category} — {format_money(amount)} ₽"
            )

    else:
        lines.extend([
            "",
            "Расходов за неделю не было.",
        ])

    lines.extend([
        "────────────────",
        "",
        "🏦 Капитал",
        "Функция в разработке",
        "────────────────",
        "",
        "🧠 Анализ импульсивности",
        "",
        f"{current_impulsive_count} импульсивных покупок",
        f"{format_money(current_impulsivity['amount'])} ₽",
        "",
        "По сравнению с прошлой неделей:",
        impulsivity_change,
    ])

    return "\n".join(lines)

async def send_weekly_report(
    context: ContextTypes.DEFAULT_TYPE,
):
    """Отправляет еженедельный отчет."""

    report = build_weekly_report()

    await context.bot.send_message(
        chat_id=ALLOWED_USER_ID,
        text=report,
    )

def get_week_key():
    """Возвращает дату понедельника текущей недели."""
    today = datetime.now(MOSCOW_TZ).date()
    monday = today - timedelta(days=today.weekday())

    return monday.isoformat()


async def send_weekly_report_once(context):
    """Отправляет отчет, если за эту неделю его еще не было."""
    week_key = get_week_key()

    sent_week = context.application.bot_data.get(
        "weekly_report_sent"
    )

    if sent_week == week_key:
        return

    await send_weekly_report(context)

    context.application.bot_data[
        "weekly_report_sent"
    ] = week_key