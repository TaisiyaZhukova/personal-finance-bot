import os
import traceback
from datetime import datetime

from telegram import (
    Update,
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
    BOT_TOKEN,
    MOSCOW_TZ,
    WEBHOOK_SECRET,
)

from keyboards import (
    main_keyboard,
    operations_keyboard,
    capital_keyboard,
    analytics_keyboard,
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
    impulsive_selected,
    impulsive_reason_selected,
)
from planning import (
    start_planning,
    planning_action,
    plan_view_type_selected,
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
    IMPULSIVE,
    IMPULSIVE_REASON,
)
from utils import (
    is_allowed,
)

from analytics import (
    open_analytics,
    statistics,
    statistics_selected,
    compare_months,
    format_month_comparison,
    impulsivity_analysis,
)

from reports import send_weekly_report_once

async def weekly_report_trigger(update, context):
    """Обрабатывает сообщение для запуска еженедельного отчета."""

    if not is_allowed(update):
        return

    now = datetime.now(MOSCOW_TZ)

    # Отчет запускается только по воскресеньям.
    if now.weekday() != 6:
        return

    # Если 20:00 уже наступило, отправляем отчет сразу.
    if now.hour >= 20:
        await send_weekly_report_once(context)
        return

    # Иначе планируем отправку на 20:00.
    target_time = now.replace(
        hour=20,
        minute=0,
        second=0,
        microsecond=0,
    )

    # Не создаем несколько одинаковых задач.
    existing_jobs = context.job_queue.get_jobs_by_name(
        "weekly_report_trigger"
    )

    if existing_jobs:
        return

    context.job_queue.run_once(
        send_weekly_report_once,
        when=target_time,
        name="weekly_report_trigger",
    )

async def compare_months_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Показывает сравнение текущего и предыдущего месяца."""

    if not is_allowed(update):
        return

    comparison = compare_months(
        datetime.now(MOSCOW_TZ).date()
    )

    if comparison is None:
        await update.message.reply_text(
            "Не удалось получить данные текущего или прошлого месяца."
        )
        return

    text = format_month_comparison(comparison)

    await update.message.reply_text(text)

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

            IMPULSIVE: [
                CallbackQueryHandler(
                    impulsive_selected,
                    pattern=r"^impulsive:(yes|no)$",
                ),
            ],

            IMPULSIVE_REASON: [
                CallbackQueryHandler(
                    impulsive_reason_selected,
                    pattern=r"^impulsive_reason:\d+$",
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
                MessageHandler(
                    filters.Regex(
                        r"^(📋 Посмотреть планы|📈 Прогноз расходов|⚙️ Настроить планы|⬅️ Назад)$"
                    ),
                    planning_action,
                ),
            ],

            PLAN_SETUP: [
                CallbackQueryHandler(
                    plan_setup_action,
                    pattern="^plan_setup:",
                ),
            ],

            PLAN_VIEW_TYPE: [
                CallbackQueryHandler(
                    plan_view_type_selected,
                    pattern="^plan_view_type:",
                ),
                MessageHandler(
                    filters.Regex(
                        r"^(📋 Посмотреть планы|📈 Прогноз расходов|⚙️ Настроить планы|⬅️ Назад)$"
                    ),
                    planning_action,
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

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^Мои итоги недели$"),
            weekly_report_trigger,
        )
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

    application.add_handler(
        MessageHandler(
            filters.Regex("^🧠 Анализ импульсивности$"),
            impulsivity_analysis,
        )
    )

    # Обработчик нажатий кнопок stats:*
    application.add_handler(
        CallbackQueryHandler(
            statistics_selected,
            pattern="^stats:",
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex("^📈 Сравнение с прошлым месяцем$"),
            compare_months_message,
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
