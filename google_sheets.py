import os

import gspread
from dotenv import load_dotenv
from google.oauth2.service_account import Credentials
from decimal import Decimal, InvalidOperation
from datetime import datetime

load_dotenv()

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
]

credentials_file = os.getenv("GOOGLE_CREDENTIALS_FILE")
spreadsheet_id = os.getenv("SPREADSHEET_ID")

credentials = Credentials.from_service_account_file(
    credentials_file,
    scopes=SCOPES,
)

client = gspread.authorize(credentials)
spreadsheet = client.open_by_key(spreadsheet_id)

operations_sheet = spreadsheet.worksheet("Операции")
template_sheet = spreadsheet.worksheet("Шаблон")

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


def get_month_sheet_name(operation_date):
    """Возвращает название листа месяца по дате операции."""

    month_name = MONTH_NAMES[operation_date.month - 1]
    year = str(operation_date.year)[-2:]

    return f"{month_name} {year}"


def find_operation_cell(operation_date, operation_type, category):
    """Находит ячейку операции на соответствующем месячном листе."""

    sheet_name = get_month_sheet_name(operation_date)

    try:
        month_sheet = spreadsheet.worksheet(sheet_name)
    except gspread.WorksheetNotFound:
        return None, None

    if operation_type == "Доход":
        category_range = "A7:A11"
        day_range = "E5:AI5"
    else:
        category_range = "A16:A38"
        day_range = "E14:AI14"

    categories = month_sheet.get(category_range)

    category_row = None

    for index, row in enumerate(categories, start=1):
        if row and row[0].strip() == category:
            if operation_type == "Доход":
                category_row = 6 + index
            else:
                category_row = 15 + index

            break

    if category_row is None:
        return None, None

    days = month_sheet.get(day_range)

    day_number = operation_date.day
    day_column = None

    for index, row in enumerate(days[0], start=5):
        if str(row).strip() == str(day_number):
            day_column = index
            break

    if day_column is None:
        return None, None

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

    month_sheet, cell = find_operation_cell(
        operation_date,
        operation_type,
        category,
    )

    if month_sheet is None or cell is None:
        return

    rows = operations_sheet.get_all_values()

    comments = []

    for row in rows[1:]:
        if len(row) < 6:
            continue

        date_value = row[1]
        type_value = row[2]
        category_value = row[3]
        amount = row[4]
        comment = row[5]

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

    month_sheet.update_note(cell, note)

def get_categories(operation_type):
    """Получает категории доходов или расходов из листа Шаблон."""

    if operation_type == "Расход":
        values = template_sheet.get("A16:A38")
    else:
        values = template_sheet.get("A7:A11")

    categories = []

    for row in values:
        if row and row[0].strip():
            categories.append(row[0].strip())

    return categories


def get_next_id():
    """Возвращает следующий ID операции."""

    values = operations_sheet.col_values(1)

    if len(values) <= 1:
        return 1

    ids = []

    for value in values[1:]:
        try:
            ids.append(int(value))
        except ValueError:
            pass

    return max(ids, default=0) + 1


def add_operation(
    operation_type,
    category,
    amount,
    date,
    comment,
    linked_operation_id=None,
):
    """Добавляет новую операцию в таблицу."""

    operation_id = get_next_id()

    row = [
        operation_id,
        date.strftime("%d.%m.%Y"),
        operation_type,
        category,
        float(amount),
        comment,
        linked_operation_id or "",
    ]

    operations_sheet.append_row(
        row,
        value_input_option="USER_ENTERED",
    )

    update_operation_note(
        date,
        operation_type,
        category,
    )

    return operation_id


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

    for row_index, row in enumerate(rows[1:], start=2):
        if not row:
            continue

        if str(row[0]) == str(operation_id):
            target_row = row
            target_row_index = row_index

            if len(row) >= 7:
                linked_operation_id = row[6] or None

            break

    if target_row is None:
        return None

    operation_date = datetime.strptime(
        target_row[1],
        "%d.%m.%Y",
    ).date()

    operation_type = target_row[2]
    category = target_row[3]

    operations_sheet.delete_rows(target_row_index)

    update_operation_note(
        operation_date,
        operation_type,
        category,
    )

    # Ищем округление, связанное с этой операцией.
    if linked_operation_id is None:
        linked_operation_id = str(operation_id)

    rows_after_delete = operations_sheet.get_all_values()

    rounding_to_delete = None

    for row_index, row in enumerate(
        rows_after_delete[1:],
        start=2,
    ):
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

        operations_sheet.delete_rows(
            rounding_row_index,
        )

        update_operation_note(
            rounding_date,
            rounding_type,
            rounding_category,
        )

    return target_row

def get_previous_balance():
    """Получает остаток прошлого месяца из листа Шаблон."""

    value = template_sheet.acell("B1").value

    if not value:
        return Decimal("0")

    try:
        return Decimal(
            value.replace(" ", "").replace(",", ".")
        )
    except InvalidOperation:
        return Decimal("0")

def get_current_balance():
    """Получает текущий остаток из ячейки B2 из листа Шаблон"""

    value = template_sheet.acell("B2").value

    if not value:
        return Decimal("0")

    try:
        return Decimal(
            value.replace(" ", "").replace(",", ".")
        )
    except InvalidOperation:
        return Decimal("0")



def get_all_operations():
    """Возвращает все операции без заголовка."""

    values = operations_sheet.get_all_values()

    if len(values) <= 1:
        return []

    return values[1:]
