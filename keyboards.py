"""
Клавиатуры Telegram-бота

Здесь находятся функции, которые создают и возвращают
кнопки главного меню и отдельных разделов бота
"""

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
)

def cancel_only_keyboard():
    """Создает клавиатуру только с кнопкой отмены."""

    keyboard = [
        ["❌ Отменить"],
    ]

    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
    )

def impulsive_keyboard():
    """Создает клавиатуру для ответа об импульсивности."""

    keyboard = [
        ["Да", "Нет"],
    ]

    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def impulsive_reason_keyboard():
    """Создает клавиатуру с причинами импульсивной покупки."""

    keyboard = [
        ["Захотелось вкусненького"],
        ["Хотелось себя порадовать"],
        ["Стресс / плохое настроение"],
        ["Усталость"],
        ["Скука"],
        ["За компанию"],
        ["Реклама / акция"],
        ["Спонтанно понравилось"],
        ["Не смогла отказаться"],
        ["Другое"],
    ]

    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
        one_time_keyboard=True,
    )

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
        ["📈 Сравнение с прошлым месяцем"],
        ["🧠 Анализ импульсивности"],
        ["⬅️ Назад"],
    ]

    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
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

def planning_keyboard():
    """Создаёт меню планирования."""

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

def cancel_keyboard():
    """Создаёт клавиатуру с кнопкой отмены."""

    return ReplyKeyboardMarkup(
        [["❌ Отменить"]],
        resize_keyboard=True,
    )

def impulsive_keyboard():
    """Создает inline-клавиатуру для выбора импульсивности."""

    keyboard = [
        [
            InlineKeyboardButton(
                "Да",
                callback_data="impulsive:yes",
            ),
            InlineKeyboardButton(
                "Нет",
                callback_data="impulsive:no",
            ),
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


def impulsive_reason_keyboard():
    """Создает inline-клавиатуру с причинами импульсивной покупки."""

    reasons = [
        "Захотелось вкусненького",
        "Хотелось себя порадовать",
        "Стресс / плохое настроение",
        "Усталость",
        "Скука",
        "За компанию",
        "Реклама / акция",
        "Спонтанно понравилось",
        "Не смогла отказаться",
        "Другое",
    ]

    keyboard = [
        [
            InlineKeyboardButton(
                reason,
                callback_data=f"impulsive_reason:{index}",
            )
        ]
        for index, reason in enumerate(reasons)
    ]

    return InlineKeyboardMarkup(keyboard)