import os                                                   # Стандартный модуль Python для взаимодействия с ОС, используется для чтения переменных окружения
import traceback
from datetime import timedelta, datetime, time as dt_time   # Работает с промежутком времени, время и дата
from zoneinfo import ZoneInfo                               # Работа с часовыми поясами
from decimal import Decimal, InvalidOperation, ROUND_UP     # Для корректных финансовых подсчетов, проверка на число, округление наверх
from collections import defaultdict                         # Специальный словарь (не выдает ошибку при отсутствующем ключе, а создает его просто)

from dotenv import load_dotenv  # Библиотека для загрузки переменных из .env в переменные окружения ОС

# Основные классы Телеграм
from telegram import (
    Update,                 # Входящее событие от ТГ
    InlineKeyboardButton,   # Кнопки под конкретным сообщением
    InlineKeyboardMarkup,   # Разметка inline-кнопок
    ReplyKeyboardMarkup,    # Кнопки внизу вместо обычной клавиатуры
    ReplyKeyboardRemove,
)

# Инструменты управления логикой бота
from telegram.ext import (
    Application,            # Само приложение бота
    CommandHandler,         # Обработка команд вроде /start
    CallbackQueryHandler,   # Обработка нажатия inline-кнопки
    ConversationHandler,    # Управление многошаговым диалогом
    MessageHandler,         # Обработка обычных смс
    ContextTypes,           # Типы контекста, доступного обработчикам
    filters,                # Фильтры для сообщений
    JobQueue,
)

"""
Функции, которые отвечают за работу с Google Sheets
bot.py не знает, как именно устроена таблица, он только вызывает функции, которые исполняются в файле google_sheets.py
"""
from google_sheets import (
    get_categories,             # Получение категории
    add_operation,              # Добавление операции
    get_recent_operations,      # Получение операции
    delete_operation,           # Удаление операции
    get_all_operations,         # Получение всех операций
    get_previous_balance,       # Получение предыдущего баланса
    get_current_balance,        # Получение текущего баланса
    get_category_plan,
    set_category_plan,
    get_total_plan,
    get_category_plans,
)

MOSCOW_TZ = ZoneInfo("Europe/Moscow")   # Определение часового пояса Москвы, важно для облачного сервиса, так как на нем может быть другой часовой пояс

load_dotenv()   # Загружаем переменные из .env

# Получаем секретные и конфигурационные значения из переменных окружения
BOT_TOKEN = os.getenv("BOT_TOKEN")
ALLOWED_USER_ID = int(os.getenv("ALLOWED_USER_ID"))
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET")

CATEGORY, DATE_SELECT, AMOUNT, COMMENT, ROUNDING, CONFIRM = range(6)

PLANNING_MENU = 6
PLAN_TYPE = 7
PLAN_CATEGORY_ACTION = 8
PLAN_AMOUNT = 9
EDIT_PLAN_TYPE = 10
EDIT_PLAN_CATEGORY = 11
EDIT_PLAN_AMOUNT = 12
PLAN_VIEW_TYPE = 13
PLAN_SETUP = 14
PLAN_FORECAST = 15

# Буквально создать функцию, которая получает update и возвращает True или False
def is_allowed(update: Update) -> bool:
    """Проверяет, что ботом пользуется разрешённый пользователь"""

    user = update.effective_user    # Получение пользователя, который зашел в бота и начал диалог

    return user is not None and user.id == ALLOWED_USER_ID      # Проверка на существование пользователя и на совпадение ID


def main_keyboard():
    """Создает и возвращает главное меню."""

    keyboard = [
        ["💸 Операции", "📊 Аналитика"],
        ["📅 Планирование", "🏦 Капитал"],
    ]

    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
    )

def operations_keyboard():
    """Создает меню операций."""

    keyboard = [
        ["➖ Расход", "💰 Доход"],
        ["📋 Последние операции"],
        ["⬅️ Назад"],
    ]

    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
    )

def analytics_keyboard():
    """Создает меню аналитики."""

    keyboard = [
        ["📊 Статистика"],
        ["⬅️ Назад"],
    ]

    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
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

def capital_keyboard():
    """Создает меню раздела капитала."""

    keyboard = [
        ["⬅️ Назад"],
    ]

    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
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

def cancel_keyboard():
    """Создание клавиатуры с кнопкой отмены"""

    return ReplyKeyboardMarkup(
        [["❌ Отменить"]],
        resize_keyboard=True,
    )

def make_progress_bar(percent, length=20):
    """Создает визуальную шкалу выполнения плана."""

    filled = min(int(percent / 100 * length), length)
    empty = length - filled

    return "█" * filled + "░" * empty

