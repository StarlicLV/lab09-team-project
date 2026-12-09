# Розгортання

Є два способи запуску: у Docker (локально або на власному сервері) і на PythonAnywhere (безкоштовний публічний хостинг
для Flask без Docker). Для публічного посилання в лабораторній роботі 9 використовуємо PythonAnywhere.

## Змінні середовища

| Змінна | Призначення | Приклад |
|---|---|---|
| `SECRET_KEY` | ключ підпису сесій (кошик, вхід в адмінку) | довільний рядок із 64 символів: `python -c "import secrets; print(secrets.token_hex(32))"` |
| `ADMIN_USERNAME` | логін адміністратора | `admin` |
| `ADMIN_PASSWORD` | пароль адміністратора. Без нього вхід в адмінку вимкнено | довгий унікальний пароль |
| `DATABASE_PATH` | повний шлях до файлу бази даних | `/home/<користувач>/lab09-data/database.db` |
| `SESSION_COOKIE_SECURE` | `1` для сайту за HTTPS: cookie сесії надсилається лише через HTTPS | `1` |
| `TRUST_PROXY` | `1`, якщо застосунок працює за Nginx або іншим довіреним проксі | `1` |
| `LOG_LEVEL` | рівень логування | `INFO` |
| `FLASK_DEBUG` | `1` лише для розробки | `0` |

## Docker

Див. [README-lab08.md](README-lab08.md): `docker compose up --build`, перевірка стану, резервні копії, розв'язання проблем.
Для входу в адмінку в `.env` мають бути `ADMIN_USERNAME` і `ADMIN_PASSWORD`, а за Nginx також `TRUST_PROXY=1`.

## PythonAnywhere

Назви кнопок і пунктів меню на сайті можуть трохи відрізнятися, орієнтуйтесь на сенс кроків.

1. **Акаунт.** Зареєструйте безкоштовний акаунт Beginner на pythonanywhere.com. Адреса сайту буде `https://<користувач>.pythonanywhere.com`.
2. **Код.** Вкладка **Consoles**, відкрийте Bash і виконайте:
   ```bash
      git clone https://github.com/StarlicLV/lab09-team-project.git lab09
   cd lab09
   ```
3. **Віртуальне середовище.** У тій самій консолі (оберіть версію Python, яку пропонує платформа; проєкт перевірено на 3.12):
   ```bash
   mkvirtualenv lab09-env --python=python3.12
   pip install -r requirements.txt
   ```
   Для робочого сайту pytest не потрібен, можна встановити лише залежності з `requirements.txt`, якщо ви виділили тестові пакети окремо.
4. **Папка для бази даних** (поза папкою з кодом, щоб `git pull` її не торкався):
   ```bash
   mkdir -p ~/lab09-data
   ```
5. **Веб-застосунок.** Вкладка **Web**, **Add a new web app**, оберіть **Manual configuration** (не Flask-шаблон) і ту саму версію Python.
6. **Віртуальне середовище застосунку.** У розділі **Virtualenv** вкажіть `/home/<користувач>/.virtualenvs/lab09-env`.
7. **Каталог коду.** У полі **Source code** вкажіть `/home/<користувач>/lab09`.
8. **WSGI-файл.** Натисніть посилання на WSGI configuration file і замініть вміст на:
   ```python
   import os
   import sys

   project_home = '/home/<користувач>/lab09'
   if project_home not in sys.path:
       sys.path.insert(0, project_home)

   os.environ['DATABASE_PATH'] = '/home/<користувач>/lab09-data/database.db'
   os.environ['SECRET_KEY'] = '<довгий випадковий ключ>'
   os.environ['ADMIN_USERNAME'] = 'admin'
   os.environ['ADMIN_PASSWORD'] = '<ваш пароль адміністратора>'
   os.environ['SESSION_COOKIE_SECURE'] = '1'
   os.environ['TRUST_PROXY'] = '1'

   from app import app as application
   ```
   Змінні мають бути задані до рядка `from app import app`, бо застосунок читає їх під час імпорту.
9. **Статичні файли.** У розділі **Static files** додайте відповідність: URL `/static/` до каталогу `/home/<користувач>/lab09/static`.
10. **Запуск.** Натисніть **Reload** угорі вкладки Web і відкрийте `https://<користувач>.pythonanywhere.com`. База даних створиться автоматично при першому запиті.

### Перевірка після розгортання

- Відкрийте головну сторінку, меню, кошик, `/health`, `/apidocs/`.
- Відкрийте `/admin/`: має перенаправити на сторінку входу. Увійдіть з `ADMIN_USERNAME` та `ADMIN_PASSWORD`.
- Перевірте журнали на вкладці Web (посилання Error log), якщо щось не відкривається.

### Оновлення коду

```bash
cd ~/lab09
git pull origin main
workon lab09-env
pip install -r requirements.txt
```
Потім **Reload** на вкладці Web. Нові стовпці бази додаються автоматично при запуску.

### Типові проблеми

| Проблема | Причина й рішення |
|---|---|
| Сторінка показує `Something went wrong` | Дивіться Error log на вкладці Web. Найчастіше помилка імпорту: не той шлях у WSGI-файлі або не встановлені залежності у віртуальному середовищі |
| Адмінка: «Вхід не налаштовано» | У WSGI-файлі не задано `ADMIN_PASSWORD` або воно задане після рядка `from app import app` |
| Немає стилів | Не додано відповідність `/static/` у розділі Static files |
| Дані зникли | `DATABASE_PATH` вказує на папку всередині `lab09` і її змінив `git pull`, або шлях у WSGI змінився. Тримайте базу в окремій папці |
| Безкоштовний акаунт перестав відповідати | Платформа вимагає періодично підтверджувати активність: на вкладці Web натисніть кнопку продовження, про це надходить лист |

## Безпека у робочому середовищі

- Файл `.env` і паролі не потрапляють у репозиторій (`.gitignore`). Для PythonAnywhere паролі лежать лише у WSGI-файлі на сервері.
- Змініть `SECRET_KEY` і `ADMIN_PASSWORD` на власні значення, не використовуйте приклади з документації.
- Увімкніть `SESSION_COOKIE_SECURE=1`, коли сайт працює за HTTPS.
- Режим налагодження `FLASK_DEBUG` у робочому середовищі має бути вимкнений.
