"""Тесты «Список покупок». Запуск из корня репозитория: python -m unittest discover -s tests -v"""
import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / 'src'
sys.path.insert(0, str(SRC))

from main import (  # noqa: E402
    InputError,
    convert_units,
    format_quantity,
    parse_quantity,
    parse_recipe,
    run,
)
from server import Handler  # noqa: E402

README_EXAMPLE = ['Борщ: свёкла 2 шт, капуста 300 г, мясо 500 г',
                  'Салат: помидор 2 шт, огурец 2 шт']


class QuantityTest(unittest.TestCase):
    def test_quantity_becomes_hundredths(self):
        for text, value in [('2', 200), ('0.5', 50), ('0,05', 5), ('0', 0), ('12.34', 1234)]:
            with self.subTest(text=text):
                self.assertEqual(parse_quantity(text), value)

    def test_quantity_format_round_trips(self):
        for hundredths, text in [(200, '2'), (50, '0.5'), (5, '0.05'),
                                 (125, '1.25'), (0, '0'), (10, '0.1')]:
            with self.subTest(hundredths=hundredths):
                self.assertEqual(format_quantity(hundredths), text)

    def test_quantity_rejects_bad_input(self):
        for bad in ['abc', '-2', '2.555', '1234567', '', '  ']:
            with self.subTest(text=bad):
                with self.assertRaises(InputError):
                    parse_quantity(bad)


class ParseTest(unittest.TestCase):
    def test_recipe_items(self):
        name, items = parse_recipe('Борщ: свёкла 2 шт, капуста 300 г')
        self.assertEqual(name, 'Борщ')
        self.assertEqual(items, [('свёкла', 200, 'шт'), ('капуста', 30000, 'г')])

    def test_multiword_ingredient(self):
        _, items = parse_recipe('Соус: оливковое масло 200 мл')
        self.assertEqual(items, [('оливковое масло', 20000, 'мл')])

    def test_no_space_before_unit(self):
        _, items = parse_recipe('Борщ: капуста 300г')
        self.assertEqual(items, [('капуста', 30000, 'г')])

    def test_rejects_bad_recipe(self):
        for bad in ['Борщ свёкла 2 шт', ': свёкла 2 шт', 'Борщ:', 'Борщ: свёкла две шт', 'Борщ: свёкла 2 кгс']:
            with self.subTest(text=bad):
                with self.assertRaises(InputError):
                    parse_recipe(bad)


class CoreTest(unittest.TestCase):
    def test_readme_example(self):
        self.assertEqual(
            run(README_EXAMPLE),
            (0, 'Блюд: 2, позиций в списке: 5\n'
                '  капуста: 300 г\n'
                '  мясо: 500 г\n'
                '  огурец: 2 шт\n'
                '  помидор: 2 шт\n'
                '  свёкла: 2 шт'))

    def test_same_ingredient_same_unit_sums(self):
        code, text = run(['Смузи: банан 2 шт, молоко 200 мл',
                          'Каша: банан 1 шт, молоко 100 мл'])
        self.assertEqual(code, 0)
        self.assertIn('  банан: 3 шт', text)
        self.assertIn('  молоко: 300 мл', text)
        self.assertIn('позиций в списке: 2', text)

    def test_same_ingredient_different_units_stay_separate(self):
        code, text = run(['А: свёкла 2 шт', 'Б: свёкла 300 г'])
        self.assertEqual(code, 0)
        self.assertIn('  свёкла: 2 шт', text)
        self.assertIn('  свёкла: 300 г', text)

    def test_case_insensitive_merge(self):
        code, text = run(['А: Свёкла 2 шт', 'Б: свёкла 1 шт'])
        self.assertEqual(code, 0)
        self.assertIn('  свёкла: 3 шт', text)
        self.assertIn('позиций в списке: 1', text)

    def test_decimal_quantities_do_not_lose_precision(self):
        code, text = run(['А: масло 0.1 л', 'Б: масло 0.2 л'])
        self.assertEqual(code, 0)
        self.assertIn('  масло: 0.3 л', text)

    def test_empty_input_returns_error(self):
        code, text = run([])
        self.assertEqual(code, 1)
        self.assertIn('хотя бы один рецепт', text)


class ConvertTest(unittest.TestCase):
    def test_convert_kg_to_g(self):
        qty, unit = convert_units(50000, 'кг', 'г')
        self.assertEqual(unit, 'г')
        self.assertEqual(qty, 50000000)  # 500.00 кг = 500000 г = 50000000 сотых г

    def test_convert_g_to_kg(self):
        qty, unit = convert_units(150000, 'г', 'кг')
        self.assertEqual(unit, 'кг')
        self.assertEqual(qty, 150)  # 1500.00 г = 15 кг = 1500 сотых кг? нет: 150000 сотых г = 1500 г = 15 кг = 1500 сотых кг

    def test_convert_l_to_ml(self):
        qty, unit = convert_units(250000, 'л', 'мл')
        self.assertEqual(unit, 'мл')
        self.assertEqual(qty, 250000000)  # 2500.00 л = 2500000 мл = 250000000 сотых мл

    def test_convert_same_unit_noop(self):
        qty, unit = convert_units(100, 'шт', 'шт')
        self.assertEqual(qty, 100)
        self.assertEqual(unit, 'шт')

    def test_convert_incompatible_units_returns_none(self):
        self.assertIsNone(convert_units(100, 'г', 'мл'))
        self.assertIsNone(convert_units(100, 'шт', 'кг'))

    def test_merge_with_convert_sums_kg_and_g(self):
        code, text = run(['А: мука 1 кг', 'Б: мука 500 г'], convert=True)
        self.assertEqual(code, 0)
        self.assertIn('  мука: 1500 г', text)

    def test_merge_with_convert_sums_l_and_ml(self):
        code, text = run(['А: молоко 1 л', 'Б: молоко 500 мл'], convert=True)
        self.assertEqual(code, 0)
        self.assertIn('  молоко: 1500 мл', text)

    def test_merge_without_convert_keeps_units_separate(self):
        code, text = run(['А: мука 1 кг', 'Б: мука 500 г'], convert=False)
        self.assertEqual(code, 0)
        self.assertIn('  мука: 1 кг', text)
        self.assertIn('  мука: 500 г', text)


