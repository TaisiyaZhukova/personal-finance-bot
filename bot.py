import os                                                   # Стандартный модуль Python для взаимодействия с ОС, используется для чтения переменных окружения
from datetime import timedelta, datetime                    # Работает с промежутком времени, время и дата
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
)

"""
Функции, которые отвечают за работу с Google Sheets
bot.py не знает, как именно устроена таблица, поэтому он только вызывает функции, которые исполняются в файле google_sheets.py
"""
from google_sheets import (
    get_categories,             # Получение категории
    add_operation,              # Добавление операции
    get_recent_operations,      # Получение операции
    delete_operation,           # Удаление операции
    get_all_operations,         # Получение всех операций
    get_previous_balance,       # Получение предыдущего баланса
    get_current_balance,        # Получение текущего баланса
)

MOSCOW_TZ = ZoneInfo("Europe/Moscow")   # Определение часового пояса Москвы, важно для облачного сервиса, так как на нем может быть другой часовой пояс

load_dotenv()   # Загружаем переменные из .env

# Получаем секретные и конфигурационные значения из переменных окружения
BOT_TOKEN = os.getenv("BOT_TOKEN")
ALLOWED_USER_ID = int(os.getenv("ALLOWED_USER_ID"))
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET")

CATEGORY, DATE_SELECT, AMOUNT, COMMENT, ROUNDING, CONFIRM = range(6)    # Категория, дата операции, сумма, комментарий, округление, подтверждение становятся цифрами

# Буквально создать функцию, которая получает update и возвращает True или False
def is_allowed(update: Update) -> bool:
    """Проверяет, что ботом пользуется разрешённый пользователь"""

    user = update.effective_user    # Получение пользователя, который зашел в бота и начал диалог

    return user is not None and user.id == ALLOWED_USER_ID      # Проверка на существование пользователя и на совпадение ID


def main_keyboard():
    """Создает и возвращает главное меню"""

    # Каждый внутренний список - это отдельная строка клавиатуры
    keyboard = [
        ["➖ Расход", "💰 Доход"],
        ["📊 Статистика", "📋 Последние операции"],
    ]

    # Создаем объект клавиатуры ТГ
    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
    )


def cancel_keyboard():
    """Создание клавиатуры с кнопкой отмены"""

    return ReplyKeyboardMarkup(
        [["❌ Отменить"]],
        resize_keyboard=True,
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):    # async означает, что функция асинхронная
    """Запускает бота и показывает главное меню"""

    # Защита бота, если пользователь не разрешен, ничего не делаем
    if not is_allowed(update):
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

    await query.edit_message_text(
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

        await query.edit_message_text(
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

        await query.edit_message_text(
            f"Дата: {selected_date.strftime('%d.%m.%Y')}\n\n"
            "Введи сумму:"
        )

        return AMOUNT

    # Если пользователь выбрал "Другая дата", то просим ввести дату вручную
    await query.edit_message_text(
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
