import os
from datetime import timedelta, datetime
from zoneinfo import ZoneInfo
from decimal import Decimal, InvalidOperation, ROUND_UP
from collections import defaultdict

from dotenv import load_dotenv
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ConversationHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

from google_sheets import (
    get_categories,
    add_operation,
    get_recent_operations,
    delete_operation,
    get_all_operations,
    get_previous_balance,
    get_current_balance,
)

MOSCOW_TZ = ZoneInfo("Europe/Moscow")

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
ALLOWED_USER_ID = int(os.getenv("ALLOWED_USER_ID"))
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET")

CATEGORY, DATE_SELECT, AMOUNT, COMMENT, ROUNDING, CONFIRM = range(6)


def is_allowed(update: Update) -> bool:
    """Проверяет, что ботом пользуется разрешённый пользователь."""

    user = update.effective_user

    return user is not None and user.id == ALLOWED_USER_ID


def main_keyboard():
    """Главное меню."""

    keyboard = [
        ["➖ Расход", "💰 Доход"],
        ["📊 Статистика", "📋 Последние операции"],
    ]

    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
    )


def cancel_keyboard():
    """Клавиатура с кнопкой отмены."""

    return ReplyKeyboardMarkup(
        [["❌ Отменить"]],
        resize_keyboard=True,
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Запускает бота и показывает главное меню."""

    if not is_allowed(update):
        return

    context.user_data.clear()

    await update.message.reply_text(
        "Это твои финансы\n\n"
        "Что хочешь сделать?",
        reply_markup=main_keyboard(),
    )


async def start_expense(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начинает добавление расхода."""

    if not is_allowed(update):
        return ConversationHandler.END

    context.user_data.clear()
    context.user_data["operation_type"] = "Расход"

    return await show_categories(update, context)


async def start_income(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начинает добавление дохода."""

    if not is_allowed(update):
        return ConversationHandler.END

    context.user_data.clear()
    context.user_data["operation_type"] = "Доход"

    return await show_categories(update, context)


async def show_categories(update, context):
    """Показывает категории."""

    operation_type = context.user_data["operation_type"]
    categories = get_categories(operation_type)

    buttons = []

    for i in range(0, len(categories), 2):
        row = []

        for category in categories[i:i + 2]:
            row.append(
                InlineKeyboardButton(
                    category,
                    callback_data=f"category:{category}",
                )
            )

        buttons.append(row)

    keyboard = InlineKeyboardMarkup(buttons)

    text = (
        "Выбери статью расхода:"
        if operation_type == "Расход"
        else "Выбери статью дохода:"
    )

    if update.callback_query:
        await update.callback_query.edit_message_text(
            text,
            reply_markup=keyboard,
        )
    else:
        await update.message.reply_text(
            text,
            reply_markup=keyboard,
        )

    return CATEGORY


async def category_selected(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Сохраняет выбранную категорию."""

    query = update.callback_query
    await query.answer()

    category = query.data.split(":", 1)[1]

    context.user_data["category"] = category
    context.user_data.pop("rounding_amount", None)

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "Сегодня",
                    callback_data="date:today",
                ),
                InlineKeyboardButton(
                    "Вчера",
                    callback_data="date:yesterday",
                ),
            ],
            [
                InlineKeyboardButton(
                    "Другая дата",
                    callback_data="date:other",
                )
            ],
        ]
    )

    await query.edit_message_text(
        f"Категория: {category}\n\n"
        "Когда была операция?",
        reply_markup=keyboard,
    )

    return DATE_SELECT


