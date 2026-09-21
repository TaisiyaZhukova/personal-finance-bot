import os       # Стандартный модуль Python для взаимодействия с ОС

import gspread                                              # Библиотека для работы с Google Sheets
from dotenv import load_dotenv                              # Для переменных окружения из .env
from google.oauth2.service_account import Credentials       # Для создания учетных данных сервисного аккаунта Google
from decimal import Decimal, InvalidOperation               # Для точных денежных вычислений, для обработки некорректных значений
from datetime import datetime                               # Для преобразования строки с датой в объект даты

# Загружаем переменные из файла .env
load_dotenv()

# SCOPES определяет разрешения, которые нужны приложению при работе с Google API
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",     # spreadsheets означает разрешение работать с Google Sheets
]

credentials_file = os.getenv("GOOGLE_CREDENTIALS_FILE")     # Путь к json-файлу сервисного аккаунта из переменной окружения
spreadsheet_id = os.getenv("SPREADSHEET_ID")                # ID Google-таблицы

# Создание учетных данных Google на основе файла сервисного аккаунта
credentials = Credentials.from_service_account_file(
    credentials_file,
    scopes=SCOPES,
)

client = gspread.authorize(credentials)             # Создается клиент Google Sheets
spreadsheet = client.open_by_key(spreadsheet_id)    # Открытие таблицы по ее ID

operations_sheet = spreadsheet.worksheet("Операции")    # Получение листа Операции
template_sheet = spreadsheet.worksheet("Шаблон")        # Получение листа Шаблон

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


def get_month_sheet_name(operation_date):
    """Возвращает название листа месяца по дате операции"""

    month_name = MONTH_NAMES[operation_date.month - 1]      # Если operation_date.month = 9 -> 9-1 = 8 -> MONTH_NAMES[8] = "Сентябрь"
    year = str(operation_date.year)[-2:]                    # Получение двух последних цифр года

    return f"{month_name} {year}"   # Получение название листа

def get_month_sheet(month_date):
    """Возвращает месячный лист по указанной дате"""

    sheet_name = get_month_sheet_name(month_date)

    try:
        return spreadsheet.worksheet(sheet_name)
    except gspread.WorksheetNotFound:
        return None

def find_operation_cell(operation_date, operation_type, category):
    """Находит ячейку операции на соответствующем месячном листе"""

    # Получаем нужный месячный лист
    month_sheet = get_month_sheet(operation_date)

    # Если такого листа нет, возвращаем два значения None
    if month_sheet is None:
        return None, None

    # В таблице расходы и доходы находятся в разных диапазонах
    if operation_type == "Доход":
        # Категории доходов
        category_range = "A7:A11"
        # Дни месяца
        day_range = "E5:AI5"
    else:
        # Категории расходов
        category_range = "A16:A38"
        # Дни месяца
        day_range = "E14:AI14"

    # Получаем значения категорий через Google Sheets
    categories = month_sheet.get(category_range)

    # Пока строка категории неизвестна
    category_row = None

    # enumerate() позволяет одновременно получить index - номер элемента и row - сам элемент
    for index, row in enumerate(categories, start=1):
        # Проверяем, существует ли строка и совпадает ли ее значение без пробелов с нужной категорией
        if row and row[0].strip() == category:
            # Для доходов категории начинаются с 7 строки
            if operation_type == "Доход":
                category_row = 6 + index
            # Для расходов категории начинаются с 16 строки
            else:
                category_row = 15 + index

            # Категория найдена - дальше искать не надо
            break

    # Если категория не найдена, сообщаем об этом
    if category_row is None:
        return None, None

    # Получение номеров дней из строки таблица
    days = month_sheet.get(day_range)

    day_number = operation_date.day

    # Пока столбец неизвестен
    day_column = None

    # days[0] - первая строка полученного диапазона, start=5 означает, что мы считаем первый столбец диапазона столбцом E (5)
    for index, row in enumerate(days[0], start=5):
        # Сравниваем номер дня с содержимым ячейки
        if str(row).strip() == str(day_number):
            day_column = index
            break

    # Если день не найден, возвращаем None
    if day_column is None:
        return None, None

    # Преобразование строки и столбца в привычное обозначение в таблице (например строка 20, столбец 16 -> P20)
    cell = gspread.utils.rowcol_to_a1(
        category_row,
        day_column,
    )

    # Возвращаем объект листа и адрес ячейки
    return month_sheet, cell

