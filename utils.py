"""
Вспомогательные функции проекта

Здесь находятся небольшие функции общего назначения,
которые используются в разных разделах бота
"""

from telegram import Update

from config import ALLOWED_USER_ID

def is_allowed(update: Update) -> bool:
    """Проверяет, что ботом пользуется разрешённый пользователь."""

    user = update.effective_user    # Получение пользователя, который зашел в бота и начал диалог

    # Пользователь должен существовать и иметь разрешённый ID.
    return user is not None and user.id == ALLOWED_USER_ID

def format_money(amount):
    """Форматирует денежную сумму для отображения."""

    return f"{amount:,.2f}".replace(",", " ").replace(".", ",")

def format_amount(amount):
    """Форматирует денежную сумму."""

    return (
        f"{amount:,.2f}"
        .replace(",", " ")
        .replace(".", ",")
        + " ₽"
    )

def format_percent(percent):
    """Форматирует процентное изменение."""

    if percent is None:
        return "новое"

    if percent > 0:
        return f"↑ {percent:.1f}%"

    if percent < 0:
        return f"↓ {abs(percent):.1f}%"

    return "без изменений"


def format_difference(value, percent):
    """Форматирует изменение суммы и процента."""

    if value > 0:
        sign = "↑"
    elif value < 0:
        sign = "↓"
    else:
        return "без изменений"

    amount = format_amount(abs(value))

    if percent is None:
        return f"{sign} {amount} (новое)"

    return f"{sign} {amount} ({abs(percent):.1f}%)"

def format_category_change(category, difference, percent):
    """Форматирует изменение категории."""

    if difference > 0:
        arrow = "↑"
    elif difference < 0:
        arrow = "↓"
    else:
        arrow = "→"

    if percent is None:
        percent_text = "новое"
    else:
        percent_text = f"{abs(percent):.1f}%"

    return (
        f"{arrow} {category} — "
        f"{format_amount(abs(difference))} "
        f"({percent_text})"
    )

def make_progress_bar(percent, length=20):
    """Создает визуальную шкалу выполнения плана."""

    filled = min(int(percent / 100 * length), length)
    empty = length - filled

    return "█" * filled + "░" * empty