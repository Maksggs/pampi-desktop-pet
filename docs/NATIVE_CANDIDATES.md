# Проверочные сборки

Матрица `Verify Pampi` собирает программу отдельно на каждой целевой ОС.
Она не создаёт релизов. Локально из корня проекта под Python 3.12:

```text
python -m pip install . PyInstaller==6.12.0
python packaging/build_candidate.py
python packaging/archive_candidate.py --platform <linux-x64|windows-x64|macos-arm64>
```

| Система проверки | В архиве | Пробный запуск |
| --- | --- | --- |
| Ubuntu 24.04 x64 | `Pampi-linux-x64-test.tar.gz` | `Pampi/Pampi` |
| Windows x64 | `Pampi-windows-x64-test.zip` | `Pampi\Pampi.exe` |
| macOS 15 Apple Silicon | `Pampi-macos-arm64-test.zip` | `Pampi.app` |

Архив и SHA-256 лежат в `dist/candidate/archives/`. Рядом с программой
должны остаться штатные файлы пакета. Команда не ставит приложение в
систему и не включает автозапуск. На macOS используется
[сборка приложения PyInstaller](https://pyinstaller.org/en/v6.12.0/usage.html)
и [упаковка приложения через ditto](https://developer.apple.com/documentation/xcode/packaging-mac-software-for-distribution),
чтобы сохранить структуру фреймворков. Подписи разработчика и
нотаризации нет; отладочная подпись PyInstaller не заменяет их.

Проверка запускает базовое окно и игровую сцену без активного дисплея
до упаковки и после распаковки в новую временную папку. Это проверяет
загрузку ресурсов, Qt и возможность открыть окно, но не поведение на
настоящем рабочем столе. До релиза нужны натурные проверки фокуса,
кликов через прозрачность, масштабирования, меню/трея, повторного
запуска и удаления, а также проверка скачанного пакета на чистой ОС.
Windows и macOS пока не считаются проверенными платформами.
