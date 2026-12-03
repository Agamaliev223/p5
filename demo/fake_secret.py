"""Учебный файл для демонстрации сканера секретов.

Токен фальшивый: префикс P5DEMO- заведён отдельным правилом в .gitleaks.toml,
поэтому GitHub push protection его не блокирует, а gitleaks находит.
"""

TOKEN = "P5DEMO-ABCDEF1234"
