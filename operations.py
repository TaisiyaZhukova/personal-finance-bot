"""
Сценарий работы с финансовыми операциями.

Здесь находятся функции добавления расходов и доходов,
подтверждения, отмены, просмотра последних операций
и удаления операций.
"""

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_UP

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from telegram.ext import (
    ConversationHandler,
    ContextTypes,
)

from config import MOSCOW_TZ
from google_sheets import (
    get_categories,
    add_operation,
    get_recent_operations,
    delete_operation,
    get_all_operations,
    get_category_plans,
)
from keyboards import (
    cancel_keyboard,
    main_keyboard,
    impulsive_keyboard,
    impulsive_reason_keyboard,
)
from states import (
    CATEGORY,
    DATE_SELECT,
    AMOUNT,
    COMMENT,
    ROUNDING,
    CONFIRM,
    PLAN_AMOUNT,
    IMPULSIVE,
    IMPULSIVE_REASON,
)
from utils import (
    is_allowed,
    format_money,
    make_progress_bar,
)

from impulsivity import is_impulsive_category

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

    # Для расходов проверяем, нужно ли спрашивать про импульсивность
    if context.user_data["operation_type"] == "Расход":
        if is_impulsive_category(context.user_data["category"]):
            await update.message.reply_text(
                "Покупка была импульсивной?",
                reply_markup=impulsive_keyboard(),
            )

            return IMPULSIVE

        # Для категорий, где анализ импульсивности не нужен,
        # сразу переходим к округлению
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

async def impulsive_selected(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Обрабатывает ответ о том, была ли покупка импульсивной."""

    text = update.message.text.strip()

    if text == "❌ Отменить":
        return await cancel_operation(update, context)

    if text == "Нет":
        context.user_data["impulsive"] = False
        context.user_data["impulsive_reason"] = ""

    elif text == "Да":
        context.user_data["impulsive"] = True

        await update.message.reply_text(
            "Почему произошла покупка?",
            reply_markup=impulsive_reason_keyboard(),
        )

        return IMPULSIVE_REASON

    else:
        return IMPULSIVE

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

async def impulsive_reason_selected(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Сохраняет причину импульсивной покупки."""

    text = update.message.text.strip()

    if text == "❌ Отменить":
        return await cancel_operation(update, context)

    context.user_data["impulsive_reason"] = text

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

async def show_confirmation(
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
) -> int:
    """Показывает пользователю данные операции перед сохранением."""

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
    """Обрабатывает выбор пользователя при округлении покупки."""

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

async def confirmation(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Обрабатывает подтверждение операции."""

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

        # Возвращаем пользователя к выбору категории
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
    """Отменяет текущую незавершённую операцию."""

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
