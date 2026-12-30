"""EN: desktop-hdd-stats: SMART data of home PCs -> PostgreSQL, Prometheus /metrics and Telegram.
RU: Данные SMART домашних ПК -> PostgreSQL, Prometheus /metrics и Telegram.
"""
# EN: The one version of the project: the PC agent (VERSION in agent/hdd-agent) carries the same one,
#   tests/test_version.py checks that they match (so the image does not build otherwise).
# RU: Единственная версия проекта: у агента на ПК (VERSION в agent/hdd-agent) та же самая,
#   совпадение проверяет tests/test_version.py (иначе образ не соберётся).
__version__ = "1.5.1"
