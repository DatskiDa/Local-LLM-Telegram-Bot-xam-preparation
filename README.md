# Тренажёр к экзамену в Telegram

**Тренируйся на экзаменационных вопросах, разбирай ответы и повторяй ошибки.**

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![aiogram 3.x](https://img.shields.io/badge/aiogram-3.x-229ED9?logo=telegram&logoColor=white)](https://docs.aiogram.dev/)
[![GitHub fork](https://img.shields.io/badge/GitHub-fork-24292F?logo=github)](https://github.com/nogcoJlHyx/Local-LLM-Telegram-Bot-xam-preparation)

Форк проекта [@nogcoJlHyx](https://github.com/nogcoJlHyx/Local-LLM-Telegram-Bot-xam-preparation). Оригинальный автор — [@nogcoJlHyx](https://github.com/nogcoJlHyx). Форк ведёт [@DatskiDa](https://github.com/DatskiDa).

## Как проходит тренировка

1. Бот отправляет вопрос из экзаменационного банка.
2. Варианты ответа и простые числовые ответы сверяются по правилам. Развёрнутые ответы проверяются по критериям задания.
3. После ответа бот показывает результат, эталон и пояснение. В конце сессии считает итоговый балл и предлагает повторить ошибки.
4. Если сервис проверки недоступен, бот сохраняет ответ и предлагает команду `/retry`. Ошибка проверки не учитывается в оценке.

![Диалог с ботом во время подготовки к экзамену](assets/demo.png)

## Запуск на Windows

Понадобятся Python 3.10+, установленный Ollama и токен Telegram-бота от [@BotFather](https://t.me/BotFather).

```powershell
git clone https://github.com/Little-hackathons/Local-LLM-Telegram-Bot-xam-preparation.git
cd Local-LLM-Telegram-Bot-xam-preparation
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

1. Укажи токен в строке `BOT_TOKEN=...` файла `.env`.
2. Впиши свой числовой ID Telegram в список `ALLOWED_USERS` в [bot.py](bot.py).
3. Запусти Ollama. Имя пакета для проверки задано в `MODEL_NAME` в [checker.py](checker.py). Установи этот пакет через `ollama pull`, указав имя из файла.
4. Запусти бота командой ниже и отправь ему `/exam`.

```powershell
.\.venv\Scripts\python.exe bot.py
```

| Команда | Действие |
| --- | --- |
| `/start` | Открывает приветствие |
| `/exam` | Начинает тренировку |
| `/cancel` | Отменяет текущую сессию |
| `/resume` | Продолжает тренировку с текущего вопроса |
| `/mistakes` | Запускает тренировку по вопросам, на которые в последний раз ответили неверно |
| `/retry` | Повторно проверяет сохранённый ответ |

Сессии и результаты хранятся локально в `progress.sqlite3`. Правильный ответ убирает вопрос из списка ошибок. Текст уже проверенных ответов не хранится в базе.

Проверки можно запустить через `python -m unittest -v` в активированном виртуальном окружении. Подключение к Telegram или запущенный Ollama для тестов не нужны.

## Где что лежит

| Файл | Назначение |
| --- | --- |
| [bot.py](bot.py) | Команды Telegram, доступ по ID, состояние сессии и итоговый результат |
| [checker.py](checker.py) | Проверка ответов по правилам и обращение к локальному сервису |
| [questions.json](questions.json) | Вопросы, эталоны, критерии оценки и пояснения |
| [progress.py](progress.py) | Сессии, попытки и список ошибок в SQLite |

## Изменения в форке

- Добавлены сохранение прогресса в SQLite и тренировка «Повторить ошибки».
- При сбое сервиса ответ сохраняется для повторной проверки без потери балла.

- Переоформлен README. Добавлены ссылка на оригинал, описание тренировки, демо и таблица команд.
- Исправлена команда клонирования. Шаги запуска сверены с текущим кодом, включая список разрешённых пользователей и настройки Ollama.

[Сравнить форк с оригиналом](https://github.com/nogcoJlHyx/Local-LLM-Telegram-Bot-xam-preparation/compare/main...Little-hackathons:Local-LLM-Telegram-Bot-xam-preparation:main)
