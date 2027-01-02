# Зябра на Blood — эксперимент

Перенос ядра Зябры на язык [Blood](https://github.com/anomalyco/blood) 0.0.28 (ранняя pre-alpha).
Ветка экспериментальная: **это не замена Rust-версии и не готовое приложение**.

## Что уже перенесено

| Файл | Что внутри |
|---|---|
| `src/keymap.blood` | таблицы клавиш, `classify`, `chord_for`, `transpose`, `script_of`, `other_mark` |
| `src/decide.blood` | `autocorrect`, `force_convert`, Caps Lock, пунктуация |
| `src/dict.blood` | `normalize`, сортированный словарь, двоичный поиск |
| `src/engine.blood` | автомат текущего слова: `push_glyph`, `end_word`, `force`, `undo` |
| `src/args.blood` | разбор командной строки и подсказка |
| `src/shiftpair.blood` | двойное нажатие Shift |
| `src/bench.blood` | бенчмарк «прогон корпуса через autocorrect» |

Тесты: **38 из 38** (`blood test` в этом каталоге). Охват: 32 теста ядра (как в Rust-оригинале),
3 теста `args`, 3 теста `shiftpair`.

Не перенесены (пока): платформенные слои — Win32-хук/окно, Linux evdev/X11/D-Bus, macOS event tap,
а также `StaticDict` (словарь в бенчмарке читается из текстовых файлов).

## Бенчмарк

Один и тот же корпус из 113 000 слов и словарь (172 745 EN + 1 449 352 RU), 15 раундов на сторону:

| | Blood | Rust |
|---|---:|---:|
| медиана | **292,4 мс** | **378,3 мс** |
| µs на слово | 2,59 | 3,35 |
| срабатываний `autocorrect` | 28 001 | 28 001 |

Blood быстрее в **1,29×** (на 22,7% меньше времени). Rust собран с `target-cpu=x86-64-v3` и
`overflow-checks=yes` — теми же дефолтами, что у Blood. Подробности: `../blood-exp/README.md`
в рабочем каталоге эксперимента (вне репозитория).

## Как запустить

```sh
cd blood
blood test
blood build zyabra.main -o zyabra-bench.exe    # сейчас entry — бенчмарк
zyabra-bench.exe ../data 5                    # нужны en_words.txt, ru_words.txt, corpus.txt
```

Нужен Blood 0.0.28 и точная версия окружения из отчёта (Windows: LLVM/clang 16+, Visual Studio
Build Tools, Windows SDK; на Windows поддержка Blood экспериментальная). API Blood до 1.0
меняется без обратной совместимости.

## Windows

Перенесён рабочий слой: WH_KEYBOARD_LL / WH_MOUSE_LL хуки, SendInput, переключение раскладки, focus/password-проверки, двойной Shift, разбор словаря из `dictionaries/*.txt`. Точка входа - `zyabra.win.main`; сборка: `blood build zyabra.win.main -o zyabra-blood.exe`.

Важно: если папка/файл унаследовали Low integrity (например, рабочая папка DSH), хук установится, но события не придут (UIPI). Поставьте метку: `icacls zyabra-blood.exe /setintegritylevel M`.

Не перенесено: окно/трей (`src/win/ui.rs`), встроенный сжатый словарь (сейчас читаются `dictionaries/*.txt` относительно cwd).
