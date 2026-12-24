# Universal Core SDK Explorer — обязательный план разработки

- **Версия плана:** 1.0
- **Дата фиксации:** 2026-12-24
- **Репозиторий:** skirkzhdimenya-source/neznay
- **Основная ветка:** main
- **Статус:** U0–U7 завершены и приняты в установленном объёме. Полный универсальный pipeline прошёл dual-core regression на эталонных core 1.0.0.31 и 1.0.0.41; self-tests, все U1–U6 стадии, readbacks, core immutability, local archive и GitHub blob readback — PASS. Новые версии подключаются через build profiles и при доказанном изменении layout — минимальные adapters. Это не compiler-ready final SDK; `STAGE5_SDK_EXPORT_AUTHORIZED=NO` остаётся отдельным gate.
- **Главный принцип:** один универсальный движок для всех сборок Silver Palace; различия сборок описываются профилями и, только при доказанной необходимости, небольшими адаптерами.

---

## 1. Конечная цель

Построить единый **Silver Palace Core SDK Explorer**, который принимает новый core-файл и выполняет проверяемый конвейер:

1. Проверяет core и его адресное пространство.
2. Определяет исполняемый образ и сборку игры.
3. Выбирает подтверждённый профиль либо запускает безопасное обнаружение неизвестной структуры.
4. Находит и проверяет UObject Array и FName Pool.
5. Экспортирует полный UObject Registry.
6. Строит Reflection Catalog.
7. Проверяет связи, зависимости и структурные данные.
8. Экспортирует SDK в C++ и JSON.
9. Проверяет результаты и сохраняет отчёты и артефакты.

**Для новой версии игры не создаётся новый комплект экспортёров.** Код движка остаётся общим. Изменения конкретной сборки попадают в профиль или в отдельный адаптер, если изменился сам формат/механизм.

### 1.1. Что считается универсальностью

Универсальная реализация:

- не содержит жёстко заданных путей к core конкретной версии;
- не содержит адресов глобальных объектов конкретной сборки в логике алгоритма;
- не требует копирования/переименования исходников при каждом обновлении игры;
- принимает явный контекст запуска и профиль сборки;
- проверяет применимость профиля до чтения данных;
- отказывается продолжать, если структура не подтверждена;
- сохраняет единый формат выходных данных между сборками.

Версионные UUID, известные адреса, контрольные объекты, смещения и подтверждённые исключения хранятся как данные профиля, а не как ветвления в общем алгоритме.

---

## 2. Архитектура целевой системы

Система делится на универсальные компоненты, профили сборок и адаптеры.

### 2.1. Универсальное ядро

Предполагаемые основные компоненты:

- **Core Reader** — Mach-O, сегменты, адресное пространство, чтение из core.
- **Image Identity** — поиск основного образа, UUID, preferred base, runtime slide и сведения об образах.
- **Build Detector** — идентификация известной или неизвестной сборки.
- **Profile Manager** — загрузка профиля и проверка его применимости.
- **UObject/FName Scanner** — обнаружение и проверка UObject Array и FName Pool.
- **UObject Registry Exporter** — полный реестр UObject.
- **Reflection Engine** — типы, FField, цепочки и связи отражения.
- **Reflection Catalog Exporter** — сериализация каталога в едином формате.
- **SDK Exporter** — формирование C++ и JSON.
- **Validation/Reporting** — инварианты, self-test, контрольные проверки и отчёты.

### 2.2. Профили сборок

Профиль содержит только сведения, которые действительно различаются между сборками:

- идентификаторы исполняемого образа и другие признаки сборки;
- известные preferred/runtime адреса как подсказки;
- проверенные глобальные структуры и их параметры;
- подтверждённые смещения и статусы достоверности;
- контрольные объекты и ожидаемые структурные признаки;
- известные особенности, исключения и ограничения;
- совместимость профиля с версиями схемы экспортёров.

Формат, схема и правила версионирования профиля должны быть утверждены в U0. Предпочтителен машиночитаемый декларативный формат; адреса и значения профиля не должны превращаться в исполняемый код.

### 2.3. Адаптеры

Адаптер допускается только при доказанном изменении внутренней структуры или формата. Адаптер:

- решает узкую задачу совместимости;
- имеет собственные тесты и идентификатор применимости;
- подключается через явный интерфейс;
- не копирует весь экспортёр и не создаёт параллельную версионную ветку.

---

## 3. Зафиксированное исходное состояние

Эти результаты являются базой для рефакторинга. Повторно исследовать их без конкретного противоречия не требуется.

### 3.1. Сборка 1.0.0.31

- Stage 4 закрыт после CP101; повторно открывать и выполнять его проверки не нужно.
- Полный Stage 5 SDK Export для 1.0.0.31 завершён и архивирован.
- Экспорт содержит классы, структуры, функции, параметры, enum и зависимости в предусмотренном текущим экспортёром объёме.
- Ограничения семантики, которые остались неизвестными или кандидатными, должны сохранять соответствующие статусы. Рефакторинг не является основанием повышать их достоверность.

### 3.2. Сборка 1.0.0.41

- Снят и структурно проверен отдельный full core.
- UUID основного исполняемого образа подтверждён: 149022eb5fdb350f8818f8ab7ae9daa0.
- Runtime slide подтверждён: 0x75C000.
- UObject Array и FName Pool обнаружены и проверены на captured core.
- Полный UObject Registry экспортирован: 385 051 запись; 372 254 объектные записи и 12 797 NULL items; ошибок и частичных строк в завершённом экспорте не было.
- Registry JSONL.GZ и отчёт архивированы в GitHub.
- Для 1.0.0.41 существует отдельный версионно-привязанный registry exporter. Это временная реализация и источник проверенных правил, а не целевая архитектура.
- Для preliminary Reflection Catalog создана отдельная обвязка 1.0.0.41. Её успешный фактический запуск не считается подтверждённым, пока не проверен итоговый отчёт.
- Профиль Stage 5 для 1.0.0.41 остаётся заготовкой. Свежие/повторно проверенные входы CP37, CP38, CP80, CP32, CP39, CP84 и CP96 ещё требуются до полноценного Stage 5 экспорта.

### 3.3. Существующий код

В репозитории уже есть полезные и повторно используемые алгоритмы:

