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
| `cryptography` | Генерация ключей X25519 |
| `qrcode[pil]` | Создание QR-кодов в PNG |
| `ansible.posix`, `community.general` | Настройка сети, сборка и загрузка модуля AWG |

После обновления проекта или прерванной установки повторите `./gateway setup`.
Команда использует существующее окружение. В новом терминале достаточно
перейти в каталог проекта и вызвать `./gateway` с нужной командой.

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

При первом `./gateway install` с Xray узел Jump проверяет сертификат,
TLS 1.3 и HTTP/2 на `www.googletagmanager.com:443`. Имя взято из
[документации Amnezia](https://docs.amnezia.org/ru/documentation/instructions/xray-settings/).
Оба подключения REALITY используют одно имя. Сайт не передаёт пользовательский трафик.
Это внешний сервис, его доступность зависит от сети Jump.

После успешной проверки Ansible сохраняет имя и IPv4 в `local/tls.json`.
При повторном запуске CLI использует сохранённый адрес для Xray и nftables.
Если проверка при первой установке не пройдёт, развёртывание остановится
до изменения SSH и firewall. Для AWG без Xray запросов к сервису нет.

### Другой сервис или обновление адреса

Чтобы заменить сервис или повторно определить IPv4, укажите DNS-имя вместо
`tls.example.org`. Эта команда проверяет сервис с управляющего компьютера.
Убедитесь, что адрес доступен и с Jump.

```bash
./gateway tls tls.example.org
./gateway install
```

При смене имени повторите экспорт и импорт профилей Xray. Если изменился
только IPv4 сервиса, профили остаются действительными.

Для ручной настройки задайте оба поля `xray_server_name` и `xray_target_ip`
в `local/transports.yml`. Они имеют приоритет над `local/tls.json`.
При прямом запуске Ansible передавайте существующие файлы в том же порядке,
сначала `-e @local/tls.json`, затем `-e @local/transports.yml`.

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
