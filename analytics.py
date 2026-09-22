"""
Раздел аналитики

Здесь находятся просмотр статистики и обработка
выбранного периода
"""

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import ContextTypes

from config import MOSCOW_TZ
from google_sheets import (
    get_all_operations,
    get_previous_balance,
    get_current_balance,
    get_month_data,
    get_month_sheet_name,
)
from keyboards import analytics_keyboard
from utils import (
    is_allowed,
    format_amount,
    format_money,
    format_percent,
    format_difference,
    format_category_change,
)

from impulsivity import (
    get_impulsivity_summary,
    get_impulsive_expenses,
)

def compare_month_values(current, previous):
    """Считает абсолютное и процентное изменение."""

    difference = current - previous

    if previous == 0:
        return difference, None

    percent = difference / previous * Decimal("100")

    return difference, percent

def compare_months(current_date):
    """Сравнивает текущий месяц с предыдущим."""

    current_month_data = get_month_data(current_date)

    previous_month_date = current_date.replace(day=1) - timedelta(days=1)
    previous_month_data = get_month_data(previous_month_date)

    if current_month_data is None or previous_month_data is None:
        return None

    result = {
        "current_month": current_date,
        "previous_month": previous_month_date,
        "income": {},
        "expenses": {},
    }

    for section in ("income", "expenses"):
        current_values = current_month_data[section]
        previous_values = previous_month_data[section]

        categories = set(current_values) | set(previous_values)

        for category in categories:
            current_value = current_values.get(
                category,
                Decimal("0"),
            )
            previous_value = previous_values.get(
                category,
                Decimal("0"),
            )

            difference, percent = compare_month_values(
                current_value,
                previous_value,
            )

            result[section][category] = {
                "current": current_value,
                "previous": previous_value,
                "difference": difference,
                "percent": percent,
            }

    return result

def get_month_totals(comparison):
    """Считает общие доходы и расходы за оба месяца."""

    totals = {}

    for section in ("income", "expenses"):
        previous_total = sum(
            values["previous"]
            for values in comparison[section].values()
        )

        current_total = sum(
            values["current"]
            for values in comparison[section].values()
        )

        difference, percent = compare_month_values(
            current_total,
            previous_total,
        )

        totals[section] = {
            "previous": previous_total,
            "current": current_total,
            "difference": difference,
            "percent": percent,
        }

    return totals

def format_change(value, percent):
    """Форматирует изменение суммы и процента."""

    if value > 0:
        sign = "+"
    else:
        sign = ""

    amount = format_amount(value)

    if percent is None:
        return f"{sign}{amount} (новое)"

    return f"{sign}{amount} ({sign}{percent:.1f}%)"

def format_month_comparison(comparison):
    """Формирует сравнение текущего и предыдущего месяца."""

    current_month = comparison["current_month"]
    previous_month = comparison["previous_month"]

    current_name = get_month_sheet_name(current_month)
    previous_name = get_month_sheet_name(previous_month)

    totals = get_month_totals(comparison)

    income = totals["income"]
    expenses = totals["expenses"]

    lines = [
        "📈 Сравнение с прошлым месяцем",
        "",
        f"{previous_name} → {current_name}",
        "",
        "💰 ДОХОДЫ",
        "",
        previous_name,
        format_amount(income["previous"]),
        "",
        current_name,
        format_amount(income["current"]),
        "",
        "Изменение",
        format_difference(
            income["difference"],
            income["percent"],
        ),
        "",
        "По категориям:",
    ]

    for category, values in sorted(
        comparison["income"].items(),
        key=lambda item: abs(item[1]["difference"]),
        reverse=True,
    ):
        if (
            values["current"] == 0
            and values["previous"] == 0
        ):
            continue

        lines.append(
            format_category_change(
                category,
                values["difference"],
                values["percent"],
            )
        )

    lines.extend(
        [
            "",
            "────────────────────",
            "",
            "💸 РАСХОДЫ",
            "",
            previous_name,
            format_amount(expenses["previous"]),
            "",
            current_name,
            format_amount(expenses["current"]),
            "",
            "Изменение",
            format_difference(
                expenses["difference"],
                expenses["percent"],
            ),
            "",
            "По категориям:",
        ]
    )

    for category, values in sorted(
        comparison["expenses"].items(),
        key=lambda item: abs(item[1]["difference"]),
        reverse=True,
    ):
        if (
            values["current"] == 0
            and values["previous"] == 0
        ):
            continue

        lines.append(
            format_category_change(
                category,
                values["difference"],
                values["percent"],
            )
        )

    lines.extend(
        [
            "",
            "────────────────────",
            "",
            "🏦 КАПИТАЛ",
            "",
            "Раздел находится в разработке.",
            "В будущем здесь будет сравнение накоплений",
            "за прошлый и текущий месяц.",
        ]
    )

    return "\n".join(lines)

