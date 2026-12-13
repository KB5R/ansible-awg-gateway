[← Gateway](../README.md)

# Проверки и ограничения

На 13 декабря 2026 года для установки закреплён
[Xray-core v26.11.9](https://github.com/XTLS/Xray-core/releases/tag/v26.11.9)
с SHA-256 для Linux amd64 и arm64. Формат VLESS сверялся с
[импортом AmneziaVPN 5.1.1.10](https://github.com/amnezia-vpn/amnezia-client/blob/5.1.1.10/client/core/utils/serialization/vless.cpp).
Управление обратным каналом описано в документации
[VLESS inbound](https://xtls.github.io/en/config/inbounds/vless.html) и
[VLESS outbound](https://xtls.github.io/en/config/outbounds/vless.html).

## Локальные проверки

После `./gateway setup` из корня проекта запустите проверки параметров TLS.
Они используют тестовые ответы и не подключаются к VPS.

```bash
.venv/bin/python -m unittest discover -s checks
./gateway install --check-syntax --inventory inventory.ini.example
```

Тест маршрутов использует временный реестр, проверяет повторный выпуск,
отзыв, конфигурации Xray и загрузку nftables в изолированных сетевых
пространствах Linux. Требуются `unshare`, `nft` и распакованный бинарник Xray.

```bash
.venv/bin/python checks/transports.py /path/to/xray
```

## Проверка с устройства

На локальном стенде проверены HTTP и UDP для четырёх профилей одновременно.
При поочерёдном отключении каналов новые HTTP-запросы проходили только
у профилей работающего канала. Стенд использовал настоящий Xray
и пары veth вместо криптографического AWG. Проверка `./gateway validate` для
Reverse подтверждает состояние службы и TCP-соединения. Для приёмки
нужно проверить импорт на устройстве, DNS, загрузку по HTTPS и совпадение
внешнего IPv4 с адресом `gateway` в каждом выбранном режиме.

## Что известно о фильтрации

[AWG 3.1](https://docs.amnezia.org/documentation/amnezia-wg/) и
[REALITY](https://xtls.github.io/en/config/transports/reality.html)
используют разные способы защиты транспортного соединения. У них общий
адрес входа. Фильтрация адреса может затронуть оба варианта. В
[полевом отчёте от 8 декабря 2026 года](https://github.com/XTLS/Xray-core/discussions/7598)
описаны сбои на нескольких сетях. Авторы не смогли установить, на каком
оборудовании происходила фильтрация. Незаметность для сканеров и стабильность
на конкретном провайдере требуют отдельных измерений.
