import os
import traceback
from collections import defaultdict
from datetime import datetime, time as dt_time, timedelta
from decimal import Decimal, InvalidOperation

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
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

from config import (
    ALLOWED_USER_ID,
    BOT_TOKEN,
    MOSCOW_TZ,
    WEBHOOK_SECRET,
)
from google_sheets import (
    get_all_operations,
    get_previous_balance,
    get_current_balance,
)
from keyboards import (
    main_keyboard,
    operations_keyboard,
    analytics_keyboard,
    capital_keyboard,
)
from operations import (
    start_expense,
    start_income,
    category_selected,
    date_selected,
    custom_date,
    amount_entered,
    comment_entered,
    rounding_callback,
    confirmation,
    recent_operations,
    delete_operation_callback,
    delete_recent_operation,
    confirm_delete_operation,
    cancel_delete_operation,
)
from planning import (
    start_planning,
    planning_action,
    plan_view_type_selected,
    plan_view_back,
    plan_setup_action,
    plan_setup_back,
    plan_type_selected,
    plan_category_action,
    plan_amount_entered,
    edit_plan_type_selected,
    edit_plan_category_selected,
    edit_plan_back,
    edit_plan_amount_entered,
    edit_plan_amount_back,
    plan_forecast_back,
)
from states import (
    CATEGORY,
    DATE_SELECT,
    AMOUNT,
    COMMENT,
    ROUNDING,
    CONFIRM,
    PLANNING_MENU,
    PLAN_TYPE,
    PLAN_CATEGORY_ACTION,
    PLAN_AMOUNT,
    EDIT_PLAN_TYPE,
    EDIT_PLAN_CATEGORY,
    EDIT_PLAN_AMOUNT,
    PLAN_VIEW_TYPE,
    PLAN_SETUP,
    PLAN_FORECAST,
)
from utils import (
    is_allowed,
    format_money,
    make_progress_bar,
)

# Запуск и разделы главного меню
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Запускает бота и показывает главное меню"""

    # Защита бота, если пользователь не разрешен
    if not is_allowed(update):
        await update.message.reply_text(
            "Ты не Тая, иди нахуй."
        )
        return

    # Очистка временных данных предыдущего диалога
    context.user_data.clear()

    # Показываем главное меню.
    await update.message.reply_text(
        "Это твои финансы\n\n"
        "Что хочешь сделать?",
        reply_markup=main_keyboard(),
    )


async def open_operations(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Открывает раздел операций."""

    if not is_allowed(update):
        return

    await update.message.reply_text(
        "Операции\n\n"
        "Что хочешь добавить?",
        reply_markup=operations_keyboard(),
    )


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