async def date_selected(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Обрабатывает выбор даты."""

    query = update.callback_query
    await query.answer()

    value = query.data.split(":", 1)[1]

    if value == "today":
        selected_date = datetime.now(MOSCOW_TZ).date()

        context.user_data["date"] = selected_date

        await query.edit_message_text(
            f"Дата: {selected_date.strftime('%d.%m.%Y')}\n\n"
            "Введи сумму:"
        )

        await query.message.reply_text(
            "Действие можно отменить",
            reply_markup=cancel_keyboard(),
        )

        return AMOUNT

    if value == "yesterday":
        selected_date = (
                datetime.now(MOSCOW_TZ).date() - timedelta(days=1)
        )

        context.user_data["date"] = selected_date

        await query.edit_message_text(
            f"Дата: {selected_date.strftime('%d.%m.%Y')}\n\n"
            "Введи сумму:"
        )

        await query.message.reply_text(
            "Действие можно отменить",
            reply_markup=cancel_keyboard(),
        )

        return AMOUNT

    await query.edit_message_text(
        "Введи дату в формате ДД.ММ.ГГГГ.\n\n"
        "Например: 05.09.2026"
    )

    return DATE_SELECT


async def custom_date(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Принимает дату, введённую вручную."""

    text = update.message.text.strip()

    if text == "❌ Отменить":
        return await cancel_operation(update, context)

    try:
        selected_date = datetime.strptime(
            text,
            "%d.%m.%Y",
        ).date()
    except ValueError:
        await update.message.reply_text(
            "Не получилось распознать дату.\n"
            "Введи её в формате ДД.ММ.ГГГГ.\n\n"
            "Например: 05.09.2026"
        )
        return DATE_SELECT

    context.user_data["date"] = selected_date

    await update.message.reply_text(
        f"Дата: {selected_date.strftime('%d.%m.%Y')}\n\n"
        "Введи сумму:",
        reply_markup=cancel_keyboard(),
    )

    return AMOUNT


async def amount_entered(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Принимает сумму операции."""

    text = update.message.text.strip()

    if text == "❌ Отменить":
        return await cancel_operation(update, context)

    text = text.replace(" ", "").replace(",", ".")

    try:
        amount = Decimal(text)
    except InvalidOperation:
        await update.message.reply_text(
            "Не получилось распознать сумму.\n"
            "Напиши, например: 850 или 850,50."
        )
        return AMOUNT

    if amount <= 0:
        await update.message.reply_text(
            "Сумма должна быть больше нуля."
        )
        return AMOUNT

    context.user_data["amount"] = amount

    await update.message.reply_text(
        "Добавить комментарий?\n\n"
        "Напиши его сообщением или нажми «Пропустить».",
        reply_markup=ReplyKeyboardMarkup(
            [["Пропустить"], ["❌ Отменить"]],
            resize_keyboard=True,
        ),
    )

    return COMMENT


async def comment_entered(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Принимает комментарий."""

    text = update.message.text.strip()

    if text == "❌ Отменить":
        return await cancel_operation(update, context)

    if text == "Пропустить":
        comment = ""
    else:
        comment = text

    context.user_data["comment"] = comment

    # Для расходов сначала спрашиваем про округление.
    if context.user_data["operation_type"] == "Расход":
        keyboard = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "Да",
                        callback_data="rounding:yes",
                    ),
                    InlineKeyboardButton(
                        "Нет",
                        callback_data="rounding:no",
                    ),
                ]
            ]
        )

        await update.message.reply_text(
            "Округлить эту покупку до 100 ₽?",
            reply_markup=keyboard,
        )

        return ROUNDING

    # Для доходов округление не используется.
    return await show_confirmation(update, context)

