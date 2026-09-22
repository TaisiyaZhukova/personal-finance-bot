"""
Состояния ConversationHandler

Каждая константа обозначает этап диалога,
в котором сейчас находится пользователь
"""


# Сценарий добавления расхода или дохода
CATEGORY, DATE_SELECT, AMOUNT, COMMENT, ROUNDING, CONFIRM = range(6)


# Сценарий планирования
PLANNING_MENU = 6
PLAN_TYPE = 7
PLAN_CATEGORY_ACTION = 8
PLAN_AMOUNT = 9
EDIT_PLAN_TYPE = 10
EDIT_PLAN_CATEGORY = 11
EDIT_PLAN_AMOUNT = 12
PLAN_VIEW_TYPE = 13
PLAN_SETUP = 14
PLAN_FORECAST = 15

# Сценарий анализа импульсивных покупок
IMPULSIVE = 16
IMPULSIVE_REASON = 17