async def open_capital(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Открывает раздел капитала."""

    if not is_allowed(update):
        return

    await update.message.reply_text(
        "🏦 Капитал\n\n"
        "Раздел пока пуст.\n\n"
        "Здесь позже появятся цели накоплений,\n"
        "прогресс накоплений и история.",
        reply_markup=capital_keyboard(),
    )


async def back_to_main(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Возвращает в главное меню."""

    if not is_allowed(update):
        return

    await update.message.reply_text(
        "Что хочешь сделать?",
        reply_markup=main_keyboard(),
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

async def cancel_conversation(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Завершает текущий сценарий и возвращает главное меню."""

    context.user_data.clear()

    await update.message.reply_text(
        "Действие отменено.\n\n"
        "Что ещё?",
        reply_markup=main_keyboard(),
    )

    return ConversationHandler.END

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
        "Функция в разработке",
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


def main():
    """Запускает Telegram-бота"""

    # Строю объект Telegram-приложения
    application = (
        Application.builder()
        .token(BOT_TOKEN)
        .concurrent_updates(False)
        .connect_timeout(30)
        .read_timeout(30)
        .write_timeout(30)
        .get_updates_connect_timeout(30)
        .get_updates_read_timeout(30)
        .build()
    )

    application.job_queue.run_daily(
        send_weekly_report,
        time=dt_time(
            hour=20,
            minute=0,
            tzinfo=MOSCOW_TZ,
        ),
        days=(0,),
        name="weekly_report",
    )

    # Создание машины состояний для сценария добавления операции
    conversation_handler = ConversationHandler(
        # Если пришло конкретное сообщение вызываем соответствующую функцию
        entry_points=[
            MessageHandler(
                filters.Regex("^➖ Расход$"),        # ^ - начало строки, $ - конец строки, из-за них сообщение должно полностью совпасть с текстом
                start_expense,
            ),
            MessageHandler(
                filters.Regex("^💰 Доход$"),
                start_income,
            ),
            MessageHandler(
                filters.Regex("^📅 Планирование$"),
                start_planning,
            ),
        ],
        # Что делать, когда бот находится в определенном состоянии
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

            # Главное меню планирования
            PLANNING_MENU: [
                CallbackQueryHandler(
                    planning_action,
                    pattern="^planning:",
                ),
            ],

            PLAN_SETUP: [
                CallbackQueryHandler(
                    plan_setup_action,
                    pattern="^plan_setup:",
                ),
            ],

            PLAN_FORECAST: [
                CallbackQueryHandler(
                    plan_forecast_back,
                    pattern="^plan_forecast:back$",
                ),
            ],

            PLAN_VIEW_TYPE: [
                CallbackQueryHandler(
                    plan_view_type_selected,
                    pattern="^plan_view_type:",
                ),
                CallbackQueryHandler(
                    plan_view_back,
                    pattern="^plan_view:back$",
                ),
            ],

            # Выбор доходов или расходов
            PLAN_TYPE: [
                CallbackQueryHandler(
                    plan_type_selected,
                    pattern="^plan_type:",
                ),
                CallbackQueryHandler(
                    plan_setup_back,
                    pattern="^plan_setup:back$",
                ),
            ],

            # Действие с конкретной категорией
            PLAN_CATEGORY_ACTION: [
                CallbackQueryHandler(
                    plan_category_action,
                    pattern="^plan_category:",
                ),
            ],

            # Ввод суммы плана
            PLAN_AMOUNT: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    plan_amount_entered,
                ),
            ],

            # Выбор группы для изменения одного плана
            EDIT_PLAN_TYPE: [
                CallbackQueryHandler(
                    edit_plan_type_selected,
                    pattern="^edit_plan_type:",
                ),
                CallbackQueryHandler(
                    plan_setup_back,
                    pattern="^plan_setup:back$",
                ),
            ],

            # Выбор категории
            EDIT_PLAN_CATEGORY: [
                CallbackQueryHandler(
                    edit_plan_category_selected,
                    pattern="^edit_category:",
                ),
                CallbackQueryHandler(
                    edit_plan_back,
                    pattern="^edit_plan:back$",
                ),
            ],

            # Ввод нового плана
            EDIT_PLAN_AMOUNT: [
                CallbackQueryHandler(
                    edit_plan_amount_back,
                    pattern="^edit_plan_amount:back$",
                ),
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    edit_plan_amount_entered,
                ),
            ],
        },

        # Если пользователь в течение разговора нажал "Отменить", операция заканчивается. Запасной путь
        fallbacks=[
            MessageHandler(
                filters.Regex("^❌ Отменить$"),
                cancel_conversation,
            ),
        ],
    )

    # Отдельно, потому что /start - это ТГ-команда и для нее используется CommandHandler
    application.add_handler(
        CommandHandler("start", start)
    )

    # Добавляем машину состояний
    application.add_handler(
        conversation_handler
    )

    application.add_handler(
        MessageHandler(
            filters.Regex("^💸 Операции$"),
            open_operations,
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex("^📊 Аналитика$"),
            open_analytics,
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex("^🏦 Капитал$"),
            open_capital,
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex("^⬅️ Назад$"),
            back_to_main,
        )
    )

    # Отдельный сценарий: просмотр последних операций
    application.add_handler(
        MessageHandler(
            filters.Regex("^📋 Последние операции$"),
            recent_operations,
        )
    )

    # Отдельный сценарий: просмотр статистики
    application.add_handler(
        MessageHandler(
            filters.Regex("^📊 Статистика$"),
            statistics,
        )
    )

    # Обработчик нажатий кнопок stats:*
    application.add_handler(
        CallbackQueryHandler(
            statistics_selected,
            pattern="^stats:",
        )
    )

    # Обработчик кнопки delete:*
    application.add_handler(
        CallbackQueryHandler(
            delete_operation_callback,
            pattern="^delete:",
        )
    )

    # Обработчик кнопки delete_recent:*
    application.add_handler(
        CallbackQueryHandler(
            delete_recent_operation,
            pattern="^delete_recent:",
        )
    )

    # Обработчик подтверждения удаления
    application.add_handler(
        CallbackQueryHandler(
            confirm_delete_operation,
            pattern="^confirm_delete:",
        )
    )

    # Обработчик отмены удаления
    application.add_handler(
        CallbackQueryHandler(
            cancel_delete_operation,
            pattern="^cancel_delete:",
        )
    )

    async def error_handler(
        update: object,
        context: ContextTypes.DEFAULT_TYPE,
    ):
        print("=" * 60)
        print("ОШИБКА ОБРАБОТКИ UPDATE")
        print("UPDATE:", update)
        print("ERROR:", repr(context.error))
        traceback.print_exception(context.error)
        print("=" * 60)

    application.add_error_handler(error_handler)

    # Если существует переменная RENDER, значит, приложение запущено через него
    if os.getenv("RENDER"):

        # На Render бот работает через webhook: ТГ сам отправляет обновления на адрес нашего сервера
        application.run_webhook(
            listen="0.0.0.0",                                               # Разрешаем принимать подключения на всех сетевых интерфейсах
            port=int(os.getenv("PORT", "10000")),                           # Render передает порт через переменную PORT
            url_path="telegram",                                            # Пусть webhook внутри приложения
            webhook_url=f"{os.getenv('RENDER_EXTERNAL_URL')}/telegram",     # Полный адрес, куда ТГ должен отправлять обновления
            secret_token=WEBHOOK_SECRET,                                    # Секретный токен для проверки webhook-запросов
        )
    else:
        # Локальный запуск polling
        application.run_polling()


if __name__ == "__main__":
    main()