async def show_plan_progress(
    message,
    operation_type,
):
    """Показывает выполнение планов по выбранной группе."""

    today = datetime.now(MOSCOW_TZ).date()

    # Получаем все планы выбранной группы одним запросом
    plans = get_category_plans(
        today,
        operation_type,
    )

    # Получаем все операции одним запросом
    operations = get_all_operations()

    # Здесь будем хранить фактические суммы по категориям
    actuals = defaultdict(Decimal)

    # Начало текущего месяца
    month_start = today.replace(day=1)

    # Проходим по всем операциям
    for row in operations:
        if len(row) < 6:
            continue

        operation_date = row[1]
        row_operation_type = row[2]
        category = row[3]
        amount = row[4]

        try:
            operation_date = datetime.strptime(
                operation_date,
                "%d.%m.%Y",
            ).date()

            amount = Decimal(
                str(amount).replace(",", ".").replace(" ", "")
            )

        except (ValueError, InvalidOperation):
            continue

        # Берем только операции текущего месяца
        if not month_start <= operation_date <= today:
            continue

        # Берем только доходы или расходы выбранного типа
        if row_operation_type != operation_type:
            continue

        actuals[category] += amount

    # Формируем заголовок
    emoji = "📈" if operation_type == "Доход" else "📉"

    lines = [
        f"{emoji} Планы {operation_type.lower()}",
        f"Месяц: {today.strftime('%m.%Y')}",
        "",
    ]

    total_plan = Decimal("0")
    total_actual = Decimal("0")

    # Показываем только категории, у которых есть план
    for category, plan in plans.items():

        plan = Decimal(str(plan))

        if plan <= 0:
            continue

        actual = actuals[category]

        percent = actual / plan * Decimal("100")

        bar = make_progress_bar(float(percent))

        lines.extend([
            f"{category}",
            f"{bar} {percent:.0f}%",
            f"{actual} / {plan} ₽",
            "",
        ])

        total_plan += plan
        total_actual += actual

    # Если ни одного плана нет
    if total_plan == 0:
        lines.extend([
            "Планов пока нет.",
            "",
            "Настрой план хотя бы для одной категории.",
        ])

    else:
        total_percent = (
                total_actual / total_plan * Decimal("100")
        )

        total_bar = make_progress_bar(
            float(total_percent),
            length=20,
        )

        lines.extend([
            "",
            "━━━━━━━━━━━━━━━━━━━━",
            "ИТОГО",
            "",
            f"{total_bar} {total_percent:.0f}%",
            f"{total_actual} / {total_plan} ₽",
        ])

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "Доходы",
                    callback_data="plan_view_type:income",
                ),
                InlineKeyboardButton(
                    "Расходы",
                    callback_data="plan_view_type:expense",
                ),
            ],
            [
                InlineKeyboardButton(
                    "Назад",
                    callback_data="plan_view:back",
                )
            ],
        ]
    )

    await message.edit_text(
        "\n".join(lines),
        reply_markup=keyboard,
    )

def get_expense_plan_warnings(
    operation_date,
    new_expenses,
):
    """Проверяет планы расходов после добавления новых расходов."""

    plans = get_category_plans(
        operation_date,
        "Расход",
    )

    if not plans or not new_expenses:
        return []

    operations = get_all_operations()

    month_start = operation_date.replace(day=1)

    actuals = defaultdict(Decimal)

    # Считаем расходы по категориям за текущий месяц
    for row in operations:
        if len(row) < 6:
            continue

        row_date = row[1]
        operation_type = row[2]
        category = row[3]
        amount = row[4]

        try:
            row_date = datetime.strptime(
                row_date,
                "%d.%m.%Y",
            ).date()

            amount = Decimal(
                str(amount).replace(",", ".").replace(" ", "")
            )

        except (ValueError, InvalidOperation):
            continue

        if not month_start <= row_date <= operation_date:
            continue

        if operation_type != "Расход":
            continue

        actuals[category] += amount

    warnings = []

    # Проверяем только те категории,
    # по которым только что был добавлен расход
    for category, new_amount in new_expenses.items():

        plan_value = plans.get(category)

        if plan_value is None:
            continue

        try:
            plan = Decimal(
                str(plan_value).replace(",", ".").replace(" ", "")
            )
        except InvalidOperation:
            continue

        if plan <= 0:
            continue

        current_actual = actuals[category]

        # Расходы до текущей операции
        previous_actual = current_actual - new_amount

        current_percent = (
            current_actual / plan * Decimal("100")
        )

        previous_percent = (
            previous_actual / plan * Decimal("100")
        )

        # После 100% предупреждаем каждый раз
        if current_actual > plan:
            bar = make_progress_bar(
                100,
            )

            warnings.append(
                "🚨 План превышен\n\n"
                f"{category}\n"
                f"{bar} {current_percent:.0f}%\n"
                f"{format_money(current_actual)} / "
                f"{format_money(plan)} ₽\n\n"
                f"Превышение: "
                f"{format_money(current_actual - plan)} ₽"
            )

        # 100% — только в момент достижения
        elif (
            current_actual >= plan
            and previous_actual < plan
        ):
            bar = make_progress_bar(100)

            warnings.append(
                "🔴 План исчерпан\n\n"
                f"{category}\n"
                f"{bar} 100%\n"
                f"{format_money(current_actual)} / "
                f"{format_money(plan)} ₽"
            )

        # 90% — только при переходе через порог
        elif (
            current_percent >= Decimal("90")
            and previous_percent < Decimal("90")
        ):
            bar = make_progress_bar(
                float(current_percent),
            )

            warnings.append(
                "⚠️ Ты близко к лимиту\n\n"
                f"{category}\n"
                f"{bar} {current_percent:.0f}%\n"
                f"{format_money(current_actual)} / "
                f"{format_money(plan)} ₽\n\n"
                f"Осталось: "
                f"{format_money(plan - current_actual)} ₽"
            )

        # 70% — только при переходе через порог
        elif (
            current_percent >= Decimal("70")
            and previous_percent < Decimal("70")
        ):
            bar = make_progress_bar(
                float(current_percent),
            )

            warnings.append(
                "⚠️ План расходов достиг 70%\n\n"
                f"{category}\n"
                f"{bar} {current_percent:.0f}%\n"
                f"{format_money(current_actual)} / "
                f"{format_money(plan)} ₽\n\n"
                f"Осталось: "
                f"{format_money(plan - current_actual)} ₽"
            )

    return warnings