- парсер Mach-O и построение адресного пространства;
- поиск и проверка UObject Array;
- проверки UObject item layout и InternalIndex;
- проверки Name Pool/FName;
- обход reflection-цепочек и ChildProperties;
- практический Stage 5 SDK Exporter с архитектурой конфигурационных профилей.

Однако многие старые probe/exporter-файлы содержат фиксированные пути, адреса, размеры, контрольные объекты или ожидания конкретного снимка памяти. Нельзя считать их универсальными только потому, что отдельные алгоритмы внутри них повторно используются.

---

## 4. Этапы разработки и критерии приёмки

Переход к следующему этапу разрешён только после выполнения критериев текущего этапа и сохранения результата.

## U0. Инвентаризация и архитектурный контракт

**Цель:** понять и документально зафиксировать, какие существующие компоненты переиспользуются, какие требуют параметризации, а какие остаются историческими исследовательскими инструментами.

Работы:

1. Составить карту существующих модулей Core SDK Explorer.
2. Для каждого модуля определить категорию:
   - универсальное ядро;
   - версионные данные/профиль;
   - адаптер;
   - разовый probe/исследовательский скрипт;
   - исторический exporter, сохранённый для воспроизводимости.
3. Зафиксировать зависимости модулей и текущие скрытые глобальные настройки.
4. Определить единые входные/выходные контракты между Core Reader, Build Detector, Scanner, Registry, Reflection и SDK.
5. Определить схему профиля и схему отчёта.
6. Зафиксировать тестовые эталоны 1.0.0.31 и 1.0.0.41.

**Выходные артефакты:** архитектурная карта, классификация модулей, контракт компонентов, схема профиля и план тестов.

**Приёмка U0:**

- каждый используемый модуль классифицирован;
- ясно, какие функции переносятся без изменения, а какие требуют рефакторинга;
- нет дублирующих целевых компонентов;
- известные подтверждённые факты отделены от кандидатов и неизвестных значений;
- дальнейшая реализация не зависит от догадок о структуре текущего кода.

## U1. Универсальный Core Reader

**Цель:** убрать зависимость чтения core от конкретной версии и имени файла.

Работы:

1. Принимать путь к core через явный входной параметр.
2. Проверять Mach-O magic, CPU architecture, file type, load commands и границы сегментов.
3. Находить образы внутри core и строить карту адресного пространства.
4. Определять preferred base и runtime slide на основании проверенных данных.
5. Поддерживать безопасное чтение виртуальных адресов с точным статусом результата.
6. Разделять file-backed, virtual-only, unmapped и неоднозначные диапазоны.
7. Не допускать переполнения, выхода за пределы файла и чтения по невалидным диапазонам.
8. Сохранять единый API для последующих компонентов.

**Приёмка U1:**

- один и тот же исходный код Core Reader проходит self-test;
- успешно работает на эталонных core 1.0.0.31 и 1.0.0.41;
- не содержит зашитого имени или размера core одной сборки;
- адресные чтения и ошибки проверяются тестами;
- результат не зависит от текущей рабочей директории или случайного файла в домашней папке.

## U2. Универсальный Build Detector и Profile Manager

**Цель:** отдельно определять идентичность исполняемого бинарника и версию контентной сборки, безопасно выбирать профиль без догадок.

**Подтверждённое ограничение:** эталонные core .31 и .41 содержат один и тот же основной Mach-O образ `SilverPalaceClient`: UUID `149022eb5fdb350f8818f8ab7ae9daa0`, ARM64, preferred `__TEXT` base `0x100000000` и одинаковое имя/путь исполняемого файла. Их runtime slides `0x4D0000` и `0x75C000` различаются как capture-time mapping, но не являются надёжными маркерами версии контента. Следовательно, из одного core нельзя достоверно отличить content build .31 от .41.

Работы:

1. Извлекать identity основного исполняемого образа из Core Reader: UUID, путь/имя, CPU type, file type, preferred base и runtime mapping.
2. Сопоставлять binary identity с декларативными JSON-профилями.
3. Разделять binary family и content build version; не считать одинаковый Mach-O UUID доказательством одинаковой версии контента.
4. Требовать внешний content-build marker, если несколько content profiles имеют одну и ту же binary identity. Для начального интерфейса marker передаётся явно и отчёт помечает его как CLI-supplied, not read from core.
5. Не использовать core filename, file size, capture timestamp, image count или runtime slide как самостоятельный идентификатор content build.
6. Различать состояния: binary identity known/unknown, content version required, selected, unknown content build, profile/binary mismatch и ambiguous profile.
7. Запрещать применение профиля при неизвестной/неоднозначной identity или несовпадающем binary identity.
8. Загружать профили как данные; добавление будущего content build должно требовать новый JSON-файл, а не копию detector.
9. Выдавать отчёт с причиной выбора/отказа, источником version marker и явным ограничением, что CLI marker не извлечён из core.
10. Выбранный профиль на U2 разрешает передавать его значения в U3 только как hints; структурное подтверждение выполняется самим U3. U2 не разрешает Stage 5 export.

**Приёмка U2:**

- .31 и .41 имеют подтверждённый executable identity и обнаруживаются как одна binary family;
- без внешнего content marker detector возвращает `CONTENT_VERSION_REQUIRED` и не выбирает ни один content profile;
- явный marker .31/.41 выбирает ровно соответствующий профиль при совпадении binary identity;
- marker неизвестной версии отклоняется;
- профиль известной версии с другим binary identity отклоняется;
- JSON profile set валидируется; версия не зашита в ветвления универсального detector;
- отчёт честно указывает источник marker и не утверждает, что версия контента была извлечена из Mach-O.

## U3. Универсальный UObject/FName Scanner

**Цель:** обнаруживать и подтверждать глобальные структуры UObject и FName.

Работы:

1. Использовать известные профильные адреса только как кандидаты/подсказки.
2. Поддержать поиск кандидатов UObject Array, если подсказка отсутствует или не проходит проверку.
3. Проверять заголовок массива, число объектов, ёмкость, чанки и их указатели.
4. Проверять chunk size, item stride и pointer offset по структурным признакам.
5. Проверять UObject InternalIndex и соответствие item указателю объекта.
6. Обнаруживать FName Pool/Registry и allocator.
7. Проверять состояние блоков, указатели блоков, границы и курсор активного блока.
8. Проверять декодирование контрольных FName и объектов.
9. Для каждого значения фиксировать evidence и статус: confirmed, candidate, unsupported, rejected или unknown.