def update_operation_note(
    operation_date,
    operation_type,
    category,
):
    """Обновляет заметку у ячейки операции"""

    # Находим лист и конкретную ячейку
    month_sheet, cell = find_operation_cell(
        operation_date,
        operation_type,
        category,
    )

    # Если нужный лист или ячейка не найдены, ничего не делаем
    if month_sheet is None or cell is None:
        return

    # Получаем все строки листа "Операции"
    rows = operations_sheet.get_all_values()

    # Здесь собираем комментарии для заметки конкретной ячейки
    comments = []

    # Пропускаем первую строку с заголовками
    for row in rows[1:]:

        # Защита от слишком короткой строки
        if len(row) < 6:
            continue

        date_value = row[1]
        type_value = row[2]
        category_value = row[3]
        amount = row[4]
        comment = row[5]

        # Берем только операции, которые относятся к нужной дате, типу и категории, и у которых есть комментарий
        if (
                date_value == operation_date.strftime("%d.%m.%Y")
                and type_value == operation_type
                and category_value == category
                and comment.strip()
        ):
            # Формируем строку вида: "850 Р - продукты домой"
            comments.append(
                f"{amount} ₽ — {comment.strip()}"
            )

    # Объединяем комментарии через перенос строки
    note = "\n".join(comments)

    month_sheet.update_note(cell, note)     # Записываем получившийся текст в заметку нужной ячейки

def get_categories(operation_type):
    """Получает категории доходов или расходов из листа Шаблон"""

    # В зависимости от типа операции выбираем нужным диапазон
    if operation_type == "Расход":
        values = template_sheet.get("A16:A38")
    else:
        values = template_sheet.get("A7:A11")

    # Пока список категорий пустой
    categories = []

    # Перебираем строки из Google Sheets
    for row in values:
        # Если строка существует и ячейка не пустая, добавляем категорию
        if row and row[0].strip():
            categories.append(row[0].strip())

    # Возвращаем готовый список категорий
    return categories

def get_plan_cell(month_date, operation_type, category):
    """Находит ячейку плана выбранной категории"""

    month_sheet = get_month_sheet(month_date)

    if month_sheet is None:
        return None, None

    if operation_type == "Доход":
        category_range = "A7:A11"
        first_row = 7
    else:
        category_range = "A16:A38"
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
    """Получает план выбранной категории"""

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
    """Записывает новый план категории"""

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

def get_total_plan(month_date, operation_type):
    """Получает общий план доходов или расходов за месяц"""

    month_sheet = get_month_sheet(month_date)

    if month_sheet is None:
        return Decimal("0")

    cell = "B6" if operation_type == "Доход" else "B15"

    value = month_sheet.acell(cell).value

    if not value:
        return Decimal("0")

    try:
        return Decimal(
            value.replace(" ", "").replace(",", ".")
        )
    except InvalidOperation:
        return Decimal("0")

def get_next_id():
    """Возвращает следующий свободный ID операции"""

    values = operations_sheet.col_values(1)     # Получение первого столбца

    # Если кроме заголовков ничего нет, то ID будет 1
    if len(values) <= 1:
        return 1

    # Здесь храним корректные ID
    ids = []

    # Пропускаем заголовок
    for value in values[1:]:
        try:
            ids.append(int(value))      # Превращение строк в целые числа
        except ValueError:

            # Если значение не число, то пропускаем его
            pass

    return max(ids, default=0) + 1      # Берет максимальный ID и прибавляет 1


