# Разделение репозиториев Silver Palace

Дата: 2026-12-25

Это правило является обязательной границей для всех последующих работ.

## `skirkzhdimenya-source/neznay` — знания об оригинальной игре

В `neznay` сохраняются материалы, описывающие Silver Palace и подтверждающие устройство самой игры:

- результаты reverse engineering оригинального клиента;
- Lua-модули игры, их декомпиляции и дизассемблирования;
- игровые классы, функции, таблицы, структуры, адреса и связи;
- данные игровых карт, объектов, сундуков, координат, статусов, иконок и ресурсов;
- подтверждённые игровые алгоритмы, потоки вызовов и поведение штатных систем;
- отчёты IDA, runtime-наблюдения над оригинальной игрой и исследовательские экспорты;
- исследовательские скрипты, назначение которых — извлекать или анализировать данные оригинальной игры.

Не хранить здесь реализацию наших модификаций: dylib, injected Lua wrappers, Objective-C++/C++ patch source, код HUD/контроллера модификации, dylib build scripts, варианты патчей и отчёты о сборке/тестировании самой модификации.

## `skirkzhdimenya-source/SpMap` — реализация модификации

В `SpMap` сохраняется вся реализация и разработка нашей модификации Silver Palace BigMap:

- исходники dylib и внедряемого кода;
- Objective-C++/C++/Lua wrappers и patch variants;
- hooks, настройка и внутреннее состояние модификации;
- скрипты сборки/подписи/установки dylib;
- внутриигровой HUD, контроллер, переключатели, ползунки и настройки;
- диагностические варианты dylib, тесты, логи и отчёты о поведении модификации;
- планы, handoff-документы и история реализации модификации.

## Правило для материалов, которые затрагивают обе стороны

Разделять такой материал на две независимые части:
1. факты о штатном поведении и API оригинальной игры — в `neznay`;
2. способ использования этих API нашей dylib, исходники, изменения, тестирование и план реализации — в `SpMap`.

Не копировать один и тот же смешанный отчёт в оба репозитория. При необходимости использовать короткие взаимные ссылки на документы второго репозитория, не дублируя их содержимое.

## Проверка и перенос

Перед добавлением новых файлов проверять, что выбран правильный репозиторий. При очистке сначала перенести и проверить целевую копию, затем удалить исходный смешанный/неподходящий файл. Не удалять игровые исследовательские данные только потому, что в названии встречается BigMap, Map или HUD.


## Explicit legacy exception — standalone macOS HUD

The pre-existing standalone macOS Silver Palace HUD project remains in `neznay` by explicit user decision. This includes the legacy Swift/AppKit HUD, its read-only C live-position reader, launch/stop helpers, README and historical diagnostic feedback/reports.

This is a preserved separate legacy utility, not part of the current BigMap dylib implementation. Do not move it to `SpMap` during repository cleanup. The V4.3 in-game BigMap Controller and all dylib-integrated UI remain in `SpMap`.


## Explicit legacy HUD exception

The older standalone macOS HUD is intentionally retained in `neznay` as a separate legacy utility, even though it is not game knowledge and is not part of the current dylib implementation. Keep its Swift HUD, read-only C position reader, launcher/root helpers and their historical diagnostics in `neznay`. Do not move these legacy files to `SpMap`.

This exception does not apply to the new in-game BigMap Controller: its implementation, source, build and test artifacts belong exclusively in `SpMap`.
