"""Список покупок из рецептов: одинаковые ингредиенты в одной единице складываются.

Запуск (ядро отдельно от веба): python src/main.py "Борщ: свёкла 2 шт, капуста 300 г"
"""

import re
import sys

AMOUNT = r'[0-9]+(?:[.,][0-9]+)?'
ITEM = re.compile(rf'^(.+?)\s+({AMOUNT})\s*(г|кг|мл|л|шт)$')
RECIPE = re.compile(r'^([^:]+):\s*(.+)$')
QUANTITY = re.compile(rf'^({AMOUNT})$')
MAX_WHOLE_DIGITS = 6

BASE_UNIT = {'г': 'г', 'кг': 'г', 'мл': 'мл', 'л': 'мл', 'шт': 'шт'}
TO_BASE = {
    'г': 1,
    'кг': 1000,
    'мл': 1,
    'л': 1000,
    'шт': 1,
}


class InputError(ValueError):
    """Ошибка во входных данных: пользователь видит сообщение, а не стек."""


def parse_quantity(text):
    """'2' -> 200, '0.5' -> 50, '1,25' -> 125. Количество — сотые доли."""
    if not QUANTITY.fullmatch(text):
        raise InputError(f'«{text}» — количество должно быть числом, например 2 или 0.5')
    match = re.fullmatch(r'([0-9]+)(?:[.,]([0-9]+))?', text)
    whole, frac = match.groups(default='')
    if len(frac) > 2:
        raise InputError(f'«{text}» — больше двух знаков после запятой')
    if len(whole) > MAX_WHOLE_DIGITS:
        raise InputError(f'«{text}» — слишком большое количество')
    return int(whole) * 100 + int(frac.ljust(2, '0'))


def format_quantity(hundredths):
    """Обратное преобразование: 200 -> '2', 50 -> '0.5', 5 -> '0.05'."""
    whole, fraction = divmod(hundredths, 100)
    return f'{whole}' if fraction == 0 else f'{whole}.{fraction:02d}'.rstrip('0')


def convert_units(quantity_hundredths, from_unit, to_unit):
    """Пересчёт количества между единицами одной размерности."""
    if from_unit == to_unit:
        return quantity_hundredths, to_unit
    if from_unit not in TO_BASE or to_unit not in TO_BASE:
        return None
    if BASE_UNIT[from_unit] != BASE_UNIT[to_unit]:
        return None
    base = quantity_hundredths * TO_BASE[from_unit]
    new_qty = base / TO_BASE[to_unit]
    new_qty = round(new_qty)
    return new_qty, to_unit


def parse_item(text):
    """'свёкла 2 шт' -> ('свёкла', 200, 'шт')."""
    text = text.strip()
    match = ITEM.fullmatch(text)
    if not match:
        raise InputError(f'«{text}» — нужно «ингредиент количество единица», например «свёкла 2 шт»')
    ingredient, quantity_text, unit = match.groups()
    return ingredient.strip().lower(), parse_quantity(quantity_text), unit


def parse_recipe(text):
    """'Борщ: свёкла 2 шт, капуста 300 г' -> ('Борщ', [('свёкла', 200, 'шт'), …])."""
    text = text.strip()
    match = RECIPE.fullmatch(text)
    if not match:
        raise InputError(f'«{text}» — нужно «Название: ингредиенты через запятую»')
    name, items_text = match.groups()
    name = name.strip()
    if not name:
        raise InputError(f'«{text}» — пустое название блюда')
    items = [parse_item(part) for part in items_text.split(',') if part.strip()]
    if not items:
        raise InputError(f'«{text}» — нет ингредиентов')
    return name, items


def merge(recipes, convert=False):
    """[('Борщ', [...]), …] -> {(ингредиент, единица): количество сотыми}.

    Если convert=True — одинаковые ингредиенты в разных единицах одной размерности
    пересчитываются в одну (кг->г, л->мл) и складываются.
    """
    result = {}
    for _, items in recipes:
        for ingredient, quantity, unit in items:
            key = (ingredient, unit)
            result[key] = result.get(key, 0) + quantity

    if not convert:
        return result

    by_ingredient = {}
    for (ingredient, unit), qty in result.items():
        by_ingredient.setdefault(ingredient, []).append((qty, unit))

    merged = {}
    for ingredient, entries in by_ingredient.items():
        target = None
        for _, unit in entries:
            if unit == 'кг':
                target = 'г'
                break
            if unit == 'л':
                target = 'мл'
                break
        if target is None:
            target = entries[0][1]

        total = 0
        for qty, unit in entries:
            conv = convert_units(qty, unit, target)
            if conv is None:
                total += qty
            else:
                total += conv[0]
        merged[(ingredient, target)] = total

    return merged


def format_result(recipes, shopping):
    lines = [f'Блюд: {len(recipes)}, позиций в списке: {len(shopping)}']
    for (ingredient, unit), quantity in sorted(shopping.items()):
        lines.append(f'  {ingredient}: {format_quantity(quantity)} {unit}')
    return '\n'.join(lines)


def run(recipes_text, convert=False):
    """([запись, …], convert) -> (код выхода, текст)."""
    try:
        recipes = [parse_recipe(text) for text in recipes_text if text.strip()]
        if not recipes:
            raise InputError('нужен хотя бы один рецепт, например «Борщ: свёкла 2 шт, капуста 300 г»')
        return 0, format_result(recipes, merge(recipes, convert=convert))
    except InputError as error:
        return 1, f'Ошибка: {error}'


def use_utf8_output():
    """При выводе в файл или канал Windows берёт cp1251 и падает на кириллице."""
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding='utf-8')


def main():
    use_utf8_output()
    convert = '--convert' in sys.argv
    args = [a for a in sys.argv[1:] if a != '--convert']
    code, text = run(args, convert=convert)
    print(text, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == '__main__':
    sys.exit(main())