**Приёмка U3:**

- один исходный Scanner проходит проверки на .31 и .41;
- профильные подсказки не считаются доказательством без структурной проверки;
- сканер не принимает неоднозначный кандидат;
- при неудаче выдаёт диагностику и останавливается, не создавая ложный валидный профиль.

## U4. Универсальный UObject Registry Exporter

**Цель:** заменить отдельные registry exporters для каждой сборки одним экспортёром.

Работы:

1. Принимать Core Context и проверенный UObject/FName Scan Result.
2. Проходить весь NumElements и сохранять каждую позицию, включая NULL и диагностические строки.
3. Декодировать UObject header, class, FName и Outer, сохраняя исходные поля.
4. Восстанавливать ссылки на объекты и классы без подмены неизвестных значений.
5. Сохранять единый версионируемый JSONL schema.
6. Проверять количество строк, индексы, уникальность и контрольные объекты.
7. Выполнять полное чтение/проверку созданного gzip JSONL.
8. Формировать отчёт, хеши и сводку ошибок.
9. Удалить из общего кода фиксированные core path, bytes, UUID, globals и build-specific control objects.

**Приёмка U4:**

- один исходный Registry Exporter экспортирует эталонные .31 и .41;
- между запусками не меняются исходники;
- профильные различия поставляются через конфигурацию;
- schema совместима или имеет явно повышенную версию;
- контрольные проверки и полное readback проходят;
- отсутствие подтверждённых данных приводит к ошибке или статусу unknown, а не к выдуманным значениям.

## U5. Универсальный Reflection Engine и Catalog Exporter

**Цель:** объединить существующую логику reflection analysis и экспорт каталога.

Работы:

1. Перевести алгоритмы CP27 и проверенные reflection-компоненты на явный контекст запуска.
2. Убрать необходимость изменять глобальные переменные импортированных модулей во время выполнения.
3. Использовать единую Registry schema.
4. Определять UClass, UScriptStruct, UFunction и связанные категории.
5. Обходить ChildProperties и FField цепочки с проверкой циклов и границ.
6. Собирать super/outer/type/reference relationships и nested FField связи.
7. Сохранять кандидаты и неизвестные семантики с исходными байтами и evidence.
8. Формировать единый Reflection Catalog schema.
9. Добавить проверку полноты, уникальности адресов, связей, зависимостей и частичных цепочек.

**Приёмка U5:**

- один исходный Reflection Exporter обрабатывает .31 и .41;
- не существует отдельного целевого экспортёра на каждую версию;
- отсутствуют runtime monkey-patching и изменение глобальных настроек импортированных исторических модулей;
- число объектов и полей выводится из данных, а не подменяется заранее ожидаемыми значениями;
- каталоги проходят schema и semantic integrity проверки;
- неподтверждённые смещения не повышаются до confirmed без отдельного доказательства.

## U6. Универсальный SDK Exporter

**Цель:** подключить Stage 5 к общему формату и исключить необходимость версионного копирования SDK Exporter.

Работы:

1. Сохранить Stage 5 профильную архитектуру, улучшив её по результатам U0.
2. Использовать Build Profile и проверенные входные наборы с явным build identity.
3. Проверять принадлежность same-core U4 Registry, U5 Reflection Catalog и U6 UEnum Inventory выбранному build profile; в текущей универсальной архитектуре legacy CP37/CP38/CP80 SQLite не являются обязательными входами.
4. Не смешивать SQLite/JSONL/CSV sidecars от разных сборок без отдельной доказанной совместимости.
5. Генерировать UCLASS, USCRIPTSTRUCT, UFUNCTION и UENUM в рамках подтверждённого охвата.
6. Сохранять наследование, свойства, зависимости, функции, параметры и enum.
7. Сохранять все статусы достоверности и ограничения в JSON и отчёте.
8. Поддерживать preview и full export.
9. Проверять целостность generated C++/JSON, согласованность population и отсутствие потерь.

**Приёмка U6:**

- один исходный SDK Exporter выполняет полный экспорт .31 и .41;
- .41 использует свежие build-bound U5 Reflection Catalog и U6 UEnum Inventory из того же core; их profile, executable, Registry SHA и core path/size/mtime согласованы; legacy CP37/CP38/CP80 SQLite не открываются;
- ACTIVE_PROFILE не меняется на .41 до полного прохождения приёмки;
- неизвестная семантика явно остаётся unknown/candidate;
- экспорт воспроизводим и его отчёт содержит identity всех входов.

## U7. Интеграция, единый запуск и финальная приёмка

**Цель:** получить один стандартный workflow вместо набора вручную связанных скриптов.

Работы:

1. Создать единый CLI entrypoint.
2. Поддержать автоматическую последовательность от core до SDK.
3. Поддержать отдельный запуск модулей для диагностики через те же общие контракты.
4. Добавить общий отчёт по этапам и статусам.
5. Обеспечить отказ на несовпадении identity, непроверенном профиле или нарушении инвариантов.
6. Добавить регрессионный прогон .31 и .41.
7. Документировать запуск и выходные артефакты.

**Финальная приёмка:**

- .31 проходит полный pipeline;
- .41 проходит полный pipeline;
- универсальные модули не содержат hardcoded путей/адресов одной сборки;
- между сборками не требуется копировать или переименовывать экспортёры;
- unknown build безопасно определяется и не получает чужой профиль;
- один и тот же CLI выполняет весь стандартный конвейер;
- все отчёты и выходные артефакты проверены и заархивированы.

---

## 5. Регрессионная матрица

Каждый универсальный компонент проверяется на двух эталонных сборках до перехода к следующему этапу.

| Компонент | 1.0.0.31 | 1.0.0.41 | Требование |
|---|---|---|---|
| Core Reader | Эталон | Эталон | Один исходный код |
| Image Identity | Эталон | Эталон | Верная identity/slide |
| Build Detector | Профиль | Профиль | Без ложного выбора |
| UObject/FName Scanner | Эталонные globals | Эталонные globals | Структурная проверка |
| Registry Exporter | Существующий экспорт | Существующий экспорт | Одинаковая schema/логика |
| Reflection Exporter | Исторический каталог | Новый каталог после запуска | Один исходный код |
| SDK Exporter | Полный экспорт | После новых CP-входов | Один исходный код |