async def plan_setup_action(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Обрабатывает выбор способа настройки планов."""

    query = update.callback_query
    await query.answer()

    value = query.data.split(":", 1)[1]

    if value == "all":
        await query.message.edit_text(
            "Какие планы настроить?",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "Доходы",
                            callback_data="plan_type:income",
                        ),
                        InlineKeyboardButton(
                            "Расходы",
                            callback_data="plan_type:expense",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "Назад",
                            callback_data="plan_setup:back",
                        )
                    ],
                ]
            ),
        )

        return PLAN_TYPE

    if value == "one":
        await query.message.edit_text(
            "План какой группы изменить?",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "Доходы",
                            callback_data="edit_plan_type:income",
                        ),
                        InlineKeyboardButton(
                            "Расходы",
                            callback_data="edit_plan_type:expense",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "Назад",
                            callback_data="plan_setup:back",
                        )
                    ],
                ]
            ),
        )

        return EDIT_PLAN_TYPE

    if value == "back":
        await query.message.edit_text(
            "Планирование\n\n"
            "Что хочешь сделать?",
            reply_markup=planning_keyboard(),
        )

        return PLANNING_MENU

async def plan_setup_back(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Возвращает в меню настройки планов."""

    query = update.callback_query
    await query.answer()

    await query.message.edit_text(
        "Настройка планов\n\n"
        "Что хочешь сделать?",
        reply_markup=InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "Настроить все планы",
                        callback_data="plan_setup:all",
                    )
                ],
                [
                    InlineKeyboardButton(
                        "Настроить один план",
                        callback_data="plan_setup:one",
                    )
                ],
                [
                    InlineKeyboardButton(
                        "Назад",
                        callback_data="plan_setup:back",
                    )
                ],
            ]
        ),
    )

    return PLAN_SETUP

def format_money(amount):
    """Форматирует денежную сумму для отображения."""

    return f"{amount:,.2f}".replace(",", " ").replace(".", ",")

async def start_planning(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Открывает раздел планирования"""

    if not is_allowed(update):
        return ConversationHandler.END

    context.user_data.clear()

    await update.message.reply_text(
        "Планирование\n\n"
        "Что хочешь сделать?",
        reply_markup=planning_keyboard(),
    )

    await update.message.reply_text(
        "Можешь отменить планирование в любой момент.",
        reply_markup=cancel_keyboard(),
    )

    return PLANNING_MENU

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

async def show_expense_forecast(message):
    """Показывает прогноз расходов до конца месяца."""

    today = datetime.now(MOSCOW_TZ).date()
    month_start = today.replace(day=1)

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

    operations = get_all_operations()

    total_expenses = Decimal("0")

    for row in operations:
        if len(row) < 6:
            continue

        operation_date = row[1]
        operation_type = row[2]
        amount = row[4]

        try:
            operation_date = datetime.strptime(
                operation_date,
                "%d.%m.%Y",
            ).date()

            amount = Decimal(
                str(amount).replace(",", ".").replace(" ", "")
            )

        except (ValueError, InvalidOperation):
            continue

        if not month_start <= operation_date <= today:
            continue

        if operation_type != "Расход":
            continue

        total_expenses += amount

    days_passed = (today - month_start).days + 1

    next_month = (
        today.replace(day=28) + timedelta(days=4)
    ).replace(day=1)

    last_day = next_month - timedelta(days=1)

    days_in_month = last_day.day
    days_left = days_in_month - days_passed

    average_per_day = (
        total_expenses / Decimal(days_passed)
    )

    forecast_remaining = (
        average_per_day * Decimal(days_left)
    )

    expected_month_expenses = (
        total_expenses + forecast_remaining
    )

    text = (
        "📊 Прогноз расходов\n\n"
        f"{month_name} {today.year}\n\n"
        "К концу месяца\n"
        f"≈ {format_money(expected_month_expenses)} ₽\n\n"
        f"Уже потрачено: {format_money(total_expenses)} ₽\n"
        f"Осталось по прогнозу: {format_money(forecast_remaining)} ₽\n\n"
        f"Средний расход: {format_money(average_per_day)} ₽ в день\n"
        f"{days_passed} день прошло · {days_left} дней осталось"
    )

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "Назад",
                    callback_data="plan_forecast:back",
                )
            ]
        ]
    )

    await message.edit_text(
        text,
        reply_markup=keyboard,
    )

async def planning_action(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Обрабатывает выбор действия в разделе планирования"""

    query = update.callback_query
    await query.answer()

    action = query.data.split(":", 1)[1]

    if action == "back":
        context.user_data.clear()

        await query.message.delete()

        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text="Что ещё?",
            reply_markup=main_keyboard(),
        )

        return ConversationHandler.END

    if action == "view":
        keyboard = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "Доходы",
                        callback_data="plan_view_type:income",
                    ),
                    InlineKeyboardButton(
                        "Расходы",
                        callback_data="plan_view_type:expense",
                    ),
                ],
                [
                    InlineKeyboardButton(
                        "Назад",
                        callback_data="plan_view:back",
                    )
                ],
            ]
        )

        await query.message.edit_text(
            "Что хочешь посмотреть?",
            reply_markup=keyboard,
        )

        return PLAN_VIEW_TYPE


    elif action == "setup":

        await query.message.edit_text(

            "Настройка планов\n\n"

            "Что хочешь сделать?",

            reply_markup=InlineKeyboardMarkup(

                [

                    [

                        InlineKeyboardButton(

                            "Настроить все планы",

                            callback_data="plan_setup:all",

                        )

                    ],

                    [

                        InlineKeyboardButton(

                            "Настроить один план",

                            callback_data="plan_setup:one",

                        )

                    ],

                    [

                        InlineKeyboardButton(

                            "Назад",

                            callback_data="plan_setup:back",

                        )

                    ],

                ]

            ),

        )

        return PLAN_SETUP


    elif action == "forecast":

        await show_expense_forecast(query.message)

        return PLAN_FORECAST

    return PLANNING_MENU

