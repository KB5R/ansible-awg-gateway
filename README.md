# Gateway

Двухузловой IPv4-шлюз для AmneziaVPN на базе Ansible. Для каждого устройства
можно независимо выбрать вход на Jump и канал до Gateway. Поддерживаются
AmneziaWG 3.1 и Xray VLESS + REALITY.

**[Первый запуск → от установки до импорта профиля](guides/README.md)**

| Руководство | Что внутри |
| --- | --- |
| [Установка](guides/installation.md) | Пакеты для Linux, macOS и Windows, SSH, firewall и обновление |
| [Профили](guides/profiles.md) | Четыре маршрута, смена канала, выдача и отзыв доступа |
| [Настройки REALITY](guides/installation.md#замена-tls-сервиса) | Общий TLS-сервис или отдельный для каждого участка |
| [Проверки](guides/testing.md) | Локальные тесты и проверка выхода через Gateway |

## Архитектура

**Соединения с Jump** открывают устройство и Gateway. Оба межсерверных
канала могут работать одновременно.

```mermaid
flowchart LR
    A["Телефон · AWG"] -->|UDP| J["jump · вход"]
    B["Ноутбук · Xray"] -->|TCP| J
    G["gateway · выход"] -->|"AWG 3.1 · UDP"| J
    G -->|"VLESS Reverse · TCP"| J
```

**Путь клиентского запроса**

```mermaid
flowchart LR
    C["Устройство"] --> J["jump"]
    J -->|"Канал профиля"| G["gateway"]
    G --> S["Сайт"]
    S -.-> G
    G -.-> J
    J -.-> C
```

Сайт видит IPv4 узла Gateway. При обрыве канала его профили теряют доступ.
Автоматического переключения между каналами нет.

### Как работает маршрутизация

| Узел | Задачи |
| --- | --- |
| **Jump** | Принимает подключения, проверяет доступ и направляет трафик в канал профиля |
| **Gateway** | Инициирует AWG и Xray Reverse, обеспечивает выход в интернет |
| **Управляющий компьютер** | Запускает Ansible, хранит реестр, создаёт ключи, ссылки и QR-коды |

На входе AWG профиль определяется по адресу устройства в туннеле, на входе
Xray — по учётной записи VLESS. Можно сменить межсерверный канал отдельного
устройства без замены его ключей. Для смены входного протокола нужен новый профиль.

Xray Reverse передаёт TCP и UDP. Для проверки используйте HTTPS и DNS.
Сквозной ICMP поддерживается на маршруте AWG → AWG. Проект управляет IPv4,
трафик IPv6 находится вне этой схемы.

## Быстрый старт

Нужны две выделенные VPS с Ubuntu 24.04, публичными IPv4 и SSH-доступом
по ключу с правами root или sudo. На управляющем компьютере нужны
[Python, venv и SSH](guides/installation.md#зависимости-управляющей-машины).

```bash
git clone https://github.com/KB5R/Rift.git
cd Rift
./gateway setup
cp -n inventory.ini.example inventory.ini
```

Команда `setup` устанавливает Ansible, коллекции и зависимости для QR в
`.venv`. Все следующие команды выполняются из корня проекта.

В [inventory.ini](inventory.ini.example) заполните `ansible_host`, `ansible_user`,
`ansible_ssh_private_key_file` и `awg_external_interface` для каждой VPS.
Имя внешнего интерфейса указано после `dev` в выводе `ip route show default`.

### Выбор транспортов

По умолчанию оба участка используют AWG. Чтобы включить все четыре маршрута,
выполните `mkdir -p -m 700 local` и создайте файл `local/transports.yml`.

```yaml
client_transports: [awg, xray]
backbone_transports: [awg, xray]
```

| Режим | `client_transports` | `backbone_transports` |
| --- | --- | --- |
| Только AWG | `[awg]` | `[awg]` |
| Оба входа, канал AWG | `[awg, xray]` | `[awg]` |
| Только Xray | `[xray]` | `[xray]` |
| Все четыре маршрута | `[awg, xray]` | `[awg, xray]` |

При первой установке Xray [параметры REALITY](guides/installation.md#настройки-reality)
определяются автоматически. Собственный домен не нужен.

> [!WARNING]
> Установка заменяет правила nftables и отключает вход по паролю через SSH.
> Проверьте доступ по ключу и доступ к консоли провайдера на обоих узлах.

```bash
./gateway install --check-syntax
./gateway install
./gateway validate
```

Первая команда выполняется локально. Следующие две подключаются к серверам.
После изменения набора транспортов повторите установку и проверку.

### Firewall

| Входящий порт на Jump | Источник | Назначение |
| --- | --- | --- |
| 51820/UDP | Устройства | AWG 3.1 |
| 443/TCP | Устройства | Xray REALITY |
| 51821/UDP | Только Gateway | Межсерверный AWG |
| 8443/TCP | Только Gateway | Xray Reverse |

Правила создаются для включённых транспортов. SSH по умолчанию использует
22/TCP на обоих узлах. Если у провайдера есть отдельный firewall, разрешите
там нужные подключения. Входящие порты каналов на Gateway не требуются.

## Профили

`--transport` выбирает один протокол для обоих участков. Для смешанных
маршрутов укажите `--client-transport` и `--backbone` отдельно.

| Устройство → Jump | Gateway → Jump | Выпуск профиля |
| --- | --- | --- |
| AWG | AWG | `./gateway add iphone --transport awg` |
| Xray | Xray Reverse | `./gateway add android --transport xray` |
| AWG | Xray Reverse | `./gateway add laptop --client-transport awg --backbone xray` |
| Xray | AWG | `./gateway add desktop --client-transport xray --backbone awg` |

### Где найти конфигурацию

После `./gateway add iphone --transport awg` на управляющем компьютере появятся
файлы в `local/clients/iphone/`. Xray создаёт только ссылку и QR-код.

| Файл | Как использовать |
| --- | --- |
| `iphone.conf` | Импортировать конфигурацию AWG |
| `iphone.url` | Вставить содержимое файла как ключ в AmneziaVPN |
| `iphone.png` | Открыть на другом экране для сканирования QR |

[Инструкция по импорту](guides/README.md#7-импорт-в-amneziavpn) · [Форматы профилей](guides/profiles.md#импорт-в-amneziavpn)

### Управление доступом

| Действие | Команда |
| --- | --- |
| Сменить канал без перевыпуска | `./gateway route laptop --backbone awg` |
| Показать маршруты без подключения к VPS | `./gateway list` |
| [Последняя активность](guides/profiles.md#последняя-активность) | `./gateway user list` |
| Обновлять отметки раз в минуту | `./gateway user list --watch` |
| Восстановить файлы профиля | `./gateway export iphone` |
| Отозвать доступ | `./gateway remove iphone` |

### Применить настройки одного транспорта

| Задача | Команда |
| --- | --- |
| Обновить конфигурацию установленного Xray | `./gateway apply xray` |
| Обновить конфигурацию установленного AWG | `./gateway apply awg` |
| Установить систему, изменить входы, каналы, порты или TLS | `./gateway install` |

Для `add`, `route` и `remove` достаточно одной команды. Вход профиля определяет,
какая роль обновит Jump. Например, для **Xray → AWG** меняется конфигурация
Xray. Повторно запускать `apply` не требуется.

[Как работает точечное применение](guides/installation.md#точечное-применение)

## Смена TLS-сервиса Xray

По умолчанию оба участка используют `www.googletagmanager.com`. Сервис
можно заменить сразу для обоих участков или отдельно для каждого.
Подставьте реальные имена вместо учебных адресов в примерах.

| Область | Команда |
| --- | --- |
| Оба участка, сброс раздельных настроек | `./gateway tls tls.example.org` |
| Устройство → Jump | `./gateway tls client.example.org --scope client` |
| Gateway → Jump | `./gateway tls reverse.example.org --scope backbone` |

После выбора выполните `./gateway install` и `./gateway validate`.
Если изменилось имя **клиентского входа**, повторите `./gateway export <имя>`
для профилей Xray и импортируйте их заново. При смене только Xray Reverse
профили устройств остаются прежними. [Проверка TLS и ручная настройка](guides/installation.md#замена-tls-сервиса).

## Обновление и резервная копия

Храните защищённую копию `local/` и `inventory.ini`. Реестр содержит приватные
ключи, а ссылки и QR-коды дают доступ к Gateway. Не прикладывайте их к issue.

Перед обновлением ознакомьтесь с [миграцией каналов](guides/installation.md#выбор-каналов-и-обновление).
После обновления зависимостей повторите `./gateway setup`. Для проверки установки
используйте `./gateway validate` и [проверки с устройства](guides/testing.md).

## Лицензия

[Apache License 2.0](LICENSE)
