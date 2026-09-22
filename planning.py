"""
Раздел планирования.

Здесь находятся просмотр выполнения планов, настройка
и изменение планов, прогноз расходов и навигация раздела.
"""

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import (
    ConversationHandler,
    ContextTypes,
)

from config import MOSCOW_TZ
from google_sheets import (
    get_categories,
    get_category_plan,
    set_category_plan,
    get_category_plans,
    get_all_operations,
)
from keyboards import (
    planning_keyboard,
    cancel_keyboard,
    main_keyboard,
)
from states import (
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

async def start_planning(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Открывает раздел планирования."""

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
    """Обрабатывает выбор группы планов."""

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
    """Обрабатывает действие с текущей категорией."""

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
    """Принимает и сохраняет сумму плана."""
    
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
    """Показывает категории для изменения одного плана."""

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
    """Возвращает к выбору группы планов."""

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
    """Сохраняет новый план одной категории."""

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
    """Возвращает к выбору категории."""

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