async def show_confirmation(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Показывает пользователю данные операции перед сохранением."""

    operation_type = context.user_data["operation_type"]
    category = context.user_data["category"]
    selected_date = context.user_data["date"]
    amount = context.user_data["amount"]
    comment = context.user_data["comment"]

    comment_text = comment if comment else "—"

    lines = [
        "Проверь операцию:",
        "",
        f"Тип: {operation_type}",
        f"Категория: {category}",
        f"Дата: {selected_date.strftime('%d.%m.%Y')}",
        f"Сумма: {amount} ₽",
    ]

    rounding_amount = context.user_data.get(
        "rounding_amount",
        0,
    )

    if operation_type == "Расход":
        if rounding_amount > 0:
            total_amount = amount + Decimal(str(rounding_amount))

            lines.append(
                f"Округление в капитал: +{rounding_amount} ₽"
            )
            lines.append(
                f"Всего списано: {total_amount} ₽"
            )
        else:
            lines.append(
                "Округление в капитал: нет"
            )

    lines.append(
        f"Комментарий: {comment_text}"
    )

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "💾 Сохранить",
                    callback_data="confirm:save",
                ),
                InlineKeyboardButton(
                    "✏️ Изменить",
                    callback_data="confirm:edit",
                ),
            ],
            [
                InlineKeyboardButton(
                    "❌ Отменить",
                    callback_data="confirm:cancel",
                )
            ],
        ]
    )

    text = "\n".join(lines)

    if update.callback_query:
        await update.callback_query.edit_message_text(
            text,
            reply_markup=keyboard,
        )
    else:
        await update.message.reply_text(
            text,
            reply_markup=keyboard,
        )

    return CONFIRM

async def rounding_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Обрабатывает выбор округления покупки."""

    query = update.callback_query
    await query.answer()

    value = query.data.split(":", 1)[1]

    if value == "yes":
        amount = context.user_data["amount"]

        rounded_amount = (
                (amount / Decimal("100")).to_integral_value(
                    rounding=ROUND_UP
                )
                * Decimal("100")
        )

        rounding_amount = rounded_amount - amount

        context.user_data["rounding_amount"] = rounding_amount

    else:
        context.user_data["rounding_amount"] = Decimal("0")

    return await show_confirmation(update, context)

async def confirmation(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Обрабатывает подтверждение операции."""

    query = update.callback_query
    await query.answer()

    action = query.data.split(":", 1)[1]

    if action == "cancel":
        context.user_data.clear()

        await query.edit_message_text(
            "Операция отменена."
        )

        await query.message.reply_text(
            "Главное меню:",
            reply_markup=main_keyboard(),
        )

        return ConversationHandler.END

    if action == "edit":
        context.user_data.pop("rounding_amount", None)

        return await show_categories(update, context)

    operation_id = add_operation(
        operation_type=context.user_data["operation_type"],
        category=context.user_data["category"],
        amount=context.user_data["amount"],
        date=context.user_data["date"],
        comment=context.user_data["comment"],
    )

    rounding_amount = context.user_data.get(
        "rounding_amount",
        Decimal("0"),
    )

    if (
        context.user_data["operation_type"] == "Расход"
        and rounding_amount > 0
    ):
        add_operation(
            operation_type="Расход",
            category="Капитал",
            amount=rounding_amount,
            date=context.user_data["date"],
            comment=(
                f"Округление покупки "
                f"{context.user_data['amount']} ₽"
            ),
            linked_operation_id=operation_id,
        )

    operation_type = context.user_data["operation_type"]
    amount = context.user_data["amount"]

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "↩️ Отменить эту операцию",
                    callback_data=f"delete:{operation_id}",
                )
            ]
        ]
    )

    if rounding_amount > 0:
        result_text = (
            f"Сохранено!\n\n"
            f"{operation_type}: {amount} ₽\n"
            f"Округление в капитал: +{rounding_amount} ₽\n"
            f"Всего списано: {amount + rounding_amount} ₽\n"
            f"ID операции: {operation_id}"
        )
    else:
        result_text = (
            f"Сохранено!\n\n"
            f"{operation_type}: {amount} ₽\n"
            f"ID операции: {operation_id}"
        )

    await query.edit_message_text(
        result_text,
        reply_markup=keyboard,
    )

    await query.message.reply_text(
        "Главное меню:",
        reply_markup=main_keyboard(),
    )

    context.user_data.clear()

    return ConversationHandler.END


async def cancel_operation(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Отменяет текущую операцию."""

    context.user_data.clear()

    await update.message.reply_text(
        "Операция отменена.\n\n"
        "Главное меню:",
        reply_markup=main_keyboard(),
    )

    return ConversationHandler.END


async def recent_operations(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает последние операции."""
    if not is_allowed(update):
        return

    operations = get_recent_operations(10)
    operations.reverse()

    if not operations:
        await update.message.reply_text("Операций пока нет.")
        return

    await update.message.reply_text("Последние операции:")

    for operation in operations:
        operation_id = operation[0]
        operation_date = operation[1]
        operation_type = operation[2]
        category = operation[3]
        amount = operation[4]
        comment = operation[5]

        text = (
            f"ID: {operation_id}\n"
            f"{operation_date}\n"
            f"{operation_type}: {category}\n"
            f"Сумма: {amount} ₽"
        )

        if comment:
            text += f"\nКомментарий: {comment}"

        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "🗑 Удалить",
                    callback_data=f"delete_recent:{operation_id}",
                )
            ]
        ])

        await update.message.reply_text(
            text,
            reply_markup=keyboard,
        )

async def statistics(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Показывает выбор периода статистики."""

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
    """Формирует статистику за выбранный период."""

    query = update.callback_query
    await query.answer()

    period = query.data.split(":", 1)[1]

    today = datetime.now(MOSCOW_TZ).date()

    if period == "today":
        start = today
        end = today
        title = "Сегодня"

    elif period == "week":
        start = today - timedelta(days=6)
        end = today
        title = "Последние 7 дней"

    elif period == "month":
        start = today.replace(day=1)
        end = today
        title = "Этот месяц"

    else:
        first_day_current = today.replace(day=1)
        end = first_day_current - timedelta(days=1)
        start = end.replace(day=1)
        title = "Прошлый месяц"

    operations = get_all_operations()
    current_balance = get_current_balance()

    total_income = Decimal("0")
    total_expenses = Decimal("0")
    total_rounding = Decimal("0")

    categories = defaultdict(Decimal)

    for row in operations:
        if len(row) < 6:
            continue

        operation_type = row[2]
        category = row[3]
        amount = row[4]
        linked_operation_id = row[6] if len(row) >= 7 else ""

        try:
            operation_date = datetime.strptime(
                row[1],
                "%d.%m.%Y",
            ).date()

            amount = Decimal(
                amount.replace(",", ".").replace(" ", "")
            )
        except (ValueError, InvalidOperation):
            continue

        if not start <= operation_date <= end:
            continue

        if operation_type == "Доход":
            total_income += amount

        else:
            if linked_operation_id:
                total_rounding += amount
            else:
                total_expenses += amount
                categories[category] += amount

    previous_balance = Decimal("0")

    if period in ("month", "last_month"):
        previous_balance = get_previous_balance()

    # Для сегодня и недели берём фактический текущий баланс
    # и показываем его как доступную сумму на счёте.
    if period in ("today", "week"):
        available_balance = (
            current_balance
            - total_expenses
            - total_rounding
        )

    # Для текущего месяца считаем остаток
    # от прошлого месяца с учётом операций этого месяца.
    elif period == "month":
        available_balance = (
            previous_balance
            + total_income
            - total_expenses
            - total_rounding
        )

    # Для прошлого месяца рассчитываем,
    # сколько денег было на конец этого месяца.
    else:
        available_balance = (
            previous_balance
            + total_income
            - total_expenses
            - total_rounding
        )

    lines = [
        f"Статистика — {title}",
        "",
    ]

    if period == "month":
        lines.append(
            f"Остаток прошлого месяца: +{previous_balance} ₽"
        )

    if period == "last_month":
        lines.extend([
            f"Доходы: +{total_income} ₽",
            f"Расходы: -{total_expenses} ₽",
            f"Округление в капитал: -{total_rounding} ₽",
        ])
    else:
        lines.extend([
            f"Доходы: +{total_income} ₽",
            f"Расходы: -{total_expenses} ₽",
            f"Округление в капитал: -{total_rounding} ₽",
        ])

    if categories:
        lines.extend(["", "Расходы по категориям:"])

        for category, amount in sorted(
            categories.items(),
            key=lambda item: item[1],
            reverse=True,
        ):
            lines.append(
                f"• {category}: {amount} ₽"
            )

    lines.append("")

    if period == "last_month":
        lines.append(
            f"Остаток на конец месяца: {available_balance} ₽"
        )
    else:
        lines.append(
            f"Доступно на счёте: {available_balance} ₽"
        )

    await query.edit_message_text(
        "\n".join(lines)
    )

async def delete_operation_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Удаляет операцию, которую пользователь только что отменил."""

    if not is_allowed(update):
        return

    query = update.callback_query
    await query.answer()

    operation_id = query.data.split(":", 1)[1]

    deleted_operation = delete_operation(operation_id)

    if deleted_operation is None:
        await query.edit_message_text(
            "Не удалось найти эту операцию."
        )
        return

    operation_date = deleted_operation[1]
    operation_type = deleted_operation[2]
    category = deleted_operation[3]
    amount = deleted_operation[4]

    await query.edit_message_text(
        "Операция отменена.\n\n"
        f"ID: {operation_id}\n"
        f"{operation_date}\n"
        f"{operation_type}: {category}\n"
        f"{amount} ₽"
    )

async def delete_recent_operation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает подтверждение удаления операции."""
    if not is_allowed(update):
        return

    query = update.callback_query
    await query.answer()

    operation_id = query.data.split(":", 1)[1]

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "Да, удалить",
                callback_data=f"confirm_delete:{operation_id}",
            ),
            InlineKeyboardButton(
                "Отмена",
                callback_data=f"cancel_delete:{operation_id}",
            ),
        ]
    ])

    await query.edit_message_reply_markup(reply_markup=keyboard)

