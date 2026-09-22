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
)
from keyboards import analytics_keyboard
from utils import is_allowed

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