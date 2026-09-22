from datetime import datetime  # Для преобразования строки с датой в объект даты
from decimal import Decimal, InvalidOperation  # Для точных денежных вычислений

import gspread  # Библиотека для работы с Google Sheets
from google.oauth2.service_account import Credentials  # Для создания учетных данных Google

from config import (
    GOOGLE_CREDENTIALS_FILE,
    SPREADSHEET_ID,
)

# SCOPES определяет разрешения, которые нужны приложению при работе с Google API
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
]

# Создание учетных данных Google на основе файла сервисного аккаунта
credentials = Credentials.from_service_account_file(
    GOOGLE_CREDENTIALS_FILE,
    scopes=SCOPES,
)

# Диапазоны Google Sheets
CATEGORY_RANGE = "A7:A11"
EXPENSE_CATEGORY_RANGE = "A16:A38"
DATE_RANGE = "E5:AI5"
BALANCE_DATE_RANGE = "E14:AI14"

# Подключаемся к Google Sheets и открываем нужную таблицу
client = gspread.authorize(credentials)
spreadsheet = client.open_by_key(SPREADSHEET_ID)

operations_sheet = spreadsheet.worksheet("Операции")
template_sheet = spreadsheet.worksheet("Шаблон")

# Список названий месяцев: Январь = 1, ..., Декабрь = 12
MONTH_NAMES = [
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


# Работа с месячными листами
def get_month_data(month_date):
    """Получает доходы и расходы с месячного листа."""

    month_sheet = get_month_sheet(month_date)

    if month_sheet is None:
        return None

    income_categories = month_sheet.get("A7:A11")
    income_values = month_sheet.get("C7:C11")

    expense_categories = month_sheet.get("A16:A38")
    expense_values = month_sheet.get("C16:C38")

    income = {}
    expenses = {}

    for index, row in enumerate(income_categories):
        if not row or not row[0].strip():
            continue

        category = row[0].strip()
        value = income_values[index][0] if index < len(income_values) and income_values[index] else "0"

        try:
            income[category] = Decimal(
                str(value).replace(" ", "").replace(",", ".")
            )
        except InvalidOperation:
            income[category] = Decimal("0")

    for index, row in enumerate(expense_categories):
        if not row or not row[0].strip():
            continue

        category = row[0].strip()
        value = expense_values[index][0] if index < len(expense_values) and expense_values[index] else "0"

        try:
            expenses[category] = Decimal(
                str(value).replace(" ", "").replace(",", ".")
            )
        except InvalidOperation:
            expenses[category] = Decimal("0")

    return {
        "income": income,
        "expenses": expenses,
    }

def get_month_sheet_name(operation_date):
    """Возвращает название листа месяца по дате операции."""

    # Если operation_date.month = 9, берем MONTH_NAMES[8] = "Сентябрь"
    month_name = MONTH_NAMES[operation_date.month - 1]
    year = str(operation_date.year)[-2:]

    return f"{month_name} {year}"


def get_month_sheet(month_date):
    """Возвращает месячный лист по указанной дате."""

    sheet_name = get_month_sheet_name(month_date)

    try:
        return spreadsheet.worksheet(sheet_name)
    except gspread.WorksheetNotFound:
        return None


# Работа с категориями

def get_categories(operation_type):
    """Получает категории доходов или расходов из листа Шаблон."""

    # Для разных типов операций используются разные диапазоны
    if operation_type == "Расход":
        values = template_sheet.get(EXPENSE_CATEGORY_RANGE)
    else:
        values = template_sheet.get(CATEGORY_RANGE)

    categories = []

    for row in values:
        # Добавляем только непустые категории
        if row and row[0].strip():
            categories.append(row[0].strip())

    return categories


# Работа с планами

def get_plan_cell(month_date, operation_type, category):
    """Находит ячейку плана выбранной категории."""

    month_sheet = get_month_sheet(month_date)

    if month_sheet is None:
        return None, None

    if operation_type == "Доход":
        category_range = CATEGORY_RANGE
        first_row = 7
    else:
        category_range = EXPENSE_CATEGORY_RANGE
        first_row = 16

    values = month_sheet.get(category_range)

    for index, row in enumerate(values):
        if row and row[0].strip() == category:
            row_number = first_row + index
            return month_sheet, f"B{row_number}"

    return None, None


def get_category_plans(month_date, operation_type):
    """Получает все планы категорий одним запросом."""

    month_sheet = get_month_sheet(month_date)

    if month_sheet is None:
        return {}

    if operation_type == "Доход":
        data = month_sheet.get("A7:B11")
    else:
        data = month_sheet.get("A16:B38")

    plans = {}

    for row in data:
        if not row:
            continue

        category = row[0].strip()

        if not category:
            continue

        if len(row) > 1 and row[1]:
            try:
                amount = Decimal(
                    row[1].replace(" ", "").replace(",", ".")
                )
            except InvalidOperation:
                amount = Decimal("0")
        else:
            amount = Decimal("0")

        plans[category] = amount

    return plans


def get_category_plan(month_date, operation_type, category):
    """Получает план выбранной категории."""

    month_sheet, cell = get_plan_cell(
        month_date,
        operation_type,
        category,
    )

    if month_sheet is None or cell is None:
        return Decimal("0")

    value = month_sheet.acell(cell).value

    if not value:
        return Decimal("0")

    try:
        return Decimal(
            value.replace(" ", "").replace(",", ".")
        )
    except InvalidOperation:
        return Decimal("0")


def set_category_plan(
    month_date,
    operation_type,
    category,
    amount,
):
    """Записывает новый план категории."""

    month_sheet, cell = get_plan_cell(
        month_date,
        operation_type,
        category,
    )

    if month_sheet is None or cell is None:
        return False

    month_sheet.update(
        cell,
        [[str(amount)]],
        value_input_option="USER_ENTERED",
    )

    return True


# Работа с отдельными ячейками операций

def find_operation_cell(operation_date, operation_type, category):
    """Находит ячейку операции на соответствующем месячном листе."""

    month_sheet = get_month_sheet(operation_date)

    if month_sheet is None:
        return None, None

    # В таблице доходы и расходы находятся в разных диапазонах
    if operation_type == "Доход":
        category_range = CATEGORY_RANGE
        day_range = DATE_RANGE
        first_category_row = 7
    else:
        category_range = EXPENSE_CATEGORY_RANGE
        day_range = BALANCE_DATE_RANGE
        first_category_row = 16

    categories = month_sheet.get(category_range)

    category_row = None

    # Ищем строку нужной категории
    for index, row in enumerate(categories):
        if row and row[0].strip() == category:
            category_row = first_category_row + index
            break

    if category_row is None:
        return None, None

    # Получаем номера дней из строки таблицы
    days = month_sheet.get(day_range)

    if not days or not days[0]:
        return None, None

    day_number = operation_date.day
    day_column = None

    # Диапазон начинается со столбца E, то есть с номера 5
    for index, row in enumerate(days[0], start=5):
        if str(row).strip() == str(day_number):
            day_column = index
            break

    if day_column is None:
        return None, None

    # Преобразуем номер строки и столбца в адрес ячейки, например P20
    cell = gspread.utils.rowcol_to_a1(
        category_row,
        day_column,
    )

    return month_sheet, cell


def update_operation_note(
    operation_date,
    operation_type,
    category,
):
    """Обновляет заметку у ячейки операции."""

    # Находим лист и конкретную ячейку
    month_sheet, cell = find_operation_cell(
        operation_date,
        operation_type,
        category,
    )

    if month_sheet is None or cell is None:
        return

    # Получаем все строки листа Операции
    rows = operations_sheet.get_all_values()

    comments = []

    # Пропускаем строку с заголовками
    for row in rows[1:]:
        if len(row) < 6:
            continue

        date_value = row[1]
        type_value = row[2]
        category_value = row[3]
        amount = row[4]
        comment = row[5]

        # Берем операции только нужной даты, типа и категории с непустым комментарием
        if (
            date_value == operation_date.strftime("%d.%m.%Y")
            and type_value == operation_type
            and category_value == category
            and comment.strip()
        ):
            comments.append(
                f"{amount} ₽ — {comment.strip()}"
            )

    note = "\n".join(comments)

    # Записываем заметку в нужную ячейку
    month_sheet.update_note(cell, note)


# Работа с операциями

def get_next_id():
    """Возвращает следующий свободный ID операции."""

    values = operations_sheet.col_values(1)

    # Если кроме заголовка ничего нет, начинаем с ID 1
    if len(values) <= 1:
        return 1

    ids = []

    # Пропускаем заголовок
    for value in values[1:]:
        try:
            ids.append(int(value))
        except ValueError:
            # Некорректные значения ID пропускаем
            pass

    return max(ids, default=0) + 1


def add_operation(
    operation_type,
    category,
    amount,
    date,
    comment,
    linked_operation_id=None,
    impulsive=False,
    impulsive_reason="",
):
    """Добавляет новую операцию в таблицу."""

    # Получаем новый ID
    operation_id = get_next_id()

    # Создаем новую строку таблицы
    row = [
        operation_id,
        date.strftime("%d.%m.%Y"),
        operation_type,
        category,
        float(amount),
        comment,
        linked_operation_id or "",
        "Да" if impulsive else "Нет",
        impulsive_reason,
    ]

    # Добавляем строку в конец листа
    operations_sheet.append_row(
        row,
        value_input_option="USER_ENTERED",
    )

    # Обновляем заметку соответствующей ячейки на месячном листе
    update_operation_note(
        date,
        operation_type,
        category,
    )

    return operation_id


def get_all_operations():
    """Возвращает все операции без заголовков."""

    values = operations_sheet.get_all_values()

    # Если операций нет, возвращаем пустой список
    if len(values) <= 1:
        return []

    return values[1:]


def get_recent_operations(limit=10):
    """Возвращает последние операции."""

    values = operations_sheet.get_all_values()

    if len(values) <= 1:
        return []

    rows = values[1:]
    rows.reverse()

    return rows[:limit]


def delete_operation(operation_id):
    """Удаляет операцию и связанное с ней округление."""

    rows = operations_sheet.get_all_values()

    target_row = None
    target_row_index = None
    linked_operation_id = None

    # Ищем нужную операцию, начиная со 2-й строки
    for row_index, row in enumerate(rows[1:], start=2):
        if not row:
            continue

        if str(row[0]) == str(operation_id):
            target_row = row
            target_row_index = row_index

            # Если есть связанная операция, запоминаем ее ID
            if len(row) >= 7:
                linked_operation_id = row[6] or None

            break

    # Если операция не найдена, возвращаем None
    if target_row is None:
        return None

    # Преобразуем дату строки обратно в объект date
    operation_date = datetime.strptime(
        target_row[1],
        "%d.%m.%Y",
    ).date()

    operation_type = target_row[2]
    category = target_row[3]

    # Удаляем строку основной операции
    operations_sheet.delete_rows(target_row_index)

    # Обновляем заметку после удаления
    update_operation_note(
        operation_date,
        operation_type,
        category,
    )

    # Если удаляем основную операцию, ищем ее связанное округление
    if linked_operation_id is None:
        linked_operation_id = str(operation_id)

    rows_after_delete = operations_sheet.get_all_values()
    rounding_to_delete = None

    for row_index, row in enumerate(
        rows_after_delete[1:],
        start=2,
    ):
        # У связанной операции должен быть седьмой столбец
        if len(row) < 7:
            continue

        if str(row[6]) == str(linked_operation_id):
            rounding_to_delete = (
                row_index,
                row,
            )
            break

    if rounding_to_delete is not None:
        rounding_row_index, rounding_row = rounding_to_delete

        rounding_date = datetime.strptime(
            rounding_row[1],
            "%d.%m.%Y",
        ).date()

        rounding_type = rounding_row[2]
        rounding_category = rounding_row[3]

        operations_sheet.delete_rows(rounding_row_index)

        # Обновляем заметку после удаления округления
        update_operation_note(
            rounding_date,
            rounding_type,
            rounding_category,
        )

    return target_row


# Работа с балансами

def get_previous_balance(month_date):
    """Получает остаток прошлого месяца из B1 нужного месячного листа."""

    month_sheet = get_month_sheet(month_date)

    if month_sheet is None:
        return Decimal("0")

    value = month_sheet.acell("B1").value

    if not value:
        return Decimal("0")

    try:
        return Decimal(
            value.replace(" ", "").replace(",", ".")
        )
    except InvalidOperation:
        return Decimal("0")


def get_current_balance(month_date):
    """Получает текущий остаток из B2 нужного месячного листа."""

    month_sheet = get_month_sheet(month_date)

    if month_sheet is None:
        return Decimal("0")

    value = month_sheet.acell("B2").value

    if not value:
        return Decimal("0")

    try:
        return Decimal(
            value.replace(" ", "").replace(",", ".")
        )
    except InvalidOperation:
        return Decimal("0")