class BadInputTest(unittest.TestCase):
    CASES = [
        ([], 'нужен хотя бы один рецепт'),
        (['Борщ свёкла 2 шт'], 'нужно «Название: ингредиенты через запятую»'),
        ([': свёкла 2 шт'], 'нужно «Название: ингредиенты через запятую»'),
        (['Борщ:'], 'нужно «Название: ингредиенты через запятую»'),
        (['Борщ: свёкла две шт'], 'нужно «ингредиент количество единица»'),
        (['Борщ: свёкла -2 шт'], 'нужно «ингредиент количество единица»'),
        (['Борщ: свёкла 2.555 шт'], 'больше двух знаков после запятой'),
        (['Борщ: свёкла 1234567 шт'], 'слишком большое количество'),
        (['Борщ: свёкла 2 кгс'], 'нужно «ингредиент количество единица»'),
    ]

    def test_message_and_exit_code_1(self):
        for entries, message in self.CASES:
            with self.subTest(entries=entries):
                code, text = run(entries)
                self.assertEqual(code, 1)
                self.assertIn(message, text)


class ServerTest(unittest.TestCase):
    """Интеграционные тесты: поднимаем настоящий HTTP-сервер на свободном порту."""

    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def request(self, path, data=None, raw=None):
        url = f'http://127.0.0.1:{self.port}{path}'
        body = raw if raw is not None else (None if data is None else json.dumps(data).encode('utf-8'))
        req = urllib.request.Request(
            url, data=body,
            method='POST' if (data is not None or raw is not None) else 'GET',
            headers={'Content-Type': 'application/json'} if body else {})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.read(), r.headers.get('Content-Type', '')
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers.get('Content-Type', '')

    def test_root_serves_html(self):
        status, body, content_type = self.request('/')
        self.assertEqual(status, 200)
        self.assertIn('text/html', content_type)
        self.assertIn('Список покупок', body.decode('utf-8'))

    def test_api_split_ok(self):
        status, body, content_type = self.request('/api/split', {'recipes': README_EXAMPLE})
        self.assertEqual(status, 200)
        self.assertIn('application/json', content_type)
        data = json.loads(body.decode('utf-8'))
        self.assertIn('свёкла: 2 шт', data['result'])
        self.assertIn('капуста: 300 г', data['result'])

    def test_api_split_with_convert(self):
        status, body, _ = self.request('/api/split', {'recipes': ['А: мука 1 кг', 'Б: мука 500 г'], 'convert': True})
        self.assertEqual(status, 200)
        data = json.loads(body.decode('utf-8'))
        self.assertIn('мука: 1500 г', data['result'])

    def test_api_split_bad_input_returns_400(self):
        status, body, _ = self.request('/api/split', {'recipes': ['Борщ: свёкла две шт']})
        self.assertEqual(status, 400)
        error = json.loads(body.decode('utf-8'))['error']
        self.assertIn('ингредиент количество единица', error)
        self.assertFalse(error.startswith('Ошибка: '))

    def test_api_validate_ok(self):
        status, body, _ = self.request('/api/validate', {'recipes': ['Борщ: свёкла 2 шт']})
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body.decode('utf-8'))['ok'])

    def test_api_validate_bad(self):
        status, body, _ = self.request('/api/validate', {'recipes': ['Борщ свёкла 2 шт']})
        self.assertEqual(status, 200)
        self.assertFalse(json.loads(body.decode('utf-8'))['ok'])

    def test_api_split_malformed_json(self):
        status, body, _ = self.request('/api/split', raw=b'not json at all')
        self.assertEqual(status, 400)
        self.assertIn('JSON', json.loads(body.decode('utf-8'))['error'])

    def test_api_split_missing_recipes_key(self):
        status, _, _ = self.request('/api/split', {'wrong': []})
        self.assertEqual(status, 400)

    def test_unknown_path_404(self):
        status, _, _ = self.request('/nope')
        self.assertEqual(status, 404)

    def test_json_is_utf8_readable(self):
        _, body, _ = self.request('/api/split', {'recipes': README_EXAMPLE})
        self.assertIn('свёкла'.encode('utf-8'), body)

    def test_api_export_returns_txt(self):
        status, body, content_type = self.request('/api/export', {'recipes': README_EXAMPLE})
        self.assertEqual(status, 200)
        self.assertIn('text/plain', content_type)
        self.assertIn('Блюд: 2', body.decode('utf-8'))


if __name__ == '__main__':
    unittest.main()