async def plan_forecast_back(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Возвращает в меню планирования."""

    query = update.callback_query
    await query.answer()

    await query.message.edit_text(
        "Планирование\n\n"
        "Что хочешь сделать?",
        reply_markup=planning_keyboard(),
    )

    return PLANNING_MENU

async def plan_view_type_selected(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Обрабатывает выбор группы для просмотра планов."""

    query = update.callback_query
    await query.answer()

    value = query.data.split(":", 1)[1]

    if value == "income":
        operation_type = "Доход"
    else:
        operation_type = "Расход"

    return await show_plan_progress(
        query.message,
        operation_type,
    )

async def plan_view_back(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Возвращает в меню планирования."""

    query = update.callback_query
    await query.answer()

    await query.message.edit_text(
        "Планирование\n\n"
        "Что хочешь сделать?",
        reply_markup=planning_keyboard(),
    )

    return PLANNING_MENU

async def show_next_plan_category(
    message,
    context: ContextTypes.DEFAULT_TYPE,
    send_new=False,
    prefix_text=None,
):
    """Показывает текущую категорию для настройки плана."""

    operation_type = context.user_data["plan_operation_type"]
    index = context.user_data["plan_index"]

    categories = get_categories(operation_type)

    # Если категории закончились
    if index >= len(categories):
        text = (
            "Настройка планов закончена.\n\n"
            "Что хочешь сделать?"
        )

        if prefix_text:
            text = f"{prefix_text}\n\n{text}"

        if send_new:
            await message.reply_text(
                text,
                reply_markup=planning_keyboard(),
            )
        else:
            await message.edit_text(
                text,
                reply_markup=planning_keyboard(),
            )

        return PLANNING_MENU

    category = categories[index]
    today = datetime.now(MOSCOW_TZ).date()
    current_plan = get_category_plan(
        today,
        operation_type,
        category,
    )

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "Настроить план",
                    callback_data="plan_category:edit",
                )
            ],
            [
                InlineKeyboardButton(
                    "Без плана",
                    callback_data="plan_category:none",
                )
            ],
            [
                InlineKeyboardButton(
                    "Настроить следующую",
                    callback_data="plan_category:next",
                )
            ],
            [
                InlineKeyboardButton(
                    "Закончить настройку",
                    callback_data="plan_category:finish",
                )
            ],
            [
                InlineKeyboardButton(
                    "Назад",
                    callback_data="plan_category:back",
                )
            ],
        ]
    )

    text = (
        f"{operation_type}\n\n"
        f"Категория: {category}\n"
        f"Текущий план: {current_plan} ₽\n\n"
        "Что сделать?"
    )

    # Если нужно отправить новое сообщение
    if send_new:
        if prefix_text:
            text = f"{prefix_text}\n\n{text}"

        await message.reply_text(
            text,
            reply_markup=keyboard,
        )

    # Обычный режим: изменяем существующее сообщение
    else:
        await message.edit_text(
            text,
            reply_markup=keyboard,
        )

    return PLAN_CATEGORY_ACTION

async def plan_type_selected(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Обрабатывает выбор группы планов"""

    query = update.callback_query
    await query.answer()

    value = query.data.split(":", 1)[1]

    if value == "income":
        context.user_data["plan_operation_type"] = "Доход"
    else:
        context.user_data["plan_operation_type"] = "Расход"

    context.user_data["plan_index"] = 0

    return await show_next_plan_category(
        query.message,
        context,
    )

async def plan_category_action(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Обрабатывает действие с текущей категорией"""

    query = update.callback_query
    await query.answer()

    action = query.data.split(":", 1)[1]

    if action == "edit":
        category = get_categories(
            context.user_data["plan_operation_type"]
        )[context.user_data["plan_index"]]

        await query.message.reply_text(
            f"Введи сумму плана для категории «{category}».\n\n"
            "Например: 5000 или 5000,50.",
            reply_markup=cancel_keyboard(),
        )

        return PLAN_AMOUNT

    if action == "none":
        operation_type = context.user_data["plan_operation_type"]
        index = context.user_data["plan_index"]
        category = get_categories(operation_type)[index]

        today = datetime.now(MOSCOW_TZ).date()

        success = set_category_plan(
            today,
            operation_type,
            category,
            Decimal("0"),
        )

        if not success:
            await query.message.edit_text(
                "Не удалось записать план.\n"
                "Проверь, что лист текущего месяца существует.",
                reply_markup=planning_keyboard(),
            )

            return PLANNING_MENU

        context.user_data["plan_index"] += 1

        return await show_next_plan_category(
            query.message,
            context,
        )

    if action == "next":
        context.user_data["plan_index"] += 1

        return await show_next_plan_category(
            query.message,
            context,
        )

    if action == "finish":
        await query.message.edit_text(
            "Настройка планов завершена.\n\n"
            "Что хочешь сделать?",
            reply_markup=planning_keyboard(),
        )

        return PLANNING_MENU

    if action == "back":
        keyboard = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "Доходы",
                        callback_data="plan_type:income",
                    ),
                    InlineKeyboardButton(
                        "Расходы",
                        callback_data="plan_type:expense",
                    ),
                ],
                [
                    InlineKeyboardButton(
                        "Назад",
                        callback_data="plan_setup:back",
                    )
                ],
            ]
        )

        await query.message.edit_text(
            "Какие планы настроить?",
            reply_markup=keyboard,
        )

        return PLAN_TYPE

    return PLAN_CATEGORY_ACTION

async def plan_amount_entered(update, context):
    text = update.message.text.strip()

    if text == "❌ Отменить":
        context.user_data.clear()

        await update.message.reply_text(
            "Настройка планов отменена.",
            reply_markup=main_keyboard(),
        )

        return ConversationHandler.END

    text = text.replace(" ", "").replace(",", ".")

    try:
        amount = Decimal(text)
    except InvalidOperation:
        await update.message.reply_text(
            "Не получилось распознать сумму.\n"
            "Напиши, например: 5000 или 5000,50."
        )
        return PLAN_AMOUNT

    if amount <= 0:
        await update.message.reply_text(
            "План должен быть больше нуля.\n"
            "Для нулевого плана используй «Без плана»."
        )
        return PLAN_AMOUNT

    operation_type = context.user_data["plan_operation_type"]
    index = context.user_data["plan_index"]
    category = get_categories(operation_type)[index]
    today = datetime.now(MOSCOW_TZ).date()

    success = set_category_plan(
        today,
        operation_type,
        category,
        amount,
    )

    if not success:
        await update.message.reply_text(
            "Не удалось сохранить план.\n"
            "Проверь, что лист текущего месяца существует."
        )
        return PLAN_AMOUNT

    # Переходим к следующей категории
    context.user_data["plan_index"] += 1

    # Показываем следующую категорию новым сообщением
    return await show_next_plan_category(
        update.message,
        context,
        send_new=True,
        prefix_text=(
            f"План категории «{category}» сохранён: {amount} ₽"
        ),
    )

async def edit_plan_type_selected(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Показывает категории для изменения одного плана"""

    query = update.callback_query
    await query.answer()

    value = query.data.split(":", 1)[1]

    if value == "income":
        operation_type = "Доход"
    else:
        operation_type = "Расход"

    context.user_data["edit_plan_operation_type"] = operation_type

    categories = get_categories(operation_type)
    buttons = []

    row = []

    for category in categories:
        row.append(
            InlineKeyboardButton(
                category,
                callback_data=f"edit_category:{category}",
            )
        )

        if len(row) == 2:
            buttons.append(row)
            row = []

    if row:
        buttons.append(row)

    buttons.append(
        [
            InlineKeyboardButton(
                "Назад",
                callback_data="edit_plan:back",
            )
        ]
    )

    await query.message.edit_text(
        "Выбери категорию:",
        reply_markup=InlineKeyboardMarkup(buttons),
    )

    return EDIT_PLAN_CATEGORY

async def edit_plan_category_selected(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Выбирает категорию для изменения плана"""

    query = update.callback_query
    await query.answer()

    category = query.data.split(":", 1)[1]

    context.user_data["edit_plan_category"] = category

    operation_type = context.user_data["edit_plan_operation_type"]
    today = datetime.now(MOSCOW_TZ).date()

    current_plan = get_category_plan(
        today,
        operation_type,
        category,
    )

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "Назад",
                    callback_data="edit_plan_amount:back",
                )
            ]
        ]
    )

    await query.message.edit_text(
        f"{operation_type}\n\n"
        f"Категория: {category}\n"
        f"Текущий план: {current_plan} ₽\n\n"
        "Введи новый план:",
        reply_markup=keyboard,
    )

    return EDIT_PLAN_AMOUNT

async def edit_plan_back(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Возвращает к выбору группы планов"""

    query = update.callback_query
    await query.answer()

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "Доходы",
                    callback_data="edit_plan_type:income",
                ),
                InlineKeyboardButton(
                    "Расходы",
                    callback_data="edit_plan_type:expense",
                ),
            ],
            [
                InlineKeyboardButton(
                    "Назад",
                    callback_data="plan_setup:back",
                )
            ],
        ]
    )

    await query.message.edit_text(
        "План какой группы изменить?",
        reply_markup=keyboard,
    )

    return EDIT_PLAN_TYPE

