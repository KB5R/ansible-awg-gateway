# Gateway

Двухузловой IPv4-шлюз для AmneziaVPN на базе Ansible. Для каждого устройства
можно независимо выбрать вход на Jump и канал до Gateway. Поддерживаются
AmneziaWG 3.1 и Xray VLESS + REALITY.

[Установка по ОС](guides/installation.md) · [Профили и маршруты](guides/profiles.md) · [Проверки](guides/testing.md) · [Apache 2.0](LICENSE)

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

## Быстрый старт

Нужны две выделенные VPS с Ubuntu 24.04, публичными IPv4 и SSH-доступом
по ключу с правами root или sudo. На управляющем компьютере нужны
[Python, venv и SSH](guides/installation.md#зависимости-управляющей-машины).

```bash
./gateway setup
cp -n inventory.ini.example inventory.ini
```

В `inventory.ini` укажите адреса, SSH-пользователей, ключи и сетевые интерфейсы.
По умолчанию оба участка используют AWG. Чтобы включить все четыре маршрута,
выполните `mkdir -p -m 700 local` и создайте файл `local/transports.yml`.

```yaml
client_transports: [awg, xray]
backbone_transports: [awg, xray]
```

При первой установке Xray [параметры REALITY](guides/installation.md#настройки-reality)
определяются автоматически. Собственный домен не нужен.

> [!WARNING]
> Установка заменяет правила nftables и отключает вход по паролю через SSH.
> Проверьте доступ по ключу и доступ к консоли провайдера на обоих узлах.

```bash
./gateway install
./gateway validate
```

## Профили

`--transport` выбирает один протокол для обоих участков. Для смешанных
маршрутов укажите `--client-transport` и `--backbone` отдельно.

| Устройство → Jump | Gateway → Jump | Выпуск профиля |
| --- | --- | --- |
| AWG | AWG | `./gateway add iphone --transport awg` |
| Xray | Xray Reverse | `./gateway add android --transport xray` |
| AWG | Xray Reverse | `./gateway add laptop --client-transport awg --backbone xray` |
| Xray | AWG | `./gateway add desktop --client-transport xray --backbone awg` |

В AmneziaVPN отсканируйте QR-код или импортируйте ссылку из
`local/clients/<имя>/`. Храните резервную копию `local/` в защищённом месте.
В каталоге находятся приватные ключи и профили доступа.

| Действие | Команда |
| --- | --- |
| Сменить канал без перевыпуска | `./gateway route laptop --backbone awg` |
| Показать маршруты | `./gateway list` |
| Восстановить файлы профиля | `./gateway export iphone` |
| Отозвать доступ | `./gateway remove iphone` |
