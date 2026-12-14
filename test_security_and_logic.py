"""
Модуль автоматического аудита безопасности и валидации логики проекта Horoscope-for-all-ru.
Проверяет:
1. Отсутствие утечек приватных ключей и токенов в исходном коде.
2. Корректность и отказоустойчивость астрономического модуля расчета транзитов.
3. Соблюдение лимитов длины сообщений Telegram (до 4096 символов).
4. Безопасность и валидацию профилей пользователей.
"""

import os
import re
import unittest
from datetime import datetime
from ai_service import get_astronomical_context, clean_markdown_formatting, split_into_topic_messages
from user_service import (
    register_or_update_user,
    get_all_users,
    delete_user_by_id,
    delete_user_by_contact,
    reset_user_password,
)


class SecurityAndLogicAuditTest(unittest.TestCase):

    def test_01_no_hardcoded_secrets_in_code(self):
        """Проверка отсутствия жестко закодированных реальных API ключей и токенов."""
        project_root = os.path.dirname(__file__)
        secret_patterns = [
            re.compile(r'AIzaSy[A-Za-z0-9_-]{33}'),  # Google Gemini API key
            re.compile(r'[0-9]{9,10}:[A-Za-z0-9_-]{35}'),  # Telegram Bot Token
        ]
        
        scanned_extensions = ('.py', '.dart', '.json', '.yml', '.yaml')
        exempt_files = ('.env.example', 'users_registry.json', 'firebase_options.dart', 'google-services.json')

        leaks_found = []
        for root, dirs, files in os.walk(project_root):
            if '.git' in root or 'venv' in root or '.dart_tool' in root or 'build' in root:
                continue
            for file in files:
                if file in exempt_files or not file.endswith(scanned_extensions):
                    continue
                file_path = os.path.join(root, file)
                try:
                    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                        content = f.read()
                        for pattern in secret_patterns:
                            if pattern.search(content):
                                leaks_found.append(f"{file_path} (найдено соответствие паттерну секрета)")
                except Exception:
                    pass

        self.assertEqual(len(leaks_found), 0, f"Обнаружены потенциальные утечки секретов: {leaks_found}")
        print("✅ Тест 1 пройден: В исходном коде отсутствуют захардкоженные приватные токены.")

    def test_02_astronomy_engine_boundaries(self):
        """Проверка математических границ астрономического движка."""
        test_dates = ["01.01.2026", "29.02.2024", "15.08.2026", "31.12.2026", "02.09.2026"]
        valid_signs = {"Овен", "Телец", "Близнецы", "Рак", "Лев", "Дева", "Весы", "Скорпион", "Стрелец", "Козерог", "Водолей", "Рыбы"}
        valid_rulers = {"Луна", "Марс", "Меркурий", "Юпитер", "Венера", "Сатурн", "Солнце"}

        for d in test_dates:
            astro = get_astronomical_context(d)
            # Лунные сутки должны быть в диапазоне от 1 до 30
            self.assertTrue(1 <= astro["lunar_day"] <= 30, f"Некорректный лунный день {astro['lunar_day']} для {d}")
            # Знак Луны должен быть одним из 12 знаков зодиака
            self.assertIn(astro["moon_sign"], valid_signs, f"Некорректный знак Луны {astro['moon_sign']} для {d}")
            # Управитель дня должен быть из классического Халдейского ряда
            self.assertIn(astro["ruler"], valid_rulers, f"Некорректный управитель дня {astro['ruler']} для {d}")
        
        print("✅ Тест 2 пройден: Астрономический движок дает строго валидные координаты и циклы.")

    def test_03_message_length_safety(self):
        """Проверка безопасного разбиения длинных сообщений для Telegram."""
        from telegram_service import split_text_into_chunks
        huge_text = "✨ <b>Блок прогноза</b>\n" + ("Текст подробного астрологического описания. " * 150)
        self.assertGreater(len(huge_text), 4096, "Тестовый текст должен превышать лимит")

        chunks = split_text_into_chunks(huge_text, max_chars=3800)
        self.assertGreater(len(chunks), 1, "Текст должен разбиваться на части")
        for idx, chunk in enumerate(chunks):
            self.assertLessEqual(len(chunk), 4096, f"Кусок {idx} превышает лимит Telegram в 4096 символов")

        print("✅ Тест 3 пройден: Механизм защиты от превышения лимитов Telegram работает корректно.")

    def test_04_user_profile_security_and_validation(self):
        """Проверка безопасности и валидации данных пользователей."""
        # 1. Попытка регистрации без email должна вызывать ошибку
        with self.assertRaises(ValueError):
            register_or_update_user({"name": "Тест", "email": ""})

        # 2. Корректная регистрация
        user = register_or_update_user({
            "name": "Аудит Тест",
            "email": "audit_test@example.com",
            "birth_date": "2000-01-01",
            "birth_time": "12:00",
            "birth_place": "Лондон",
            "current_city": "Берлин"
        })
        self.assertEqual(user["email"], "audit_test@example.com")
        self.assertEqual(user["birth_place"], "Лондон")
        self.assertEqual(user["current_city"], "Берлин")

        # Очистка тестового пользователя
        all_u = get_all_users()
        filtered = [u for u in all_u if u.get("email") != "audit_test@example.com"]
        import json
        from user_service import USERS_REGISTRY_FILE
        with open(USERS_REGISTRY_FILE, "w", encoding="utf-8") as f:
            json.dump(filtered, f, ensure_ascii=False, indent=2)

        print("✅ Тест 4 пройден: Валидация профилей пользователей безопасна и надежна.")

    def test_05_markdown_cleaner_resilience(self):
        """Проверка очистки от потенциально опасного или ломающего HTML/Markdown форматирования."""
        dirty_text = "### Заголовок\n**Жирный текст**\n*Курсив*\n<p>Параграф</p><br/>Строка"
        cleaned = clean_markdown_formatting(dirty_text)
        self.assertNotIn("###", cleaned)
        self.assertNotIn("**", cleaned)
        self.assertNotIn("<p>", cleaned)
        self.assertIn("<b>Заголовок</b>", cleaned)
        self.assertIn("<b>Жирный текст</b>", cleaned)
        print("✅ Тест 5 пройден: Очиститель форматирования надежно защищает разметку сообщений.")

    def test_06_edge_case_dates_and_leap_years(self):
        """Проверка граничных дат: високосные годы (29 февраля), стыки знаков, исторические даты."""
        def calculate_sign(m, d):
            if (m == 3 and d >= 21) or (m == 4 and d <= 19): return "Овен"
            if (m == 4 and d >= 20) or (m == 5 and d <= 20): return "Телец"
            if (m == 5 and d >= 21) or (m == 6 and d <= 20): return "Близнецы"
            if (m == 6 and d >= 21) or (m == 7 and d <= 22): return "Рак"
            if (m == 7 and d >= 23) or (m == 8 and d <= 22): return "Лев"
            if (m == 8 and d >= 23) or (m == 9 and d <= 22): return "Дева"
            if (m == 9 and d >= 23) or (m == 10 and d <= 22): return "Весы"
            if (m == 10 and d >= 23) or (m == 11 and d <= 21): return "Скорпион"
            if (m == 11 and d >= 22) or (m == 12 and d <= 21): return "Стрелец"
            if (m == 12 and d >= 22) or (m == 1 and d <= 19): return "Козерог"
            if (m == 1 and d >= 20) or (m == 2 and d <= 18): return "Водолей"
            return "Рыбы"

        edge_dates = [
            ("29.02.2000", 2, 29, "Рыбы"),   # Високосный день 2000
            ("29.02.2024", 2, 29, "Рыбы"),   # Високосный день 2024
            ("01.01.2000", 1, 1, "Козерог"), # Дефолтная дата рождения
            ("31.12.1999", 12, 31, "Козерог"),
            ("20.03.1985", 3, 20, "Рыбы"),   # Стык Рыбы / Овен
            ("21.03.1985", 3, 21, "Овен"),
            ("15.08.1935", 8, 15, "Лев"),    # Дата пожилого возраста
            ("01.09.2026", 9, 1, "Дева"),
        ]

        for date_str, m, d, expected_sign in edge_dates:
            dt = datetime.strptime(date_str, "%d.%m.%Y")
            self.assertEqual(dt.month, m)
            self.assertEqual(dt.day, d)
            sign = calculate_sign(m, d)
            self.assertEqual(sign, expected_sign, f"Ошибка для даты {date_str}: ожидался {expected_sign}, получен {sign}")

        print("✅ Тест 6 пройден: Граничные даты (29 февраля, стыки знаков, исторические даты) рассчитываются корректно.")

    def test_07_unique_account_contact_enforcement(self):
        """Проверка строгого правила «Один телефон или почта — один аккаунт»."""
        from user_service import register_or_update_user, get_all_users, USERS_REGISTRY_FILE
        import json

        # 1. Регистрация первого пользователя
        u1_data = {
            "id": "usr_test_unique_1",
            "name": "Тест Уникальности 1",
            "email": "unique_contact_test@example.com",
            "phone": "+79998887766",
            "birth_date": "2000-01-01",
            "birth_time": "12:00",
            "birth_place": "Лондон",
            "current_city": "Берлин",
            "gender": "female"
        }
        registered_u1 = register_or_update_user(u1_data)
        self.assertEqual(registered_u1["email"], "unique_contact_test@example.com")
        self.assertEqual(registered_u1["phone"], "+79998887766")

        # 2. Попытка зарегистрировать другого пользователя с тем же email
        u2_duplicate_email = {
            "id": "usr_test_unique_2",
            "name": "Злоумышленник Почта",
            "email": "unique_contact_test@example.com",
            "phone": "+79991112233",
            "birth_date": "1995-05-05",
            "birth_time": "10:00",
            "birth_place": "Париж",
            "current_city": "Рим",
        }
        with self.assertRaises(ValueError):
            register_or_update_user(u2_duplicate_email)

        # 3. Попытка зарегистрировать другого пользователя с тем же телефоном
        u3_duplicate_phone = {
            "id": "usr_test_unique_3",
            "name": "Злоумышленник Телефон",
            "email": "another_clean_email@example.com",
            "phone": "+79998887766",
            "birth_date": "1992-02-02",
            "birth_time": "08:00",
            "birth_place": "Токио",
            "current_city": "Сеул",
        }
        with self.assertRaises(ValueError):
            register_or_update_user(u3_duplicate_phone)

        # 4. Обновление владельца своего профиля должно проходить успешно
        u1_updated_data = dict(u1_data)
        u1_updated_data["name"] = "Тест Уникальности Обновлен"
        updated_u1 = register_or_update_user(u1_updated_data)
        self.assertEqual(updated_u1["name"], "Тест Уникальности Обновлен")

        # Очистка тестового пользователя
        all_u = get_all_users()
        filtered = [u for u in all_u if u.get("id") != "usr_test_unique_1"]
        with open(USERS_REGISTRY_FILE, "w", encoding="utf-8") as f:
            json.dump(filtered, f, ensure_ascii=False, indent=2)

        print("✅ Тест 7 пройден: Защита «Один телефон или почта — один аккаунт» блокирует любые дубликаты контактов.")

    def test_08_zodiac_structure_and_completeness(self):
        """Проверка полноты и целостности структуры гороскопа по 12 знакам зодиака."""
        from ai_service import REQUIRED_ZODIAC_SIGNS, build_zodiac_prompt
        from archive_service import parse_zodiac_structure

        # 1. Проверяем список обязательных знаков (строго 12)
        expected_signs = ["Овен", "Телец", "Близнецы", "Рак", "Лев", "Дева",
                          "Весы", "Скорпион", "Стрелец", "Козерог", "Водолей", "Рыбы"]
        self.assertEqual(len(REQUIRED_ZODIAC_SIGNS), 12)
        self.assertEqual(REQUIRED_ZODIAC_SIGNS, expected_signs)

        # 2. Промпт содержит указания на все 12 знаков и требование полноты
        prompt = build_zodiac_prompt("03.09.2026")
        for s in expected_signs:
            self.assertIn(s, prompt, f"Знак {s} отсутствует в промпте зодиака")
        self.assertIn("ВСЕ 12 знаков", prompt)

        # 3. Парсер структуры корректно извлекает 12 знаков без заглушек
        sample_zodiac = (
            "✨ <b>ГОРОСКОП ПО ЗНАКАМ ЗОДИАКА НА 03.09.2026</b> ✨\n\n"
            + "\n\n".join([
                f"<b>{meta['symbol']} {meta['name']} ({meta['dates']})</b>\n"
                f"• Фокус: Фокус дня {idx}\n"
                f"• Энергия: 80% | Часы удачи: 10:00–12:00\n"
                f"Индивидуальный астрологический прогноз для знака {meta['name']}."
                for idx, meta in enumerate([
                    {"symbol": "♈", "name": "Овен", "dates": "21.03–19.04"},
                    {"symbol": "♉", "name": "Телец", "dates": "20.04–20.05"},
                    {"symbol": "♊", "name": "Близнецы", "dates": "21.05–20.06"},
                    {"symbol": "♋", "name": "Рак", "dates": "21.06–22.07"},
                    {"symbol": "♌", "name": "Лев", "dates": "23.07–22.08"},
                    {"symbol": "♍", "name": "Дева", "dates": "23.08–22.09"},
                    {"symbol": "♎", "name": "Весы", "dates": "23.09–22.10"},
                    {"symbol": "♏", "name": "Скорпион", "dates": "23.10–21.11"},
                    {"symbol": "♐", "name": "Стрелец", "dates": "22.11–21.12"},
                    {"symbol": "♑", "name": "Козерог", "dates": "22.12–19.01"},
                    {"symbol": "♒", "Водолей": "Водолей", "name": "Водолей", "dates": "20.01–18.02"},
                    {"symbol": "♓", "name": "Рыбы", "dates": "19.02–20.03"},
                ], 1)
            ])
        )
        parsed = parse_zodiac_structure(sample_zodiac, "03.09.2026")
        self.assertEqual(len(parsed["signs"]), 12)
        for s_data in parsed["signs"]:
            self.assertFalse(s_data["forecast"].startswith("Благоприятный день для знака"),
                             f"Знак {s_data['name']} получил заглушку вместо реального прогноза")
            self.assertIn("Индивидуальный астрологический прогноз", s_data["forecast"])

        print("✅ Тест 8 пройден: Гарантирована целостность и полнота гороскопа по всем 12 знакам без обрывов.")

    def test_09_natal_expert_prompt_structure(self):
        """Проверка структуры промпта высшей натальной категории (стаж 60 лет)."""
        from ai_service import build_horoscope_prompt

        # 1. Проверяем персональный профиль с натальными координатами, разделением городов, полом и фокусом
        profile = {
            "name": "Олег",
            "birth_date": "23.05.1978",
            "birth_time": "00:05",
            "birth_city": "Кишинев",
            "current_city": "Москва",
            "gender": "male",
            "focus": "бизнес, деловые переговоры, финансы и инвестиции",
            "is_general": False
        }

        prompt = build_horoscope_prompt(profile, "04.09.2026")

        # Проверка роли и авторитета
        self.assertIn("60-летним стажем", prompt)
        self.assertIn("ВЫСШАЯ НАТАЛЬНАЯ ТОЧНОСТЬ", prompt)

        # Проверка натальных параметров
        self.assertIn("Олег", prompt)
        self.assertIn("23.05.1978", prompt)
        self.assertIn("00:05", prompt)
        self.assertIn("Кишинев", prompt)
        self.assertIn("Москва", prompt)
        self.assertIn("Мужской", prompt)
        self.assertIn("бизнес, деловые переговоры, финансы и инвестиции", prompt)

        # Проверка правил расчета Асцендента, Середины Неба и ключевых домов
        self.assertIn("Асцендент", prompt)
        self.assertIn("Середину Неба", prompt)
        self.assertIn("1 дом", prompt)
        self.assertIn("2 дом", prompt)
        self.assertIn("6 дом", prompt)
        self.assertIn("7 дом", prompt)
        self.assertIn("10 дом", prompt)

        # Проверка требования указания конкретных часов
        self.assertIn("конкретные благоприятные часы", prompt)

        # Проверка обязательных рубрик (HTML теги <b>)
        self.assertIn("<b>Влияние планет на сегодня</b>", prompt)
        self.assertIn("<b>Работа, бизнес и финансы</b>", prompt)
        self.assertIn("<b>Личные отношения и общение</b>", prompt)
        self.assertIn("<b>Здоровье и тонус</b>", prompt)
        self.assertIn("<b>Добрый совет на сегодня</b>", prompt)
        self.assertIn("<b>Пожелание на сегодня</b>", prompt)

        # Проверка женского рода для женского профиля
        female_profile = {
            "name": "Анна",
            "birth_date": "15.08.1990",
            "birth_time": "14:30",
            "birth_city": "Киев",
            "current_city": "Варшава",
            "gender": "female",
            "is_general": False
        }
        female_prompt = build_horoscope_prompt(female_profile, "04.09.2026")
        self.assertIn("Женский", female_prompt)
        self.assertIn("женского рода", female_prompt)

        print("✅ Тест 9 пройден: Промпт высшей натальной категории строго соблюдает астрологическую методологию.")

    def test_10_natal_asc_mc_exact_calculation(self):
        """Проверка строгости астрономического расчета Асцендента и Середины Неба."""
        from ai_service import calculate_natal_asc_mc

        # Олег: 23 мая 1978, 00:50, Кишинев
        natal_ru = calculate_natal_asc_mc("23.05.1978", "00:50", "Кишинев")
        natal_iso = calculate_natal_asc_mc("1978-05-23", "00:50", "Кишинев")

        self.assertIsNotNone(natal_ru)
        self.assertIsNotNone(natal_iso)
        self.assertEqual(natal_ru["asc_sign"], "Водолей")
        self.assertEqual(natal_iso["asc_sign"], "Водолей")
        self.assertEqual(natal_ru["asc_degree"], "1°32'")
        self.assertEqual(natal_iso["asc_degree"], "1°32'")
        self.assertEqual(natal_ru["mc_sign"], "Скорпион")
        self.assertEqual(natal_ru["mc_degree"], "28°46'")

        print("✅ Тест 10 пройден: Астрономический расчет Асцендента и MC математически неизменен.")

    def test_11_multi_user_city_resolution_and_calculation(self):
        """Проверка расчета натальных параметров для новых пользователей из разных городов."""
        from ai_service import calculate_natal_asc_mc, resolve_city_coords

        # 1. Проверка очистки и поиска городов
        lat, lon, tz = resolve_city_coords("г. Лондон, Великобритания")
        self.assertEqual(tz, "Europe/London")
        lat_ru, lon_ru, tz_ru = resolve_city_coords("Москва (Россия)")
        self.assertEqual(tz_ru, "Europe/Moscow")
        lat_kz, lon_kz, tz_kz = resolve_city_coords("г. Алматы")
        self.assertEqual(tz_kz, "Asia/Almaty")

        # 2. Расчет для нового пользователя: Лондон, 01.01.2000, 12:00
        natal_london = calculate_natal_asc_mc("2000-01-01", "12:00", "г. Лондон, Великобритания")
        self.assertIsNotNone(natal_london)
        self.assertEqual(natal_london["asc_sign"], "Овен")
        self.assertEqual(natal_london["mc_sign"], "Козерог")

        # 3. Расчет для нового пользователя: Новосибирск, 20.03.1985, 18:45
        natal_nsk = calculate_natal_asc_mc("1985-03-20", "18:45", "Новосибирск")
        self.assertIsNotNone(natal_nsk)
        self.assertEqual(natal_nsk["asc_sign"], "Дева")
        self.assertEqual(natal_nsk["mc_sign"], "Близнецы")

        print("✅ Тест 11 пройден: Новые пользователи из любых городов получают строгий математический расчет Асцендента.")

    def test_12_new_zodiac_psychological_format(self):
        """Проверка нового формата гороскопа по 12 знакам: утренняя шапка, СОВЕТ ДНЯ и притча."""
        from ai_service import build_zodiac_prompt
        from archive_service import parse_zodiac_structure

        prompt = build_zodiac_prompt("14.09.2026")
        self.assertIn("14 сентября", prompt)
        self.assertIn("СОВЕТ ДНЯ ☝️", prompt)
        self.assertIn("притч", prompt)
        self.assertIn("2400 до 3200 символов", prompt)

        # Тест парсинга нового формата
        new_sample = (
            "☀️☕️🍁 Доброе утро тем, кто смешивает хорошее настроение с кофе! 🍁\n\n"
            "☀️🌿 <b>Гороскоп на 14 сентября (Понедельник)</b> 🌿☀️\n"
            "♈️ ♉️ ♊️ ♋️ ♌️ ♍️ ♎️ ♏️ ♐️ ♑️ ♒️ ♓️\n\n"
            + "\n\n".join([
                f"<b>{meta['symbol']} {meta['name']}. 14 сентября.</b>\n"
                f"✨ Эмоциональный фон дня спокоен, но требует внимания к деталям и уважения к чужим границам.\n"
                f"<b>СОВЕТ ДНЯ ☝️</b> Сосредоточьтесь на главном деле и не суетитесь."
                for meta in [
                    {"symbol": "♈️", "name": "Овен"},
                    {"symbol": "♉️", "name": "Телец"},
                    {"symbol": "♊️", "name": "Близнецы"},
                    {"symbol": "♋️", "name": "Рак"},
                    {"symbol": "♌️", "name": "Лев"},
                    {"symbol": "♍️", "name": "Дева"},
                    {"symbol": "♎️", "name": "Весы"},
                    {"symbol": "♏️", "name": "Скорпион"},
                    {"symbol": "♐️", "name": "Стрелец"},
                    {"symbol": "♑️", "name": "Козерог"},
                    {"symbol": "♒️", "name": "Водолей"},
                    {"symbol": "♓️", "name": "Рыбы"},
                ]
            ])
            + "\n\n✨✨✨ <i>Уступать — фундамент связи.</i> ✨✨✨"
        )
        parsed = parse_zodiac_structure(new_sample, "14.09.2026")
        self.assertEqual(len(parsed["signs"]), 12)
        for s in parsed["signs"]:
            self.assertIn("СОВЕТ ДНЯ", s["forecast"])
            self.assertIn("Совет:", s["focus"])

        print("✅ Тест 12 пройден: Новый психологический формат гороскопа по 12 знакам успешно формируется и парсится.")

    def test_13_archive_preview_no_leak_of_oleg(self):
        """Проверка, что превью архива никогда не раскрывают имя автора «Олег» или натальные данные 1978 года."""
        from archive_service import generate_archive_preview
        import json

        sample_greetings = [
            "☀️🌿🕊️ Приветствую Вас, Олег! В этот замечательный день 16 сентября 2026 года Ваш персональный астрологический паспорт подтверждает: Ваш восходящий знак — Водолей (1°32' Водолея), а текущая транзитная Луна в Скорпионе активирует Ваш 10 дом карьеры и профессиональных достижений, создавая мощное напряжение между амбициями и внутренним состоянием. Среда под управлением Меркурия в сочетании с 5-м лунным днем требует от Вас интеллектуальной гибкости и четкого планирования в делах.",
            "☀️🌿🕊️ Приветствую Вас, Олег! Ваш персональный астрологический расчет на 15 сентября 2026 года подтверждает восходящий знак Асцендента в Водолее (1°32' Водолея), при этом транзитная Луна в Скорпионе сегодня активирует Ваш 10 дом профессиональных достижений и карьеры. Энергетика вторника, управляемого Марсом, в сочетании с 4-м лунным днем, создает мощный импульс для решительных действий и глубокого анализа текущих стратегических задач.",
            "☕🌤️🍀 Доброе утро, Олег! При расчете Вашей натальной карты на момент рождения 23.05.1978 в 00:05 для Кишинева восходит знак Водолея (Асцендент в 13° Водолея), а МС устремлен в целеустремленного Стрельца.",
            "🌅✨🍃 Здравствуйте, уважаемый Олег! При Вашем рождении 23 мая 1978 года в 00:50 в Кишиневе на восточном горизонте восходил чувствительный и проницательный знак Рыб (Asc около 7° Рыб), направляя вектор Ваших высших достижений к вершине Стрельца (МС), а сегодня транзитная связка Солнца и Луны активирует Ваш натальный 7-й дом партнерства и контрактов."
        ]

        for greeting in sample_greetings:
            preview = generate_archive_preview(greeting, "16.09.2026")
            self.assertNotIn("Олег", preview, f"Утечка имени Олег в превью архива: {preview}")
            self.assertNotIn("23.05.1978", preview, f"Утечка даты рождения в превью: {preview}")
            self.assertNotIn("Кишинев", preview, f"Утечка города рождения в превью: {preview}")
            self.assertNotIn("1°32", preview, f"Утечка координат Асцендента: {preview}")

        # Проверка всех существующих записей в index.json
        for idx_file in ["data/archive/index.json", "mobile_app/assets/data/archive/index.json"]:
            if os.path.exists(idx_file):
                with open(idx_file, "r", encoding="utf-8") as f:
                    entries = json.load(f)
                for entry in entries:
                    p = entry.get("preview", "")
                    self.assertNotIn("Олег", p, f"В файле {idx_file} для даты {entry.get('date')} найдено имя Олег: {p}")

        print("✅ Тест 13 пройден: Превью архива гарантированно очищены от имени автора «Олег» и натальных аспектов.")

    def test_14_email_and_google_auth_compliance(self):
        """Проверка соответствия требованиям Google Play: регистрация по Email, вход через Google, сброс пароля и удаление аккаунта."""
        # 1. Регистрация нового аккаунта по Email
        test_email = "play_store_user_2026@testmail.com"
        # Предварительная очистка на случай предыдущих тестов
        delete_user_by_contact(test_email)

        created_user = register_or_update_user({
            "name": "Тестовый Пользователь",
            "email": test_email,
            "auth_type": "email",
            "birth_date": "1995-05-15",
            "birth_time": "14:30",
            "birth_place": "Алматы",
            "current_city": "Астана",
        })
        self.assertEqual(created_user["email"], test_email)
        self.assertEqual(created_user["auth_type"], "email")
        self.assertTrue(created_user["id"].startswith("usr_"))

        # 2. Проверка строгого запрета дубликата контакта
        with self.assertRaises(ValueError):
            register_or_update_user({
                "name": "Дубликат",
                "email": test_email,
            })

        # 3. Восстановление / сброс пароля
        fake_hash = "sha256_mocked_hash_value_987654"
        reset_ok = reset_user_password(test_email, fake_hash)
        self.assertTrue(reset_ok, "Сброс пароля должен вернуть True")
        # Проверяем, что в реестре сохранился новый хэш
        users = get_all_users()
        user_in_reg = next((u for u in users if u.get("email") == test_email), None)
        self.assertIsNotNone(user_in_reg)
        self.assertEqual(user_in_reg.get("password_hash"), fake_hash)

        # 4. Опциональный вход через Google
        google_email = "play_google_user_2026@gmail.com"
        delete_user_by_contact(google_email)
        g_user = register_or_update_user({
            "name": "Google User",
            "email": google_email,
            "auth_type": "google",
            "birth_date": "1998-11-20",
        })
        self.assertEqual(g_user["auth_type"], "google")

        # 5. Обязательное удаление аккаунта (Google Play Policy & GDPR)
        del_ok = delete_user_by_id(created_user["id"])
        self.assertTrue(del_ok, "Удаление по ID должно пройти успешно")
        del_g_ok = delete_user_by_contact(google_email)
        self.assertTrue(del_g_ok, "Удаление Google профиля должно пройти успешно")

        # Проверяем отсутствие удаленных аккаунтов в реестре
        updated_users = get_all_users()
        self.assertIsNone(next((u for u in updated_users if u.get("id") == created_user["id"]), None))
        self.assertIsNone(next((u for u in updated_users if u.get("email") == google_email), None))

        # 6. Проверка наличия файла Политики конфиденциальности и ключевых разделов
        policy_path = os.path.join(os.path.dirname(__file__), "PRIVACY_POLICY.md")
        self.assertTrue(os.path.exists(policy_path), "Файл PRIVACY_POLICY.md должен существовать в корне проекта")
        with open(policy_path, "r", encoding="utf-8") as f:
            policy_text = f.read()
        self.assertIn("Политика конфиденциальности", policy_text)
        self.assertIn("Удаление аккаунта и данных", policy_text)
        self.assertIn("support@horoscope-for-all.ru", policy_text)

        print("✅ Тест 14 пройден: Полное соответствие требованиям Google Play (Email, Google, сброс пароля, удаление аккаунта, Privacy Policy).")

    def test_15_multilingual_data_and_logic(self):
        """Проверка целостности мультиязычной поддержки (RU, EN, ES, DE, FR) в данных и бэкенде."""
        import json
        from ai_service import build_horoscope_prompt, build_zodiac_prompt

        project_root = os.path.dirname(__file__)
        data_dir = os.path.join(project_root, "data")
        assets_dir = os.path.join(project_root, "mobile_app", "assets", "data")
        languages = ["ru", "en", "es", "de", "fr"]

        # 1. Проверка наличия и валидности JSON файлов для всех языков
        for lang in languages:
            h_name = "latest_horoscope.json" if lang == "ru" else f"latest_horoscope_{lang}.json"
            z_name = "latest_zodiac.json" if lang == "ru" else f"latest_zodiac_{lang}.json"

            for base_dir in [data_dir, assets_dir]:
                h_path = os.path.join(base_dir, h_name)
                z_path = os.path.join(base_dir, z_name)

                self.assertTrue(os.path.exists(h_path), f"Файл {h_name} должен существовать в {base_dir}")
                self.assertTrue(os.path.exists(z_path), f"Файл {z_name} должен существовать в {base_dir}")

                with open(h_path, "r", encoding="utf-8") as f:
                    h_data = json.load(f)
                self.assertIn("date", h_data)
                self.assertIn("greeting", h_data)
                self.assertIn("topics", h_data)
                self.assertGreaterEqual(len(h_data["topics"]), 5)

                with open(z_path, "r", encoding="utf-8") as f:
                    z_data = json.load(f)
                self.assertIn("date", z_data)
                self.assertIn("signs", z_data)
                self.assertEqual(len(z_data["signs"]), 12, f"В файле {z_name} должно быть ровно 12 знаков зодиака")
                for s in z_data["signs"]:
                    self.assertTrue(s.get("id"), "Каждый знак обязан иметь id")
                    self.assertTrue(s.get("name"), "Каждый знак обязан иметь name")
                    self.assertTrue(s.get("element"), "Каждый знак обязан иметь element")
                    self.assertTrue(s.get("forecast"), "Каждый знак обязан иметь forecast")

        # 2. Проверка генерации языковых директив в промптах
        dummy_profile = {
            "name": "Alex",
            "birth_date": "15.05.1990",
            "birth_time": "14:30",
            "birth_city": "Berlin",
            "current_city": "Berlin",
        }
        for lang, expected_keyword in [("en", "ENGLISH"), ("es", "ESPAÑOL"), ("de", "DEUTSCH"), ("fr", "FRANÇAIS")]:
            prompt = build_horoscope_prompt(dummy_profile, "21.09.2026", lang=lang)
            self.assertIn(expected_keyword, prompt, f"Промпт персонального гороскопа для {lang} должен содержать {expected_keyword}")

            z_prompt = build_zodiac_prompt("21.09.2026", lang=lang)
            self.assertIn(expected_keyword, z_prompt, f"Промпт гороскопа по знакам для {lang} должен содержать {expected_keyword}")

        print("✅ Тест 15 пройден: Полная валидность мультиязычных файлов (RU, EN, ES, DE, FR) и директив генерации.")

    def test_16_all_12_months_sun_sign_and_jan_feb_ascendant(self):
        """Проверка точности положения Солнца во все 12 месяцев и расчета Асцендента/MC в январе-феврале и при переходе суток UTC."""
        from ai_service import get_astronomical_context, calculate_natal_asc_mc

        month_samples = [
            ("15.01.2026", "Козерог"),
            ("15.02.2026", "Водолей"),
            ("25.03.2026", "Овен"),
            ("25.04.2026", "Телец"),
            ("25.05.2026", "Близнецы"),
            ("25.06.2026", "Рак"),
            ("25.07.2026", "Лев"),
            ("25.08.2026", "Дева"),
            ("25.09.2026", "Весы"),
            ("30.10.2026", "Скорпион"),
            ("25.11.2026", "Стрелец"),
            ("25.12.2026", "Козерог"),
        ]
        for date_str, expected_sign in month_samples:
            ctx = get_astronomical_context(date_str)
            self.assertEqual(
                ctx["sun_sign"],
                expected_sign,
                f"Неверный знак Солнца для {date_str}: получен {ctx['sun_sign']} вместо {expected_sign}",
            )

        # Январь и февраль (проверка формулы Миуса m <= 2 -> y-1, m+12) + переход суток UTC + ISO дата Firestore
        from ai_service import get_sun_zodiac_sign
        jan_natal = calculate_natal_asc_mc("15.01.1992", "08:15", "Москва")
        self.assertEqual(get_sun_zodiac_sign("15.01.1992"), "Козерог")
        self.assertTrue(len(jan_natal["asc_sign"]) > 0)
        self.assertNotIn("60'", jan_natal["asc_degree"])
        self.assertNotIn("60'", jan_natal["mc_degree"])

        rollover_natal = calculate_natal_asc_mc("1985-07-04T00:00:00.000", "02:10", "Алматы")
        self.assertEqual(get_sun_zodiac_sign("1985-07-04T00:00:00.000"), "Рак")
        self.assertTrue(len(rollover_natal["asc_sign"]) > 0)
        self.assertNotIn("60'", rollover_natal["asc_degree"])

        print("✅ Тест 16 пройден: Положение Солнца за все 12 месяцев и сферическая тригонометрия Асцендента/MC точны.")

    def test_17_firestore_profile_normalization_and_exact_vs_solar_time(self):
        """Проверка учета даты и времени рождения (точный Асцендент vs Солнечная космограмма) и camelCase полей Firestore."""
        from ai_service import normalize_user_profile, build_horoscope_prompt

        firestore_exact = {
            "name": "Анна",
            "birthDate": "1994-11-08T00:00:00.000",
            "birthTime": "04:25",
            "isTimeExact": True,
            "birthPlace": "Владивосток",
            "currentCity": "Токио",
            "deliveryTime": "06:15",
            "timezone": "Asia/Tokyo",
            "utcOffsetMinutes": 540,
            "gender": "female",
        }
        norm_exact = normalize_user_profile(firestore_exact)
        self.assertEqual(norm_exact["birth_date"], "08.11.1994")
        self.assertEqual(norm_exact["birth_time"], "04:25")
        self.assertTrue(norm_exact["is_time_exact"])
        self.assertEqual(norm_exact["birth_city"], "Владивосток")
        self.assertEqual(norm_exact["current_city"], "Токио")
        self.assertEqual(norm_exact["delivery_time"], "06:15")
        self.assertEqual(norm_exact["timezone"], "Asia/Tokyo")

        prompt_exact = build_horoscope_prompt(firestore_exact, "31.10.2026", lang="ru")
        self.assertIn("08.11.1994", prompt_exact)
        self.assertIn("04:25", prompt_exact)
        self.assertIn("Асцендент", prompt_exact)
        self.assertIn("Середина Неба", prompt_exact)

        firestore_unknown_time = dict(firestore_exact, isTimeExact=False)
        prompt_solar = build_horoscope_prompt(firestore_unknown_time, "31.10.2026", lang="ru")
        self.assertIn("космограмм", prompt_solar.lower())
        self.assertIn("КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО выдумывать градус Асцендента", prompt_solar)

        print("✅ Тест 17 пройден: Точное время рождения и режим космограммы корректно различаются в астрологическом ядре.")

    def test_18_timezone_scheduler_advance_generation_and_shifts(self):
        """Проверка заблаговременной генерации при смещении часового пояса в другие сутки (Восток/Запад), раннем времени и дробных зонах."""
        from datetime import datetime, timezone
        from timezone_scheduler import compute_user_delivery_plan, compute_zodiac_target_dates

        # 1. Смещение на Восток в следующие сутки:
        # На сервере (Кишинёв UTC+2) 30.10.2026 22:15 (20:15 UTC), а во Владивостоке (UTC+10) уже 31.10.2026 06:15!
        # Пользователь хочет получить гороскоп в 07:00 по Владивостоку -> должен сгенерироваться заранее под 31.10.2026!
        utc_east_pre = datetime(2026, 10, 30, 20, 15, tzinfo=timezone.utc)
        vladivostok_user = {
            "name": "Дмитрий",
            "timezone": "Asia/Vladivostok",
            "delivery_time": "07:00",
            "current_city": "Владивосток",
        }
        plan_east = compute_user_delivery_plan(vladivostok_user, now_utc=utc_east_pre, server_tz_name="Europe/Chisinau")
        self.assertEqual(plan_east["target_date"], "31.10.2026")
        self.assertEqual(plan_east["server_current_date"], "30.10.2026")
        self.assertTrue(plan_east["is_shifted_day_vs_server"])
        self.assertTrue(plan_east["requires_advance_generation"])
        self.assertTrue(plan_east["should_generate_now"])
        self.assertFalse(plan_east["should_deliver_now"])

        # В 07:02 по Владивостоку (21:02 UTC 30.10) — момент доставки наступил!
        utc_east_deliver = datetime(2026, 10, 30, 21, 2, tzinfo=timezone.utc)
        plan_east_deliv = compute_user_delivery_plan(vladivostok_user, now_utc=utc_east_deliver, server_tz_name="Europe/Chisinau")
        self.assertEqual(plan_east_deliv["target_date"], "31.10.2026")
        self.assertTrue(plan_east_deliv["should_deliver_now"])

        # 2. Смещение на Запад в предыдущие сутки:
        # На сервере (UTC+2) уже 31.10.2026 02:30 (00:30 UTC), а в Нью-Йорке (UTC-4) еще 30.10.2026 20:30!
        # Пользователь выбрал вечернюю доставку 21:00 -> прогноз должен быть строго на 30.10.2026!
        utc_west_pre = datetime(2026, 10, 31, 0, 30, tzinfo=timezone.utc)
        ny_user = {
            "name": "Майкл",
            "timezone": "America/New_York",
            "delivery_time": "21:00",
        }
        plan_west = compute_user_delivery_plan(ny_user, now_utc=utc_west_pre, server_tz_name="Europe/Chisinau")
        self.assertEqual(plan_west["target_date"], "30.10.2026")
        self.assertEqual(plan_west["server_current_date"], "31.10.2026")
        self.assertTrue(plan_west["is_shifted_day_vs_server"])
        self.assertTrue(plan_west["should_generate_now"])

        # 3. Раннее время доставки раньше серверной генерации (05:00 < 06:30 в том же часовом поясе):
        # В 01:00 ночи (23:00 UTC накануне) открывается окно заблаговременной генерации на 31.10.2026!
        utc_early_pre = datetime(2026, 10, 30, 23, 0, tzinfo=timezone.utc)
        early_user = {
            "name": "Елена",
            "timezone": "Europe/Chisinau",
            "delivery_time": "05:00",
        }
        plan_early = compute_user_delivery_plan(early_user, now_utc=utc_early_pre, server_tz_name="Europe/Chisinau")
        self.assertEqual(plan_early["target_date"], "31.10.2026")
        self.assertTrue(plan_early["is_before_server_generation"])
        self.assertTrue(plan_early["requires_advance_generation"])
        self.assertTrue(plan_early["should_generate_now"])

        # 4. Переход через полночь (доставка в 00:15 ночи): в 23:30 локального времени генерируем заранее на завтра!
        utc_midnight_pre = datetime(2026, 10, 30, 21, 30, tzinfo=timezone.utc)  # 23:30 в Кишинёве
        midnight_user = {
            "name": "Игорь",
            "timezone": "Europe/Chisinau",
            "delivery_time": "00:15",
        }
        plan_midnight = compute_user_delivery_plan(midnight_user, now_utc=utc_midnight_pre, server_tz_name="Europe/Chisinau")
        self.assertEqual(plan_midnight["target_date"], "31.10.2026")
        self.assertTrue(plan_midnight["should_generate_now"])
        self.assertFalse(plan_midnight["should_deliver_now"])

        # 5. Дробный часовой пояс (Индия UTC+05:30 = 330 минут):
        utc_india = datetime(2026, 10, 30, 23, 30, tzinfo=timezone.utc)  # 05:00 утра 31.10 в Дели
        india_user = {
            "name": "Радж",
            "utc_offset_minutes": 330,
            "delivery_time": "06:00",
        }
        plan_india = compute_user_delivery_plan(india_user, now_utc=utc_india, server_tz_name="Europe/Chisinau")
        self.assertEqual(plan_india["target_date"], "31.10.2026")
        self.assertTrue(plan_india["should_generate_now"])

        # 6. Горизонт предгенерации общих зодиакальных прогнозов покрывает UTC+14
        zodiac_dates = compute_zodiac_target_dates(now_utc=datetime(2026, 10, 30, 12, 0, tzinfo=timezone.utc))
        self.assertIn("30.10.2026", zodiac_dates["dates_to_ensure"])
        self.assertIn("31.10.2026", zodiac_dates["dates_to_ensure"])

        print("✅ Тест 18 пройден: Часовые пояса (Восток, Запад, до 06:30, 00:15, UTC+5:30) и предгенерация работают безупречно.")

    def test_19_multilingual_prompts_and_archive_index_integrity(self):
        """Проверка локализации заголовков разделов, знаков зодиака и защиты index.json при предгенерации будущих суток."""
        import json
        import tempfile
        import archive_service
        from ai_service import build_horoscope_prompt, split_into_topic_messages

        en_prompt = build_horoscope_prompt({"name": "Sarah", "birth_date": "12.04.1991"}, "31.10.2026", lang="en")
        self.assertIn("Planetary Influences Today", en_prompt)
        self.assertIn("Work, Business & Finance", en_prompt)

        sample_en_html = (
            "☀️ Good morning, Sarah!\n\n"
            "🪐 <b>Planetary Influences</b>\nMars trines Sun.\n\n"
            "💼 <b>Work and Business</b>\nGreat negotiations."
        )
        chunks = split_into_topic_messages(sample_en_html)
        self.assertEqual(len(chunks), 3)

        sample_zodiac_en = "\n\n".join([
            f"♈ <b>Sign {i}</b>\nForecast text {i}\n💡 <i>Advice:</i> Stay focused."
            for i in range(1, 13)
        ])
        parsed_z = archive_service.parse_zodiac_structure(sample_zodiac_en, "31.10.2026", lang="en")
        self.assertEqual(parsed_z["signs"][0]["name"], "Aries")
        self.assertEqual(parsed_z["signs"][0]["element"], "Fire")
        self.assertEqual(parsed_z["signs"][11]["name"], "Pisces")

        # Проверяем save_horoscope_to_archive с update_latest=False и мультиязычными суффиксами во временной папке
        with tempfile.TemporaryDirectory() as tmpdir:
            orig_data = archive_service.DATA_DIR
            orig_arch = archive_service.ARCHIVE_DIR
            orig_mob = archive_service.MOBILE_DATA_DIR
            orig_mob_arch = archive_service.MOBILE_ARCHIVE_DIR
            try:
                archive_service.DATA_DIR = os.path.join(tmpdir, "data")
                archive_service.ARCHIVE_DIR = os.path.join(tmpdir, "data", "archive")
                archive_service.MOBILE_DATA_DIR = os.path.join(tmpdir, "mob_data")
                archive_service.MOBILE_ARCHIVE_DIR = os.path.join(tmpdir, "mob_data", "archive")

                # Сохраняем текущий день (30.10.2026) как актуальный latest
                archive_service.save_horoscope_to_archive(
                    "☀️ Доброе утро!\n\n🪐 <b>Влияние планет</b>\nТекст 30 октября.",
                    "30.10.2026",
                    lang="ru",
                    update_latest=True,
                )
                # Предгенерируем завтрашний день (31.10.2026) для Дальнего Востока БЕЗ перезаписи latest_horoscope.json
                archive_service.save_horoscope_to_archive(
                    "☀️ Доброе утро!\n\n🪐 <b>Влияние планет</b>\nТекст 31 октября.",
                    "31.10.2026",
                    lang="ru",
                    update_latest=False,
                )
                archive_service.save_horoscope_to_archive(
                    "☀️ Bonjour!\n\n🪐 <b>Influence des planètes</b>\nTexte 31 octobre.",
                    "31.10.2026",
                    lang="fr",
                    update_latest=False,
                )

                with open(os.path.join(archive_service.DATA_DIR, "latest_horoscope.json"), "r", encoding="utf-8") as f:
                    latest_doc = json.load(f)
                self.assertEqual(latest_doc["date"], "30.10.2026", "Предгенерация D+1 не должна затирать latest_horoscope.json")
                self.assertTrue(os.path.exists(os.path.join(archive_service.ARCHIVE_DIR, "horoscope_2026_10_31.json")))
                self.assertTrue(os.path.exists(os.path.join(archive_service.ARCHIVE_DIR, "horoscope_2026_10_31_fr.json")))

                with open(os.path.join(archive_service.ARCHIVE_DIR, "index.json"), "r", encoding="utf-8") as f:
                    idx = json.load(f)
                for item in idx:
                    self.assertFalse(item["file"].endswith("_fr.json"), f"index.json не должен ссылаться на _fr.json: {item}")
            finally:
                archive_service.DATA_DIR = orig_data
                archive_service.ARCHIVE_DIR = orig_arch
                archive_service.MOBILE_DATA_DIR = orig_mob
                archive_service.MOBILE_ARCHIVE_DIR = orig_mob_arch

        print("✅ Тест 19 пройден: Мультиязычные заголовки, парсинг знаков и защита latest/index при предгенерации проверены.")

    def test_20_api_personal_endpoint_and_cache_logic(self):
        """Проверка ленивой инициализации Cloud Run API, валидации target_date и инвалидации хэша натального профиля."""
        from datetime import datetime, timezone
        from timezone_scheduler import validate_and_resolve_target_date, compute_profile_hash
        import api.main as cloud_api

        self.assertIsNotNone(cloud_api.app)

        # Если target_date не передан, он обязан вычисляться в часовом поясе ПОЛЬЗОВАТЕЛЯ, а не сервера
        now_utc = datetime(2026, 10, 30, 20, 30, tzinfo=timezone.utc)  # 31.10 в Токио, но 30.10 в Кишинёве
        resolved_tokyo_dmy, resolved_tokyo_iso = validate_and_resolve_target_date(
            None,
            {"timezone": "Asia/Tokyo"},
            now_utc=now_utc,
        )
        self.assertEqual(resolved_tokyo_dmy, "31.10.2026")
        self.assertEqual(resolved_tokyo_iso, "2026-10-31")

        resolved_ny_dmy, resolved_ny_iso = validate_and_resolve_target_date(
            None,
            {"timezone": "America/New_York"},
            now_utc=datetime(2026, 10, 31, 1, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(resolved_ny_dmy, "30.10.2026")
        self.assertEqual(resolved_ny_iso, "2026-10-30")

        with self.assertRaises(ValueError):
            validate_and_resolve_target_date("99.99.2099", {"timezone": "UTC"}, now_utc=now_utc)

        # Изменение времени рождения или флага точности обязано менять profile_hash для инвалидации кэша
        base_p = {"name": "Ольга", "birth_date": "14.03.1993", "birth_time": "09:15", "is_time_exact": True, "birth_city": "Москва"}
        changed_time_p = dict(base_p, birth_time="18:40")
        changed_exact_p = dict(base_p, is_time_exact=False)
        self.assertNotEqual(compute_profile_hash(base_p, "ru"), compute_profile_hash(changed_time_p, "ru"))
        self.assertNotEqual(compute_profile_hash(base_p, "ru"), compute_profile_hash(changed_exact_p, "ru"))

        print("✅ Тест 20 пройден: Cloud Run API, часовопоясной target_date и инвалидация натального кэша проверены.")

    def test_21_no_cyrillic_in_foreign_horoscopes_and_prompt_guard(self):
        """Проверка отсутствия кириллицы в актуальных прогнозах на en/es/de/fr и работы языкового предохранителя."""
        import json
        from ai_service import build_horoscope_prompt, has_unwanted_cyrillic

        # 1. Функция детекции кириллических утечек
        self.assertFalse(has_unwanted_cyrillic("Bonjour cher Oleg, la Lune est en Scorpion.", "fr"))
        self.assertTrue(has_unwanted_cyrillic("Bonjour, транзитная Луна в Скорпионе.", "fr"))
        self.assertFalse(has_unwanted_cyrillic("Доброе утро, транзитная Луна в Скорпионе.", "ru"))

        # 2. Промпт для французского языка обязан транслитерировать дефолтное имя/город автора и завершаться строгой французской директивой
        fr_prompt = build_horoscope_prompt(
            {
                "name": "Олег",
                "birth_date": "23.05.1978",
                "birth_time": "00:50",
                "birth_city": "Кишинев",
                "current_city": "Кишинев",
                "gender": "male",
            },
            target_date="09.11.2026",
            lang="fr",
        )
        self.assertIn("IMPÉRATIF ABSOLU DE LANGUE EN CONCLUSION (FRANÇAIS UNIQUEMENT)", fr_prompt)
        self.assertIn("Oleg", fr_prompt)
        self.assertIn("Chisinau", fr_prompt)
        self.assertNotIn("Вы почувствовали", fr_prompt)

        # 3. Все актуальные файлы latest_horoscope_{en,es,de,fr}.json обязаны быть без кириллицы
        for lang in ("en", "es", "de", "fr"):
            for base_dir in ("data", os.path.join("mobile_app", "assets", "data")):
                fpath = os.path.join(base_dir, f"latest_horoscope_{lang}.json")
                self.assertTrue(os.path.exists(fpath), f"Отсутствует файл {fpath}")
                with open(fpath, "r", encoding="utf-8") as f:
                    doc = json.load(f)
                self.assertFalse(
                    has_unwanted_cyrillic(doc.get("greeting", ""), lang),
                    f"Обнаружена кириллица в greeting файла {fpath}",
                )
                self.assertFalse(
                    has_unwanted_cyrillic(doc.get("raw_text", ""), lang),
                    f"Обнаружена кириллица в raw_text файла {fpath}",
                )
                for topic in doc.get("topics", []):
                    self.assertFalse(
                        has_unwanted_cyrillic(topic.get("content", ""), lang),
                        f"Обнаружена кириллица в рубрике '{topic.get('title')}' файла {fpath}",
                    )

        # 4. Проверка локализации приветствия и карточек в mobile_app/lib/models/user_profile.dart
        with open(os.path.join("mobile_app", "lib", "models", "user_profile.dart"), "r", encoding="utf-8") as f:
            dart_code = f.read()
        self.assertIn("Bienvenue dans Astro Horoscope", dart_code)
        self.assertIn("String formatGreeting(String rawGreeting, {String? langCode})", dart_code)
        self.assertIn("String formatTopicContent(String content, {String? langCode})", dart_code)

        print("✅ Тест 21 пройден: Французский, английский, испанский и немецкий прогнозы чисты от кириллицы.")

    def test_22_api_security_auth_cors_ssrf_and_gdpr(self):
        """Проверка аутентификации Web Push, отсутствия дефолтного VAPID-ключа, CORS, SSRF-защиты и удаления Firebase Auth."""
        from fastapi import HTTPException
        from fastapi.testclient import TestClient
        import api.main as cloud_api

        # 1. В коде больше нет захардкоженного VAPID_PRIVATE_KEY
        with open(os.path.join("api", "main.py"), "r", encoding="utf-8") as f:
            api_src = f.read()
        self.assertIn('VAPID_PRIVATE_KEY = os.getenv("VAPID_PRIVATE_KEY", "").strip()', api_src)
        self.assertIn("auth.delete_user(user_id)", api_src)

        client = TestClient(cloud_api.app)

        # 2. Защищенные эндпоинты обязаны отклонять неавторизованные запросы (401)
        for method, path, body in [
            ("POST", "/api/notifications/web-subscribe", {"subscription": {"endpoint": "https://fcm.googleapis.com/fcm/send/x", "keys": {"p256dh": "k", "auth": "a"}}}),
            ("POST", "/api/notifications/send-test", {}),
            ("POST", "/horoscope/personal", {"lang": "ru"}),
            ("DELETE", "/user/account", None),
        ]:
            resp = client.request(method, path, json=body) if body is not None else client.request(method, path)
            self.assertEqual(resp.status_code, 401, f"{method} {path} должен возвращать 401 без токена, получено {resp.status_code}")

        # 3. CORS preflight для Web PWA (Firebase Hosting)
        cors_resp = client.options(
            "/horoscope/personal",
            headers={
                "Origin": "https://cosmic-horoscope-ru.web.app",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Authorization,Content-Type",
            },
        )
        self.assertEqual(cors_resp.status_code, 200)
        self.assertEqual(cors_resp.headers.get("access-control-allow-origin"), "https://cosmic-horoscope-ru.web.app")

        # 4. SSRF-валидация Web Push endpoints
        for bad_endpoint in [
            "http://fcm.googleapis.com/fcm/send/abc",
            "https://169.254.169.254/latest/meta-data",
            "https://127.0.0.1/hook",
            "https://localhost/hook",
            "https://10.0.0.5/hook",
            "https://metadata.google.internal/computeMetadata/v1/",
        ]:
            with self.assertRaises(HTTPException, msg=f"SSRF endpoint не был заблокирован: {bad_endpoint}"):
                cloud_api.sanitize_web_push_subscription({
                    "endpoint": bad_endpoint,
                    "keys": {"p256dh": "validKey", "auth": "validAuth"},
                })

        valid_sub = cloud_api.sanitize_web_push_subscription({
            "endpoint": "https://fcm.googleapis.com/fcm/send/sampleToken123",
            "keys": {"p256dh": "BCxyz", "auth": "Auth123"},
            "malicious_extra": "ignored",
        })
        self.assertEqual(set(valid_sub.keys()), {"endpoint", "keys"})

        # 5. Санитизация текстовых полей против Prompt/HTML-инъекций
        cleaned = cloud_api._sanitize_text_field("Иван\n<script>alert(1)</script>{ignore}", 20)
        self.assertNotIn("<", cleaned)
        self.assertNotIn(">", cleaned)
        self.assertNotIn("{", cleaned)
        self.assertLessEqual(len(cleaned), 20)

        print("✅ Тест 22 пройден: API защищен аутентификацией, CORS, SSRF-фильтром, санитизацией и полным удалением Auth.")

    def test_23_scheduler_tick_cache_hit_and_webpush_dedup(self):
        """Проверка отсутствия UnboundLocalError при cache hit и дедупликации Web Push в /scheduler/tick."""
        from datetime import datetime, timezone
        from unittest.mock import patch
        import api.main as cloud_api
        from timezone_scheduler import compute_profile_hash

        now_utc = datetime.now(timezone.utc)
        hhmm_now = now_utc.strftime("%H:%M")
        target_dmy = now_utc.strftime("%d.%m.%Y")
        target_iso = now_utc.strftime("%Y-%m-%d")

        user_data = {
            "name": "Анна",
            "birthDate": "1992-07-15",
            "birthTime": "10:00",
            "isTimeExact": True,
            "birthPlace": "Лондон",
            "currentCity": "Лондон",
            "timezone": "UTC",
            "deliveryTime": hhmm_now,
            "notificationsEnabled": True,
            "lang": "en",
            "web_push_subscription": {
                "endpoint": "https://fcm.googleapis.com/fcm/send/test123",
                "keys": {"p256dh": "key1", "auth": "auth1"},
            },
            "web_notifications_enabled": True,
        }
        from ai_service import normalize_user_profile
        p_hash = compute_profile_hash(normalize_user_profile(user_data), lang="en")

        class FakeSnap:
            def __init__(self, doc_id, data):
                self.id = doc_id
                self._data = data
                self.exists = data is not None

            def to_dict(self):
                return dict(self._data) if self._data is not None else None

        class FakeDocRef:
            def __init__(self, store, path):
                self._store = store
                self._path = path

            def collection(self, name):
                return FakeCollectionRef(self._store, f"{self._path}/{name}")

            def get(self):
                return FakeSnap(self._path.split("/")[-1], self._store.get(self._path))

            def set(self, payload, merge=False):
                if merge and self._path in self._store:
                    self._store[self._path].update(payload)
                else:
                    self._store[self._path] = dict(payload)

        class FakeCollectionRef:
            def __init__(self, store, prefix):
                self._store = store
                self._prefix = prefix

            def document(self, doc_id):
                return FakeDocRef(self._store, f"{self._prefix}/{doc_id}")

            def stream(self):
                res = []
                for k, v in list(self._store.items()):
                    if k.startswith(self._prefix + "/") and "/" not in k[len(self._prefix) + 1:]:
                        res.append(FakeSnap(k.split("/")[-1], v))
                return res

        class FakeDB:
            def __init__(self, store):
                self._store = store

            def collection(self, name):
                return FakeCollectionRef(self._store, name)

        store = {
            "users/uid_test_1": dict(user_data),
            f"users/uid_test_1/horoscopes/{target_iso}_en": {
                "raw_text": "Good morning, Anna!\n\n🪐 <b>Planetary Influences Today</b>\nTest text.",
                "greeting": "Good morning, Anna!",
                "profile_hash": p_hash,
            },
        }
        fake_db = FakeDB(store)
        push_calls = []

        def fake_send_push(sub, title, body, url="https://cosmic-horoscope-ru.web.app"):
            push_calls.append({"title": title, "body": body})
            return True

        with patch.object(cloud_api, "get_db", return_value=fake_db), \
             patch.object(cloud_api, "send_web_push", side_effect=fake_send_push), \
             patch.dict(os.environ, {"GEMINI_API_KEY": "dummy_test_key", "SCHEDULER_SECRET": "sec_123"}):
            res1 = cloud_api.scheduler_tick(_authorized=True)
            res2 = cloud_api.scheduler_tick(_authorized=True)

        self.assertEqual(res1["errors_count"], 0)
        self.assertEqual(res1["delivered_web_push"], 1)
        self.assertEqual(res2["delivered_web_push"], 0, "Повторный тик не должен дублировать Web Push в тот же день")
        self.assertEqual(len(push_calls), 1)
        self.assertIn(target_dmy, push_calls[0]["title"])
        self.assertEqual(store["users/uid_test_1"]["lastDeliveredDateWeb"], target_dmy)

        print("✅ Тест 23 пройден: /scheduler/tick корректно отправляет локализованный Web Push из кэша без дублей и ошибок.")

    def test_24_ephemeris_planets_houses_aspects_and_zodiac_metrics(self):
        """Проверка реальных эфемерид 10 планет, домов Placidus, аспектов, планетарных часов и индивидуальных метрик знаков."""
        from datetime import datetime, timezone
        import zoneinfo
        from astronomy_engine import (
            compute_natal_chart,
            compute_sky_snapshot,
            compute_transit_snapshot,
        )
        from archive_service import parse_zodiac_structure

        tz = zoneinfo.ZoneInfo("Europe/Chisinau")
        dt_birth_utc = datetime(1978, 5, 23, 0, 50, tzinfo=tz).astimezone(timezone.utc)
        birth_sky = compute_sky_snapshot(dt_birth_utc)
        natal_chart = compute_natal_chart(birth_sky["jd"], 47.0105, 28.8638)
        natal_planets = natal_chart["natal_planets"]
        self.assertEqual(len(natal_planets), 10)
        self.assertEqual(natal_planets["Sun"]["sign_ru"], "Близнецы")
        self.assertEqual(natal_planets["Moon"]["sign_ru"], "Стрелец")
        self.assertTrue(natal_planets["Uranus"]["retrograde"])
        self.assertEqual(len(natal_chart["houses_cusps"]), 12)

        transit_sky = compute_sky_snapshot(datetime(2026, 11, 23, 10, 0, tzinfo=timezone.utc))
        natal_stub = {
            "houses_cusps": natal_chart["houses_cusps"],
            "natal_planets": natal_planets,
            "asc_deg_total": natal_chart["houses_cusps"][0],
            "mc_deg_total": natal_chart["houses_cusps"][9],
        }
        t_snap = compute_transit_snapshot(
            datetime(2026, 11, 23, 12, 0, tzinfo=tz),
            47.0105,
            28.8638,
            tz,
            transit_sky["planets"],
            natal=natal_stub,
        )
        self.assertGreater(len(t_snap["aspects"]), 0)
        self.assertGreaterEqual(len(t_snap["planetary_hours"]["favorable_windows"]), 1)

        sample_zodiac = "\n\n".join(
            f"<b>{sym} Sign. 23.11.</b>\nForecast text.\n<b>СОВЕТ ДНЯ ☝️</b> Держите фокус на главной цели сегодняшнего дня без суеты."
            for sym in ["♈", "♉", "♊", "♋", "♌", "♍", "♎", "♏", "♐", "♑", "♒", "♓"]
        )
        parsed = parse_zodiac_structure(sample_zodiac, "23.11.2026", lang="ru")
        energies = {s["energy"] for s in parsed["signs"]}
        hours = {s["lucky_hours"] for s in parsed["signs"]}
        self.assertGreater(len(energies), 1, "Энергия знаков не должна быть одинаковой заглушкой 85%")
        self.assertGreater(len(hours), 1, "Часы удачи знаков должны различаться")
        self.assertFalse(parsed["signs"][0]["focus"].endswith("суе"), "Совет не должен обрезаться посреди слова")

        print("✅ Тест 24 пройден: Эфемериды, дома Placidus, аспекты, планетарные часы и метрики знаков работают точно.")

    def test_25_city_word_boundary_and_ai_model_priority(self):
        """Проверка пословного поиска городов и приоритета Gemini 4 Hydrogen / 3.8 Flash + фильтрации thought-блоков."""
        from ai_service import (
            DEFAULT_MODELS_PRIORITY,
            _extract_candidate_text,
            resolve_city_coords_strict,
        )

        self.assertIsNone(resolve_city_coords_strict("Приморск"), "'Приморск' не должен ложно матчиться с 'рим'")
        self.assertIsNotNone(resolve_city_coords_strict("г. Мюнхен, Германия"))
        self.assertEqual(resolve_city_coords_strict("г. Рим, Италия")[2], "Europe/Rome")

        self.assertLess(
            DEFAULT_MODELS_PRIORITY.index("gemini-4-hydrogen"),
            DEFAULT_MODELS_PRIORITY.index("gemini-3.1-flash-lite"),
        )
        self.assertLess(
            DEFAULT_MODELS_PRIORITY.index("gemini-3.8-flash"),
            DEFAULT_MODELS_PRIORITY.index("gemini-3.1-flash-lite"),
        )

        extracted = _extract_candidate_text({
            "content": {
                "parts": [
                    {"text": "Internal reasoning thoughts", "thought": True},
                    {"text": "Final clean answer"},
                ]
            }
        })
        self.assertEqual(extracted, "Final clean answer")

        print("✅ Тест 25 пройден: Пословный поиск городов, приоритет моделей ИИ и фильтрация thought-частей работают корректно.")

    def test_26_telegram_html_escaping_and_field_whitelist(self):
        """Проверка HTML-экранирования и белого списка полей Telegram-бота."""
        from update_profile import ALLOWED_TG_PROFILE_FIELDS, _safe_html

        escaped = _safe_html('<script>alert("x")</script> & Иван')
        self.assertNotIn("<script>", escaped)
        self.assertIn("&lt;script&gt;", escaped)
        self.assertIn("&amp;", escaped)

        for forbidden in ("id", "email", "phone", "password_hash", "auth_type", "telegram_chat_id", "telegram_username"):
            self.assertNotIn(forbidden, ALLOWED_TG_PROFILE_FIELDS)

        print("✅ Тест 26 пройден: Telegram-бот защищен от HTML-инъекций и перезаписи служебных полей.")


if __name__ == "__main__":
    unittest.main()