async def edit_plan_amount_entered(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Сохраняет новый план одной категории"""

    text = update.message.text.strip()

    if text == "❌ Отменить":
        await update.message.reply_text(
            "Изменение отменено.",
            reply_markup=planning_keyboard(),
        )

        context.user_data.clear()

        return PLANNING_MENU

    text = text.replace(" ", "").replace(",", ".")

    try:
        amount = Decimal(text)
    except InvalidOperation:
        await update.message.reply_text(
            "Не получилось распознать сумму.\n"
            "Напиши, например: 5000 или 5000,50."
        )

        return EDIT_PLAN_AMOUNT

    if amount < 0:
        await update.message.reply_text(
            "Сумма не может быть отрицательной."
        )

        return EDIT_PLAN_AMOUNT

    operation_type = context.user_data["edit_plan_operation_type"]
    category = context.user_data["edit_plan_category"]

    today = datetime.now(MOSCOW_TZ).date()

    success = set_category_plan(
        today,
        operation_type,
        category,
        amount,
    )

    if not success:
        await update.message.reply_text(
            "Не удалось изменить план.\n"
            "Проверь, что лист текущего месяца существует."
        )

        return EDIT_PLAN_AMOUNT

    await update.message.reply_text(
        f"План категории «{category}» изменён: {amount} ₽.",
        reply_markup=planning_keyboard(),
    )

    context.user_data.clear()

    return PLANNING_MENU

async def edit_plan_amount_back(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Возвращает к выбору категории"""

    query = update.callback_query
    await query.answer()

    operation_type = context.user_data["edit_plan_operation_type"]

    categories = get_categories(operation_type)

    buttons = []

    for category in categories:
        buttons.append(
            [
                InlineKeyboardButton(
                    category,
                    callback_data=f"edit_category:{category}",
                )
            ]
        )

    buttons.append(
        [
            InlineKeyboardButton(
                "Назад",
                callback_data="edit_plan:back",
            )
        ]
    )

    await query.message.edit_text(
        "Выбери категорию:",
        reply_markup=InlineKeyboardMarkup(buttons),
    )

    return EDIT_PLAN_CATEGORY

def planning_keyboard():
    keyboard = [
        [
            InlineKeyboardButton(
                "Посмотреть планы",
                callback_data="planning:view",
            )
        ],
        [
            InlineKeyboardButton(
                "Настроить планы",
                callback_data="planning:setup",
            )
        ],
        [
            InlineKeyboardButton(
                "Прогноз расходов",
                callback_data="planning:forecast",
            )
        ],
        [
            InlineKeyboardButton(
                "Назад",
                callback_data="planning:back",
            )
        ],
    ]

    return InlineKeyboardMarkup(keyboard)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):    # async означает, что функция асинхронная
    """Запускает бота и показывает главное меню"""

    # Защита бота, если пользователь не разрешен
    if not is_allowed(update):
        await update.message.reply_text(
            "Ты не Тая, иди нахуй."
        )
        return

    # Очистка временных данных предыдущего диалога
    context.user_data.clear()

    # Дожидаемся завершения этой операции, но не блокируем всю асинхронную систему + прикрепляем главное меню
    await update.message.reply_text(
        "Это твои финансы\n\n"
        "Что хочешь сделать?",
        reply_markup=main_keyboard(),
    )