Нельзя считать этап принятым только потому, что скрипт завершился с кодом 0. Необходимы проверки содержимого, контрольных объектов, количества записей, ошибок, полноты readback и соответствия профиля.

---

## 6. Жёсткие правила против ухода от плана

Эти правила обязательны на протяжении U0–U7.

1. **Запрет на версионные копии экспортёров.** Не создавать файлы с суффиксами версий вроде registry_export_1_0_0_41.py, reflection_export_1_0_0_44.py и аналогичные копии универсальных компонентов. Новая версия должна использовать тот же движок.
2. **Новая сборка — тест совместимости, не новая исследовательская ветка.** Пока план U не принят, новую версию анализировать только настолько, насколько требуется для проверки или разработки текущего этапа.
3. **Stage 3 и Stage 4 закрыты.** Их не повторять. Использовать существующие результаты, кроме случая конкретного противоречия или доказанной регрессии.
4. **Не исследовать побочные интересные находки.** Всё, что не блокирует текущий этап, записывать в backlog и не переключать на него активную работу.
5. **Никакого переноса неподтверждённых значений.** Адрес, offset или семантика не становятся подтверждёнными только потому, что работали в другой сборке.
6. **Сначала общий алгоритм, затем исключение.** Если новый build не проходит, сначала проверить универсальный алгоритм и его допущения. Адаптер создавать только при доказанном изменении структуры.
7. **Не менять старые эталонные результаты.** Исторические CP-артефакты, отчёты и SDK .31 сохраняются неизменными. Рефакторинг создаёт новые версии исходников и результатов.
8. **Не смешивать входные данные сборок.** CP/SQLite/JSONL/CSV sidecars должны иметь подтверждённую принадлежность к целевой сборке.
9. **Не переключать Stage 5 профиль заранее.** ACTIVE_PROFILE .31 остаётся активным, пока .41 не прошёл полный набор входных проверок и приёмку.
10. **Не считать частичный успех завершением.** Для каждого этапа обязательны self-test, проверки реальных эталонных данных и сохранённый отчёт.
11. **Не продолжать при известном нарушении.** Если проверка обнаружила несовместимость, потерю данных или неархивированный результат, устранить это до перехода дальше.
12. **Изменения сначала в GitHub.** Исходники и документацию изменять через GitHub в main; перед запуском пользователем обновлённых скриптов напоминать выполнить git pull --ff-only в ~/neznay.
13. **Команды запуска — минимальные и полные.** Пользовательские блоки для запуска следуют установленному порядку: bash heredoc, set -e, cd ~/neznay, git pull --ff-only, нужные self-test, нужный запуск, добавление только относящихся к задаче отчётов, commit и push. Не добавлять посторонние диагностики и py_compile, если это отдельно не требуется.
14. **Безопасность исходных данных.** Core dumps и SQLite базы остаются локальными; не добавлять их в обычный Git. Перед отправкой любого файла от 50 MiB остановиться до commit/push и согласовать способ хранения. Результаты архивировать с проверкой Git blob и byte-for-byte readback там, где это применимо.
15. **Не обещать фоновой работы.** Каждый этап выполняется и предъявляется в текущем рабочем цикле; статус, проверенные действия, ограничения и следующий конкретный шаг сообщаются явно.

---

## 7. Порядок выполнения и правило перехода

Порядок неизменен:

**U0 → U1 → U2 → U3 → U4 → U5 → U6 → U7**

Запрещено начинать следующий этап, пока:

- не выполнены все пункты текущего этапа;
- не пройдены его self-test и регрессионные проверки;
- не сохранены исходники, отчёты и необходимые артефакты;
- не проверены Git commit/blob и чтение сохранённых данных;
- не записаны оставшиеся ограничения и точный результат приёмки.

Если этап обнаружил необходимую зависимость от будущего этапа, её можно оформить как минимальный контракт/заглушку, но нельзя превращать это в параллельную реализацию будущего этапа.

### Контрольная таблица