async def confirm_delete_operation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Удаляет выбранную операцию после подтверждения."""
    if not is_allowed(update):
        return

    query = update.callback_query
    await query.answer()

    operation_id = query.data.split(":", 1)[1]

    deleted_operation = delete_operation(operation_id)

    if deleted_operation is None:
        await query.edit_message_text(
            "Не удалось найти эту операцию."
        )
        return

    operation_date = deleted_operation[1]
    operation_type = deleted_operation[2]
    category = deleted_operation[3]
    amount = deleted_operation[4]

    await query.edit_message_text(
        "Операция удалена.\n\n"
        f"ID: {operation_id}\n"
        f"{operation_date}\n"
        f"{operation_type}: {category}\n"
        f"{amount} ₽"
    )

async def cancel_delete_operation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отменяет удаление операции."""
    if not is_allowed(update):
        return

    query = update.callback_query
    await query.answer()

    operation_id = query.data.split(":", 1)[1]

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🗑 Удалить",
                callback_data=f"delete_recent:{operation_id}",
            )
        ]
    ])

    await query.edit_message_reply_markup(reply_markup=keyboard)

def main():
    """Запускает Telegram-бота."""

    application = (
        Application.builder()
        .token(BOT_TOKEN)

        # Даём больше времени на подключение к Telegram
        .connect_timeout(30)
        .read_timeout(30)
        .write_timeout(30)

        # Отдельные настройки для получения сообщений
        .get_updates_connect_timeout(30)
        .get_updates_read_timeout(30)

        .build()
    )

    conversation_handler = ConversationHandler(
        entry_points=[
            MessageHandler(
                filters.Regex("^➖ Расход$"),
                start_expense,
            ),
            MessageHandler(
                filters.Regex("^💰 Доход$"),
                start_income,
            ),
        ],
        states={
            CATEGORY: [
                CallbackQueryHandler(
                    category_selected,
                    pattern="^category:",
                ),
            ],
            DATE_SELECT: [
                CallbackQueryHandler(
                    date_selected,
                    pattern="^date:",
                ),
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    custom_date,
                ),
            ],
            AMOUNT: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    amount_entered,
                ),
            ],
            COMMENT: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    comment_entered,
                ),
            ],
            CONFIRM: [
                CallbackQueryHandler(
                    confirmation,
                    pattern="^confirm:",
                ),
            ],
            ROUNDING: [
                CallbackQueryHandler(
                    rounding_callback,
                    pattern=r"^rounding:(yes|no)$",
                ),
            ],
        },
        fallbacks=[
            MessageHandler(
                filters.Regex("^❌ Отменить$"),
                cancel_operation,
            ),
        ],
    )

    application.add_handler(
        CommandHandler("start", start)
    )

    application.add_handler(
        conversation_handler
    )

    application.add_handler(
        MessageHandler(
            filters.Regex("^📋 Последние операции$"),
            recent_operations,
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex("^📊 Статистика$"),
            statistics,
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            statistics_selected,
            pattern="^stats:",
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            delete_operation_callback,
            pattern="^delete:",
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            delete_recent_operation,
            pattern="^delete_recent:",
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            confirm_delete_operation,
            pattern="^confirm_delete:",
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            cancel_delete_operation,
            pattern="^cancel_delete:",
        )
    )

    if os.getenv("RENDER"):
        application.run_webhook(
            listen="0.0.0.0",
            port=int(os.getenv("PORT", "10000")),
            url_path="telegram",
            webhook_url=f"{os.getenv('RENDER_EXTERNAL_URL')}/telegram",
            secret_token=WEBHOOK_SECRET,
        )
    else:
        application.run_polling()

if __name__ == "__main__":
    main()
