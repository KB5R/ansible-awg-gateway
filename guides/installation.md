[← Gateway](../README.md)

# Установка

| Где | Требования |
| --- | --- |
| Управляющая машина | Компьютер с копией репозитория, Python, `venv` и SSH-клиентом |
| `jump` и `gateway` | Две выделенные VPS с Ubuntu 24.04, публичными IPv4, доступом по SSH-ключу и правами root или sudo |
| Телефон или ПК | AmneziaVPN для импорта профиля |

> [!WARNING]
> Установка на VPS заменяет весь набор правил nftables и отключает парольный SSH.
> Сначала проверьте вход по ключу на оба узла и доступ к консоли провайдера.

## Зависимости управляющей машины

Выберите ОС **компьютера, с которого запускаете плейбуки**. Выполните команды
в терминале из корня репозитория. Для нового окружения рекомендуем Python
3.12–3.14. [Совместимость Ansible и Python](https://docs.ansible.com/projects/ansible/latest/reference_appendices/release_and_maintenance.html)

<details>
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

В Debian 12 штатный Python 3.11 совместим с веткой `ansible-core` 2.19.
Её поддержка завершилась в ноябре 2026 года. Для новой установки используйте
Python 3.12 или новее в отдельном окружении. Например, если на компьютере
уже установлен Python 3.13, выполните `python3.13 -m venv .venv` до запуска
`./gateway setup`. Системный Python менять не требуется.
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

## Подготовка проекта

Для всех систем после установки пакетов выполните от обычного пользователя.

```bash
./gateway setup
./gateway install --check-syntax --inventory inventory.ini.example
```

`./gateway setup` работает локально. Команда создаёт `.venv`, устанавливает
Python-пакеты из [requirements-controller.txt](../requirements-controller.txt),
проверяет зависимости через `pip check` и устанавливает коллекции из
[collections/requirements.yml](../collections/requirements.yml) в `.venv/collections`.
Для первой установки нужен доступ к PyPI и Ansible Galaxy.

| Зависимость | Для чего нужна |
| --- | --- |
| `ansible-core` | Запуск плейбуков через Python |
| `PyYAML` | Чтение настроек транспортов при смене TLS-сервиса |
| `Jinja2` | Шаблоны Ansible и локальные проверки конфигураций |
| `cryptography` | Генерация ключей X25519 |
| `qrcode[pil]` | Создание QR-кодов в PNG |
| `ansible.posix`, `community.general` | Настройка сети, сборка и загрузка модуля AWG |

Команда `setup` выбирает ветку `ansible-core` по версии Python в `.venv`.
Для Python 3.12 используется 2.21, для Python 3.13 и 3.14 — 2.22.
[Сроки поддержки и совместимость](https://docs.ansible.com/projects/ansible/latest/reference_appendices/release_and_maintenance.html)
относятся к управляющему компьютеру. Для запуска на VPS отдельная установка Ansible не нужна.

После обновления проекта или прерванной установки повторите `./gateway setup`.
Команда использует существующее окружение. В новом терминале достаточно
перейти в каталог проекта и вызвать `./gateway` с нужной командой.

Если `pip check` сообщает о конфликте с системным пакетом `ansible`,
проверьте `include-system-site-packages` в `.venv/pyvenv.cfg`. Если указано
`true`, выйдите из активного окружения, сохраните его резервную копию за
пределами проекта и создайте изолированное окружение командой
`python3 -m venv .venv`. Повторите `./gateway setup` и проверьте результат
командой `.venv/bin/python -m pip check`.

## Настройка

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
[group_vars/all.yml](../group_vars/all.yml). Для локальных настроек выполните
`mkdir -p -m 700 local` и создайте файл `local/transports.yml`. Команда
`./gateway` автоматически передаёт этот файл Ansible. При ручном запуске
добавьте `-e @local/transports.yml`. Файл исключён из Git.

## Два входа и два одновременных канала

Для стандартного режима AWG → AWG достаточно значений по умолчанию.
Чтобы использовать все четыре комбинации из раздела [Профили](../README.md#профили),
создайте `local/transports.yml` со следующими параметрами.

```yaml
client_transports: [awg, xray]
backbone_transports: [awg, xray]
```

## Настройки REALITY

По умолчанию используется `www.googletagmanager.com`. Это имя приведено в
[документации Amnezia](https://docs.amnezia.org/ru/documentation/instructions/xray-settings/).
Оба участка могут использовать один TLS-сервис или разные. Адрес Jump остаётся
видимым. Пользовательский трафик через TLS-сервис не проходит.

При `./gateway install` Jump проверяет сертификат для каждого активного имени,
TLS 1.3 и HTTP/2 на TCP 443. Для первого запуска без ручных настроек Jump
выбирает публичный IPv4 и сохраняет его на контроллере в `local/tls.json`.
Дальнейшие установки проверяют закреплённый адрес. При ошибке проверка
останавливает установку до изменения SSH и firewall. Для AWG без Xray запросов
к TLS-сервису нет.

### Замена TLS-сервиса

Замените примеры на доступные с Jump имена без схемы, порта или пути.
Для разных сервисов на входе и на обратном канале выполните

```bash
./gateway tls client.example.org --scope client
./gateway tls reverse.example.org --scope backbone
./gateway install
./gateway validate
```

Можно выполнить только одну из двух команд `tls`. Она меняет выбранный
участок и сохраняет настройки другого. Команда без `--scope` (или с
`--scope both`) устанавливает один сервис для обоих участков и удаляет
раздельные настройки. Чтобы вернуться к общему значению проекта, выполните

```bash
./gateway tls www.googletagmanager.com
./gateway install
./gateway validate
```

Команда `tls` проверяет имя и выбирает IPv4 на управляющем компьютере.
Если проверка не удалась, файл остаётся прежним. Успешная команда меняет
локальные параметры. Выполните установку до управления профилями. Если Jump
не может подключиться к выбранному адресу, верните предыдущие параметры
или выберите другой сервис и повторите установку.

| Что изменилось | Что сделать на устройствах |
| --- | --- |
| Имя на входе Xray | Повторить `./gateway export <имя>` и импорт для каждого устройства с входом Xray |
| Только имя Xray Reverse | Дождаться восстановления канала, профили сохраняются |
| Только IPv4 сервиса | Повторный импорт не нужен |

Если адрес устарел, повторите `./gateway tls` с тем же именем и областью,
затем `./gateway install`. В nftables для служебных подключений Xray на Jump
попадут только адреса активных участков.

### Ручная настройка

Для общего сервиса можно по-прежнему задать пару `xray_server_name` и
`xray_target_ip` в `local/transports.yml`. Отдельные настройки имеют приоритет
над общей парой. Для полностью ручной конфигурации используйте такой формат.

```yaml
xray_tls_overrides:
  client:
    xray_server_name: client.example.org
    xray_target_ip: 192.0.2.21
  backbone:
    xray_server_name: reverse.example.org
    xray_target_ip: 192.0.2.22
```

Учебные адреса из примера нужно заменить публичными IPv4 TLS-сервисов.
Используйте один способ управления. Команда `tls` не перезаписывает настройки
из `local/transports.yml`. При переходе на ручную настройку перенесите
`local/tls.json` в защищённую резервную копию вне проекта. При прямом запуске
Ansible передавайте существующие файлы в порядке `-e @local/tls.json`,
затем `-e @local/transports.yml`.

## Выбор каналов и обновление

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

## Firewall и порты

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

## Развёртывание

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

## Источники и версии компонентов

Ссылки, теги и SHA-256 находятся в [переменных AWG](../roles/awg/defaults/main.yml)
и [переменных Xray](../roles/xray/defaults/main.yml). При установке Ansible
проверяет каждую загрузку до распаковки. Git на VPS для получения AWG не нужен.

| Компонент | Откуда берётся и как устанавливается |
| --- | --- |
| `awg` и `awg-quick` на x86_64 | [Релиз AWG Tools](https://github.com/amnezia-vpn/amneziawg-tools/releases), ZIP с пометкой Ubuntu 22.04 |
| Утилиты на ARM64 | Сборка из [архива исходников AWG Tools](https://github.com/amnezia-vpn/amneziawg-tools/tags) того же тега |
| Файлы systemd для AWG | Из каталога `src/systemd` в архиве исходников AWG Tools на обеих архитектурах |
| Модуль AWG | [Архив исходников модуля](https://github.com/amnezia-vpn/amneziawg-linux-kernel-module/tags), сборка DKMS под ядро VPS |
| Xray | [Релиз Xray-core](https://github.com/XTLS/Xray-core/releases), ZIP для архитектуры VPS |

При обновлении меняйте тег и контрольные суммы всех соответствующих архивов
вместе. Для AWG Tools это ZIP с утилитами и `tar.gz` с исходниками.
Новая установка потребует сборки модуля ядра даже при использовании готовых
утилит. Для уже зарегистрированной версии DKMS роль пропускает загрузку
исходников модуля и проверяет наличие сборки для текущего ядра.

## Точечное применение

После установки можно применить конфигурацию одного транспорта. Например,
после изменения `xray_user_activity` выполните

```bash
./gateway apply xray
```

Для настроек AWG используйте `./gateway apply awg`. Команда работает на Jump
и затрагивает Gateway только при использовании выбранного транспорта
между серверами. При изменении конфигурации служба может перезапуститься.
Оба участка Xray на Jump обслуживает один процесс.

Перед применением на каждом узле Ansible читает существующий реестр и сравнивает
ожидаемые правила с файлом `/etc/nftables.conf`. При расхождении выполнение
на этом узле останавливается. Сравнение файла не проверяет правила в памяти ядра.
Команда не устанавливает пакеты, не собирает модуль AWG, не меняет настройки
SSH, sysctl и nftables, не создаёт ключи и не отключает другие транспорты.

Для первой установки, обновления бинарных файлов, смены TLS, адресов,
портов, входов или каналов используйте `./gateway install`.
После изменений проверьте оба узла через `./gateway validate`.