| Этап | Результат | Статус на дату фиксации |
|---|---|---|
| U0 | Инвентаризация и архитектурный контракт | Завершён; [результаты U0](UNIVERSAL_CORE_SDK_EXPLORER_U0_INVENTORY.md) |
| U1 | Универсальный Core Reader | **ЗАВЕРШЁН.** Один и тот же `core_reader.py` без смены исходников проверен на .31 и .41. `all image infos`: 1164/1164 и 1145/1145 записей. Embedded image identity: 1164/1164 и 1145/1145 PASS, unresolved=0. VA reads: 2328/2328 и 2290/2290 PASS, failures=0. Оба core открыты read-only; metadata unchanged. [Финальный регрессионный отчёт](../reports/probes/SilverPalace_Core_Reader_U1_20261224_174702.txt). Поддерживаемая область: ARM64 Mach-O `MH_CORE` и распознанный формат LLDB `all image infos` v1; неизвестные варианты должны завершаться явным unsupported/error, а не угадываться. |
| U2 | Build Detector / Profile Manager | **ЗАВЕРШЁН.** Исправлены ARM64 CPU type в обоих JSON-профилях; self-test загружает реальные профили и проверяет их identity/selection. Все 10 self-tests PASS. Один и тот же detector обработал оба эталонных core: `.31` — 1164 image-info entries, выбран `1.0.0.31`; `.41` — 1145 entries, выбран `1.0.0.41`. Для каждого core оба бинарных профиля совпали (`failed_fields=NONE`), а конкретная content-версия выбрана только по явно переданному внешнему маркеру. Доказательства: [успешный прогон .31](../reports/probes/SilverPalace_Build_Detector_U2_20261224_175904_947041000.txt), [успешный прогон .41](../reports/probes/SilverPalace_Build_Detector_U2_20261224_175905_251950000.txt). Все отчёты сохранены в GitHub; blob readback совпал побайтно. Ограничение: detector не извлекает content patch version из общего Mach-O identity; U3 hints разрешены, Stage5 export пока не разрешён. |
| U3 | UObject/FName Scanner | **ЗАВЕРШЁН.** Один `uobject_fname_scanner.py` прошёл 10/10 self-tests и оба эталонных core. `.31`: FName 175/175 блоков, active stream 660 entries с точным cursor boundary; UObject 379591, 6/6 chunks, chunk size 65536, item stride 0x18/pointer offset 0, 107/108 full-valid samples, anchors 4/4. `.41`: FName 164/164 блоков, active stream 1377 entries с точным cursor boundary; UObject 385051, те же layout values, 88/88 full-valid samples, без capture-specific anchors. На обоих core read failures=0, core metadata unchanged; ambiguous item-layout candidates отклоняются. Отчёты: [.31](../reports/probes/SilverPalace_UObject_FName_Scanner_U3_1.0.0.31_20261224_181209_601041.txt), [.41](../reports/probes/SilverPalace_UObject_FName_Scanner_U3_1.0.0.41_20261224_181210_121498.txt); Git blob readback обоих отчётов совпал побайтно. |
| U4 | Universal UObject Registry Exporter | **ЗАВЕРШЁН.** Единый `uobject_registry_exporter.py` прошёл 6/6 self-tests и dual-core regression. `.31`: 379591/379591 записей, 375561 OK + 4030 NULL, 0 ошибок строк, read failures=0, FName 175/175 blocks, U3 layout 6/6 chunks, control anchors 4/4. `.41`: 385051/385051 записей, 372254 OK + 12797 NULL, 0 ошибок строк, read failures=0, FName 164/164 blocks, U3 layout 6/6 chunks. JSONL/gzip readback PASS для обоих; SHA-256 обоих новых потоков совпал с существующими golden datasets, поэтому повторная загрузка 61,276,873 и 59,368,776 байт не создавалась. Core access read-only mmap, метаданные обоих core неизменны. Оба отчёта сохранены в commit `791ff2f`; Git blob readback подтверждён побайтно: [.31](../reports/probes/SilverPalace_UObject_Registry_U4_1.0.0.31_20261224_182328_742908.txt), [.41](../reports/probes/SilverPalace_UObject_Registry_U4_1.0.0.41_20261224_182349_454227.txt). Ограничения: build version передаётся внешним маркером; `fname_word1_raw` и Outer сохраняются без недоказанной интерпретации; `STAGE5_REFLECTION_EXPORT_AUTHORIZED=NO` сохраняется до U5/U6.
| U5 | Universal Reflection Engine/Exporter | **ЗАВЕРШЁН И ПРИНЯТ.** Один `reflection_engine.py` обработал оба build profile без версионных копий, CP14/CP15/CP18/CP19/CP27 imports или runtime monkey-patching. Заключительный прогон после уточнения SuperStruct status: **13/13 self-tests PASS**. `.31`: 40 639 типов, 132 274 primary + 10 784 nested FField; `.41`: 40 398 типов, 132 123 primary + 10 746 nested FField. На обеих сборках: 0 extension/name/class decode failures, 0 nested owner-parent mismatches, 0 multiple-parent targets, 0 property-link graph cycles (все 4 slots), 0 core read failures, 0 partial catalog rows; gzip readback, semantic integrity и completeness PASS, core metadata unchanged. SuperStruct: `.31` — 28 082 `NO_DIRECT_SUPER`, 12 557 `NULL_TERMINATED`; `.41` — 27 942 и 12 456. `.31` link-slot populations совпали с историческим CP19; nested population 10 784 совпала с CP38, все Owner tag0 parent checks прошли. 1 690 MapProperty name-rule anomalies на каждой сборке сохранены явно, соответствуя историческим key/value name mismatch evidence; не promoted в owner mismatch. Неизвестные скалярные/указательные значения и property-link/Registry pointer offsets остаются raw candidates. Отчёты и каталоги заключительного прогона сохранены в commit [`1f8e5b3`](https://github.com/skirkzhdimenya-source/neznay/commit/1f8e5b306e2b34a835818c2ed2f1ddc96c7a1867); GitHub report blobs проверены, dataset bytes и SHA-256 сверены с отчётами: [.31 report](../reports/probes/SilverPalace_Reflection_Catalog_U5_1.0.0.31_20261224_191028_829206.txt), [.41 report](../reports/probes/SilverPalace_Reflection_Catalog_U5_1.0.0.41_20261224_191115_107510.txt). Dataset sizes: 36 753 885 и 36 352 898 bytes, оба меньше 50 MiB. Core только read-only mmap; process attach/live-memory read/game write/new core capture/IDA modification — NO. `STAGE5_SDK_EXPORT_AUTHORIZED=NO`. |
| U6 | Universal SDK Exporter | **ЗАВЕРШЁН И ПРИНЯТ: DUAL-BUILD VALIDATION PASS.** Один `universal_sdk_exporter.py` успешно выполнил Preview и Full для `.31` и `.41`; в обоих inventory по 3 243 UEnum и 20 434 entries. Все 4 запуска: `U6_RUN_STATUS=PASS`, JSON population/schema readback PASS, HPP readback PASS, unresolved dependencies=0. Входы U5 Catalog, U6 UEnum Inventory, U4 Registry и соответствующий core identity согласованы по build/profile/UUID/slide/path/size/mtime/SHA. UEnum raw UObject/FUObjectItem проверки: 3243/3243 на каждой сборке; core read failures=0. Unknown/candidate semantics сохранены; CP37/CP38/CP80 SQLite не открывались; `ACTIVE_PROFILE` не переключался. Отчёты и Preview headers сохранены в commit [`4d4b268`](https://github.com/skirkzhdimenya-source/neznay/commit/4d4b2681f37866949ca61c289d11352949cf7887); крупные Preview JSON и Full HPP/JSON сохранены обратимым gzip/parts payload с source SHA и `ROUNDTRIP=PASS` в commit [`c85fa2b`](https://github.com/skirkzhdimenya-source/neznay/commit/c85fa2b41a68bd34d0e55f2b4aadb5586f6ac37c). Локальный и GitHub blob readback прошли для всех 9 архивных объектов. Ограничения: C++ identifier collisions зафиксированы аудитом (Preview `.31`: 18 field; `.41`: 1 type/30 fields; Full `.31`: 3 types/912 fields/48 functions; `.41`: 4 types/1008 fields/47 functions); namespace/suffix policy ещё не применена; generated headers compiler validation не выполнялась. Поэтому результаты — проверенные reconstruction exports, а не утверждение о compiler-ready финальном SDK. `STAGE5_SDK_EXPORT_AUTHORIZED=NO`. |
| U7 | Интеграция и финальная приёмка | **ЗАВЕРШЁН И ПРИНЯТ: FULL DUAL-CORE REGRESSION PASS.** Единый `universal_core_sdk_explorer.py` прошёл self-tests и U1–U6 для обоих эталонных core; `CASE_PASS_COUNT=2`, `CASE_FAIL_COUNT=0`, все 14 stage gates PASS, JSON/HPP readback PASS, unresolved dependencies=0, core metadata unchanged. Terminal, receipts, aggregate, manifest и 26 output artifacts сохранены; локальный архив и GitHub blob readback PASS. Run `20261224_224324_c6524890`, archive commit `da6462f4234a765d8851c48bcaf3d5d93aac2002`. Универсальное ядро остаётся profile-driven; новые версии ещё требуют собственных compatibility checks. Compiler validation NOT_RUN, identifier collision policy и unknown/candidate semantics остаются ограничениями. `STAGE5_SDK_EXPORT_AUTHORIZED=NO`. |

### Текущий ход U5

Ветка U5 начата общим модулем `archive/source/tools/core_sdk_explorer/reflection_engine.py`. Модуль использует `CoreFile`, Build Detector, U3 Scanner и U4 Registry Exporter через явные аргументы/контекст; production runtime не импортирует CP14/CP15/CP18/CP19/CP27 и не меняет их globals. Оба build profile дополнены проверяемой идентичностью соответствующего Registry dataset (schema, canonical path, bytes, SHA-256, records, objects, NULL rows).

Первый фактический baseline пройден на обоих core: .31 — 40 639 типов и 132 274 primary FField; .41 — 40 398 типов и 132 123 primary FField; read failures=0, partial rows=0, JSONL/GZIP readback PASS. Исторический CP27 от 20.12 для .31 показывал 40 673 типа, потому что тогда CP14 классифицировал любой `class_type.endswith("Class")` как UClass. Этот fallback был удалён отдельным CP14 commit `0e3bc1a` от 21.12 после обнаружения suffix-only false positives (например, `SoundClass`, `BlackboardKeyType_Class`, `LuaOverridesClass`). Universal Reflection Engine использует точный UClass allowlist и включает regression tests; поэтому разница в 34 старых UClass — исправленная классификация, не потеря registry rows. Baseline datasets (.31/.41) и reports сохранены в `0d1c8f5`; проверены GitHub tree sizes и побайтный readback обоих reports.

Reflection Engine U5 завершён. Единый runtime переиспользует `CoreFile`, Build Detector, U3 Scanner и U4 Registry Exporter; не импортирует исторические CP-модули и не выполняет runtime monkey-patching. Обрабатывает UCLASS/USCRIPTSTRUCT/UFUNCTION, все ChildProperties source references, primary и nested FField, Next edges, type/field relationships, link graph candidates и class-specific Registry pointer candidates. JSONL schema: `reflection_catalog_manifest`, `reflected_type`, `reflected_field`, `reflected_type_relation`, `reflected_field_relation`, `reflected_pointer_candidate`; gzip readback проверяет индексы, population, уникальность и referential integrity источников/целей. Classifier использует exact allowlist без suffix fallback; историческая разница CP27 по 34 suffix-only UClass объяснена и регрессионно исключена.

Заключительный прогон после изменения SuperStruct status завершён на обоих эталонных core. Все 13 self-tests PASS. `.31`: 40 639 type objects; 132 274 primary FField; 10 784 nested FField; 12 557 SuperStruct relations; 163 847 property-link candidate rows; 59 518 Registry pointer candidate rows; 430 404 catalog records; 0 partial rows. `.41`: 40 398 type objects; 132 123 primary FField; 10 746 nested FField; 12 456 SuperStruct relations; 165 233 property-link candidate rows; 59 798 Registry pointer candidate rows; 431 501 catalog records; 0 partial rows. На обоих core все four property-link graphs имеют 0 cycles, nested owner-parent mismatches=0, multiple-parent targets=0, field extension/name/class decode failures=0, core read failures=0; gzip readback, semantic integrity, catalog completeness PASS; core metadata unchanged. SuperStruct status теперь различает direct-null roots от terminated inheritance chains (`NO_DIRECT_SUPER` / `NULL_TERMINATED`). `.31` property-link slot populations согласуются с CP19; `.31` nested population совпадает с CP38 (10 784); name-rule mismatch для MapProperty (1 690 на каждой версии) остаётся явно записанной relationship anomaly, а не скрытой или ошибочно помеченной owner mismatch. Неизвестные scalar/pointer semantics и candidate offsets не promoted.

Заключительные отчёты и каталоги сохранены в пользовательском commit `1f8e5b3`. GitHub tree содержит оба report files (6 516 / 6 548 bytes) и обе gzip catalogs (36 753 885 / 36 352 898 bytes). Report blobs прочитаны обратно; байты обоих datasets скачаны из GitHub, их SHA-256 совпал с report (`6026b5d0…d7292` / `5300368d…43399`). Внутри каждого запуска: read-only mmap; `PROCESS_ATTACHED=NO`, `LIVE_MEMORY_READ=NO`, `GAME_MEMORY_WRITTEN=NO`, `CORE_MODIFIED=NO`, `CORE_FILE_METADATA_UNCHANGED=YES`, `NEW_CORE_CAPTURE=NO`, `IDA_CHANGED=NO`. Все критерии приёмки U5 из раздела выше выполнены. 

### Текущий ход U6

U6 начат двумя универсальными модулями. `universal_uenum_inventory.py` использует `configure_scan()` U4, Build Profiles и verified Registry, затем проверяет каждый UEnum по raw UObject header и reciprocal FUObjectItem. `CppType` декодируется только при корректном UTF-16 read; `TArray<TPair<FName,int64>>` читается по фактическому build-specific адресу объекта, все сырые 16-byte пары сохраняются. Для каждой UEnum row записываются `item_stride`, `item_pointer_offset` и `registry_chu### Текущий ход U6

U6 dual-build validation завершена на существующих core `~/sp.multikey.core` (.31) и `~/sp.multikey_1.0.0.41_full.core` (.41). Новые core dumps не создавались; оба core использовались через read-only mmap, core metadata осталась неизменной.

Self-tests: `universal_uenum_inventory.py` — все 7 проверок PASS; `universal_sdk_exporter.py` — все 13 проверок PASS.

UEnum Inventory:
- `.31`: 3 243 UEnum objects, 20 434 pair entries, header/FUObjectItem verified 3243/3243, read failures=0, 93 007 successful core reads; inventory SHA-256 `82c788590f3df09dcad8203c74737d5ac59d785f79ca153a101bb55a47ebe361`.
- `.41`: 3 243 UEnum objects, 20 434 pair entries, header/FUObjectItem verified 3243/3243, read failures=0, 92 290 successful core reads; inventory SHA-256 `0dd61d4bb7ca5058367ae8be42d8027d557862bc0ddfe18f24680236aa8fb2df`.
- На обеих сборках GZIP JSONL readback PASS, дубликаты casefolded enum names отсутствуют. Raw bytes, FName evidence и raw signed-int64 enum values сохранены без повышения неизвестной семантики до confirmed.
- Отчёты и inventory datasets опубликованы: `.31` commit `da11319`, `.41` commit `d6c61f6`.

Universal SDK Preview/Full:
- `.31` Preview: 815 types, 6 575 fields, 2 290 member functions, 322 required enums; unresolved dependencies=0.
- `.31` Full: 17 498 types, 79 187 fields, 22 411 member functions, 677 detached functions, 53 alias candidates, 3 243 raw/rendered enum rows; unresolved dependencies=0.
- `.41` Preview: 816 types, 6 583 fields, 2 290 member functions, 321 required enums; unresolved dependencies=0.
- `.41` Full: 17 447 types, 79 906 fields, 22 221 member functions, 677 detached functions, 53 alias candidates, 3 243 raw/rendered enum rows; unresolved dependencies=0.
- Все четыре запуска дали `U6_RUN_STATUS=PASS`, `JSON_SCHEMA_AND_POPULATION_READBACK=PASS`, `HEADER_READBACK=PASS`; входные build/profile/UUID/slide/Registry/core path-size-mtime identities проверены. Экспортер не открывал CP37/CP38/CP80 SQLite, не подключался к процессу и не менял память игры. `ACTIVE_PROFILE` не переключался.
- Отчёты и Preview headers опубликованы в commit [`4d4b268`](https://github.com/skirkzhdimenya-source/neznay/commit/4d4b2681f37866949ca61c289d11352949cf7887). Большие Preview JSON и Full HPP/JSON сохранены в архиве `archive/data/SilverPalace_SDK_U6_Artifacts_20261224_205536/`; Full JSON разделён на части, остальные большие outputs gzip-wrapped. Manifest фиксирует исходные размеры/SHA-256 и `ROUNDTRIP=PASS`. Архив опубликован в commit [`c85fa2b`](https://github.com/skirkzhdimenya-source/neznay/commit/c85fa2b41a68bd34d0e55f2b4aadb5586f6ac37c). Пользовательский терминал подтвердил Git blob byte-for-byte readback для manifest и всех 8 payload files; независимая проверка GitHub подтвердила commit и наличие всех 9 объектов.

Ограничения, которые намеренно не скрываются:
- C++ identifier audit обнаружил коллизии. Preview: `.31` — 18 field collisions; `.41` — 1 type и 30 field collisions. Full: `.31` — 3 type, 912 field и 48 function collisions; `.41` — 4 type, 1 008 field и 47 function collisions. Namespace/suffix policy не применена; отчёты сохраняют collision groups.
- `GENERATED_HEADER_COMPILER_VALIDATION=NOT_RUN`. Следовательно, текущие результаты приняты как reconstruction exports с проверенными population/provenance/readback, а не как доказательство compiler-ready финального SDK.
- Enum underlying type, numeric value semantics, Bool descriptor details, property pointer offsets, UFunction flags/parameter roles/ABI и `+0xD8` semantics остаются unknown/candidate. UEnum HPP declarations остаются comment-only candidates.

U6 принят как универсальный dual-build exporter/reconstruction stage. Это **не** разрешение финального Stage 5 SDK Export: `STAGE5_SDK_EXPORT_AUTHORIZED=NO` сохраняется до завершения U7.

### U7 — полная двухсборочная приёмка пройдена

Единый CLI entrypoint: `archive/source/tools/core_sdk_explorer/universal_core_sdk_explorer.py`; пользовательская документация: `archive/source/tools/core_sdk_explorer/README.md`.

Полный двухсборочный запуск:

```bash
python3 archive/source/tools/core_sdk_explorer/universal_core_sdk_explorer.py \
  --case "1.0.0.31=~/sp.multikey.core" \
  --case "1.0.0.41=~/sp.multikey_1.0.0.41_full.core" \
  --regression
```

CLI последовательно вызывает U1 Core Reader, U2 Build Detector, U3 UObject/FName Scanner, U4 Registry Exporter, U5 Reflection Engine, U6 UEnum Inventory и U6 SDK Preview. U4 повторно строит registry stream и продолжает только при точном совпадении с golden dataset профиля: SHA-256, число записей, полное JSONL readback и нулевые row/read errors. U5/U6 сверяют профиль, UUID, runtime slide, core path/size/mtime и hashes source datasets. Отдельный `--only-stage` предназначен для диагностики; он не является dual-core acceptance.

Отчёты размещаются в `archive/reports/probes/SilverPalace_Core_SDK_U7_<RUN_ID>/`, machine-readable outputs — в `archive/data/SilverPalace_Core_SDK_U7_<RUN_ID>/`, локальный mirror — `~/SilverPalace_Core_SDK_Archive/U7_<RUN_ID>/`. JSON Preview, который превышает 50 MiB, сохраняется в исходном виде локально и публикуется gzip-копией только после byte-count/SHA roundtrip. Terminal log и отдельный finalization receipt добавляются пользовательским wrapper после запуска.

Ограничения безопасности: existing core только read-only; нет нового capture, process attach/live-memory read, game writes, IDA changes или SQLite. `ACTIVE_PROFILE` не переключается. U7 вызывает только U6 reconstruction Preview; Full/Preview U6 результаты не становятся compiler-ready SDK. Namespace/suffix collision policy не реализована, `GENERATED_HEADER_COMPILER_VALIDATION=NOT_RUN`, unknown/candidate semantics не повышаются. `STAGE5_SDK_EXPORT_AUTHORIZED=NO`.

**Принятый runtime:** полный regression `20261224_224324_c6524890` завершён 24.12.2026. U7 self-test suite PASS; обе сборки `.31` и `.41` имеют `CASE status=PASS` и `U1`, `U2`, `U3`, `U4`, `U5`, `U6_ENUM`, `U6_SDK` — PASS. Aggregate: `CASE_PASS_COUNT=2`, `CASE_FAIL_COUNT=0`, `U7_PIPELINE_STATUS=PASS`, `CORE_FILE_METADATA_UNCHANGED=YES`; no process attach/live-memory read/game write/new capture/IDA modification/SQLite/ACTIVE_PROFILE change. `.31`: Registry 379 591 rows; Reflection Catalog 40 639 types, 143 058 fields, 12 557 type relations, 10 784 nested field relations; UEnum 3 243 objects / 20 434 entries; Preview 815 types, 6 575 fields, 2 290 member functions, 322 rendered enums, unresolved dependencies=0. `.41`: Registry 385 051 rows; Reflection Catalog 40 398 types, 142 869 fields, 12 456 type relations, 10 746 nested field relations; UEnum 3 243 objects / 20 434 entries; Preview 816 types, 6 583 fields, 2 290 member functions, 321 rendered enums, unresolved dependencies=0. Both JSON schema/population and header readbacks PASS.

Первый запуск `20261224_214745_82527` корректно выявил две интеграционные ошибки: exact gzip fixture pins применялись к новому run-scoped Catalog, а manifest не копировался в local mirror до readback. Исправления опубликованы: commit `1c28be03ef40caffc3c6f993bc885a9f0824ce2a` ограничил exact size/SHA pin каноническим golden path, сохранив полные semantic/provenance gates для regenerated Catalog; commit `8360a68607e1b05350d3c06b3ae7195fafb0b082` исправил mirror copy. Обе правки прошли self-tests, два stage-only U6 SDK диагностика run `20261224_223838_U6SDK31` и `20261224_223838_U6SDK41` завершились PASS; затем полный U7 regression подтвердил исправления.

Final archive: локальный mirror `~/SilverPalace_Core_SDK_Archive/U7_20261224_224324_c6524890/`; GitHub report/data folder `SilverPalace_Core_SDK_U7_20261224_224324_c6524890`; archive commit `da6462f4234a765d8851c48bcaf3d5d93aac2002` (26 files). User terminal output подтверждает GitHub blob readback всех 26 файлов; независимая GitHub fetch сверка подтвердила commit и aggregate/manifest/receipt/terminal. Manifest содержит source SHA, gzip roundtrip, dependencies и final terminal/receipt entries. Finalization receipt: both builds PASS, all stages PASS, self-tests PASS, U7 exit 0, core metadata unchanged, local archive readback PASS.

Оговорки остаются: `GENERATED_HEADER_COMPILER_VALIDATION=NOT_RUN`; C++ type/field identifier collision groups сохранены и не устранены; Enum underlying type, numeric value semantics, Bool descriptor details, property offsets, UFunction flags/roles/ABI и `+0xD8` semantics остаются unknown/raw/candidate. U7 принят как универсальный read-only reconstruction/exporter pipeline на двух reference builds, не как compiler-ready final SDK. `STAGE5_SDK_EXPORT_AUTHORIZED=NO` сохраняется.

Затем выполнены изолированные диагностические прогоны `--only-stage U6_SDK` на уже сохранённых U5 Catalog/U6 UEnum Inventory из первого запуска: `.31` — run `20261224_223838_U6SDK31`, `.41` — run `20261224_223838_U6SDK41`. На обеих сборках `U6_RUN_STATUS=PASS`, `JSON_SCHEMA_AND_POPULATION_READBACK=PASS`, `HEADER_READBACK=PASS`, unresolved dependencies=0, `U7_PIPELINE_STATUS=PASS`, `CORE_FILE_METADATA_UNCHANGED=YES`, `LOCAL_ARCHIVE_READBACK=PASS`. `.31`: 815 типов, 6 575 полей, 2 290 member functions, 322 enum. `.41`: 816 типов, 6 583 поля, 2 290 member functions, 321 enum. Все 3 243 raw UEnum objects / 20 434 entries на каждой версии прошли U6 inventory cross-check; C++ identifier collisions по-прежнему явно зарегистрированы (Preview `.31`: 18 field groups; `.41`: 1 type и 30 field groups), compiler validation не выполнялась. Обе диагностические папки, отчёты, finalization receipts и terminal logs опубликованы; пользовательский Terminal подтвердил Git blob readback всех 14 объектов stage-only commit. Это закрывает U6_SDK diagnostic gate, но stage-only не заменяет полный U7 regression и не является U7 acceptance.


### Следующий разрешённый шаг

U7 закрыт для двух эталонных сборок. Для новой версии сначала добавить отдельный декларативный Build Profile, проверить идентичность binary/content build, затем прогнать compatibility gates тем же универсальным ядром; только подтверждённые различия layout оформлять минимальным adapter. Отдельный Stage 5 SDK Export остаётся заблокирован до самостоятельного решения пользователя; текущий U6 Preview нельзя называть compiler-ready SDK.

---

## 8. Критерий окончания всего плана

План U считается завершённым только тогда, когда существует один универсальный Core SDK Explorer, который без изменения исходников:

- распознаёт известные сборки;
- безопасно обнаруживает неизвестную сборку;
- проверяет глобальные UObject/FName структуры;
- экспортирует Registry;
- строит Reflection Catalog;
- экспортирует SDK;
- проходит полный pipeline как минимум на двух эталонных сборках 1.0.0.31 и 1.0.0.41;
- сохраняет доказательства, отчёты и артефакты.

**После этого** новую сборку, например 1.0.0.44, можно подключать как очередной тест совместимости. Если её внутренняя структура совместима — используется существующий движок и добавляется только профиль. Если структура изменилась — разрабатывается минимальный адаптер, а универсальные экспортёры остаются едиными.

**Это основной обязательный план. Любая новая задача проекта должна быть привязана к конкретному этапу U0–U7 либо явно помещена в backlog. Самовольное переключение на анализ отдельной версии не допускается.**