async def start_expense(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начинает добавление расхода"""

    if not is_allowed(update):
        return ConversationHandler.END

    context.user_data.clear()       # Стираем предыдущую операцию
    context.user_data["operation_type"] = "Расход"      # Бот записывает себе, какая операция будет

    return await show_categories(update, context)   # Функция не заканчивается, она передает управление дальше - выбор категории


async def start_income(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начинает добавление дохода"""

    if not is_allowed(update):
        return ConversationHandler.END

    context.user_data.clear()
    context.user_data["operation_type"] = "Доход"

    # Переходим также к этапу выбора категории, но уже с доходами
    return await show_categories(update, context)


async def show_categories(update, context):
    """Показывает категории"""

    # Получение ранее сохраненного типа операции
    operation_type = context.user_data["operation_type"]

    categories = get_categories(operation_type)     # Функция из google_sheets.py - получение категорий

    buttons = []    # Пустой список кнопок

    # Проходим по списку с шагом два, чтобы получить попарные категории
    for i in range(0, len(categories), 2):
        row = []

        for category in categories[i:i + 2]:    # Берем максимум две категории
            # Создаем одну inline-кнопку
            row.append(
                InlineKeyboardButton(
                    category,   # То, что видит пользователь (Я)
                    callback_data=f"category:{category}",   # То, что считывает бот для корректной обработки
                )
            )

        buttons.append(row)     # Добавление готовой строки кнопок в общий список строк

    keyboard = InlineKeyboardMarkup(buttons)       # Превращаем обычный список в объект ТГ-разметки

    # Выбираем текст в зависимости от типа операции
    text = (
        "Выбери статью расхода:"
        if operation_type == "Расход"
        else "Выбери статью дохода:"
    )

    if update.callback_query:
        # Если функция вызвана после нажатия inline-кнопки, то изменяем существующее сообщение с категориями
        await update.callback_query.edit_message_text(
            text,
            reply_markup=keyboard,
        )

        # Отправляем отдельное сообщение, чтобы заменить основную клавиатуру на кнопку отмены
        await update.callback_query.message.reply_text(
            "Можешь отменить, в целом 👌",
            reply_markup=cancel_keyboard(),
        )
    else:
        # Если функция вызвана после обычного смс, отправляем новое смс с категориями
        await update.message.reply_text(
            text,
            reply_markup=keyboard,
        )

        # Отправляем отдельное смс, чтобы заменить основную клавиатуру на внопку отмены
        await update.message.reply_text(
            "Можешь отменить, в целом 👌",
            reply_markup=cancel_keyboard(),
        )

    # Передаем состояние CATEGORY
    return CATEGORY

async def category_selected(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Сохраняет выбранную категорию и переводит диалог к выбору даты"""

    query = update.callback_query   # При нажатии inline-кнопки информация находится внутри callback_query

    # Сообщает ТГ, что нажатие кнопки обработано
    await query.answer()

    category = query.data.split(":", 1)[1]      # Берем второй элемент, то есть category: Продукты, берем Продукты

    context.user_data["category"] = category            # Сохраняем выбранную категорию во временных данных текущего диалога
    context.user_data.pop("rounding_amount", None)      # Удаляем старое значение округления

    # Создание кнопок выбора даты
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

    await query.message.delete()

    await query.message.reply_text(
        f"Категория: {category}\n\n"
        "Когда была операция?",
        reply_markup=keyboard,
    )

    # Следующий этап - DATE_SELECT
    return DATE_SELECT


async def date_selected(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Обрабатывает выбор даты через inline-кнопки"""

    query = update.callback_query
    await query.answer()

    value = query.data.split(":", 1)[1]     # Берет именно значение дня без ключа

    if value == "today":
        selected_date = datetime.now(MOSCOW_TZ).date()      # .date() отбрасывает время

        context.user_data["date"] = selected_date           # Сохранение даты

        await query.message.delete()

        await query.message.reply_text(
            f"Дата: {selected_date.strftime('%d.%m.%Y')}\n\n"
            "Введи сумму:"
        )

        # Переходим к выводу суммы
        return AMOUNT

    if value == "yesterday":
        # Сначала получаем сегодняшнюю дату, затем отнимаем день
        selected_date = (
                datetime.now(MOSCOW_TZ).date() - timedelta(days=1)
        )

        context.user_data["date"] = selected_date

        await query.message.delete()

        await query.message.reply_text(
            f"Дата: {selected_date.strftime('%d.%m.%Y')}\n\n"
            "Введи сумму:"
        )

        return AMOUNT

    # Если пользователь выбрал "Другая дата", то просим ввести дату вручную
    await query.message.delete()

    await query.message.reply_text(
        "Введи дату в формате ДД.ММ.ГГГГ.\n\n"
        "Например: 05.09.2026"
    )

    return DATE_SELECT


async def custom_date(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Принимает дату, введённую вручную"""

    text = update.message.text.strip()      # Получаем текст сообщения и удаляем пробелы в начале и в конце строки

    # Проверяем кнопку отмены
    if text == "❌ Отменить":
        return await cancel_operation(update, context)

    try:
        # Превращает строку в дату по шаблону
        selected_date = datetime.strptime(
            text,
            "%d.%m.%Y",
        ).date()
    # Обработка ошибок, если написали ерунду
    except ValueError:
        # Сообщаем пользователю об ошибке и остаемся в том же состоянии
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
    )

    return AMOUNT


async def amount_entered(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Принимает и проверяет сумму операции"""

    text = update.message.text.strip()

    if text == "❌ Отменить":
        return await cancel_operation(update, context)

    text = text.replace(" ", "").replace(",", ".")      # Превращаем число: "1 250,50" -> "1250,50" -> "1250.50"

    try:
        amount = Decimal(text)      # Превращает строку в точное десятичное число
    except InvalidOperation:
        # Если пользователь ввел что-то неккоретное, сообщаем об ошибке
        await update.message.reply_text(
            "Не получилось распознать сумму.\n"
            "Напиши, например: 850 или 850,50."
        )

        # Остаемся на этапе AMOUNT
        return AMOUNT

    # Проверка введенной суммы
    if amount <= 0:
        await update.message.reply_text(
            "Сумма должна быть больше нуля."
        )
        return AMOUNT

    context.user_data["amount"] = amount        # Сохраняем сумму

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
    """Принимает комментарий или позволяет его пропустить"""

    text = update.message.text.strip()

    if text == "❌ Отменить":
        return await cancel_operation(update, context)

    if text == "Пропустить":
        comment = ""        # Отсутствующий комментарий храним как пустую строку
    else:
        comment = text      # В ином случае сохраняем введеный текст

    context.user_data["comment"] = comment

    # Для расходов сначала спрашиваем про округление
    if context.user_data["operation_type"] == "Расход":
        # Заменяем клавиатуру с кнопками "Пропустить" и "Отменить"
        # на клавиатуру только с кнопкой "Отменить"
        await update.message.reply_text(
            "Принято.",
            reply_markup=cancel_keyboard(),
        )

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

    # Для дохода округление не используется,
    # поэтому сразу убираем обычную клавиатуру
    await update.message.reply_text(
        "Принято.",
        reply_markup=ReplyKeyboardRemove(),
    )

    return await show_confirmation(update, context)

async def show_confirmation(
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
) -> int:
    """Показывает пользователю данные операции перед сохранением"""

    # Получение данных из context.user_data
    operation_type = context.user_data["operation_type"]
    category = context.user_data["category"]
    selected_date = context.user_data["date"]
    amount = context.user_data["amount"]
    comment = context.user_data["comment"]

    comment_text = comment if comment else "—"      # Если комментария нет, пишем пользователю "—"

    # Создание списка строк будущего смс
    lines = [
        "Проверь операцию:",
        "",
        f"Тип: {operation_type}",
        f"Категория: {category}",
        f"Дата: {selected_date.strftime('%d.%m.%Y')}",
        f"Сумма: {amount} ₽",
    ]

    # .get() позволяет безопасно получить значение. Если ключа "rounding_amount" нет, используем 0
    rounding_amount = context.user_data.get(
        "rounding_amount",
        0,
    )

    if operation_type == "Расход":
        if rounding_amount > 0:
            # Превращаем значение в Decimal, чтобы не смешивать их с float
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

    # Создаем кнопки подтверждения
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

    text = "\n".join(lines)     # Соединение всех элементов списка строками переноса

    # Если подтверждение вызвано после inline-кнопки, то удаляем старое смс и отправляем новое
    if update.callback_query:
        await update.callback_query.message.delete()

        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text=text,
            reply_markup=keyboard,
        )
    else:
        # Иначе отправляем новое смс
        await update.message.reply_text(
            text,
            reply_markup=keyboard,
        )

    return CONFIRM

async def rounding_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Обрабатывает выбор пользователя округления покупки"""

    query = update.callback_query
    await query.answer()

    value = query.data.split(":", 1)[1]     # Берем значение без ключа

    if value == "yes":
        amount = context.user_data["amount"]

        # Сначала делим на 100, делимое округляем в большую сторону до целого, потом умножаем на 100
        rounded_amount = (
                (amount / Decimal("100")).to_integral_value(
                    rounding=ROUND_UP
                )
                * Decimal("100")
        )

        rounding_amount = rounded_amount - amount   # В капитал вносим только разницу

        context.user_data["rounding_amount"] = rounding_amount

    else:
        # Если пользователь отказался от округления, сохраняем нулевое значение
        context.user_data["rounding_amount"] = Decimal("0")

    # Небольшое техническое смс
    await query.message.reply_text(
        "Заебись 👍",
        reply_markup=ReplyKeyboardRemove(),
    )

    return await show_confirmation(update, context)

async def confirmation(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Обрабатывает подтверждение операции (кнопки "Сохранить", "Изменить", "Отменить")"""

    query = update.callback_query
    await query.answer()

    action = query.data.split(":", 1)[1]

    if action == "cancel":
        # Полностью очищаем временные данные
        context.user_data.clear()

        await query.edit_message_text(
            "Операция отменена."
        )

        await query.message.reply_text(
            "Что ещё?",
            reply_markup=main_keyboard(),
        )

        return ConversationHandler.END

    if action == "edit":
        # Убираем старое округление. Для повторной операции оно будет рассчитано заново
        context.user_data.pop("rounding_amount", None)

        # Возращаем пользователя к выбору категории
        return await show_categories(update, context)

    # Для сохранения операции переходим в google_sheets.py и передаем компоненты
    operation_id = add_operation(
        operation_type=context.user_data["operation_type"],
        category=context.user_data["category"],
        amount=context.user_data["amount"],
        date=context.user_data["date"],
        comment=context.user_data["comment"],
    )

    # Если округление не было сохранено, используем Decimal("0")
    rounding_amount = context.user_data.get(
        "rounding_amount",
        Decimal("0"),
    )

    # Если это расход и округление больше нуля, создается отдельная связанная операция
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
            linked_operation_id=operation_id,       # Связывает две записи, чтобы при удалении расхода, удалялось и округление
        )

    operation_type = context.user_data["operation_type"]
    amount = context.user_data["amount"]
    category = context.user_data["category"]
    operation_date = context.user_data["date"]

    warnings = []

    if operation_type == "Расход":
        new_expenses = defaultdict(Decimal)

        new_expenses[category] += amount

        if rounding_amount > 0:
            new_expenses["Капитал"] += rounding_amount

        warnings = get_expense_plan_warnings(
            operation_date,
            new_expenses,
        )

    # После сохранения даем возможность пользователю сразу отменить созданную операцию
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

    await query.message.delete()

    await query.message.reply_text(
        result_text,
        reply_markup=keyboard,
    )

    if warnings:
        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text="\n\n".join(warnings),
        )

    await query.message.reply_text(
        "Что ещё?",
        reply_markup=main_keyboard(),
    )

    # После завершения операции временные данные удаляются
    context.user_data.clear()

    # Закрываем ConversationHandler
    return ConversationHandler.END


