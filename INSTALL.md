# Установка и развёртывание проекта

Ниже описан полный порядок запуска бота и веб-панели на VPS под управлением Ubuntu 22.04 или 24.04.

---

## 1. Требования к серверу

На сервере должны быть установлены:

- Python 3.12+
- Node.js 20+ и npm (для сборки фронтенда)
- MySQL 8.0+
- Nginx
- Certbot (для бесплатного SSL-сертификата Let's Encrypt)
- UFW (фаервол)

Установка базовых пакетов на Ubuntu:

```bash
sudo apt update
sudo apt install -y python3.12 python3.12-venv python3-pip mysql-server nginx certbot python3-certbot-nginx ufw git curl
```

Установка Node.js 22 (если ещё не установлен):

```bash
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
sudo apt install -y nodejs
node -v
npm -v
```

---

## 2. Домен и DNS-записи

Чтобы работала авторизация Discord OAuth2 и веб-панель по HTTPS, нужен домен (например, `example.com`) или поддомен (например, `tournaments.example.com`).

### Какие записи нужно создать

Зайдите в панель управления вашего регистратора домена (REG.RU, Timeweb, Cloudflare и т.д.) и откройте раздел **DNS-записи**.

Добавьте `A`-запись:

| Тип | Имя (Host) | Значение (IPv4 сервера) | TTL |
|---|---|---|---|
| `A` | `@` (или `tournaments` для поддомена) | `ВАШ_IP_VPS` | Авто / 300 |

Если используете Cloudflare:
- Для первоначального выпуска сертификата через Certbot временно поставьте режим **DNS only** (серое облако), а после выпуска сертификата при желании можно включить проксирование (оранжевое облако, SSL-режим `Full (strict)`).

Проверка, что домен уже указывает на ваш сервер:

```bash
ping -c 3 example.com
```

В ответе должен отобразиться IP-адрес вашего VPS.

---

## 3. Настройка фаервола UFW

Откройте только нужные порты: SSH (`22`), HTTP (`80`) и HTTPS (`443`). Порты MySQL (`3306`) и API (`8090`) останутся закрытыми снаружи и будут доступны только локально внутри сервера (`127.0.0.1`).

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
sudo ufw status
```

---

## 4. Настройка MySQL

Создайте отдельную базу данных и отдельного пользователя с правами только на эту базу.

```bash
sudo mysql
```

Выполните SQL-команды (замените `STRONG_PASSWORD_HERE` на свой надёжный пароль):

```sql
CREATE DATABASE tournament_bot CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'tournament_user'@'127.0.0.1' IDENTIFIED BY 'STRONG_PASSWORD_HERE';
GRANT ALL PRIVILEGES ON tournament_bot.* TO 'tournament_user'@'127.0.0.1';
FLUSH PRIVILEGES;
EXIT;
```

---

## 5. Настройка приложения в Discord Developer Portal

1. Откройте https://discord.com/developers/applications и создайте новое приложение.
2. В разделе **Bot**:
   - Нажмите **Reset Token** и скопируйте `BOT_TOKEN`.
   - Включите **Server Members Intent** (и при необходимости **Message Content Intent**).
3. В разделе **OAuth2**:
   - Скопируйте **Client ID** (`DISCORD_CLIENT_ID`) и **Client Secret** (`DISCORD_CLIENT_SECRET`).
   - В поле **Redirects** добавьте URL:
     ```text
     https://example.com/callback
     ```
     (замените `example.com` на ваш домен).
4. Пригласите бота на нужный Discord-сервер со скоупами `bot` и `applications.commands` и правами на отправку/редактирование сообщений и вложений.

---

## 6. Подключение Google Таблиц и получение ID таблицы

Если синхронизация с Google Таблицами не нужна, этот шаг можно пропустить и оставить `GOOGLE_SPREADSHEET_ID` пустым.

### Шаг 6.1. Создание сервисного аккаунта

1. Перейдите в https://console.cloud.google.com/ и создайте новый проект (или выберите существующий).
2. Откройте меню **APIs & Services -> Library**, найдите **Google Sheets API** и нажмите **Enable**.
3. Перейдите в **APIs & Services -> Credentials -> Create Credentials -> Service Account**.
4. Укажите имя (например, `tournament-sheets`) и создайте аккаунт.
5. Откройте созданный сервисный аккаунт, перейдите во вкладку **Keys -> Add Key -> Create new key -> JSON**.
6. Скачанный JSON-файл загрузите на сервер в папку `backend/credentials/google_service_account.json` и ограничьте права доступа к нему:
   ```bash
   chmod 600 /opt/tournament-bot/backend/credentials/google_service_account.json
   ```
7. Скопируйте почту сервисного аккаунта из поля `client_email` внутри JSON (вид: `name@project-id.iam.gserviceaccount.com`).

### Шаг 6.2. Выдача доступа и получение ID Google Таблицы

1. Откройте нужную Google Таблицу в браузере (или создайте пустую на https://sheets.new).
2. Нажмите кнопку **Настройки доступа (Share)** в правом верхнем углу.
3. Вставьте `client_email` сервисного аккаунта, выберите роль **Редактор (Editor)** и сохраните.
4. Посмотрите на адресную строку браузера:
   ```text
   https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789/edit#gid=0
                                          └────────── ЭТО И ЕСТЬ ID ──────────┘
   ```
   ID таблицы — это набор символов между `/d/` и `/edit`.
5. Вставьте этот ID в переменную `GOOGLE_SPREADSHEET_ID` в файле `.env`.

Бот сам создаст и оформит внутри таблицы три листа: `Applications`, `Participants` и `Bracket`.

---

## 7. Установка и запуск Backend (Bot + API)

Склонируйте проект на сервер, например в `/opt/tournament-bot`:

```bash
sudo mkdir -p /opt/tournament-bot
sudo chown $USER:$USER /opt/tournament-bot
git clone <URL_ВАШЕГО_РЕПОЗИТОРИЯ> /opt/tournament-bot
cd /opt/tournament-bot/backend
```

Создайте виртуальное окружение и установите зависимости:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e .
```

Создайте файл `.env` из примера:

```bash
cp .env.example .env
nano .env
```

Заполните все значения в `.env`:

- `BOT_TOKEN` — токен Discord-бота
- `BOT_OWNER_ID` — ваш Discord User ID
- `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE` — реквизиты MySQL из шага 4
- `GOOGLE_SERVICE_ACCOUNT_FILE` — путь к JSON-ключу (`credentials/google_service_account.json`)
- `GOOGLE_SPREADSHEET_ID` — ID вашей Google Таблицы (можно оставить пустым)
- `DISCORD_CLIENT_ID`, `DISCORD_CLIENT_SECRET` — данные OAuth2 из шага 5
- `DISCORD_REDIRECT_URI` — `https://example.com/callback`
- `WEB_BASE_URL` — `https://example.com`
- `API_CORS_ORIGINS` — `https://example.com`
- `API_SESSION_SECRET` — случайная длинная строка (можно сгенерировать командой ниже)

Генерация `API_SESSION_SECRET`:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Ограничьте права на `.env` и создайте папку для загружаемых аватаров команд:

```bash
chmod 600 .env
mkdir -p uploads/teams
```

Примените миграции базы данных:

```bash
.venv/bin/alembic upgrade head
```

### Настройка автозапуска через systemd

Создайте юнит для Discord-бота `/etc/systemd/system/tournament-bot.service`:

```ini
[Unit]
Description=Tournament Discord Bot
After=network.target mysql.service

[Service]
Type=simple
WorkingDirectory=/opt/tournament-bot/backend
Environment=PYTHONPATH=/opt/tournament-bot/backend
ExecStart=/opt/tournament-bot/backend/.venv/bin/python -m bot.main
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Создайте юнит для API `/etc/systemd/system/tournament-api.service`:

```ini
[Unit]
Description=Tournament Dashboard API
After=network.target mysql.service

[Service]
Type=simple
WorkingDirectory=/opt/tournament-bot/backend
Environment=PYTHONPATH=/opt/tournament-bot/backend
ExecStart=/opt/tournament-bot/backend/.venv/bin/uvicorn api.app:app --host 127.0.0.1 --port 8090
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Включите и запустите оба сервиса:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now tournament-bot tournament-api
sudo systemctl status tournament-bot tournament-api
```

---

## 8. Сборка Frontend

В репозитории хранятся только исходники React без папки `dist`. Соберите продакшен-сборку прямо на сервере (или локально и загрузите папку `dist`):

```bash
cd /opt/tournament-bot/frontend
npm ci
npm run build
```

После выполнения команды появится готовая статика в `/opt/tournament-bot/frontend/dist/`.

---

## 9. Настройка Nginx и SSL (HTTPS)

Создайте конфигурацию сайта `/etc/nginx/sites-available/tournament`:

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name example.com;

    client_max_body_size 15M;

    location /api/ {
        proxy_pass http://127.0.0.1:8090/api/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }

    location = /callback {
        proxy_pass http://127.0.0.1:8090/api/auth/callback;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /uploads/ {
        alias /opt/tournament-bot/backend/uploads/;
        add_header X-Content-Type-Options "nosniff" always;
    }

    location / {
        root /opt/tournament-bot/frontend/dist;
        try_files $uri $uri/ /index.html;
        add_header X-Content-Type-Options "nosniff" always;
        add_header X-Frame-Options "DENY" always;
        add_header Referrer-Policy "strict-origin-when-cross-origin" always;
    }
}
```

Замените `example.com` на ваш домен, активируйте конфиг и проверьте синтаксис:

```bash
sudo ln -s /etc/nginx/sites-available/tournament /etc/nginx/sites-enabled/tournament
sudo nginx -t
sudo systemctl reload nginx
```

Выпустите SSL-сертификат через Certbot (он автоматически добавит HTTPS и редирект с HTTP на HTTPS):

```bash
sudo certbot --nginx -d example.com
```

---

## 10. Проверка работы

1. Проверьте API:
   ```bash
   curl https://example.com/api/health
   ```
   Ожидаемый ответ: `{"status":"ok","db":true}`.
2. Откройте `https://example.com/` в браузере и войдите через Discord.
3. В Discord введите `/tournament menu` на сервере с ботом.
4. Просмотр логов при необходимости:
   ```bash
   sudo journalctl -u tournament-bot -f
   sudo journalctl -u tournament-api -f
   ```

---

## 11. Обновление проекта

```bash
cd /opt/tournament-bot
git pull

cd /opt/tournament-bot/backend
.venv/bin/pip install -e .
.venv/bin/alembic upgrade head

cd /opt/tournament-bot/frontend
npm ci
npm run build

sudo systemctl restart tournament-bot tournament-api
```
