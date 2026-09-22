"""
Логика анализа импульсивных покупок
"""

from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation

from google_sheets import get_all_operations

IMPULSIVE_CATEGORIES = {
    "Благотворительность",
    "Продукты",
    "Кафе, рестики, доставка",
    "Такси, проезд, самокат",
    "Развлечение/отдых",
    "Одежда/аксессуары",
    "Спорт",
    "Обучение/тренинги",
    "Красота/здоровье",
    "Массаж",
    "Подписки",
    "Подарки",
    "Кузя",
    "Всякие штучки в квартиру",
    "Хобби",
    "Всякая всячина",
}


IMPULSIVE_REASONS = [
    "Захотелось вкусненького",
    "Хотелось себя порадовать",
    "Стресс/плохое настроение",
    "Усталость",
    "Скука",
    "За компанию",
    "Реклама/акция",
    "Спонтанно понравилось",
    "Не смогла отказаться",
    "Другое",
]


def is_impulsive_category(category):
    """Проверяет, нужно ли спрашивать об импульсивности."""

    return category in IMPULSIVE_CATEGORIES

def get_impulsive_operations(
    start_date,
    end_date,
):
    """Возвращает импульсивные расходы за указанный период."""

    operations = get_all_operations()
    impulsive_operations = []

    for row in operations:
        if len(row) < 8:
            continue

        if row[2] != "Расход":
            continue

        if row[7] != "Да":
            continue

        try:
            operation_date = datetime.strptime(
                row[1],
                "%d.%m.%Y",
            ).date()

            amount = Decimal(
                str(row[4]).replace(",", ".").replace(" ", "")
            )

        except (ValueError, InvalidOperation):
            continue

        if not start_date <= operation_date <= end_date:
            continue

        impulsive_operations.append(
            {
                "date": operation_date,
                "category": row[3],
                "amount": amount,
                "reason": row[8] if len(row) >= 9 else "",
            }
        )

    return impulsive_operations


def get_impulsivity_summary(
    start_date,
    end_date,
):
    """Считает основные показатели импульсивности за период."""

    operations = get_impulsive_operations(
        start_date,
        end_date,
    )

    total_count = len(operations)

    total_amount = sum(
        (
            operation["amount"]
            for operation in operations
        ),
        Decimal("0"),
    )

    categories = defaultdict(
        lambda: {
            "count": 0,
            "amount": Decimal("0"),
        }
    )

    reasons = Counter()

    for operation in operations:
        category = operation["category"]
        reason = operation["reason"]

        categories[category]["count"] += 1
        categories[category]["amount"] += operation["amount"]

        if reason:
            reasons[reason] += 1

    return {
        "count": total_count,
        "amount": total_amount,
        "categories": categories,
        "reasons": reasons,
    }


def get_impulsive_expenses(
    start_date,
    end_date,
):
    """Считает все расходы за период для расчета доли импульсивности."""

    operations = get_all_operations()
    total_expenses = Decimal("0")

    for row in operations:
        if len(row) < 6:
            continue

        if row[2] != "Расход":
            continue

        try:
            operation_date = datetime.strptime(
                row[1],
                "%d.%m.%Y",
            ).date()

            amount = Decimal(
                str(row[4]).replace(",", ".").replace(" ", "")
            )

        except (ValueError, InvalidOperation):
            continue

        if not start_date <= operation_date <= end_date:
            continue

        total_expenses += amount

    return total_expenses