async def cancel_operation(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Отменяет текущую незавершенную операцию"""

    # Удаление всех временных данных диалога
    context.user_data.clear()

    await update.message.reply_text(
        "Операция отменена.\n\n"
        "Что ещё?",
        reply_markup=main_keyboard(),
    )

    # Сообщаем, что диалог завершен
    return ConversationHandler.END


async def recent_operations(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает последние операции."""
    if not is_allowed(update):
        return

    # Получение последних 10 операций из Google Sheets
    operations = get_recent_operations(10)

    # Переворачиваем список
    operations.reverse()

    if not operations:
        await update.message.reply_text("Операций пока нет.")
        return

    await update.message.reply_text("Последние операции:")

    # Перебираем операции одну за другой
    for operation in operations:
        # Каждая операция приходит как список значений строки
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

        # Если есть комментарий, добавляем его в смс
        if comment:
            text += f"\nКомментарий: {comment}"

        # Для каждой операции создаем отдельную кнопку удаления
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

async def delete_operation_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Удаляет операцию, которую пользователь только что создал"""

    if not is_allowed(update):
        return

    query = update.callback_query
    await query.answer()

    # Получение ID операции из callback_data
    operation_id = query.data.split(":", 1)[1]

    # Передача удаления в google_sheets.py
    deleted_operation = delete_operation(operation_id)

    # Если операция не найдена (None)
    if deleted_operation is None:
        await query.edit_message_text(
            "Не удалось найти эту операцию."
        )
        return

    # Получение данных удаленной строки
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
    """Показывает подтверждение удаления операции"""

    if not is_allowed(update):
        return

    query = update.callback_query
    await query.answer()

    operation_id = query.data.split(":", 1)[1]

    # Создание 2-х кнопок: удалить и отмена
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

    # Меняем только клавиатуру существующего смс
    await query.edit_message_reply_markup(reply_markup=keyboard)

async def confirm_delete_operation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Удаляет выбранную операцию после подтверждения"""

    if not is_allowed(update):
        return

    query = update.callback_query
    await query.answer()

    operation_id = query.data.split(":", 1)[1]

    # Удаляем операцию через слой Google Sheets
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
    """Отменяет удаление операции"""

    if not is_allowed(update):
        return

    query = update.callback_query
    await query.answer()

    operation_id = query.data.split(":", 1)[1]

    # Возвращение обычной кнопки удаления
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🗑 Удалить",
                callback_data=f"delete_recent:{operation_id}",
            )
        ]
    ])

    await query.edit_message_reply_markup(reply_markup=keyboard)

async def plan_amount_back(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Возвращает к текущей категории."""

    query = update.callback_query
    await query.answer()

    return await show_next_plan_category(
        query.message,
        context,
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
                CallbackQueryHandler(
                    plan_amount_back,
                    pattern="^plan_amount:back$",
                ),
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

    # Обработчик кнопки delete_resent:*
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

# Если файл запущен напрямую, выполнить main(). Если bot.py будет импортирован в другой файл, main() автоматически запускаться не будет
if __name__ == "__main__":
    main()
