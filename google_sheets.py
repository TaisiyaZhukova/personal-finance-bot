import os

import gspread
from dotenv import load_dotenv
from google.oauth2.service_account import Credentials
from decimal import Decimal, InvalidOperation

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


def add_operation(operation_type, category, amount, date, comment):
    """Добавляет новую операцию в таблицу."""

    operation_id = get_next_id()

    row = [
        operation_id,
        date.strftime("%d.%m.%Y"),
        operation_type,
        category,
        float(amount),
        comment,
    ]

    operations_sheet.append_row(
        row,
        value_input_option="USER_ENTERED",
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
    """Удаляет операцию по её ID."""

    values = operations_sheet.get_all_values()

    if len(values) <= 1:
        return None

    for row_number, row in enumerate(values[1:], start=2):
        if row and row[0] == str(operation_id):
            deleted_operation = row
            operations_sheet.delete_rows(row_number)
            return deleted_operation

    return None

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