async def open_analytics(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Открывает раздел аналитики."""

    if not is_allowed(update):
        return

    await update.message.reply_text(
        "Аналитика\n\n"
        "Что хочешь посмотреть?",
        reply_markup=analytics_keyboard(),
    )

def format_impulsivity_analysis(today):
    """Формирует анализ импульсивных покупок за текущий месяц."""

    start_date = today.replace(day=1)
    end_date = today

    summary = get_impulsivity_summary(
        start_date,
        end_date,
    )

    total_expenses = get_impulsive_expenses(
        start_date,
        end_date,
    )

    count = summary["count"]
    amount = summary["amount"]
    categories = summary["categories"]
    reasons = summary["reasons"]

    if total_expenses > 0:
        percentage = (
            amount / total_expenses * 100
        )
    else:
        percentage = Decimal("0")

    months = [
        "Январь",
        "Февраль",
        "Март",
        "Апрель",
        "Май",
        "Июнь",
        "Июль",
        "Август",
        "Сентябрь",
        "Октябрь",
        "Ноябрь",
        "Декабрь",
    ]

    month_name = months[today.month - 1]

    lines = [
        "🧠 Анализ импульсивности",
        "",
        f"{month_name} {today.strftime('%y')}",
        "",
        f"Всего импульсивных покупок — {count}",
        (
            f"На сумму — {format_money(amount)} ₽ "
            f"({percentage:.1f}% от всех расходов)"
        ),
    ]

    if categories:
        lines.extend([
            "",
            "Категории импульсивных покупок:",
        ])

        category_emojis = {
            "Продукты": "🍫",
            "Кафе, рестики, доставка": "🍔",
            "Одежда/аксессуары": "👗",
            "Развлечение/отдых": "🎮",
            "Красота/здоровье": "💄",
            "Массаж": "💆",
            "Спорт": "🏃",
            "Подарки": "🎁",
            "Подписки": "📱",
            "Хобби": "🎨",
        }

        sorted_categories = sorted(
            categories.items(),
            key=lambda item: item[1]["amount"],
            reverse=True,
        )

        for category, data in sorted_categories:
            emoji = category_emojis.get(
                category,
                "•",
            )

            lines.append(
                f"{emoji} {category} — "
                f"{data['count']} покупок на "
                f"{format_money(data['amount'])} ₽"
            )

    if reasons:
        lines.extend([
            "",
            "Основные причины:",
        ])

        reason_emojis = {
            "Захотелось вкусненького": "🍫",
            "Хотелось себя порадовать": "😊",
            "Стресс/плохое настроение": "😣",
            "Усталость": "😴",
            "Скука": "🥱",
            "За компанию": "👯",
            "Реклама/акция": "📢",
            "Спонтанно понравилось": "✨",
            "Не смогла отказаться": "🙅",
            "Другое": "•",
        }

        for reason, reason_count in reasons.most_common():
            emoji = reason_emojis.get(
                reason,
                "•",
            )

            lines.append(
                f"{emoji} {reason} — {reason_count}"
            )

    return "\n".join(lines)

async def impulsivity_analysis(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Показывает анализ импульсивных покупок."""

    if not is_allowed(update):
        return

    today = datetime.now(MOSCOW_TZ).date()

    text = format_impulsivity_analysis(today)

    await update.message.reply_text(text)

async def statistics(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Показывает кнопки выбора периода статистики"""

    if not is_allowed(update):
        return

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "Сегодня",
                    callback_data="stats:today",
                ),
                InlineKeyboardButton(
                    "Неделя",
                    callback_data="stats:week",
                ),
            ],
            [
                InlineKeyboardButton(
                    "Этот месяц",
                    callback_data="stats:month",
                ),
                InlineKeyboardButton(
                    "Прошлый месяц",
                    callback_data="stats:last_month",
                ),
            ],
        ]
    )

    await update.message.reply_text(
        "За какой период показать статистику?",
        reply_markup=keyboard,
    )

async def statistics_selected(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Формирует статистику за выбранный период"""

    query = update.callback_query
    await query.answer()

    period = query.data.split(":", 1)[1]

    today = datetime.now(MOSCOW_TZ).date()      # Получение сегодняшней даты по МСК

    if period == "today":
        start = today
        end = today
        title = "Сегодня"

    elif period == "week":
        start = today - timedelta(days=6)       # Последние 7 дней (сегодня + 6 предыдущих дней)
        end = today
        title = "Последние 7 дней"

    elif period == "month":
        start = today.replace(day=1)            # Текущий месяц, переносит на дату начала месяца
        end = today
        title = "Этот месяц"

    else:
        first_day_current = today.replace(day=1)    # Сначала получаем начало текущего месяца
        end = first_day_current - timedelta(days=1) # Затем отнимаем один день, переносимся на конец прошлого месяца
        start = end.replace(day=1)                  # Переносимся на начало прошлого месяца
        title = "Прошлый месяц"

    # Получение всех операций из таблицы
    operations = get_all_operations()

    # Получение текущего баланса
    current_balance = get_current_balance(today)

    # Создание начальных значений для подсчетов
    total_income = Decimal("0")     # Доходы
    total_expenses = Decimal("0")   # Расходы
    total_rounding = Decimal("0")   # Округление

    # Если обратиться к отсутствующей категории будет автоматически создан Decimal()
    categories = defaultdict(Decimal)

    # Проходим по всем операциям
    for row in operations:
        # Если строка слишком короткая, пропускаем ее
        if len(row) < 6:
            continue

        operation_type = row[2]
        category = row[3]
        amount = row[4]

        # Если столбца со связанной операцией нет, используем пустую строку
        linked_operation_id = row[6] if len(row) >= 7 else ""

        try:
            # Преобразуем дату из строки Google Sheets в объект date
            operation_date = datetime.strptime(
                row[1],
                "%d.%m.%Y",
            ).date()

            # Преобразуем сумму из строки в Decimal()
            amount = Decimal(
                amount.replace(",", ".").replace(" ", "")
            )

        # Некорректную строку просто пропускаем
        except (ValueError, InvalidOperation):
            continue

        # Если операция находится за пределами выбранного периода, пропускаем
        if not start <= operation_date <= end:
            continue

        if operation_type == "Доход":
            total_income += amount

        else:
            if linked_operation_id:     # Если есть, то это округление
                total_expenses += amount
                total_rounding += amount
                categories[category] += amount  # Округление тоже относится к категории "Капитал"
            else:                       # Если нет, то обычный расход
                total_expenses += amount
                categories[category] += amount  # Накапливает расходы по категориям

    previous_balance = Decimal("0")
    period_end_balance = Decimal("0")

    if period == "month":
        # B1 текущего месяца — остаток, с которого начался месяц
        previous_balance = get_previous_balance(today)

    elif period == "last_month":
        # Для прошлого месяца нужен его B2 — остаток на конец месяца
        period_end_balance = get_current_balance(start)

    # Сборка сообщения статистики, как список отдельных строк
    lines = [
        f"Статистика — {title}",
        "",
    ]

    if period == "month":
        lines.append(
            f"Остаток прошлого месяца: +{previous_balance} ₽"
        )

    lines.extend([
        f"Доходы: +{total_income} ₽",
        f"Расходы: -{total_expenses} ₽",
        f"Округление в капитал: -{total_rounding} ₽",
    ])

    # Если есть расходы по категориям, выводим отдельный раздел
    if categories:
        lines.extend(["", "Расходы по категориям:"])

        # Сортировка по сумме от большей к меньшей
        for category, amount in sorted(
            categories.items(),
            key=lambda item: item[1],       # Сокращенная функция: из каждой пары взять второй элемент
            reverse=True,                   # Сортировка от большего к меньшему
        ):
            lines.append(
                f"• {category}: {amount} ₽"
            )

    lines.append("")

    if period in ("today", "week", "month"):
        lines.append(
            f"Доступно на счёте сейчас: {current_balance} ₽"
        )
    else:
        lines.append(
            f"Остаток на конец месяца: {period_end_balance} ₽"
        )

    await query.message.delete()

    await query.message.reply_text(
        "\n".join(lines)
    )