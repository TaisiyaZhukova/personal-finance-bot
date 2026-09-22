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

    return f"{amount:,.2f}".replace(",", " ").replace(".", ",") + " ₽"

def make_progress_bar(percent, length=20):
    """Создает визуальную шкалу выполнения плана."""

    filled = min(int(percent / 100 * length), length)
    empty = length - filled

    return "█" * filled + "░" * empty