def add_operation(
    operation_type,
    category,
    amount,
    date,
    comment,
    linked_operation_id=None,
):
    """Добавляет новую операцию в таблицу"""

    # Получение нового уникального ID
    operation_id = get_next_id()

    # Создание списка значений, который станет новой строкой таблицы
    row = [
        operation_id,
        date.strftime("%d.%m.%Y"),      # Преобразовывает дату в строку
        operation_type,
        category,
        float(amount),                  # В таблицу отправляем обычный float
        comment,
        linked_operation_id or "",      # Если связанного ID нет, записываем пустую строку
    ]

    # Добавление строки в конец листа
    operations_sheet.append_row(
        row,
        value_input_option="USER_ENTERED",
    )

    # После добавления обновляем заметку соответствующей ячейки на месячном листе
    update_operation_note(
        date,
        operation_type,
        category,
    )

    # Возвращение ID операции обратно в bot.py
    return operation_id


def get_recent_operations(limit=10):
    """Возвращает последние операции"""

    values = operations_sheet.get_all_values()      # Получение всего листа

    # Если кроме заголовков ничего нет, возвращаем пустой список
    if len(values) <= 1:
        return []

    rows = values[1:]       # Убираем заголовки
    rows.reverse()          # Переворачиваем: последние операции показываются первыми

    return rows[:limit]     # Берем только нужное количество операций


def delete_operation(operation_id):
    """Удаляет операцию и связанное с ней округление"""

    # Получаем все строки
    rows = operations_sheet.get_all_values()

    # Пока нужная строка не найдена
    target_row = None
    target_row_index = None

    # Здесь будет ID связанного округления
    linked_operation_id = None

    # Пропускаем заголовки, начинаем со 2-й строки
    for row_index, row in enumerate(rows[1:], start=2):
        if not row:
            continue

        # Сравниваем ID текущей строки с ID, который хотим удалить
        if str(row[0]) == str(operation_id):
            target_row = row
            target_row_index = row_index

            # Если существует седьмой столбец, получаем ID родительской операции
            if len(row) >= 7:
                linked_operation_id = row[6] or None

            # Нужная строка найдена
            break

    # Если ничего не нашли, возвращаем None
    if target_row is None:
        return None

    # Преобразование даты строки обратно в объект date
    operation_date = datetime.strptime(
        target_row[1],
        "%d.%m.%Y",
    ).date()

    operation_type = target_row[2]
    category = target_row[3]

    operations_sheet.delete_rows(target_row_index)      # Удаление строки с нужным ID

    # Обновляем заметку ячейки после удаления операции
    update_operation_note(
        operation_date,
        operation_type,
        category,
    )

    # Ищем округление, связанное с этой операцией
    if linked_operation_id is None:
        linked_operation_id = str(operation_id)

    # Получаем таблицу уже после удаления
    rows_after_delete = operations_sheet.get_all_values()

    # Пока связанное округление не найдено
    rounding_to_delete = None

    for row_index, row in enumerate(
        rows_after_delete[1:],
        start=2,
    ):
        # Если в строке нет столбца linked_operation_id, то пропускаем ее
        if len(row) < 7:
            continue

        if str(row[6]) == str(linked_operation_id):     # Если linked_operation_id = ID родительской операции
            rounding_to_delete = (
                row_index,
                row,
            )
            break

    # Если связанная операция найдена, удаляем ее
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

        # Обновляем заметку после удаления округления
        update_operation_note(
            rounding_date,
            rounding_type,
            rounding_category,
        )

    # Возвращаем удаленную основную строку
    return target_row

def get_previous_balance(month_date):
    """Получает остаток прошлого месяца из B1 нужного месячного листа"""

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
    """Получает текущий остаток из B2 нужного месячного листа"""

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



def get_all_operations():
    """Возвращает все операции без заголовков"""

    # Получение всего листа
    values = operations_sheet.get_all_values()

    # Если операций нет, возращение пустого списка
    if len(values) <= 1:
        return []

    # Убираем первую строку с заголовками
    return values[1:]
