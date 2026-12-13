# ansible-awg-gateway

Двухузловой IPv4-шлюз для **AmneziaVPN**. Устройства подключаются к `jump`
через AmneziaWG 3.1 или Xray VLESS + REALITY. В интернет они выходят через
`gateway`. Ansible управляет обоими узлами, правилами nftables и профилями.

[Архитектура](#архитектура) · [Установка](#установка) · [Настройка](#настройка) · [Команды](#команды) · [Проверки](#проверки-и-ограничения)

## Архитектура

**Оба межсерверных соединения всегда открывает `gateway`.** Клиентское устройство
и выходной сервер подключаются к одному входному узлу с разных сторон.

```mermaid
flowchart LR
    A["Телефон · AWG"] -->|UDP| J["jump · вход"]
    B["Ноутбук · Xray"] -->|TCP| J
    G["gateway · выход"] -->|"AWG 3.1 · UDP"| J
    G -->|"VLESS Reverse · TCP"| J
```

Для каждого профиля выбирается один из активных каналов. Сайт видит
публичный IPv4 узла `gateway`. При обрыве канала правила на `jump` блокируют
прямой выход клиентского трафика в интернет.

```mermaid
flowchart LR
    C["Устройство"] --> J["jump"]
    J -->|"Канал профиля"| G["gateway"]
    G --> S["Сайт"]
    S -.-> G
    G -.-> J
    J -.-> C
```

### Как выбрать транспорт

| Параметр | Что выбирает |
| --- | --- |
| `client_transports` в YAML | Доступные входы на `jump` |
| `backbone_transports` в YAML | Каналы, которые `gateway` устанавливает одновременно |
| `--client-transport` | Вход конкретного устройства |
| `--backbone` | Межсерверный канал конкретного профиля |
| `--transport` | Один и тот же протокол на обоих участках |

> [!IMPORTANT]
> Значение `--transport` изменилось. Теперь `--transport xray` означает **Xray на обоих
> участках**. Для прежней связки Xray → AWG укажите
> `--client-transport xray --backbone awg`. Сокращение нельзя смешивать с отдельными флагами.

По умолчанию доступен AWG на обоих участках. Если при выпуске нового профиля
пропустить один из двух отдельных флагов, используется первый элемент
соответствующего списка. При отказе канала его клиенты теряют доступ.
Автоматического перехода на другой канал нет.

| Вход устройства | Канал от gateway к jump | Как передаются запросы |
| --- | --- | --- |
| AWG 3.1 | AWG 3.1 | Маршрутизация IPv4 и NAT на gateway |
| Xray | AWG 3.1 | Маркированные соединения Xray через AWG и NAT |
| AWG 3.1 | Xray Reverse | Перехват TCP и UDP через TPROXY на jump |
| Xray | Xray Reverse | Проксирование TCP и UDP через обратное соединение |

В режиме Xray Reverse выходные соединения открывает процесс Xray на
`gateway`. Через прокси передаются TCP и UDP. Для проверки этого режима
используйте HTTPS и DNS. Сквозной ICMP поддерживается в связке AWG с AWG.
IPv6 устройств находится вне этой схемы.

## Установка

| Где | Требования |
| --- | --- |
| Управляющая машина | Компьютер с копией репозитория, Python, `venv` и SSH-клиентом |
| `jump` и `gateway` | Две выделенные VPS с Ubuntu 24.04, публичными IPv4, доступом по SSH-ключу и правами root или sudo |
| Телефон или ПК | AmneziaVPN для импорта профиля |

> [!WARNING]
> Установка на VPS заменяет весь набор правил nftables и отключает парольный SSH.
> Сначала проверьте вход по ключу на оба узла и доступ к консоли провайдера.

### Зависимости управляющей машины

Выберите ОС **компьютера, с которого запускаете плейбуки**. Выполните команды
в терминале из корня репозитория. Для нового окружения рекомендуем Python
3.12–3.14. [Совместимость Ansible и Python](https://docs.ansible.com/projects/ansible/latest/reference_appendices/release_and_maintenance.html)

<details open>
<summary><strong>CachyOS · Arch Linux · EndeavourOS · Manjaro</strong></summary>

```bash
sudo pacman -S --needed python python-pip openssh ca-certificates
```

[Виртуальные окружения в Arch Linux](https://wiki.archlinux.org/title/Python/Virtual_environment)

</details>

<details>
<summary><strong>Ubuntu 24.04 · Debian 13 · Linux Mint 22 · Pop!_OS 24.04</strong></summary>

```bash
sudo apt update
sudo apt install python3 python3-venv openssh-client ca-certificates
```

Для Debian 12 со штатным Python 3.11 команда та же. `pip` подберёт
совместимую версию Ansible в пределах требований проекта.
[Ubuntu](https://packages.ubuntu.com/search?keywords=python3-venv) · [Debian](https://packages.debian.org/search?keywords=python3-venv)

</details>

<details>
<summary><strong>Fedora Workstation · Fedora Server</strong></summary>

```bash
sudo dnf install python3 python3-pip openssh-clients ca-certificates
```

[Python и pip в Fedora](https://developer.fedoraproject.org/tech/languages/python/pypi-installation.html)

</details>

<details>
<summary><strong>RHEL 9.4+ · Rocky Linux 9.4+ · AlmaLinux 9.4+</strong></summary>

Установите Python 3.12 параллельно системному Python и создайте окружение
этой версией. Далее используйте обычную команду `./gateway setup`.

```bash
sudo dnf install python3.12 python3.12-pip openssh-clients ca-certificates
python3.12 -m venv .venv
```

[Python 3.12 в RHEL 9](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/9/html-single/installing_and_using_dynamic_programming_languages/installing_and_using_dynamic_programming_languages)

</details>

<details>
<summary><strong>macOS · Homebrew</strong></summary>

В терминале с настроенным Homebrew используйте установленный им Python.
SSH-клиент входит в macOS.

```bash
brew install python@3.13
"$(brew --prefix python@3.13)/bin/python3.13" -m venv .venv
```

</details>

<details>
<summary><strong>Windows 11 · WSL 2</strong></summary>

В PowerShell от имени администратора установите Ubuntu. При необходимости
перезагрузите компьютер и завершите создание пользователя Linux.

```powershell
wsl --install -d Ubuntu-24.04
```

Откройте Ubuntu, разместите проект и SSH-ключи в домашнем каталоге Linux.
Далее выполняйте команды для Ubuntu и все команды `./gateway` внутри WSL.
[Установка WSL](https://learn.microsoft.com/windows/wsl/install)

</details>

### Подготовка проекта

Для всех систем после установки пакетов выполните от обычного пользователя:

```bash
./gateway setup
./gateway install --check-syntax --inventory inventory.ini.example
```

`./gateway setup` работает локально. Команда создаёт `.venv`, устанавливает
Python-пакеты из [requirements-controller.txt](requirements-controller.txt),
проверяет зависимости через `pip check` и устанавливает коллекции из
[collections/requirements.yml](collections/requirements.yml) в `.venv/collections`.
Для первой установки нужен доступ к PyPI и Ansible Galaxy.

| Зависимость | Для чего нужна |
| --- | --- |
| `ansible-core` | Запуск плейбуков через Python |
| `cryptography` | Генерация ключей X25519 |
| `qrcode[pil]` | Создание QR-кодов в PNG |
| `ansible.posix`, `community.general` | Настройка сети, сборка и загрузка модуля AWG |

После обновления проекта или прерванной установки повторите `./gateway setup`.
Команда использует существующее окружение. В новом терминале достаточно
перейти в каталог проекта и вызвать `./gateway` с нужной командой.

### Настройка

Создайте локальный inventory из примера. Ключ `-n` сохраняет существующий файл.

```bash
cp -n inventory.ini.example inventory.ini
```

В `inventory.ini` заполните `ansible_host`, `ansible_user`, путь к SSH-ключу
и `awg_external_interface` для каждого узла. Имя интерфейса указано после
`dev` в выводе `ip route show default`. В каждой группе должен быть один узел.

Команда `./gateway` запускает Python из `.venv` и вызывает модуль Ansible из
этого окружения. Она работает без активации окружения. Для запуска этапов
вручную используйте `.venv/bin/python -m ansible.cli.playbook`.

По умолчанию включён AWG на обоих участках. Общие значения находятся в
[group_vars/all.yml](group_vars/all.yml). Для локальных настроек создайте
каталог `mkdir -p -m 700 local` и файл `local/transports.yml`. Команда
`./gateway` автоматически передаёт этот файл Ansible. При ручном запуске
добавьте `-e @local/transports.yml`. Файл исключён из Git.

### Два входа и два одновременных канала

Для стандартного режима AWG → AWG достаточно значений по умолчанию.
Чтобы использовать все четыре комбинации из раздела [Команды](#команды),
создайте `local/transports.yml` со следующими параметрами.

```yaml
client_transports: [awg, xray]
backbone_transports: [awg, xray]
```

### Xray без собственного домена

Покупать домен и выпускать сертификаты для Jump, Gateway или телефонов не нужно.
Администратор один раз выбирает доступный с Jump HTTPS-сервис, который можно
использовать для [REALITY](https://github.com/XTLS/REALITY/blob/main/README.en.md).
Подойдёт, например, сайт на поддомене, выданном хостингом. Владелец сервиса
обслуживает сертификат. Устройству достаточно импортировать готовый профиль.

Перед установкой замените демонстрационное имя на имя сервиса и выполните

```bash
./gateway tls tls.example.org
```

Команда с управляющего компьютера проверяет сертификат для имени, TLS 1.3 и
HTTP/2 на TCP 443. Она сохраняет имя и один публичный IPv4 в `local/tls.json`.
Проверка с компьютера не гарантирует доступность сервиса с Jump. Если адрес
изменился, повторите команду и `./gateway install`. При смене имени обновите
и импортируйте заново профили Xray. Оба входа REALITY используют одно имя.

Для ручной настройки можно по-прежнему указать `xray_server_name` и
`xray_target_ip` вместе в `local/transports.yml`. Эти значения имеют приоритет.
При прямом запуске Ansible передавайте `-e @local/tls.json` перед
`-e @local/transports.yml`, если используете автоматически сохранённый файл.

### Выбор каналов и обновление

Для режима только Xray задайте `client_transports: [xray]`. Для единственного межсерверного
канала задайте `backbone_transports: [awg]` или `backbone_transports: [xray]`.

**Обновление существующей установки.** Если раньше использовался
`backbone_transport: xray`, оставьте эту строку при добавлении списка.
Записи без поля `backbone` при первом развёртывании получат прежнее значение
`backbone_transport` (по умолчанию `awg`). Когда список отсутствует, этот
параметр по-прежнему включает единственный канал. Перед обновлением сделайте
резервную копию `local/`. Затем выполните `./gateway install` и проверьте `./gateway list`.
Если канал отключён, закреплённые за ним профили сохраняются в реестре.
Верните канал или переназначьте профили через `./gateway route`.

### Firewall и порты

| Порт по умолчанию | Источник | Когда открыт |
| --- | --- | --- |
| 22/TCP | Администратор | SSH на обоих узлах |
| 51820/UDP | Устройства | Включён вход AWG |
| 443/TCP | Устройства | Включён вход Xray |
| 51821/UDP | Только адрес gateway | Включён backbone AWG |
| 8443/TCP | Только адрес gateway | Включён Xray Reverse |

Для Xray на `jump` служебный порт TPROXY доступен через внутреннюю
маршрутизацию. У `gateway` нет входящего правила для нового соединения
backbone. Служебное соединение REALITY к TLS-узлу и ответы подключённым
устройствам отделены от пользовательского выхода.

### Развёртывание

```bash
./gateway install --check-syntax
./gateway install
./gateway validate
```

Первая команда проверяет синтаксис локально. Следующие две работают с VPS.
Установка выполняется последовательно на узлах. Перед применением nftables
проверяется синтаксис, после применения Ansible открывает новый SSH-сеанс.
При потере доступа прежние правила восстанавливаются по таймеру через 120 с.
Откат относится к firewall. Смена транспорта может прервать текущие сеансы.

После изменения набора транспортов повторите полный `./gateway install`.
Ansible остановит отключённые службы и применит правила выбранного режима.
Существующие записи устройств сохраняются. Повторное включение входа
возвращает доступ его действующим клиентам.

## Команды

Для каждого устройства и транспорта используйте уникальное имя.
Команды выпускают профиль доступа. AWG использует пару ключей X25519,
VLESS использует UUID и публичные параметры REALITY. Клиентский сертификат
X.509 для этих двух протоколов не требуется.

### Выпустить профиль

При стандартной установке доступна первая команда. В режиме с двумя
входами и двумя каналами все четыре профиля могут работать одновременно.

```bash
./gateway add iphone --transport awg
./gateway add android --transport xray
./gateway add laptop --client-transport awg --backbone xray
./gateway add desktop --client-transport xray --backbone awg
```

| Профиль | Устройство → jump | Канал, открытый gateway |
| --- | --- | --- |
| `iphone` | AWG | AWG |
| `android` | Xray | Xray Reverse |
| `laptop` | AWG | Xray Reverse |
| `desktop` | Xray | AWG |

### Сменить канал существующего профиля

```bash
./gateway route laptop --backbone awg
./gateway list
```

Вход на `jump`, ключи и адрес устройства сохраняются. Повторный импорт на
устройстве не требуется. Для AWG выбор канала привязан к внутреннему IPv4
профиля в наборах nftables. Для Xray выбор привязан к учётной записи VLESS.
После изменения правил действующие соединения могут потребовать переподключения.

### Управлять доступом

| Действие | Команда |
| --- | --- |
| Показать справку по выпуску | `./gateway add --help` |
| Показать все профили | `./gateway list` |
| Восстановить файлы профиля | `./gateway export android` |
| Отозвать доступ и удалить локальные файлы | `./gateway remove android` |

Повторное добавление с тем же именем и маршрутом сохраняет ключи или UUID.
Смена входа устройства требует отдельного имени. Изменение состава пользователей
Xray перезапускает службу на `jump`, включая обратное соединение, если оно
включено. AWG синхронизирует список через `awg syncconf`.

### Импорт в AmneziaVPN

Файлы находятся в `local/clients/<имя>/`.

| Формат | AWG | Xray |
| --- | --- | --- |
| `.conf` | Конфигурация AWG | — |
| `.url` | Ссылка `vpn://` | Ссылка `vless://` |
| `.png` | QR с текстом профиля | QR со ссылкой VLESS |

В AmneziaVPN выберите добавление подключения по ключу и вставьте содержимое
`.url`. Для AWG доступен также импорт файла `.conf`. При использовании QR
сканируйте его только на устройстве владельца. После изменения публичного
адреса, имени TLS или порта повторите экспорт и импорт на устройстве.

Реестр `local/state.json` содержит приватные ключи. Храните защищённую
резервную копию всего `local/`. Файлы профилей, QR и ссылки дают доступ
к Gateway. Каталог `local/`, файл `inventory.ini` и `.venv/` исключены из Git.

## Проверки и ограничения

На 13 декабря 2026 года для установки закреплён
[Xray-core v26.11.9](https://github.com/XTLS/Xray-core/releases/tag/v26.11.9)
с SHA-256 для Linux amd64 и arm64. Формат VLESS сверялся с
[импортом AmneziaVPN 5.1.1.10](https://github.com/amnezia-vpn/amnezia-client/blob/5.1.1.10/client/core/utils/serialization/vless.cpp).
Управление обратным каналом описано в документации
[VLESS inbound](https://xtls.github.io/en/config/inbounds/vless.html) и
[VLESS outbound](https://xtls.github.io/en/config/outbounds/vless.html).

Локальный тест использует временный реестр, проверяет повторный выпуск,
отзыв, конфигурации Xray и загрузку nftables в изолированных сетевых
пространствах Linux. Требуются `unshare`, `nft` и распакованный бинарник Xray.

```bash
.venv/bin/python checks/transports.py /path/to/xray
```

На локальном стенде проверены HTTP и UDP для четырёх профилей одновременно.
При поочерёдном отключении каналов новые HTTP-запросы проходили только
у профилей работающего канала. Стенд использовал настоящий Xray
и пары veth вместо криптографического AWG. Проверка `./gateway validate` для
Reverse подтверждает состояние службы и TCP-соединения. Для приёмки
нужно проверить импорт на устройстве, DNS, загрузку по HTTPS и совпадение
внешнего IPv4 с адресом `gateway` в каждом выбранном режиме.

### Что известно о фильтрации

[AWG 3.1](https://docs.amnezia.org/documentation/amnezia-wg/) и
[REALITY](https://xtls.github.io/en/config/transports/reality.html)
используют разные способы защиты транспортного соединения. У них общий
адрес входа. Фильтрация адреса может затронуть оба варианта. В
[полевом отчёте от 8 декабря 2026 года](https://github.com/XTLS/Xray-core/discussions/7598)
описаны сбои на нескольких сетях. Авторы не смогли установить, на каком
оборудовании происходила фильтрация. Незаметность для сканеров и стабильность
на конкретном провайдере требуют отдельных измерений.

## Лицензия

[Apache License 2.0](LICENSE).
