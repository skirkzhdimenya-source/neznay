# Silver Palace Core SDK Explorer — рабочая карта исследования

GitHub tracking issue: https://github.com/skirkzhdimenya-source/neznay/issues/1

> Внутренний continuity-документ для ассистента. Это не пользовательская инструкция и не отчёт о уже выполненном дампе. Все состояния ниже обновлять только по фактическим результатам; кандидаты не превращать в подтверждённые факты.


## ОСНОВНАЯ ЦЕЛЬ ПРОЕКТА — ГЛАВНЫЙ ОРИЕНТИР

**Главная цель Silver Palace RE в рамках Core SDK Explorer:** восстановить по уже существующему `~/sp.multikey.core` максимально полноценную офлайн read-only модель Unreal Engine Reflection / SDK, чтобы получить систематическую техническую карту внутреннего устройства Silver Palace и использовать её для дальнейшего реверс-инжиниринга и сопоставления отражённых функций с кодом в IDA.

Это главный приоритет данного workstream. Если пользователь спрашивает «какая основная цель?» или продолжает работу над Core SDK Explorer, сверяться прежде всего с этим разделом и выполнять следующий незавершённый пункт плана. Не подменять эту цель HUD, картой, маркером игрока, POI, геймплейными функциями или другими самостоятельными направлениями. Map/HUD — отдельный workstream со своим worklog.

### Последовательность достижения цели

1. **Закончить проверку Reflection relationships.** Проверить кандидаты `SuperStruct`, `Children`, `Next`, `ClassDefaultObject` и родственные ссылки через реальные графы, Outer/owner consistency, корни и отсутствие циклов. Скрипт считается выполненным только после фактического запуска пользователем и проверки отчёта.
2. **Восстановить FField/FProperty.** Подтвердить layout и цепочки; извлекать имена, типы, Class/Owner/Next, flags, ArrayDim, ElementSize, Offset_Internal и специфические данные Bool/Enum/Object/Struct/Array/Map и других свойств, когда это подтверждено данными.
3. **Восстановить UFunction.** Извлечь параметры и их типы, return/out/parm flags, размер блока параметров, flags функции и Func pointer. Различать native function, exec-thunk, Blueprint VM/shared interpreter и нативную реализацию; не считать Func указателем на тело C++ без доказательства.
4. **Завершить метаданные UClass/UStruct/UEnum.** Проверить размеры классов и структур, PropertiesSize, наследование, списки полей, значения enum и необходимые связи — без копирования неподтверждённых offsets из другой версии Unreal.
5. **Собрать воспроизводимый потоковый экспорт SDK.** Использовать уже сохранённые FName и UObject Registry; экспортировать классы, структуры, свойства, функции и сводные данные в удобные JSONL/отчёты или эквивалентное представление. Не повторять завершённые выгрузки без конкретной причины.
6. **Сопоставить функции с IDA.** Перевести адреса через проверенный slide правильного образа/модуля, классифицировать thunk/import/shared interpreter/native implementation, формировать проверяемые связи и confidence. Изменять IDB только отдельной разрешённой операцией и по правилам incremental naming.

### Критерии готового первого SDK

- Структурные связи проверены на данных Silver Palace, а не только названы по аналогии с Unreal.
- Для выбранных реальных игровых и базовых классов видны наследование, поля, типы, размеры и смещения.
- Для выбранных функций видны имена, владелец, параметры, типы параметров, возвращаемые значения и подтверждённая классификация Func pointer.
- Есть воспроизводимый экспорт с контролем ошибок, пропусков, циклов, unreadable/unmapped областей и явным COMPLETE/PARTIAL/FAILED.
- Результаты можно использовать для систематического исследования Silver Palace в IDA.

### Уже выполненная база — не повторять

- Mach-O core address-space mapping и read-only reader.
- FName decoding; полная выгрузка имён UObject и Class.
- Полный UObject Registry: 379,591 строк/слотов, 375,561 объектов, 4,030 NULL slots; 375,561 декодированное имя объекта и 375,561 декодированное имя класса, ноль ошибок в сохранённом отчёте.
- Полная проверка Outer: 356,333 ненулевые связи разрешаются в реестре, цепочки завершаются ROOT, циклов и unresolved parents нет.
- Поиск Reflection structural candidates: выполнен широкий проверочный scan; семантическая relationship validation для кандидатов ещё не завершена.

Эти источники и датасеты нужно переиспользовать. Не просить пользователя заново извлекать имена или UObject Registry, не запускать повторный полный экспорт без доказанной необходимости и не создавать новый core dump.

### Текущая оценка объёма — плановая, не гарантия

Ориентир, ранее сообщённый пользователю: около 5–6 часов уже затрачено на основной прогресс и около 13–28 часов дополнительной активной работы до первого полезного SDK (примерно 18–34 часа суммарно). Это приблизительная оценка по истории совместной работы, а не точный таймер. Пересматривать её по фактическим результатам запусков и отчётов; не выдавать её за обещанный срок или процент технической готовности. Оценка «около трети пути» — только грубая субъективная оценка первого полезного результата, не измеренная метрика.

### Правило против ухода в сторону

Перед каждым новым действием по Core SDK Explorer свериться с этим планом и текущим статусом в worklog. Выбрать ближайший незавершённый пункт, не начинать побочные направления и не повторять завершённое. Если новая идея не приближает восстановление Reflection/SDK и не устраняет конкретный технический блокер, отложить её в отдельный workstream. При вопросе «что дальше?» назвать следующий незавершённый этап и его точный статус, отделяя подготовленный, но не запущенный скрипт от реально полученного результата.


## Цель

Сделать единый offline read-only Core SDK Explorer для уже существующего локального файла ~/sp.multikey.core. Инструмент должен постепенно извлекать из снимка памяти Silver Palace:

1. корректную карту виртуальных адресов Mach-O core → смещения в файле;
2. FNamePool и строки FName;
3. GUObjectArray / UObject registry;
4. UObject, UClass, UStruct, FField/FProperty, UFunction и связи между ними;
5. где возможно — соответствие UFunction exec-thunk адресам в IDA и дальнейшие проверенные переходы к нативной реализации.

Не пытаться сразу писать полный Dumper-7. Двигаться контрольными точками: сначала доказать чтение байтов по VA, затем несколько настоящих имён, затем несколько корректных UObject и только потом масштабировать извлечение.

## Жёсткие ограничения

- Использовать существующий ~/sp.multikey.core; не создавать новый core, не инициировать повторный capture и не просить пользователя снимать дамп заново без доказанной необходимости.
- Файл открывать только read-only (например, mmap.ACCESS_READ); никаких изменений файла.
- Никаких attach к процессу, Frida/Gadget, LLDB live process, чтения live memory или записи в игру в рамках этой цели.
- Никаких IDA rename/comment, patch или изменения IDB на этапах 0–4. Связи с IDA сначала только формировать как кандидаты/отчёт. IDB-изменения — отдельная явно разрешённая операция с доказанным delta.
- Не заполнять пропуски нулями. Недоступный/не сохранённый диапазон должен возвращать явный статус UNMAPPED / NOT_FILE_BACKED / AMBIGUOUS, а не нулевые байты.
- Не использовать типичные оффсеты UE5.4, размер чанка, размер FName, выравнивание или расположение Blocks как истину до подтверждения именно на этой сборке.
- Не путать виртуальный размер сегмента с file-backed размером.
- Не смешивать термины: глобальный GUObjectArray, FUObjectArray, ObjObjects, Objects pointer table, FUObjectItem chunks и сами UObject — разные уровни.
- Не считать UFunction::Func прямым адресом тела C++-функции: обычно это exec-thunk/обёртка; Blueprint может вести к общему интерпретатору.
- Не объявлять отсутствие объекта/имени доказанным, если соответствующие байты отсутствуют в core.
- Каждая стадия обязана выдавать счётчики прочитанного/непрочитанного, ошибки и статус COMPLETE / PARTIAL / FAILED.

## Что уже подтверждено архивными файлами репозитория

### Сам core и Mach-O mapping

- Канонический локальный файл пользователя: ~/sp.multikey.core.
- Ранее зафиксированный размер: 11,733,532,672 bytes.
- Существующий парсер: archive/source/tools/map_asset_inventory/ProbeCoreMapStatus.py.
  - Проверяет Mach-O 64 header / ARM64 / MH_CORE.
  - Разбирает LC_SEGMENT_64 в поля vmaddr, vmsize, fileoff, filesize.
  - Имеет read_virtual(data, segments, address, size), который использует file-backed конец vmaddr + filesize, возвращает None, когда адрес не покрыт; это полезная основа.
  - Текущая реализация read_virtual линейно ищет сегмент при каждом чтении и при пересечении диапазонов берёт первый match. Для массового декодирования нужно заменить это на заранее отсортированный индекс и явную проверку overlap/ambiguity.
- Завершённый отчёт: archive/reports/probes/SilverPalace_Core_MapStatus_Probe_Complete_20261219.txt.
  - MH_CORE, ARM64.
  - 9,804 load commands; 9,736 file-backed segments.
  - Найден embedded main image, preferred image base 0x100000000; отдельно зафиксирован slide 0x4D0000.
  - Core segments в основном анонимные; нельзя полагаться на имена сегментов вроде __TEXT в core.
- В archive/reports/probes/SilverPalace_Core_MapStatus_Candidate_Verification_20261219.txt проверены четыре SPMapStatus UObject-кандидата; три configured map objects. В нём SPMapStatusUClassPointer=0x78B5A6C10 — это указатель на конкретный UClass, НЕ глобальный GUObjectArray.

### Старые ориентиры, пока не считать подтверждёнными

Из предыдущих исследовательских заметок/контекста упоминались:
- NameRegistry = 0x10D6BDE00 — кандидат на FNamePool/registry; точное значение и роль нужно повторно доказать по raw evidence.
- 0x78B3777B0 — ранее назывался Object table, но адрес похож на динамическую память. Пока не установлено, является ли это FUObjectArray, ObjObjects, массивом указателей на чанки или другим уровнем.
- 0x10D535EB8 и runtime/core VA 0x10DA05EB8 — ранее упоминались как адрес IDA и соответствующий VA chunk table. Не копировать это соответствие вслепую: повторно вычислить VA из фактической preferred image address и slide именно этого image; сверить арифметику и file mapping.
- Ранее сообщалось о 379,591 объекта/элементе и 6 чанках по 65,536. Это пока исторический результат; перед использованием заново установить, что 379,591 — именно NumElements, MaxElements или другая величина, и проверить поля NumChunks/MaxChunks.
- Ранее упоминались 125,964 уникальных Name ID и 6,702 candidates — это не верификация FNamePool. Не считать итогом чтения имён.
- Никаких перечисленных кандидатов не считать подтверждённым только потому, что он есть в старой заметке. Нужна воспроизводимая проверка на этом core.

## Технические ловушки, которые нельзя забыть

### Mach-O core address space

- Для чтения VA допустим только file-backed интервал сегмента: [vmaddr, vmaddr + filesize). vmsize нужен для описания виртуально существующего, но возможно отсутствующего в core хвоста.
- File offset: fileoff + (VA - vmaddr); обязательно проверить, что вычисленный диапазон не выходит за фактический размер файла.
- Построить индекс один раз: отсортировать file-backed сегменты по vmaddr; использовать бинарный поиск (bisect). Не делать полный проход по 9,736 сегментам на каждый pointer dereference.
- Отдельно обнаруживать пересекающиеся file-backed VA диапазоны. При нескольких совпадениях не брать первый молча: вернуть AMBIGUOUS и вывести все сегменты.
- Чтение через границу сегмента разрешать только если следующий VA-диапазон покрывает остаток без дырки и без неоднозначности. Иначе вернуть частичный результат + точный gap.
- Различать: VA не принадлежит ни одному vmsize; VA принадлежит vmsize, но не filesize; VA находится в файле, но диапазон пересекает gap; file offset повреждён/вне файла; overlap.
- Проверить reader на известных контрольных адресах из SPMapStatus candidate report и сравнить декодированные поля/байты с исходным archived report. Это контроль правильности reader, не доказательство FNamePool.
- Сравнить новую indexed read реализацию со старой ProbeCoreMapStatus.read_virtual там, где отображение однозначно; расхождения объяснить до перехода к именам.

### FNamePool / FName

- Сначала определить реальную структуру FNamePool/FNameEntryAllocator в этой сборке. Не принимать автоматически Blocks +0x10, 8,192 pointers, 64-KiB block, index >> 16, offset * 2, Header layout и align=2.
- Установить реальные offsets Lock, CurrentBlock, CurrentByteCursor, Blocks[], размер блока, число pointer slots, правила адресации FNameEntryId.
- Последовательно пройти block 0 по фактической схеме allocator: header → длина/encoding → следующий корректно выровненный offset. Проверять, что цепочка не уходит за block capacity и что записи не пересекаются.
- Не путать EName и FNameEntryId/ComparisonIndex: enum EName может переводиться в EntryId через отдельную ENameToEntry таблицу. Не требовать, чтобы FNameEntryId 1–5 содержали ByteProperty/IntProperty и т. п.
- None — хороший тест, но фиксированные enum-значения проверять через установленное соответствие EName→EntryId, не через предположение об идентичности индексов.
- Установить layout самого FName: минимум проверить ComparisonIndex и Number; выяснить, включён ли case-preserving layout с DisplayIndex. Не переносить размер 8 bytes без доказательства.
- Установить реальные правила narrow/wide string, заголовок, hash bits, длину, terminator и stride/alignment. Не декодировать только ASCII и не считать невалидную запись концом блока без проверки.
- Проверить несколько известных имён типов свойств/классов, но не ждать, что они обязаны идти рядом с None или занимать заранее известные индексы.
- Отчёт должен отдельно показывать прочитанные записи, wide записи, некорректные записи, дырки/нечитаемые блоки и до какого offset block 0 цепочка валидна.

### GUObjectArray / UObject

Разложить адреса по уровням:
1. глобальный слот/символ GUObjectArray в data сегменте образа;
2. сама структура FUObjectArray;
3. вложенная ObjObjects (FChunkedFixedUObjectArray);
4. Objects — указатель на массив chunk pointers;
5. каждый chunk и его FUObjectItem;
6. указатель на UObject внутри item.

Не считать heap address глобальным символом. Найти глобальный слот через статический указатель/xref/структуру в image data либо через проверенную цепочку из уже найденных объектов; затем проследить dereference уровни.
- Проверить MaxElements, NumElements, MaxChunks, NumChunks, pointer table и размер/stride FUObjectItem. Типовые 65536 и 0x18 использовать лишь как проверяемые гипотезы.
- Выборка объектов минимум из нескольких разных chunks и с разными InternalIndex. InternalIndex должен согласовываться с позицией элемента.
- Для UObject перепроверить ClassPrivate, FName поля, Outer и флаги по нескольким контрольным известным объектам. Не фиксировать UObject layout по одному объекту.
- Проверить Class → Class, Object/базовые классы, SuperStruct и разумные null/cycle guards; не требовать конкретного объекта на index 0 до проверки версии/варианта массива.
- Отдельно подсчитывать: NumElements, item slots visited, null items, item pointers captured, UObject headers captured, invalid class pointers, undecodable names, unreadable gaps. Не выдавать число прочитанных объектов за NumElements.

### Reflection / SDK

Только после валидированных reader + names + object array:
- Сначала определить offsets/semantics UField, UStruct, UClass, UFunction, FField/FProperty на этой сборке, а не применять таблицу UE5.4 напрямую.
- Для UClass/UStruct обследовать SuperStruct, Children, ChildProperties и PropertiesSize; установить, какая цепочка относится к UFunction и какая к FProperty/FField.
- FField chain: проверить Class/Owner/Next/Name/Flags, guards от циклов и недоступных указателей.
- Собрать Property: тип класса, имя, ArrayDim, ElementSize, PropertyFlags, Offset_Internal и специфичные поля Bool/Enum/Object/Struct/Array/Map и т. п. — только если они прочитаны и подтверждены.
- Для UFunction собрать имя, flags, параметры (property chain), return/out/parm flags и Func pointer.
- UFunction::Func первоначально маркировать как EXEC_THUNK / FUNCTION_POINTER_CANDIDATE. Не называть автоматически настоящей C++ реализацией.
- Blueprint/native distinction: общий ProcessEvent/bytecode interpreter, Blueprint VM, native exec thunk, native implementation — разные категории, их нельзя смешивать.
- SDK dump должен быть воспроизводимым и потоковым: JSONL/JSON по этапам, без загрузки всего 11-GB core в RAM и без гигантского одного файла без checkpoints.

## План реализации и контрольные точки

### CP0 — базовая воспроизводимость (до кода)
- Повторно проверить существующий core path и размер только stat/read-only; не делать capture.
- Зафиксировать точный HEAD и SHA существующих ProbeCoreMapStatus.py / core reports; не менять их без необходимости.
- Выписать известные контрольные VA и их доказуемое происхождение.
- Статус: исторические source/report материалы уже прочитаны из репозитория; локальный файл пользователя в этом ходе не открывался и его текущая доступность не проверялась.

### CP1 — CoreAddressSpace reader (первый реальный этап)


#### CP1 implementation created — not yet executed (2026-12-20)

- Added `archive/source/tools/core_sdk_explorer/core_address_space_probe.py`.
- Git blob: `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`.
- Standalone Python 3 script; default input `~/sp.multikey.core`; output `/tmp/SilverPalace_Core_AddressSpace_Probe.txt`.
- Opens the core with `os.open(O_RDONLY)` and `mmap.ACCESS_READ`; it does not attach to the game, create a dump, or write to the core.
- Parses the core's ARM64 `MH_CORE` header and every `LC_SEGMENT_64`, including segments with no file-backed bytes.
- Validates `filesize <= vmsize`, file offset bounds, load-command bounds, and VM arithmetic.
- Builds sorted VM and file-backed interval indexes with bisect + prefix maximum end. Overlaps are detected; any read in an ambiguous VA range returns `AMBIGUOUS`. VA inside vmsize but outside filesize returns `NOT_FILE_BACKED`; uncovered VA returns `UNMAPPED`. No zero-fill is fabricated.
- Report includes all union gaps, all detected overlap ranges (with the overlapping segment pair), and vmsize-only tails.
- Performs 0x28-byte mapping-control reads for the four archived SPMapStatus objects at `0x7849BA590`, `0x786B23850`, `0x7692CD190`, and `0x788B10B50`; validates VTable, ObjectFlags, InternalIndex, ClassPrivate and the first raw FName word against the archived 2026-12-19 candidate-verification report.
- For each sample, performs read-only 8-byte target reads at its ClassPrivate and vtable pointers, and checks parity against a guarded version of the previous linear reader on uniquely mapped ranges.
- Adds negative/unavailable-range and, where a safe unambiguous test range exists, vmsize-only and adjacent-segment boundary tests.
- This is a CP1 mapping probe only. It does not read or interpret FNamePool, GUObjectArray, or reflection structures.
- **Execution status: NOT RUN.** The assistant has not accessed the user's Mac file. Do not claim CP1 passed until the user runs this exact source and supplies the report.
- Static syntax validation was attempted by downloading the immutable raw source into the assistant container, but container DNS resolution for raw.githubusercontent.com failed (`curl: (6) Could not resolve host`). Therefore no successful py_compile result exists; do not claim syntax validation passed. GitHub read-back did match the complete committed source content.

- Создать новый source namespace: archive/source/tools/core_sdk_explorer/.
- Написать read-only mapping probe; предпочтительный первый source: core_address_space_probe.py.
- Переиспользовать формат/проверки текущего Mach-O parser, но не копировать слепо все старые функции.
- Собрать сегменты, отсортировать file-backed VA ranges, проверить file bounds, gaps и overlaps, построить bisect lookup.
- Reader API должен возвращать bytes либо структурированный fail reason; не возвращать fabricated zeros.
- Прогнать контрольные чтения на нескольких известных SPMapStatus object addresses. Сверить поля и raw values с SilverPalace_Core_MapStatus_Candidate_Verification_20261219.txt.
- Output: /tmp/SilverPalace_Core_AddressSpace_Probe.txt, с CoreBytes, header identity, сегментами, индекс-статистикой, overlaps/gaps, контрольными чтениями, read/unread counts и итоговым STATUS.
- Acceptance: все file offsets в bounds; reader не выдаёт байты для VA вне file-backed ranges; известные контрольные объекты согласуются с архивным отчётом; все overlap/gap случаи явно показаны; indexed lookup работает без линейного скана на каждый read.
- Пока CP1 не COMPLETE, FNamePool не трогать.

### CP2 — FNamePool layout + первая выборка строк
#### CP2 candidate address/layout discovery probe added — not yet executed (2026-12-20)

- Added `archive/source/tools/core_sdk_explorer/fname_pool_candidate_layout_probe.py`.
- Current source blob: `086d1aa34e598c32d32f2ca6c867bb40088f0c8b`.
- The probe imports the already validated `core_address_space_probe.py` from the same directory; both source files must be downloaded into `/tmp/` before execution.
- It re-parses the core through the CP1 reader and independently locates the embedded main ARM64 MH_EXECUTE header by inspecting executable segments and its `__TEXT` vmaddr. It computes the preferred-to-runtime slide instead of blindly using the old remembered value.
- It inspects the historical `NameRegistry` candidate `0x10D6BDE00` in two domains:
  1. as a core/runtime VA directly;
  2. as a preferred/IDA VA translated by the computed embedded-main-image slide.
- If the embedded image cannot be uniquely identified, it may inspect `candidate + 0x4D0000) only as a clearly labelled historical fallback, never as a verified translation.
- For each mapped candidate window it prints raw bytes, qword/low32/high32 views, address-map classification for pointer-like qwords, and bounded 0x30-byte samples from mapped pointer targets.
- It does **not** assume the candidate is an FNamePool; does not parse Lock/CurrentBlock/CurrentByteCursor/Blocks; does not assume 64-KiB blocks, header bits, stride, or alignment; does not decode `None` or any FName string; does not bulk-scan 11 GB.
- Output: `/tmp/SilverPalace_FNamePool_Candidate_Layout_Probe.txt`.
- The source imports CP1 reader, so use the same immutable commit for both files to avoid API mismatch.
- **Execution status: NOT RUN.** The script is diagnostic only; candidate remains unresolved until output is reviewed.

### CP2 discovery acceptance before writing a decoder
- Establish whether `0x10D6BDE00` is already a runtime VA or a preferred/IDA VA; record exact conversion from embedded image evidence.
- Identify whether the candidate bytes themselves resemble a structure, a pointer slot, or unrelated data, based on the raw bytes and target ranges, not on assumed offsets.
- If there are block-pointer-like qwords, trace their targets only as raw captured memory and record their mapping; do not infer block index/capacity yet.
- Only after this, determine FNamePool/Allocator offsets from independent corroborating evidence and design the actual string decoder.

- Начать с кандидата 0x10D6BDE00 только после того, как его происхождение/адресный domain (preferred VA vs runtime VA) восстановлен по evidence.
- Найти pointer references/structure initializer в image data, если возможно, и проверить, указывает ли кандидат на глобал или на вложенную allocator structure.
- Подтвердить все offsets и размер blocks; сравнить разные гипотезы на нескольких независимых проверках.
- Декодировать последовательность записей block 0, затем проверить записи в других текущих blocks и known types. Проверять ENameToEntry отдельно.
- Протестировать FName как минимум: Name ID/index 0/None; два разных ComparisonIndex; Number=0 и ненулевой Number; narrow + wide; разные длины; выравнивание; блоковые границы.
- Acceptance: повторное декодирование тех же индексов даёт те же строки; цепочка block 0 не разваливается; known engine names найдены по фактическим entry IDs; EName mapping объяснён; все gaps отображены.
- Output после успеха: names.jsonl/CSV + report с layout/validation, не до этого.

### CP3 — GUObjectArray / UObject index
- Сначала заново вывести и подписать все старые адреса: global candidate, FUObjectArray, ObjObjects, Objects table, chunks, individual object. Не считать 0x78B3777B0 глобалом без доказательства.
- Найти global slot в image preferred VA или доказать другую схему размещения; преобразование runtime/core VA ↔ IDA EA делать через slide/segment relation именно нужного image.
- Провалидировать header/metadata fields, затем прочитать несколько объектов в разных chunks; проверить Name через CP2 и Class/Outer links.
- Acceptance: pointer chain непротиворечива; counts удовлетворяют конфигурации; InternalIndex согласуется с chunk/slot; несколько имён/классов/Outer правдоподобны и повторяемы; missing pages учитываются.
- Output: сначала sample report; полный objects.jsonl только после sample validation.

### CP4 — Classes, properties, functions
- Вывести подтверждённые offsets/размеры UClass/UStruct/UFunction/FField/FProperty и применить guards.
- Обходить цепочки с ограничением количества узлов и cycle detection.
- Получить sample из нескольких базовых/игровых/UMG классов; сравнить сериализованные сведения с доступными exports/reflection names.
- Acceptance: у выбранных классов стабильные имена, наследование, свойства/offsets и функции; offsets не выводятся из одной-единственной структуры.

### CP5 — IDA association и export
- Преобразовывать core runtime VA в preferred image VA через подтверждённый slide конкретного модуля; учитывать, что UFunction может ссылаться на код другого module/dylib.
- Сопоставлять Func pointer с функцией/адресом IDA, отмечать точное совпадение, thunk, import stub, shared interpreter, неразрешённое.
- Никаких bulk renames. Сформировать rename candidates с evidence и confidence; применять IDB name/comment только по правилам IDA_ANALYSIS_RULES.md, incremental delta и только после отдельного разрешения/проверки.
- Финальные outputs: names.jsonl, objects.jsonl, classes.jsonl, functions.jsonl, summary report и отдельная IDA mapping table. Не генерировать лишнее, если оно дублирует данные.

## Текущая позиция и следующий шаг

- Цель заведена. CP1 source создан в `archive/source/tools/core_sdk_explorer/core_address_space_probe.py` (blob `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`), но ещё не запускался на Mac пользователя.
- Существующий ProbeCoreMapStatus.py и два core reports — отправная точка; не перезапускать прежние сканы без причины.
- Первый следующий task: пользователь скачивает exact immutable source revision и запускает `python3 /tmp/core_address_space_probe.py` на существующем core. Если Python выдаёт исключение, сохранить полный traceback. После отчёта проверить фактический CP1 результат/контрольные чтения, исправить mapping-reader только по evidence и довести CP1 до COMPLETE. Не пытаться извлекать FNamePool в том же скрипте.
- Все новые исходники класть в archive/source/tools/core_sdk_explorer/, все результаты пользователя — в archive/reports/probes/, этот continuity log обновлять после каждой стадии/результата.
- Сессии соблюдать по REPOSITORY_RULES.md: максимум 20 минут на один рабочий цикл, давать короткий статус между существенными действиями.


## CP1 executed on user's Mac — CoreAddressSpace mapping validated (2026-12-20)

### User-run output preserved
- User ran the immutable source from commit `12d0a6eb94e395667d7c96ce94fcfeba1e2add36`.
- The shell block completed: curl succeeded, `python3 -m py_compile` returned success (because `set -e` continued), the script ran, report existence test passed, and final grep printed `STATUS=COMPLETE`.
- User additionally uploaded the complete 1,158-line report to GitHub root as `SilverPalace_Core_AddressSpace_Probe.txt`.
- The uploaded blob is being moved unchanged to `archive/reports/probes/SilverPalace_Core_AddressSpace_Probe_20261220.txt`; original Git blob SHA: `9a2915a3463b9fe9e6dba2d492f36a79edea7444`. Do not normalize/replace it; preserve the user upload byte-for-byte.

### Actual CP1 findings

- Core path: `/Users/denisrazuvaev/sp.multikey.core`.
- Core bytes: `11,733,532,672`, matching the historical size.
- Mach-O: magic `0xFEEDFACF`, CPU `0x100000C` (ARM64), filetype `4` (`MH_CORE`).
- Load commands: 9,804; load-command bytes: 721,664.
- Segment commands: 9,736; file-backed segments: 9,736.
- Total reported vmsize and filesize over segments: `11,732,402,176` bytes each. Thus the parsed segment table has no vmsize-only tails (`VMSIZEOnlySegments=0`); this does **not** mean every process VA is mapped.
- Virtual/file-backed interval indexes each contain 9,736 ranges. Both report zero overlapping ranges.
- The sorted union of file-backed virtual intervals contains 529 gaps. All 529 ranges were listed in the raw report. These are unmapped VA intervals; no bytes may be fabricated for them and no absence conclusion may be based on them.
- Core file size exceeds summed segment file-backed sizes by 1,130,496 bytes. This difference is not explained by this CP1 report; do not assume which non-segment/header/padding bytes account for it. It is not by itself a VA reader failure.
- Index uses bisection over sorted starts plus prefix-max-end disambiguation.

### Control-read validation

All four archived SPMapStatus object controls matched:
- `0x7849BA590`: VTable `0x10C977FE8`, ClassPrivate `0x78B5A6C10`, ObjectFlags `0`, InternalIndex `372937`, first raw FName word `373074`.
- `0x786B23850`: same VTable/ClassPrivate/flags/FName first word, InternalIndex `290643`.
- `0x7692CD190`: same VTable/ClassPrivate/flags/FName first word, InternalIndex `291017`.
- `0x788B10B50`: same VTable/ClassPrivate, ObjectFlags `0x31`, InternalIndex `45911`, first raw FName word `1711570`.

Each control read returned exactly 40/40 bytes. All four matched the archived expected values and all four matched the previous linear-reader byte output. For each ClassPrivate and VTable pointer, the 8-byte target read resolved to file-backed data.

Counters:
- Read requests: 13.
- Successful reads: 13.
- Failed reads: 0.
- Bytes returned: 240.
- Control objects: 4/4 matching.

Special tests:
- `0xFFFFFFFFFFFFFFFF` classified `UNMAPPED`.
- No unambiguous vmsize-only tail existed to test `NOT_FILE_BACKED`; report records `NO_UNAMBIGUOUS_FILELESS_TAIL_AVAILABLE`. This is not a failure because all parsed segments have `filesize == vmsize`.
- A 16-byte read crossing the adjacent boundary between segment 0 and segment 1 succeeded (`0x10BA4FFF8`, 16/16 bytes).
- Special tests: PASS.

### Interpretation / what CP1 proves and does not prove

- **CP1 is COMPLETE for the observed core segment map and the validated control addresses.** The VA reader correctly resolves the four independent known UObject prefixes, agrees with the older linear reader for those samples, rejects the max invalid VA, crosses a tested adjacent-segment boundary, and reports zero ambiguous overlaps.
- The 529 VA gaps are expected holes/unrepresented intervals in the captured address map; they remain hard unreadable boundaries. The report does not imply zero-filled pages.
- Since all file-backed segment ranges are also the full vmsize ranges, this file has no segment tails that are virtually described but omitted from segment file contents. However, the 529 inter-range VA gaps remain.
- The report does not validate any FNamePool layout, any GObjects/GUObjectArray structure, or any FName decoding. Four matching object prefixes validate the address reader, not the entire UObject layout.
- No new core capture, process attachment, live-memory read, game write, IDA modification, or FNamePool decoding occurred.
- Next: CP1 source may be treated as the reusable validated address-space layer. Proceed to CP2 by investigating the FNamePool candidate and its global/allocator layout using this reader. Keep mapping errors explicit and do not infer missing data across the 529 gaps.

### State after run

- Source: `archive/source/tools/core_sdk_explorer/core_address_space_probe.py`, blob `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`; successfully compiled and executed by user.
- Raw report is at the canonical path above after the GitHub move.
- Current CP1 status: **COMPLETE**.
- CP2 status: candidate address/layout discovery probe prepared in `archive/source/tools/core_sdk_explorer/fname_pool_candidate_layout_probe.py` (blob `086d1aa34e598c32d32f2ca6c867bb40088f0c8b`); not yet executed. FNamePool layout and name decoding remain NOT STARTED.


## CP2 candidate layout probe executed on user's Mac — address domain resolved, allocator/name-entry hypothesis emerging (2026-12-20)

### User-run output preserved
- User downloaded both source files from immutable commit `64eabf9fc2eddeb5faf9578acb80bc36c02907f1`, ran `python3 -m py_compile` on both, then executed `fname_pool_candidate_layout_probe.py`.
- The shell completed under `set -euo pipefail`; both downloads succeeded, the compile step did not abort, the probe ran, report existence test passed, and the final grep showed `PROBE_STATUS=COMPLETE` / `CANDIDATE_STATUS=UNRESOLVED`.
- Raw output archived at `archive/reports/probes/SilverPalace_FNamePool_Candidate_Layout_Probe_20261220.txt`. It was read back from main after saving; transcription corrections were applied to the first pointer qword's raw bytes and one copied qword value. The archive is the persisted transcript of the output supplied in chat.

### Address-domain finding — high confidence
- Embedded main executable header was independently found in the core at file offset `0x114000`, segment 0. Its preferred `__TEXT` address is `0x100000000`; runtime header is `0x1004D0000`; therefore computed slide is `0x4D0000`.
- The computed slide matches the historical value, but this run derives it from the embedded Mach-O rather than assuming it.
- Treating `0x10D6BDE00` as an already-runtime/core VA maps it to file-backed segment 3 and returns 256/256 bytes.
- Treating it as a preferred VA and adding the computed slide yields `0x10DB8DE00`, which maps to segment 4 but contains dense small integer-like data and no pointer candidates in the sampled qwords. The unshifted address contains a structured header-like area plus multiple mapped qword pointers.
- **Conclusion:** the historical `NameRegistryCandidateRaw=0x10D6BDE00` is very likely already a runtime/core VA. Do not add the slide to this candidate. This is an address-domain conclusion; its exact semantic type is not yet fully confirmed.

### Strong but still provisional allocator/name-pool evidence
- At direct candidate `0x10D6BDE00`, bytes at offset `+0xC0` begin `00 00 00 00 4B 4C 57 52`; at `+0xC8` the next two 32-bit values are `0xAE` and `0x9348`; at `+0xD0` begin qwords that resolve to mapped data targets including `0x78D060010`, `0x78D24C010`, `0x78D30C010`, `0x78F064010`, `0x78F1D4010`, and `0x78F21C010`.
- A plausible, **unconfirmed** interpretation is an enclosing NameRegistry/container at `0x10D6BDE00` with an allocator-like substructure beginning at `+0xC0`: an 8-byte lock-sized field, two 32-bit state fields (candidate CurrentBlock=`0xAE`, candidate CurrentByteCursor=`0x9348`), then a pointer array. These field names are hypotheses only; verify the pointer-table extent and slot semantics before adopting them.
- Sample pointer targets contain compact strings preceded by small binary headers. Examples include `None`, `ByteProperty`, `IntProperty`, `BoolProperty`, `ball_l`, `ball_r`, `SetForcedLodModel`, `SetReverseCulling`, `Multiply_VectorVector`, and `OnProjectileStopCallback`.
- Several observed 16-bit prefixes are numerically consistent with a possible FNameEntry-style header where `length = header >> 6`, low bit marks wide/narrow encoding, and entries are at least 2-byte aligned: `0x011E >> 6 = 4` (None), `0x0310 >> 6 = 12` (ByteProperty), `0x02C0 >> 6 = 11` (IntProperty), `0x0334 >> 6 = 12` (BoolProperty), `0x019A >> 6 = 6` (ball_l / ball_r), `0x046A >> 6 = 17` (SetForcedLodModel), and `0x061E >> 6 = 24` (OnProjectileStopCallback).
- **Correction after byte-boundary reinspection:** the apparent `AnimNode_SPWheelIK2` length anomaly was a misread boundary, not contradictory evidence. At `0x78D24C010`, header bytes `82 04` decode to length 18, and the next 18 bytes spell `AnimNode_SPWheelIK`. The following byte `32` is not a suffix character; together with the next byte `05` it forms the next little-endian header `0x0532`, whose `>> 6` length is 20 and whose payload begins `FootVirtualPlaneData`. The next prefix at offset 42 is `5E 05`. Thus this sample also supports the candidate 16-bit header scheme. The next probe must still verify sequential parsing, padding/alignment, and boundaries on the actual bytes rather than rely only on visual inspection.
- The six sampled pointer targets are file-backed and each 48-byte read succeeded. This does not yet establish all pointer slots, block count/capacity, allocator semantics, or a full sequential parse.

### Status and restrictions
- CP2 candidate address-domain discovery: **COMPLETE** for the direct-vs-slide comparison.
- Candidate type: **LIKELY NAME REGISTRY / CONTAINER WITH NAME-ENTRY DATA**, not fully confirmed.
- Allocator offset `+0xC0`, CurrentBlock `0xAE`, CurrentByteCursor `0x9348`, Blocks pointer-array start `+0xD0`, FNameEntry header formula, block size, and entry stride: **HYPOTHESES / NOT VALIDATED**.
- `FNamePoolLayoutValidated=NO`; `FNameDecodingPerformed=NO`; candidate probe's `CANDIDATE_STATUS=UNRESOLVED` remains accurate.
- Read-only existing core; no new capture, process attach, live read, game write, or IDA change.
- No IDA rename/comment/patch; CP2 is still offline layout discovery.

### Next concrete step
- Add a second read-only probe that tests the allocator-shaped candidate at `0x10D6BDEC0` without hardcoding UE block sizes or assuming all slots are valid.
- Read only the bounded pointer-slot range implied by the provisional current-block value (`0..0xAE`), classify every slot/target with CP1, count null/unmapped/duplicate pointers, and report the last occupied slot.
- Confirm whether `+0xD0` is truly a pointer table and whether slot `0xAE` maps to the candidate active block. Do not treat `0xAE` as CurrentBlock until this cross-check succeeds.
- On several independent target blocks, test candidate 16-bit header decoding and sequential boundaries (narrow/wide, lengths, alignment, malformed cases). Explicitly isolate the `AnimNode_SPWheelIK2` discrepancy rather than forcing it through the parser.
- Only once multiple block samples parse consistently should a small FName index/entry decoder be designed; no bulk extraction yet.


### CP2 allocator/pointer-table probe prepared — not yet executed (2026-12-20)

- Added `archive/source/tools/core_sdk_explorer/fname_pool_allocator_layout_probe.py`.
- Source blob: `5f8512bcacbe97f4841650bbad3f664068ca1c33`; source is 329 lines / 15,178 bytes.
- Local static syntax check: `python3 -m py_compile /tmp/fname_pool_allocator_layout_probe.py` succeeded. The committed Git blob SHA exactly matches the local file's `git hash-object`, so the checked source is identical to the committed source.
- It imports the validated `core_address_space_probe.py`; both files must be downloaded from the same immutable commit before running.
- It inspects the provisional allocator candidate at `0x10D6BDEC0` (NameRegistry + `0xC0`), reports the 8-byte leading field and two following uint32 candidates, then reads only pointer slots `0..CurrentBlockCandidate` (hard cap 4096; expected candidate value is 174, but this must be re-read from the core).
- It classifies every pointer target through CP1, counts null/unmapped/not-file-backed/ambiguous/duplicate values, and samples the first six block slots plus the candidate active slot.
- For each selected block it reads only 256 bytes and tests the provisional uint16 entry header (`length=header>>6`, low bit wide flag) plus 2-byte next-entry alignment, up to 16 entries. It reports exact headers, offsets, decoded payloads and padding; it does not skip malformed bytes.
- It also checks bounded reads immediately before and at the candidate active-block cursor. It does not assume block capacity/size, perform bulk name extraction, or decode FName indices/Number.
- Output: `/tmp/SilverPalace_FNamePool_Allocator_Layout_Probe.txt`.
- **Execution status: NOT RUN.** The script is diagnostic and leaves `FNamePoolLayoutValidated=NO`, `FNameDecodingPerformed=NO`; its provisional status labels do not imply acceptance.

Exact immutable source revision containing this probe: `63daf96e9dd2ca2e96f370db0f1283819498f163`.

Next action: user runs the two source files from that same revision on the existing `~/sp.multikey.core`, then supplies the report. Review the slot count/target classifications, selected block sequences, entry lengths/alignment, and active cursor reads before deciding whether allocator offsets or the FNameEntry header are validated. Do not move to FName index decoding or bulk extraction yet.


## CP2 allocator/pointer-table probe executed — 175/175 block pointers resolve; entry headers repeatedly parse (2026-12-20)

### User-run output preserved
- User ran `fname_pool_allocator_layout_probe.py` from immutable revision `63daf96e9dd2ca2e96f370db0f1283819498f163`; both downloads completed, both source files passed `python3 -m py_compile`, the probe completed, and `CLIPBOARD_STATUS=EXIT_0`.
- Full report archived at `archive/reports/probes/SilverPalace_FNamePool_Allocator_Layout_Probe_20261220.txt`.
- Read-back verification: 43,714 chars, 384 newline-terminated lines; exactly 175 contiguous `BLOCK_SLOT index=0..174` lines, and all seven selected `BLOCK_SAMPLE` sections are present.
- The report reflects the supplied stdout. It preserves all 175 pointer values and mappings, seven 256-byte samples, per-entry parses, cursor-adjacent bytes and read statistics.

### Allocator / pointer table evidence
- Allocator candidate `0x10D6BDEC0` is fully readable (32/32 bytes).
- Raw header:
  `00 00 00 00 4b 4c 57 52 ae 00 00 00 48 93 00 00 10 00 06 8d 07 00 00 00 10 c0 24 8d 07 00 00 00`.
- Candidate fields read little-endian at the tested offsets:
  - leading qword: `0x52574C4B00000000` (retain as raw lock-sized word; do not infer lock class/name from ASCII-looking bytes);
  - uint32 at allocator + 0x08: `0xAE = 174`;
  - uint32 at allocator + 0x0C: `0x9348 = 37,704`;
  - candidate pointer table starts at `0x10D6BDED0`.
- All slots 0 through 174 were read successfully: **175/175**.
- All 175 values are nonzero and unique; all 175 targets classify as FILE_BACKED. Counts: NULL=0, FILE_BACKED=175, UNMAPPED=0, NOT_FILE_BACKED=0, AMBIGUOUS=0, other slot failures=0, unique nonzero pointers=175.
- This is strong evidence that `+0xD0` is a pointer table and that its first 175 entries are valid block-like data pointers. Slot 174 resolves to `0x7C9C60010`, file-backed segment 9604.
- The table was deliberately read only through index 174. Slots beyond current-block candidate / actual table capacity remain untested; do not infer maximum capacity.

### FNameEntry-like sequence evidence
- Seven blocks were sampled at 256 bytes each: indices 0,1,2,3,4,5,174. All seven reads returned 256/256 bytes.
- The candidate parser decoded respectively **16, 11, 12, 10, 13, 12, 2** sequential entries before the bounded 256-byte samples ended.
- Examples of repeated structured entries:
  - Blocks[0]: `None`, `ByteProperty`, `IntProperty`, `BoolProperty`, `FloatProperty`, `ObjectProperty`, `NameProperty`, etc.
  - Blocks[1]: `AnimNode_SPWheelIK`, `FootVirtualPlaneData`, `HeightFieldResultUnit`, `BasicIK_GeneralConfig`, etc.
  - Blocks[2]: `ball_l`, `ball_r`, `LogSP_AAS_BeHit`, `SPLOG_AAS_FlightTrack`, etc.
  - Blocks[3]: `SetForcedLodModel`, `SetReverseCulling`, `SetStaticMesh`, `SetWorldPositionOffsetDisableDistance`, etc.
  - Blocks[4]: `Multiply_VectorVector`, `MultiplyByPi`, `NearlyEqual_FloatFloat`, etc.
  - Blocks[5]: `OnProjectileStopCallback`, `SetCameraLimit`, `SetCanControl`, etc.
  - Blocks[174]: resource paths under `../../../SilverPalace/Content/Audio/GeneratedSoundBanks/...`.
- The same candidate rule works across all seven samples: 16-bit little-endian header, `length = header >> 6`, low bit used as wide flag (all shown samples have wide=0), payload length in bytes for narrow strings, then next record starts at 2-byte alignment.
- The stop statuses in blocks[1..5] and [174] are `SAMPLE_TRUNCATED` after the fixed 256-byte read; these do not indicate malformed entries or corruption. Blocks[0] returned exactly 16 entries without a failure.
- This is strong cross-block evidence for the entry header/payload/2-byte alignment hypothesis, but it does not test a wide entry yet and does not establish FNameEntryId mapping or FName.Number semantics.

### Active-block / cursor evidence
- Candidate active slot 174: pointer `0x7C9C60010`, target FILE_BACKED in segment 9604.
- Candidate cursor: `0x9348` bytes; computed address `0x7C9C69358`.
- 64 bytes immediately preceding that address were readable and end in the resource path text `.../Media/65/654167887.wem`.
- A 64-byte read at the cursor also succeeds, but begins `09 00 09 00...` and contains UTF-16-like tab/JSON text. This is not yet a demonstrated next FNameEntry header.
- **Conclusion:** active block index 174 is strongly supported by 175 sequential valid pointers and its resource-path payload. The exact interpretation of `0x9348` as CurrentByteCursor is **not yet confirmed**: no complete sequential walk from active block offset 0 to exactly 0x9348 has been performed. The preceding bytes being path text are suggestive but insufficient to prove that the final entry ends exactly at the candidate cursor.

### Counters and status
- Total reads: 185; successes: 185; failures: 0; bytes returned: 3,352.
- Sample blocks read: 7; decoded entry counts: [16, 11, 12, 10, 13, 12, 2].
- Core remained read-only; no new capture, process attach, game write, or IDA change.
- Probe printed `PROBE_STATUS=COMPLETE`, but also `ALLOCATOR_LAYOUT_STATUS=PROVISIONAL` and `ENTRY_HEADER_STATUS=PROVISIONAL`. Preserve these distinctions.

### Current CP2 confidence
- Candidate address domain for `0x10D6BDE00`: **high confidence, already runtime/core VA**.
- Candidate allocator at `0x10D6BDEC0` and pointer-table start `+0x10` within it: **strong evidence**.
- First 175 entries of that table are distinct, valid block pointers: **confirmed for the sampled core bytes**.
- `CurrentBlock=174`: **strongly supported** (all 0..174 pointer slots exist and slot 174 points to a block containing coherent name-like records); table capacity / any later slots not established.
- FNameEntry-like 16-bit header, narrow encoding and 2-byte alignment: **strongly supported by seven independent block samples**, but wide encoding remains untested.
- `CurrentByteCursor=0x9348`: **unresolved** pending an exact full active-block walk.
- FNameEntryId packing, block/offset bit split, FName layout, Number semantics, EName mapping and full FNamePool identity/layout: **not validated**.

### Next concrete step
- Build a bounded active-block validation probe. It should walk only `Blocks[174]` from offset 0 up to the provisional cursor `0x9348` (37,704 bytes), with cycle/length/bounds guards, recording narrow/wide counts and the last several entries. The key acceptance test is whether the next aligned entry offset lands **exactly** at `0x9348`; if not, preserve the first failing offset and reason.
- Inspect a few pointer-table slots immediately after 174 (e.g. 175..182) as a small look-ahead only, to distinguish a null/unused tail from further initialized pointers; do not infer capacity from that small window.
- Add a small bounded scan of the first 512 bytes of each of the 175 already-validated block pointers to find at least one wide entry and verify UTF-16LE handling. Limit total bytes and report all non-readable/truncated samples; do not decode FName indices or export all names.
- Only after active cursor and wide encoding checks pass should a small entry-ID-to-block/offset mapping test begin. No bulk extraction yet.


### CP2 next-stage active block / wide-entry probe prepared — not yet executed (2026-12-20)

- Added `archive/source/tools/core_sdk_explorer/fname_pool_active_block_validation_probe.py`.
- Source blob: `c28faddf99a72ebc36c0e19f51911952251fbb9a`; 395 lines / 17,072 bytes.
- Local `python3 -m py_compile` succeeded. The entry-walk helper was also exercised against a synthetic narrow `None` record followed by a wide UTF-16LE character; it returned 2 entries, narrow=1, wide=1, zero decode errors, and exact end boundary. The committed Git blob matches the local Git object SHA exactly.
- The probe imports the validated CP1 reader; both source files must be downloaded from the same immutable commit.
- It re-reads only the allocator header and active pointer, then performs:
  1. a small look-ahead over pointer slots 175..182 (reported as observations only; not used to infer table capacity);
  2. one sequential read of active block 174 from offset 0 through the candidate cursor `0x9348` (37,704 bytes);
  3. a guarded stream walk using the provisional uint16 header, low-bit wide flag, narrow UTF-8 / wide UTF-16LE strict decoding, and 2-byte alignment, reporting first and last entries and whether the walk lands exactly at the stored cursor;
  4. a 512-byte prefix read from each of the 175 already-validated block pointers (total requested prefix data 89,600 bytes) to locate at least one wide entry and test UTF-16LE decoding across independent blocks.
- Hard bounds: cursor must be <=16 MiB; current block <4096; each block prefix is exactly 512 bytes; each header's encoded length is bounded by the uint16 representation; at most 24 wide examples retained. No full block dump, no FName index decoding, no bulk export.
- Output: `/tmp/SilverPalace_FNamePool_Active_Block_Validation_Probe.txt`.
- Status in source remains deliberately provisional: `ACTIVE_CURSOR_STATUS=PROVISIONAL`, `WIDE_ENTRY_STATUS=PROVISIONAL`, `FNamePoolLayoutValidated=NO`, `FNameDecodingPerformed=NO`.
- Exact immutable revision containing this source: `0acdbf936f6bdcab02fbda57bef70babe3dfae28`.
- **Execution status: NOT RUN.**

Next: user runs this source together with `core_address_space_probe.py` from that same immutable revision on the existing `~/sp.multikey.core`. Acceptance requires the complete active-block walk to land exactly at `0x9348` without decode errors, and at least one independent wide entry to decode strictly as UTF-16LE. If either fails, preserve exact first failure and do not force a layout.


## CP2 active-block boundary validated; wide entries not found in bounded prefixes (2026-12-20)

### User-run output preserved
- User ran `fname_pool_active_block_validation_probe.py` from immutable revision `0acdbf936f6bdcab02fbda57bef70babe3dfae28`; both downloads completed, both sources passed `python3 -m py_compile`, the probe completed, and clipboard returned exit 0.
- Raw report saved at `archive/reports/probes/SilverPalace_FNamePool_Active_Block_Validation_Probe_20261220.txt` and read back.
- Source report evidence includes first 8 and last 16 records of the active block, all eight look-ahead slots, block-prefix scan counters, cursor bytes, read counters, and statuses.

### Strong confirmation of CurrentBlock / CurrentByteCursor
- Header read again reports `CurrentBlockCandidate=174` and `CurrentByteCursorCandidate=0x9348` (37,704 bytes).
- Look-ahead pointer slots 175..182 are all exactly zero; all eight slot reads are successful and classify as NULL. This supports 174 being the current last initialized block in this snapshot. It does not establish total table capacity.
- Active slot 174 resolves to `0x7C9C60010`, classified FILE_BACKED.
- A single full read of exactly 37,704 bytes from the active block succeeded.
- Sequential parser walked the entire interval `[0, 0x9348)`:
  - 660 records;
  - 660 narrow, 0 wide;
  - 0 decode errors;
  - next aligned entry offset is exactly `0x9348`;
  - stop reason `EXACT_END_BOUNDARY`;
  - final record index 659 begins at offset `0x92F8`, header `0x13AA`, length 78, and ends exactly at `0x9348`.
- **Conclusion:** the field at allocator + 0x0C is strongly confirmed as the active block's byte cursor for this snapshot, and allocator + 0x08 is strongly confirmed as current block index 174. This is no longer merely a candidate based on a single preceding path and an arbitrary following memory region: the complete sequential entry walk ends exactly at the stored cursor with no trailing bytes or parser error.
- The 64-byte read after cursor at `0x7C9C69358` still begins UTF-16-like tab/JSON text. It is outside `[0, CurrentByteCursor)`; do not treat it as another entry or as evidence against the exact boundary.

### Wide-encoding search result — bounded negative only
- The probe read the first 512 bytes from each of blocks 0..174:
  - requested blocks: 175;
  - successfully read: 175;
  - unreadable: 0;
  - parsed entries across prefixes: 1,831;
  - wide entries: 0;
  - decode errors: 0;
  - prefixes ending due to the fixed 512-byte sample boundary: 168;
  - other stops: 0.
- **No wide entry was found in the first 512 bytes of any initialized block.** This does not prove that no wide FNameEntry exists later in those blocks or elsewhere in captured memory. Wide format remains unverified.
- Active block's entire current prefix through cursor also has only narrow entries (660/660).

### Counters and status
- Total reads: 362; successes: 362; failures: 0; bytes returned: 128,872.
- Eight look-ahead slots are all NULL; all 175 initialized block pointers remain confirmed from the preceding probe.
- Existing core opened read-only; no new capture, process attach, game write, or IDA change.
- Probe emitted `PROBE_STATUS=COMPLETE`, while `ACTIVE_CURSOR_STATUS=PROVISIONAL` and `WIDE_ENTRY_STATUS=PROVISIONAL` remain source-level status labels. Analyst assessment: cursor/index semantics are strongly supported by exact full walk; wide flag remains untested.

### Current CP2 confidence update
- `NameRegistry=0x10D6BDE00` already-runtime/core VA: **high confidence**.
- Allocator-like structure at `0x10D6BDEC0`, leading lock-sized word, two uint32 fields, and pointer table at allocator `+0x10` (registry `+0xD0`): **strongly supported**.
- `CurrentBlock=174`: **strongly supported / operationally confirmed for this snapshot** by all 175 valid pointer slots 0..174 plus eight NULL look-ahead slots.
- `CurrentByteCursor=0x9348`: **strongly supported / operationally confirmed for this snapshot** by exact sequential walk of 660 entries to the stored boundary.
- Narrow FNameEntry header/payload/alignment: **strongly validated on the tested samples and all 660 active-block entries**.
- Wide FNameEntry encoding: **not yet validated**; none found in 1,831 bounded prefix entries.
- FNameEntryId block/offset bit split, index unit/packing, FName field layout, Number semantics, DisplayIndex/case preservation, EName mapping and complete FNamePool semantics: **not validated**.

### Next concrete step
- Do not repeat the cursor walk or 175-slot pointer validation; those are now established for this core snapshot.
- Investigate FNameEntryId packing with a targeted cross-check against the known UObject control objects already archived by CP1. Preserve the raw 32-bit words and candidate formulas side by side; don't assume high-16/low-16 until several independent object-name indices resolve to coherent entries in the validated block table.
- Separately investigate wide entries with an evidence-driven strategy. The first 512 bytes of each block are negative only; before broadening the scan, infer each captured data allocation's safe readable extent from neighboring pointer layout / mapped segment bounds and explicitly cap each read. Do not equate the 4-MiB segment mapping with a FName block's logical capacity.
- Once FNameEntryId mapping is confirmed, test FName's raw comparison/display/number fields using multiple objects and duplicate-number examples, then establish EName mapping independently. No bulk name export yet.


### CP2 FNameEntryId mapping probe prepared — not yet executed (2026-12-20)

- Added `archive/source/tools/core_sdk_explorer/fname_entry_id_candidate_probe.py`.
- Latest source blob after safety-guard update: `1962ecf7cef06b6b1aca6b2863edab722b1acee2`.
- Immutable source revision: `0e62f53b558dbdf87ddf9164f7eedfb05d43b537`.
- The probe imports the validated CP1 reader and uses the confirmed allocator/table addresses. It re-reads the four CP1 control UObjects at `0x7849BA590`, `0x786B23850`, `0x7692CD190`, `0x788B10B50`, dumping four raw uint32 words beginning at object + `0x18`. It compares the first raw word to the historical FNameIndex values 373074 (three configured MapStatus objects) and 1711570 (unconfigured MapType 0).
- It preserves the second word as raw data only; the large values `0x7FFD5C6F`, `0x7FFEB439`, `0x7FFEB429`, and `0` are **not** labelled Number/DisplayIndex/anything without evidence.
- For each unique first word, it enumerates candidate high-bit block / low-bit offset splits with offset widths 12..20 and tests both byte-offset and 2-byte-unit interpretations. Each candidate reads the uint16 entry header and bounded payload through CP1, tests the current candidate header/encoding rule, performs strict UTF-8/UTF-16LE decode according to the low bit, and records the decoded text / printability / next aligned offset. It does not declare a winning formula automatically.
- Added guards for current block <4096 and cursor <=16 MiB. No block scan, bulk name export, IDA operation, or core mutation.
- Output: `/tmp/SilverPalace_FNameEntryId_Candidate_Probe.txt`.
- **Execution status: NOT RUN.** A successful local `py_compile` result has not yet been recorded for this new probe; the user's command will compile both dependencies before running. The GitHub read-back confirms the expected source content/blob only.
- Candidate formula to watch, **not an assumption**: 16 offset bits gives index 373074 → block 5 / byte offset `0xB152`, and index 1711570 → block 26 / byte offset `0x1DD2`. The probe also tests other splits and doubled offsets; only consistent decoded entries across both independent IDs can support a formula.

Next: download both source files from immutable revision `0e62f53b558dbdf87ddf9164f7eedfb05d43b537`, run `python3 -m py_compile`, then the candidate probe on the existing core. Review all candidate formulas and raw control fields. Do not interpret the second FName word or claim the high16/low16 split until the evidence discriminates it from alternatives.


## CP2 FNameEntryId encoding strongly supported by two control IDs (2026-12-20)

### User-run candidate probe
- User ran `fname_entry_id_candidate_probe.py` from immutable revision `0e62f53b558dbdf87ddf9164f7eedfb05d43b537` against the existing `~/sp.multikey.core`. The two source downloads completed, `python3 -m py_compile` completed without an error, the probe completed, and clipboard returned exit 0.
- Raw-result artifact created at `archive/reports/probes/SilverPalace_FNameEntryId_Candidate_Probe_20261220.txt`. **Important preservation limitation:** the chat paste contained long per-candidate decoded text and `raw=` payload hex fields. The committed artifact is an explicitly labelled compact transcription, not a byte-identical/full verbatim copy; those long payload dumps were not reproduced. The transcript still records all 32 candidate outcomes, all control-object fields, counters and statuses. Do not claim verbatim preservation.
- Core: existing `/Users/denisrazuvaev/sp.multikey.core`, 11,733,532,672 bytes. Re-read allocator state: CurrentBlock=174, CurrentByteCursor=0x9348, BlocksTableVA=0x10D6BDED0.
- Controls read: 4/4. Two unique first FName words. Total reads 82/82, zero failures, 14,296 bytes. Core read-only; no new capture, attach, game write or IDA change.

### Mapping rule supported by both IDs
The only tested formula that coherently resolves both distinct IDs to single printable names is:
- `BlockIndex = EntryId >> 16`
- `OffsetBytes = (EntryId & 0xFFFF) * 2`
- `EntryVA = Blocks[BlockIndex] + OffsetBytes`

Exact tested mappings:
1. `EntryId=0x0005B152` (373074): block 5, raw offset 0xB152, byte offset 0x162A4; block pointer `0x78F21C010`; entry VA `0x78F2322B4`; header `0x02C0` → length 11, narrow; strict decode gives **`SPMapStatus`**. This same ID occurs in MapType1, MapType2 and MapType3.
2. `EntryId=0x001A1DD2` (1711570): block 26, raw offset 0x1DD2, byte offset 0x3BA4; block pointer `0x78F37C010`; entry VA `0x78F37FBB4`; header `0x0534` → length 20, narrow; strict decode gives **`Default__SPMapStatus`**. This ID occurs in UnconfiguredMapType0.

### Competing formulas / rejection evidence
- The 15-bit split with multiplier 1 does decode the second ID to `OcclusionStartupTimerHandle`, but fails the first ID: block 11 / offset 0x3152 begins with header 0x0078, length 1, followed by a strict decode error. Therefore it does not explain the pair and is not accepted.
- The 16-bit split with multiplier 1 fails both: the first ID points to a wide/gibberish decode (header 0x7461); the second produces a strict UTF-8 decode error (header 0x5F72).
- Other tested splits (12..20 offset bits, multipliers 1 and 2) yield out-of-range blocks, zero-length records, strict decode errors, or non-printable/gibberish results. Probe counters: 32 tested; 4 block-out-of-range; 3 zero-length; 16 strict decode errors; 3 printable decodes. Of the 3 printable decodes, only the two names above form a coherent mapping for both distinct control IDs.
- The printable string from one candidate alone is not sufficient; the two-ID consistency is the deciding evidence.

### Confidence and boundaries
- FNameEntryId packing as high 16-bit block index plus low 16-bit offset in 2-byte units: **high confidence / strongly supported for this core snapshot**, because two distinct IDs from four known UObject controls resolve to coherent, context-consistent entries while the enumerated alternatives do not resolve both.
- This does **not** mean the entire FNamePool/FName layout is validated. The probe itself reports `FNamePoolLayoutValidated=NO`, `FNameDecodingPerformed=NO`, and `FNAME_ENTRY_ID_STATUS=UNRESOLVED`; retain these source-level statuses, while documenting the analyst's stronger but bounded assessment above. No pool-wide or bulk FName export has been performed.
- The second raw word at object +0x1C remains uninterpreted: values are 0x7FFD5C6F, 0x7FFEB439, 0x7FFEB429 and 0. Do not call it Number, DisplayIndex, or any other named field yet.
- Wide FNameEntry encoding remains unverified. Earlier scan covered only the entire active block through cursor (660 narrow entries) and first 512 bytes of each initialized block (1,831 prefix entries); no wide entry was found there. This is a bounded negative, not proof of absence.
- No EName mapping, casing/display semantics, Number semantics, or full FName struct layout is established.

### Next concrete step
- Do not repeat the 32-formula probe, 175-slot pointer scan, or exact active-block cursor walk.
- Move to a bounded GUObjectArray/FUObjectArray structure-discovery stage using the existing read-only address-space reader. Establish the global slot, FUObjectArray, ObjObjects, Objects pointer table, chunk pointers, and FUObjectItem separately; validate counts and readable extents before enumerating.
- Once a few UObject records are independently validated across more than one object-array chunk, use their first raw FName word to test additional IDs against the now strongly supported mapping rule. Keep the second FName word raw until a controlled Number/DisplayIndex test exists. No bulk export and no IDA changes.


## CP3 — bounded GUObjectArray discovery probe prepared (2026-12-20)

### Historical candidates to retest, not assumptions

- Heap candidate previously called "Object table": `0x78B3777B0`. It is not yet classified as FUObjectArray, ObjObjects, the Objects pointer table, or a chunk.
- Preferred-image candidate previously recorded as `0x10D535EB8`. The current probe re-finds the embedded main ARM64 image and recomputes its slide before deriving the runtime/core candidate.
- Historical runtime/core candidate: `0x10DA05EB8`. It is compared with the newly computed address rather than accepted from memory.
- Historical count `379591` and six chunks of `65536` are comparison values only. The probe does not declare them to be NumElements / NumChunks.

### Probe source

- Added `archive/source/tools/core_sdk_explorer/guobjectarray_discovery_probe.py`.
- Source blob: `e74da4c582a4294becfb74e2ba1895aa932a9af4`.
- Immutable source revision: `102535d20f9ee661431230ebe43dd09f6b768145`.
- Imports the validated CP1 reader from `core_address_space_probe.py`; download both from the same immutable revision.
- Recomputes the embedded main-image slide from its actual Mach-O header and `__TEXT` segment, then checks the historical preferred/runtime address conversion.
- Inspects bounded 0x100-byte windows around the historical heap candidate, the preferred-image candidate, the historical runtime candidate, and the newly computed runtime candidate.
- Builds a capped list of possible pointer-table addresses from those roots and their observed pointer targets. It reports the first 12 qword slots, pointer classifications, and bounded target samples. This is discovery evidence only; a mapped pointer is not automatically a chunk.
- Re-reads the four known UObject controls and checks their previously observed InternalIndex values:
  - MapType1: `372937` at `0x7849BA590`
  - MapType2: `290643` at `0x786B23850`
  - MapType3: `291017` at `0x7692CD190`
  - UnconfiguredMapType0: `45911` at `0x788B10B50`
- For candidate tables with at least three distinct file-backed pointer targets, tests (without assuming) chunk-size candidates 32768 / 65536 / 131072, item-stride candidates 8..64 bytes, and possible object-pointer offsets 0 / 8 / 16 / 24 against those four control object addresses and InternalIndex values.
- The script does not sweep the 11-GB core, enumerate the object registry, decode reflection, infer count fields, modify the core, attach to the game, read live memory, or change IDA.
- Output: `/tmp/SilverPalace_GUObjectArray_Discovery_Probe.txt`.
- Execution status: **NOT RUN**. The user must run `python3 -m py_compile` and the probe on the existing local core. An assistant-container attempt to download the source for local compilation failed at DNS resolution for `raw.githubusercontent.com`; this is not a probe result and does not establish a syntax failure or success.

### What the next report must establish

- Whether the runtime candidate derived from the embedded image matches the historical `0x10DA05EB8`.
- Whether any candidate address actually behaves as a pointer table, with a coherent number of distinct mapped targets.
- Whether one table/chunk-size/stride/object-pointer-offset combination locates multiple (ideally all four) known UObject addresses at their recorded InternalIndex slots.
- Until those tests pass, keep global GUObjectArray, FUObjectArray, ObjObjects, Objects pointer table, FUObjectItem chunks and UObject addresses separate and unresolved.
- Do not promote the historical count or six-chunk hypothesis to NumElements/NumChunks, and do not start a full registry walk.



## CP3 — initial discovery output: runtime object-array header candidate found; sample-field parser defect corrected (2026-12-20)

### User-run output preserved

- User downloaded both source files from immutable revision `102535d20f9ee661431230ebe43dd09f6b768145`, ran `python3 -m py_compile`, and executed the probe on the existing `/Users/denisrazuvaev/sp.multikey.core`.
- The complete probe report body as supplied in chat is archived at `archive/reports/probes/SilverPalace_GUObjectArray_Discovery_Probe_Initial_Field_Offset_Bug_20261220.txt`.
- The report records 79/79 reads successful, zero read failures, 7,264 bytes returned. Core access was read-only; no new capture, attach, live read, game write or IDA change.
- Output status was `GUOBJECTARRAY_STATUS=DISCOVERY_ONLY`.

### Address-domain and root-structure findings

- Embedded main image found uniquely at file offset `0x114000`; runtime header `0x1004D0000`; preferred `__TEXT` `0x100000000`; computed slide `0x4D0000`.
- `0x10D535EB8 + 0x4D0000 = 0x10DA05EB8`, exactly matching the historical runtime candidate. This preferred-to-runtime conversion is confirmed for this image/snapshot.
- A 0x100-byte read at runtime candidate `0x10DA05EB8` shows:
  - `+0x00`: pointer `0x78B3777B0`, FILE_BACKED;
  - `+0x08`: zero;
  - `+0x10`: little-endian uint32 values `0x00100000` and `0x0005CAC7` (1,048,576 and 379,591);
  - `+0x18`: little-endian uint32 values `0x10` and `0x6` (16 and 6).
- Candidate table at `0x78B3777B0`: first six qwords are distinct, nonzero, FILE_BACKED pointers:
  0. `0x790400020`
  1. `0x793C44020`
  2. `0x7ACA40020`
  3. `0x79B95C020`
  4. `0x7AEDA8020`
  5. `0x7C961C020`
  Slots 6..11 in the 12-slot sample are NULL.
- The six-pointer table plus adjacent fields (Max-like value 0x100000, count-like value 379591, chunk-capacity-like value 16 and active-count-like value 6) form a **strong FChunkedFixedUObjectArray-shaped candidate**. This resembles the field order `Objects*`, `PreAllocatedObjects*`, `MaxElements`, `NumElements`, `MaxChunks`, `NumChunks`, but those semantics remain a hypothesis until object slots are linked to independently known UObject addresses.
- Therefore, the old count 379591 and six initialized chunks now have direct matching raw fields at the runtime candidate, not merely historical notes. Do not yet label them confirmed NumElements/NumChunks or promote the structure to a fully validated FUObjectArray/ObjObjects chain.
- Unadjusted preferred address `0x10D535EB8` does not contain mapped pointer-like qwords in this core view; use the computed runtime address for reads.

### Important probe defect — do not use initial 0/4 result

- The discovery probe initially misread UObject header fields. Its sample parser incorrectly used ClassPrivate at +0x08, ObjectFlags at +0x10 and InternalIndex at +0x14.
- The already validated CP1 reader's `verify_control_object` gives the correct offsets:
  - VTable +0x00 (qword)
  - ObjectFlags +0x08 (uint32)
  - InternalIndex +0x0C (int32)
  - ClassPrivate +0x10 (qword)
  - FName raw words +0x18
  - Outer +0x20 (qword)
- This exact defect explains nonsensical parsed sample values (ObjectFlags looked like the low half of ClassPrivate, InternalIndex=7, ClassPrivate unmapped) and caused `ControlObjectsReadWithExpectedIndex=0/4`, `ControlObjectsForMatching=0`, `BestControlObjectItemMatches=0/0`. These are **invalid tests caused by the probe parser**, not evidence against the candidate array, the core, or the known objects.
- Preserve the initial output as evidence of this mistake. Do not overwrite or delete it.

### Corrected probe source — not yet executed

- Corrected `archive/source/tools/core_sdk_explorer/guobjectarray_discovery_probe.py` to use the CP1-confirmed offsets and to print them in the report.
- Corrected source blob: `4bb17b8beb7ac35745a1a78aff1e6d4628077838`.
- Immutable source revision containing this correction: `d7584ae2a18beb46d4c26a78374212d9e1d24d04`.
- The next run must download corrected probe and `core_address_space_probe.py` from that same revision, run `python3 -m py_compile`, then rerun the probe on the existing core.
- The corrected run should test the six slot pointer table against four controls and candidate chunk sizes 32768 / 65536 / 131072, item strides 8..64 (including 0x18), and object pointer offsets 0 / 8 / 16 / 24.
- For chunk size 65536, the expected chunk slots from the historic indices are: MapType1 index 372937 → slot 5; MapType2 290643 → slot 4; MapType3 291017 → slot 4; UnconfiguredMapType0 45911 → slot 0. This is a test target, not a pre-assumed successful result.
- If an item-layout candidate points to all four exact object addresses, that is the required cross-check for the chunk table and the tested item stride/pointer offset. Still distinguish the embedded `FChunkedFixedUObjectArray` candidate from the enclosing `FUObjectArray` / global slot.
- Current CP3 status: **PARTIAL / STRUCTURE CANDIDATE FOUND; UObject-to-item linkage NOT YET TESTED VALIDLY.**



## CP3 — corrected discovery run validates the control-object pointer chain (2026-12-20)

### User-run corrected probe and preserved terminal output

- User downloaded `core_address_space_probe.py` and the corrected `guobjectarray_discovery_probe.py` from immutable revision `d7584ae2a18beb46d4c26a78374212d9e1d24d04`. The corrected discovery source blob is `4bb17b8beb7ac35745a1a78aff1e6d4628077838`; the address-space reader is the validated CP1 source.
- The user ran `python3 -m py_compile` on both scripts and the corrected probe against the existing `/Users/denisrazuvaev/sp.multikey.core`. The terminal sequence reached the report extraction under `set -euo pipefail`, so compilation and execution completed successfully.
- The complete terminal transcript supplied in the repository was moved byte-for-byte into `archive/reports/probes/SilverPalace_GUObjectArray_Discovery_Probe_Corrected_Run_Terminal_20261220.txt`. Readback matched the uploaded content exactly: 46,018 bytes/chars, Git blob SHA `6157b04f900811d9c5bda15268de5acf1f339e5e`. It includes the shell invocation, complete probe output and final filtered summary. The temporary root-level upload is to be removed after archival.
- Probe counters: 1,951 reads requested, 1,951 successful, zero failures, 22,240 bytes returned. Core access was read-only; `CoreModified=NO`, `NewCoreCapture=NO`, `ProcessAttached=NO`, `LiveMemoryRead=NO`, `GameMemoryWritten=NO`, `IDAChanged=NO`.

### Correct UObject control records

The corrected reader now uses the CP1-confirmed header offsets:

- VTable +0x00 (qword)
- ObjectFlags +0x08 (uint32)
- InternalIndex +0x0C (int32)
- ClassPrivate +0x10 (qword)
- FName raw words +0x18
- Outer +0x20 (qword)

All four control objects were readable and matched their expected InternalIndex values (4/4):

| Control | UObject VA | InternalIndex |
|---|---:|---:|
| MapType1 | `0x7849BA590` | 372937 |
| MapType2 | `0x786B23850` | 290643 |
| MapType3 | `0x7692CD190` | 291017 |
| UnconfiguredMapType0 | `0x788B10B50` | 45911 |

Each record also reported the expected common VTable `0x10C977FE8`, ClassPrivate `0x78B5A6C10`, and file-backed ClassPrivate/Outer targets. The two raw FName words remain as reported; the second word is still uninterpreted.

### Validated chunk-table and item-layout candidate

- The embedded main image was uniquely found at file offset `0x114000`; runtime header `0x1004D0000`; preferred `__TEXT` `0x100000000`; computed slide `0x4D0000`.
- The computed runtime candidate is `0x10DA05EB8`, exactly matching `0x10D535EB8 + 0x4D0000`.
- At runtime candidate +0x00, the qword points to `0x78B3777B0`. That address behaves as the chunk-pointer table for the tested objects: its first six qwords are distinct, nonzero, FILE_BACKED chunk pointers; later slots in the 12-qword sample are NULL.
- The tested layout that resolves all four control objects is: 65,536 UObject items per chunk, 0x18-byte item stride, UObject pointer at item offset +0x00.
- Exact item-field matches:
  - MapType1: chunk 5, field VA `0x7C97252F8`, observed pointer `0x7849BA590`.
  - MapType2: chunk 4, field VA `0x7AEE4EFE8`, observed pointer `0x786B23850`.
  - MapType3: chunk 4, field VA `0x7AEE512F8`, observed pointer `0x7692CD190`.
  - UnconfiguredMapType0: chunk 0, field VA `0x79050D048`, observed pointer `0x788B10B50`.
- Best candidate is exactly 4/4 matches across all four controls. The tested 8-byte stride candidate produced 0/4. The 131,072 chunk-size candidates produced at most 2/4; no alternate tested candidate matches all four.
- This is strong snapshot-specific confirmation of the chain from the runtime structure candidate to the chunk-pointer table, then through 0x18-byte items to four independently known UObject addresses. It also strongly supports the first qword of each tested item being its UObject pointer.

### What remains unresolved

- Probe status: `GUOBJECTARRAY_STATUS=FULL_CONTROL_POINTER_CHAIN_CANDIDATE`.
- `HistoricalObjectCountValidation=NOT_ESTABLISHED`; the raw count-like value 379,591 has not yet been validated through a complete or independently bounded count/extent check.
- `FUObjectArrayFieldOffsets=NOT_ESTABLISHED`; this probe does not establish the enclosing FUObjectArray field offsets or the global `GUObjectArray` symbol/slot.
- Do not collapse the runtime structure candidate, chunk-pointer table, FUObjectArray, global GUObjectArray, FUObjectItem and UObject into one label. The evidence supports the pointer chain and the tested item layout only.
- `FNameEntryIdCrossCheck=NOT_PERFORMED`. No bulk registry walk, reflection export, IDA rename/comment, or write was performed.

### Next concrete step

- Keep the work bounded and read-only. Validate the 0x18-byte item record with additional independently known UObjects, preferably across distinct chunks/classes, while preserving all raw fields beyond +0x00 as uninterpreted until evidence establishes their meanings.
- Separately validate the count-like 379,591 field and determine the enclosing FUObjectArray/global reference. Do not start a full registry enumeration until chunk-table coverage, count semantics and file-backed extents are independently checked.
- Then use additional known UObject FName words as controlled cross-checks of the already supported FNameEntryId mapping. Keep the second FName word raw.
- No IDA changes until separately approved and evidence-backed.


## CP3 — bounded item-record and count-candidate validation probe prepared (2026-12-20)

### Source

- Added `archive/source/tools/core_sdk_explorer/guobjectarray_item_and_count_validation_probe.py`.
- Current source blob SHA: `ec009dd124632ba8cf49c5420b96fe15f1d40502`; 24,404 bytes.
- Source commit: `a68ec81dd00d8fcafa6f3647053fb73f15b50778`.
- The probe imports the already validated `core_address_space_probe.py` and `guobjectarray_discovery_probe.py` from the same directory. It recomputes the embedded image slide and refuses to continue if the runtime candidate differs from the previously validated `0x10DA05EB8`.
- Source preparation was syntax-checked with `python3 -m py_compile` on the authoring copy. The committed file has been read back from GitHub and inspected; it has **not** yet been run against the user's core. Do not describe it as executed or user-validated.

### Scope and bounded method

- Opens only the existing `~/sp.multikey.core` through the CP1 reader's read-only mmap path. No new capture, process attach, live-memory access, game write, or IDA change.
- Reads the 0x20-byte runtime structure candidate as raw `QQIIII` fields and prints the pointer/count/capacity candidates without declaring their semantics from names alone.
- Reads 16 pointer-table slots (0..15), not just the previously sampled first 12.
- Tests the currently supported snapshot candidate only: 65,536 items per chunk, 0x18-byte item stride, UObject pointer at item +0x00.
- Reads the full 0x18-byte records for the four established controls and prints the six raw uint32 words / exact bytes. Fields at +0x08, +0x0C, +0x10 and +0x14 remain uninterpreted.
- Samples no more than 256 object indices: fixed positions distributed across each candidate active chunk, ±8 neighbors around each known control index, and the final 32 indices below the raw NumElements candidate. For each non-null file-backed object pointer, it reads a 0x28-byte UObject header and tests the reciprocal invariant `UObject.InternalIndex == sampled item index`; it additionally requires file-backed VTable and ClassPrivate targets for a sample to count as reciprocal-valid.
- Reports per-chunk counters, up to four reciprocal examples per chunk, and raw value distributions for the four item dwords beyond the object pointer. These distributions are evidence only, not field-name assignments.
- Performs a small count-boundary check at `NumElements-1`, `NumElements`, and `NumElements+1`. It reads the 0x18-byte item at/after the count boundary but deliberately does **not** dereference any object pointer outside the raw count candidate.
- Checks whether the candidate raw fields are arithmetically consistent with the previously supported chunk-size hypothesis: `MaxElements == MaxChunks * 65536`, `NumChunks == ceil(NumElements / 65536)`, active chunk slots file-backed and unique, and `NumElements <= MaxElements`. Even a passing result remains a structural consistency check, not by itself proof of the C++ field names.
- Reads only a 0x40-byte window immediately preceding the runtime candidate to preserve adjacent raw context relevant to locating an enclosing object; does not assign that preceding memory to FUObjectArray fields.
- Output: `/tmp/SilverPalace_GUObjectArray_Item_And_Count_Validation_Probe.txt`.

### Exact next run

Download all three scripts from the immutable source commit, compile, and run against the existing core:

```bash
set -euo pipefail

BASE="https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/a68ec81dd00d8fcafa6f3647053fb73f15b50778/archive/source/tools/core_sdk_explorer"

curl -fL "$BASE/core_address_space_probe.py" -o /tmp/core_address_space_probe.py
curl -fL "$BASE/guobjectarray_discovery_probe.py" -o /tmp/guobjectarray_discovery_probe.py
curl -fL "$BASE/guobjectarray_item_and_count_validation_probe.py" -o /tmp/guobjectarray_item_and_count_validation_probe.py

test -s /tmp/core_address_space_probe.py
test -s /tmp/guobjectarray_discovery_probe.py
test -s /tmp/guobjectarray_item_and_count_validation_probe.py

python3 -m py_compile /tmp/core_address_space_probe.py /tmp/guobjectarray_discovery_probe.py /tmp/guobjectarray_item_and_count_validation_probe.py
python3 /tmp/guobjectarray_item_and_count_validation_probe.py

REPORT="/tmp/SilverPalace_GUObjectArray_Item_And_Count_Validation_Probe.txt"
test -s "$REPORT"
grep -E '^(ComputedSlide=|ComputedRuntimeArrayAddressCandidate=|HistoricalRuntimeCandidateMatchesComputed=|ObjectsPointerCandidate=|MaxElementsCandidateRaw=|NumElementsCandidateRaw=|MaxChunksCandidateRaw=|NumChunksCandidateRaw=|ARRAY_SHAPE_CHECK|ArrayShapeArithmeticCandidate=|CONTROL_OBJECT|ControlObjectsValidated=|CONTROL_ITEM|  label=|ControlItemPointerMatches=|SampleIndexCount=|CHUNK_SAMPLE_SUMMARY|RECIPROCAL_SAMPLE|ITEM_RAW_FIELD|COUNT_BOUNDARY|LastAllocatedIndexInternalIndexMatch=|COUNT_CANDIDATE_STATUS=|ReciprocalObjectSamplesTotal=|ChunksWithReciprocalSamples=|ReadRequests=|ReadSuccesses=|ReadFailures=|BytesReturned=|CoreModified=|GUOBJECTARRAY_ITEM_VALIDATION_STATUS=)' "$REPORT" || true
```

### Interpretation guardrails and acceptance criteria

- A reciprocal item-to-UObject match at additional indices, especially across more chunks, strengthens the tested stride/pointer-offset mapping; it still does not identify the semantics of the other item dwords.
- A passing arithmetic relation plus a reciprocal object at `NumElements-1` supports the count-field hypothesis but is not a full registry count audit. A null/unreadable last item is inconclusive, not automatic refutation.
- A mapped pointer or nonzero raw value at/after `NumElements` is reported without dereferencing and must not be used to expand the candidate count.
- This probe does not establish the enclosing `FUObjectArray` base, global `GUObjectArray` symbol/slot, or any C++ field offsets outside the 0x20-byte candidate.
- Current execution status: **PREPARED / NOT RUN BY USER**. Await the user-supplied terminal output; preserve that complete output verbatim under `archive/reports/probes/` before further analysis.


## CP3 — reciprocal multi-chunk item validation and count boundary confirmed (2026-12-20)

### User report preserved

- The user supplied the full output of `Silver Palace GUObjectArray Item And Count Validation Probe` in chat.
- It is archived at `archive/reports/probes/SilverPalace_GUObjectArray_Item_And_Count_Validation_Probe_20261220.txt`, current blob SHA `76f19869bcc9e057f549e774a80bcdc23dc7843f`, 14,717 characters. The report was transcribed from the chat output, read back and corrected for several transcription mistakes; do not describe the chat-paste archive as a byte-for-byte upload of a separate local file.
- The report identifies the same 11,733,532,672-byte existing core and re-derives slide `0x4D0000`; runtime candidate remains `0x10DA05EB8`.

### Raw array header and chunk table

- The 0x20-byte header at `0x10DA05EB8`, decoded as raw `QQIIII`, is:
  - Objects pointer candidate: `0x78B3777B0`, FILE_BACKED.
  - PreAllocatedObjects raw pointer: NULL.
  - MaxElements raw: 1,048,576 (`0x100000`).
  - NumElements raw: 379,591 (`0x5CAC7`).
  - MaxChunks raw: 16.
  - NumChunks raw: 6.
- Chunk table slots 0..5 are six distinct, nonzero, FILE_BACKED pointers; slots 6..15 are NULL.
- Every arithmetic/shape test passed:
  - `MaxElements == MaxChunks * 65536` (1,048,576).
  - `NumChunks == ceil(NumElements / 65536)` (6).
  - `NumElements <= MaxElements`.
  - All six active chunk pointers are file-backed and unique.
- This is now strong structural confirmation of an `FChunkedFixedUObjectArray`-shaped structure, not merely a table candidate. Epic's UE 5.8 API documents these six members (`Objects`, `PreAllocatedObjects`, `MaxElements`, `NumElements`, `MaxChunks`, `NumChunks`) and describes Objects as the primary table to chunks of pointers: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/FChunkedFixedUObjectArray . The exact version/layout match for this game's binary remains inferred from the dump evidence, not assumed from the current API page.

### Item records and reciprocal validation

- All four known controls again matched their expected UObject `InternalIndex` and their item pointer exactly.
- The probe inspected 200 selected indices. It reported 199 reciprocal-valid objects across all six active chunks; there were zero InternalIndex mismatches, zero unreadable item records, zero unreadable UObject headers and zero unmapped object pointers. One selected slot (chunk 2, local index 3) had a NULL Object pointer.
- For every reciprocal-valid sample, the qword at item +0x00 pointed to a file-backed UObject whose header had `InternalIndex == item index`; VTable and ClassPrivate targets were also file-backed.
- Full 0x18-byte item raw values across 199 validated objects:
  - +0x08: 4 distinct values; most common `0x00000001` (166), then `0x40000000` (20), `0x42000000` (12), and `0x00200001` (1).
  - +0x0C: zero in all 199 samples.
  - +0x10: 96 distinct values, range 0..310,984; 104 samples zero.
  - +0x14: zero in all 199 samples.
- These raw patterns strongly support the historical, unpacked `FUObjectItem` layout hypothesis:
  - +0x00: `Object` pointer (now directly verified).
  - +0x08: candidate `Flags` (raw 32-bit values vary as above).
  - +0x0C: candidate `ClusterRootIndex` (observed zero in this bounded selection only).
  - +0x10: candidate `SerialNumber` (varied values, most often zero).
  - +0x14: possible trailing alignment/padding (zero in this bounded selection).
- Epic's UE 5.3 API lists `Object` (UObjectBase pointer), `Flags` (internal flags), `ClusterRootIndex`, and `SerialNumber` as FUObjectItem fields: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UObject/FUObjectItem?application_version=5.3 . The exact member offsets above are hypotheses from our bytes and a common historical declaration, not proven by that API page. UE 5.8 documents a newer union/packed representation with `FlagsAndRefCount`; do not assume the game's precise engine minor version or modern packed layout: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/FUObjectItem?application_version=5.8 .
- Do not give +0x08/+0x0C/+0x10/+0x14 final semantic names in an exported SDK yet. In particular, zero ClusterRootIndex / padding observations are bounded to 199 selected records.

### Count/extent candidate

- The final active candidate index, `379590`, has Object pointer `0x7DE780010`; the target UObject header reports `InternalIndex=379590` exactly.
- Indices `379591` and `379592` have NULL Object pointers. The probe did not dereference them.
- Combined with the exact capacity/chunk arithmetic, this gives strong confirmation that raw `379591` is the current array NumElements/upper-exclusive allocated-index boundary in this snapshot. This is still a bounded structural/count validation, not a byte-for-byte audit of all 379,591 slots.
- Probe counters: 414/414 reads successful, zero failures, 13,352 bytes returned. Read-only; no new capture, attach, live read, game write or IDA change.
- Status: `GUOBJECTARRAY_ITEM_VALIDATION_STATUS=RECIPROCAL_MULTI_CHUNK_VALIDATION`; count status `STRUCTURAL_ARITHMETIC_PLUS_LAST_INDEX_MATCH`.

### FUObjectArray/global-owner question

- Epic's UE 5.8 API describes `FUObjectArray::ObjObjects` as the `TUObjectArray` and explicitly says it is placed first so hot fields such as Objects and NumElements are at offset 0: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/FUObjectArray?application_version=5.8 .
- This makes it plausible that the object beginning at static/preferred-image address `0x10D535EB8` (runtime/core VA `0x10DA05EB8`) is also the start of the enclosing `FUObjectArray` / its `ObjObjects` first member. This is a hypothesis, not a confirmed global symbol. The preceding 0x40 bytes alone do not prove an enclosing object or its base.
- The next step is a read-only IDA xref/name probe at preferred EA `0x10D535EB8` and the candidate's interior fields. The user's IDA image base is historically `0x100000000`; the probe must verify this at runtime and make no names/comments/patches. It must report any direct xrefs, ADRP-page xrefs, names already present, and nearby disassembly, leaving the IDB unchanged.
- Do not rename `GUObjectArray` or `FUObjectArray`, and do not claim the global symbol resolved, until reference/use evidence identifies the storage object and its ownership.


## CP3 — read-only IDA global-reference probe prepared (2026-12-20)

### Source

- Added `archive/source/tools/core_sdk_explorer/guobjectarray_global_reference_ida_probe.py`.
- Current source blob SHA: `3809036382319a62f2e24747fa41e4d20ae4afc3`, 7,853 bytes / 256 lines.
- Immutable source commit for the user run: `77e63fb08c22999bb97d3c01c5214e568c900717`.
- The source was fetched back from GitHub, recreated in the local analysis container, and passed `python3 -m py_compile`. Local Git blob hash exactly matched the GitHub blob SHA above.
- User has not run this script in IDA yet.

### Read-only behavior

- Requires IDA image base exactly `0x100000000`; otherwise it stops before address queries.
- Queries exact xrefs to preferred EA `0x10D535EB8` and the six structure field addresses at offsets 0x00, 0x08, 0x10, 0x14, 0x18 and 0x1C.
- Separately queries xrefs to the 4-KiB page base `0x10D535000` to catch possible ARM64 ADRP references; reports surrounding disassembly and existing function names.
- Reports target segment, bytes, existing name, and IDB names matching GUObjectArray/FUObjectArray/FChunkedFixedUObjectArray/ObjObjects/GObjects and related member names.
- Does not create/modify names, comments, types, bytes, instructions, structures or IDB metadata; no process attach and no live-memory reads.
- Writes `/tmp/SilverPalace_GUObjectArray_Global_Reference_IDA_Probe.txt` and copies report text to clipboard.
- This probe is intended to identify code references and existing symbols around the static/preferred candidate, not to prove a global's semantic identity from xref absence alone.

### Exact user run

Download the immutable script and run it inside the already open SilverPalace IDA database:

```bash
set -euo pipefail

URL="https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/77e63fb08c22999bb97d3c01c5214e568c900717/archive/source/tools/core_sdk_explorer/guobjectarray_global_reference_ida_probe.py"
SCRIPT="/tmp/guobjectarray_global_reference_ida_probe.py"

curl -fL "$URL" -o "$SCRIPT"
test -s "$SCRIPT"
shasum -a 1 "$SCRIPT"
```

Then in IDA use **File → Script file…** and select exactly:

`/tmp/guobjectarray_global_reference_ida_probe.py`

After it runs, provide the full report from `/tmp/SilverPalace_GUObjectArray_Global_Reference_IDA_Probe.txt` (or its clipboard content). Do not rename or comment any function/data item based on this probe alone.

### Acceptance / interpretation

- A code xref to the exact data EA, combined with instructions showing address materialization/use, can identify direct accessors or owner references.
- An ADRP page xref alone is only a candidate; inspect following ADD/LDR instructions to establish the low-page address and field offset.
- Existing names such as `GUObjectArray` or `ObjObjects` are useful corroboration but must be checked against actual address and data.
- No xref result does not prove there is no reference: IDA may not have recognized a split ARM64 address calculation, pointer indirection, or a reference through another alias.
- The script does not identify an enclosing `FUObjectArray` by scanning adjacent bytes and does not apply any names. Keep the global symbol/owner unresolved until the references and layout agree.
- Current execution status: **PREPARED / SYNTAX-CHECKED / NOT RUN IN IDA**.


## CP3 — IDA xref report ties the static array candidate to UE-style index/chunk/item code (2026-12-20)

### User report preserved and IDB state

- User uploaded `SilverPalace_GUObjectArray_Global_Reference_IDA_Probe.txt` at repository root. It was moved unchanged to `archive/reports/probes/SilverPalace_GUObjectArray_Global_Reference_IDA_Probe_20261220.txt`.
- Archived report SHA: `8b0c1263eae38636f5cf30b94311ab5c490c7e79`; 446,470 bytes. Readback was byte-identical to the root upload before the temporary root copy was removed.
- Probe confirms actual IDA image base `0x100000000`, matching the expected preferred base.
- Candidate EA `0x10D535EB8` is in IDA segment `__common` [segment `0x10D4B5A00..0x10D5DEC88`], named generically `qword_10D535EB8`. `ida_bytes.is_loaded` was false at the candidate and the displayed bytes were `FF` placeholders. This is not a contradictory data read: the core snapshot carries the runtime bytes, whereas IDA's static `__common` storage has no initialized bytes in the file.
- No UE-specific symbol (`GUObjectArray`, `FUObjectArray`, `FChunkedFixedUObjectArray`, `ObjObjects`) was found in the report's name scan. The 20 substring matches are unrelated Objective-C selectors/strings and generic labels.
- IDB remained unchanged: `IDB_MODIFIED=NO`, no renames/comments/patches/type changes, no process attach/live reads.

### Exact xref counts

The probe reports exact IDA xref counts, but prints at most 256 detailed xref contexts per queried address:

| Preferred EA | Candidate field | Xrefs reported | Detailed contexts printed |
|---|---|---:|---:|
| `0x10D535EB8` | +0x00 Objects pointer | 1,151 | 256 |
| `0x10D535EC0` | +0x08 PreAllocatedObjects | 0 | 0 |
| `0x10D535EC8` | +0x10 MaxElements | 3 | 3 |
| `0x10D535ECC` | +0x14 NumElements | 1,014 | 256 |
| `0x10D535ED0` | +0x18 MaxChunks | 0 | 0 |
| `0x10D535ED4` | +0x1C NumChunks | 0 | 0 |

- Total exact xrefs reported across these fields: 2,168.
- Page-base query at `0x10D535000` returned zero. This does not cancel the exact field references: the disassembly explicitly shows IDA-resolved `ADRL` address materialization to the data anchor and direct references to the individual fields.
- Absence of xrefs to PreAllocatedObjects / MaxChunks / NumChunks only describes this static xref query and must not be interpreted as fields unused everywhere or as proof against the in-memory structure.

### Direct code corroboration of layout

Several sampled references to `qword_10D535EB8` show the same arithmetic as the read-only core probes:

- Load an object index into a register.
- Compare it against `dword_10D535ECC` (the runtime-confirmed 379,591 count).
- `LSR Xn, Windex, #0x10` selects the upper-16-bit chunk index.
- `AND Windex, Windex, #0xFFFF` selects the lower-16-bit item index.
- Load a qword from the Objects pointer table using `chunkIndex * 8`.
- `UMADDL` multiplies the local item index by immediate `0x18` and adds the selected chunk base.
- Then load a 32-bit word at item offset +0x08 and branch/test bit 21; some paths OR bit `0x200000` and use acquire/release atomic instructions (`LDAXR` / `STLXR`).

One representative sequence is at `0x1011F8E38..0x1011F8E68` in function `sub_1011F8D50`; equivalent patterns appear at `0x1011F9100..0x1011F9124`, `0x1011F9360..0x1011F9384`, and many further references. This is strong independent binary-level confirmation of chunk index split, 8-byte table entries, 0x18-byte item stride, and a 32-bit item field at +0x08. It does not yet establish the exact semantic name of that flags word or the precise role of the function.
- The 1,014 xrefs to `+0x14` corroborate widespread count/range checks against the same global array.
- The three xrefs to `+0x10` occur in `sub_10132D628` and `sub_10132D704`. A pair-load reads MaxElements and NumElements together, then code reads another global word at `0x10D535F20` (offset +0x68 from the array candidate), computes `MaxElements - NumElements + otherWord`, and compares the result to `0x10000` before calling allocation/maintenance routines. The role of `0x10D535F20` is not established yet; it may be an enclosing-object field or related global state and deserves a focused xref/code trace.

### Current interpretation

- High confidence: `0x10D535EB8` is a heavily referenced global/static Objects-pointer field used by code implementing the same chunk/index/item arithmetic validated against the core dump. It is not merely an isolated address candidate.
- High confidence: adjacent `+0x14` is the current NumElements/count field, due the runtime value 379,591 and the many explicit compare/range-check references.
- High confidence: the code uses 0x18-byte entries and a 16-bit chunk/local-index split.
- Still unconfirmed: whether the storage object's full C++ type is `FUObjectArray`, whether this is formally the global symbol `GUObjectArray`, and whether `ObjObjects` is its first member. The member-first layout hypothesis is plausible but must be checked against the enclosing storage references and the adjacent `+0x68` field.
- Do not rename `qword_10D535EB8` or any accessor yet. The initial report intentionally ran read-only; purpose of the selected lookup/flag helper functions and the +0x68 word must be resolved first.

### Next concrete step

- Prepare a focused read-only IDA probe for exact xrefs to `0x10D535EA8` (the address anchor used by ADRL) and `0x10D535F20` (+0x68 from the array), plus full disassembly of:
  - `sub_1011F8D50`
  - `sub_1011F9458`
  - `sub_1011F9664`
  - `sub_1011FB25C`
  - `sub_10132D628`
  - `sub_10132D704`
- Use the persistent IDB, report existing names/comments and code around references, and make no database changes in this information-gathering pass.


## CP3 — focused owner/accessor IDA follow-up probe prepared (2026-12-20)

### Source and execution status

- Added `archive/source/tools/core_sdk_explorer/guobjectarray_owner_and_accessor_followup_ida_probe.py`.
- Immutable source commit: `03692ef6dd15aa040e1bd9d5ecfb653e95e5e702`.
- Current source blob read back from `main`: `2263ba9e36aa541cef478ea7b69d8ad27947ec3a`; 6,899 bytes / 227 lines.
- The script was read back in full and inspected. An assistant-container attempt to download the immutable raw file failed before transfer because `raw.githubusercontent.com` DNS resolution failed; therefore no assistant-side `py_compile` result is claimed. User has not run it in IDA yet.
- Script checks image base `0x100000000`, reports existing data names/segment/loaded state/bytes, and gathers exact xrefs to the ADRL anchor `0x10D535EA8`, array fields and `0x10D535F20` (+0x68 from the array candidate).
- It emits complete disassembly and existing function comments for six selected functions: `sub_1011F8D50`, `sub_1011F9458`, `sub_1011F9664`, `sub_1011FB25C`, `sub_10132D628`, `sub_10132D704`.
- It is read-only: no IDB names/comments/types/bytes/instructions/structures/metadata are changed; no process attach or live-memory reads.
- Output path: `/tmp/SilverPalace_GUObjectArray_Owner_And_Accessor_Followup_IDA_Probe.txt`.

### Exact next run

```bash
set -euo pipefail

URL="https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/03692ef6dd15aa040e1bd9d5ecfb653e95e5e702/archive/source/tools/core_sdk_explorer/guobjectarray_owner_and_accessor_followup_ida_probe.py"
SCRIPT="/tmp/guobjectarray_owner_and_accessor_followup_ida_probe.py"

curl -fL "$URL" -o "$SCRIPT"
test -s "$SCRIPT"
python3 -m py_compile "$SCRIPT"
```

Then in the already-open SilverPalace IDA database, use **File → Script file…** and select exactly:

`/tmp/guobjectarray_owner_and_accessor_followup_ida_probe.py`

Provide the full report from:

`/tmp/SilverPalace_GUObjectArray_Owner_And_Accessor_Followup_IDA_Probe.txt`

Do not rename the candidate data item or any of the six functions until their full bodies and xref role are established.

### Interpretation boundaries

- The previous report's 1,151 Objects-pointer xrefs and 1,014 NumElements xrefs are exact IDA counts, but detailed instruction contexts were capped at 256 for each address.
- The new probe focuses on the address anchor and the +0x68 word to determine whether the candidate is embedded in a larger owner object and what the extension/capacity code does.
- Even if `0x10D535EB8` is confirmed as the first member of an `FUObjectArray`-shaped object, do not claim the global C++ symbol name `GUObjectArray` until the storage/reference context proves it.
- Current status: **PREPARED / READBACK COMPLETE / NOT SYNTAX-CHECKED IN THIS ENVIRONMENT / NOT RUN IN IDA**.


## CP3 — owner/accessor follow-up IDA report: anchor and +0x68 field traced (2026-12-20)

### User report preserved and IDB state

- User uploaded `SilverPalace_GUObjectArray_Owner_And_Accessor_Followup_IDA_Probe.txt` at repository root. The full 188,310-byte report was moved unchanged to `archive/reports/probes/SilverPalace_GUObjectArray_Owner_And_Accessor_Followup_IDA_Probe_20261220.txt`; readback matched the uploaded content exactly. Git blob SHA: `6d5ac44882429d4de5146aab25bfecffdc775014`.
- The temporary root upload was removed after the exact comparison. IDA confirmed image base `0x100000000`.
- Data candidates are all in `__common` [`0x10D4B5A00..0x10D5DEC88`] and unloaded in the static database (displayed bytes are FF). This is an IDB storage/loading property, not contradictory runtime core data.
- The report confirms no database modifications: `IDB_MODIFIED=NO`, no renames/comments/patches/type changes, no process attach/live-memory read.

### Address anchor versus data object — important distinction

- `0x10D535EA8` is used by ARM64 `ADRL` instructions as an address anchor. It is IDA's generic data label `dword_10D535EA8`; it should not be automatically treated as the beginning of the chunked array or the enclosing C++ object.
- The actual runtime-backed Objects pointer field already validated against the core is at `0x10D535EB8` (anchor +0x10), generic IDA name `qword_10D535EB8`.
- Other fields in the chunk-array candidate remain at:
  - Objects pointer +0x00 relative to `0x10D535EB8` = `0x10D535EB8`.
  - PreAllocatedObjects +0x08 = `0x10D535EC0`.
  - MaxElements +0x10 = `0x10D535EC8`.
  - NumElements +0x14 = `0x10D535ECC`.
  - MaxChunks +0x18 = `0x10D535ED0`.
  - NumChunks +0x1C = `0x10D535ED4`.
- The `+0x68` word under investigation is at `0x10D535F20`, measured relative to the Objects/chunk-array field address `0x10D535EB8`. Its semantic membership in an enclosing `FUObjectArray` remains unconfirmed.

### Exact xref counts

The follow-up report's complete xref counts:

| Address | Role under investigation | Xrefs |
|---|---|---:|
| `0x10D535EA8` | ADRL anchor | 1,119 |
| `0x10D535EB8` | Objects pointer | 1,151 |
| `0x10D535EC0` | PreAllocatedObjects | 0 |
| `0x10D535EC8` | MaxElements | 3 |
| `0x10D535ECC` | NumElements | 1,014 |
| `0x10D535ED0` | MaxChunks | 0 |
| `0x10D535ED4` | NumChunks | 0 |
| `0x10D535F20` | adjacent +0x68 word | 6 |
| `0x10D535F24` | following word | 0 |

- The ADRL anchor xref listing printed 256 detailed entries; the reported count was 1,119.
- The six +0x68 reads originate from five functions:
  - `sub_1012E07AC` at `0x1012E086C`
  - `sub_10131D5D8` at `0x10131D634`
  - `sub_10132D628` at `0x10132D688`
  - `sub_10132D704` at `0x10132D728` and `0x10132D794`
  - `sub_106C6D50C` at `0x106C6D544`
- The queried +0x68 address is read by all six reported references; no store was shown by this xref query. This does not prove that no writes exist through aliases or other instructions.

### What the selected function bodies actually show

- `sub_1011F8D50`, `sub_1011F9458`, and `sub_1011F9664` repeatedly obtain an object index from an object at +0x0C, split high/low 16 bits, load the chunk pointer, multiply the local index by 0x18, and access the 32-bit item word at +0x08. Several paths test bit 21 and atomically OR `0x200000` with `LDAXR`/`STLXR`. This directly corroborates the 0x18-byte item and shows that +0x08 is an actively manipulated bitfield/flag-like word; its precise enum/member semantics remain unresolved.
- `sub_1011FB25C` also locates items through the same arithmetic and tests multiple bits in the word at item +0x08 (including bits 4, 18, 19, 20, 22 and 25 on different paths). This further supports a flag/bitfield interpretation of item +0x08.
- `sub_10132D628` and `sub_10132D704` read MaxElements and NumElements together, load `0x10D535F20`, calculate `MaxElements - NumElements + valueAtPlus68`, and compare the result against `0x10000`. The two routines then call helper functions, update a separate dynamic pointer list, and in the first function locate an object's item by InternalIndex before calling `sub_1012DD214` with `0x40000000`. The exact high-level purpose of these routines is not yet proven.
- The full function dumps show no existing IDA comments for the six selected routines.

### Direction check

- This result does **not** indicate a detour. The new IDA instructions independently reproduce the already core-validated chunk/index/stride formula, and the many exact xrefs show that this structure is central to object lookup/range handling in the binary.
- It is reasonable to continue the SDK Explorer workstream: the object registry layout is no longer a speculative candidate. The project is now progressing from validating object storage into identifying the enclosing owner and reflection metadata structures.
- Keep the object storage field at `0x10D535EB8` distinct from the ADRL address anchor at `0x10D535EA8`. Do not rename the anchor or the Objects pointer as `GUObjectArray` without identifying the actual owning/global symbol.
- The +0x68 word remains unresolved. It may be state associated with array capacity/extension, but no semantic label has been proved. Its other two reader functions (`sub_1012E07AC`, `sub_10131D5D8`) and `sub_106C6D50C` were not part of the six full function dumps.

### Next concrete step

- Do a focused read-only follow-up on `sub_1012E07AC`, `sub_10131D5D8`, and `sub_106C6D50C`, plus callers/callees of `sub_10132D628` and `sub_10132D704`, to establish the +0x68 word's purpose and whether it belongs to a containing object.
- Separately inspect the core's runtime bytes at `0x10DA05F20` (same runtime address as preferred `0x10D535F20` with slide `0x4D0000`) using the validated read-only CP1 reader, and compare the observed value with its use in the capacity arithmetic.
- Only after these checks decide whether the static storage is the entire `GUObjectArray`, an `FUObjectArray` member, or another global object containing the chunked array.
- No IDA renames/comments are applied yet.


## CP3 — remaining +0x68 readers and core snapshot probe prepared (2026-12-20)

### New read-only probe sources

Added both probes in commit `9b360d024ae82701c772b2a613d342c9bfb016a6`:

- `archive/source/tools/core_sdk_explorer/guobjectarray_plus68_core_field_probe.py`
  - Blob SHA: `4ff09eb815f65cda829535abd655ab3bfd131b6f`.
  - Imports the already validated `core_address_space_probe.py` from the same directory.
  - Opens only the existing `~/sp.multikey.core` with `mmap.ACCESS_READ`.
  - Requires the known file size of 11,733,532,672 bytes and rechecks the full `QQIIII` array header at runtime VA `0x10DA05EB8` against the previously validated values before interpreting anything at +0x68.
  - Reads bounded qword/dword neighborhoods around offsets +0x50..+0x88, including the 32-bit value at runtime VA `0x10DA05F20`. If the core or header does not match, it stops without trying another dump.
  - Output: `/tmp/SilverPalace_GUObjectArray_Plus68_Core_Field_Probe.txt`.

- `archive/source/tools/core_sdk_explorer/guobjectarray_plus68_accessor_ida_probe.py`
  - Blob SHA: `fc7ad3d73bd5023b12d75fea83484733fffd95ce`.
  - Requires IDA image base `0x100000000`.
  - Dumps the three remaining +0x68 readers `sub_1012E07AC`, `sub_10131D5D8`, `sub_106C6D50C`, plus `sub_10132D628` and `sub_10132D704`.
  - Attempts Hex-Rays pseudocode when available; the complete disassembly remains in the report regardless.
  - Enumerates direct callers and callees of the two capacity functions and their tail-branch targets, plus exact xrefs to the Objects-array field and +0x68 word.
  - Does not rename functions or data, add comments, change types, patch bytes, or modify IDB metadata. No rename delta is justified before this trace.
  - Output: `/tmp/SilverPalace_GUObjectArray_Plus68_Accessor_IDA_Probe.txt`.

### Exact user run

The scripts are pinned to immutable commit `9b360d024ae82701c772b2a613d342c9bfb016a6`. Download both probes and the existing CP1 reader into the same `/tmp` directory, compile them, and run the core-only probe:

```bash
set -euo pipefail

BASE="https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/9b360d024ae82701c772b2a613d342c9bfb016a6/archive/source/tools/core_sdk_explorer"

curl -fL "$BASE/core_address_space_probe.py" -o /tmp/core_address_space_probe.py
curl -fL "$BASE/guobjectarray_plus68_core_field_probe.py" -o /tmp/guobjectarray_plus68_core_field_probe.py
curl -fL "$BASE/guobjectarray_plus68_accessor_ida_probe.py" -o /tmp/guobjectarray_plus68_accessor_ida_probe.py

test -s /tmp/core_address_space_probe.py
test -s /tmp/guobjectarray_plus68_core_field_probe.py
test -s /tmp/guobjectarray_plus68_accessor_ida_probe.py

python3 -m py_compile /tmp/core_address_space_probe.py /tmp/guobjectarray_plus68_core_field_probe.py /tmp/guobjectarray_plus68_accessor_ida_probe.py
python3 /tmp/guobjectarray_plus68_core_field_probe.py
```

Then, in the existing SilverPalace IDA database, use **File → Script file…** and select exactly:

`/tmp/guobjectarray_plus68_accessor_ida_probe.py`

Provide the full reports from:

- `/tmp/SilverPalace_GUObjectArray_Plus68_Core_Field_Probe.txt`
- `/tmp/SilverPalace_GUObjectArray_Plus68_Accessor_IDA_Probe.txt`

### Interpretation limits and execution status

- The core probe only reads the existing 11.7-GB file; it never creates or captures a replacement. It refuses to interpret +0x68 if the historic array header no longer matches.
- The IDA probe is a static database query only. Hex-Rays absence/failure is reported separately and does not invalidate the disassembly/xref portion.
- Current status: **PREPARED / COMMITTED / NOT YET RUN BY USER**. No new core report has been produced, and no IDA changes have been made.
- Next step after the user supplies both outputs: correlate the +0x68 snapshot value with the capacity arithmetic and trace the accessor/caller/callee behavior. Only then decide whether a function has earned a semantic name or a supported `HYP_` name.


## CP3 — +0x68 field identified by capacity/GC arithmetic (2026-12-20)

### User-run core report preserved

- The terminal output from the user's successful guobjectarray_plus68_core_field_probe.py run is preserved at archive/reports/probes/SilverPalace_GUObjectArray_Plus68_Core_Field_Probe_20261220.txt.
- The existing core remained exactly 11,733,532,672 bytes. The previously validated header at runtime VA 0x10DA05EB8 matched exactly:
  - Objects pointer 0x78B3777B0
  - PreAllocatedObjects 0
  - MaxElements 1,048,576
  - NumElements 379,591
  - MaxChunks 16
  - NumChunks 6
- The bounded read completed with 11/11 reads successful, zero failures, and 108 bytes returned. Core was not modified; no new capture, process attach, live memory read, game write, or IDA operation occurred.
- At runtime VA 0x10DA05F20 (array candidate +0x68), the raw dword is 0x00000FBE = 4,030. The next dword at +0x6C is 0x00001657 = 5,719. Neighboring qwords/dwords are recorded verbatim in the report.

### User-uploaded IDA report preserved and root upload moved

- The complete 76,068-byte SilverPalace_GUObjectArray_Plus68_Accessor_IDA_Probe.txt was uploaded at repository root. Its original Git blob SHA was eaa4f8309bf70994855e9d50791093a5fefed89e.
- The fetched content was recreated as a Git blob and its SHA matched the original exactly. It is now archived at archive/reports/probes/SilverPalace_GUObjectArray_Plus68_Accessor_IDA_Probe_20261220.txt; the temporary root copy was removed.
- Probe ran in IDA with image base 0x100000000. The IDB remained unchanged. The two data fields remain in unloaded __common storage in the static database; runtime values come from the core.

### Direct binary evidence for the +0x68 value

IDA reported exactly six read xrefs to 0x10D535F20, all from the five already selected functions. There are no stores in this exact-xref result; do not treat that as proof that no writes occur through aliases or other paths.

1. sub_10132D628 and sub_10132D704 both evaluate:
   MaxElements - NumElements + dword_10D535F20
   and compare the result against 0x10000. The former loops up to 50 times; the latter recursively fills a separate dynamic pointer list. The code creates/obtains objects through sub_101356400 and sub_101341448, resolves their InternalIndex into the chunk array, and calls sub_1012DD214(item, 0x40000000).
2. sub_106C6D50C computes NumElements - dword_10D535F20, compares it with two caller-provided thresholds, and contains explicit log text for CheckGarbageCollection UObject capacity.
3. sub_1012E07AC stores NumElements - (dword_10D535F20 + dword_10D535EA8) into a GC/reachability statistics structure.
4. sub_10131D5D8 computes the same NumElements - (dword_10D535F20 + dword_10D535EA8) expression and atomically stores it to dword_10D5244A4, then updates further GC-related state.

The official Unreal Engine 5.8 FUObjectArray API documents:
- ObjAvailableListEstimateCount: an estimate of the number of available indices, maintained so it can be read without locking ObjAvailableList.
- GetObjectArrayCapacity(): estimated number of object indices available for allocation.
- GetObjectArrayNumMinusAvailable(): number of claimed indices, i.e. global array size minus available indices.
- ObjFirstGCIndex: first index taken into account for GC.

Official reference: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/FUObjectArray?application_version=5.8

### Interpretation and confidence

- High-confidence hypothesis: dword_10D535F20 is the equivalent of FUObjectArray::ObjAvailableListEstimateCount. The observed value is 4,030, and the code uses it in exactly the two documented arithmetic roles:
  - MaxElements - NumElements + availableEstimate for estimated allocation capacity.
  - NumElements - availableEstimate for claimed object indices / GC capacity checks.
- Supported owner-layout hypothesis: 0x10D535EA8 is the beginning of a larger FUObjectArray-like owner. The chunked ObjObjects block begins at +0x10 (0x10D535EB8); the pthread mutex is addressed at +0x30 (stru_10D535ED8), consistent with the owner containing the object-array lock after the array header.
- Supported field hypothesis: the first dword at owner offset +0x00 (dword_10D535EA8) is consistent with ObjFirstGCIndex, because GC statistics subtract it from the count after available indices have been removed. Its snapshot value was not read by this probe and must be checked before promotion.
- The runtime value at +0x68 is not a pointer; it is a scalar dword. The following dword (+0x6C) is a distinct value and must not be merged into the same field.
- The report does not prove exact C++ names, member type declarations, or all version-specific offsets. Keep these as HYP_ candidates until the owner prefix/field reads and mutation/accessor paths are verified.
- Function names remain unchanged. In particular, do not rename the five functions based solely on this one report; the IDA probe was read-only and did not apply any naming delta.

### Call graph findings

- sub_10132D628 has zero direct code callers in the current IDA xref graph; it calls sub_1012DD214, sub_10132D704, sub_101356400, sub_101341448, and sub_1013462FC.
- sub_10132D704 has three direct call sites: one from sub_10132D628 and two recursive calls from itself. It calls sub_101356400, sub_101341448, and sub_1013462FC.
- The zero direct caller result for sub_10132D628 does not exclude indirect invocation or function-pointer registration.

### Next concrete step

- Extend the core-only read to the owner prefix at runtime 0x10DA05EA8: capture the first four dwords and nearby bytes through the beginning of ObjObjects, recheck the known array header, and correlate the first dword with ObjFirstGCIndex.
- Inspect all direct/aliased references to the candidate available-list estimate and its surrounding object, including potential writes; determine the adjacent +0x6C field and the dynamic list structure without assuming its version-specific layout.
- Once the two field hypotheses are sufficiently supported, apply only the two-name delta in the persistent IDB, with HYP_ prefixes and evidence comments; then update the cumulative recovery manifest after the IDA report confirms names/comments.


## CP4 — first UObject name + class sample probe prepared (2026-12-20)

### Direction / purpose

The immediate objective is now to produce a first verifiable list of actual Silver Palace UObject names together with the names of their ClassPrivate UClass objects. Do not continue the adjacent FUObjectArray +0x68 / owner-field investigation as a blocking task. That field remains a side finding and is not required for this sample extraction.

### Source and method

- Added `archive/source/tools/core_sdk_explorer/uobject_name_class_sample_probe.py`.
- Source commit: `ae15179a1fab3d1be5fda0ba34206d1e31220d2c`.
- The source was syntax-checked with `python3 -m py_compile` in the authoring environment before commit.
- Imports the already validated `core_address_space_probe.py` and `guobjectarray_discovery_probe.py` from the same directory.
- Recomputes the embedded main-image slide and requires the previously confirmed runtime array address. It rechecks the exact previously validated object-array header and all 6 active chunk pointers.
- Rechecks the FName allocator state at `0x10D6BDEC0`: CurrentBlock=174 and CurrentByteCursor=0x9348; validates all 175 initialized block pointers and the eight previously observed NULL look-ahead slots.
- Rechecks both already-confirmed control name mappings:
  - EntryId 373074 (`0x0005B152`) → `SPMapStatus`.
  - EntryId 1711570 (`0x001A1DD2`) → `Default__SPMapStatus`.
- Tests 32 evenly spaced item indices in each of the six active UObject chunks, plus the four known control objects (196 distinct indices expected).
- For each sample, validates item → UObject pointer and `InternalIndex == item index`; resolves the UObject's FName word at +0x18.
- Reads the UObject's ClassPrivate target as another UObject, validates its InternalIndex back through the same chunk/item table, and resolves its FName word as the class object's name.
- Caches repeated class headers and repeated FNameEntryId resolutions.
- Reports object/class addresses, indices, raw second FName words, decoded base names, decode status and class registry reciprocal match. The second FName word remains raw; no numeric suffix is guessed or appended.
- No full 379,591-element enumeration, no reflection traversal, no IDA change, no process attach/live read/game write, and no new core capture.

### Output / acceptance

- User output: `/tmp/SilverPalace_UObject_Name_Class_Sample_Probe.txt`.
- The report contains one `OBJECT` record per sample whose UObject and ClassPrivate headers can be read, with the decoded object and class base names side by side.
- The script marks `UOBJECT_NAME_CLASS_SAMPLE_STATUS=VALIDATED_SAMPLE` only when all four known control-object names match exactly and at least 80% of non-NULL sample indices produce decoded object + class names with reciprocal class registration.
- Current execution status: **COMMITTED / SYNTAX-CHECKED IN AUTHORING ENVIRONMENT / NOT YET RUN AGAINST THE USER'S CORE**.
- After the user supplies the report, preserve it raw under `archive/reports/probes/`, inspect decode failures and block coverage, then proceed to a bounded larger extraction. Do not resume +0x68 field archaeology unless it becomes necessary to resolve an actual decoding failure.


## CP4 — UObject name + class sample executed successfully (2026-12-20)

### User-pasted execution result

- User ran `uobject_name_class_sample_probe.py` from immutable source commit `ae15179a1fab3d1be5fda0ba34206d1e31220d2c` against the existing `/Users/denisrazuvaev/sp.multikey.core`.
- Report output was pasted directly into chat. A compact, explicitly labelled excerpt is stored at `archive/reports/probes/SilverPalace_UObject_Name_Class_Sample_Probe_20261220_CHAT_EXCERPT.txt`. It is not a byte-identical copy of a separately uploaded local report; the long per-index sequence was not fully duplicated into the archive. An earlier attempted assistant transcription was removed because it contained transcription errors and must not be used as evidence.
- Core identity in the pasted report: 11,733,532,672 bytes; Mach-O MH_CORE ARM64; 9,736 segments; embedded image slide 0x4D0000; runtime array address 0x10DA05EB8.
- UObject array header exactly matched the previously validated snapshot: Objects=0x78B3777B0, PreAllocatedObjects=0, MaxElements=1,048,576, NumElements=379,591, MaxChunks=16, NumChunks=6. All six active chunks were FILE_BACKED; slots 6..15 NULL.
- FName allocator state exactly matched: NameRegistry=0x10D6BDE00, allocator=0x10D6BDEC0, CurrentBlock=174, CurrentByteCursor=0x9348, 175 initialized unique block pointers, eight look-ahead slots NULL.
- Both known-name checks passed:
  - 373074 / 0x0005B152 → `SPMapStatus`.
  - 1711570 / 0x001A1DD2 → `Default__SPMapStatus`.

### Sample result

- 196 distinct indices tested: 32 evenly spaced per each of the six active chunks plus four control objects.
- 195 reciprocal-valid UObjects; one NULL item at index 228318; no InternalIndex mismatch reported.
- 195 object names decoded and 195 ClassPrivate class names decoded.
- 195/195 class objects passed reciprocal registry validation.
- 127 unique object-name IDs / 127 unique decoded object names.
- 74 unique class-name IDs / 74 unique decoded class names.
- All four known control objects passed exact name verification.
- Reader counters: 1,047 requests, 1,047 successes, zero failures, 22,554 bytes returned.
- Final status: `UOBJECT_NAME_CLASS_SAMPLE_STATUS=VALIDATED_SAMPLE`.
- Core remained read-only; no new capture, process attach, live-memory read, game write or IDA change.
- The output deliberately preserves the second FName word raw. Do not infer its semantics or synthesize numeric suffixes. The currently emitted object/class names are base FNameEntry strings.

### Interpretation / next direction

- First actual UObject → decoded base name → ClassPrivate UObject → decoded class base-name relationships are now demonstrated across all six object chunks in this snapshot.
- The registry and name resolvers have enough positive coverage to move from sparse sampling to a bounded complete streaming enumeration of all 379,591 object indices. This is the next goal; no more adjacent-field archaeology is needed for it.
- The full exporter must stream JSONL (preferably gzip-compressed) to disk rather than accumulate records in RAM or print hundreds of thousands of lines. It should emit a row for every registry index, including NULL/error status, preserve raw FName word 1, validate each UObject InternalIndex and each ClassPrivate pointer against the registry, cache name-entry decodes and repeated class headers, and maintain per-chunk/error counters.
- Before treating the complete dataset as successful, inspect the distribution of NULL slots, unreadable objects, invalid class pointers, FName decode failures and registry reciprocity. A complete walk must never silently discard failed indices.
- Current status: **SAMPLE VALIDATED; FULL REGISTRY EXPORT NOT YET IMPLEMENTED OR RUN.**


## CP5 — complete streaming UObject registry exporter prepared (2026-12-20)

### Direction

The next objective is a complete, bounded streaming inventory of the validated 379,591 UObject registry indices. This is the intended transition from successful name/class sampling toward reflection extraction. The +0x68 owner-field research remains non-blocking.

### Source

- Added `archive/source/tools/core_sdk_explorer/uobject_registry_full_export.py`.
- Initial source commit: `261a381b2b3e9ef88e50599454fba1162fe4ec81`.
- Follow-up commit adding aggregate error-code and per-chunk error counters: `36c8154b8fcaf3fd102ed32af366d0c9de0d617b`.
- Final source blob SHA at CP5 preparation: `acbc67b4a6a2c45e04067078468eb8ca8c6d07de`.
- The source imports the existing validated `core_address_space_probe.py` and `guobjectarray_discovery_probe.py`.
- The script includes `--self-test` using an in-memory fake address space. It checks both UTF-8 narrow and UTF-16LE wide FName entry decode paths and the name-cache path.
- Assistant-side `py_compile` / `--self-test` could not be executed because the container could not resolve GitHub's raw host. Do not record syntax/self-test as passed until the user runs the initial validation commands on the Mac. The user's command compiles all three exact files and runs `--self-test` before starting the core walk.

### Export invariants

- Existing core only: `~/sp.multikey.core`, read-only mmap and O_RDONLY. Exact historical core size is required.
- Recomputes the embedded main-image slide and requires the previously validated runtime UObject-array header exactly.
- Rechecks all 6 active UObject chunk pointers and requires inactive slots to be NULL.
- Rechecks the FName allocator state (CurrentBlock=174; CurrentByteCursor=0x9348), all initialized block pointers, eight NULL look-ahead slots, and the two exact known-name control mappings.
- Iterates `range(NumElements)` exactly once and emits one gzip JSONL row for every registry index, including NULL elements and read/decode/validation failures. Per-row unexpected Python exceptions become explicit `ROW_EXCEPTION` records rather than silently dropping an index.
- Each row preserves index/chunk/local index; item VA/status/raw bytes/six raw dwords; object pointer/status; UObject header bytes, vtable, flags, InternalIndex and match result; FName entry ID and raw second word; decoded base name/status; ClassPrivate pointer, class-object header, class InternalIndex and reciprocal registry-item check; class FName entry ID/raw second word/decoded base name; Outer pointer/status; row status and explicit error codes.
- Repeated class headers and FName strings are cached. Every class pointer is checked back through the chunk/item registry.
- Summary records total rows, nulls, error row categories, aggregate error codes, per-chunk row/error counts, name decode totals/unique IDs, known-control verification, read statistics, output size and SHA-256.
- FName second word remains raw; no interpretation as Number or suffix. The dataset stores base FNameEntry strings only.
- It does not recursively resolve Outer paths yet; raw Outer addresses are preserved so a later offline pass can join them against the complete object-address inventory.
- No process attach, live-memory read, game write, IDA operation or new core capture.

### Output / operator instructions

- Gzip JSONL: `/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz`.
- Text report: `/tmp/SilverPalace_UObject_Registry_20261220.txt`.
- Incomplete output is kept as `.partial`; pre-existing final/partial files cause refusal rather than overwrite.
- First run `python3 -m py_compile` on the three scripts, then `python3 uobject_registry_full_export.py --self-test`. Only after both succeed run the full export.
- Current execution status: **SOURCE AND WORKLOG READBACK VERIFIED / FULL RECURSIVE TREE AND ROOT AUDIT PASSED / NOT YET COMPILED OR RUN AGAINST THE USER'S CORE**.
- When the user supplies the report and gzip dataset, preserve both under canonical `archive/reports/probes/` and `archive/data/` respectively, after checking sizes and data integrity. Do not commit the dataset before the export summary has been reviewed.


### Export readback integrity addition

- Follow-up source commit: `fa7c408d5dcc8849b64724e380989021bd2b1086`.
- Final source blob SHA: `63526cb15d679d4e9ee4d5ae8d2268493bfe3a24`.
- After writing and finalizing the gzip dataset, the exporter now reopens it with `gzip.open`, parses every JSONL line, requires the record type to be `uobject_registry_entry`, verifies `registry_index` is exactly the zero-based line number, requires a trailing newline on each record, and confirms the readback count equals `NumElements`.
- The text report now includes `DatasetJSONLReadbackRecords`, `DatasetJSONLReadback=PASS`, and an explicit `ErrorRows` total.
- The user download URL must be pinned to this final follow-up commit, not the earlier CP5 source commits.


## CP6 — full UObject registry export completed and uploaded (2026-12-20)

### User-run export result (committed raw report)

- Raw report: `archive/reports/probes/SilverPalace_UObject_Registry_20261220.txt`.
- Report blob SHA: `2456915134bfed7545e35c21211f023f571a5da9`.
- User's upload receipt: `archive/reports/probes/SilverPalace_UObject_Registry_Git_Upload_Receipt_20261220.txt`.
- Upload-receipt commit: `a66a2703601acf3cdbfbc4714bb6750f7e23668f`.
- Gzip dataset: `archive/data/SilverPalace_UObject_Registry_20261220.jsonl.gz`.
- Dataset Git blob SHA: `6fb7d26285cf26c56af9b535167f11fe40437300`.
- Dataset size: 61,276,873 bytes.
- User-reported SHA-256: `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`.
- Commit `92013e72c32d1b0b3019f35b95677de80eb7f8b0` is confirmed as the published `main` ancestor containing both artifacts.

### Actual export status

- `RUN_STATUS=COMPLETE`.
- All 379,591 indices emitted, and 379,591 JSONL lines were successfully read back in exact index order.
- 375,561 rows are `OK`; 4,030 are `NULL_ITEM`; zero partial rows, index mismatches, invalid object pointers, header read failures, item read failures, or row exceptions.
- All 375,561 non-null UObject names and class names decoded.
- Four of four known control objects verified.
- 125,964 unique object FName entry IDs; 8,534 unique class FName entry IDs; 8,535 cached class headers.
- 1,024,336 reads; 1,024,336 successes; zero read failures; 29,802,795 bytes returned.
- Per-chunk NULL count: chunk 1 = 102; chunk 2 = 1,037; chunk 3 = 2,891; other active chunks = 0. Total = 4,030.
- Gzip size = 61,276,873 bytes; report SHA-256 matches user's upload receipt.
- Read-only existing core; no new capture, process attach, live read, game write or IDA change.

### Important limitation / next processing step

- The GitHub Git tree and report metadata are verified. The 61 MB gzip blob has not yet been downloaded into the assistant's working container. The GitHub connector's Base64 fetch exceeded its 64 MiB decoded-message limit (84,426,261 bytes for the Base64 payload). Do not claim the assistant has inspected individual JSONL records yet.
- Next: use a supported file-transfer route to make the binary blob available to local analysis; then validate gzip CRC, SHA-256 against the user-supplied digest, JSONL count/order, and analyze object→class→Outer relationships.
- Do not ask the user to upload or recreate the already committed dataset unless all GitHub retrieval paths fail.


## CP7 — local Outer hierarchy analysis stage prepared (2026-12-20)

### Why the 61 MB gzip is not yet locally available to the assistant

- User's dataset is committed in `main` and Git tree metadata confirms a 61,276,873-byte blob.
- GitHub metadata and the full 3,688-byte export report were read successfully.
- GitHub connector Base64 retrieval failed because the decoded response would be 84,426,261 bytes, above the connector's 67,108,864-byte response cap.
- The assistant container has no working DNS/network route to `raw.githubusercontent.com`; direct `curl` and container download were unsuccessful. Do not claim individual JSONL records have been read by the assistant yet.

### Next local analysis script

- Added `archive/source/tools/core_sdk_explorer/uobject_registry_outer_analysis.py`.
- Initial source commit: `cf844f6a28d1d2e2024a3b43dcf7c4de926823cf`.
- Follow-up commit adding terminal-status totals: `73cbd9bdb12b05eb5adc432fa4387910091b8bd0`.
- Final source blob SHA: `a6bc6657d82290ee21ccde8e999ccf812154c6f1`.
- Authoring copy syntax-checked with `python3 -m py_compile`; synthetic tests passed for a valid root chain, unresolved parent pointer and cyclic Outer chain.
- Script reads the already-existing `/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz`, requires exact size and SHA-256, verifies every JSONL index/order, reconstructs immediate Outer pointers by exact address equality, detects missing parent addresses and cycles, and reports class frequencies, parent/child class edge frequencies, root objects and structural candidates (`Class`, `ScriptStruct`, `Function`, `Enum`, `Package`, related class/function/struct types).
- It does not infer UClass superclass or UStruct/FField property layouts. It emits a text report at `/tmp/SilverPalace_UObject_Outer_Analysis_20261220.txt`.
- Current status: **SOURCE COMMITTED / LOGIC SELF-TESTED IN AUTHORING COPY / NOT YET RUN AGAINST THE USER DATASET**.

### Next step

Run the analyzer against the exact existing local gzip, then preserve its entire output under `archive/reports/probes/` before using its Outer/class relationship results to plan reflection extraction.


## CP8 — Outer hierarchy output completed and archived (2026-12-20)

### User execution and preserved inputs

- User's pasted terminal transcript excerpt is preserved at `archive/reports/probes/SilverPalace_UObject_Outer_Analysis_Terminal_Excerpt_20261220.txt`.
- Complete analyzer output is preserved at `archive/reports/probes/SilverPalace_UObject_Outer_Analysis_20261220.txt` (2,098,649 bytes; SHA-256 from the user's terminal: `40ade924ec45137b28eeca7b39d32753fe3e61cc8f3ec06c4d5a83ab6cb70bff`).
- Analyzer input was the committed gzip dataset, 61,276,873 bytes, SHA-256 `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`.
- User reported `SELF_TEST=PASS`, `ROOT_CHAIN=PASS`, `UNRESOLVED_OUTER=PASS`, `CYCLE_DETECTION=PASS`, and `ANALYSIS_UPLOAD_STATUS=SUCCESS`.
- Upload commit from user's terminal: `29d254c59363b997342c584e8c96caf69f213341`.

### Full-data findings

- All 379,591 JSONL rows and sequential indices were checked again.
- 375,561 unique object addresses; zero duplicate addresses; zero malformed rows.
- 4,030 NULL registry slots: chunk 1 = 102; chunk 2 = 1,037; chunk 3 = 2,891.
- 375,561 valid objects: 19,228 with NULL Outer; 356,333 with non-NULL Outer.
- All 356,333 non-NULL Outer pointers resolve by exact address equality to another object in the same UObject registry. Zero unresolved parents.
- Every Outer chain terminates at ROOT; no cycles or depth-limit outcomes. Maximum chain depth is 19.
- Object/class names have zero decode failures.
- Class-instance totals include: Function 22,361; Package 19,229; ScriptStruct 8,925; Class 7,676; Enum 3,232; DelegateFunction 667; SparseDelegateFunction 43; WidgetBlueprintGeneratedClass 554.
- Major child-class → parent-class Outer edges include:
  - Function → Class: 19,673.
  - ScriptStruct → Package: 8,867.
  - Class → Package: 7,676.
  - Enum → Package: 3,232.
  - Function → WidgetBlueprintGeneratedClass: 1,458.
  - Function → BlueprintGeneratedClass: 794.
- Confirmed examples include `/Script/CoreUObject / Object`, `/Script/Engine / ActorComponent / GetOwner`, and game Blueprint class paths such as `/Game/.../WBP_SPGameMainUI / WBP_SPGameMainUI_C`.
- Interpretation: the object registry + Outer field supplies a complete containment/package path in this dump. **Outer is not inheritance**; UClass::SuperStruct must be recovered independently.

### Output caveats and source correction

- The report lists at most 1,200 structural examples per class category. The `total_class_instances` count is the full population; `listed` is capped. Large groups therefore need a dedicated all-object metadata export rather than relying on the examples list.
- The source accidentally emitted the `OUTER CHAIN TERMINAL STATUSES` section twice. This was cosmetic: both copies show `ROOT=375561` and do not alter any counts or paths.
- Corrected source commit: `68fa5ce6fc3999f92aba0e3a373e65ea4e19de34`.
- Final analyzer source blob SHA: `3317f676d6a9788f0f438644d8bcdab5a3c013b2`.
- The saved terminal excerpt timestamp transcription was corrected to match the user's pasted text (no year appended to the terminal's Last login line).

### Next research objective: reflected type/member layout

Build a new read-only core probe which uses the existing object-address inventory and scans the bytes immediately after the validated 0x28-byte UObject header for controlled structural samples:
- UClass objects (dataset `class_name == "Class"`), especially the known `Object`, `Actor`, `ActorComponent`, and Silver Palace Blueprint-generated classes.
- UScriptStruct objects (dataset `class_name == "ScriptStruct"`).
- UFunction / DelegateFunction / SparseDelegateFunction objects.

The probe must rank aligned pointer/scalar slots by cross-sample behavior and exact target registry type, to distinguish candidate `SuperStruct`, `Children`, `Next`, function-link and non-UObject property-field pointers. Do not copy offsets from an assumed UE version. Preserve raw bytes and target addresses; label all inferred offsets `HYP_` until validated across controls and inheritance chains. This is the next step toward `UStruct`, `UClass`, `UFunction`, `FField` and `FProperty` recovery.


## CP9 — reflected-structure pointer-slot candidate probe prepared (2026-12-20)

### Source and method

- Added `archive/source/tools/core_sdk_explorer/uobject_struct_layout_candidate_probe.py`.
- Initial source commit: `0a58fcbef8075cf9e240a4ddb5ff05b05eecf2d1`.
- Follow-up commit to include custom UClass-derived categories ending in `Class`: `a08f6c5b459cd53baf8f8bdf7b0a933f35773a91`.
- Latest source commit: `d167e71194a2f7ad6af71cc5b58ca834ed998786`.
- Final source commit: `1d54d72d18b565d496722098c6aaf3f0803ce0d2`.
- Final source blob SHA: `453c1e90392d87fa3884b70d7b05e465713a0e8e`.
- The source imports the validated `core_address_space_probe.py` and `guobjectarray_discovery_probe.py`.
- It verifies the exact existing core size, existing gzip dataset size and SHA-256, full JSONL row count/order and unique object count, embedded image slide, exact UObject array header, all 16 chunk slots (six active file-backed, ten inactive NULL), and exact object-item pointer reciprocity for every selected sample.
- It maps all non-NULL object VAs, then selects every registry object whose class type is a UClass-derived class descriptor (`Class` / names ending in `Class`), a UScriptStruct, a UFunction/DelegateFunction/LuaFunction, or a UEnum.
- For each selected object, it reads 0x200 bytes and requires the first 0x28 bytes to match that object's raw header in the JSONL record plus exact InternalIndex and ClassPrivate pointer.
- It scans aligned qwords from offset 0x28 through 0x1F8 and counts exact pointers into the complete UObject registry, target object class types/names, file-backed non-UObject pointers (potential FField/non-UObject candidates), alignment failures and other address statuses.
- Each selected object's registry item pointer is read using `InternalIndex / 65536`, the active chunk pointer, and the verified 0x18-byte item stride; the item pointer must equal the object's VA before its tail is scanned. Report counters separate item read failures and pointer mismatches.
- It preserves a few concrete edges per candidate slot and named controls (Object, Actor, ActorComponent, ScriptStruct, Function, Vector, Transform, GetOwner, K2_GetActorLocation).
- Candidate offsets are not renamed or semantically promoted. The probe does not assume any UE minor-version offsets and does not infer a field solely from a single pointer-shaped value.
- It checks the UObject array header and reads the existing core with O_RDONLY/read-only mmap only. No process attach, live-memory read, game write, IDA operation or new core capture.
- Assistant-side download/compile/self-test was attempted but the container cannot resolve `raw.githubusercontent.com`. This remains **NOT LOCALLY COMPILED OR SELF-TESTED BY THE ASSISTANT**; the user's command compiles all three scripts and runs the script's `--self-test` before scanning the core.
- No scan against the user's core has been run yet.

### Output / operator instructions

- Report: `/tmp/SilverPalace_UStruct_Layout_Candidate_Probe_20261220.txt`.
- The output is newly created only; existing report path causes refusal rather than overwrite.
- Review per-category offsets, registry-target class distributions, non-UObject file-backed pointer distributions, control samples and all header-match/read-failure counts before naming fields.
- Any candidate such as `SuperStruct`, `Children`, `Next` or `ChildProperties` must stay `HYP_` until validated across parent/child controls and distinct object categories.


### Final probe safety limitation

- The final source also states explicitly that the true allocation extent of each UObject is not yet known. The fixed 0x200-byte read can extend beyond a smaller object's true allocation, so high-offset pointer correlations may include adjacent allocator data. The report flags this as `AdjacentAllocationNoise=REVIEW_REQUIRED`.
- Treat high-offset candidates as provisional until an object-size/property-size model is established and the same slot behavior is confirmed with object-specific bounds.
- Final source commit: `1d54d72d18b565d496722098c6aaf3f0803ce0d2`; source blob `453c1e90392d87fa3884b70d7b05e465713a0e8e`.


## CP9 first structural scan invalidated by comparison-type bug; corrected rerun prepared (2026-12-20)

### User-run result preserved

- Full user-generated report is already committed at `archive/reports/probes/SilverPalace_UStruct_Layout_Candidate_Probe_20261220.txt`, from user upload commit `95e166bdcc3ccf053f0f3f2c803fe2d3cc1288f4`.
- Report blob SHA: `74f735cc8ccad29692687a79f159bd2e6b07b877`; report size from the terminal transcript: 4,514 bytes; user-reported SHA-256: `7c1a5226956d4405828a91250ae6f45273265ff1d40536231fc5e4145d888456`.
- User reported self-tests: `SELF_TEST=PASS`, `UCLASS_CATEGORY=PASS`, `USCRIPTSTRUCT_CATEGORY=PASS`, `UFUNCTION_CATEGORY=PASS`, `UENUM_CATEGORY=PASS`, `ORDINARY_OBJECT_EXCLUSION=PASS`, `QWORD_SLOT_READ=PASS`.
- Selected counts: UCLASS 8,576; UENUM 3,243; UFUNCTION 23,141; USCRIPTSTRUCT 8,956.
- Every group had `ObjectHeadersVerified=0`; `ObjectHeaderMismatches` equalled the entire selected group. No slot candidates were reported. Read requests 43,918; successes 43,918; failures 0; 22,485,152 bytes returned. Core was read-only; no capture/attach/live-read/game-write/IDA change.
- **This run did not analyze any post-header slots. It provides no positive or negative evidence about SuperStruct, Children, or any other structural field.**

### Exact cause found in source

- Exporter `uobject_registry_full_export.py` stores `class.class_va` as a JSON integer (the value is assigned directly from the decoded 64-bit pointer).
- Structural probe loaded that value unchanged, but compared it to `f"0x{class_pointer:X}"`, a hexadecimal string. Python therefore considered every integer/string pair unequal, even when they represented the same pointer.
- This false rejection occurred after the raw 0x28-byte header comparison and InternalIndex check, but was aggregated under the misleading counter `ObjectHeaderMismatches`. The output must not be interpreted as genuine header corruption or absent pointer slots.
- The class pointer must be normalized numerically using the existing `parse_pointer()` helper. The corrected report also splits raw-header, InternalIndex and ClassPrivate mismatch counters to make future failures attributable.

### Corrected source

- Updated `archive/source/tools/core_sdk_explorer/uobject_struct_layout_candidate_probe.py`.
- Corrective commit: `dbc7bae93286ecd623680c17a56fca3ab7ed8b40`.
- Corrected source blob SHA: `4ec90c70ced3c84ddbd06268c4bb25c192a0be11`.
- The corrected source compares parsed numeric ClassPrivate pointers, adds integer and hex-string pointer-normalization self-tests, and emits separate mismatch counters.
- To preserve the previous report, the corrected source writes to a new path: `/tmp/SilverPalace_UStruct_Layout_Candidate_Probe_Corrected_20261220.txt`.
- The source change has been reviewed structurally, but assistant-side Python compilation/execution against the user's core is **NOT performed**. The user must run py_compile and --self-test from the immutable corrective commit before the read-only core scan.

### Next step

- Download `core_address_space_probe.py`, `guobjectarray_discovery_probe.py`, and the corrected structural probe from immutable commit `dbc7bae93286ecd623680c17a56fca3ab7ed8b40`.
- Run py_compile, run --self-test (including `CLASS_POINTER_INTEGER_AND_HEX_NORMALIZATION=PASS`), then run the corrected probe against the same existing `~/sp.multikey.core` and committed JSONL gzip.
- Acceptance: nonzero `ObjectHeadersVerified` for selected categories; separate mismatch counters must be reviewed. Only then inspect ranked offsets. Object allocation extents remain unknown; high-offset adjacent-allocation noise warning remains in force.

 
## CP10 — corrected structural scan validates candidate UStruct relationships (2026-12-20)

### User-run corrected probe and preserved evidence

- The first CP9 scan was invalidated by the JSON integer vs hex string ClassPrivate comparison bug. The corrected rerun used the numeric normalization fix from corrective source commit `dbc7bae93286ecd623680c17a56fca3ab7ed8b40`.
- Complete corrected report: `archive/reports/probes/SilverPalace_UStruct_Layout_Candidate_Probe_Corrected_20261220.txt`.
  - Blob SHA: `a9f69e36cf8e1956f5e8b83ffb0486c26ed89699`.
  - Size: 196,888 bytes.
  - User-reported SHA-256: `06d6d1e548249e5faa2cbd577e76b4a3f9b24bf675e966c04751060d62c14ab5`.
  - User upload commit: `dda1fba89ecf025309879e1760a7eee49af9ca54`.
- Upload/validation receipt excerpt: `archive/reports/probes/SilverPalace_UStruct_Layout_Candidate_Probe_Corrected_Upload_Receipt_20261220.txt`.
  - Blob SHA is recorded in GitHub readback; it is a clearly labelled receipt excerpt, not byte-identical terminal scrollback.
  - Receipt commit: `a6a44bb6bd002dabd4e4daa89f92f51707ba8424`.
- The complete report was read back from GitHub and inspected, not just the portion printed in the user's terminal.
- The user ran `py_compile` and the corrected probe self-tests successfully, including integer and hexadecimal ClassPrivate pointer normalization.
- Dataset remained the exact committed gzip: 61,276,873 bytes; SHA-256 `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`; 379,591 JSONL rows; 375,561 unique objects; 4,030 NULL slots; zero malformed rows.
- Core controls remained: 11,733,532,672 bytes; MH_CORE ARM64; 9,736 segments; slide `0x4D0000`; runtime UObject array `0x10DA05EB8`; array header `0x78B3777B0,0x0,0x100000,0x5CAC7,0x10,0x6`.

### Corrected validation coverage

- Selected groups:
  - UCLASS: 8,576 selected / 8,576 UObject headers verified / 8,576 registry item back-references verified.
  - USCRIPTSTRUCT: 8,956 / 8,956 / 8,956.
  - UFUNCTION: 23,141 / 23,141 / 23,141.
  - UENUM: 3,243 / 3,243 / 3,243.
- Across all groups: zero raw-header mismatches, InternalIndex mismatches, ClassPrivate mismatches, header-read failures, item-read failures or registry item pointer mismatches.
- Reads: 87,834 requests, 87,834 successes, zero failures, 22,836,480 bytes returned. Core read-only; no new capture, process attach, live-memory read, game write or IDA change.
- Therefore the earlier 43,916 header mismatches were entirely a probe comparison bug. The corrected scan genuinely inspected post-header slots for all 43,916 selected objects.

### Cross-category structural findings

All offsets below are absolute offsets from the UObject address and remain evidence-based field candidates until the semantic validation probe finishes.

- `+0x40` is a very strong common `UStruct::SuperStruct` candidate across three independently selected runtime categories:
  - UCLASS: 8,546 exact UObject-registry targets (8,450 class objects, 84 BlueprintGeneratedClass, 12 WidgetBlueprintGeneratedClass); examples: Actor → Object; HUD → Actor; AbilitySystemDebugHUD → HUD; Struct → Field. Twenty slots are zero; the remaining non-hits include unaligned/other values and must not be silently treated as valid parent pointers.
  - USCRIPTSTRUCT: 3,499 exact ScriptStruct targets; examples: ColorMaterialInput → MaterialInput; Plane → Vector; Plane4d → Vector3d; Plane4f → Vector3f; SoftClassPath → SoftObjectPath. The remaining 5,457 slots are zero.
  - UFUNCTION: 524 exact Function targets; 22,617 slots are zero.
  - The same offset returning parent-category objects in UClass, UScriptStruct and UFunction, with meaningful named inheritance examples, is strong cross-type evidence for the shared UStruct superclass link. Keep the recovered field label as `HYP_SuperStruct` until the relationship validator checks graph consistency, roots and cycles across the complete groups.
- UCLASS `+0x48`: 2,266 exact UFunction registry pointers. This is a strong `Children` head candidate, but it needs the target UFunction's Outer to equal the source UClass before promotion.
- UFUNCTION `+0x28`: 20,224 exact registry pointers (20,213 UFUNCTION-category objects and 11 UClass-category objects). This is a strong UField `Next` candidate, but the next-link target's Outer must be checked against the source function's Outer.
- `+0x30` contains file-backed non-UObject targets in nearly all UCLASS (8,547), USCRIPTSTRUCT (8,950) and UFUNCTION (23,136) samples. This may lead to the FField/FProperty chain, but it is not yet identified. Raw first-qword signatures are the next evidence step; do not call the target FField solely because it is outside the UObject registry.
- UCLASS `+0xE0`: 8,560 aligned values, including 8,557 registry targets of class type Class; samples point to the Object class. Candidate for ClassWithin, not yet validated across all rows.
- UCLASS `+0x110`: 8,556 registry targets; samples point to matching `Default__Object`, `Default__Actor`, etc. Strong ClassDefaultObject candidate; require the target's ClassPrivate to equal the source class before promotion.
- Other high offsets, including USCRIPTSTRUCT `+0x120` (3,413 ScriptStruct targets), must remain uninterpreted until target ownership and object-allocation boundaries are checked.

### Critical caveat

- Object allocation extents are still unknown. The first corrected probe read a fixed 0x200-byte window; high-offset slots may include adjacent allocator data. Exact UObject header and FUObjectItem verification validates source objects, but does not by itself prove every scanned qword lies inside that UObject's allocation. Give higher priority to repeated low-offset cross-category patterns and ownership checks. No generic UE version offsets are to be copied into the final layout without this build-specific evidence.

### Next targeted source

- Added `archive/source/tools/core_sdk_explorer/uobject_reflection_relationship_validation_probe.py`.
- Source commit: `cb637927d6368b85c9e5708d50c9ab64428b74d1`.
- Source blob SHA: `183eff7e3d98f88ed36b8a88d598b4f7a3437ce6`.
- Source was read back from GitHub; **assistant-side py_compile/self-test has not been run**. User must run `py_compile` and `--self-test` before scanning.
- The read-only probe revalidates the current core, dataset, UObject header and FUObjectItem reciprocity for UCLASS/USCRIPTSTRUCT/UFUNCTION objects. It:
  1. Builds the `+0x40` parent graph separately for UClass, UScriptStruct and UFunction, counts roots, same-category targets, unexpected targets and cycles.
  2. Checks whether UClass `+0x48` child-head targets have Outer equal to the owning UClass.
  3. Checks whether UFunction `+0x28` next-link targets share the source function's Outer.
  4. Tests UClass `+0xE0` targets against the Object class and UClass `+0x110` targets against ClassPrivate/Outer/Default__ name expectations.
  5. Reads only the first 0x20 bytes of non-UObject `+0x30` targets and reports raw first-qword address signatures without assuming their type.
- Intended report: `/tmp/SilverPalace_UObject_Reflection_Relationship_Validation_20261220.txt`.
- No process attach, live-memory read, game write, IDA operation or new core capture.
- Acceptance: full selected-group header/item validation; acyclic and sensible SuperStruct graphs; strong same-Outer matches for Children/Next; CDO ClassPrivate confirmation. Only after these checks should field names be promoted beyond HYP candidates.



## CP11 — точная версия UE и совместный runner для build-marker + Reflection (2026-12-20)

### Обновление по версии игры и сохранению прогресса

- Пользователь сообщает, что установленная игра обновилась до **1.0.0.36**.
- Существующий `~/sp.multikey.core` и полная UObject Registry выгрузка относятся к более старому снимку игры **1.0.0.31**. Они остаются неизменными историческими доказательствами; не заменять и не переименовывать их как снимок 1.0.0.36.
- Новый core, если он понадобится, должен быть отдельным файлом с отдельным manifest/report и независимой повторной валидацией. Старый снимок остаётся пригодным для продолжения восстановления структуры Reflection; новые адреса, UObject pointers, FName entry addresses, registry indices/counts, raw field values и object instances в новый snapshot автоматически не переносятся.
- Переиспользовать можно reader, алгоритмы, экспортёры, тесты, доказанные правила форматов и layout-гипотезы. На новом core нужно перепроверять их на новых контрольных объектах, а не считать все адреса и значения постоянными.
- Решение о новом core capture отложено: сначала закончить запланированную проверку на существующем снимке. Новый capture не создавался и в рамках runner не создаётся.

### Публично известная версия движка

- Публичные материалы Elementa/Silver Studio прямо указывают, что Silver Palace построена на **Unreal Engine 5** (официальный пресс-релиз и интервью).
- Точная минорная версия UE, changelist и branch из этих источников не установлены. Не называть UE 5.x конкретно без свидетельства из бинарника/сборки.
- Новый probe пытается найти в main Mach-O image строки `++UE5+Release-`, `++UE4+Release-`, ветки `++UE5+` / `++UE4+`, `FEngineVersion`, `Changelist` и родственные маркеры в ASCII и UTF-16LE.
- Область поиска ограничена file-backed участками embedded main image segments `__TEXT`, `__DATA_CONST`, `__DATA`, с лимитом 2 GiB. `NOT_FOUND_IN_SCANNED_MAIN_IMAGE_SPANS` — только ограниченный отрицательный результат, не доказательство отсутствия точной версии в других images/modules или в числовом FEngineVersion.

### Совместный runner

- Добавлен `archive/source/tools/core_sdk_explorer/unreal_build_reflection_validation_runner.py`.
- Source commit: `9e85195d2b2014f38e01af44f52fc999401be872`.
- Source blob SHA: `eb06a1a8057e45444e4af43e8c564c6519187871`.
- Runner imports the existing validated core reader, embedded-main-image discovery helper and CP10 Reflection relationship probe. It does not duplicate or silently alter the existing relationship checks.
- It writes three separate reports with a unique run tag:
  - `/tmp/SilverPalace_Unreal_Build_String_Probe_<tag>.txt`
  - `/tmp/SilverPalace_UObject_Reflection_Relationship_Validation_<tag>.txt`
  - `/tmp/SilverPalace_CoreSDK_Combined_Run_<tag>.txt`
- The Reflection module output path is redirected to a unique run-tagged filename in memory; old CP10 report path and historical reports are not overwritten.
- Includes ASCII/UTF-16LE marker extraction self-tests and invokes the existing Reflection self-tests. Reports read-only / no-new-capture / no-process-attach / no-live-read / no-game-write / no-IDA-change invariants.
- Intended terminal workflow: verify existing core size and committed gzip SHA/count inputs, download all dependencies from the same immutable commit, run py_compile and self-test, run both probes, then commit the three reports to canonical `archive/reports/probes/` and push to `main`; verify report readback, exact root entries, unchanged `j.txt`, and complete non-truncated repository tree.
- The runner source has been read back from GitHub. User-side py_compile/self-test and actual execution are **NOT YET RUN**. Do not mark the build scan or Reflection validation complete before the user-run reports are committed and inspected.
- Exact immutable revision to download for runner and dependencies: `9e85195d2b2014f38e01af44f52fc999401be872`.


## CP12 — Reflection relationships validated; UE minor version still unresolved (2026-12-20)

### User-run combined execution and archived evidence

- User downloaded four source files from immutable commit `9e85195d2b2014f38e01af44f52fc999401be872`: CP1 reader, corrected CP3 array discovery helper, CP10 relationship validator, and CP11 combined runner.
- `python3 -m py_compile` completed successfully for all four sources.
- Combined self-tests passed:
  - `SELF_TEST=PASS`
  - pointer normalization and USTRUCT category classification;
  - SuperStruct root-chain and cycle-detection helpers;
  - ASCII and UTF-16LE engine-marker extraction;
  - `COMBINED_SELF_TEST=PASS`.
- Both runtime probes completed with status `COMPLETE` against the existing `/Users/denisrazuvaev/sp.multikey.core` (11,733,532,672 bytes), the 1.0.0.31 snapshot. No new core capture was made.
- User push succeeded. Initial result commit: `959e2db34f124b90f21033563c4bb38182711825`.
- Three full probe outputs, separately archived and read back:
  - Build marker: `archive/reports/probes/SilverPalace_Unreal_Build_String_Probe_20261220_114516_66880.txt`; Git blob `8de9d05c3598e78cab1aa44beb8e2b3002d6fd76`; reported SHA-256 `d6d30ced232c2dc7b5614291b8d193cb6983afd4667e38030d6e4fe9237a7406`.
  - Reflection validation: `archive/reports/probes/SilverPalace_UObject_Reflection_Relationship_Validation_20261220_114516_66880.txt`; Git blob `7b3e9aaeca4acc9aca0c09b2b916b7590a857793`; user-reported SHA-256 `9f87ab75f6f5e96fd35ee10c41719f94ddc54bb253ee6bbad6c6b3234f2a4b9a`.
  - Combined summary: `archive/reports/probes/SilverPalace_CoreSDK_Combined_Run_20261220_114516_66880.txt`; Git blob `21d02a938e427f296b6b6cf42924fc021981fd54`; SHA-256 `d6f0653c2121f42cb636ffb4ab95f4c3e8210b4f5739e9ad25efaa8a553796b6`.
- User-pasted terminal excerpt/receipt is preserved separately at `archive/reports/probes/SilverPalace_CoreSDK_Combined_Run_Terminal_20261220_114516_66880.txt`. It is explicitly labelled as a normalized transcription of the pasted excerpt, not a byte-identical complete terminal scrollback. Its readback Git blob after labelling is `172970001946142dbca33251e3041960bfd212d2`.
- Initial raw report commit was followed by the transcript receipt commit and this worklog update. The latest main/tree/root/j.txt checks are to be performed after this append.
- Terminal verification reported:
  - `REPORTS_READBACK=VERIFIED`;
  - `TREE_TRUNCATED=NO`, 265 entries at the time of the user push;
  - root exactly `archive/` and `j.txt`;
  - `j.txt` SHA remained `2539ded92b4f009a6e123df2ecd36fa98def0aa7`;
  - local repository clean after push.
- The terminal session had a trailing `shell_session_save: parameter not set` message only after the successful `COMPLETED` block; it does not invalidate the successful Git push/readback.

### UE version scan — bounded negative, not exact version

- Embedded main ARM64 image uniquely found: file offset `0x114000`, runtime header `0x1004D0000`, preferred text base `0x100000000`, slide `0x4D0000`.
- Parsed core has 9,736 segments; file-backed overlap count 0.
- Search scope was all available file-backed bytes of embedded main image `__TEXT`, `__DATA_CONST`, and `__DATA`:
  - candidate file-backed bytes = scanned bytes = `219,152,384`;
  - `ScanTruncated=0`;
  - ASCII and UTF-16LE searches for `++UE5+Release-`, `++UE4+Release-`, `FEngineVersion`, branch and changelist markers.
- 16 matching occurrences were generic `Changelist` symbols/messages; no UE release marker or `FEngineVersion` symbol was found.
- Status: `ENGINE_VERSION_STATUS=NOT_FOUND_IN_SCANNED_MAIN_IMAGE_SPANS`. **Exact UE minor version / changelist / branch remains unresolved.** This does not prove that the marker is absent from the whole 11.7-GB core, other embedded images/modules, or numeric runtime `FEngineVersion` fields.
- A string-context hex fragment contains a build path under `/Users/happyelements/UE5/Builds/LSJ-0102001009...`, consistent with a UE5 build environment but not an exact engine release number. Do not infer UE 5.x minor version or game build number from this path.
- Public studio material identifies UE5, but exact minor version remains unconfirmed. Keep direct build-specific raw bytes as the source of truth; version lookup is useful context, not a prerequisite for examining FField.

### Reflection relationship results — strong structural validation

- CP10 revalidated the existing core and the previously committed dataset:
  - JSONL records: 379,591;
  - unique UObject addresses: 375,561;
  - NULL items: 4,030;
  - malformed rows: 0;
  - dataset size/hash exactly matched the committed registry gzip.
- Independently validated selected object groups, every header and FUObjectItem reciprocal pointer:
  - UCLASS 8,576 selected / 8,576 verified;
  - USCRIPTSTRUCT 8,956 / 8,956;
  - UFUNCTION 23,141 / 23,141.
  - Total 40,673 objects. There were no raw-header, InternalIndex, ClassPrivate, read failures, or item-pointer mismatch counters.
- Reflection probe read counters: 121,982 requests, 121,982 successes, zero failures, 6,594,872 bytes. Existing core opened read-only; `CoreModified=NO`, `NewCoreCapture=NO`, `ProcessAttached=NO`, `LiveMemoryRead=NO`, `GameMemoryWritten=NO`, `IDAChanged=NO`; elapsed 15.378 seconds.

#### +0x40 — SuperStruct

- UCLASS: 8,546 same-category UObject targets; 20 NULL; 10 non-registry targets; zero cross-category. The recorded graph has 8,546 edges, zero detected cycles, max depth 10. The count of 30 graph roots includes both NULL and non-registry targets, so it must not be interpreted as 30 semantically valid root classes.
- USCRIPTSTRUCT: 3,499 same-category targets; 5,457 NULL; no non-registry/cross-category targets; zero cycles; max depth 7.
- UFUNCTION: 524 same-category targets; 22,617 NULL; no non-registry/cross-category targets; zero cycles; max depth 4. Examples include same-named Construct/OnBeginGame/OnGameShutdown/Destruct/PreConstruct function relationships.
- Cross-category consistency, meaningful inheritance examples (Actor → Object; HUD → Actor; Plane → Vector; SoftClassPath → SoftObjectPath), and acyclic graphs strongly validate the common `UStruct::SuperStruct` semantics at `+0x40` for these sample categories. Keep 10 UClass non-registry targets explicitly unresolved; do not reinterpret them as valid edges.

#### +0x48 — UClass child-list head candidate

- 2,266 pointers resolve to UFunction objects whose Outer exactly equals the source UClass.
- 6,308 are NULL; 2 are not in the UObject registry; no function-child owner mismatch was reported.
- Examples: Object → ExecuteUbergraph; Actor → WasRecentlyRendered; HUD → ShowHUD; SharedImageConstRefBlueprintFns → IsValid.
- This is strong evidence for the UClass `Children` / UField-list head at `+0x48`. It does not by itself enumerate the complete linked list or prove that every possible first child is a UFunction.

#### +0x28 — UFunction Next candidate

- 20,213 non-null targets share the source function's Outer; 11 targets have a different Outer; 2,917 are NULL.
- The same-Outer count and sequential examples across functions strongly support UField `Next` at `+0x28`. Preserve the 11 anomalous owner relationships for follow-up; do not silently discard them.

#### +0xE0 — ClassWithin candidate

- 8,560 targets resolve into the UObject registry; 8,235 of those are named `Object`; 14 are NULL; 2 are non-registry targets.
- Strong `ClassWithin` candidate, but the remaining 325 registry targets have not yet been classified. Next diagnostic should report the complete target-name/class histogram and examples before final promotion.

#### +0x110 — ClassDefaultObject candidate; one validator metric is invalid

- 8,556 targets resolve into the UObject registry; 8,535 targets have `ClassPrivate == source UClass`; 8,546 object names begin with `Default__`; 16 are NULL; 4 are not in the registry.
- This strongly supports `ClassDefaultObject` at `+0x110`, but 21 target objects fail the ClassPrivate match and 10 fail the name-prefix match; inspect exceptions before declaring every row valid.
- **Important validator bug in CP10:** it defined `cdo_outer_match` as `cdo.outer_va == source_class.va`. This compares the CDO Outer to the class object address, not the class's own Outer. The report's `CDO OUTER_MATCH=0` is therefore an invalid test and is not evidence against the CDO candidate. The correct comparison to test is `cdo.outer_va == source_class.outer_va` (plus confirming the Outer resolves to the expected package/owner), not equality to the class VA. Correct this in the next targeted validator; do not rerun or overwrite the archived CP10 evidence.

#### +0x30 — leading FField/FProperty chain candidate

- UCLASS: 8,548 file-backed target pointers, 16 NULL, 12 unmapped. Of their target first qwords, 8,546 share `0x78CE62840` (file-backed), one is `0x10BAF90F0`, and one unusual unmapped value is `0x42002000730049`.
- USCRIPTSTRUCT: 8,950 file-backed targets, 6 NULL. Their first-qword signatures are distributed among many file-backed addresses (top counts 756, 259, 240, 161, 159, etc.).
- UFUNCTION: 23,136 file-backed targets, 5 NULL. Their first-qword signatures likewise point to many distinct file-backed addresses (top counts 127, 36, 35, 34, 33, etc.).
- This pattern is consistent with a non-UObject metadata/property chain and is the best lead for the next SDK stage. It is **not yet enough to label the target FField/FProperty**: CP10 read only the first 0x20 bytes and recorded the first qword, not the full field header, owner variant, next pointer, FName, or property-specific payload.
- Preserve `+0x30` as `HYP_ChildProperties / HYP_FFieldListHead` until a follow-up validates the candidate node layout, owner semantics, next chain, names, flags and type-class descriptors against multiple real UClass, UScriptStruct and UFunction owners.

### Current state / next concrete step

- First planned Reflection relationships stage is **substantially validated** for `SuperStruct`, UClass child head and UFunction Next. The two unresolved validator areas are CDO Outer comparison and the distribution/anomalies for ClassWithin/Next.
- The main SDK goal is unchanged. Do not switch to HUD/map work and do not create a new core dump yet.
- Next: a focused CP13 FField/ChildProperties candidate probe using the existing core + committed UObject JSONL gzip. Reuse the validated core reader and the now-validated UObject Registry; do not re-export names or registry.
- CP13 should:
  1. Validate `+0x30` heads from UClass, UScriptStruct and UFunction with bounded raw windows (at least 0x40, if file-backed and safe).
  2. Record all qwords, relevant uint32s, raw 8-byte FName area, and candidate pointer statuses, without presupposing offsets.
  3. Test candidate FFieldClass pointer, Owner/FFieldVariant, Next, FName and flags using repeated real nodes; verify owner semantics against the source class/function/struct and detect cycles.
  4. Resolve FFieldClass/Property class names only when the pointed-to object layout is independently validated; use known FName mapping as a testable hypothesis and keep raw words alongside decoded names.
  5. Compare first nodes with expected ownership and package relationships; separate inherited/child-property fields from parameter fields if evidence permits.
  6. Include corrected CDO Outer test (`cdo.outer_va == source_class.outer_va`) and full ClassWithin target-name histogram as supplemental checks, not as the main objective.
  7. Emit explicit COMPLETE/PARTIAL/FAILED and no-core-write/no-capture/no-attach/no-live-read/no-IDA-change invariants.
- Do not use vanilla UE offsets as facts. Direct core observations remain the authority. Exact UE minor release scan is unresolved and should not block CP13.


## CP13 — FField / ChildProperties candidate probe prepared (2026-12-20)

### Source

- Added `archive/source/tools/core_sdk_explorer/ffield_childproperties_candidate_probe.py`.
- Initial source commit: `4a04a8081657abed1d668352ee28543eae04bd8f`.
- Follow-up formatting/diagnostic correction commit: `33943c53ea403f0b8376c98163469f2595924eb2`.
- Latest source blob SHA: `cedc3fcb234b4406eeb1ca7ea11f507786df81e4`.
- Latest immutable revision for source + dependencies: `33943c53ea403f0b8376c98163469f2595924eb2`.
- Imports the already-existing CP1 reader, corrected CP3 GUObjectArray discovery helper, and CP10 registry loader / reflection self-tests. It does not re-export the registry or alter prior evidence.
- Uses the existing 1.0.0.31 core and exact committed registry gzip. It rechecks core/dataset hashes, main image slide, object array header/chunks, FName allocator state and two known FName controls before scanning.
- Revalidates source UCLASS/USCRIPTSTRUCT/UFUNCTION UObject headers and FUObjectItem reciprocal links before reading their `+0x30` head pointers.
- Tests the following *candidate* FField header interpretation without assuming it:
  - `+0x00`: FFieldClass pointer candidate;
  - `+0x08`: Owner pointer candidate;
  - `+0x10`: owner-variant tag byte candidate;
  - `+0x18`: Next pointer candidate;
  - `+0x20`: FName pair candidate;
  - `+0x28`: flags candidate.
- Compares FName candidate windows at `+0x18`, `+0x20`, and `+0x28` using the already-supported block/offset formula, with strict UTF-8/UTF-16LE decode and the known controls `SPMapStatus` and `Default__SPMapStatus` as gates.
- Samples linked nodes to test same-owner consistency and cycles; records raw headers so interpretations can be checked against bytes.
- Supplemental diagnostics:
  - corrected CDO outer comparison: `cdo.outer_va == class.outer_va`, with package-type counts;
  - full ClassWithin target-name/type histogram;
  - target types for the 11 previously observed Function Next different-Outer cases.
- Fixed-size reads are bounded and read-only; the probe reports all counters and explicit `FFieldLayoutValidated=NO` / `FPropertyLayoutValidated=NO` until the user-run evidence supports promotion.
- Intended output: `/tmp/SilverPalace_FField_ChildProperties_Candidate_Probe_<tag>.txt`.
- **Execution status: NOT RUN.** The source was committed and read back; user-side `py_compile`, `--self-test` and core scan have not yet been performed. Do not claim that the FField layout is confirmed.

### Next user run

- Download all four files from the same immutable revision `33943c53ea403f0b8376c98163469f2595924eb2`:
  - `core_address_space_probe.py`
  - `guobjectarray_discovery_probe.py`
  - `uobject_reflection_relationship_validation_probe.py`
  - `ffield_childproperties_candidate_probe.py`
- Run `python3 -m py_compile`, then `python3 .../ffield_childproperties_candidate_probe.py --self-test`, then the actual probe using the existing core and gzip.
- Preserve the complete report under `archive/reports/probes/` and push it to main using the already-working automatic Git workflow. The report must distinguish successful read/scan execution from semantic field-layout validation.


### CP13 source review correction (before execution)

- The probe was read back after a static source review.
- Latest source follow-up commit: `2b1a67a355e6bd62393e2e40631dd5f1cf848e76`.
- Latest source blob SHA: `6a6c7861df0815a320167fac29830f18447e0199`.
- The supplemental ClassWithin histogram now emits the complete distinct-name/type distributions, not only top entries.
- Linked-chain sampling now avoids treating duplicate head pointers owned by a different source object as that source's first FField node.
- This is a source-only correction; it has not been run or user-side py_compile/self-tested. Use immutable revision `2b1a67a355e6bd62393e2e40631dd5f1cf848e76` for the next run.


## CP13 results — +0x30 is a BaseChain lead, not FField (2026-12-20)

### Run and archival

- User ran CP13 from immutable revision `2b1a67a355e6bd62393e2e40631dd5f1cf848e76`.
- Python compile passed for all four sources; narrow/wide FName self-tests and reflection helper self-tests passed.
- Runtime probe completed: `PROBE_STATUS=COMPLETE`, `FFIELD_STATUS=CANDIDATE_VALIDATION`.
- Read-only counters: 153,809 reads, 153,809 successes, zero failures, 8,414,529 bytes returned. Core was not modified; no new capture, attach, live read, game write or IDA change.
- All source UObject groups and FUObjectItem reciprocal checks revalidated:
  - UCLASS 8,576/8,576
  - USCRIPTSTRUCT 8,956/8,956
  - UFUNCTION 23,141/23,141
  - total 40,673/40,673
- Full report archived at `archive/reports/probes/SilverPalace_FField_ChildProperties_Candidate_Probe_20261220_115550_70607.txt`.
  - Git blob: `9de1022af25f7c60c2128634fffbe5da99d73c66`
  - user SHA256: `7f0b43bc385589aa1289c5870d9c7b9fbfee9b5672170afb60056aff1abbf745`
  - size: 43,540 bytes.
- User push commit: `09d54400f4b36b79d987cc09d32484f2c6c3d12e`; tree readback succeeded, 268 entries, truncated=false, root exactly archive/ and j.txt, j.txt SHA unchanged.

### Critical correction to CP10/CP13 interpretation

- CP13 read the pointer at UStruct-like `+0x30` and interpreted the pointed-to memory as an FField head. This was wrong.
- The pointer array entries repeatedly equal addresses of known UObject records plus `0x30`, in base-to-derived order. Examples:
  - Actor array begins with `Object+0x30`, then `Actor+0x30`.
  - HUD array begins with `Object+0x30`, `Actor+0x30`, then `HUD+0x30`.
  - Other UClass examples show the same pattern.
- This is consistent with `UStruct::baseChainInheritance` / `FStructBaseChain`, not FField. A public UE layout model places `FStructBaseChain baseChainInheritance` at the UStruct prefix, followed by `SuperStruct`, `Children`, and `ChildProperties`. In the user's core, `SuperStruct +0x40` and `Children +0x48` are already independently validated. Therefore `+0x30` must be tracked as a BaseChain candidate and must no longer be treated as a field-list head.
- All CP13 counters called `FIELD_HEAD`, `FIELD_HEADER`, `FNAME_CANDIDATE`, and `FIELD_CHAIN` describe reads from this BaseChain array and are **not FField evidence**. The all-owner-mismatch chain result is expected under this misclassification. Preserve the raw CP13 report as evidence of the correction; do not rewrite it.
- Best next ChildProperties candidate is `UStruct +0x50` based on the validated +0x40/+0x48 members and the documented member ordering. **It remains unverified until read directly from the core.**
- For the next candidate validation, do not infer FField offsets from CP13. A commonly documented UE5 FField model includes a vtable word, ClassPrivate, FFieldVariant Owner, Next, NamePrivate and FlagsPrivate; the FFieldVariant layout differs before/after UE 5.3. Use these only as competing layouts and directly test:
  - whether the +0x50 target is a real non-UObject FField node;
  - whether its ClassPrivate points to a readable FFieldClass descriptor;
  - whether Owner resolves to the owning UClass/UScriptStruct/UFunction or a valid FField;
  - whether Next points to another compatible node;
  - whether a candidate FName slot decodes to plausible bounded names;
  - whether candidate flags are plausible small flag values.
- The exact UE minor version is still unresolved, so do not select the 5.3+ layout just by analogy. Run both plausible FFieldVariant layouts, keep raw bytes, and promote only the layout that validates across real examples.

### Other useful CP13 findings

- Corrected CDO relationship results:
  - 8,556 registry targets.
  - 8,535 ClassPrivate matches.
  - 8,546 names begin `Default__`.
  - 8,537 CDO Outer values equal their class Outer values.
  - all 8,556 CDO Outer targets resolve to Package objects.
- All 11 UFunction `Next` different-Outer targets are class type `LuaOverridesClass`; samples show `LUA_OVERRIDES_...` objects. These are a systematic special case, not random bad pointers. Preserve them as an explicit exception class.
- ClassWithin target name distribution is led by Object=8,235, ParticleSystem=116, SkeletalMeshComponent=103; remaining classes and packages are retained in the report.

### Next step

- CP14 should first validate BaseChain at `+0x30` and read `ChildProperties` at `+0x50` for all three selected groups.
- Only if +0x50 targets form valid FField nodes should CP14 inspect competing FField layouts and FFieldClass descriptors.
- Avoid another generic FField scan of +0x30. No core capture is needed.


## CP14 — UStruct BaseChain / ChildProperties validation probe prepared (2026-12-20)

### Source and dependencies

- Added `archive/source/tools/core_sdk_explorer/ustruct_childproperties_validation_probe.py`.
- Initial source commit: `f701b5bfd7e4a705159fc5a1c6badfb5a36624bc`.
- Follow-up commits for stronger SuperStruct sequence checks, bounded sample output, and a dedicated SPMapStatus sample:
  - `7f60b087c6c4d72a92ec72f13817d88ffa11faac`
  - `93b37b50569fd93cc6fa71a4be420952b70de62a`
  - `8b13b8e44dfdf112d80f7a429561f21cb83427ac`
- Latest source blob: `2baaf1dc62175827f23c89dff91f288f6d42b409`.
- Immutable revision including CP14 and all dependencies: `ac4f5d45a31c3e8f46f4b0884791370078b9861c`.
- Source length at readback: 34,357 bytes / 769 lines.
- Imports the existing CP1 CoreAddressSpace reader, GUObjectArray discovery helper, and CP10 registry loader / self-test. It reuses the already committed gzip dataset and existing core; no re-export.
- **Execution status: NOT RUN.** The source was committed and read back only. No successful py_compile, self-test, or user-side runtime output exists yet.

### CP14 validation plan

1. Revalidate exact existing core size and registry gzip size/SHA.
2. Revalidate embedded main image slide, GUObjectArray header/chunks, FName allocator state and known FName controls.
3. Revalidate all 40,673 UCLASS/USCRIPTSTRUCT/UFUNCTION source headers and reciprocal FUObjectItem entries.
4. Read the actual `FStructBaseChain` prefix at `UStruct +0x30`:
   - array pointer at relative +0x00;
   - signed `NumStructBasesInChainMinusOne` candidate at relative +0x08;
   - compare the array entries with the independently followed `SuperStruct` chain at absolute +0x40;
   - expect each chain entry to point at the matching UObject's BaseChain subobject (`UObject VA +0x30`), in base-to-derived order;
   - retain all unresolved, count, sequence and cycle exceptions in the report.
5. Read `ChildProperties` candidate at absolute `UStruct +0x50` for UClass, UScriptStruct and UFunction, and classify pointer statuses.
6. Only for file-backed `+0x50` heads, read bounded raw FField candidate windows and compare both layouts:
   - UE 5.3+ candidate: VTable +0x00, ClassPrivate +0x08, Owner +0x10, Next +0x18, FName +0x20, Flags +0x28.
   - pre-5.3 candidate: VTable +0x00, ClassPrivate +0x08, Owner +0x10, FFieldVariant tag at +0x18, Next +0x20, FName +0x28, Flags +0x30.
7. Test candidate FFieldClass descriptor names, FName validity, flags, Owner semantics and Next chains together; include `SPMapStatus` explicitly. Preserve raw bytes beside every candidate interpretation.
8. Keep the report labels `BaseChainLayoutValidated=NO`, `ChildPropertiesOffsetValidated=NO`, `FFieldLayoutValidated=NO`, `FPropertyLayoutValidated=NO` until the user-run data establishes them.

### Output and invariants

- Intended output: `/tmp/SilverPalace_UStruct_ChildProperties_Validation_<tag>.txt`.
- Read-only `mmap.ACCESS_READ` of the existing core.
- No new core capture, process attach, live memory read, game memory write, or IDA mutation.
- No inference of UE 5.3+ versus pre-5.3 from the unresolved build string scan. Both candidate layouts must be compared empirically.
- CP13's archived `+0x30` FField interpretation remains preserved unchanged as a false lead; CP14 correctly separates the BaseChain prefix from the `+0x50` ChildProperties candidate.


## CP14 user-run results — BaseChain confirmed; ChildProperties and FField layout strongly supported (2026-12-20)

### Run and archived evidence

- User ran the CP14 probe using the existing core and committed registry dataset. Python compilation completed without error; all CP14 self-tests passed, including narrow/wide FName decoding, BaseChain pointer normalization, ChildProperties constants, reflection dataset helpers, SuperStruct graph and cycle-detection tests.
- All selected source UObjects and reciprocal FUObjectItem entries passed again:
  - UCLASS 8,576/8,576;
  - USCRIPTSTRUCT 8,956/8,956;
  - UFUNCTION 23,141/23,141;
  - total 40,673/40,673.
- Runtime report: \`archive/reports/probes/SilverPalace_UStruct_ChildProperties_Validation_20261220_120847_75187.txt\`.
  - User-reported SHA-256: \`bcc007dd8f68070b147984e25cf6a1a36ab7bf01baaa1edd021548ed7b63745b\`.
  - Git blob at readback: \`e2033ed64e2825e0743253f76b1223648b440380\`.
  - 56,440 characters / 219 lines.
  - Report upload commit: \`b6ebf310a79252a23f6b6c34d181524202073ef9\`.
- Normalized terminal receipt committed separately at \`archive/reports/probes/SilverPalace_UStruct_ChildProperties_Validation_Terminal_Receipt_20261220_120847_75187.txt\`. It preserves the salient user-pasted console output and Git verification, but is explicitly not byte-identical full shell scrollback because the command body in the pasted message was elided as \`>....\`.
- User's successful final verification: report readback verified; \`PROBE_EXIT_STATUS=0\`; \`J_TXT_UNCHANGED=YES\`; recursive tree not truncated with 271 entries. At the verified pre-receipt commit the root had exactly \`archive/\` and \`j.txt\`; \`j.txt\` blob remained \`2539ded92b4f009a6e123df2ecd36fa98def0aa7\`.
- Read-only counters: 328,775 requests, 328,773 successes, 2 failures, 12,862,747 bytes. The two failed reads are retained as exceptions; do not silently report zero failures. CoreModified=NO, NewCoreCapture=NO, ProcessAttached=NO, LiveMemoryRead=NO, GameMemoryWritten=NO, IDAChanged=NO.

### +0x30 — FStructBaseChain layout now independently validated

- CP14 compared the actual array at the BaseChain prefix with a separately reconstructed \`SuperStruct\` chain at absolute \`+0x40\`. Every matched entry is the corresponding UObject VA adjusted by \`+0x30\`, in base-to-derived order.
- Exact sequence checks:
  - UCLASS: 8,546 / 8,548 readable arrays matched exactly; 2 were partial/unmapped.
  - USCRIPTSTRUCT: 8,950 / 8,950 matched.
  - UFUNCTION: 23,136 / 23,136 matched.
  - Total: 40,632 exact matches / 40,634 sources scanned.
- The report's \`BaseChainLayoutValidated=NO\` is a conservative static status flag, not the result of the sequence comparison. Direct core observations now strongly validate the FStructBaseChain prefix at \`UStruct +0x30\`: array pointer at relative \`+0x00\`, count-minus-one at relative \`+0x08\`, entries equal UObject VA \`+0x30\`. Preserve the two UClass partial cases as unresolved read/mapping exceptions.
- CP13's former FField interpretation of \`+0x30\` remains a documented false lead and must not be revived.

### +0x50 — ChildProperties and candidate FField layout

- The \`UStruct +0x50\` pointer was readable for 32,780 source objects:
  - UCLASS: 5,455 file-backed heads, 3,119 NULL, 2 unmapped.
  - USCRIPTSTRUCT: 7,392 file-backed heads, 1,564 NULL.
  - UFUNCTION: 19,933 file-backed heads, 3,208 NULL.
- The first-node samples at \`+0x50\` consistently look like non-UObject FField headers:
  - candidate vtable at \`+0x00\` and ClassPrivate/FFieldClass pointer at \`+0x08\` are file-backed for every sampled head;
  - candidate Name at \`+0x20\` decodes successfully for 5,454/5,455 UClass heads, 7,392/7,392 UScriptStruct heads and 19,933/19,933 UFunction heads;
  - candidate Next at \`+0x18\` is either NULL or file-backed for all but one UClass head;
  - candidate FFieldClass descriptor names at descriptor \`+0x00\` decode to plausible type names, including StructProperty, ObjectProperty, IntProperty, BoolProperty, FloatProperty, ArrayProperty, NameProperty, StrProperty and EnumProperty. The descriptor-name histogram is preserved in the raw report.
- Competing pre-5.3 layout B is strongly disfavored by direct bytes: candidate Next at \`+0x20\` is unmapped for 5,451 UClass, 7,391 UScriptStruct and 19,911 UFunction heads; candidate Name at \`+0x28\` decodes for only one UClass, one UScriptStruct and zero UFunction heads.
- Candidate layout A is therefore strongly supported by the observed core:
  - vtable \`+0x00\`;
  - FFieldClass \`+0x08\`;
  - Owner/FFieldVariant \`+0x10\`;
  - Next \`+0x18\`;
  - FName \`+0x20\`;
  - flags \`+0x28\`.
- Important validator correction: CP14 compared the raw Owner qword directly to the source UObject VA. It therefore reported \`OWNER_MATCH_SOURCE=0\`. However, each shown sample has Owner equal to the source VA plus one:
  - Actor: source \`0x78CE62C10\`, Owner \`0x78CE62C11\`;
  - SPMapStatus: source \`0x78B5A6C10\`, Owner \`0x78B5A6C11\`.
  - The low bit is a strong FFieldVariant tag candidate. Do not call it confirmed until the next probe checks the tag and masked pointer against every source head.
- The old report's \`owner_tag_byte\` sample column is misnamed: the source reads raw byte \`+0x18\), which is the first byte of candidate Next under layout A, not an independent Owner tag field. Use the Owner qword's low bit for the next test.
- For SPMapStatus: UClass VA \`0x78B5A6C10\`, ChildProperties head \`0x78922C290\), first candidate property name \`MapType\`. Preserve this as the most relevant project-specific anchor.
- The report retains \`ChildPropertiesOffsetValidated=NO\`, \`FFieldLayoutValidated=NO\`, and \`FPropertyLayoutValidated=NO\`. Do not rewrite the frozen report. The evidence supports +0x50 strongly, but a full normalized-owner/chain pass is the remaining promotion gate. FProperty-specific payload layout has not yet been investigated.

### CP15 — next focused validation

- Prepare a bounded read-only full-chain validator using the same existing core, registry dataset, CP1 reader and CP10 dataset helper. Do not recapture the core, rebuild the registry, attach to the game, read live memory, write game memory or mutate IDA.
- For all 32,780 file-backed \`+0x50\` heads, record raw Owner qword, low-bit/tag histogram, and test whether \`owner_raw & ~1\` equals the source UObject VA. Keep any nonmatching/tag-zero cases and their source names/bytes.
- Traverse candidate \`Next +0x18\` chains with cycle detection and a hard depth bound. For every node, validate vtable, FFieldClass pointer, FName at \`+0x20\), flags at \`+0x28\), and normalized Owner semantics. Keep a distinct count of valid nodes, NULL termination, unmapped pointers, cycles, owner mismatches and invalid names.
- Recheck FFieldClass descriptor \`+0x00\) FName candidates across every observed descriptor pointer and retain raw descriptor bytes. Do not promote solely from a plausible class-name histogram.
- Include SPMapStatus / MapType chain and representative Actor, UScriptStruct and UFunction owners. Explicitly report whether every child-property chain is owned by its source UObject after tag normalization.
- Only after this pass may \`ChildPropertiesOffsetValidated\` / \`FFieldLayoutValidated\` be promoted. Keep \`FPropertyLayoutValidated=NO\` until property-specific fields and subclass payloads are independently mapped.



## CP15 — full ChildProperties / FField chain validator prepared (not run) (2026-12-20)

### Source and static validation

- Added \`archive/source/tools/core_sdk_explorer/ffield_full_chain_validation_probe.py\`.
- Immutable source snapshot including this probe and all four dependencies: \`4473c89422e52eaa0e2eda2469b7a13e20c71c8c\`.
- Source blob: \`a7d8212da067a503290b2f38f96cb7b2656da1ae\`; 25,652 bytes / 603 lines.
- The source was read back from GitHub after the final hardening changes. Python AST parsing and \`compile(source, filename, "exec")\` both passed in the assistant's Python environment.
- **User-side \`py_compile\`, CP15 self-test and runtime scan have NOT been run.** Do not mark ChildProperties / FField layout confirmed based on the prepared source.
- CP15 imports the validated CP14 module and reuses the CP1 core reader, CP3 GUObjectArray helper and CP10 registry loader. It checks the existing core size and registry gzip SHA and does not create a core capture, attach to the game, read live memory, write game memory or mutate IDA.

### CP15 validation scope

- Reads ChildProperties at \`UStruct +0x50\) for the full selected UCLASS, USCRIPTSTRUCT and UFUNCTION groups.
- Traverses every file-backed head with a maximum depth of 2,048 and per-chain cycle detection.
- Tests the Owner low bit and \`owner_raw & ~1\`; checks whether the normalized owner is the originating UObject. Retains raw/tagged values and records mismatches rather than silently accepting them.
- For every reachable candidate FField, tests vtable, FFieldClass pointer and descriptor FName at descriptor \`+0x00\), field FName at \`+0x20\), Name number, flags at \`+0x28\), and Next at \`+0x18\).
- Records per-category owner-tag/normalized-owner distributions, class-name and field-name histograms, flag and Name-number histograms, chain lengths/termination/cycles, and bounded anomalies.
- Includes representative chain samples for UClass, UScriptStruct and UFunction, prioritizing SPMapStatus. Sample output preserves first-node raw bytes and FFieldClass descriptor raw bytes.
- A chain is considered fully validated only when it is nonempty, NULL-terminated, has file-backed vtables/descriptors, valid class and field names, and every node's tagged/masked Owner matches the source UObject. Unmapped heads, failed reads, cycles, owner mismatches and depth-limit cases keep the status partial.
- FProperty-specific payload layout remains outside CP15 and must remain \`FPropertyLayoutValidated=NO\`.

### Next user run

Download these five files from immutable revision \`4473c89422e52eaa0e2eda2469b7a13e20c71c8c\` into \`/tmp\`:
- \`core_address_space_probe.py\`
- \`guobjectarray_discovery_probe.py\`
- \`uobject_reflection_relationship_validation_probe.py\`
- \`ustruct_childproperties_validation_probe.py\`
- \`ffield_full_chain_validation_probe.py\`

Then run Python compilation for all five, \`ffield_full_chain_validation_probe.py --self-test\`, and the actual CP15 probe. Expected report path:
\`/tmp/SilverPalace_FField_Full_Chain_Validation_<tag>.txt\`.

Archive the user's full report and a separately labelled normalized terminal receipt under \`archive/reports/probes/\`; then append the observed counts, exceptions, and status to this worklog. Do not recapture or replace \`~/sp.multikey.core\` or regenerate the registry dataset.


## CP15 user-run results — FField layout A strongly confirmed; shared-owner exceptions isolated (2026-12-20)

### Run and archived evidence

- User ran CP15 from immutable source snapshot \`4473c89422e52eaa0e2eda2469b7a13e20c71c8c\`.
- Python compilation passed; all self-tests passed, including Owner low-bit tagging and masked-pointer normalization.
- Full user report: \`archive/reports/probes/SilverPalace_FField_Full_Chain_Validation_20261220_122450.txt\`.
  - User-reported SHA-256: \`c502c6a88a7080230b431ecb3561de5880f14f5921a6b19f5151c674bea2ff16\`.
  - Git blob: \`76c2ba7a9f849aea21cb3e86c488468c83f29d2f\`.
  - Size: 32,856 bytes.
- User terminal log: \`archive/reports/probes/SilverPalace_FField_Full_Chain_Validation_Terminal_20261220_122450.txt\`.
  - User-reported SHA-256: \`4d4d96ddf4f5a199077bb628ec7d73d81398a95fa8ff43863b80f73eefee2121\`.
  - Git blob: \`0eedd5e2a51349ae64fac666dd6616ddf2c5ccb2\`.
- User's upload commit: \`3caabdb2956c766a99510d37e6fac04a9364c3f2\`. Both files were read back by the user's terminal workflow.
- Probe status \`COMPLETE\`, exit status 0. Core read-only: 359,171 requests / 359,171 successes / zero failures; 11,934,875 bytes; no capture, process attach, live read, game write or IDA mutation.
- The terminal printed \`exit: too many arguments\` after the successful archival/tree block. The same terminal output explicitly reported \`PROBE_EXIT_STATUS=0\`, \`REPORT_READBACK=VERIFIED\`, \`TERMINAL_READBACK=VERIFIED\`, \`TREE_TRUNCATED=NO\`, 275 tree entries and \`J_TXT_UNCHANGED=YES\`; the trailing shell diagnostic is after those successful checks.

### Directly observed FField layout evidence

- CP15 traversed all 32,780 file-backed candidate ChildProperties heads and read 132,414 candidate field nodes.
- Every visited node had a file-backed vtable candidate, file-backed FFieldClass pointer, decodable FFieldClass name, and a 32-bit flags word.
- Field FName decoded for 132,413 / 132,414 nodes. One UClass candidate node produced \`BLOCK_OUT_OF_RANGE\`.
- FieldClass descriptors decoded across 32 distinct descriptor pointers. Histograms contain plausible Unreal property classes, including ObjectProperty, StructProperty, BoolProperty, FloatProperty, ArrayProperty, IntProperty, EnumProperty, MapProperty, MulticastInlineDelegateProperty, NameProperty, StrProperty and others.
- All 32,780 chains were traversable without cycles or read errors. 32,779 terminate at NULL. One UClass candidate chain is not a valid complete FField chain; inspect it separately below. Thus do not state that all 32,780 chains are fully NULL-terminated.
- The alternative pre-5.3 offset arrangement remains strongly disfavored by CP14 raw bytes; CP15's direct chain evidence reinforces candidate A:
  - vtable \`+0x00\`;
  - FFieldClass \`+0x08\`;
  - tagged Owner/FFieldVariant \`+0x10\`;
  - Next \`+0x18\`;
  - FName pair \`+0x20\`;
  - flags \`+0x28\`.
- Low-bit Owner tag:
  - UCLASS: 39,102 / 39,103 nodes have tag 1 and normalized Owner equal to the source object.
  - USCRIPTSTRUCT: 40,115 / 40,115.
  - UFUNCTION: tag 1 on 53,196 / 53,196, but normalized Owner matches that particular source function on 53,057 / 53,196.
  - Total masked Owner matches: 132,274 / 132,414. There are 140 mismatching nodes: one UClass candidate node and 139 UFunction nodes. Keep these exceptions explicit.
- Chain-level source-owner matches:
  - UCLASS 5,454 / 5,455;
  - USCRIPTSTRUCT 7,392 / 7,392;
  - UFUNCTION 19,880 / 19,933.
- Report totals \`DUPLICATE_HEADS={'UFUNCTION': 53}\`. This is numerically equal to the 53 UFunction chains whose Owner is not that chain's source. It strongly suggests shared/reused ChildProperties heads or a systematic Owner alias, but the report does not yet include a per-head mapping that proves the relationship. Do not silently normalize these mismatches as valid.
- One CP15 reporting-counter bug: the code increments \`HEAD_FILE_BACKED\` once through the generic \`HEAD_<status>\` key and a second time explicitly, so the HEADS summary shows 10,910 / 14,784 / 39,866 rather than the actual 5,455 / 7,392 / 19,933 unique file-backed heads. The per-chain \`CHAINS\` counts and total 32,780 are the correct unique-head counts. CP16 should fix the duplicate increment or clearly emit corrected counts.
- \`ChildPropertiesOffsetValidated=NO\`, \`FFieldLayoutValidated=NO\`, and \`FPropertyLayoutValidated=NO\` remain conservative in the raw report. The global validation gate remains closed until owner/head exceptions are classified.

### Project-specific anchor — SPMapStatus

- Source UClass: \`0x78B5A6C10\`; head: \`0x78922C290\`.
- First field \`MapType\`; complete NULL-terminated chain of 15 fields:
  \`MapType\`, \`ScaleMin\`, \`ScaleMax\`, \`Alpha\`, \`Offset\`, \`MapImageOriginSize\`, \`MapCenterPosInWorld\`, \`PixelSizeRate\`, \`ScaleValue\`, \`MaxOffset\`, \`MinOffset\`, \`MapWidgetSize\`, \`MapSizeInWorld\`, \`DuctMapPosList\`, \`DuctMapDirList\`.
- All 15 names and their FieldClass classifications decode; every field's tagged/masked Owner equals the SPMapStatus UClass. This is a strong project-specific confirmation that the +0x50 list is the relevant ChildProperties chain.

### Two exception families requiring CP16

1. **One UClass false candidate.**
   - Source name \`Default__EnvQueryGenerator_ActorsOfClass\`, source VA \`0x788A1AC10\`.
   - Its +0x50 candidate head is \`0x78CE62C10\), which is the known \`Actor\` UClass UObject address, not a separately allocated FField node.
   - CP15 therefore read an UObject header as if it were an FField header: Owner tag is zero, normalized Owner is \`0x78C3EA410\), one FName decode is out of range, and the chain does not terminate correctly.
   - Likely a source-group classification false positive (e.g. a Default__ object included in the UCLASS group), but inspect its registry class metadata, Outer, and the head object's registry row before confirming. Exclude only after the classification rule is evidenced; do not edit the historical report.
2. **53 UFunction source-owner mismatches.**
   - All 53 chains have tag 1, all nodes have readable vtable/ClassPrivate/descriptor/name/flags, and the chains terminate cleanly at NULL.
   - 139 nodes normalize to other registry UObject addresses rather than their per-source UFunction VA.
   - The report counted 53 duplicate UFunction head references. This exact numerical match is a lead, not yet proof that those 53 chains are shared with the object identified by Owner.
   - CP16 should build \`head VA -> every source record\` mapping; for every repeated head report all source names/VAs/class types/Outers and compare the normalized Owner with every source VA in that same group. Resolve every normalized Owner through the committed registry and print owner name/class type/Outer, plus its class object's name.
   - Also report whether each discrepant head itself resolves to a UObject registry entry. Distinguish shared-head aliasing from an invalid field list.

### Next step — CP16 focused owner/head ownership audit

- Reuse the same existing core and committed registry, read-only. No new capture, attach, live read, game write, IDA mutation or registry re-export.
- Audit UCLASS selection for Default__ names and classify the exceptional source via its registry \`class_type\`, class object, and Outer.
- Build a complete source/head reverse index for all three categories; emit every duplicate head group and the first-node tagged/masked Owner.
- Resolve all 53 UFunction mismatch Owner pointers against the registry; compare each Owner with the source set of its head group and the source Outer/class metadata.
- Keep the 53 chains' well-formed FField bytes and NULL termination separate from the unresolved per-source Owner semantics.
- Correct the duplicated \`HEAD_FILE_BACKED\` counter in the diagnostic output. Do not promote \`ChildPropertiesOffsetValidated\` / \`FFieldLayoutValidated\` until the one UClass false candidate and the shared UFunction Owner relationship are explicitly classified.
- Keep \`FPropertyLayoutValidated=NO\`; the payload offsets of concrete property subclasses have not yet been mapped.


## CP16 — Owner / duplicate-head alias audit probe prepared (not run) (2026-12-20)

### Source and immutable snapshot

- Added \`archive/source/tools/core_sdk_explorer/ffield_owner_head_alias_audit_probe.py\`.
- Latest immutable snapshot: \`1c74bc2b25f91441a019d1dcd89cf00d032f8a9a\`.
- Latest source blob: \`9f1b0936f2995d19a7a5f791e7e957f8d1942476\`; 14,960 bytes / 343 lines.
- The source was read back from GitHub after a follow-up correction ensuring that **all** UFunction heads are checked for non-self Owner, not just duplicate heads. Duplicate heads are separately labelled.
- **User-side py_compile, self-test and runtime have NOT been run.** Do not treat CP16 as evidence yet.
- The assistant container could not download raw.githubusercontent.com (DNS unavailable), so no local Python compilation is claimed. The user's macOS run must establish compile/self-test status.
- CP16 reuses CP15's read-only core initialization, CP14's source/category and registry checks, and existing CP1/CP3/CP10 dependencies. No new core capture, registry export, process attach, live read, game write or IDA mutation.

### CP16 audit plan

- Rebuild the correct unique +0x50 head counts (without CP15's duplicate counter increment) and map every \`(category, head VA)\` to **all** source UObject records that reference it.
- Report all duplicate groups with source names, VAs, class types and Outers. For each duplicate group, decode the first FField's tagged/masked Owner and explicitly test whether that Owner is one of the source UObjects in the same group.
- Traverse each duplicate head once with cycle/depth protection; collect its field names, FieldClass histogram, Owner pointer histogram and termination reason. This tests whether repeated UFunction heads are genuine shared lists with a single canonical Owner.
- Resolve Owner targets through the existing full UObject registry and include the target object's name, class type, class object name, Outer name and registry index.
- Examine every UFunction head for a non-self first-node Owner, including unique heads, so the 53↔53 numerical coincidence is tested rather than assumed.
- Audit UClass sources whose name starts \`Default__\`, report their class-type histograms and count their head statuses. Any head that is itself a registry UObject is printed with source and head metadata. This will determine whether the CP15 \`Default__EnvQueryGenerator_ActorsOfClass\` case was a source-category false positive.
- Report the full registry/read counters and read-only invariants.
- Intended output: \`/tmp/SilverPalace_FField_Owner_Head_Alias_Audit_<tag>.txt\`.

### Next user run

Download these six files from immutable revision \`1c74bc2b25f91441a019d1dcd89cf00d032f8a9a\`:
- \`core_address_space_probe.py\`
- \`guobjectarray_discovery_probe.py\`
- \`uobject_reflection_relationship_validation_probe.py\`
- \`ustruct_childproperties_validation_probe.py\`
- \`ffield_full_chain_validation_probe.py\`
- \`ffield_owner_head_alias_audit_probe.py\`

Run \`python3 -m py_compile\` on all six, then \`ffield_owner_head_alias_audit_probe.py --self-test\), then the actual read-only audit. Archive the full report and a separately labelled terminal receipt under \`archive/reports/probes/\`; update this worklog with owner/head mappings and explicit exceptions before deciding whether the CP15 exceptions can be classified as legitimate aliases.


## CP16 — Owner aliases and the false UClass head classified; common FField header promoted (2026-12-20)

### User-run execution and preserved evidence

- The user ran CP16 from immutable source revision 1c74bc2b25f91441a019d1dcd89cf00d032f8a9a. All six Python sources compiled successfully; OWNER_TAG_NORMALIZATION_SELF_TEST, REGISTRY_METADATA_LOOKUP_SELF_TEST and CP16_SELF_TEST passed.
- Full report: archive/reports/probes/SilverPalace_FField_Owner_Head_Alias_Audit_20261220_123507.txt; 129,995 bytes; user-reported SHA-256 6ce4d355768ec14a9c53ccf80c3246c5e7823af7469f40c954eb0668eac449ab; Git blob 51b7d65d3d9cbf4bd0f17e65e72d1ad7c5a53ca3.
- Terminal log: archive/reports/probes/SilverPalace_FField_Owner_Head_Alias_Audit_Terminal_20261220_123507.txt; user-reported SHA-256 e2d9cfaa9ac2c2a275f7ba29d8f033d83cd186dfa44b188b16bc0a898f084351; Git blob e910ae1206c0fe9344ea56f1f85770b4ee1024fc.
- Archive commit: 6c2513e445c73b221919f003b1aeb985b8ad611f. User-side report and terminal readbacks were verified; recursive tree was not truncated (278 entries); root layout was verified; j.txt remained blob 2539ded92b4f009a6e123df2ecd36fa98def0aa7.
- Runtime report: PROBE_STATUS=COMPLETE, exit 0; 159,463/159,463 reads successful, zero read failures, 5,655,574 bytes returned. Core was the existing 11,733,532,672-byte file; registry gzip SHA and size matched; no capture, process attach, live read, game write or IDA mutation.

### The 53 UFunction Owner mismatches are legitimate shared-head aliases

- Correct unique file-backed head counts:
  - UCLASS: 5,455 unique heads, no duplicate address.
  - USCRIPTSTRUCT: 7,392 unique heads, no duplicate address.
  - UFUNCTION: 19,880 unique heads, 53 duplicate head addresses and 53 repeated references.
- All 53 duplicate UFunction head groups have two source records: a normal Function and a corresponding LuaFunction with the same reflected function name. Both point to the same ChildProperties head.
- For every duplicate group, the normalized tagged Owner resolves to the normal Function source in that same group: OWNER_IS_ONE_OF_HEAD_SOURCES=53/53. Each shared chain is well-formed and NULL-terminated; CP16 read 139 nodes across the 53 unique duplicate chains, with no cycle or read failure.
- The all-UFunction non-self-Owner audit found exactly 53 source references on 53 heads; every one is a duplicate head, and every normalized Owner belongs to that head's source group. No unexplained unique-head Owner mismatch remains.
- Interpretation: the LuaFunction reflection object reuses the normal Function object's property chain. CP15's 139 UFunction Owner mismatches are therefore alias references to a canonical Function owner, not malformed FField nodes. Do not count the shared chain twice in future exports.

### The single UClass-category false head is a CDO, not an FField

- Source object: Default__EnvQueryGenerator_ActorsOfClass at 0x788A1AC10; its ClassPrivate target is named EnvQueryGenerator_ActorsOfClass and its Outer is /Script/AIModule (Package).
- Its candidate ChildProperties pointer is 0x78CE62C10, which independently resolves in the UObject registry as the Actor UClass object (ClassPrivate class name Class, Outer /Script/Engine).
- Thus the source is a Default__ object/instance that entered the selected UClass-category source set; the pointer at +0x50 is itself a UObject, not an FField head. Exclude this one row from FField traversal and retain it as a classified selection exception. Do not reinterpret the Actor UObject header as FField bytes.

### Combined CP15/CP16 assessment

- UStruct +0x50 is validated as the ChildProperties head for this captured core snapshot. The CP15 complete-chain evidence is now explainable: the 53 duplicated UFunction references share 53 canonical chains, while the sole UClass exception is the registry UObject described above.
- The common FField header layout is validated for the real field chains in this snapshot: vtable +0x00; FFieldClass pointer +0x08; tagged FFieldVariant Owner +0x10; Next +0x18; FName pair +0x20; 32-bit flags candidate +0x28. The observed UObject-owner tag is low bit 1; normalize by clearing that bit before registry/source matching. For a shared Function/LuaFunction list, Owner points to the canonical normal Function.
- CP15 traversed 132,414 per-source node references. Deduplicating the 139 nodes visited again through the LuaFunction aliases and excluding the one UObject false head yields 132,274 distinct valid FField nodes for this snapshot. This is a derived unique-node count, not a separately printed CP16 counter.
- SPMapStatus remains the project-specific anchor: 15 fields from MapType through DuctMapDirList, all names and FieldClass types decoded, all Owner values resolve to SPMapStatus, and the chain terminates at NULL.
- The historical CP15/CP16 reports keep their conservative source flags and are not rewritten. This worklog records the combined analyst assessment: ChildProperties and the common FField header are validated for the captured 1.0.0.31 core. This does not establish FProperty payload member offsets or generalize addresses/values to later game builds.
- FPropertyLayoutValidated remains NO. Property-specific common members and subclass payloads (Bool, Enum, Object, Struct, Array, Map, Set, etc.) have not yet been mapped.

## CP17 — bounded FProperty payload sample probe prepared (not run)

### Source and validation

- Added archive/source/tools/core_sdk_explorer/ffield_property_payload_probe.py.
- Source commit: 9a9219bdda452f9883bfc8ba9fcb4330a868fc50.
- Git blob: 95c86ab8b165ca55fc8b487bae8ac9e1ed225465; 13,482 bytes / 347 lines.
- Assistant-container python3 -m py_compile passed. GitHub source readback returned the same blob SHA. User-side compile, self-test and runtime have NOT been run.
- CP17 imports CP15 and therefore reuses CP14/CP10/CP3/CP1 validation. It opens only the existing core read-only and requires the committed registry identity. It revalidates the selected UObject registry entries before scanning.
- The probe collects unique ChildProperties heads, skips any candidate head that is itself a registry UObject (the CP16-classified CDO case), and deduplicates the 53 shared UFunction heads before traversing their lists. It reports source-group Owner consistency rather than treating LuaFunction aliases as malformed chains.
- It captures every field in the SPMapStatus 15-field chain, plus up to four examples per FFieldClass name from distinct canonical owners across the remaining chains. For each selected node it reads only the 0x60 bytes immediately following the validated 0x30-byte FField header (field+0x30 through field+0x8F).
- Extension bytes are deliberately emitted as raw hex, little-endian dword/qword views, and pointer-shaped qword classifications. No generic Unreal member names/offsets are assumed; the output explicitly warns that field allocation extents are not established. Therefore this is a data-capture/discovery pass, not an FProperty layout validator.
- Output: /tmp/SilverPalace_FProperty_Payload_Probe_<tag>.txt. FPropertyLayoutValidated remains NO.

### Next user run

Download these six files from immutable revision 9a9219bdda452f9883bfc8ba9fcb4330a868fc50:
- core_address_space_probe.py
- guobjectarray_discovery_probe.py
- uobject_reflection_relationship_validation_probe.py
- ustruct_childproperties_validation_probe.py
- ffield_full_chain_validation_probe.py
- ffield_property_payload_probe.py

Run python3 -m py_compile on all six, then ffield_property_payload_probe.py --self-test, then the actual read-only probe. Preserve the resulting full report and a separately labelled terminal receipt under archive/reports/probes/, read them back from main, and verify root layout, unchanged j.txt, and a complete non-truncated recursive tree.



## CP17 — first FProperty payload sample pass completed (2026-12-20)

### User-run execution and archived evidence

- The user ran \`ffield_property_payload_probe.py\` from immutable revision \`9a9219bdda452f9883bfc8ba9fcb4330a868fc50\`. All six dependencies compiled and the CP17 self-tests passed; the read-only payload probe completed with exit 0.
- Full raw report: \`archive/reports/probes/SilverPalace_FProperty_Payload_Probe_20261220_124735.txt\`; 211,387 bytes; SHA-256 \`551893cfe11617d2d3f3265d85183bf46e286539e7504acc6429789f3eb0ce35\`; Git blob \`c234cf7db37e13f4d8be819617b3b95996ba80be\`.
- Terminal receipt: \`archive/reports/probes/SilverPalace_FProperty_Payload_Probe_Terminal_20261220_124735.txt\`; user-reported SHA-256 \`12c937d85cba6bda4c357ff12c8259cdfa6ff0cd5331e2ad08af0c5f31a09321\`. Both files were read back from main.
- Archive commit: \`45ad9be7ddc2bc7ea7e731e5fb33ca4962c23ffc\`.
- Existing core and registry identities matched. Probe read 391,895/391,895 requests successfully, zero failures, 13,512,315 bytes. It traversed 32,726 valid property chains and 132,274 distinct FField nodes; one registry-UObject false head was skipped. All chains reached NULL. It emitted 139 raw payload samples covering 31 FFieldClass names, including all 15 SPMapStatus fields. No capture, attach, live read, game write or IDA mutation.

### Build-specific FProperty layout candidates from CP17

The extension bytes begin immediately after the validated 0x30-byte FField header. The following are candidates, not yet promoted final member names:

- \`+0x30\` dword: strongly correlates with the property's value storage size. Examples in independent classes include IntProperty=4, DoubleProperty=8, StructProperty=16, ArrayProperty=16, MapProperty=80, SetProperty=80, OptionalProperty=32 and LazyObjectProperty=24. Candidate: \`ElementSize\`.
- \`+0x38\` qword: varies with property flags and is shared across the same concrete properties as a coherent 64-bit value. Candidate: \`PropertyFlags\`.
- \`+0x44\` signed dword: in SPMapStatus, the values for the 15 fields are exactly 40, 48, 56, 64, 72, 88, 104, 120, 128, 136, 152, 168, 184, 200 and 216. These offsets are consistent with the declared types and element sizes, including alignment gaps. Candidate: \`Offset_Internal\`.
- \`+0x48\` qword: for SPMapStatus, each value points to the next property node in the same list (MapType → ScaleMin → ... → DuctMapPosList → DuctMapDirList → NULL). Candidate property-link pointer; compare it exhaustively with the FField \`Next +0x18\` link before naming it.
- \`+0x34\` dword and \`+0x40\` dword were zero throughout the 15 SPMapStatus examples and should remain unnamed pending broader histograms. Do not assume ArrayDim or replication metadata offsets from a generic engine layout.

### Subclass-specific pointer leads

- \`StructProperty +0x70\` resolved to a registry UObject in all 11 captured samples.
- \`ObjectProperty +0x70\` resolved to a registry UObject in all four samples.
- \`ByteProperty +0x70\` and \`EnumProperty +0x78\` each resolved to registry UObjects in all four samples of their respective classes.
- \`ClassProperty +0x70/+0x78\` and delegate property \`+0x70\` also produced registry UObject targets in the captured samples.
- \`ArrayProperty +0x78\`, \`MapProperty +0x70/+0x78\`, \`SetProperty +0x70\), and \`OptionalProperty +0x70\) produced file-backed non-registry pointer candidates. These may reference nested FFields; they have not yet been dereferenced/validated.
- All payload reads were limited to 0x60 bytes after each sampled FField header. The probe explicitly warns that object allocation extents are not known; some bytes could belong to adjacent allocations. Cross-sample consistency is strong evidence for further validation, not proof by itself.

### Current state

- \`ChildProperties\` and the common FField header remain validated for the existing 1.0.0.31 core.
- CP17 is a discovery/capture pass only: \`FPropertyLayoutValidated=NO\`.
- Important repository chronology: CP17 archive commit \`45ad9be...\` verified the historical \`j.txt\` blob \`2539ded92b4f009a6e123df2ecd36fa98def0aa7\`. After that, a separate user-authored commit \`51c60942ded5e03602c881ee8f6ccbadd4f8d204\` titled \`Update j.txt\` changed the root file to blob \`70311b15082063398da7535b36c4591f872ec126\` (219,416 bytes). Current main still has exactly \`archive/\` and \`j.txt\`, and its recursive tree is complete (281 entries, not truncated). Do not revert or alter this user-authored j.txt update; use the current blob as the new baseline for future repository checks.

### Next step

- CP18 will test the common-field candidates across every one of the 132,274 distinct FField nodes, compare \`+0x48\` with \`Next +0x18\`, histogram \`+0x30/+0x34/+0x38/+0x40/+0x44\`, and classify property-class-specific pointer slots against the complete UObject registry.
- It will dereference only bounded nested-property candidates (Array/Map/Set/Optional) and candidate UObject metadata links (Struct/Object/Enum/Class/delegate families), retaining all unresolved and non-file-backed outcomes. It will continue to leave FProperty member names/layout as candidates until cross-category validation supports promotion.


## CP18 — exhaustive FProperty common/subclass candidate validation probe prepared; first run failed before chain traversal

### Source

- Added \`archive/source/tools/core_sdk_explorer/ffield_property_layout_candidate_validation_probe.py\`.
- Latest immutable source commit: \`fe507aece2b9108a9830c3e029d3e442773e903b\`.
- Source blob: \`290bd39ebaf40b61646680a6f24f4b189458f491\`.
- The source was read back from main after a correction to its extension-decoder self-test. The self-test's expected qword at extension-relative +0x18 (absolute FField +0x48) is now the little-endian value formed by bytes 24..31 of the synthetic 0x60-byte buffer.
- Assistant-side Python compilation was not run in this environment. User-side \`py_compile\`, \`--self-test\` and runtime remain NOT RUN.

### Scope

- Reuses CP15/CP14/CP10/CP3/CP1 read-only initialization and the committed registry; it does not depend on a new core or a new registry export.
- Enumerates every unique ChildProperties head across UCLASS, USCRIPTSTRUCT and UFUNCTION, skips the single CP16-classified UObject-valued false head, and deduplicates the 53 shared Function/LuaFunction heads.
- Traverses every reachable distinct FField node and reads exactly 0x60 bytes beginning at FField +0x30, preserving class-specific histograms for dword +0x30, dword +0x34, qword +0x38, dword +0x40, signed dword +0x44 and candidate link +0x48.
- Compares the +0x48 pointer candidate with the already validated FField Next pointer at +0x18 across the full population.
- Classifies qword pointer candidates +0x48 through +0x88 for each FFieldClass, counts UObject registry targets by registry class/name, and validates bounded samples of possible nested FFields under ArrayProperty, MapProperty, SetProperty and OptionalProperty.
- Captures bounded per-class examples and detailed outcomes for unresolved, NULL, unmapped, duplicate, non-UObject and invalid nested-FField targets.
- Output: \`/tmp/SilverPalace_FProperty_Layout_Candidate_Validation_<tag>.txt\`.
- All candidate offsets remain explicitly provisional; \`FPropertyLayoutValidated=NO\`. The 0x60-byte read may include neighboring allocation data because per-FField allocation extents are not yet known.

### Exact next run

Download these six sources from immutable revision \`fe507aece2b9108a9830c3e029d3e442773e903b\`:
- \`core_address_space_probe.py\`
- \`guobjectarray_discovery_probe.py\`
- \`uobject_reflection_relationship_validation_probe.py\`
- \`ustruct_childproperties_validation_probe.py\`
- \`ffield_full_chain_validation_probe.py\`
- \`ffield_property_layout_candidate_validation_probe.py\`

Run \`python3 -m py_compile\` on all six, then \`ffield_property_layout_candidate_validation_probe.py --self-test\`, then the actual read-only probe. The latest known \`j.txt\` baseline at preparation time is blob \`70311b15082063398da7535b36c4591f872ec126\` (the user-updated file); preserve it unchanged during report archival. Verify the current root layout and non-truncated tree after the user's report is archived.

### CP18 first user execution — accumulator TypeError (2026-12-20)

- User ran the six-source CP18 stack from the prepared immutable revision. All six files compiled; the common-extension decoder, Owner tag/normalization, FName decoders, BaseChain, ChildProperties, CP14, CP15 and CP18 self-tests all passed.
- The existing core and committed registry identities matched: core 11,733,532,672 bytes; registry 61,276,873 bytes with SHA-256 `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`. All 40,673 selected UCLASS/USCRIPTSTRUCT/UFUNCTION source objects passed reciprocal UObject/FUObjectItem validation.
- Head enumeration completed: 32,780 file-backed, 7,891 NULL and 2 unmapped candidate heads; unique heads were UCLASS 5,455, USCRIPTSTRUCT 7,392 and UFUNCTION 19,880 (19,933 source references).
- The actual scan then failed immediately at the first histogram update: the per-class VALUE_0X30 histogram update raised `TypeError: int object is not subscriptable`.
- Root cause confirmed from source: per_class was initialized as `defaultdict(collections.Counter)`. Its missing VALUE_0X30 key therefore returned integer zero, but CP18 subsequently treated it as a nested histogram Counter. This is a CP18 accumulator-initialization bug, not evidence of malformed core data.
- The failure occurred before the FField chain traversal loop had processed any field. No property histograms, pointer-slot classifications, nested FField checks, full-chain counts, or payload conclusions were produced. `FPropertyLayoutValidated=NO` remains unchanged; no CP18 FProperty layout conclusion is accepted.
- The terminal excerpt is archived at `archive/reports/probes/SilverPalace_FProperty_Layout_Candidate_Validation_Terminal_Excerpt_20261220_130125.txt`. It is a normalized transcription of the pasted output, not byte-identical terminal capture; login/home identifiers were redacted. The full report referenced under `/tmp/` was not included in the pasted output and is not claimed to be archived.
- The user output confirms read-only operation: no core modification/new capture, process attachment, live-memory read, game-memory write or IDA change. The exception report path was `/tmp/SilverPalace_FProperty_Layout_Candidate_Validation_20261220_130125.txt`.
- Corrected source changes the per-class accumulator to a `defaultdict(int)` for scalar statistics with explicitly nested `collections.Counter` objects for histogram keys. A new self-test exercises both scalar and nested-counter updates. This fixes the observed Python exception without changing probe read addresses, scan scope, or read-only behavior.
- Corrected source blob: `b9a1fe2df393d12190e90522a1e9226dc0aebb86`.
- Runtime has NOT yet been re-run with this correction. The next step is to download the corrected source from its immutable commit, compile/self-test, and rerun CP18 on the same existing core/registry.

### CP18 second attempt — terminal paste contains only clipped command tail (execution unverified)

- The user supplied a terminal fragment beginning with a clipped continuation of a `git hash-object` check and ending with `[Процесс завершен]`. The pasted text contains no actual `COMPILE_STATUS`, self-test output, report path, or `PROBE_EXIT_STATUS` result.
- The fragment shows an incorrect expected Git blob for `ffield_full_chain_validation_probe.py`. The correct blob at immutable commit `eb47c8a5ddc4d8884ae765f6b5d68ead06f5b2c3` is `a7d8212da067a503290b2f38f96cb7b2656da1ae`. The other exact source blobs are: CP1 `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`; CP3 `4bb17b8beb7ac35745a1a78aff1e6d4628077838`; CP10 `183eff7e3d98f88ed36b8a88d598b4f7a3437ce6`; CP14 `2baaf1dc62175827f23c89dff91f288f6d42b409`; corrected CP18 `b9a1fe2df393d12190e90522a1e9226dc0aebb86`.
- The terminal fragment is preserved in `archive/reports/probes/SilverPalace_FProperty_Layout_Candidate_Validation_Second_Attempt_Terminal_Fragment_20261220_140122.txt`. It is a transcription of the visible fragment, not a byte-identical complete shell log.
- Execution status remains UNVERIFIED. Do not mark the corrected CP18 source as compiled, self-tested, or runtime-completed based on this fragment. The prior CP18 runtime failure and the code correction remain as previously documented.
- To retry, use the exact six blob checks above and a fresh `SP_REPORT_TAG` so the result report cannot collide with the earlier failed run.

## CP18 — exhaustive FProperty common/subclass candidate validation completed (2026-12-20)

### User-run verification and archived evidence

- The user reran the corrected CP18 from immutable source revision `eb47c8a5ddc4d8884ae765f6b5d68ead06f5b2c3`; the terminal explicitly reports `SOURCE_HASHES=VERIFIED`. All six source blob identities matched: CP1 `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`; CP3 `4bb17b8beb7ac35745a1a78aff1e6d4628077838`; CP10 `183eff7e3d98f88ed36b8a88d598b4f7a3437ce6`; CP14 `2baaf1dc62175827f23c89dff91f288f6d42b409`; CP15 `a7d8212da067a503290b2f38f96cb7b2656da1ae`; corrected CP18 `b9a1fe2df393d12190e90522a1e9226dc0aebb86`.
- All six Python sources compiled (`COMPILE_STATUS=0`). The decoder, new per-class histogram accumulator, Owner tag/normalization, FName decoders, BaseChain, ChildProperties, CP14, CP15 and CP18 self-tests all passed.
- Existing core identity matched: `~/sp.multikey.core`, 11,733,532,672 bytes. Existing registry matched: 61,276,873 bytes, SHA-256 `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`. The selected UObject rows passed reciprocal validation: UCLASS 8,576/8,576; USCRIPTSTRUCT 8,956/8,956; UFUNCTION 23,141/23,141; total 40,673.
- ChildProperties head census: 32,780 file-backed, 7,891 NULL and 2 unmapped candidate heads; unique heads UCLASS 5,455, USCRIPTSTRUCT 7,392, UFUNCTION 19,880 (19,933 source references). The classified UObject false head was skipped.
- Runtime completed successfully: `PROBE_STATUS=COMPLETE`, `PROBE_EXIT_STATUS=0`; 524,449 reads / 524,449 successes / zero failures; 26,212,673 bytes returned. It traversed 32,726 NULL-terminated chains and read all 132,274 distinct FField nodes plus their 0x60-byte extensions. 31 FFieldClass names were represented. No capture, process attach, live read, game write or IDA mutation.
- Full report: `archive/reports/probes/SilverPalace_FProperty_Layout_Candidate_Validation_20261220_131755.txt`; user-reported size 215,610 bytes and SHA-256 `432468988bf3f77acea05ee6690bfe72d4f8bba22762b45ece081a81af9b9c16`. It was extracted from the report body embedded in the user's `j.txt`; extraction contains 543 lines / 215610 characters. The report's reported byte length is 215610.
- Full terminal text is separately archived at `archive/reports/probes/SilverPalace_FProperty_Layout_Candidate_Validation_Terminal_20261220_131755.txt`. It is an exact copy of the current root `j.txt` text; both source and archived blob use the same Git blob SHA `e2200a68232439d0f1f0cf42977b8fff59f6edf8`. The standalone extracted report has a separate blob identity recorded by this commit.
- The user-owned root `j.txt` was preserved unchanged at blob `e2200a68232439d0f1f0cf42977b8fff59f6edf8`; do not overwrite it. The recursive tree was complete before change, and root contained exactly `archive/` and `j.txt`.

### CP18 results — build-specific evidence

#### Common payload candidates

- `FField +0x30` is a strong `ElementSize` candidate. It exactly matches the expected storage width across the observed primitive property classes: Bool/Byte/Int8 = 1; Int16/UInt16 = 2; Int/UInt32/Float = 4; Double/Int64/UInt64/Name/Object/WeakObject = 8. ArrayProperty is 16 for 7,033 nodes; MapProperty and SetProperty are 80 for 1,690 and 336 nodes respectively; SoftObjectProperty and SoftClassProperty are 40; LazyObjectProperty is 24; FieldPathProperty is 32. EnumProperty values vary with the underlying width (reported histogram: 1=4,603; 2=11; 4=243; 8=1). StructProperty has variable sizes; its 12 most common reported values include 24 (5,916), 16 (5,539), 48 (3,080), 32 (2,495), 40 (1,977), 8 (1,868), 96 (1,265), 4 (837), 12 (804), 72 (714), 56 (665), 128 (359). OptionalProperty has variable sizes. These correlations strongly support, but do not by themselves fully prove, the `ElementSize` interpretation.
- `FField +0x34` decoded as zero for all 132,274 nodes. `FField +0x40` also decoded as zero for all 132,274 nodes. Both remain unknown/reserved candidates; do not assign ArrayDim or replication names.
- `FField +0x38` is a varying 64-bit word with coherent per-class distributions (including zero for some StructProperty records); `PropertyFlags` remains a candidate only. No individual `CPF_*` bit mapping was validated by CP18.
- `FField +0x44` is always non-negative across the 132,274 nodes; per-class offsets range from zero to a global maximum of 448,376. The 15 SPMapStatus offsets previously recorded in CP17 remain an exact anchor. This strongly supports `Offset_Internal`, but independent validation against each owning UStruct/UClass `PropertiesSize` and actual member storage is still outstanding.

#### Candidate pointer at +0x48 — not the same as FField::Next in every case

- Across 132,274 nodes: the qword at +0x48 equals the already validated FField `Next` at +0x18 in 126,901 cases (including 27,382 NULL-to-NULL terminal matches); 5,344 non-zero candidate pointers differ from `Next`; and 29 candidate values are NULL while `Next` is non-NULL. There are also 6 unmapped non-zero +0x48 values in the pointer-status census.
- Derived non-NULL-to-non-NULL exact matches: 99,519 / 99,548 non-NULL FField Next links. This near-total overlap is notable, but the 5,344 other non-zero links and 29 missing links prove `+0x48` cannot be globally renamed as an alias of FField `Next`. It may be another property-link relation that often coincides with FField order; target/owner semantics must be checked before promotion.
- Keep the +0x48 meaning unresolved. CP18 did not dereference and classify the differing links as a separate property graph.

#### Subclass-specific metadata links

- StructProperty `+0x70`: all 30,440 nodes point to registry ScriptStruct/UserDefinedStruct objects (30,370 ScriptStruct, 70 UserDefinedStruct).
- ObjectProperty `+0x70`: 18,568 registry class targets and 33 NULL among 18,601 nodes; target types include Class, WidgetBlueprintGeneratedClass and BlueprintGeneratedClass.
- WeakObjectProperty `+0x70`: 793/793 Class targets. SoftObjectProperty `+0x70`: 433/433 class targets (432 Class, one BlueprintGeneratedClass). SoftClassProperty `+0x70`: 49/49 Class targets. LazyObjectProperty `+0x70`: 6/6 Class targets.
- EnumProperty `+0x78`: 4,858/4,858 Enum targets. ByteProperty `+0x70`: 1,614 registry enum targets (1,565 Enum, 49 UserDefinedEnum) plus 454 NULL.
- ClassProperty `+0x70` and `+0x78`: each 746/746 registry Class targets. The +0x70 targets are overwhelmingly the Class descriptor itself; +0x78 targets include Object, Actor, UserWidget and other meta-class restrictions.
- DelegateProperty `+0x70`: 244 registry function targets (237 DelegateFunction, 6 Function, 1 SparseDelegateFunction). MulticastInlineDelegateProperty `+0x70`: 857 (784 DelegateFunction, 73 Function). MulticastSparseDelegateProperty `+0x70`: 40/40 SparseDelegateFunction.
- `InterfaceProperty` was not included in CP18's REGISTRY_POINTER_SLOTS map; do not treat it as having no target. Add it explicitly to the next audit.

#### Nested FField pointers

- ArrayProperty `+0x78`: all 7,033 values are file-backed candidates; the bounded 64-target sample decoded as valid FFields: 47 StructProperty, 15 ObjectProperty, one DoubleProperty and one StrProperty.
- MapProperty `+0x70` and `+0x78`: all 1,690 values in each slot are file-backed. Each bounded 64-target sample decoded as valid FFields; +0x70 examples have `_Key` names and +0x78 examples correspond to the map value property.
- SetProperty `+0x70`: 336 file-backed candidates; 64-target sample decoded as valid FFields.
- OptionalProperty `+0x70`: all 35 targets decoded as valid FFields, with nested Struct/Float/Double/Enum/Bool/Int/Object property classes.
- Nested FField records carry Owner tag 0, as expected for a non-UObject/FField owner variant. CP18 compared their normalized Owner only against the containing UObject and consequently counted `NESTED_OWNER_OTHER`; it did not print the normalized Owner pointer or test whether that owner equals the parent container property FField address. This is an explicit CP19 validation task, not a nested-field failure.
- Sampling is bounded to 64 unique candidate targets per class/slot for Array/Map/Set; only OptionalProperty's 35 values were all tested. Do not generalize the 64-target samples to every container node.

### Current conclusion and next probe

- `ChildProperties` and the common FField header remain validated for this captured core. CP18 is a successful exhaustive raw candidate census, but its own flags correctly remain `COMMON_FPROPERTY_LAYOUT_STATUS=CANDIDATES_ONLY` and `FPropertyLayoutValidated=NO`.
- Promote `+0x30` only after a CP19 cross-check against reflected storage sizes; continue treating `+0x38` and `+0x44` as strong but not yet independently proven candidates.
- CP19 should focus on semantics rather than repeat the same census: (1) dereference and owner-classify +0x48/+0x50/+0x58/+0x60 candidate links and build separate FField property-link graphs; (2) compare +0x48 link targets to FField::Next and parent/outer relationships, preserving the 5,344/29 anomalies; (3) validate nested Array/Map/Set/Optional children and test `nested.Owner == parent FField VA` with tag 0; (4) add InterfaceProperty and exhaustively validate all registry pointer slots; (5) establish the owning UClass/UScriptStruct PropertiesSize source and check `Offset_Internal + ElementSize` bounds for every applicable property; (6) cross-check StructProperty element sizes against referenced UScriptStruct sizes where safely available; (7) decode flags only against concrete Silver Palace binary evidence, not generic guessed bit positions.
- Do not rerun CP18 unchanged. Reuse its report and read-only initialization helpers; the next pass should be a focused CP19 relation/size/flags validation.
## CP19 — focused FProperty semantic relation validation probe prepared (not run)

### Source and immutable revision

- Added `archive/source/tools/core_sdk_explorer/ffield_property_semantic_relation_validation_probe.py`.
- The source imports CP15 (`ffield_full_chain_validation_probe.py`) and corrected CP18 (`ffield_property_layout_candidate_validation_probe.py`) and reuses their exact read-only initialization, UObject registry verification, FName decoding, FField decoding, ChildProperties head collection and payload decoder.
- CP19 source blob: `023c27669ffa2b44ee6883eddec4ed2cccfd5734`.
- CP19 deliberately does not repeat the 132,274-node raw histogram census. It collects the validated ChildProperties FFields once, then focuses on semantics of four possible FProperty link slots, nested child fields, size bounds and metadata references.

### Planned checks

- Candidate links at `FField +0x48`, `+0x50`, `+0x58`, `+0x60`: classify each non-null target as known ChildProperties FField, external valid FField, UObject, unmapped, or invalid signature; compare target Owner tag and normalized Owner against the parent property's UObject owner and parent field address; construct within-ChildProperties functional graphs and detect cycles. No member name is promoted by the probe.
- Nested FField slots: Array `+0x78`, Map `+0x70/+0x78`, Set `+0x70`, Optional `+0x70`. CP19 attempts every non-null file-backed candidate, reuses a target cache and checks the nested FField Owner tag 0 and normalized Owner equals the containing parent FField address. It also compares nested names with parent names and `_Key`/`_Value` naming for MapProperty.
- StructProperty `+0x70`: for registry ScriptStruct/UserDefinedStruct targets, compare the raw dword at target `+0x58` and `+0x5C` against the parent StructProperty `+0x30` ElementSize candidate. These are raw candidate offsets, not pre-assigned member names.
- Owner layout size candidates: group top-level fields by UClass/UScriptStruct owner and compare `Offset_Internal + ElementSize` maxima with raw dwords at owner `+0x58` and `+0x5C`. This is a semantic test for a possible PropertiesSize slot; no name is emitted as confirmed.
- Class-specific registry targets: reuse the CP18 target slots and add `InterfaceProperty +0x70` as an explicit candidate to audit. Counts remain raw registry target classifications.
- `+0x38` flags remain raw values; CP19 does not guess CPF bit labels without concrete binary evidence.

### Safety and execution status

- Existing `~/sp.multikey.core` and committed UObject registry only; read-only mmap, no process attach, live read, game write, new capture or IDA mutation.
- User-side `py_compile`, self-test and runtime have NOT been run. `FPropertyLayoutValidated=NO` remains mandatory even if CP19 completes; findings need analyst review before promotion.
- Output: `/tmp/SilverPalace_FProperty_Semantic_Relation_Validation_<tag>.txt`; `SP_REPORT_TAG` is supported to avoid overwriting prior output.
- Next step: download the seven source dependencies from the immutable CP19 commit, compile and self-test, then run CP19 on the existing core and archive both full report and terminal log.

## CP19 user-run results — FProperty semantic relations audited (2026-12-20)

### Execution and preserved evidence

- User ran the immutable CP19 source revision `4ff2e0af7975446b43afed0055b4392fe3c66790`. `SOURCE_HASHES=VERIFIED`; all seven sources compiled (`COMPILE_STATUS=0)); all CP19, CP18, CP15, CP14, FName, Owner normalization, BaseChain, ChildProperties, registry and graph-cycle self-tests passed.
- Runtime report path: `/tmp/SilverPalace_FProperty_Semantic_Relation_Validation_20261220_134131.txt`; reported size 60,870 bytes; user-reported SHA-256 `b2153acdaa2e8d441168bcb2b96fd4bfc905928352b8eced8d52dfa04a925984`.
- Terminal path: `/tmp/SilverPalace_FProperty_Semantic_Relation_Validation_Terminal_20261220_134131.txt`; user-reported SHA-256 `bb31511aa5b74855c85ec757e39974adce455a1677644d59af35cfe71bb248e8`. User reports both local readbacks verified.
- Chat-supplied technical output is preserved at `archive/reports/probes/SilverPalace_FProperty_Semantic_Relation_Validation_Chat_Receipt_20261220_134131.txt`. It is explicitly a normalized transcription of the supplied terminal content, not a byte-identical copy of the local report or terminal file; the local hashes and byte size above are preserved as reported. The actual /tmp report bytes were not separately mounted/read back in this session.
- Archive receipt commit: `7c55766ef59e780f70a364b843f4edaf503419c5`. The user-pasted terminal confirms `PROBE_STATUS=COMPLETE`, `PROBE_EXIT_STATUS=0`.
- Exact core and registry identity matched the existing 11,733,532,672-byte core and 61,276,873-byte registry with SHA-256 `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`. All 40,673 selected UCLASS/USCRIPTSTRUCT/UFUNCTION source UObjects passed reciprocal validation.
- CP19 read 556,620/556,620 requests successfully, zero failures, and returned 26,876,725 bytes. It read 132,274 unique FField nodes. No core modification, capture, attach, live read, game write or IDA mutation.

### Four candidate FProperty link graphs

Every non-null candidate link target at each slot was file-backed, a known ChildProperties FField, carried Owner tag 1, and belonged to the global ChildProperties set. Each slot's functional graph had zero cycles.

| Slot | Non-null targets | Same UObject Owner | Different UObject Owner | NULL | Cycles |
|---|---:|---:|---:|---:|---:|
| +0x48 | 104,863 | 99,519 | 5,344 | 27,411 | 0 |
| +0x50 | 23,554 | 20,773 | 2,781 | 108,720 | 0 |
| +0x58 | 10,368 | 10,045 | 323 | 121,906 | 0 |
| +0x60 | 25,062 | 24,908 | 154 | 107,212 | 0 |

- These are four distinct pointer relations; they are not simply the common FField `Next +0x18` link (the representative CP19 samples explicitly report `equals_ffield_next=0`).
- Examples include +0x48 links from several UMG classes to `UserWidgetId`, +0x50 links to `ColorAndOpacityDelegate`, +0x58 links among ordinary fields/delegate fields, and +0x60 links to `UberGraphFrame` / `DefaultSceneRoot`.
- The cross-owner edges are not yet classified. A plausible explanation is inheritance-related property chains, but CP19 did not test the target owner's position in the source owner's SuperStruct ancestry. Do not assign Unreal member names such as PropertyLinkNext/NextRef/DestructorLinkNext/PostConstructLinkNext until that check and, if needed, binary/IDA evidence confirms the mapping.
- CP19 does not promote any member name. Keep the four offsets as separate semantic candidates.

### Nested container FFields

- ArrayProperty +0x78: 7,033/7,033 valid external FFields; tag 0 and normalized Owner equals parent FField for all 7,033; exact nested name match for all 7,033.
- MapProperty +0x70 and +0x78: 1,690/1,690 valid FFields per slot; tag 0 and parent-FField Owner match for all 1,690 in each slot. Name suffix checks: 1,683 at +0x70 and 7 at +0x78. Preserve these as two candidate map children; do not infer every name is conventional from the aggregate counters alone.
- OptionalProperty +0x70: 35/35 valid; tag 0, parent-FField Owner match 35/35, exact name 35/35.
- SetProperty +0x70: 336/336 valid; tag 0, parent-FField Owner match 336/336, exact name 336/336.
- This closes CP18's nested-owner question for all file-backed candidate nodes examined by CP19.

### Size / offset corroboration

- StructProperty +0x70 resolves to 30,440 ScriptStruct/UserDefinedStruct objects. Target dword +0x58 equals the property +0x30 size candidate in 30,425/30,440; in the remaining 15 it is smaller; it is never larger. Target +0x5C equals the property value in 1,966 cases. This is strong additional evidence for +0x30 as ElementSize and target UStruct +0x58 as a size field, while retaining the 15 smaller cases for review.
- For 12,846 UClass/UScriptStruct property owners, owner dword +0x58 fit the maximum observed `Offset_Internal candidate + ElementSize candidate` in 12,845 cases; one failed. The only printed failing sample is ScriptStruct `PropertyCollector` in /Script/UnLua: 30 fields, max end 96, candidate +0x58 value 1. Treat owner +0x58 as a strong PropertiesSize candidate with one special-case exception, not yet a universally validated member.
- Owner dword +0x5C fit only 283/12,846, failing 12,563; this strongly disfavors +0x5C as the general properties-size slot.
- CP19 therefore strengthens +0x30 ElementSize, +0x44 Offset_Internal and owner +0x58 PropertiesSize candidates; it does not set `FPropertyLayoutValidated=YES`.

### Registry metadata target checks, including InterfaceProperty

- ByteProperty +0x70: 1,614 enum targets (1,565 Enum, 49 UserDefinedEnum) plus 454 NULL.
- ClassProperty +0x70 and +0x78: 746 Class targets each.
- DelegateProperty +0x70: 244 targets (237 DelegateFunction, 6 Function, 1 SparseDelegateFunction).
- EnumProperty +0x78: 4,858 Enum targets.
- InterfaceProperty +0x70: 124 Class-like targets (112 Class, 12 BlueprintGeneratedClass).
- LazyObjectProperty +0x70: 6 Class targets.
- MulticastInlineDelegateProperty +0x70: 857 targets (784 DelegateFunction, 73 Function).
- MulticastSparseDelegateProperty +0x70: 40 SparseDelegateFunction targets.
- ObjectProperty +0x70: 18,568 registry targets (17,798 Class, 692 WidgetBlueprintGeneratedClass, 78 BlueprintGeneratedClass) plus 33 NULL.
- SoftClassProperty +0x70: 49 Class targets.
- SoftObjectProperty +0x70: 433 targets (432 Class, 1 BlueprintGeneratedClass).
- StructProperty +0x70: 30,440 targets (30,370 ScriptStruct, 70 UserDefinedStruct).
- WeakObjectProperty +0x70: 793 Class targets.

### CP19 status and next concrete step

- Status remains `CP19_SEMANTIC_CANDIDATES_ONLY=YES`; `FPropertyLayoutValidated=NO`. No CPF bit meanings were decoded. Preserve the single `PropertyCollector` size-bounds exception.
- Next focused CP20 should use the existing registry's SuperStruct graph to classify every different-owner edge at +0x48/+0x50/+0x58/+0x60 as ancestor, descendant, same hierarchy but non-ancestor, or unrelated. Report counts and bounded examples by slot; do not rename the candidate members solely from generic UE layout analogy.
- In the same pass, isolate why `PropertyCollector` has owner +0x58 value 1 despite property max end 96; distinguish a legitimate special layout/source category from a wrong size-slot assumption.
- Then cross-check the four link relations and the common candidate members against the actual captured binary/IDA implementation where needed. Decode +0x38 flags only from Silver Palace-specific evidence. Do not repeat the completed CP18/CP19 scans unchanged.
- After those gates, proceed to the reproducible streaming Reflection/SDK exporter: class/struct inheritance, fields and nested container types, offsets/sizes/flags, then UFunction parameters and function-pointer classification. Keep this core snapshot build-specific (1.0.0.31); do not apply its addresses/layout to the later 1.0.0.33 build without validation.

## CP20 — FProperty cross-owner link inheritance audit prepared (not run)

### Source and immutable snapshot

- Added `archive/source/tools/core_sdk_explorer/ffield_property_inheritance_link_validation_probe.py`.
- Source commit: `9c17a479345ec5dc9c2b3a0c1cfc0de3bedc48ad`; Git blob: `104050910345afc823a7e2e6d6c8d5f0112ef770`; fetched readback length: 16013 characters.
- The seven inherited dependencies were fetched from the preceding main revision and their existing blob identities matched exactly: CP1 `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`; CP3 `4bb17b8beb7ac35745a1a78aff1e6d4628077838`; CP10 `183eff7e3d98f88ed36b8a88d598b4f7a3437ce6`; CP14 `2baaf1dc62175827f23c89dff91f288f6d42b409`; CP15 `a7d8212da067a503290b2f38f96cb7b2656da1ae`; CP18 `b9a1fe2df393d12190e90522a1e9226dc0aebb86`; CP19 `023c27669ffa2b44ee6883eddec4ed2cccfd5734`.
- The CP20 source imports CP19, which reuses the already validated CP1/CP3/CP10/CP14/CP15/CP18 read-only stack. It collects the same 132,274 FFields and reads each unique owner’s `SuperStruct +0x40` chain only from the existing core.
- Assistant-side Python compilation was not run; raw GitHub DNS access is unavailable in the container. Source readback/hash is verified from GitHub. User-side compile, self-test and runtime have NOT been run.

### Scope

- Rechecks the four CP19 pointer slots `+0x48/+0x50/+0x58/+0x60` without assigning member names.
- For every link target that belongs to the validated ChildProperties FField set, classifies a different target Owner relative to the source property's Owner using the actual captured `SuperStruct +0x40` chain: same owner, target owner ancestor, target owner descendant, different branches with a common ancestor, no common root, or unresolved SuperStruct relation.
- Emits per-slot relation counts, ancestor/descendant distances, graph cycle checks, and bounded examples containing both owner metadata and SuperStruct paths.
- Rechecks owner raw dwords `+0x58/+0x5C` against max `Offset_Internal candidate + ElementSize candidate`, prints the +0x5C value histogram/power-of-two counts without assigning a name, and expands the sole known `PropertyCollector` mismatch with its SuperStruct chain and up to 64 property rows.
- Does not decode CPF flags, promote FProperty member names, write IDA, attach to the game, read live memory, write game memory, capture a new dump, or regenerate the registry.

### Output and execution status

- Output: `/tmp/SilverPalace_FProperty_Inheritance_Link_Validation_<tag>.txt`; use a fresh `SP_REPORT_TAG`.
- Self-tests cover same-owner, ancestor, descendant, common-ancestor branch and separate-root classification, plus the inherited graph cycle helper.
- Keep `FPropertyLayoutValidated=NO`. CP20 is prepared only; it is not evidence until the user compiles, self-tests and runs it against the existing core.


## CP20 user-run results — cross-owner property links resolve to SuperStruct ancestors (2026-12-20)

### Execution and archived evidence

- User ran CP20 from immutable source revision `9c17a479345ec5dc9c2b3a0c1cfc0de3bedc48ad`. Source hashes verified, all eight Python files compiled (`COMPILE_STATUS=0`), and CP20/CP19/CP18/CP15/CP14 plus FName, Owner normalization, BaseChain, ChildProperties, registry and graph-cycle self-tests all passed.
- Runtime report: `/tmp/SilverPalace_FProperty_Inheritance_Link_Validation_20261220_135340.txt`; reported size 46,644 bytes; user-reported SHA-256 `acdbd3a8891cf6d508cea1fddc6b7a0d380e987e737135aa7bb57428422d9ca7`.
- Terminal log: `/tmp/SilverPalace_FProperty_Inheritance_Link_Validation_Terminal_20261220_135340.txt`; user-reported SHA-256 `a263285e2df2302ca29206f32ea392724bdad48f2bdc830de2e4cb16943666f3`. Both local readbacks were reported VERIFIED.
- User-pasted terminal/report content is preserved in `archive/reports/probes/SilverPalace_FProperty_Inheritance_Link_Validation_Chat_Transcript_20261220_135340.txt`. It is explicitly a chat-preserved transcript, not byte-identical local /tmp files; original local sizes and checksums are recorded inside it.
- Probe status `COMPLETE`, exit 0. Existing core and registry identity matched. All 40,673 selected UCLASS/USCRIPTSTRUCT/UFUNCTION objects passed reciprocal validation. The scan read 642,888/642,888 requests successfully, zero failures, 26,886,331 bytes; 132,274 distinct FFields. No core modification, capture, process attach, live read, game write or IDA mutation.

### CP20 main finding — all cross-owner links target an ancestor owner

For all four candidate link slots, every different-owner target is owned by a class/struct in the source property's actual SuperStruct ancestry. There were no descendant-owner links, sibling/common-branch links, unrelated-root links or unresolved SuperStruct chains. All owner chains terminated at ROOT (32,726/32,726). Each per-slot pointer graph had zero cycles.

| Slot | Same owner | Target owner is ancestor | Ancestor distance counts | NULL | Cycles |
|---|---:|---:|---|---:|---:|
| +0x48 | 99,519 | 5,344 | 1: 4,505; 2: 697; 3: 140; 4: 2 | 27,411 | 0 |
| +0x50 | 20,773 | 2,781 | 1: 1,802; 2: 863; 3: 113; 4: 3 | 108,720 | 0 |
| +0x58 | 10,045 | 323 | 1: 230; 2: 82; 3: 5; 4: 6 | 121,906 | 0 |
| +0x60 | 24,908 | 154 | 1: 103; 2: 27; 3: 10; 4: 6; 5: 5; 6: 3 | 107,212 | 0 |

- This resolves the CP19 owner-different edges as inherited-property references, rather than unrelated cross-class pointers. Example: the BigMap child WidgetBlueprintGeneratedClasses point to base property `UserWidgetId` owned by `SPUserWidgetBase` at distance 1 through +0x48; their +0x50 references include `ColorAndOpacityDelegate` owned by `UserWidget` at distance 2. Blueprint actor subclasses point to ancestor-owned `UberGraphFrame` or `DefaultSceneRoot` properties through +0x58/+0x60.
- The four offsets remain separate candidate link relations and still must not be assigned generic Unreal member names solely from inheritance behavior. The output shows each relation's target is in the ChildProperties set, and the CP20 examples confirm the targets are inherited fields. Distinguish their precise semantics and identify their exact names using ordering/usage and binary/IDA implementation evidence before promotion.

### Owner size/alignment candidates

CP20 broadened the +0x58/+0x5C test to every distinct property owner represented in the 132,274 fields, including UFunction owners:

- 32,726 owners had readable raw +0x58 and +0x5C values.
- Owner +0x58 was at least the maximum observed property `Offset_Internal candidate + ElementSize candidate` in 32,725/32,726; exactly equal to that maximum in 23,215; greater in 9,510; only one failed.
- The sole failure remains `PropertyCollector` (/Script/UnLua): 30 fields, all 30 emitted names are `None`, all candidate offsets are zero, max candidate end 96, raw +0x58=1 and +0x5C=1. Its SuperStruct chain is only itself and ends at ROOT. All 30 property rows and addresses are preserved in the transcript. This suggests a special/unreflected or dynamically registered metadata case, but the reason is NOT yet established. Do not silently drop it.
- Raw owner +0x5C is always a power of two in 32,726/32,726: value 1 for 18,651; 8 for 10,749; 16 for 1,703; 4 for 1,600; 2 for 23. Raw +0x58 is divisible by raw +0x5C in 32,245/32,726, otherwise 481. This supports investigating +0x5C as an alignment candidate, not treating it as PropertiesSize. No member name is promoted.
- The two read/size candidates still remain provisional and `FPropertyLayoutValidated=NO`.

### Next step

- The cross-owner inheritance gate is now closed: all four link slots use ancestor-owner targets. Next, inspect the exact link ordering and native use sites to distinguish the four property-link semantics; do not make offset-to-member-name assignments by generic UE layout analogy alone.
- Investigate `PropertyCollector` separately. Its 30 unnamed fields at offset zero and owner raw +0x58/+0x5C both equal 1 make it a special case, not evidence that the general offset/size candidates are wrong. Inspect UnLua registration/metadata path or compare neighboring ScriptStruct descriptors before deciding.
- Then validate +0x30, +0x38, +0x44 and owner +0x58 against Silver Palace-specific native code/IDA evidence; decode CPF bits only where a concrete bit test/use is found.
- After FProperty semantics are stable enough, proceed to UFunction parameters/flags/Func classification, then the reproducible streaming Reflection/SDK exporter. Keep all findings scoped to the existing 1.0.0.31 core; do not generalize to 1.0.0.33 without a separate validation.


## Operational rule — automatic GitHub archival from probe run blocks (2026-12-20)

- User explicitly reaffirmed that the macOS Terminal run block itself must upload each probe's full raw report and full terminal log to GitHub automatically; do not make a separate manual upload step part of the normal workflow.
- This is now a repository-wide mandatory rule in `archive/docs/REPOSITORY_RULES.md`, section 10 (added in commit `35676695f026d79c087cf3bddb5957c89d17c9c9`).
- Future Silver Palace probe blocks must write a unique local report and a separate complete terminal log, then use the already authenticated GitHub CLI (`gh`) to commit both to `archive/reports/probes/` on `main`; no embedded or user-pasted tokens.
- The same block must verify remote Git blob SHA against local `git hash-object`, perform byte-for-byte GitHub readback, and verify root layout, unchanged `j.txt`, and non-truncated recursive tree. Probe exit status and archive status must be reported independently.
- If GitHub authentication/network/write permission fails, retain both local files and report archive failure honestly; do not claim archival success.
- For a pasted result whose actual local bytes are not available, preserve a clearly labelled `Chat_Transcript` / `Chat_Receipt` transcription and never call it an exact raw-file archive.
- CP20's current chat transcript exists at `archive/reports/probes/SilverPalace_FProperty_Inheritance_Link_Validation_Chat_Transcript_20261220_135340.txt` (blob `972ca182ebcb34f5d0ac48e5e8ae3bfedccae8df`). It is a chat-preserved normalized transcript with user-reported local hashes, not an actual byte-for-byte upload of the local /tmp report. The verified worklog already records CP20 results.


## CP21 — FProperty link ordering and owner-held head discovery prepared (not run)

### Source and immutable snapshot

- Added `archive/source/tools/core_sdk_explorer/ffield_property_link_order_and_owner_heads_probe.py`.
- Current immutable source revision: `f1df44dbe367d902fe75525198a2a4d97de99704`; source Git blob: `e6e9afebdc7ef3bac79587582d5b45441bb42822`.
- The source was read back from current `main`; the per-owner target accumulator was corrected to `defaultdict(list)` before preparing the run block.
- All eight inherited dependencies plus CP21 were checked against the current recursive tree and exact blob identities:
  CP1 `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`;
  CP3 `4bb17b8beb7ac35745a1a78aff1e6d4628077838`;
  CP10 `183eff7e3d98f88ed36b8a88d598b4f7a3437ce6`;
  CP14 `2baaf1dc62175827f23c89dff91f288f6d42b409`;
  CP15 `a7d8212da067a503290b2f38f96cb7b2656da1ae`;
  CP18 `b9a1fe2df393d12190e90522a1e9226dc0aebb86`;
  CP19 `023c27669ffa2b44ee6883eddec4ed2cccfd5734`;
  CP20 `104050910345afc823a7e2e6d6c8d5f0112ef770`;
  CP21 `e6e9afebdc7ef3bac79587582d5b45441bb42822`.
- Source hashes/readback are verified. Assistant-side compile and runtime were not performed; user-side `py_compile`, self-test and probe run remain pending.

### Scope

- Reconstruct each owner's `ChildProperties` order by following the verified `FField::Next +0x18` chain from its recorded head; check that each owner sequence accounts for every collected field.
- For each candidate link slot `+0x48/+0x50/+0x58/+0x60`, compare source/target FFieldClass distributions and transition pairs, same-owner sequence-index deltas, and target order in the flattened sequence of the source owner followed by its actual SuperStruct ancestors.
- Compare raw `+0x38` bit occurrence rates between fields with non-null and null link values. These remain raw bit correlations; no `CPF_*` meanings are assigned.
- Scan qwords in each field owner UObject from `+0x60` through `+0x178` and identify exact pointers into the known ChildProperties FField set. For each match, walk all four candidate link relations and record termination/cycle/chain length.
- No property-link member names are promoted. No IDA mutation, process attach, live-memory read, game-memory write, new core capture or registry regeneration.
- Owner-object qword matches are candidate references only: allocation extents are not independently validated, so the fixed scan range may include adjacent bytes.

### Output and execution status

- Report path: `/tmp/SilverPalace_FProperty_Link_Order_Owner_Heads_<tag>.txt`; use a fresh `SP_REPORT_TAG`.
- Self-tests cover flattened inherited order, null-terminated link traversal and cycle detection, followed by the inherited CP20/CP19/CP18/CP15/CP14 checks.
- `FPropertyLayoutValidated=NO` remains mandatory. This is a prepared probe, not evidence until the user compiles, self-tests and runs it against the existing core.
- The supplied Terminal run block must use the authenticated GitHub CLI to upload the raw report and terminal log into `archive/reports/probes/`, verify both remote blob hashes and byte-for-byte readback, and check `main`, root layout, unchanged `j.txt`, and `truncated=false` before reporting archival success. The rule is in `archive/docs/REPOSITORY_RULES.md` section 10.

### Next step after CP21

- Use the four slot-specific type/order profiles and owner-held head pointers to narrow the link semantics. Do not equate offsets to Unreal member names without ordering plus native-use evidence.
- If the owner scan identifies concrete UClass/UStruct head members, cross-check those slots in the captured binary/IDA. Then investigate the UnLua `PropertyCollector` exception and validate the candidate +0x30/+0x38/+0x44 and owner +0x58/+0x5C fields using Silver Palace-specific native evidence.
- Once FProperty semantics are stable, proceed to UFunction parameters/flags/Func classification, then the reproducible streaming Reflection/SDK exporter. Keep the results scoped to the existing 1.0.0.31 core.


## CP21 first user run — source-class counter TypeError; archived and corrected (2026-12-20)

### User execution evidence

- User ran CP21 from the previous prepared source. `SOURCE_HASHES=VERIFIED`, `COMPILE_STATUS=0`, all CP21/CP20/CP19/CP18/CP15/CP14 and helper self-tests passed, `SELF_TEST_EXIT_STATUS=0`.
- Core and registry identity checks passed: existing core 11,733,532,672 bytes; registry 61,276,873 bytes with SHA-256 `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`; all 40,673 selected UCLASS/USCRIPTSTRUCT/UFUNCTION objects revalidated.
- CP19 field collection succeeded: 32,726 owners with fields, 132,274 FFields, 32,726 owner lineages ROOT, sequence diagnostics empty. The probe failed immediately upon entering per-slot link profiling, before producing link graph, type distribution, bit correlation or owner-pointer scan results.
- Failure: `TypeError: 'int' object is not subscriptable` at `source_classes[offset][source_class]["TOTAL"] += 1`. The top-level source-class accumulator was only one-level `defaultdict(Counter)` although the code expected a nested offset → class → Counter mapping. This was an assistant-authored probe bug, not a core-read or dataset failure.
- Probe exit status 1. Automatic GitHub archival nevertheless succeeded: raw report and terminal log were both uploaded to `archive/reports/probes/`; remote blob readback was verified, root layout valid, `j.txt` unchanged, recursive tree `truncated=false`.
- User-reported report path `/tmp/SilverPalace_FProperty_Link_Order_Owner_Heads_20261220_141446_18731.txt`, bytes 2,742, SHA-256 `9ef9db2a532bc3357d66f33b32dd9d2e90194c689207f80c84fea8eb8280bdc5`; its GitHub blob SHA was `e78423d6db8590ec9fa999bddecd082049fd29d6`.
- User-reported terminal path `/tmp/SilverPalace_FProperty_Link_Order_Owner_Heads_Terminal_20261220_141446_18731.txt`; pre-archive SHA-256 `edd6bb03e5361603866ce940efc6f53f2eb3ae940c29cda239d2117ed49a83c9`; the terminal later printed final SHA-256 `5cfe942f2873db8ee2f64e73b674001aa6e5f050f2555b7e35a46aed479d355a`. GitHub blob SHA was `19df318f04b56d4189bb9031c00547b98804ddb7`.
- The exact text supplied in chat is preserved as `archive/reports/probes/SilverPalace_FProperty_Link_Order_Owner_Heads_Chat_Transcript_20261220_141446_18731.txt` (blob `be7889a505fdd336d4096ec839e427af34db775b`). It is a chat transcript, not byte-identical to the local /tmp report or terminal log.

### Corrective source revision

- Fixed the source-class counter shape with `new_source_class_counters()`, which returns offset → FFieldClass → Counter.
- Added a direct self-test that increments/checks the nested `TOTAL` and `NON_NULL` counters, so this exact failure is caught before scanning the core.
- Corrected source is on `main` at immutable revision `e40a561649a021cef4c43e3d421030d942f1b509`, blob `747365ea2f798f2888f84d07dd8e7422d0859170`; readback and tree blob identity match.
- Corrected source has NOT yet been compiled or run by the user. Assistant-side compile/runtime are not claimed. Keep `FPropertyLayoutValidated=NO`; no semantic results from CP21 are available yet.

### Next step

- Download the corrected CP21 source from immutable revision `e40a561649a021cef4c43e3d421030d942f1b509`, verify blob hash `747365ea2f798f2888f84d07dd8e7422d0859170`, compile all nine dependencies, run the full self-test (including `CP21_NESTED_SOURCE_CLASS_COUNTER_SELF_TEST=PASS`), then rerun the probe.
- The Terminal block must again auto-upload the complete raw report and terminal log to `archive/reports/probes/` and verify both byte-for-byte, the `main` root layout, unchanged `j.txt`, and `truncated=false`.


## CP21 corrected user run results — link order and owner pointer scan complete (2026-12-20)

### Execution identity and safety

- User ran corrected source revision `e40a561649a021cef4c43e3d421030d942f1b509`, source blob `747365ea2f798f2888f84d07dd8e7422d0859170`. `SOURCE_HASHES=VERIFIED`, `COMPILE_STATUS=0`, all CP21 and inherited CP20/CP19/CP18/CP15/CP14/helper self-tests passed; `SELF_TEST_EXIT_STATUS=0`.
- Existing core identity matched: `/Users/denisrazuvaev/sp.multikey.core`, 11,733,532,672 bytes. Existing registry identity matched: 61,276,873 bytes, SHA-256 `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`. Selected UCLASS/USCRIPTSTRUCT/UFUNCTION checks: 8,576 / 8,956 / 23,141; 40,673 total.
- Reconstructed 32,726 owner ChildProperties sequences containing 132,274 unique FFields. Sequence diagnostics empty; all owner lineages ROOT. 610,162/610,162 core reads succeeded (zero failures), 36,049,611 bytes returned.
- Probe completed with `PROBE_STATUS=COMPLETE`, `PROBE_EXIT_STATUS=0`. Core was read-only; no new capture, process attach, live read, game write or IDA change. `FPropertyLayoutValidated=NO` and `CP21_LINK_SEMANTICS_CANDIDATES_ONLY=YES` remain.

### Candidate link relation results

Every non-null candidate link target resolved to the collected ChildProperties FField set, had an owner in the source owner's own class or actual SuperStruct ancestry, and ranked after its source in the flattened owner-plus-ancestors sequence. All four graphs were cycle-free.

- `+0x48`: 104,863 non-null / 27,411 null; 99,519 same-owner and 5,344 ancestor targets. Every same-owner edge advances exactly one local ChildProperties index. Across 14,918 owners with at least two edges: 14,918 monotonic, zero inversions, zero repeated targets.
- `+0x50`: 23,554 non-null / 108,720 null; 20,773 same-owner and 2,781 ancestor targets. Same-owner deltas are positive (most commonly +1, with longer jumps also present). Across 3,483 owners with at least two edges: all monotonic, zero inversions or repeated targets.
- `+0x58`: 10,368 non-null / 121,906 null; 10,045 same-owner and 323 ancestor targets. Same-owner deltas are positive. Across 1,074 owners with at least two edges: all monotonic, zero inversions or repeated targets.
- `+0x60`: 25,062 non-null / 107,212 null; 24,908 same-owner and 154 ancestor targets. Although every individual target is after its source and the graph is acyclic, the per-owner destination ranks are not consistently monotonic: 1,421 owners have at least two edges, 1,353 are monotonic, with 123 inversions and 25 repeated targets. Do not treat this slot as equivalent to the first three based only on forward-edge evidence.

The `+0x38` analysis is only raw-bit correlation between linked and null fields. No CPF bit labels or meanings are assigned. These counts and correlations do not establish C++ member names by themselves.

### Owner-object qword pointer scan

- Read all 32,726 owners successfully over qwords `+0x60..+0x178` (stride 8); reported matches are exact addresses into the known FField set.
- Selected candidate matches include UClass objects (`Class`: +0x70 4,778; +0x78 3,903; +0x88 1,004), UScriptStruct objects (`ScriptStruct`: +0x70 7,363; +0x78 2,732; +0x80 3,691; +0x88 58), and WidgetBlueprintGeneratedClass objects (+0x70 534; +0x78 534; +0x80 254; +0x88 534). Function objects also have many hits across the scan range, including +0x70 19,319, +0x78 6,147, +0x150 17,317 and +0x170 17,288.
- Example: `UMG_BigMap_C` has the same `Common_Out` FField pointer at owner offsets +0x70, +0x78 and +0x88; `UMG_BigMap_Explore_C` similarly repeats `Tag_Reset` at those offsets. The candidate field's four outgoing link walks have different lengths. This is a lead for correlating owner-held list heads with per-field link slots, not proof of offset names.
- **Critical caveat:** owner allocation extents were not independently validated; the fixed scan can include adjacent bytes. These are candidate references only, not confirmed UStruct member heads. Do not assign mappings such as owner +0x70 → FProperty +0x48 without a cross-owner coverage test and native/IDA corroboration.

### Archived evidence

- Raw report: `archive/reports/probes/SilverPalace_FProperty_Link_Order_Owner_Heads_20261220_142033_20814.txt`, Git blob `aadec120f7058f32e70c8d655530b79108549ea0` (reported local bytes 284,580; SHA-256 `4bf57b26fa953fa573d8576a2dbb54756794335e9b1ead7436e9ab1d3715ea84`).
- Full terminal log: `archive/reports/probes/SilverPalace_FProperty_Link_Order_Owner_Heads_Terminal_20261220_142033_20814.txt`, Git blob `af191bcc578d757dd23dcb4d98fc4620ee18e232` (286,963 bytes).
- User's terminal reported exact GitHub blob/readback verification, `GITHUB_ARCHIVE_STATUS=SUCCESS`, `J_TXT_UNCHANGED=YES`, `ROOT_LAYOUT_VALID=YES`, `TREE_TRUNCATED=false`. Current `main` tree was independently read as complete (296 entries), with root exactly `archive/` and `j.txt`; the current `j.txt` blob is `0edf38d98fb406a0dc6aa7ea2e6b458bf204c929`. Keep that blob unchanged in later commits.

### Next step — CP22 owner-head / link-slot cross-validation

- Build a narrowly scoped, offline read-only probe over the existing core and validated registry. For each owner, collect exact FField pointers found at candidate owner qword offsets (at minimum +0x70/+0x78/+0x80/+0x88); for each candidate head, traverse each of the four FProperty candidate links (+0x48/+0x50/+0x58/+0x60).
- Measure, per owner class and owner offset × link offset, whether each candidate head's walk stays within that owner's actual ChildProperties sequence plus SuperStruct ancestry; compare the reached node set and order with all fields and outgoing edges; report coverage, duplicates, heads outside the known set, empty lists and cross-owner boundaries. Explicitly distinguish direct owner-held head candidates from fields found by broad scan elsewhere in the owner object.
- Test whether any stable one-to-one owner-offset/link-offset mapping exists across UClass, UScriptStruct, BlueprintGeneratedClass and WidgetBlueprintGeneratedClass. The CP21 repeated pointers and missing slots mean a mapping must be demonstrated by coverage, not inferred from offset adjacency.
- Keep owner-qword allocation caveat visible, keep all offsets semantically unnamed, and do not decode raw +0x38 bits. If CP22 does not establish a robust map, move to native-use evidence in IDA before another broad core scan.
- Keep `FPropertyLayoutValidated=NO`; once FProperty semantics are stable, continue with UFunction parameter/flags/Func classification, then the reproducible streaming Reflection/SDK exporter. Findings remain scoped to the existing 1.0.0.31 core; do not generalize to 1.0.0.33.


## CP22 prepared — owner-head / FProperty-link cross-coverage (2026-12-20)

- Added `archive/source/tools/core_sdk_explorer/ffield_owner_head_link_coverage_probe.py`; source commit `11b8f48e2c49c815d5e091b51462c6fbfe2aca44`, Git blob `d8a78386814f16e1621c4f20c3c0c3b254e30b10`.
- CP22 imports the validated CP21→CP20→CP19→CP18→CP15→CP14 chain and reuses the already validated registry/object reader. It reconstructs the same ChildProperties owner sequences, then reads only candidate owner qwords at +0x50, +0x68, +0x70, +0x78, +0x80, +0x88 and +0x90.
- For each exact pointer into the known FField set, it independently follows each candidate per-field link at +0x48/+0x50/+0x58/+0x60. It compares reached nodes against linked source nodes in the owner's own ChildProperties sequence and the flattened owner-plus-SuperStruct ancestry. Reports pointer classifications, null/cycle/missing termination, foreign-owner nodes, rank inversions, local/scope source coverage and exact-node-set matches, grouped by dynamic owner class and offset pair.
- The probe is specifically designed to test whether a stable owner-qword-offset → FProperty-link-offset relationship exists across Class, ScriptStruct and generated Blueprint/Widget classes. CP21 repeated pointers at multiple owner offsets and the anomalous +0x60 ordering make this a measurement, not an assumed mapping.
- It includes self-tests for null-terminated, cyclic and missing-target chains plus owner/ancestor/unrelated classification, and reruns the inherited CP21/CP20/CP19/CP18/CP15/CP14 checks.
- No IDA mutation, live memory, process attach, game write, new capture, property member naming or CPF decoding. Owner allocation extents remain unvalidated; qword hits are candidate references only. Keep FPropertyLayoutValidated=NO.
- User run block must pin all nine imported dependency files and this source to one immutable commit, compile and self-test, then automatically archive full raw report and terminal log into archive/reports/probes/ and verify byte readback, unchanged j.txt, root layout and non-truncated tree.


## CP22 corrected user run results — owner-head / FProperty-link coverage (2026-12-20)

### Execution and archive verification

- User ran CP22 source commit `11b8f48e2c49c815d5e091b51462c6fbfe2aca44`, source blob `d8a78386814f16e1621c4f20c3c0c3b254e30b10`. Source hashes verified, `COMPILE_STATUS=0`, all CP22 chain/owner-classifier self-tests passed, and the inherited CP21/CP20/CP19/CP18/CP15/CP14 test suite passed (`CP22_SELF_TEST=PASS`).
- Existing core and registry were reused. CP22 reconstructed 32,726 owner sequences and 132,274 FFields; it read all 32,726 owner qword regions successfully. Total reads 610,162/610,162, zero failures, 28,980,795 bytes returned. `PROBE_STATUS=COMPLETE`, exit 0.
- Safety flags: `CoreModified=NO`, `NewCoreCapture=NO`, `ProcessAttached=NO`, `LiveMemoryRead=NO`, `GameMemoryWritten=NO`, `IDAChanged=NO`. `FPropertyLayoutValidated=NO` and `CP22_OWNER_HEAD_LINKS_CANDIDATES_ONLY=YES` remain.
- The report and terminal log are present on current `main`, exact Git blob identities and sizes match the user-side upload receipt:
  - Raw report: `archive/reports/probes/SilverPalace_Owner_Head_Link_Coverage_20261220_143936_27354.txt`, 378,676 bytes, local SHA-256 `f4df2cd758dbf1f917acf6b346b44e02fb4eb980686f18dbf571487a32010d83`, Git blob `6f50f74f1a50b171fae50f2dffa500c5aa029bab`.
  - Terminal log: `archive/reports/probes/SilverPalace_Owner_Head_Link_Coverage_Terminal_20261220_143936_27354.txt`, 382,631 bytes, local SHA-256 `a2b27d5c92ac80584827bc2cee4b873be12575050bb73dc99429687136c84bab`, Git blob `a42c66dbcd441364b524afd47ecbb2534f4e6244`.
  - User receipt: both readbacks VERIFIED, `GITHUB_ARCHIVE_STATUS=SUCCESS`, `J_TXT_UNCHANGED=YES`, root entries `archive,j.txt`, `ROOT_LAYOUT_VALID=YES`, `TREE_TRUNCATED=false`. Current `j.txt` blob before this worklog update is `373cef88ca2876c342b2a778cafdeff4b2d68986`.

### CP22 result — candidate owner-head / per-field link correspondences

- All 32,726 owner qword reads succeeded. Across 164 reported owner-class × owner-offset × link-offset groups, every matched chain was null-terminated: 348,108/348,108; zero cycles, missing field targets, outside-scope nodes or rank inversions. The sample chains were confined to the owner plus its true SuperStruct ancestry.
- Strong, repeated candidate correspondence pattern (all listed source-node coverage ratios are 100% within the reported non-empty subsets):
  - Owner qword `+0x70` → per-FField link `+0x48`: Class 4,350 complete owners / 109,207 of 109,207 sources; ScriptStruct 6,433 / 38,258; BlueprintGeneratedClass 108 / 11,538; WidgetBlueprintGeneratedClass 534 / 39,327; AnimBlueprintGeneratedClass 34 / 3,488; UserDefinedStruct 26 / 236.
  - Owner qword `+0x78` → per-FField link `+0x50`: Class 2,844 / 25,646; ScriptStruct 1,355 / 6,144; BlueprintGeneratedClass 105 / 2,931; WidgetBlueprintGeneratedClass 534 / 16,288; AnimBlueprintGeneratedClass 34 / 1,162; UserDefinedStruct 7 / 12.
  - Owner qword `+0x80` → per-FField link `+0x58`: ScriptStruct 1,934 / 7,238; BlueprintGeneratedClass 46 / 147; WidgetBlueprintGeneratedClass 89 / 269; AnimBlueprintGeneratedClass 34 / 2,752; UserDefinedStruct 3 / 7. Class has no non-empty +0x58 source subset in this dataset.
  - Owner qword `+0x88` → per-FField link `+0x60`: Class 887 / 2,679; ScriptStruct 57 / 4,139; BlueprintGeneratedClass 103 / 2,210; WidgetBlueprintGeneratedClass 488 / 4,996; AnimBlueprintGeneratedClass 34 / 2,805.
- The already validated UStruct `ChildProperties` head at owner `+0x50` independently shows the same complete +0x48-linked source sets: Class 4,350 owners / 109,207 sources; ScriptStruct 6,433 / 38,258; BlueprintGeneratedClass 108 / 11,538; WidgetBlueprintGeneratedClass 534 / 39,327; AnimBlueprintGeneratedClass 34 / 3,488; UserDefinedStruct 26 / 236. This makes +0x50 a useful control for the +0x70/+0x48 candidate relation.
- Cross-owner ancestry is relevant: e.g. some +0x78/+0x80 candidates point to a SuperStruct ancestor's FField head, yet the resulting chain still covers the full flattened owner-plus-ancestor source set. Do not treat every ancestor head as an invalid pointer.
- **Aliasing prevents a one-to-one member assignment from CP22 alone.** In `BP_InteractableActorCheckpointBase_C`, owner offsets +0x50, +0x70, +0x80 and +0x88 all contain the exact same FField address `0x75E2F0DD0` (`UberGraphFrame`), while +0x78 contains a distinct head `0x75E2F3990` (`StaticMesh`). Similar repeated pointer values occur in other Blueprint/Widget examples. Therefore a coverage match is evidence for a candidate relation, not proof that each scanned owner offset is a distinct UStruct member or an independent confirmation.
- The owner allocation extents were not independently validated; fixed qword scan values can still be adjacent fields/data. CP22 does not establish a unique one-to-one mapping between owner qword offsets and FProperty member names. No Unreal member names or CPF bits are promoted.

### Interpretation and next step

- CP22 materially narrows the layout: the candidate owner slots +0x70/+0x78/+0x80/+0x88 repeatedly pair with the candidate FField links +0x48/+0x50/+0x58/+0x60, respectively, and each combination has complete source-node coverage in the reported populations. The known ChildProperties head +0x50 also produces a complete +0x48 chain.
- Treat this as a high-confidence **structural correspondence hypothesis**, not a confirmed set of C++ member names. The aliasing and allocation-boundary caveats are unresolved.
- Next: use the existing IDA database/native code to inspect the read/iteration sites for each candidate owner qword and each FProperty link slot. Confirm which offsets are loaded together, how each list is traversed, and whether the same pointer is intentionally reused for multiple lists. Use a small targeted probe only if IDA's native-use path identifies a specific missing sample. Do not repeat another broad qword scan first.
- Once the four relationships are semantically confirmed, validate the remaining FProperty scalar members (+0x30/+0x38/+0x44 and owner +0x58/+0x5C), including the UnLua `PropertyCollector` exception. Keep `FPropertyLayoutValidated=NO` until these checks pass. Then proceed to UFunction parameter/flags/Func classification and the reproducible streaming Reflection/SDK exporter. Results remain scoped to core version 1.0.0.31; validate 1.0.0.33 independently.


## CP23 — FProperty native-use IDA probe prepared (not run) (2026-12-20)

### Source and immutable revision

- Added `archive/source/tools/core_sdk_explorer/ffield_native_use_ida_probe.py`.
- Initial optimized source revision: `712c849602c57563966f508ac8a8e0b5eec476d9` (blob `de29474adfcdd6dd0d1e036299b189c902484bf3`). Final ambiguity-corrected immutable source revision: `4a54132196ecd72c1038ae129876db14e19b8397`; Git blob: `f87bcae0867dc9bb2fbe5271d034170a219a8c17`.
- Source was read back from current `main`; Git blob matches the locally syntax-checked source. The scan stores only exact target-offset memory operands, formats disassembly lazily for selected windows, and caps retained pair examples to avoid unbounded sample memory growth.
- The script is designed for the existing IDA Pro 9.4 ARM64 database with image base `0x100000000`. It refuses the scan if the image base differs.

### Scope

- Inspect exact ARM64 displacement memory operands for the known owner `ChildProperties` control candidate `+0x50` and owner-head candidates `+0x70/+0x78/+0x80/+0x88).
- Inspect FField link candidates `+0x48/+0x50/+0x58/+0x60`.
- Report read/write counts and number of functions touching each offset, plus the highest-scoring functions with exact references.
- Compare owner-head loads to later FField-link loads when the owner load's destination register equals the later link-load base register within 16 decoded instructions. This is a candidate register-flow heuristic only: it does not track intervening register clobbers and is not semantic proof.
- Report self-based FField-link loads where the destination register is also the memory base register; include bounded disassembly windows, exact EAs and existing reflection-related function names to aid manual review.
- Exact displacement operands only. Register-index/phrase memory operands are not treated as exact offset evidence. Offset `+0x50` belongs to both the owner-head and FField-link candidate domains; each matching operand is counted in both roles and must be disambiguated from the actual object/register context. The scan does not infer a C++ member name from offsets alone.
- Full scan covers IDA's current defined function list and prints progress every 5,000 functions. Disassembly strings are produced only around selected matches, not for every decoded instruction.

### Safety and execution status

- Static IDA database inspection only. No process attachment, live-memory read, game write, byte patch, type change, IDB rename or comment change.
- No historical rename manifest is applied; all persistent IDB naming state is preserved untouched.
- Output path: `/tmp/SilverPalace_FProperty_Native_Use_IDA_<timestamp>.txt`; the report is printed and copied to the macOS clipboard.
- **Execution status: PREPARED_NOT_RUN.** The assistant has not run the script inside the user's IDA database. No native-use finding is claimed yet.
- `FPropertyLayoutValidated=NO` remains mandatory. Owner/link offsets remain unnamed candidates pending manual review of native disassembly and confirmation of complete data flow.

### User run instruction / next step

- Download this exact immutable source into `/tmp/ffield_native_use_ida_probe.py` using the pinned raw URL, then run that exact local file in the existing IDA database through **File → Script file…**. Do not execute it with the system Python; it imports IDA modules.
- Review whether the code actually loads owner heads and walks FField link chains, whether pointers alias, and whether the same address participates in multiple semantic lists. Only after the native use and caller/callee context agree may a supported hypothesis be promoted or an incremental IDA rename be considered.
- If the output is incomplete or a particular offset is missed because it uses register-index addressing, use a narrow follow-up trace around a specific identified function; do not start another broad core scan.
- Keep results scoped to the existing core build 1.0.0.31. Do not assume the same offsets or code paths are valid for app build 1.0.0.33.


## CP23 user run results — static IDA offset scan complete, native semantics unresolved (2026-12-20)

### Preserved user report

- User uploaded the IDA report as `SilverPalace_FProperty_Native_Use_IDA_20261220_160412.txt`.
- The initial upload was at repository root, which violates the strict root-layout rule. Before deleting that misplaced copy, the report was copied to the canonical path `archive/reports/ida/SilverPalace_FProperty_Native_Use_IDA_20261220_160412.txt`; target and original Git blob SHA matched exactly (`fa0268e45c1e72a24fcbeb0b19c6846245f373e0`), and the fetched contents were identical (163,849 bytes/characters). Only after this exact readback was the root copy deleted.
- Repository root was then verified as exactly `archive/` and `j.txt`; recursive tree `truncated=false`, 301 entries. `j.txt` remains blob `373cef88ca2876c342b2a778cafdeff4b2d68986`.
- This is the raw IDA report. No separate terminal transcript was uploaded or inferred.

### Execution identity and counts

- Report confirms `ExpectedImageBase=ActualImageBase=0x100000000` and input file is the PlayCover `SilverPalaceClient` executable.
- `FunctionsEnumerated=1,040,837`; `InstructionsDecoded=40,178,172`; `FunctionScanErrors=0`; `FunctionsWithCandidateOffsetReferences=208,124`.
- Candidate offset read/write totals (functions count in parentheses):
  - Owner +0x50: 170,187 reads / 133,186 writes (129,945 functions).
  - Owner +0x70: 83,509 / 67,775 (64,230).
  - Owner +0x78: 33,318 / 28,995 (30,556).
  - Owner +0x80: 64,491 / 54,932 (52,424).
  - Owner +0x88: 59,381 / 52,363 (39,486).
  - FField +0x48: 99,509 / 64,630 (72,792).
  - FField +0x50: 170,187 / 133,186 (129,945); expected same count as owner +0x50 because the same displacement is deliberately included in both role groups.
  - FField +0x58: 51,883 / 40,105 (45,359).
  - FField +0x60: 125,878 / 89,949 (90,083).
- The simple same-register-within-16-instructions heuristic reported 2,347 owner-to-link windows. All 20 owner-offset × link-offset matrix cells had nonzero counts, not a clean one-to-one mapping:
  - owner +0x50 → links +0x48/+0x50/+0x58/+0x60: 201/270/218/211 windows.
  - owner +0x70 → links +0x48/+0x50/+0x58/+0x60: 189/85/67/124.
  - owner +0x78 → links +0x48/+0x50/+0x58/+0x60: 98/114/83/88.
  - owner +0x80 → links +0x48/+0x50/+0x58/+0x60: 104/51/82/83.
  - owner +0x88 → links +0x48/+0x50/+0x58/+0x60: 49/48/86/96.
- The report retained only the first 80 pair examples and the first 80 self-based link-load examples; the related-name list contains 3,112 matches but only prints the first 120, truncated in ascending address order.

### Critical interpretation — not native-use proof

- The register-pair heuristic does not track intervening register clobbers, control-flow paths, object provenance/type, pointer width/extension or whether the loaded value is actually used as the next object's base. The presence of the same architectural register number within 16 instructions is insufficient to establish pointer flow.
- Concrete false-positive examples are visible in the report:
  - In `sub_1000FEB40`, a byte read `LDRB W8, [X10,#0x50]` is paired with a later `LDR X8, [X8,#0x48]`; the first load is a byte field, not evidence that an owner-head pointer was loaded.
  - `sub_1006D782C` is named `_plcrash_async_thread_state_get_reg`; its consecutive +0x48/+0x50/+0x58/+0x60 loads are switch/jump-table cases, not FProperty link traversal.
  - The report also includes `-[PLCrashReport initWithData:error:]` and other third-party/Swift runtime code touching the same generic offsets.
- Candidate offsets are common object/member displacements across a very large binary. Raw occurrence totals, same-register pairs and self-based loads cannot distinguish Unreal FField objects from unrelated C++/Objective-C/Swift structures.
- The first retained pair samples are ordered by function EA and dominated by low-address framework/runtime functions; the capped sample set is therefore not a representative sample of the high-scoring candidate functions.
- The related-name filter uses broad substrings such as `link` and `field`, so its 3,112 matches are not a validated list of Unreal Reflection functions; the printed first 120 are mostly unrelated SDK/framework symbols.
- Therefore CP23 completed as a broad **offset census**, but did not identify trustworthy native FProperty use sites or confirm any owner/link semantics. No offset-to-member names are promoted; no function names/comments/types/bytes were changed in IDA. Keep `FPropertyLayoutValidated=NO`.

### Next step

- Do not repeat the broad scan and do not treat CP23's 2,347 register windows as semantic links.
- Prepare a narrow read-only IDA trace that anchors itself in UE Reflection context first: existing UE/Reflection IDA names, strings/xrefs mentioning `FProperty`, `FField`, `UStruct`, `ChildProperties`, `PropertyLink` and related property classes, plus known reflection accessors already present in the persistent IDB. For each rooted function, emit full local disassembly/decompiler context, direct callers/callees and the exact offset loads/stores; retain only sites where the same object base and actual loop/dataflow are established.
- Use current IDB names and known function hypotheses; do not make up names or reapply the historical manifest. Keep any future rename operation a separate incremental delta after the function's behavior is actually confirmed.
- The current CP23 broad candidate functions (e.g. `sub_108A6B280`, `sub_10849CE80`, `sub_10153FC50`, `sub_1058FA2AC`) are only triage leads; their bodies have not yet been reviewed and they must not be renamed or assumed to be Unreal functions.
- The CP23 report's input is the PlayCover `SilverPalaceClient` path, but it does not record `CFBundleShortVersionString`, `CFBundleVersion`, Mach-O UUID or binary hash. Therefore the IDA image's exact app build is NOT established and no `1.0.0.31` IDA-image/core pairing is proven yet. CP24 must read the adjacent `Info.plist`; compare version/build before using CP23 addresses to interpret core 1.0.0.31. Do not generalize to app 1.0.0.33.

## CP24 — Unreal Reflection anchor IDA probe prepared (not run) (2026-12-20)

### Source and immutable revision

- Added `archive/source/tools/core_sdk_explorer/ffield_reflection_anchor_ida_probe.py`.
- Immutable source commit: `a6dfd4f0d6cf859a8add88f5baf13496adea9d6a`; Git blob: `a736255c2b2dc34966e363e15c31b0c33515179b`.
- Source readback from current `main` matches the exact Git blob; 18,087 UTF-8 bytes / 495 lines. The assistant-side container could not fetch raw.githubusercontent.com due DNS restrictions, so an assistant-side `py_compile` result is NOT claimed. The user run block should verify the Git blob and use `python3 -m py_compile` (which only parses/compiles and does not import IDA modules) before opening it in IDA.
- Script expects image base `0x100000000` and is for IDA Pro 9.4 ARM64.

### Purpose and scope

- CP24 follows CP23's false positives by finding UE Reflection anchors first, not by repeating a full instruction/displacement census.
- Searches IDA strings for specific Unreal reflection tokens: `FProperty`, `FField`, `UStruct`, `UClass`, `UFunction`, `ChildProperties`, `PropertyLink`, common property subclasses, `Offset_Internal`, `ElementSize`, `ArrayDim`, and related helper identifiers.
- For each matching string, emits the exact string EA/text, token matches, data xrefs, source instruction and containing function where present.
- Enumerates existing IDA names using reflection-specific needles; broad generic `link`/`field` matching is avoided.
- Selects functions referenced by reflection strings and existing names. CP23's ten highest-scoring candidate functions are added only as explicit triage leads, never as assumed Unreal Reflection code.
- For up to 100 selected functions, emits exact candidate-displacement sites and local disassembly windows, string-xref context, direct callers/callees and existing function comments. Hex-Rays pseudocode is attempted for at most the top 35; unavailable/error states are reported.
- Reads the input binary path, file size/mtime and the adjacent bundle `Info.plist` keys `CFBundleIdentifier`, `CFBundleName`, `CFBundleShortVersionString`, `CFBundleVersion` to establish the actual app build represented by the current IDA input.
- The report copies to clipboard and is written to `/tmp/SilverPalace_Reflection_Anchors_IDA_<timestamp>.txt`.

### Safety and limitations

- Static IDA database only. No process attach, live-memory read, game write, byte patch, IDB rename, comments, type changes or structure mutation.
- No historical rename manifest is applied. Existing persistent IDB naming is read only.
- It inspects only the current IDA input's strings, names and selected functions; missing strings/xrefs do not prove that a capability or structure is absent. Optimized code, indirect references and stripped strings may require separate narrow follow-up.
- Candidate offsets are printed as raw displacements with their instruction context; CP24 does not assign Unreal member names and does not promote CPF bit meanings.
- `FPropertyLayoutValidated=NO` remains mandatory.

### Execution status and next step

- **Status: PREPARED_NOT_RUN.** The assistant has not executed this source in the user's active IDA database.
- Download the exact immutable source, verify Git blob `a736255c2b2dc34966e363e15c31b0c33515179b`, run `python3 -m py_compile` as a syntax-only check, then execute that exact local file in the existing IDA database via **File → Script file…**. Do not run it as a normal Python program; it imports IDA modules.
- Review `Info.plist` version/build first. CP23's report did not record bundle version, Mach-O UUID or binary hash, so the exact version of its IDA input is unknown. Do not call it a proven 1.0.0.31 IDA/core pairing until the bundle metadata confirms it.
- Then review strings/xrefs and pseudocode to identify genuine Unreal Reflection functions. Continue to treat CP23's offset pairs as untrusted triage only; inspect real object-base data flow, loops and callers/callees before any semantic naming.

## CP24 user run results — UE Reflection anchors found; targeted follow-up needed (2026-12-20)

### Preserved user report and execution identity

- User uploaded `SilverPalace_Reflection_Anchors_IDA_20261220_163016.txt` (10,245 lines, 564,429 chars as fetched; Git blob `a433e9d35dae89ae09f765778c11ea6999a7e52b`). It was initially at repository root; copied to `archive/reports/ida/SilverPalace_Reflection_Anchors_IDA_20261220_163016.txt`, fetched back and compared exactly with the root source, then the root copy was deleted. No terminal transcript was uploaded or inferred.
- Input image base: `0x100000000`; input path is the PlayCover `SilverPalaceClient` executable; input file size 223,521,760 bytes.
- Adjacent `Info.plist`: `CFBundleIdentifier=com.elementagames.silverpalace.apple`, `CFBundleName=Silver Palace`, `CFBundleShortVersionString=1001.0.1`, `CFBundleVersion=1`. This confirms the bundle metadata visible at CP24 time, but the IDA input binary hash/Mach-O UUID were not captured, and these fields alone do not prove which internal game build corresponds to the existing 1.0.0.31 core. Keep the IDA-image/core version pairing unconfirmed.
- `STRING_ENUM_STATUS=COMPLETE`; 170 string anchors; 53 functions directly referenced by those string xrefs; 14 existing reflection-related IDA names; 77 functions selected for context; all 10 CP23 triage EAs were present. The scan did not mutate IDB.
- Hex-Rays pseudocode was attempted only for the first 35/77 selected functions. Consequently, the existing `HYP_UStruct_FindFieldByName` was inspected in disassembly/call context only; it was not decompiled in CP24. This is a material coverage limitation, not evidence that pseudocode is unavailable.

### Concrete Unreal Reflection anchors

- String `FField::AddCppProperty` at `0x10A8E8998` has a single data xref at `0x10B62EC78`, with no containing function reported. It is an anchor for further data/vtable analysis, not a confirmed call site.
- The following `FProperty` method-name strings are each referenced by a small function which reports `Pure virtual not implemented (%s)` in `Runtime/CoreUObject/Public/UObject/UnrealType.h`. Decompiler lines and method labels agree:
  - `sub_1013843C8` → `FProperty::GetCPPType` (header line 263).
  - `sub_10138441C` → `FProperty::GetCPPTypeForwardDeclaration` (line 266).
  - `sub_101384470` → `FProperty::Identical` (line 394).
  - `sub_1013844EC` → `FProperty::ExportText` (line 609).
  - `sub_101384528` → `FProperty::ImportText` (line 610).
  - `sub_101384588` → `FObjectPropertyBase::GetCPPTypeCustom` (line 2588).
- These functions are supported as pure-virtual diagnostic stubs associated with those names; they are not the concrete implementations of the methods and contain no FProperty member-offset evidence.
- `sub_10139C710` references `FArrayProperty` and tail-branches to `sub_1012D6800`, passing registration metadata at `v0+184`, `v0+120`, flags `0x200000` / `0x208001`, and callback `sub_10137B0E8`.
- `sub_10139C768` references `FObjectPropertyBase` and tail-branches to the same `sub_1012D6800`, passing metadata at `v0+232`, `v0+104`, flags `0x4000000` / `0x4008001`, and callback `sub_101382050`.
- `sub_10132AE30` references `FFieldPathProperty` and tail-branches to `sub_1012D9708`, with metadata at `v1+544`, flags `0x10000000000000` / `0x10000000008001`, and callback `sub_1012DB9E4`.
- `InitFunc_515` registers numerous legacy `/Script/CoreUObject` `U*Property` classes (including UObjectPropertyBase, UBoolProperty, UByteProperty, UClassProperty, UMapProperty, UStructProperty, UUInt16Property, UUInt32Property, UUInt64Property, UWeakObjectProperty and other legacy classes) through `sub_10140D308`. Treat this as a legacy compiled-in registration table, not proof that the FField/FProperty owner-head candidate offsets correspond to these UProperty members.

### Existing `HYP_UStruct_FindFieldByName` use-site evidence

- `HYP_UStruct_FindFieldByName` at `0x1036244BC..0x1036246A4` has five direct callers: `sub_103624234`, `sub_103CE544C`, `sub_103CE5744`, `sub_103CE5838`, and `sub_1047B04C4`; it calls `sub_1036795AC` and contains an indirect call via `BLR X9`.
- Disassembly contains repeated loads `LDR X0, [X10,#0x50]` at `0x10362457C` and `0x1036245B4`, as well as `LDR X0, [X0,#0x18]` at `0x1036245BC` while following the candidate field pointer. In the context of the existing `HYP_UStruct_FindFieldByName` hypothesis and the previously validated FField header, this is direct support for the known `UStruct.ChildProperties` head at `+0x50` and `FField.Next` at `+0x18` in this lookup path.
- This does NOT establish any of the additional owner heads at +0x70/+0x78/+0x80/+0x88 or FProperty link slots +0x48/+0x50/+0x58/+0x60. Keep the function's `HYP_` prefix until the complete body and call chain are decompiled/reviewed; do not promote candidate member names.

### Exclusions / limitations

- Broad `ffield` string matching catches unrelated names such as `DepthOfField`; such matches must not be treated as Reflection anchors without exact context.
- Several FProperty method strings point to pure-virtual stubs; the presence of the string alone does not locate a concrete implementation or identify property-layout offsets.
- CP24 did not resolve the data-only xref cell for `FField::AddCppProperty`; the qword/table surrounding `0x10B62EC78` remains an explicit follow-up lead.
- `FPropertyLayoutValidated=NO` remains mandatory; no IDA names, comments, types, structures or bytes were changed.

### Next step

- CP25 should be a narrow read-only IDA trace rooted at `HYP_UStruct_FindFieldByName` (`0x1036244BC`), its five callers, callee `sub_1036795AC`, and the three registration thunks `sub_10139C710`, `sub_10139C768`, `sub_10132AE30` plus their target initializers. Explicitly decompile these regardless of selection score; emit full function disassembly and pseudocode.
- Inspect the data neighborhood and incoming/outgoing xrefs around the `FField::AddCppProperty` string reference cell `0x10B62EC78`, bounded to its actual IDA segment. Determine whether it is part of a method-name/vtable/metadata table and trace any owning data structure to code without assuming the result.
- Do not rerun CP23's broad displacement scan. Only interpret `+0x50` / `+0x18` within the confirmed lookup path; other candidate offsets require separate direct object-base and loop evidence.
- Keep current IDA input version distinct from core dataset version 1.0.0.31 until an exact executable hash/build identity is captured and compared.

## CP25 — targeted Reflection trace prepared (not run) (2026-12-20)

### Source and immutable revision

- Added `archive/source/tools/core_sdk_explorer/ffield_targeted_reflection_trace_ida_probe.py`.
- Immutable source commit: `4bf0866e81d1d465647e37decc4ec5eccfe52309`; Git blob: `06e8b19ca47994195f6f54916c06edab2e23c2d3`.
- Source readback from current `main` matches the exact Git blob (15,579 characters / 424 lines). Assistant-side py_compile was not run; the user run block must run `python3 -m py_compile` before executing inside IDA.
- Designed for the current IDA Pro 9.4 ARM64 database with image base `0x100000000`; refuses address-based inspection if it differs.

### Scope

- Inspects the `HYP_UStruct_FindFieldByName` function at `0x1036244BC`, its five direct callers (`0x103624234`, `0x103CE544C`, `0x103CE5744`, `0x103CE5838`, `0x1047B04C4`) and direct callee `0x1036795AC`.
- Inspects `FArrayProperty` and `FObjectPropertyBase` registration thunks (`0x10139C710`, `0x10139C768`), `FFieldPathProperty` thunk (`0x10132AE30`), registration dispatchers (`0x1012D6800`, `0x1012D9708`) and the three corresponding initializer callbacks.
- For each known target emits up to 700 instructions of disassembly, exact candidate displacement operands, direct callers/callees and Hex-Rays pseudocode (up to 26,000 chars). Unlike CP24, the targeted functions are explicitly selected for decompilation independent of string/name score.
- Inspects the actual IDA segment containing the data xref cell `0x10B62EC78` for `FField::AddCppProperty`, dumping a bounded ±0x80-byte qword neighborhood, target names/strings and xrefs to the cells and pointed-to values.
- Re-reads the current input `Info.plist` and binary file size/mtime for version context.

### Safety and limitations

- Static IDA database only. No process attach, live-memory read, game write, patch, rename, comments, type changes or structure mutation.
- The data-neighborhood scan is bounded to the containing segment and the chosen ±0x80-byte region; it is not a global pointer search.
- It does not infer a property member name from a field offset or from a method-name string. A pure-virtual diagnostic stub is not a concrete method implementation.
- `FPropertyLayoutValidated=NO` remains mandatory.

### Execution status and next step

- **Status: PREPARED_NOT_RUN.** The assistant has not executed CP25 in the user's active IDA database.
- Download this exact immutable source, verify Git blob `06e8b19ca47994195f6f54916c06edab2e23c2d3`, run `python3 -m py_compile`, then execute the same local file using **File → Script file…** in the existing IDA database. Do not execute it as a normal Python program; it imports IDA modules.
- CP25 should determine whether the existing `HYP_UStruct_FindFieldByName` hypothesis is correct end-to-end, expose the registration dispatcher's full data flow, and identify what data structure owns the `FField::AddCppProperty` method-name pointer cell.
- Keep any eventual IDA rename/comment promotion separate and incremental, only after full pseudocode and direct call/dataflow evidence establish the behavior.
- Do not repeat CP23's broad displacement census. Other candidate heads/links remain unresolved. Keep the existing core 1.0.0.31 versus current IDA input version association explicitly unconfirmed until an exact executable identity is captured.


## CP25 user result reviewed — targeted Reflection lookup, property registration and diagnostic source record (2026-12-20)

### Preserved raw report and repository state

- User uploaded `SilverPalace_Reflection_Targeted_Trace_IDA_20261220_163757.txt` (4,162 lines; Git tree size 192,939 bytes; Git blob `93be81275c52a609d4c511ae4a61dd33bedb608e`).
- It was initially uploaded at repository root. The full UTF-8 content was copied into `archive/reports/ida/SilverPalace_Reflection_Targeted_Trace_IDA_20261220_163757.txt`; readback returned the same Git blob SHA, then the misplaced root copy was deleted. No separate terminal transcript was uploaded or inferred.
- Canonical report: https://github.com/skirkzhdimenya-source/neznay/blob/main/archive/reports/ida/SilverPalace_Reflection_Targeted_Trace_IDA_20261220_163757.txt
- Current main after move: `1de4645b690c03910aa8697152ec3e3a8cdeb652`. Recursive tree: 305 entries, `truncated=false`; root exactly `archive/` and `j.txt`; `j.txt` blob unchanged at `373cef88ca2876c342b2a778cafdeff4b2d68986`.

### CP25 run identity and safety

- IDA image base `0x100000000`; input binary size 223,521,760 bytes; bundle `com.elementagames.silverpalace.apple`; `CFBundleShortVersionString=1001.0.1`, `CFBundleVersion=1`.
- Exact Mach-O UUID and executable hash were not collected. Do not equate this IDA image with the core dataset's internal 1.0.0.31 build or the later 1.0.0.33 build.
- 15 target functions were requested. Hex-Rays status was OK for the target functions; `sub_1047B04C4` pseudocode was truncated by the probe's 26,000-character cap (26,157 total). Do not treat that caller's report as a complete decompilation.
- Static IDA only. Report says `IDB_MODIFIED=NO`, zero renames/comments/patches/type changes, no process attach, no live-memory read and no game-memory write. `FPropertyLayoutValidated=NO` remains mandatory.

### Confirmed field-lookup behavior

- `HYP_UStruct_FindFieldByName` at `0x1036244BC..0x1036246A4` is now strongly confirmed as a UStruct field-name lookup routine, not merely an offset hypothesis:
  - It rejects a null requested name, initializes iteration state through `sub_1036795AC`, compares the requested FName against the FField name pair at `FField +0x20`, and returns the matching FField.
  - It advances through FField nodes by loading `FField +0x18` (Next).
  - The iterator helper seeds the first node from `UStruct +0x50` (ChildProperties).
  - It checks FFieldClass flags through `FFieldClass +0x10` using mask `0x4018001`, and applies an additional byte-flag filter at `FField +0x3B` bit 5. The meanings of these flag bits are not decoded here.
  - The helper records options from the third argument bits; observed behavior gates superclass traversal through virtual slot `+0x2D0`, a secondary 16-byte-stride pointer/count sequence at `UStruct +0x358/+0x360`, and the deprecated-field filter. Do not assign named enum constants or a definitive member name to the secondary sequence yet.
- Therefore `UStruct.ChildProperties +0x50`, `FField.Next +0x18`, and the already established `FField.Name +0x20` are directly corroborated together by full lookup/helper pseudocode. This evidence is scoped to the current IDA input binary; no IDB rename has yet been applied.
- `sub_1036795AC` initializes the iterator state (owner, current ChildProperties head, index and traversal/filter bits) and handles next-structure/interface-list transitions. Its role is supported strongly enough for a semantic name in the next incremental IDA naming pass.
- Five direct callers were confirmed: `sub_103624234`, `sub_103CE544C`, `sub_103CE5744`, `sub_103CE5838`, and `sub_1047B04C4`. The latter contains `CopyPropertiesForUnrelatedObjects: Old/New` diagnostic strings, but its pseudocode is truncated; do not promote its name from this trace alone.
- Planned incremental IDA delta (not yet applied): rename `0x1036244BC` to `UStruct_FindFFieldByName` and `0x1036795AC` to `UStruct_InitFieldIterator`, with comments recording the exact evidence and remaining unknown flag semantics. Apply only if current IDB names are still the expected HYP_/generic names; preserve any analyst-owned names. After successful IDA verification, update the cumulative rename registry and verify only these delta entries.

### Property registration path — useful but not FProperty layout proof

- `sub_10139C710` (`FArrayProperty`) forwards descriptor storage at `v0+184`, type name, flags `0x200000` / `0x208001`, another metadata address at `v0+120`, and callback `sub_10137B0E8`.
- `sub_10139C768` (`FObjectPropertyBase`) forwards `v0+232`, type name, flags `0x4000000` / `0x4008001`, `v0+104`, and callback `sub_101382050`.
- `sub_10132AE30` (`FFieldPathProperty`) forwards `v1+544`, type name, flags `0x10000000000000` / `0x10000000008001`, the incoming argument, and callback `sub_1012DB9E4`.
- `sub_1012D6800` is a one-instruction forwarding thunk to `sub_1012D9708`. The latter is the shared generic registration-descriptor path: it initializes a record from name/flags/metadata/callback arguments, parses the type name, appends the descriptor to a global growable array (`qword_10D21A500`, count/capacity state at `qword_10D21A508`), and inserts it into a global lookup structure (`qword_10D21A840`).
- The three callbacks allocate distinct descriptor-like objects (128 bytes for the array path; 120 bytes for object and field-path paths), initialize vtables/metadata and return. Their exact C++ names and full descriptor member semantics remain unresolved.
- This is evidence for a shared FProperty type-registration system, not evidence that owner offsets `+0x70/+0x78/+0x80/+0x88` or FProperty link slots `+0x48/+0x50/+0x58/+0x60` have particular member names. Keep `FPropertyLayoutValidated=NO`.

### FField::AddCppProperty data-anchor result

- The string pointer cell `0x10B62EC78` contains a pointer to the `FField::AddCppProperty` string at `0x10A8E8998`; its only direct cell xref is an address load at `0x1012DA2B0` inside `sub_1012DA2A8`.
- The adjacent qword record includes a pointer to `./Runtime/CoreUObject/Private/UObject/Field.cpp`, a packed-looking value `0x10000021F`, and pointer `0x10D213940`. Neighboring records reference `FieldPath.cpp` and diagnostic strings such as `Serialized null owner for property` and `Failed to resolve property owner from Property`.
- This neighborhood is more consistent with generated assertion/diagnostic source metadata than a vtable or method implementation table, but the schema is not proven. The xref only proves that `sub_1012DA2A8` loads the string address; it does not prove a call or implementation of `FField::AddCppProperty`.
- `sub_1012DA2A8` itself was not among the 15 decompiled targets. Next narrow trace should inspect this function and its callers/callees to establish what consumes the source-record pointer and whether it is an assertion/log helper.

### Next step

1. Produce a small incremental IDA pass that applies and verifies only the two supported semantic renames above, after checking current names in the persistent IDB. Add short repeatable comments with the evidence and note unresolved filter bits/secondary sequence semantics. Update the cumulative rename manifest only after successful IDA verification.
2. In the same narrow pass (or a tightly scoped follow-up), inspect `sub_1012DA2A8` around `0x1012DA2B0`, its full pseudocode and direct callers to identify the diagnostic/source-record consumer. Do not label the record as a vtable or an AddCppProperty implementation without this evidence.
3. Do not repeat CP23's broad offset scan. Keep all other owner-head/FProperty-link candidates unpromoted; keep `FPropertyLayoutValidated=NO`. Preserve the IDA/core binary version mismatch as unresolved until UUID/hash evidence exists.


## CP26 source prepared — guarded IDA naming delta, binary identity and AddCppProperty diagnostic consumer (2026-12-20)

### Immutable source and verification

- Added `archive/source/tools/core_sdk_explorer/ffield_registration_diagnostic_ida_probe.py`.
- Source commit: `ee83323d98f79aedf697c55ae018a8784cc5f209`.
- Exact Git blob from `fetch_file`: `5fe2b06143a6af06f83cbaedab3f160232060f02`; 22,258 characters.
- The immutable raw URL was fetched separately from the commit-pinned file URL; both returned exactly the same 22,258-character content (`EXACT_CONTENT_MATCH=true`). The source path is therefore pinned and readback-verified. The earlier helper comparison against `created.result.content_sha` was not meaningful because GitHub's `create_file` response schema returns only `commit_sha`; it does not return a `content_sha`.
- Syntax compilation has NOT yet been run in the user's environment or the assistant's container. The required user Terminal step is `python3 -m py_compile` on the downloaded source before executing it in IDA.

### Planned guarded IDA naming delta (not applied yet)

The script uses marker `[SP-CORE-SDK-CP26]`, verifies the image base, checks each current name against the expected previous name or a generic IDA name, preserves any analyst-owned non-generic name, checks name collisions, applies only the 10 explicit entries below, writes evidence comments, and verifies the final name/comment for each applicable entry:

- `0x1036244BC` → `UStruct_FindFFieldByName` (current expected `HYP_UStruct_FindFieldByName`).
- `0x1036795AC` → `UStruct_InitFieldIterator` (current expected `sub_1036795AC`).
- `0x1012D9708` → `FProperty_RegisterTypeDescriptor`.
- `0x1012D6800` → `FProperty_RegisterTypeDescriptor_Thunk`.
- `0x10139C710` → `FArrayProperty_RegisterTypeDescriptor`.
- `0x10139C768` → `FObjectPropertyBase_RegisterTypeDescriptor`.
- `0x10132AE30` → `FFieldPathProperty_RegisterTypeDescriptor`.
- `0x10137B0E8` → `FArrayProperty_CreateRegistrationDescriptor`.
- `0x101382050` → `FObjectPropertyBase_CreateRegistrationDescriptor`.
- `0x1012DB9E4` → `FFieldPathProperty_CreateRegistrationDescriptor`.

The first two names reflect the CP25-confirmed lookup/iterator roles. The remaining eight reflect the CP25-verified shared property-type registration path and its three type-specific registration thunks/callbacks. Exact internal callback descriptor C++ class/member names and option-bit enum names remain unresolved. The script must report renamed/already-correct/skipped/collision/comment-error/verified counts; it must not overwrite a different analyst-owned non-generic function name. The cumulative rename recovery manifest is NOT modified now; only add these entries after the user runs the script and the report verifies the IDB changes.

### Additional CP26 read-only diagnostics

- Re-inspects the current IDA input executable and records SHA-256 plus LC_UUID (supports thin Mach-O and common FAT ARM64 input), alongside bundle metadata. This will give a stable identity for the actual IDA image; it does not retroactively identify the separate 1.0.0.31 core dataset.
- Re-inspects a bounded qword/xref neighborhood around `0x10B62EC78` and fully disassembles/decompiles `sub_1012DA2A8`, the function that loads the `FField::AddCppProperty` string address. Purpose: determine whether the qword record is consumed by an assertion/log/source-location helper or another mechanism. Do not assume it is a vtable or method implementation.
- Output path: `/tmp/SilverPalace_Reflection_Registration_Diagnostic_IDA_<timestamp>.txt`; copies full report to clipboard.

### Safety and status

- **Status: PREPARED_NOT_RUN.** Do not claim any CP26 rename/comment was applied until a user report shows the resulting final names and verified comments.
- Static IDA only. The explicit IDB mutation surface is limited to 10 function names and evidence comments. No code bytes, type info, structures, app binary, process memory, live memory or game memory are modified. `FPropertyLayoutValidated=NO` is retained.
- Source readback was compared across the immutable raw URL and Git file API; local `py_compile` remains outstanding.
- Next: download the exact immutable source, verify Git blob `5fe2b06143a6af06f83cbaedab3f160232060f02`, run `python3 -m py_compile`, then use IDA **File → Script file…** on `/tmp/ffield_registration_diagnostic_ida_probe.py`. After the result arrives, persist the full report under `archive/reports/ida/`, validate exact changed IDB names/comments, then update only those entries in the cumulative rename registry and Issue #1.


## CP26 user result reviewed — nine IDA name/comment updates verified; binary identity recorded (2026-12-20)

### Preserved user result

- User pasted the complete CP26 console report in chat. Preserved at `archive/reports/ida/SilverPalace_Reflection_Registration_Diagnostic_IDA_Chat_Transcript_20261220.txt`.
- This is explicitly a normalized `Chat_Transcript` of the user-pasted text, not claimed to be byte-identical to the local IDA report file. The report path was read back from current `main`; Git blob `edcd77fcfcd2f1bd58e9c309d3009d05e01994a9`; 18,271 characters.

### CP26 applied IDA delta

- Image base check passed at `0x100000000`.
- Script requested 10 incremental name/comment changes. Nine were renamed and their final name/comment checks reported `verified=True`; counters: RENAMED=9, ALREADY_CORRECT=0, SKIP_NON_GENERIC_EXISTING_NAME=1, SKIP_NOT_FUNCTION=0, NAME_COLLISION_OR_ERROR=0, COMMENT_ERRORS=0, VERIFIED=9.
- Successfully applied and verified:
  - `0x1036244BC` → `UStruct_FindFFieldByName` (promoted from `HYP_UStruct_FindFieldByName`).
  - `0x1036795AC` → `UStruct_InitFieldIterator`.
  - `0x1012D9708` → `FProperty_RegisterTypeDescriptor`.
  - `0x10139C710` → `FArrayProperty_RegisterTypeDescriptor`.
  - `0x10139C768` → `FObjectPropertyBase_RegisterTypeDescriptor`.
  - `0x10132AE30` → `FFieldPathProperty_RegisterTypeDescriptor`.
  - `0x10137B0E8` → `FArrayProperty_CreateRegistrationDescriptor`.
  - `0x101382050` → `FObjectPropertyBase_CreateRegistrationDescriptor`.
  - `0x1012DB9E4` → `FFieldPathProperty_CreateRegistrationDescriptor`.
- `0x1012D6800` was deliberately not renamed: its existing name `j_FProperty_RegisterTypeDescriptor` was non-generic, so the guard preserved it instead of replacing it with `FProperty_RegisterTypeDescriptor_Thunk`. Do not add a different manifest name for this EA unless a separate explicit correction is justified and approved. This preserved name is an existing analyst/IDA state, not a CP26 failure.
- No rename collisions, missing functions or comment errors. User report states no byte patches, type/structure changes, process attach, live-memory read, game-memory write, app-binary change, or core capture/modification. `FPropertyLayoutValidated=NO` remains.

### Cumulative rename recovery manifest updated

- Updated `archive/source/tools/map_asset_inventory/chest_probe/ida_function_rename_manifest.json` from 107 to 116 entries by appending only the nine applied-and-verified CP26 delta names. The intentionally skipped `0x1012D6800` was not added.
- Manifest readback blob: `de21e0c09de7aa87d9ac9ebb94170f4c5c5051ea`; 116 JSON entries. Its `last_update` metadata records the CP26 immutable source commit/blob, Chat_Transcript path/type, nine verified entries, skipped pre-existing name, executable SHA-256 and Mach-O UUID.
- CP26 source: `archive/source/tools/core_sdk_explorer/ffield_registration_diagnostic_ida_probe.py`; immutable commit `ee83323d98f79aedf697c55ae018a8784cc5f209`; source blob `5fe2b06143a6af06f83cbaedab3f160232060f02`.

### IDA input binary identity

CP26 now provides a stable identity for the executable currently loaded in IDA:
- File size: 223,521,760 bytes.
- SHA-256: `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`.
- Mach-O LC_UUID: `149022EB-5FDB-350F-8818-F8AB7AE9DAA0` (`CPU_TYPE_0x100000C`, ARM64).
- Bundle ID: `com.elementagames.silverpalace.apple`; short version `1001.0.1`; bundle version `1`.
- This identifies the IDA input precisely. It still does not by itself establish a match to the historical core dump dataset described as internal build 1.0.0.31 or to later 1.0.0.33. Do not equate the builds without independently matching the relevant binary identity.

### FField::AddCppProperty source-record consumer

- `sub_1012DA2A8` is a 3-instruction function:
  - `ADRL X0, byte_10D5240C0`
  - `ADRL X1, off_10B62EC78` (the `FField::AddCppProperty` record)
  - tail branch `B sub_101071CF0`
- Hex-Rays gives `return sub_101071CF0(&byte_10D5240C0, &off_10B62EC78);`.
- The target `sub_101071CF0` is the next function to inspect; CP26 did not decompile it. This wrapper's direct-caller enumeration returned zero. Its address also appears as a function pointer in multiple data records, so the absence of direct code callers does not mean the wrapper is unused.
- The record neighborhood is consistent with diagnostic/source-location metadata: `FField::AddCppProperty`, `./Runtime/CoreUObject/Private/UObject/Field.cpp`, a packed-looking qword `0x10000021F`, an adjacent state pointer, and nearby `FieldPath.cpp` source/error strings (including “Serialized null owner for property” and “Failed to resolve property owner from Path”). This is still a structural interpretation, not a proven C++ record schema or vtable.
- Do not rename `sub_1012DA2A8` or `sub_101071CF0` until the callee and record consumers are traced.

### Next step

1. Inspect `sub_101071CF0` at `0x101071CF0`, its direct callers/callees and data usage around `byte_10D5240C0`. Determine whether it is an assertion/log/source-location helper and decode the record fields from how the callee reads them. Use a narrow IDA probe, not another broad scan.
2. Keep the existing `j_FProperty_RegisterTypeDescriptor` name at `0x1012D6800` unchanged unless direct evidence and explicit correction warrant a rename.
3. Keep all other owner-head/FProperty-link candidates unpromoted and `FPropertyLayoutValidated=NO`. Preserve the exact CP26 executable SHA/UUID as IDA image identity, but the IDA/core build relationship remains unresolved.


## CP27 — preliminary Reflection catalog export probe prepared (not run) (2026-12-20)

### Direction and immutable source

- This work returns to the primary Core SDK Explorer objective: build an offline read-only Reflection catalog from the already existing `~/sp.multikey.core` and committed UObject registry. The adjacent CP27 IDA-only trace of `sub_101071CF0` is deferred; it is not a prerequisite for the first catalog.
- Added `archive/source/tools/core_sdk_explorer/reflection_catalog_export_probe.py`.
- Final source commit: `de451173650e94c897408908f097c8f8c69d209a`.
- Final source blob: `621d67c00b2fc8f71f88d49b3fb093c4f9434acf`; readback length 18,919 characters / 465 lines.
- Parent dependency snapshot: `a96603482a4e0d2cab67befd72e5a72b3e0e4429`. The probe imports the existing validated read-only stack:
  - CP1 `core_address_space_probe.py`: `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`
  - CP3 `guobjectarray_discovery_probe.py`: `4bb17b8beb7ac35745a1a78aff1e6d4628077838`
  - CP10 `uobject_reflection_relationship_validation_probe.py`: `183eff7e3d98f88ed36b8a88d598b4f7a3437ce6`
  - CP14 `ustruct_childproperties_validation_probe.py`: `2baaf1dc62175827f23c89dff91f288f6d42b409`
  - CP15 `ffield_full_chain_validation_probe.py`: `a7d8212da067a503290b2f38f96cb7b2656da1ae`
  - CP18 `ffield_property_layout_candidate_validation_probe.py`: `b9a1fe2df393d12190e90522a1e9226dc0aebb86`
  - CP19 `ffield_property_semantic_relation_validation_probe.py`: `023c27669ffa2b44ee6883eddec4ed2cccfd5734`
- The source uses the existing registry dataset path `/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz`; it verifies the known core size and dataset size/SHA through the existing initialization code. No new capture, no live process access and no IDA mutation.

### Export contents and limits

- Intended output: gzip JSONL `/tmp/SilverPalace_Reflection_Catalog_Preliminary_<tag>.jsonl.gz` and text report `/tmp/SilverPalace_Reflection_Catalog_Preliminary_<tag>.txt`.
- Preliminary target population from the validated dataset: 8,576 UCLASS + 8,956 USCRIPTSTRUCT + 23,141 UFUNCTION = 40,673 type records, plus the 132,274 already traversed ChildProperties FField records; expected total 172,947 JSONL rows if all rows are readable.
- Type records contain registry index, object/class/Outer metadata and Outer path, direct SuperStruct reference, ChildProperties head and a bounded Next-chain listing, raw 0x60-byte type-header read window, and explicitly raw candidate header qwords/dwords. ChildProperties rows represent each object's direct recorded head/Next chain; inheritance flattening is not claimed here.
- Field records contain FName entry ID/raw number, FieldClass, tagged Owner, Next, raw FField flags, a 0x60-byte extension read window, all decoded scalar candidates, raw pointer slots and target classifications when a pointer matches a known ChildProperties FField or a UObject registry entry. The extension's enclosing allocation extent is not independently validated; bytes are retained as a raw candidate window. Nested container FFields outside the ChildProperties set remain pointer candidates in CP27 and are not yet emitted as separate field rows.
- The script does not name +0x30 ElementSize, +0x38 PropertyFlags, +0x44 Offset_Internal, owner +0x58 PropertiesSize, owner +0x5C alignment or any of +0x48/+0x50/+0x58/+0x60 link members as confirmed layout fields. It preserves those as candidate/raw data. The +0x28 type-header qword is emitted under a neutral raw name; no UFunction Next or other member meaning is asserted.
- UFunction parameter direction/return/out flags and Func pointer native/exec-thunk/Blueprint interpreter classification are not decoded by this initial exporter.
- It reopens the gzip JSONL and validates line endings, record type, sequential catalog_record_index and type/field totals. COMPLETE additionally requires exact coverage of all 40,673 expected UCLASS/USCRIPTSTRUCT/UFUNCTION records and 132,274 expected FFields, with no partial type rows or field/type read failures; otherwise it emits PARTIAL. The exporter itself always reports `FPropertyLayoutValidated=NO`.

### Validation and execution status

- GitHub readback confirms source blob `621d67c00b2fc8f71f88d49b3fb093c4f9434acf`; targeted source inspections confirm raw candidate labels, CP19 slots, and CP18 extension decoding agree.
- Assistant did not execute CP27 in a Mac environment and did not open the user's 11.7-GB core. Python syntax compilation, self-tests and actual core export remain **NOT RUN**.
- **Status: PREPARED_NOT_RUN.** The next user action is one Terminal wrapper that downloads all eight exact immutable source files, verifies each Git blob, runs `py_compile` and the CP27 synthetic self-tests, executes the export, and automatically archives the full report, full terminal log and gzip JSONL to canonical GitHub paths. It must keep probe exit and archive/readback status distinct and verify root layout, unchanged `j.txt`, and non-truncated recursive tree.
- Do not call the SDK export complete, do not claim a gzip artifact exists yet, and do not change `FPropertyLayoutValidated=NO` until the user supplies a successful run report.

### Next direction after CP27

- Review the exported catalog for representative Silver Palace classes/structs/functions (including `SPMapStatus`) and verify row counts, chain statuses, candidate target classes and any partial records.
- Build a subsequent focused stage for UFunction parameter flags/return values and Func classification using the raw field/type inventory; independently validate FProperty scalar/link semantics where concrete cross-checks are available.
- Only after these data gates are met, create the stable SDK JSON/JSONL model and move on to IDA association. Keep all findings scoped to the existing internal 1.0.0.31 core; the later executable identity is not proven to match it.


## CP27 first user run results — preliminary Reflection catalog emitted PARTIAL (2026-12-20)

### Execution and source identity

- User ran the immutable CP27 source `reflection_catalog_export_probe.py`; exact source blob `621d67c00b2fc8f71f88d49b3fb093c4f9434acf` was verified by the user's Terminal wrapper. All seven dependencies and the CP27 source hashes matched. `COMPILE_STATUS=0`; CP27 synthetic tests passed (NULL head, null-terminated chain, cycle, missing target and JSON serialization); `SELF_TEST_EXIT_STATUS=0`.
- Existing core and registry were used without modification: core 11,733,532,672 bytes; registry 61,276,873 bytes, SHA-256 `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`. Main slide `0x4D0000`; runtime UObject array `0x10DA05EB8`; FName controls 2/2; all selected UCLASS/USCRIPTSTRUCT/UFUNCTION reciprocal checks passed (40,673/40,673).
- Read-only counters: 696,977 requests, 696,977 successes, zero failed reads, 42,800,187 bytes returned. No new capture, process attach, live-memory read, game write or IDA mutation.

### Export counts and partial condition

- Exported all 40,673 expected reflected type records: UCLASS 8,576; USCRIPTSTRUCT 8,956; UFUNCTION 23,141.
- Exported all 132,274 expected unique ChildProperties FField rows; 32,726 owners represented.
- Gzip JSONL size 15,680,129 bytes; local SHA-256 `8332ff10758b1c3a93f940389e88b7fcebc51918059d6186e0c3ed36286d769e`. Local gzip test passed; full JSONL reopen/readback passed for 172,947 records, type/field counts and sequential record indices.
- Chain statuses in CP27: `NULL_HEAD=7,891`, `NULL_TERMINATED=32,779`, `TARGET_NOT_IN_EXPORTED_FIELD_SET=3`. Therefore exactly three type rows are PARTIAL; all other 40,670 type records have complete/null-head status. Type-header and field-extension reads had zero failures. `PROBE_STATUS=PARTIAL`, `PROBE_EXIT_STATUS=0`; `FPropertyLayoutValidated=NO` is unchanged.
- The three missing Next targets are not yet classified. Do not silently drop them, label them corruption, or claim the type graph is complete. Next diagnostic should report each affected owner/type address and the last included FField's name/class/owner/Next pointer, then determine whether the target is a nested FField, shared head, or another valid-but-unexported record.

### Archived artifacts and repository checks

- Raw report: `archive/reports/probes/SilverPalace_Reflection_Catalog_Preliminary_Report_20261220_163507_65540.txt`; 2,820 bytes; SHA-256 `8986c45a251e9fbc4f4915c5ea67b7654a75865d92fd7343bacc532443ecb4f2`; Git blob `1d25bf9f5f04c065ecd34211957a04c73b33a5f9`; report readback VERIFIED.
- Full terminal log: `archive/reports/probes/SilverPalace_Reflection_Catalog_Preliminary_Terminal_20261220_163507_65540.txt`; 7,020 bytes; SHA-256 `0baeeb457ba4e76289eb66c0307fefba389c1aeb61b95b74032a404e40544a09`; Git blob `fc1012651b67466dd918715f5b8d27a69744234e`; terminal readback VERIFIED.
- Preliminary dataset path on main: archive/data/SilverPalace_Reflection_Catalog_Preliminary_20261220_163507_65540.jsonl.gz; Git blob 3927ee3cd3fc3c4f0accf5996a09cba5c186b027. The subsequent local check reported DATASET_BYTE_IDENTITY=VERIFIED: local git hash-object, remote Git blob and expected blob all matched. Local SHA-256 remained 8332ff10758b1c3a93f940389e88b7fcebc51918059d6186e0c3ed36286d769e; gzip -t passed. No re-upload was needed.
- User-reported repository checks passed after the archive commits: root entries exactly `archive` and `j.txt`; `j.txt` blob unchanged at `373cef88ca2876c342b2a778cafdeff4b2d68986`; recursive tree `truncated=false`. Report commit `68d61c1ad570ad8fb03909f9dbd2f7c599803546`; dataset commit `20d2d6cae779dbdbb10261502dd4ce1a0c0eece7`; terminal commit `94a713e902f1de6df477e5b9fa5ac2a69fa65471`.

### Next step (initial follow-up completed; see CP27 gap diagnostic below)

1. Local/remote dataset identity comparison — **COMPLETE**: exact Git blob match, SHA-256 and gzip integrity verified.
2. Three-row diagnostic against the existing catalog — **COMPLETE**: all three rows are Default__-named objects with concrete object class names that satisfy the broad endswith("Class") fallback. The ChildProperties slot was read on these false-positive source objects; no FField nodes were traversed.
3. Do not attempt to repair these three Next chains. Audit all catalog type rows' object_class metadata before choosing the full corrected type population; then update the exporter filter and its expected counts. No core reread is needed for that audit.


## CP27 gap diagnostic reviewed — false-positive UCLASS selection identified (2026-12-20)

### Preserved user diagnostic and exact dataset identity

- The user ran the CP27 local-gzip diagnostic without rereading the core or rerunning the export.
- Diagnostic report: archive/reports/probes/SilverPalace_CP27_Gap_Diagnostic_20261220_164936_70439.txt; Git blob 7ca40893fe47243e610b244f368209a71b9af1ef; ARCHIVE_READBACK=VERIFIED.
- Full Terminal log: archive/reports/probes/SilverPalace_CP27_Gap_Diagnostic_Terminal_20261220_164936_70439.txt; Git blob 935069625da8ee8c982aa473dc9b4854df7fb4a3; ARCHIVE_READBACK=VERIFIED.
- The preliminary gzip local Git blob, remote Git blob and expected blob all equal 3927ee3cd3fc3c4f0accf5996a09cba5c186b027; local SHA-256 is 8332ff10758b1c3a93f940389e88b7fcebc51918059d6186e0c3ed36286d769e; DATASET_BYTE_IDENTITY=VERIFIED, GZIP_TEST_STATUS=0. The 172,947-row local JSONL readback and original 40,673 type / 132,274 FField counts were confirmed.

### Three diagnostic records

All three TARGET_NOT_IN_EXPORTED_FIELD_SET cases had zero traversed fields and Default__ object names:

| Registry index | Object name | object_class name from diagnostic | Address | Raw ChildProperties read |
|---:|---|---|---|---|
| 44,070 | Default__BlackboardKeyType_Class | BlackboardKeyType_Class | 0x791908FD0 | 0x38 |
| 44,117 | Default__BTDecorator_IsBBEntryOfClass | BTDecorator_IsBBEntryOfClass | 0x791924010 | 0xFF03000000000000 |
| 44,190 | Default__EnvQueryGenerator_ActorsOfClass | EnvQueryGenerator_ActorsOfClass | 0x788A1AC10 | 0x78CE62C10 |

The Default__ naming is consistent with class-default objects, but the diagnostic did not independently verify each UClass ClassDefaultObject pointer. Record them as Default__-named object instances; do not promote the CDO relationship beyond that evidence.

### Source-level root cause

- CP27 exports groups returned by CP10 uobject_reflection_relationship_validation_probe.py through CP14/CP15/CP19.
- CP10's classify_source(class_type) currently returns UCLASS when class_type is in UCLASS_TYPES or when (class_type or "").endswith("Class").
- In this registry, class_type is the concrete class name of the UObject being classified. The fallback therefore also catches ordinary instances of gameplay classes whose names end in Class, including all three Default__ rows above. Their class_type values are not in the explicit UCLASS_TYPES metaclass set.
- CP27 then reads raw offset +0x50 as UStruct.ChildProperties on those non-UStruct source objects. The resulting values are not validated FField heads. Because each head is outside the exported FField-address set, walk_field_chain returns TARGET_NOT_IN_EXPORTED_FIELD_SET with FIELD_COUNT=0.
- Thus these three anomalies are false-positive source-object classification, not evidence of a broken, shared, nested or corrupted FField Next chain. Do not alter the FField layout/chain parser to accommodate them. The diagnostic only establishes these three cases; an audit of every exported type row is still needed before claiming there are no other false-positive selections.

### Status and corrected next step

- The original CP27 run correctly reported PROBE_STATUS=PARTIAL for its selected input population, but its three partial rows are now explained as invalid UCLASS selections. The catalog is not yet a clean complete SDK inventory.
- Keep FPropertyLayoutValidated=NO. No scalar/link candidates are promoted. No extra core reads, new capture, process attachment, live-memory access, game write or IDA mutation occurred during this diagnostic.
- Next: use the already exported gzip JSONL only to audit all 40,673 reflected_type rows and their object_class metadata. Count and list every UCLASS candidate whose class object is not in the valid UClass metaclass family; check the corresponding owners among the 132,274 FField rows. Then correct CP27's source-object filter and revised expected counts. Prefer a catalog transformation from the byte-verified gzip where possible; reread the core only if the existing raw export cannot support the corrected output.


## CP28 — offline audit of CP27 type classification prepared (2026-12-20)

### Purpose and scope

The three CP27 partial rows were traced to CP10's broad UCLASS fallback: `class_type.endswith("Class")` also selects ordinary objects whose concrete class name ends in `Class`. CP28 performs a metadata-only audit of all 40,673 existing `reflected_type` rows and joins the 132,274 exported FField rows to their owner addresses. The intent is to quantify the real UCLASS candidates and identify all field-owner dependencies before changing the exporter.

### Immutable audit source

- Added `archive/source/tools/core_sdk_explorer/reflection_catalog_classification_audit.py`.
- Final source commit: `fcad9d4882e634d0cf7f84223133cf0d454d642e`.
- Git blob: `73cdd4c959b7388738f4691165fc7f6819451624`.
- Source readback: 16,217 characters / 361 lines; fetched again from main and SHA verified.
- No imports of CP10/CP14/CP19 and no core access. It reads only the known local CP27 gzip:
  `/tmp/SilverPalace_Reflection_Catalog_Preliminary_20261220_163507_65540.jsonl.gz`.
- Input integrity is pinned to 15,680,129 bytes and SHA-256 `8332ff10758b1c3a93f940389e88b7fcebc51918059d6186e0c3ed36286d769e`.
- It reports per-category concrete `object_class` histograms, explicit UClass metaclass matches vs suffix-only candidates, every suffix-only UCLASS row with address/path/Outer/class stub/ChildProperties candidate status, and joins FField Owner tag 1 to reflected type addresses and tag 0 to exported FField addresses.
- It does not modify the source catalog or promote any Unreal layout candidates. `FPropertyLayoutValidated=NO` is hard-coded into the report.

### Execution status

- **PREPARED_NOT_RUN.** The immutable script is committed and read back; user-side `py_compile`, synthetic self-tests, and the actual audit have not run yet.
- The Terminal wrapper must check the immutable source Git blob, compile, self-test, run against the exact existing gzip, and automatically archive its full report and Terminal log under `archive/reports/probes/`, with byte-identical GitHub readback plus root/`j.txt`/non-truncated-tree checks.
- No new core capture, process attachment, live-memory read, game write or IDA mutation.

### Next step

Run CP28 once. Review the complete concrete class histograms, all suffix-only rows, and FField-owner joins. Only then define a corrected source-object category filter and calculate the final expected type count. Do not rerun CP27 or reread the core unless the catalog proves insufficient.


## CP28 first attempt — audit blocked by source SyntaxError; preserved and corrected (2026-12-20)

### User result and exact status

- User ran the CP28 wrapper against the already existing CP27 gzip. Source blob check passed: `73cdd4c959b7388738f4691165fc7f6819451624`.
- Full compile failed at line 255 with `SyntaxError: unmatched ')'`. The initial report states `COMPILE_STATUS=1`; `SELF_TEST_EXIT_STATUS=NOT_RUN`; `PROBE_EXIT_STATUS=NOT_RUN`. Therefore **no classification audit ran**, and no class histogram / owner-join result exists yet.
- The report file is only the 130-byte failure receipt: `archive/reports/probes/SilverPalace_CP28_Classification_Audit_20261220_170101.txt`; Git blob `e16d12be074fc803c71eacaf70905a1589ccc99e`; readback VERIFIED.
- The Terminal tee log preserves the command output through the syntax error and `PIPE_EXIT_STATUS=0`: `archive/reports/probes/SilverPalace_CP28_Classification_Audit_Terminal_20261220_170101.txt`; Git blob `6dc817dc6f2cb384042e47fa2cc5c9a371846005`; readback VERIFIED. It does not contain later wrapper lines printed outside the tee pipeline.
- The complete user-pasted terminal result, including report/terminal archive commits and repository invariants, was separately saved as a normalized (not byte-identical) Chat_Receipt: `archive/reports/probes/SilverPalace_CP28_Classification_Audit_Chat_Receipt_20261220_170101.txt`; Git blob `fc74dafef86e233b6998b4808f4b1cab0fef2a38`; readback verified. No credentials were present.

### Source defect and fix

- The faulty line at the end of the initial `report = [ ... ` block closed it with `])` immediately before the source-class histogram loop. The correct closure is `]`; the later `report.extend([...])` closures remain `])`.
- Corrected immutable source is `archive/source/tools/core_sdk_explorer/reflection_catalog_classification_audit.py`.
- Fix commit: `6a3ff8119b0f9be9447c3e210f038d3dee01204a`.
- Corrected Git blob: `4442bd7e0784a7b41b25c8928850e2abe5013e2c`; read back from main, 16,216 characters / 360 lines.
- The corrected report-construction section was separately passed to Python's built-in `compile(..., "exec")`. Full-file `py_compile` on the corrected immutable source has **not** yet been run; the next user wrapper must verify it and stop before audit if it fails.
- No catalogue data has been changed. No core read, new capture, process attach, live-memory read, game write or IDA mutation.

### Next step

Rerun CP28 once using only the corrected immutable commit/blob above. The wrapper must verify the corrected source hash, run full-file `py_compile`, self-test, then audit the existing local gzip. Capture the entire wrapper output in the Terminal file, including the final archive statuses and repository checks; do not print archive status only after closing `tee`. Preserve the report and Terminal log automatically. Review the class histograms, suffix-only UCLASS rows and FField-owner joins only if `PROBE_EXIT_STATUS=0`. Keep `FPropertyLayoutValidated=NO`.


## CP28 second attempt — second syntax closure fixed; exact source compile and self-tests passed (2026-12-20)

### Second user result preserved

- The user ran the fixed CP28 commit `6a3ff8119b0f9be9447c3e210f038d3dee01204a`; source blob verification passed (`4442bd7e0784a7b41b25c8928850e2abe5013e2c)).
- Full-file compile stopped at line 258 with `SyntaxError: '(' was never closed`. Inspection showed the second report list (the UCLASS audit block beginning `report.extend([`) still ended with `]` rather than `])`. Thus this run also did not execute the audit: `COMPILE_STATUS=1`, `SELF_TEST_EXIT_STATUS=NOT_RUN`, `PROBE_EXIT_STATUS=NOT_RUN`. Do not infer any classification/owner-join outcomes from it.
- Failure receipt: `archive/reports/probes/SilverPalace_CP28_Classification_Audit_20261220_172020.txt`; Git blob `e16d12be074fc803c71eacaf70905a1589ccc99e`; byte readback VERIFIED.
- Tee-captured Terminal file: `archive/reports/probes/SilverPalace_CP28_Classification_Audit_Terminal_20261220_172020.txt`; Git blob `267fc7557198ef9a4ab53bcf27f0d4009e928f87`; byte readback VERIFIED. It ends before the wrapper's own final archive-readback and final status output.
- Complete user-pasted result: `archive/reports/probes/SilverPalace_CP28_Classification_Audit_Chat_Receipt_20261220_172020.txt`; Git blob `43c76ce6636d88016908d751fa493ce938c373e9`; readback verified. Explicitly a normalized Chat_Receipt, not a byte-identical local Terminal file.

### Corrected source and independent verification

- Corrected the second list closure at line 270 from `]` to `])`.
- Final source: `archive/source/tools/core_sdk_explorer/reflection_catalog_classification_audit.py`.
- Commit: `f0f4b5662972b169ed85a11bc603b5fb6d41d7f3`.
- Git blob: `304330f4c0cb6891fd40e02950f1bf67b461879d`; readback 16,217 Unicode characters, 360 lines.
- I reconstructed the fetched source bytes and verified the Git blob SHA-1 against the immutable source blob exactly; the byte count was 16,219 UTF-8 bytes.
- Full Python `compile(source, ..., "exec")` succeeded in Python 3.13.5. Executing the source namespace's `self_test()` passed all tests: explicit UClass metaclass set, exclusion of the three known concrete gameplay class names, and pointer parser. Output ended with `FULL_FILE_COMPILE=PASS`.
- This exact-source compile/self-test is valid evidence for the current blob. The user's Mac-side `py_compile` and actual catalog audit remain pending.
- No core read, new capture, process attach, live-memory read, game write or IDA mutation.

### Next step

Rerun the CP28 audit using only commit `f0f4b5662972b169ed85a11bc603b5fb6d41d7f3` / blob `304330f4c0cb6891fd40e02950f1bf67b461879d`. The user wrapper must still run `python3 -m py_compile` and self-test first, then process the pre-existing gzip only. Make sure the full shell result is captured and that report + Terminal log are read back byte-for-byte; any final output outside the Terminal file must be preserved as a Chat_Receipt. Review histogram/owner results only if `PROBE_EXIT_STATUS=0`. Keep `FPropertyLayoutValidated=NO`.


## CP28 completed — all type rows audited; UCLASS suffix false positives quantified (2026-12-21)

### User run and source verification

- The user ran the final immutable CP28 source against the already archived CP27 gzip. Source commit: `f0f4b5662972b169ed85a11bc603b5fb6d41d7f3`; expected and actual Git blob: `304330f4c0cb6891fd40e02950f1bf67b461879d`.
- Mac-side `py_compile` passed (`COMPILE_STATUS=0`). All three self-tests passed: explicit UCLASS set, false-positive class-name exclusion, and pointer parser. `SELF_TEST_EXIT_STATUS=0`; actual audit `PROBE_EXIT_STATUS=0`; `AUDIT_STATUS=COMPLETE`.
- The audit read only the pre-existing gzip `/tmp/SilverPalace_Reflection_Catalog_Preliminary_20261220_163507_65540.jsonl.gz` (15,680,129 bytes; SHA-256 `8332ff10758b1c3a93f940389e88b7fcebc51918059d6186e0c3ed36286d769e`). It did not read the core, create a capture, attach to the game, read live memory, write game memory, or change IDA.

### Complete classification results

- Input: 172,947 JSONL rows = 40,673 reflected type rows + 132,274 FField rows.
- CP27's original category counts were UCLASS 8,576; USCRIPTSTRUCT 8,956; UFUNCTION 23,141. Three type rows were PARTIAL; there were zero FField extension partial rows and zero duplicate type/field addresses.
- The explicit UCLASS metaclass set contains eight names: `Class`, `BlueprintGeneratedClass`, `WidgetBlueprintGeneratedClass`, `AnimBlueprintGeneratedClass`, `ControlRigBlueprintGeneratedClass`, `RigVMBlueprintGeneratedClass`, `MVVMViewModelGeneratedClass`, and `MVVMInstancedViewModelGeneratedClass`.
- 8,542 candidates match that explicit set. A further 34 records were included only because their concrete UObject class names end in `Class`; these cover 14 distinct class names. All 34 are false-positive source-object selections under CP27's current broad fallback. The three previously observed PARTIAL rows — `Default__BlackboardKeyType_Class`, `Default__BTDecorator_IsBBEntryOfClass`, and `Default__EnvQueryGenerator_ActorsOfClass` — are among those suffix-only records.
- The exact bug was verified in `archive/source/tools/core_sdk_explorer/uobject_reflection_relationship_validation_probe.py`: `classify_source(class_type)` currently accepts `class_type in UCLASS_TYPES or (class_type or "").endswith("Class")`. Here `class_type` is the concrete class name of the UObject being classified, so the suffix fallback admits ordinary instances such as SoundClass, LuaOverridesClass, MVVMViewClass and the three AIModule examples. Remove the fallback; do not change the FField parser to compensate.
- The owner join found all 132,274 FField Owner-tag-1 rows matching an exported reflected-type address; 0 unmatched owners and 0 owner-stub mismatches. No FField Owner-tag-1 row belongs to any of the 34 suffix-only candidates. The audit found 5,454 distinct explicit-UCLASS owners. Therefore dropping the 34 erroneous type rows does not orphan or require deleting any exported FField row.
- A filtered/reclassified projection of the existing catalog is expected to contain 8,542 UCLASS + 8,956 USCRIPTSTRUCT + 23,141 UFUNCTION = 40,639 type rows, plus all 132,274 FField rows, for 172,913 JSONL rows. The three false PARTIAL type rows should disappear, leaving zero partial type rows. Treat these as deterministic projection targets to recheck in the next offline pass, not as a newly exported core snapshot.
- `FPropertyLayoutValidated=NO` remains. CP28 does not establish FProperty scalar offsets, pointer/link offsets, UFunction parameter flags, return/out/parm semantics, or native implementation addresses.

### Archived evidence and integrity

- CP28 report: `archive/reports/probes/SilverPalace_CP28_Classification_Audit_20261221_042650.txt`; Git blob `1001fc5db27c6d7a4ef7c847fa7490dc1cc83ec0`; 17,704 bytes; SHA-256 `b735316081fd40c47962f4e44b57ac1d8afeebde72e67aafd400deebd1d33086`; remote readback VERIFIED.
- CP28 Terminal log: `archive/reports/probes/SilverPalace_CP28_Classification_Audit_Terminal_20261221_042650.txt`; actual archived Git blob `a836b669fc5591f714155096b31dc687c4decf1b`; remote readback VERIFIED.
- Note a wrapper bookkeeping defect: the pasted Terminal output reports `TERMINAL_LOCAL_GIT_BLOB=413ad6bcaf2f6972995c7d25a5070777a722a44d` and SHA-256 `4098ca39fd6755dc9f8d3bd5751f49c0772e90e7dd90843b21a71e11865fd625`, but the actual uploaded/verified remote blob is `a836b669fc5591f714155096b31dc687c4decf1b`. The Terminal file was appended after its displayed local checksum was computed; the upload step recomputed the actual blob and its byte readback passed. For future wrappers, seal the Terminal log before calculating its size/hash/blob, and never append to it after hashing.
- Complete user-pasted console result: `archive/reports/probes/SilverPalace_CP28_Classification_Audit_Chat_Receipt_20261221_042650.txt`; Git blob `3c5d3f15e9edc102948eec171b0b84933a890f5f`; stored as a normalized Chat_Receipt, not a byte-identical local Terminal file; readback VERIFIED.
- At the user's final wrapper run: main `9ffb5eb64ad99ceecaf9098a1a2a9a7ee43d7a84`; root exactly `archive/` and `j.txt`; `j.txt` blob unchanged at `373cef88ca2876c342b2a778cafdeff4b2d68986`; recursive tree 322 entries, `truncated=false`.
- After separately preserving this chat receipt, main advanced to `e75317f770e3287933df63be945a0cbba19009af`; root remains exactly `archive/` and `j.txt`; the same `j.txt` blob remains unchanged; recursive tree has 323 entries, `truncated=false`.

### Next step — CP29 offline classification correction

1. Correct `uobject_reflection_relationship_validation_probe.py`: remove the `endswith("Class")` fallback from `classify_source`; keep the eight explicitly observed UCLASS metaclass names; add negative regression tests for the 14 suffix-only class names seen in CP28, including the three AIModule cases. Preserve the existing positive UCLASS/USCRIPTSTRUCT/UFUNCTION tests.
2. Build CP29 as a separate read-only transformation of the existing byte-verified CP27 gzip, reclassifying type rows from their stored `object_class` names using the explicit UCLASS/USCRIPTSTRUCT/UFUNCTION sets. Do not modify or overwrite the original CP27 gzip.
3. Require output counts of 40,639 type rows (8,542 / 8,956 / 23,141), all 132,274 FField rows, 172,913 total rows, zero duplicate addresses, zero unresolved FField owners, and zero partial type/field rows. Preserve all raw windows and keep `FPropertyLayoutValidated=NO`.
4. No 11.7-GB core reread is justified for this correction: CP28 established that all FField owners survive the filter. Only revisit core reads if the transformed catalog fails one of these checks or if a later SDK extraction requires raw data not present in CP27.
5. Keep CP29 offline, read-only and separate from IDA. Do not rename functions or mutate the IDB as part of this phase.


## CP29 prepared — corrected classifier and offline catalog projection (2026-12-21)

### Classifier correction

- Updated `archive/source/tools/core_sdk_explorer/uobject_reflection_relationship_validation_probe.py`.
- Commit: `0e3bc1a5f195141e65ca0134274659f8fdfac666`.
- Git blob: `8aa08cdcd167ac89b8ffc23cc0d5203cf2a1db9f`.
- Removed the broad `endswith("Class")` UCLASS fallback. Classification now relies only on the explicit `UCLASS_TYPES`, `USCRIPTSTRUCT_TYPES`, and `UFUNCTION_TYPES` sets.
- Added negative self-tests for all 14 suffix-only class names identified in CP28. The unchanged positive tests still cover UClass, generated UClass, UScriptStruct, and UFunction examples.
- Assistant-side isolated test of the exact classifier rule passed all positive cases and all 14 negative cases. The full script remains available for compile validation alongside CP29 on the user's Mac.

### CP29 offline projection source

- Added `archive/source/tools/core_sdk_explorer/reflection_catalog_offline_reclassification_cp29.py`.
- Commit: `dda0fdcc6e4e197a2c7a7c4436bc8d82998f38b1`.
- Git blob: `50e336a51df87bbc39cdd77692191b0b4ea6a4b1`.
- This standalone Python 3 script reads only the existing pinned CP27 gzip (15,680,129 bytes; SHA-256 `8332ff10758b1c3a93f940389e88b7fcebc51918059d6186e0c3ed36286d769e`). It does not import the core reader or attach to IDA.
- It classifies every `reflected_type` row from its stored `object_class`, drops only the exact 34 CP28-confirmed suffix-only false positives, and retains every FField only if its Owner-tag-1 address remains in the retained type set and its stored source category agrees. It also checks the exact 14-name exclusion set, all row/address counts, row statuses, unique addresses, input ordering, and output byte-for-byte JSONL readback after gzip reopen.
- It reindexes `catalog_record_index` in the projected file. Every other retained raw field/header/value is kept as-is. The original CP27 gzip is never modified.
- Exact source bytes were reconstructed and checked against the Git blob: 16,687 UTF-8 bytes; Git blob `50e336a51df87bbc39cdd77692191b0b4ea6a4b1`. Full-file Python compile and all CP29 self-tests passed: explicit category positives, all 14 suffix-only exclusions, pointer parsing, and count arithmetic.
- Projected acceptance targets are 40,639 type rows (UCLASS 8,542; USCRIPTSTRUCT 8,956; UFUNCTION 23,141), 132,274 FField rows, 172,913 total rows, no duplicates, no unresolved owners, and zero partial output rows. The three known PARTIAL types must be among the 34 dropped rows.
- The script hard-pins the existing CP27 input bytes/hash and will stop rather than silently transform a different file. It writes a new timestamped gzip and report under `/tmp/`; it refuses to overwrite an existing final or partial output path.

### Current state / next user run

- CP10 classifier fix: committed and read back.
- CP29 projection script: committed and read back, exact Git blob checked; assistant-side full-file compile/self-tests passed.
- User-side CP29 run: **NOT YET RUN**. Next action is to download the exact immutable CP29 source and the corrected CP10 source from their commit-pinned raw URLs, verify both Git blobs, run `py_compile` for both, run CP29 `--self-test`, then execute CP29 against the already existing gzip. No 11.7-GB core reread, new capture, process attach, live-memory read, game write or IDA mutation is required.
- The same terminal block should automatically archive the corrected gzip to `archive/data/`, report and sealed Terminal log to `archive/reports/probes/`, with Git blob equality, byte readback, root layout, unchanged `j.txt`, and recursive `truncated=false` checks. Seal the Terminal log before calculating its hash; do not append to it afterward.
- Keep `FPropertyLayoutValidated=NO`. CP29 is classification cleanup only, not property-offset validation or a finished SDK dump.


## CP29 completed — corrected offline reflection catalog verified on Mac (2026-12-21)

### User run, source verification and scope

- The user ran the immutable CP29 offline reclassification script against the already archived CP27 gzip. The corrected classifier dependency CP10 commit `0e3bc1a5f195141e65ca0134274659f8fdfac666` matched blob `8aa08cdcd167ac89b8ffc23cc0d5203cf2a1db9f`; the CP29 projection source commit `dda0fdcc6e4e197a2c7a7c4436bc8d82998f38b1` matched blob `50e336a51df87bbc39cdd77692191b0b4ea6a4b1`.
- Both source checks passed. Mac `py_compile` passed, all four CP29 self-tests passed (explicit category classification, suffix-only false-positive exclusion, pointer parser, count arithmetic), and `PROBE_EXIT_STATUS=0`; `AUDIT_STATUS=COMPLETE`.
- The transformation read only the pre-existing CP27 gzip: 15,680,129 bytes, SHA-256 `8332ff10758b1c3a93f940389e88b7fcebc51918059d6186e0c3ed36286d769e`. It did not modify the source catalog and did not read the 11.7-GB core, create a capture, attach to the game, read live memory, write game memory, or mutate IDA.

### Corrected catalog results

- Explicit UCLASS metaclass classification retained 8,542 UCLASS rows; USCRIPTSTRUCT 8,956; UFUNCTION 23,141. Total reflected type rows: **40,639**.
- CP29 dropped **34** suffix-only false-positive type rows across the 14 class names established by CP28. The **3** formerly partial rows are a subset of those 34, not three additional drops.
- All **132,274** FField rows were retained. Owner-category distribution: UCLASS 39,102; USCRIPTSTRUCT 40,115; UFUNCTION 53,057.
- Corrected JSONL total: **172,913 rows** = 40,639 types + 132,274 fields. Unique type addresses 40,639/40,639; unique FField addresses 132,274/132,274; FField owner readback 132,274/132,274.
- Output has zero partial type rows and zero partial field rows. JSONL/gzip reopen readback passed. No unresolved FField owner or duplicate-address condition was reported.
- Output: `/tmp/SilverPalace_Reflection_Catalog_Corrected_CP29_20261221_043734.jsonl.gz`; 15,676,358 bytes; SHA-256 `3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b`. This is a deterministic offline reclassification/projection of CP27, **not a new core export or new memory snapshot**.

### Archived evidence and repository verification

- Corrected dataset: `archive/data/SilverPalace_Reflection_Catalog_Corrected_CP29_20261221_043734.jsonl.gz`; Git blob `983f9455c336dca877d4b2772f414d4c7cf997af`; 15,676,358 bytes; GitHub byte readback VERIFIED.
- Report: `archive/reports/probes/SilverPalace_CP29_Offline_Reclassification_20261221_043734.txt`; Git blob `ebb4dd933919ee6491fc8cb10dbac61a0f44a22c`; report SHA-256 `4d1e50ba6c745622ee51460129da687a26ee3edb80576a5c0377001ecdb3d4db`; readback VERIFIED.
- Terminal log: `archive/reports/probes/SilverPalace_CP29_Offline_Reclassification_Terminal_20261221_043734.txt`; Git blob `5029dc4cd725a9fea9c4ab1d7f114c6894806d67`; terminal SHA-256 `16bbe062978e1a86589293f5e496c6175f8c399dfcc1bc0bb936bd96f478eee5`; readback VERIFIED. Unlike the earlier CP28 wrapper, the CP29 terminal's displayed local Git blob equals the archived blob.
- User wrapper final state: source verified; compile/self-tests/probe passed; dataset, report and terminal uploads all SUCCESS with byte readback VERIFIED. Root exactly `archive/` and `j.txt`; `j.txt` unchanged at blob `373cef88ca2876c342b2a778cafdeff4b2d68986`; recursive tree 327 entries, `truncated=false`; final main at the end of the user run `a1e91cf4bc2c2c4f6644e60f73340f5159a9fbd3`.
- Assistant independently fetched the committed report and inspected the current Git tree: all three CP29 artifacts are present at their canonical paths with the stated Git blob IDs; current main still has exactly the two root entries `archive` and `j.txt`, the same `j.txt` blob, and a complete non-truncated recursive tree.

### Interpretation and boundaries

- CP29 resolves the CP27 type-selection false positives without changing FField traversal or deleting field rows. Its ownership checks support keeping all 132,274 exported FFields attached to retained reflected-type owners.
- The corrected dataset is the current canonical catalog for subsequent offline work; keep the original CP27 gzip and all earlier CP28 diagnostics as immutable evidence.
- `FPropertyLayoutValidated=NO` remains. CP29 does **not** validate FProperty member offsets/types, nested container-property expansion, UFunction parameter flags or Func implementation semantics; it does not finish the SDK reconstruction.

### Next step

1. Use the corrected CP29 gzip as input for the next offline integrity pass. Audit the exported `SuperStruct`, ChildProperties-head and FField `Next` relationships as a graph: target coverage, owner consistency, chain termination, repeated/cyclic links and inheritance cycles. Keep raw candidate values distinct from validated semantics.
2. Before writing that pass, inspect the exact CP27/CP29 record schema and current relationship-validation worklog so the audit uses existing exported data and does not reread the core unnecessarily.
3. Do not start a new core capture, attach to the game or change IDA for this offline stage. Keep `FPropertyLayoutValidated=NO`.


## CP30 prepared — offline SuperStruct / ChildProperties / FField.Next graph audit (2026-12-21)

### Immutable source and validation

- Added `archive/source/tools/core_sdk_explorer/reflection_catalog_graph_audit_cp30.py`.
- Final source commit: `8b60f78fe6341e9ff8b402c74d969f569f3c8c0e`.
- Final Git blob: `0da96c53276927f001307d1a77fdf47eca3aa723`.
- The exact source bytes were fetched from GitHub, compiled and executed in an isolated Python environment. Full-file compile passed; all four synthetic tests passed (pointer parsing, directed graph cycle detection, field-chain order, null termination). Recomputed Git blob SHA-1 matched the committed blob.
- Earlier source revisions were superseded before user execution; only the final commit/blob above is valid for a run.

### Audit scope and acceptance behavior

- Input is hard-pinned to the corrected CP29 catalog at `/tmp/SilverPalace_Reflection_Catalog_Corrected_CP29_20261221_043734.jsonl.gz`, expected size 15,676,358 bytes and SHA-256 `3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b`. Expected rows: 40,639 types (8,542 UCLASS / 8,956 USCRIPTSTRUCT / 23,141 UFUNCTION) and 132,274 FFields.
- No dependency on the core reader, FName parser, process APIs or IDA. The script reads only the compressed JSONL and builds address maps in memory.
- SuperStruct audit resolves every non-null recorded pointer against the exported reflected-type set, records source→target category pairs, null roots, unresolved/unexported targets, stub name/class mismatches and directed cycles. A registry target absent from the reflected-type export is recorded as unresolved/unexported; it is not automatically called corrupt.
- ChildProperties audit compares each stored head to the first recorded field, verifies chain status/count, joins every listed node to its exported FField row, checks tagged Owner and source category, counts global field coverage and duplicate memberships, and compares each recorded FField.Next edge to the next address in the exact owner chain.
- FField.Next graph audit reports target coverage, missing targets, cross-owner edges, order mismatches, null terminals and directed cycles. Example lists are bounded to 24 while anomaly counters remain exact.
- The script does not infer meanings for unrelated raw header candidates or FProperty extension slots. Existing validated relationship knowledge is used only for the already established SuperStruct / ChildProperties / FField.Next records.
- `AUDIT_STATUS=COMPLETE` requires zero unresolved/unexported SuperStruct targets, zero SuperStruct cycles, zero SuperStruct stub metadata mismatches, and zero ChildProperties/FField.Next integrity errors. Otherwise the report is still produced with `AUDIT_STATUS=REVIEW_REQUIRED` and a nonzero probe exit, so findings must be reviewed rather than hidden.
- Always reports `FPropertyLayoutValidated=NO`.

### Execution status and next action

- CP30 is **PREPARED_NOT_RUN**. Assistant-side exact-source compilation and self-tests passed; user-side Mac compile, self-tests and actual catalog audit have not yet run.
- Next: download only the final immutable source from commit `8b60f78fe6341e9ff8b402c74d969f569f3c8c0e`, verify blob `0da96c53276927f001307d1a77fdf47eca3aa723`, run `python3 -m py_compile`, `--self-test`, then execute against the existing CP29 gzip. Automatically archive the full report and sealed Terminal log under `archive/reports/probes/`, verifying each Git blob and byte readback; also verify root layout, unchanged `j.txt`, and recursive `truncated=false`.
- Do not reread or recreate the core, rerun CP27/CP29, attach to the game, read/write live memory, or mutate IDA for this stage. Keep the CP27 source catalog unchanged and `FPropertyLayoutValidated=NO`.


## CP30 user results — SuperStruct clean; ChildProperties aliases match the known Function/LuaFunction exception family (2026-12-21)

### Preserved user result and run identity

- Full user-pasted terminal result preserved as a normalized Chat_Receipt (not byte-identical local scrollback): `archive/reports/probes/SilverPalace_CP30_Offline_Relationship_Graph_Audit_Chat_Receipt_20261221_055944.txt`; Git blob `3c8b565c77e7b2d7e567bbe2aeea4ceabb97ce86`; readback VERIFIED.
- Full probe report: `archive/reports/probes/SilverPalace_CP30_Offline_Relationship_Graph_Audit_20261221_055945.txt`; Git blob `dbec261e72fffdabfe53ca470097360ba1744703`; 5,318 bytes; SHA-256 `580275accd1ef14f6998317abd098f17a3db0b53c60188440fd0756018f23a24`; readback VERIFIED.
- Sealed terminal log: `archive/reports/probes/SilverPalace_CP30_Offline_Relationship_Graph_Audit_Terminal_20261221_055944.txt`; Git blob `3f5f9ec07607c59f78461dc19a92b0ae629ffdbf`; 6,757 bytes; SHA-256 `210e79b4f723bdb0946a1c5d25482e7cb37188c2f7e4ebbea1ba818f919b824b`; readback VERIFIED.
- CP30 source commit `8b60f78fe6341e9ff8b402c74d969f569f3c8c0e`; expected/actual source blob `0da96c53276927f001307d1a77fdf47eca3aa723`. Mac compile and all four self-tests passed. Probe exit 2 and `AUDIT_STATUS=REVIEW_REQUIRED`, which is retained honestly pending review of the alias cases.
- Input was the exact CP29 gzip (15,676,358 bytes; SHA-256 `3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b`). No core read, new capture, process attach, live-memory read, game write or IDA mutation.

### Results that passed

- SuperStruct: 12,557 edges to exported reflected types; 28,082 NULL pointers; zero unresolved/unexported targets; zero cycles; zero source-stub target name/class mismatches. Category edges: UCLASS→UCLASS 8,534; UFUNCTION→UFUNCTION 524; USCRIPTSTRUCT→USCRIPTSTRUCT 3,499.
- ChildProperties: 32,779 non-null heads and 32,779 NULL-terminated chains; zero head mismatches, stored count mismatches, schema errors or missing FField targets. All 132,274 distinct catalog FFields appear in at least one chain.
- FField.Next: 99,548 edges to exported fields and 32,779 NULL terminals; zero missing targets, cross-owner Next edges, sequence/order mismatches or cycles.
- The result is not a broken Next graph: recorded Next edges agree exactly with each chain's stored field_addresses order.

### The 139 duplicate memberships — compare against established CP16 evidence

- CP30 found 132,413 ChildProperties field-address occurrences but only 132,274 distinct FField addresses: **139 extra occurrences**. Exactly 139 distinct field addresses have non-single membership (the report examples show count 2); exactly 139 owner mismatches occur in the corresponding noncanonical chain memberships. No field is absent from all chains.
- This pattern matches the previously established CP15/CP16 exception family from the same existing 1.0.0.31 core snapshot:
  - CP15 saw 53 repeated UFunction ChildProperties head references and 139 FField nodes whose normalized tagged Owner did not match the per-source LuaFunction object.
  - CP16 resolved all 53 groups as two sources sharing one chain: a normal `Function` object and a same-named `LuaFunction` object. In every group, the normalized FField Owner points to the normal Function source (53/53). The 139 nodes across those shared chains are well-formed and NULL-terminated. CP16's established interpretation is that the LuaFunction reflection object reuses the canonical normal Function's property chain.
  - CP29 retains both Function and LuaFunction objects in its 40,639 reflected-type catalog. Therefore CP30's 139 duplicate field memberships and owner mismatches are consistent with the previously explained Function/LuaFunction shared-head aliases, not new malformed fields.
- This is a strong cross-check, but CP30 itself did not emit the complete source-pair mapping. Do not silently erase the duplicate references or call them independently resolved in the CP30 report. CP31 should join all 139 repeated FField addresses back to their two type-row memberships, verify exactly 53 two-source shared-head pairs, class types Function/LuaFunction, same function name/Outer and chain contents, and confirm the FField Owner resolves to the canonical Function in every pair.
- The raw CP30 `CHILDPROPERTIES_AND_FFIELD_NEXT_GRAPH_ERRORS=278` is the sum of 139 non-single memberships + 139 owner mismatches. It is not a count of 278 distinct broken fields. Expected shared-head alias handling should explain those exact two sets once CP31 validates the join.

### Repository state and next step

- At the user's final archive verification: `GITHUB_ARCHIVE_STATUS=SUCCESS`; report and terminal Git blob equality / byte readback VERIFIED; root exactly `archive/` and `j.txt`; `j.txt` unchanged at blob `373cef88ca2876c342b2a778cafdeff4b2d68986`; recursive tree 330 entries, `truncated=false`; main `fad8487f2a24362a36da9c1978afc338800b604a`.
- After separately saving the Chat_Receipt, main advanced; all three CP30 evidence artifacts were read back, root remains `archive/` and `j.txt`, and the recursive tree is complete.
- Next: CP31 offline alias reconciliation against CP29. No core reread or IDA work is needed. Keep `FPropertyLayoutValidated=NO`.

## CP31 prepared — offline Function / LuaFunction shared-chain reconciliation (2026-12-21)

### Why CP31 follows CP30

- CP30 found 139 distinct FField addresses present in two ChildProperties source lists, yielding 139 extra chain memberships and exactly 139 source-owner mismatches. No fields are absent; all stored Next edges exactly match the recorded per-chain ordering, with no cross-owner Next edges or cycles.
- This matches the already independently resolved CP15/CP16 exception family from the same existing 1.0.0.31 core snapshot: 53 pairs of a canonical Function and same-named LuaFunction share one ChildProperties head; the normalized FField Owner is the canonical Function in all 53 groups; the 139 nodes across those shared chains are well-formed and NULL-terminated.
- CP29 retains both Function and LuaFunction rows, so CP31 performs an offline join to confirm that the 139 repeated addresses in CP30 are exactly those 53 pairs in the corrected export. CP31 must not reread the core or assume the earlier explanation without checking the actual CP29 rows.

### Immutable source and scope

- Added archive/source/tools/core_sdk_explorer/reflection_catalog_alias_reconciliation_cp31.py.
- Commit: 4660faaaf03900a8a1a696fd2f469e2abe8753b2.
- Git blob: fd830ffc44339a19b738d87ddb222e97cd2a6e36.
- The source was fetched from main after creation and its complete content readback matched the submitted source; 21,821 characters / 461 lines.
- It hard-pins only the CP29 gzip (15,676,358 bytes; SHA-256 3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b).
- It joins every source type's ChildProperties head/list against FField rows; groups duplicate field memberships by shared head and the two type sources; verifies canonical Function versus LuaFunction class pair, same reflected name, same Outer, identical head and complete field-address sequence, NULL termination, and that every repeated FField Owner points to the canonical Function. It also checks for non-alias owner mismatches and unexpected multi-source heads.
- Expected pass criteria: 139 distinct duplicate fields, each with membership count 2; 139 extra membership occurrences; exactly 53 shared heads, each referenced by exactly two types; all 53 pairs are Function/LuaFunction with same name/Outer/chain and canonical owner; all 139 fields are reconciled; no other Owner mismatches; no missing fields or malformed chains.
- Synthetic self-tests cover pointer parsing, a valid shared pair, differing names and invalid pair classes. User-side compile/self-tests/runtime have not yet been run.
- No core read/capture, process attach, live-memory read, game write or IDA mutation. FPropertyLayoutValidated=NO remains.

### Next user action

Download the immutable CP31 source from commit 4660faaaf03900a8a1a696fd2f469e2abe8753b2, verify blob fd830ffc44339a19b738d87ddb222e97cd2a6e36, run python3 -m py_compile, then --self-test, then the actual offline alias reconciliation on the already existing CP29 gzip. Automatically archive the report and sealed Terminal log under archive/reports/probes/, verifying both Git blobs and byte readbacks, root layout, unchanged j.txt, and recursive truncated=false. Do not repeat CP30 or access the core.


## CP31 first user run — 53 aliases confirmed; original Outer equality gate was incorrect (2026-12-21)

### Run and archived evidence

- User ran the immutable first CP31 source from commit `4660faaaf03900a8a1a696fd2f469e2abe8753b2`, blob `fd830ffc44339a19b738d87ddb222e97cd2a6e36`.
- Mac `py_compile` and all four original synthetic self-tests passed. The run read only the pinned corrected CP29 gzip (15,676,358 bytes; SHA-256 `3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b`); 172,913 rows = 40,639 type rows + 132,274 FFields.
- Graph facts: 132,413 ChildProperties field-address occurrences; 132,274 distinct addresses; 139 addresses have membership count 2; 53 shared heads, each referenced by exactly two sources; all 53 pairs are Function/LuaFunction with the same reflected name, same head and full chain, both NULL-terminated; all 139 duplicated fields are owned by the canonical Function; 0 duplicate fields outside recognized pairs; 0 non-alias Owner mismatches; 0 malformed chains.
- The first script reported `PAIRS_WITH_SAME_OUTER=0`, `VALID_FUNCTION_LUAFUNCTION_PAIRS=0`, and `AUDIT_STATUS=REVIEW_REQUIRED`. This was a false rejection caused by an incorrect acceptance condition in the CP31 script, not by the ChildProperties/FField graph. The script required the Function and LuaFunction source objects to have the same immediate Outer.
- The archived CP31 report is `archive/reports/probes/SilverPalace_CP31_Function_LuaFunction_Alias_Reconciliation_20261221_060503.txt`, Git blob `ae67a90fbbb09c235c89cfa71e9332a6bd93fddf`, 26,670 bytes, SHA-256 `ff97d59b2f46636c03caede5fc9fb29cbce5923bc166d81ddcf4f38bdaf44ce9`; report readback VERIFIED.
- Sealed terminal log: `archive/reports/probes/SilverPalace_CP31_Function_LuaFunction_Alias_Reconciliation_Terminal_20261221_060502.txt`, Git blob `efa0ce5bb272ccacaa37922bffecad02627ed7ba`, 28,168 bytes, SHA-256 `fb7d3966145dd548c01b4818354f144eaa1385e6301df31f85a3fa864f8c6bff`; terminal readback VERIFIED.
- Chat receipt: `archive/reports/probes/SilverPalace_CP31_Function_LuaFunction_Alias_Reconciliation_Chat_Receipt_20261221_060502.txt`, Git blob `64782c1455cc3888f517d34540f939e8e16de675`; normalized transcription, not a byte-identical terminal file; readback VERIFIED.
- User archive verification for the first run: `GITHUB_ARCHIVE_STATUS=SUCCESS`; root exactly `archive/` and `j.txt`; unchanged `j.txt` blob `373cef88ca2876c342b2a778cafdeff4b2d68986`; complete recursive tree 334 entries, `truncated=false`.

### Correct Outer semantics confirmed by historical CP16

- Re-read the CP16 report from the same existing core snapshot: `archive/reports/probes/SilverPalace_FField_Owner_Head_Alias_Audit_20261220_123507.txt`, blob `51b7d65d3d9cbf4bd0f17e65e72d1ad7c5a53ca3`.
- All 53 CP16 duplicate-head source pairs show the same reflected function name and the exact naming relation `LuaFunction.Outer.name == "LUA_OVERRIDES_" + Function.Outer.name` (53/53).
- All 53 corresponding detailed Owner rows identify the LuaFunction Outer object's class as `LuaOverridesClass` (53/53). These are separate wrapper Outer objects, not equal pointers/objects to the canonical Function Outer.
- Canonical Function Outer class distribution is `Class=50`, `WidgetBlueprintGeneratedClass=3`. Thus the distinct Outer values are expected project structure and explain every failed CP31 `same_outer` check.
- This fits CP16's established behavior: LuaFunction reflection objects reuse the canonical normal Function's ChildProperties head/chain, and each shared FField's tagged Owner points to that normal Function. Do not call the 139 duplicated memberships corrupt or malformed.

### Corrected CP31 script prepared; user run pending

- Added `archive/source/tools/core_sdk_explorer/reflection_catalog_alias_reconciliation_cp31_corrected.py`.
- Initial corrected draft commit: `3542537b21251c16cdf2c725defafccc9e4661d4` (subsequently amended after source review). Final immutable source commit: `036d793ec9eab64c376cd61f25a087e5a0856f03`; Git blob `0a51087a39bbc2588da06bb6b45163ba143e4a5a`; 24,668 UTF-8 bytes / 502 lines. Exact GitHub readback verified, including the pinned canonical Outer class-count constant.
- Replaces the incorrect same-Outer test with the CP16-confirmed structural relation: distinct non-null Outer addresses; canonical Outer class in the observed `Class` / `WidgetBlueprintGeneratedClass` set; LuaFunction Outer class exactly `LuaOverridesClass`; alias Outer name exactly `LUA_OVERRIDES_<canonical Function Outer name>`. Also verifies canonical Outer class totals `Class=50` and `WidgetBlueprintGeneratedClass=3`.
- Adds negative self-tests for the LuaOverrides Outer name and class. The corrected script is prepared/read back but has NOT yet been run on the user's Mac; compile, self-tests and actual catalog audit remain pending. Do not claim CP31 complete until its user-run report confirms all checks.
- No core read, new capture, process attach, live-memory read, game write or IDA mutation in either CP31 offline audit. `FPropertyLayoutValidated=NO` remains.

Current main before this worklog append: `974eb5e6ea76f6bd3d8891140ade22ba97f101d4`. No changes to the CP29 dataset or original CP31 report/terminal evidence.


## CP31 completed — all 53 Function/LuaFunction shared-chain aliases reconciled (2026-12-21)

### Corrected user run

- User ran corrected source from immutable commit `036d793ec9eab64c376cd61f25a087e5a0856f03`; source blob `0a51087a39bbc2588da06bb6b45163ba143e4a5a`; 24,668 UTF-8 bytes / 502 lines. Source identity verified on the user's Mac.
- Mac `py_compile`: PASS (`COMPILE_STATUS=0`). All six self-test checks passed: pointer parser, shared-head pair, alias name guard, alias class guard, LuaOverrides Outer name guard, and LuaOverrides Outer class guard. `SELF_TEST_EXIT_STATUS=0`.
- The probe read only the pinned corrected CP29 gzip (15,676,358 bytes; SHA-256 `3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b`); 172,913 JSONL rows = 40,639 type rows + 132,274 FFields. No core read/capture, process attach, live-memory read, game write or IDA mutation.

### Reconciliation results — COMPLETE

- 132,413 ChildProperties field-address occurrences; 132,274 distinct FField addresses.
- Exactly 139 fields have two memberships (139 extra occurrences); no other multiplicity.
- Exactly 53 shared ChildProperties heads; each has exactly two source objects; no head has more than two sources.
- All 53 pairs are `Function` / `LuaFunction`, with identical reflected names, identical head pointers and complete field-address chains, and both source rows mark the chain `NULL_TERMINATED`.
- All 53 Lua aliases satisfy the CP16-confirmed Outer structure: distinct non-null Outer address, alias Outer object class `LuaOverridesClass`, and name `LUA_OVERRIDES_<canonical Function Outer name>`. Canonical Function Outer class distribution is exactly `Class=50`, `WidgetBlueprintGeneratedClass=3`.
- All 53 shared FField chains have canonical ownership by the normal Function; all 139 duplicated field memberships point to that same canonical Function Owner.
- 0 fields absent from all chains; 0 duplicate fields outside recognized alias pairs; 0 non-alias Owner mismatches; 0 malformed chain rows; no unexpected alias examples.
- Final gates: `ALIAS_RECONCILIATION_ERRORS=0`, `AUDIT_STATUS=COMPLETE`, `PROBE_EXIT_STATUS=0`.
- This resolves CP30's known 139 duplicate memberships + 139 Owner mismatches as intentional shared Function/LuaFunction aliasing. The historical CP30 report remains unchanged; its `REVIEW_REQUIRED` label records the then-unresolved state, while CP31 supplies the final cross-join evidence.
- `FPropertyLayoutValidated=NO` remains. CP31 validates graph ownership/alias semantics, not concrete FProperty payload member offsets.

### Final CP31 artifacts and readback

- Corrected source: `archive/source/tools/core_sdk_explorer/reflection_catalog_alias_reconciliation_cp31_corrected.py`; commit `036d793ec9eab64c376cd61f25a087e5a0856f03`; blob `0a51087a39bbc2588da06bb6b45163ba143e4a5`; readback VERIFIED.
- Report: `archive/reports/probes/SilverPalace_CP31_Function_LuaFunction_Alias_Reconciliation_20261221_063053.txt`; 24,749 bytes; SHA-256 `45391466a0c59578828b203e30685834833593d9d26be249733a389c23a59eb5`; Git blob `f9612a9c137e33b06fed5b873ae700f7b4fc068e`; report archive commit `7b8ecc5019e94f270398b2a0e102930081713d4d`; readback VERIFIED.
- Sealed terminal: `archive/reports/probes/SilverPalace_CP31_Corrected_Terminal_20261221_063053.txt`; 25,642 bytes; SHA-256 `dd30911a1150343f4aa8dcc21d845289b3377a769f618dda55c147fce29d1d0d`; Git blob `0f96cda64066724b2d498777aeab4299553e4045`; terminal archive commit `59afac4313d5c3446956ae5c52cd4516004502a4`; readback VERIFIED.
- Chat receipt: `archive/reports/probes/SilverPalace_CP31_Function_LuaFunction_Alias_Reconciliation_Chat_Receipt_20261221_063053.txt`; normalized transcription including the sealed capture and final wrapper verification lines; Git blob `bf3b2ccc0a8d0705cc69278debb94b1147d28bd2`; readback VERIFIED.
- User's final wrapper: `GITHUB_ARCHIVE_STATUS=SUCCESS`; root exactly `archive/` and `j.txt`; unchanged `j.txt` blob `373cef88ca2876c342b2a778cafdeff4b2d68986`; complete recursive tree 338 entries, `truncated=false`.

### Next workstream step

- CP31 is closed. Next priority is an offline SDK export/completeness review over the corrected CP29 catalog: define a canonical deduplicated representation of FFields (each shared chain stored once under the normal Function, LuaFunction aliases reference the canonical chain), retain source/alias metadata separately, and measure exported type/field/reference coverage plus unresolved relationships. Do not silently duplicate the 139 shared fields in the canonical field table.
- After that completeness review, plan a separate FProperty payload-layout investigation. Do not flip `FPropertyLayoutValidated` until offsets are independently evidenced for representative property subclasses and cross-checked against chain metadata.
- No new core capture or reread is planned for the immediate next pass; use committed CP29/CP31 evidence first.

Worklog updated after main `5c6d8f62f30892c55f80e5db4366d1f0a9b150e6`.


## CP32 prepared — canonical offline SDK export and completeness audit (2026-12-21)

### Goal

Build a canonical normalized SDK data set from the corrected CP29 catalog, with every reflected type and every FField retained once, every distinct ChildProperties list exported once, and the 53 CP31-confirmed LuaFunction wrappers represented as explicit alias references to their canonical Function rather than duplicate FFields. Independently revalidate all relationships that determine export completeness. No new core capture or reread is planned.

### Immutable source

- Added `archive/source/tools/core_sdk_explorer/reflection_catalog_canonical_sdk_export_cp32.py`.
- Latest source commit: `2aec2e2e20b866161046376081f508003ed38265`.
- Git blob: `8b59612f68bcbe5d3089fb320f93faf040cd6e12`.
- Exact GitHub source readback verified. The source includes synthetic tests for pointer parsing, graph cycles, canonical chain de-duplication, Function/LuaFunction aliasing, Owner/Next relations, and negative Outer/Next cases.
- The source has NOT yet been run on the user's Mac. User-side `py_compile`, `--self-test`, and the actual CP32 export remain pending. Do not mark CP32 complete before the user-run output confirms them.

### Pinned input and export design

- Input is only `/tmp/SilverPalace_Reflection_Catalog_Corrected_CP29_20261221_043734.jsonl.gz`, expected 15,676,358 bytes and SHA-256 `3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b`.
- The script rechecks the full CP29 row count, type categories, unique addresses, child chain heads/counts/order/termination, field membership, field Owner tags/addresses/categories, FField.Next targets/order/termination/ownership/cycles, and SuperStruct target/stub metadata/cycles. It also reports Outer stub coverage as metadata; Outer targets are not incorrectly required to be reflected types.
- Output format: one versioned JSONL gzip with record types `sdk_manifest`, `sdk_type`, `sdk_chain`, `sdk_alias`, and `sdk_field`.
- Every source reflected type remains one `sdk_type`. For the 53 alias types, `canonical_type_ref` / `alias_of` points to the normal Function; each also gets an explicit `sdk_alias` record. The original source metadata remains attached, but per-type `child_properties.field_addresses` arrays are omitted from the normalized type record and referenced once through the canonical chain record.
- Each distinct ChildProperties head produces one `sdk_chain`; each field appears in one `sdk_field` record; the chain contains ordered field references. Each FField row includes canonical `owner_type_ref` and `next_field_ref`.
- Expected output records: 1 manifest + 40,639 types + 32,726 unique chains + 53 aliases + 132,274 fields = 205,693 JSONL rows.

### CP32 acceptance targets derived from completed CP29–CP31 evidence

- Types: 40,639 = UCLASS 8,542 + USCRIPTSTRUCT 8,956 + UFUNCTION 23,141.
- FFields: 132,274 unique addresses, all included exactly once.
- Type rows with non-null ChildProperties heads: 32,779; NULL heads: 7,860.
- Canonical unique ChildProperties chains: 32,726 (subtract the 53 repeated Function/LuaFunction head references).
- Source chain field-address occurrences before alias de-dup: 132,413; canonical chain field references after de-dup: 132,274. Exactly 139 repeated memberships are removed from the canonical representation, without dropping any actual FField record.
- Alias types / alias edges: 53. The CP31 Outer structure remains pinned: distinct LuaOverridesClass named `LUA_OVERRIDES_<canonical Function Outer name>`; canonical Outer class counts `Class=50`, `WidgetBlueprintGeneratedClass=3`.
- SuperStruct: 12,557 exported type edges + 28,082 NULL roots; 0 unresolved targets, metadata mismatches, or cycles (rechecked by CP32).
- FField.Next over unique field records: 99,548 exported edges + 32,726 unique NULL terminals; 0 missing targets, cross-owner edges, order mismatches, or cycles (rechecked by CP32).
- Expected field membership distribution: 132,135 fields with one source membership and 139 fields with two memberships; no other multiplicity.

### Output paths and next user action

- Canonical data: `/tmp/SilverPalace_SDK_Canonical_CP32_<tag>.jsonl.gz`.
- Report: `/tmp/SilverPalace_CP32_Canonical_SDK_Export_<tag>.txt`.
- The Terminal wrapper must compile and run self-tests, execute the offline export, then automatically archive the gzip under `archive/data/` and both report + sealed terminal log under `archive/reports/probes/`. It must compare Git blob IDs and byte-readback for all three artifacts, then verify root entries, unchanged `j.txt`, and recursive `truncated=false`.
- Source was reviewed after initial creation and corrected before user handoff: the source-list tuple unpack is now three elements, the chain traversal uses a linear enumerate pass, and membership distribution is pinned explicitly. The latest exact source blob above includes those corrections.
- `FPropertyLayoutValidated=NO` remains. CP32 canonicalizes metadata/relationships; it does not infer concrete FProperty payload offsets.

No core read, new capture, process attach, live-memory read, game-memory write or IDA mutation in CP32 preparation.

Worklog updated after main `2aec2e2e20b866161046376081f508003ed38265`.


## CP32 user run — canonical SDK export completed locally; SDK data archival partially failed (2026-12-21)

### User-side execution result

- User ran immutable CP32 source commit `2aec2e2e20b866161046376081f508003ed38265`, expected/actual source blob `8b59612f68bcbe5d3089fb320f93faf040cd6e12`; source verified.
- `COMPILE_STATUS=0`; all seven CP32 synthetic self-tests passed; `SELF_TEST_EXIT_STATUS=0`; actual probe `PROBE_EXIT_STATUS=0`; `AUDIT_STATUS=COMPLETE`.
- Input was only corrected CP29 gzip (15,676,358 bytes; SHA-256 `3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b`); 172,913 rows = 40,639 reflected types + 132,274 FFields. No core read/capture, process attach, live-memory read, game write or IDA mutation.

### Canonical SDK output — locally complete and reopened/read back

- Local data path: `/tmp/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz`.
- Size: 15,191,073 bytes. SHA-256: `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`.
- 205,693 JSONL records; reopened gzip record counts: `sdk_manifest=1`, `sdk_type=40,639`, `sdk_chain=32,726`, `sdk_alias=53`, `sdk_field=132,274`.
- Type coverage 40,639/40,639; FField coverage 132,274/132,274.
- ChildProperties: 32,779 source type chain references, 7,860 NULL heads, 32,726 canonical unique chains. 132,413 source membership occurrences reduced to 132,274 canonical field references; 139 duplicate memberships removed and explicitly represented via the 53 alias pairs; membership distribution 132,135 fields once and 139 fields twice.
- CP31 Outer distribution retained: canonical Function Outer class `Class=50`, `WidgetBlueprintGeneratedClass=3`.
- SuperStruct: 12,557 exported type edges + 28,082 NULL roots; category edges UCLASS→UCLASS 8,534, UFUNCTION→UFUNCTION 524, USCRIPTSTRUCT→USCRIPTSTRUCT 3,499; 0 cycles.
- FField: all 132,274 Owner references resolve; 99,548 Next edges + 32,726 NULL terminals; 0 cycles.
- Outer stubs: 40,639/40,639 source types have Outer stubs and addresses; 22,469 targets are also in the exported reflected-type set. Other Outer targets are external objects (e.g. Package/LuaOverridesClass); their source stub metadata is retained and these are not misreported as missing reflected types.
- Final report: `archive/reports/probes/SilverPalace_CP32_Canonical_SDK_Export_20261221_071015.txt`; report SHA-256 `f5d3e2fbb825a397b9ed6f44090da3d69e31dee7e4295e7d5675541ae58475a9`; Git blob `4976706d694c639f123f2f02d5a77f69afbe8f21`; archive commit `affc5d62651dd709e090c4c12cbdd892b8c3d96c`; byte readback VERIFIED.
- Sealed terminal log: `archive/reports/probes/SilverPalace_CP32_Canonical_SDK_Export_Terminal_20261221_071015.txt`; Git blob `25377f6c33fcff21671bb0edc66c466885c79edb`; archive commit `7efeab534619cb150b225f022abbd9f7b807e292`; byte readback VERIFIED.
- User-pasted terminal result preserved as normalized Chat Receipt (not byte-identical local file): `archive/reports/probes/SilverPalace_CP32_Canonical_SDK_Export_Chat_Receipt_20261221_071015.txt`; Git blob `86298be755e595c0e22e223de4b9c94b48460550`; readback VERIFIED. It records the post-tee final wrapper output and the failed SDK upload response.

### Archive status — COMPLETE after Git transport recovery (2026-12-21)

The earlier CP32 Contents-API upload failed with HTTP 401, but the canonical gzip was subsequently published through a normal Git commit/push. This supersedes the earlier PARTIAL status above; the earlier failure and its evidence remain preserved.

- Canonical dataset: `archive/data/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz`.
- Size: 15,191,073 bytes.
- SHA-256: `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`.
- Git blob: `8d90ba2217e911cb7416ca0c815a93bc12446e81`.
- Upload commit: `c73856e5baf28eb62b34c62811a8b89d87e7482c`; parent was `0330dc23fa453b30a9eb5c8fe983073fc6dacee0`.
- User's recovery output reports local and remote blob IDs equal, remote byte count 15,191,073, remote SHA-256 equal to the expected local SHA-256, and `SDK_BYTE_READBACK=VERIFIED`. The output then ended with `bash: line 164: SDK_BYTE_READBACK: unbound variable`. This is a wrapper bug after the push/readback output; because of `set -u`, the later variable reference aborted the final status block. Do not claim that the wrapper printed its final `GITHUB_ARCHIVE_STATUS` marker.
- Independent GitHub API verification against current `main` confirmed the SDK path exists with the exact blob ID and size above; the pushed `main` was `c73856e5baf28eb62b34c62811a8b89d87e7482c`.
- Independent root/tree verification: root entries exactly `archive` and `j.txt`; `j.txt` remains blob `373cef88ca2876c342b2a778cafdeff4b2d68986`; complete recursive tree contained 344 entries and `truncated=false`.
- User terminal excerpt preserved as a normalized Chat Receipt (not a byte-identical complete local terminal log): `archive/reports/probes/SilverPalace_CP32_SDK_Archive_Recovery_Chat_Receipt_20261221_072057.txt`; Git blob `feb3cc188d91584737eb80c29154db74afdcb899`; commit `2db562d2cc87eff2e1a44e65d368e864498a708c`; GitHub readback verified. The receipt retains the exact supplied excerpt and labels the truncation/normalization.
- Earlier CP32 Chat Receipt remains in place and documents the first Contents-API 401 failure. It is not replaced or deleted.

The canonical SDK artifact is now archived. No CP32 rerun or gzip regeneration was performed for recovery. No core reread/capture, process attach, live-memory read, game write or IDA mutation occurred. `FPropertyLayoutValidated=NO` remains.

### Next step — CP33 semantic integrity validation of the archived SDK

Use the now-archived gzip as the immutable input. Validate the `silver-palace-core-sdk/1` schema semantically, not just by counts:
- manifest version, source identity, totals and per-kind counts must agree with the actual records;
- unique and resolvable type, chain, alias and field references;
- every alias points to one canonical Function type and one canonical chain relationship, with the 53 CP31 relationships preserved;
- every chain owner and ordered field reference resolves exactly once to `sdk_field`;
- every field owner reference resolves to a canonical type; every non-null Next reference resolves to the same owner's chain, with terminal counts consistent;
- no duplicate IDs/addresses/refs, dangling refs, cross-owner Next references, missing records or unreferenced canonical fields, unless the schema explicitly marks a reference external;
- preserve external Outer metadata as source metadata rather than treating non-reflected objects as absent SDK types.

Do not change the schema or `FPropertyLayoutValidated=NO` merely to make a validator pass. CP33 should remain a read-only offline validator and archive its report/log automatically. Only after CP33 passes should the next workstream plan target FProperty payload layout reconstruction.


## CP33 first run — compile and synthetic tests pass; validator metadata-key bug found

The user ran the original CP33 source at commit `6e612186c577e8c9b784f6dab80064310dbb9305`, blob `a37ed49ff4423ad8a6cd937d2acb60a661869c9a`. The source and CP32 gzip identities both matched. Mac `py_compile` passed; all 7 synthetic cases passed (6 negative). The real audit stopped immediately with:

```text
ChildProperties storage marker mismatch on 0x75A8B0010
AUDIT_STATUS=REVIEW_REQUIRED
PROBE_EXIT_STATUS=2
```

This does NOT establish corruption of the SDK dataset. Comparing the exact CP32 export source with CP33 showed a validator spelling bug:
- CP32 creates `source_metadata["child_properties_field_addresses_stored_in_sdk_chain"]` (with the underscore between child and properties).
- Initial CP33 read `metadata.get("childproperties_field_addresses_stored_in_sdk_chain")` (missing that underscore).
- Therefore CP33 read `None` rather than the stored boolean and falsely rejected a valid record.

The user's first CP33 report, sealed terminal log, and normalized chat receipt were preserved; no artifact was overwritten:
- Failure report: `archive/reports/probes/SilverPalace_CP33_SDK_Semantic_Integrity_20261221_073650.txt`; Git blob `ace0886fef590f7103b5b8214db41072c97c4f38`; upload commit `68f27f6d8dbeb78aa69957d1eef5d488fddf7a5a`; byte readback VERIFIED. The report says REVIEW_REQUIRED for the exact marker mismatch.
- Sealed terminal log: `archive/reports/probes/SilverPalace_CP33_SDK_Semantic_Integrity_Terminal_20261221_073650.txt`; Git blob `072929c4ce0b6d2381a9c89ff9fba57032e1b064`; upload commit `1101a24cd4c7d236e81597ffbdb6917652d47677`; byte readback VERIFIED.
- Chat receipt: `archive/reports/probes/SilverPalace_CP33_SDK_Semantic_Integrity_Chat_Receipt_20261221_073650.txt`; Git blob `c6a0acc3451085df2cb24316e9c957b0058fd2e1`; receipt commit `9cd79490f781b2bdbecceb8c725b8294665214ba`; exact GitHub content readback verified. This is a normalized transcription of the user-pasted terminal result, not a byte-identical local log.

First run wrapper confirmed `GITHUB_ARCHIVE_STATUS=SUCCESS`; report and terminal local/remote Git blob IDs matched; both byte readbacks passed; root exactly `archive` + `j.txt`; `j.txt` unchanged at blob `373cef88ca2876c342b2a778cafdeff4b2d68986`; complete recursive tree 348 entries, `truncated=false`. CP33 itself remains REVIEW_REQUIRED pending a corrected run.

## CP33 corrected source prepared — metadata key fixed and regression test added

Updated the validator at [reflection_catalog_semantic_integrity_cp33.py](https://github.com/skirkzhdimenya-source/neznay/blob/e018133b50ab3821794aaf0cc065e6fefe6aba68/archive/source/tools/core_sdk_explorer/reflection_catalog_semantic_integrity_cp33.py).

- Corrected immutable source commit: `e018133b50ab3821794aaf0cc065e6fefe6aba68`.
- Git blob: `d5a710bfdeedf1da7394859cf982140a38a40228`.
- Exact source readback verified; 40,431 UTF-8 characters.
- All validator reads and synthetic fixture metadata now use CP32's exact key `child_properties_field_addresses_stored_in_sdk_chain`.
- Added a negative regression case that flips the marker to false and requires rejection. Self-test count is now 8 total: one valid synthetic-model test plus 7 negative cases.
- The previous first-run source remains immutable in Git history; its report/log/receipt remain preserved.

Status: `CORRECTED_SOURCE_PREPARED_NOT_RUN`. Do not mark the semantic audit complete until this corrected exact source passes Mac `py_compile`, all 8 synthetic test cases, and the full pinned CP32 gzip audit. Use the same already-present dataset; do not regenerate CP32 or read the original core. The corrected probe still produces timestamped failure reports on semantic exceptions.

`FPropertyLayoutValidated=NO` remains. If the corrected CP33 run passes, the next step is a readable SDK index/API navigation view; FProperty payload-layout reconstruction remains a separate later stage.


## CP33 second corrected user run — source zero ChildProperties sentinel identified

The user ran corrected source commit `e018133b50ab3821794aaf0cc065e6fefe6aba68`, Git blob `d5a710bfdeedf1da7394859cf982140a38a40228`, against the pinned CP32 gzip. Source and SDK identities matched. macOS `py_compile=0`; all 8 synthetic tests passed (7 negative). The real offline audit returned `REVIEW_REQUIRED` at type `0x75A8B0E10`:

```text
0x75A8B0E10.source child head: zero address must be represented as null
AUDIT_STATUS=REVIEW_REQUIRED
PROBE_EXIT_STATUS=2
```

This second rejection is another CP33 validator overconstraint, not evidence that the SDK gzip is corrupt. Exact CP32 source inspection explains the distinction:
- CP32 copies the original `child_properties` object into each type's `source_metadata`, excluding only the large `field_addresses` list. Thus the original source `head` sentinel `"0x0"` is deliberately preserved there.
- Separately, CP32 normalizes the exported `child_chain_ref` using `None if not head else fmt(head)`; therefore a no-chain type has `source_metadata.child_properties.head == "0x0"` while `sdk_type.child_chain_ref == null`.
- CP33's strict address parser incorrectly rejected the preserved source sentinel when validating the raw source metadata. The normalized SDK reference policy remains correct: exported refs must use null, not zero.

Second-run evidence was archived without overwriting the first attempt:
- Failure report: `archive/reports/probes/SilverPalace_CP33_Corrected_SDK_Semantic_Integrity_20261221_074130.txt`; SHA-256 `3e3f0b3ed1fded5663ed51d90be33b14a043c7a32365cc0610359acd4e5fe76b`; Git blob `241be0971cf258fd97aaa83ba2bc59b0d0bfb166`; upload commit `afdfdb40c6c199c50ba2d6a93d08998e982f398f`; readback VERIFIED.
- Sealed terminal log: `archive/reports/probes/SilverPalace_CP33_Corrected_Terminal_20261221_074130.txt`; SHA-256 `727fb1166bc4dc9b28f2b2e09ac8fb78ec6795ac37e511cf78b6b7b5976f395e`; Git blob `67996b4b5fd51543bbb5cd4caa20ab889de1ecfd`; upload commit `8aaa342e05bd7a3a47291599e3b7bd13619b686e`; readback VERIFIED.
- User-pasted terminal result preserved as normalized Chat Receipt (not a byte-identical local log): `archive/reports/probes/SilverPalace_CP33_Corrected_Chat_Receipt_20261221_074130.txt`; Git blob `65cb45188d0eef40e10172536f9763c7405dea1b`; receipt readback VERIFIED.

The second-run wrapper itself reported `GITHUB_ARCHIVE_STATUS=SUCCESS`; root exactly `archive` + `j.txt`; unchanged `j.txt` blob `373cef88ca2876c342b2a778cafdeff4b2d68986`; complete recursive tree 351 entries, `truncated=false`. CP33 semantic status nevertheless remains REVIEW_REQUIRED until a corrected validator run passes.

### CP33 corrected for source NULL_HEAD sentinel — prepared, not run

Updated `archive/source/tools/core_sdk_explorer/reflection_catalog_semantic_integrity_cp33.py`:
- Immutable source commit: `3f8fcdfaef815094bb0722f6e5e0f6f83670e96a`.
- Git blob: `2ad3bd1fc018babcfc411ba0913efbdfaeddf6a6`.
- Exact GitHub readback verified.
- Address parsing now accepts only the exact raw source sentinel `"0x0"` as null, and only for `source_metadata.child_properties.head`. All normalized SDK references (including `child_chain_ref`) continue to reject zero addresses.
- Synthetic fixture now includes a UCLASS/NULL_HEAD row with raw `head="0x0"`, normalized `child_chain_ref=null`, zero fields, and false chain-storage marker. Added an explicit negative test proving that a top-level `child_chain_ref="0x0"` remains invalid.
- Self-test target: 9 total cases, 8 negative. The new source is `PREPARED_NOT_RUN`; user-side compile, 9 tests, and full CP32 gzip audit are still pending.

No CP32 gzip regeneration or schema change. No core read/capture, process attach, live-memory read, game write or IDA mutation. `FPropertyLayoutValidated=NO` remains.


## CP33 third attempt — stale self-test indices after adding NULL_HEAD fixture

The user ran CP33 source commit `3f8fcdfaef815094bb0722f6e5e0f6f83670e96a`, blob `2ad3bd1fc018babcfc411ba0913efbdfaeddf6a6`, against the exact CP32 gzip (15,191,073 bytes; SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`). Source and SDK identity passed; macOS `py_compile=0`. The self-test exited 1 before the full CP33 data audit:

```text
AuditError: Negative self-test accepted invalid fixture: misordered chain
SELF_TEST_EXIT_STATUS=1
```

Source review identified a stale fixture index after the prior addition of the no-chain UCLASS row:
- Synthetic record indices are now: manifest 0; sdk_type 1–4; sdk_chain 5–6; sdk_alias 7; sdk_field 8–10.
- The misordered-chain negative test still wrote `bad[4]["field_refs"]`, which changes a `sdk_type` row, not a chain. The validator correctly had no reason to reject the fixture, exposing a test-targeting bug.
- The alias Outer negative test also still targeted index 6 (the second chain), and the chain-source-backlink test targeted index 5 rather than index 6. These indexes are corrected together.
- The updated tests now use a small `fixture_row(records, index, expected_kind, label)` helper that asserts the intended record_type before applying each mutation. This prevents a future fixture extension from silently moving a test mutation onto the wrong record.

The user's raw terminal excerpt has been retained as a normalized Chat Receipt (not a byte-identical local terminal log):
- `archive/reports/probes/SilverPalace_CP33_Final_PreSelfTest_Failure_Chat_Receipt_20261221_074758.txt`
- Git blob `cbf4e3030d83f887481a0180de819d993b365e96`
- Receipt commit `06c1942bb67b3ed3b3a7e267e6d9c468f4ff2954`
- Exact GitHub content readback VERIFIED.

### CP33 self-test index correction — prepared, not run

Updated `archive/source/tools/core_sdk_explorer/reflection_catalog_semantic_integrity_cp33.py`:
- New immutable source commit: `99149611ce34d537c18cf2ffc52039e9a0faef37`.
- Git blob: `bd98b2f60b5032c0a2f6ecab508e2a820954e707`.
- Exact GitHub source readback VERIFIED.
- Corrected misordered-chain target to sdk_chain index 5.
- Corrected alias Outer target to sdk_alias index 7.
- Corrected chain-source-backlink target to sdk_chain index 6.
- Added expected-record-type guards for those edits, as well as storage-marker and zero child_chain_ref mutations.
- Test target remains 9 total (1 positive fixture + 8 negative cases). This source is `PREPARED_NOT_RUN`; do not assume the corrected self-test or full semantic audit passes before the next Mac run.

Third attempt did not reach CP32 file parsing; it generated no CP33 semantic report. The wrapper stopped at the failing self-test before its report/log archive stage. No CP32 regeneration, core read/capture, process attach, live-memory read, game write or IDA mutation occurred. `FPropertyLayoutValidated=NO` remains.


## CP33 completed — canonical SDK semantic integrity audit passed (2026-12-21)

The user executed the corrected CP33 source on macOS against the already-archived CP32 gzip. All gates passed:
- Source commit `99149611ce34d537c18cf2ffc52039e9a0faef37`; Git blob `bd98b2f60b5032c0a2f6ecab508e2a820954e707`; source identity VERIFIED.
- CP32 input: 15,191,073 bytes; SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`; identity VERIFIED.
- macOS `py_compile=0`.
- Synthetic self-test PASS: 9 total cases, including 8 negative cases.
- Actual gzip audit: `AUDIT_STATUS=COMPLETE`; `PROBE_EXIT_STATUS=0`.

### Validated canonical SDK model

Schema: `silver-palace-core-sdk/1`; 205,693 JSONL rows:
- manifest: 1
- `sdk_type`: 40,639 (UCLASS 8,542; USCRIPTSTRUCT 8,956; UFUNCTION 23,141)
- `sdk_chain`: 32,726
- `sdk_alias`: 53
- `sdk_field`: 132,274

Semantic relationship totals:
- 7,860 types have NULL ChildProperties heads.
- 32,779 type-to-chain source references resolve to 32,726 unique canonical chain backlinks.
- All 132,274 canonical field references are covered by chains exactly once.
- SuperStruct: 12,557 resolved edges and 28,082 null roots; 0 cycles.
- FField.Next: 99,548 resolved edges and 32,726 null terminals; 0 cycles.
- Shared LuaFunction aliases account for 139 shared-chain field references; canonical Function Outer class distribution is Class=50 and WidgetBlueprintGeneratedClass=3.
- 40,639 Outer stubs are retained; 22,469 targets resolve to exported reflected types. External Outer targets remain preserved as source metadata.
- Dangling type/chain/alias/field references: 0.
- Duplicate type/chain/alias/field records: 0.
- Cross-owner Next links: 0.
- SuperStruct cycles: 0; FField.Next cycles: 0.

The report confirms this was strictly offline/read-only: no core read, new capture, process attach, live-memory read, game-memory write, or IDA change. `FPropertyLayoutValidated=NO` is intentionally unchanged; CP33 proves semantic consistency of the canonical SDK records and graph links, not concrete native FProperty payload offsets/layout.

### CP33 final artifacts

- Semantic report: [SilverPalace_CP33_Final_Semantic_Integrity_20261221_075044.txt](https://github.com/skirkzhdimenya-source/neznay/blob/main/archive/reports/probes/SilverPalace_CP33_Final_Semantic_Integrity_20261221_075044.txt); SHA-256 `95aee7b37266ae13758e45414748bc8bb219294444bf1778ad5a4ff7722209d0`; Git blob `4644f1d4fdc440ffc6eec3b37d63af2df31e96ad`; report archive commit `35156feb0ed532b72dd8ea4903be75a7af0127f3`; byte readback VERIFIED.
- Sealed terminal log: [SilverPalace_CP33_Final_Terminal_20261221_075044.txt](https://github.com/skirkzhdimenya-source/neznay/blob/main/archive/reports/probes/SilverPalace_CP33_Final_Terminal_20261221_075044.txt); SHA-256 `865c53c6fd46d09cbe3d7816d329334a41f42bd16eacacd2dc77feab0c86605e`; Git blob `0f7eeaca4cf5447a889b65eaec511d1cd631ea8c`; terminal archive commit `965fda4fd1417d417a9d80048c1603fe78cf1470`; byte readback VERIFIED.
- User-pasted terminal result preserved as normalized Chat Receipt, not a byte-identical local log: `archive/reports/probes/SilverPalace_CP33_Semantic_Integrity_Chat_Receipt_20261221_075044.txt`; Git blob `6d72aeef9524702ac9f97362ae85cf924ad750f3`; receipt commit `afc10c1dbc9c6a5940fcb39ce715f6e1204132bf`; exact GitHub content readback VERIFIED.

Final user wrapper reported `GITHUB_ARCHIVE_STATUS=SUCCESS`; report and terminal local/remote Git blob IDs match and both byte readbacks are VERIFIED. Root is exactly `archive` + `j.txt`; `j.txt` remains unchanged at blob `373cef88ca2876c342b2a778cafdeff4b2d68986`; complete recursive tree has 355 entries and `truncated=false` at the user's pre-receipt snapshot. No earlier failure report or receipt was overwritten.

### Next workstream

CP33 is complete. Next step should build a readable offline SDK index/navigation layer over the pinned canonical CP32 dataset, using the validated type/chain/alias/field references. It should provide deterministic lookup by type name/address, class/category, SuperStruct, ChildProperties chain, alias pair, field name/address/owner and Next links, while retaining source metadata and clearly labelling unresolved external Outer references. This is separate from the still-unvalidated native FProperty payload layout. Do not change `FPropertyLayoutValidated=NO` until independent layout evidence is obtained.


## CP34 prepared — read-only SDK Navigator v1 (not run)

CP33 established that the canonical CP32 dataset is semantically consistent. CP34 now adds the next planned layer: a local terminal Navigator backed by a derived SQLite index. The index is generated only from the pinned CP32 gzip and is not the canonical source dataset.

### Source and documentation

- Script: `archive/source/tools/core_sdk_explorer/reflection_sdk_navigator_cp34.py`
- Latest immutable source commit: `f9bd282a5ee761f234688ac25eb092a8485ba132`
- Git blob: `b3208062c4f898389f4dceadf3be1f92ec8f7ef9`
- Exact GitHub source readback verified.
- User guide: `archive/docs/SILVER_PALACE_SDK_NAVIGATOR_CP34.md`
- Guide commit: `9ab127605c5ea263ce242c8ba5c0b1b6ee385b35`
- Guide blob: `07bff758f759634dfdd8ae1120df5bc1464ed2bc`
- Exact guide readback verified.

The container could not resolve `raw.githubusercontent.com`, so assistant-side `py_compile` / Python execution is not claimed. Source has been statically reviewed, but the user's Mac must run the 10-case self-test and real build before CP34 can be marked complete.

### Design

CP34 uses only Python's standard library. The build stage:
- pins the input CP32 gzip by exact byte size `15,191,073` and SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`;
- checks schema `silver-palace-core-sdk/1`, source catalog identity/size, manifest totals, record ordering and expected snapshot counts;
- creates indexed SQLite tables for manifest, types, chains, aliases and FFields;
- retains the full per-type and per-field source metadata JSON;
- refuses to overwrite an existing DB or partial DB;
- runs SQLite `PRAGMA integrity_check` before publishing the local DB.

The interactive shell opens the SQLite database with URI `mode=ro` and `PRAGMA query_only=ON`. Available navigation commands: `find`, `type`, `list`, `fields`, `chain`, `field`, `super`, `subclasses`, `aliases`, `outer`, `stats`, `help`, and `quit`.

The separate `check` command opens the derived database read-only and verifies record/category totals, chain/field counts, SuperStruct and Next edge/terminal counts, key reference targets, and SQLite integrity. A 10-case synthetic self-test covers name/address lookup, category/class filtering, inheritance, chain order, field metadata/Owner/Next, alias lookup, reverse Next lookup, optional limits and normalized-reference resolution.

### Current status and next action

Status: `PREPARED_NOT_RUN`. Do not claim a SQLite database exists yet. The user must:
1. Download this exact source commit to `/tmp/reflection_sdk_navigator_cp34.py`.
2. Run `python3 -m py_compile` and `python3 SCRIPT --self-test` (expected 10 self-test cases).
3. Build a new local SQLite path from the existing CP32 gzip.
4. Run `python3 SCRIPT check "$DB"` and verify expected totals / `DATABASE_CHECK=PASS`.
5. Archive the Navigator build report and a sealed terminal log in GitHub with blob + byte readback; retain the derived SQLite database locally on the Mac (it is reproducible and is not uploaded as the canonical SDK).
6. After build/check pass, open the interactive shell and exercise representative lookups before calling CP34 complete.

No CP32 regeneration, core read/capture, process attach, live-memory read, game write or IDA mutation. `FPropertyLayoutValidated=NO` remains. The Navigator must not represent an unresolved/non-exported Outer stub as a broken type edge.


## CP34 first user run — synthetic manifest snapshot gate corrected

The user ran CP34 source commit `f9bd282a5ee761f234688ac25eb092a8485ba132`, Git blob `b3208062c4f898389f4dceadf3be1f92ec8f7ef9`. Source identity and exact CP32 gzip identity passed; macOS `py_compile=0`. The self-test stopped at its first manifest validation with:

```text
CP34_ERROR=SDK snapshot counts changed: {'sdk_type': 4, 'sdk_chain': 1, 'sdk_alias': 1, 'sdk_field': 2, 'total': 9}
SELF_TEST_EXIT_STATUS=2
BUILD_EXIT_STATUS=SKIPPED
CHECK_EXIT_STATUS=NOT_RUN
DATABASE_CHECK_STATUS=NOT_RUN
CP34_STATUS=FAILED
```

This was a CP34 test-policy bug, not an SDK data failure. `validate_manifest` required the production CP32 snapshot counts (40,639 types / 32,726 chains / 53 aliases / 132,274 fields / 205,693 total) even for its deliberate four-type synthetic in-memory fixture. The real build must keep the production count gate; the synthetic self-test must only verify that its own manifest totals equal its own record counts.

### First run evidence archived

- Build report: `archive/reports/probes/SilverPalace_SDK_Navigator_CP34_Run_20261221_080402.txt`; Git blob `ddddd67877fff5a08d29ece2ac131299248faf7e`; upload commit `e9758cbb0bdd2debc0796c74076743055421b9e6`; byte readback VERIFIED.
- Sealed terminal log: `archive/reports/probes/SilverPalace_SDK_Navigator_CP34_Terminal_20261221_080402.txt`; SHA-256 `20e59f36632dd7d8b3da15cc2b1b2daaec0b36e44de3bba59b84695703715dc2`; Git blob `a3914d8e395cd1db4fc295510c6218cb81e0d54b`; upload commit `a9825e8967909d3a38e61e8e4cc2663383bbeb61`; byte readback VERIFIED.
- User-pasted terminal excerpt stored as normalized Chat Receipt (not byte-identical to local log): `archive/reports/probes/SilverPalace_SDK_Navigator_CP34_Manifest_SelfTest_Failure_Chat_Receipt_20261221_080402.txt`; Git blob `2ece3232201f4ffeb6cf7583211726f4f8678d7f`; commit `200290a58a10f95c9d824ecd44215f91b8433514`; content readback VERIFIED.

### CP34 manifest gate correction — prepared, not run

Updated `archive/source/tools/core_sdk_explorer/reflection_sdk_navigator_cp34.py`:
- Corrected immutable source commit: `644ef9b0998fc5caeff0fe1ce37f225922a60e4b`.
- Git blob: `c5a12da11f95aff2e25107c5fd99141355a71a69`.
- Exact GitHub source readback VERIFIED.
- `validate_manifest(..., enforce_snapshot=True)` now keeps exact production count validation by default.
- Only the synthetic in-memory self-test calls `validate_manifest(..., enforce_snapshot=False)`; it still verifies schema, pinned source catalog hash/size, address format and consistency of declared record counts against its own fixture.
- The real CP32 build call leaves strict snapshot enforcement enabled; no production safeguard was weakened.

Updated guide: `archive/docs/SILVER_PALACE_SDK_NAVIGATOR_CP34.md`, blob `b6bcba5ad2290ce9476e49a7f8e73b3525b823f6`; readback VERIFIED.

Next user run must re-download the immutable corrected source, run `py_compile`, all 10 synthetic checks, build a fresh local SQLite path from the existing pinned CP32 gzip, execute the read-only `check`, then archive report and sealed terminal log. The previous database path was reported in the failed run, but build was skipped before DB creation; still use a new timestamped output path to preserve the no-overwrite rule.

Current status remains `PREPARED_NOT_RUN`. No CP32 regeneration, core read/capture, process attach, live-memory read, game write or IDA mutation. `FPropertyLayoutValidated=NO` remains.

## CP34 successful corrected build and database integrity check — 20261221_080718

The user's corrected CP34 run on macOS succeeded using immutable source commit `644ef9b0998fc5caeff0fe1ce37f225922a60e4b` (Git blob `c5a12da11f95aff2e25107c5fd99141355a71a69`) and the pinned CP32 canonical gzip (15,191,073 bytes; SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`). The 10-case synthetic self-test passed; `py_compile=0`. The user wrapper reports `CP34_SELF_TEST_NEGATIVE_CASES=0` and `SELF_TEST_EXPECTED_CASES=VERIFIED`.

The local derived SQLite database was built successfully:
- Path: `/Users/denisrazuvaev/SilverPalace_SDK_Navigator_CP34_20261221_080718.sqlite`
- Size: 831,987,712 bytes
- SHA-256: `2c011ca9c3c0b7ca4dfd6b12c55813501b3cebb8b6e1bf8addaacaea0cf4112a`
- Build exit status 0; `SQLITE_INTEGRITY_CHECK=ok`; database is opened read-only by the Navigator.
- Original CP32 source gzip was not modified.

The read-only database check passed with exit status 0. Counts: 40,639 types (8,542 UCLASS / 23,141 UFUNCTION / 8,956 USCRIPTSTRUCT), 32,726 chains, 53 aliases, 132,274 fields. Additional verified relationships: 32,779 type→chain refs; 7,860 NULL child-chain types; 12,557 SuperStruct edges / 28,082 NULL roots; 99,548 FField.Next edges / 32,726 NULL terminals; 132,274 chain-field refs. Every reported dangling-reference category is 0. `DATABASE_CHECK=PASS`; `DATABASE_MODE=READ_ONLY`; `FPropertyLayoutValidated=NO` remains unchanged.

Archived artifacts:
- Build report: [SilverPalace_SDK_Navigator_CP34_Run_20261221_080718.txt](https://github.com/skirkzhdimenya-source/neznay/blob/main/archive/reports/probes/SilverPalace_SDK_Navigator_CP34_Run_20261221_080718.txt), Git blob `9b075346c1e758c1a2022fc1c21570400886fd40`, local/remote blob equality and report readback VERIFIED.
- Sealed terminal log: [SilverPalace_SDK_Navigator_CP34_Terminal_20261221_080718.txt](https://github.com/skirkzhdimenya-source/neznay/blob/main/archive/reports/probes/SilverPalace_SDK_Navigator_CP34_Terminal_20261221_080718.txt), SHA-256 `4634411eb6892bf0b3fe71a18dbf95b49bdb5160e073d029c3a14c18771f9eae`, Git blob `cb7c3cce738bebc95d5342871a7335569c0a0a4a`, local/remote blob equality and terminal readback VERIFIED.
- User-pasted terminal output: normalized Chat Receipt [SilverPalace_SDK_Navigator_CP34_Chat_Receipt_20261221_080718.txt](https://github.com/skirkzhdimenya-source/neznay/blob/main/archive/reports/probes/SilverPalace_SDK_Navigator_CP34_Chat_Receipt_20261221_080718.txt), Git blob `32e6cafb4691e71f9f41de3ab2538fa7f1262d27`, exact GitHub content readback VERIFIED. It is explicitly not described as byte-identical to the local Terminal log.

The user's final wrapper reports `GITHUB_ARCHIVE_STATUS=SUCCESS`; root exactly `archive` + `j.txt`; unchanged `j.txt` blob `373cef88ca2876c342b2a778cafdeff4b2d68986`; full recursive tree 363 entries, `truncated=false`. The archived terminal log commit is `24f57110327a9033c3b6a353027f70195f70324a`.

**Current CP34 status: BUILD_AND_DATABASE_CHECK_COMPLETE; INTERACTIVE_SHELL_SMOKE_TEST_PENDING.** The next acceptance step is to launch the shell against the new database and exercise representative commands (at minimum `help`, `stats`, a type lookup, and a field/chain lookup). Do not mark the entire Navigator workstream complete until those interactive commands return valid results. No core capture/read, live process attachment/read, game write or IDA mutation occurred. `FPropertyLayoutValidated=NO` remains.

## CP34 interactive shell smoke test — initial commands pass

The user opened the newly built local SQLite database with the CP34 interactive shell:
`/Users/denisrazuvaev/SilverPalace_SDK_Navigator_CP34_20261221_080718.sqlite`.

Observed command results:
- `help`: PASS; all documented commands were printed.
- `stats`: PASS; schema `silver-palace-core-sdk/1`, read-only mode, and counts match the checked database: 40,639 types, 32,726 chains, 53 aliases, 132,274 fields, 205,693 total records.
- `find Actor 5`: PASS; returned five matching types and five named FFields with property classes and Owner addresses. Example type results include `AbilityTargetDataFromActor` at `0x7888B0B10` (UFUNCTION) and `AbilityTask_SpawnActor` at `0x78B0AC810` (UCLASS). The field search returned `Actor` / `ActiveActor` / `ActiveRegionScaleFactors` fields with addresses and owner refs.
- `quit`: PASS; shell returned to the macOS Terminal prompt.

The pasted output is preserved as a normalized Chat Receipt, not a byte-identical local Terminal log:
[SilverPalace_SDK_Navigator_CP34_Interactive_Smoke_Chat_Receipt_20261221_01.txt](https://github.com/skirkzhdimenya-source/neznay/blob/main/archive/reports/probes/SilverPalace_SDK_Navigator_CP34_Interactive_Smoke_Chat_Receipt_20261221_01.txt); Git blob `a449f6ec143d47dac9df6be990684c5315e8f8a7`; exact GitHub content readback VERIFIED.

**Status: CP34 shell launch, help, stats, find, and quit verified.** Type/address resolution followed by fields/chain navigation has not yet been exercised. Next use the exact returned type address `0x7888B0B10` with `type` and `fields`, then inspect an actual returned FField address with `field`, and the reported ChildProperties head with `chain` where available. Do not mark the interactive Navigator fully smoke-tested until these resolution commands are observed.

The CP32 input hash, DB identity and `FPropertyLayoutValidated=NO` are unchanged. No core capture/read, live process attachment/read, game write or IDA mutation occurred.

## CP34 address-navigation smoke test — type, field-chain and FField lookup pass

The user exercised the interactive read-only shell against the local CP34 SQLite database:
`/Users/denisrazuvaev/SilverPalace_SDK_Navigator_CP34_20261221_080718.sqlite`.

Observed:
- `type 0x7888B0B10` PASS: resolved `AbilityTargetDataFromActor`, category UFUNCTION, Class Function; canonical address matches; SuperStruct null; ChildChain head `0x7888B8BF0`; chain role CANONICAL_OWNER; Outer `AbilitySystemBlueprintLibrary` at `0x78B0B3C10`, status EXPORTED_TYPE; NULL_TERMINATED; 2 ChildFields.
- `fields 0x7888B0B10` PASS: resolved the ordered two-field chain. Field 1 `Actor` / ObjectProperty at `0x7888B8BF0`, Owner `0x7888B0B10`, Next `0x7888B8B50`; field 2 `ReturnValue` / StructProperty at `0x7888B8B50`, same Owner, Next null.
- `field 0x789C0AEF0` PASS: resolved `ActiveActor` / ObjectProperty; Owner `0x7912A48D0` named `TransitVehicleActorState`; Previous `0x789C0AF90`; Next `0x789C0AE50`; source metadata row and extension read status OK. Metadata identifies `0x789C0AE50` as a known FField named `PendingActor`, and records two raw pointer candidate slots (+0x48 and +0x50) with that same target. The source metadata labels these as FPROPERTY_LINK_CANDIDATE only; do not promote them to native layout facts or set `FPropertyLayoutValidated=YES`. An additional +0x70 target is an Object Registry match for class `PublicTransitActorBase`.
- The pasted output ends at a fresh `sdk>` prompt. It does not demonstrate that `quit` was processed or that the shell returned to Terminal in this test.

The user's pasted output is archived as a normalized Chat Receipt (not a byte-identical local Terminal log):
[SilverPalace_SDK_Navigator_CP34_Address_Navigation_Chat_Receipt_20261221_01.txt](https://github.com/skirkzhdimenya-source/neznay/blob/main/archive/reports/probes/SilverPalace_SDK_Navigator_CP34_Address_Navigation_Chat_Receipt_20261221_01.txt); Git blob `2352d3304032272b5b87bd5a1b45e033395e7156`; exact GitHub content readback VERIFIED.

**Current CP34 interactive evidence:** type lookup, type→fields chain lookup, and standalone FField lookup all pass. The explicit `chain` command itself and direct `field` lookup of the returned `PendingActor` target have not yet been exercised. Shell exit is not confirmed from this paste. Next use `chain 0x7888B8BF0` and `field 0x789C0AE50`, then `quit` and verify return to the macOS prompt. No core capture/read, process attach, live-memory access, game write or IDA mutation. `FPropertyLayoutValidated=NO` remains.

## CP34 chain command retry — input parsing issue likely; chain address is valid

The user pasted the commands `chain 0x7888B8BF0`, `field 0x789C0AE50`, and `quit` as a group. The transcript shows repeated command echoes and generic `Неизвестная команда или неверные аргументы` parser responses. The standalone `field 0x789C0AE50` lookup did succeed: PendingActor / ObjectProperty; Owner `0x7912A48D0` TransitVehicleActorState; Previous `0x789C0AEF0`; Next `0x789C0ADB0` (Transform). A final `quit` returned to the macOS prompt.

The explicit `chain` command did not produce visible chain output, so it remains NOT_CONFIRMED. Review of the exact pinned CP34 source shows `chain` is dispatched when `shlex.split(line)` yields 2 or 3 tokens, and it loads the chain directly by canonical address. Earlier, `fields 0x7888B0B10` had already loaded and traversed that exact child chain `0x7888B8BF0` successfully. Thus the address is valid; the generic parser response is consistent with the command being combined with other pasted tokens or an input/argument parsing issue, not with a missing chain row. The next retry should be one command per prompt, waiting for output before entering the next command.

Normalized Chat Receipt (not byte-identical local terminal log): [SilverPalace_SDK_Navigator_CP34_Chain_Command_Retry_Chat_Receipt_20261221_01.txt](https://github.com/skirkzhdimenya-source/neznay/blob/main/archive/reports/probes/SilverPalace_SDK_Navigator_CP34_Chain_Command_Retry_Chat_Receipt_20261221_01.txt); Git blob `68c1627409af8d63417996dd8d3bf1a2035c7adf`; exact readback VERIFIED.

Current evidence remains: `type`, `fields`, and `field` lookups PASS; direct `chain` command NOT_CONFIRMED; shell `quit` PASS. Do not mark the entire interactive acceptance complete yet. `FPropertyLayoutValidated=NO` remains. No core/live-memory access, game write or IDA mutation.


## CP34 direct chain command verification — PASS

The user reran the explicit command `chain 0x7888B8BF0` by itself at a fresh `sdk>` prompt against the read-only SQLite database `SilverPalace_SDK_Navigator_CP34_20261221_080718.sqlite`. The command returned a valid chain record:

- Chain head: `0x7888B8BF0`.
- Canonical owner: `0x7888B0B10`, UFUNCTION `AbilityTargetDataFromActor`.
- Field count: 2; termination: NULL.
- Ordered fields: `Actor` / ObjectProperty at `0x7888B8BF0`, then `ReturnValue` / StructProperty at `0x7888B8B50`.
- Owner on both fields: `0x7888B0B10`; the final field has no Next pointer.

This establishes that direct `chain` address resolution works and the chain row is present. The prior grouped-input failure is consistent with entering multiple commands together, but the exact parsing/input cause is not independently proven. The successful retry was one command entered at a time.

The supplied output ends at a fresh `sdk>` prompt, so this particular run does not show `quit` or shell exit. `quit` had already succeeded in the earlier CP34 interactive smoke test.

The user-pasted output is preserved separately as a normalized Chat Receipt (not a byte-identical local Terminal log): [CP34 direct chain command pass receipt](https://github.com/skirkzhdimenya-source/neznay/blob/main/archive/reports/probes/SilverPalace_SDK_Navigator_CP34_Chain_Command_Pass_Chat_Receipt_20261221_081230.txt); exact GitHub content readback is verified below.

### CP34 interactive acceptance status

Representative interactive navigation is now verified across the recorded sessions: `help`, `stats`, `find`, `type`, `fields`, `field`, `chain`, and `quit`. The shell is read-only and the original CP32 gzip remains the pinned source. **CP34 interactive smoke acceptance: PASS.** This does not claim that every optional command has been tested.

No core read/capture, process attach, live-memory read, game write or IDA mutation occurred. `FPropertyLayoutValidated=NO` remains; the indexed FField links and raw candidate metadata do not independently validate native FProperty payload layout.


## CP34 terminal output accidentally re-entered as shell input — explained

The user supplied another CP34 interactive transcript. The first command, chain 0x7888B8BF0, succeeded and printed the valid two-field chain for AbilityTargetDataFromActor. The transcript then shows a new sdk> prompt followed by text starting CHAIN: 0x7888B8BF0, followed by parser errors. Because those result labels appear after the prompt, the shell attempted to interpret the displayed output as new commands. This is consistent with the command output having been pasted/entered back into the REPL, not with SQLite corruption or a failed chain lookup.

Practical usage: enter only a command after sdk>; wait for the output and the next sdk> prompt; do not paste/copy the program result text back into that prompt. To leave the shell, enter quit once at the prompt.

Normalized Chat Receipt (not a byte-identical local Terminal log): [CP34 output pasted back into shell receipt](https://github.com/skirkzhdimenya-source/neznay/blob/main/archive/reports/probes/SilverPalace_SDK_Navigator_CP34_Output_Pasted_Back_Chat_Receipt_20261221_081230.txt); exact GitHub content readback verified after commit.

The direct chain lookup remains PASS. This latest transcript does not show a quit command or shell exit. Existing overall CP34 interactive acceptance remains PASS for the representative commands observed across sessions. FPropertyLayoutValidated=NO remains. No core/live-memory access, game write or IDA mutation.


## CP35 prepared — compare the embedded core executable UUID with the active IDA image

### Why this is the next gate

CP17–CP22 already performed the broad FProperty payload/link census and semantic relationship checks. CP23's broad static IDA displacement census was completed but its offset-window heuristic did not establish reliable FProperty object-base data flow. CP24–CP26 then anchored the IDA analysis in actual Reflection functions and confirmed field iteration and property-type registration. However, the CP26 report explicitly states that the IDA executable identity was not yet matched to the historical core snapshot.

The core is the existing 11,733,532,672-byte snapshot associated by prior project evidence with internal game build 1.0.0.31. CP26 precisely identified the currently loaded IDA input as:
- File size: 223,521,760 bytes.
- SHA-256: `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`.
- Mach-O LC_UUID: `149022EB-5FDB-350F-8818-F8AB7AE9DAA0`.
- Bundle metadata: `com.elementagames.silverpalace.apple`, short version `1001.0.1`, bundle version `1`.

The bundle strings alone do not prove the core/IDA executable match. The existing CP2 helper already locates the unique embedded ARM64 MH_EXECUTE header in the core and calculates its slide, but it does not parse `LC_UUID`. A focused identity probe is therefore the smallest evidence-producing next action before any further IDA offset promotion.

### New probe source

- Added `archive/source/tools/core_sdk_explorer/core_ida_image_identity_probe_cp35.py`.
- Immutable source commit: `043d4e119cbec593cdcc364f3f7f654b9de87e8a`.
- Git blob: `820f8d7ef37d8ac56dca14a0098546eceeca4633`.
- Exact source readback from current `main` returned 9749 characters and contains the expected LC_UUID parser and identity status fields.
- It imports the existing read-only `core_address_space_probe.py` and `fname_pool_candidate_layout_probe.py` helpers from the same directory; both are pinned to this source commit for the user run:
  - CP1 CoreAddressSpace: blob `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`.
  - CP2 embedded-main-image locator: blob `086d1aa34e598c32d32f2ca6c867bb40088f0c8b`.
- Expected IDA UUID: `149022EB-5FDB-350F-8818-F8AB7AE9DAA0`; expected IDA executable SHA-256 is recorded as reference only. The core probe compares LC_UUID; it does not pretend to calculate an executable SHA-256 from the core's mapped image pages.

### Probe behavior and acceptance

- Uses only the existing `~/sp.multikey.core` through read-only `mmap.ACCESS_READ`.
- Reuses CP2's already tested unique embedded main ARM64 MH_EXECUTE-header locator and computed slide; parses the load-command table and extracts exactly one `LC_UUID` (0x1B).
- Reports the embedded image header VA, preferred text base, slide, segment index, UUID and exact UUID match/mismatch status.
- Has five synthetic parser self-tests (single UUID, missing UUID, duplicate UUID, invalid command size and trailing command bytes).
- Status values are explicit: `MATCH`, `MISMATCH`, `UNVERIFIED`, `AMBIGUOUS` or `FAILED`. A mismatch does not silently permit later offset promotion.
- Does not create or modify a core, attach to the game, read live memory, write game memory, or change the IDA database.
- Does not modify the CP1/CP2 sources or rerun prior FProperty scans.
- Output: `/tmp/SilverPalace_Core_IDA_Image_Identity_CP35_<tag>.txt`.

### Execution status and next action

**Status: PREPARED_NOT_RUN.** The source is committed and readback-checked, but it has not yet been compiled or run on the user's Mac. Do not claim a core/IDA UUID match until a report from that run confirms it.

Next user action: run the commit-pinned Terminal block that downloads CP1, CP2 and CP35 from immutable commit `043d4e119cbec593cdcc364f3f7f654b9de87e8a`, checks each Git blob, runs `py_compile` and the five CP35 self-tests, executes the read-only identity probe, then automatically archives its report and terminal log to `archive/reports/probes/` with Git blob equality, byte readback, root layout, unchanged `j.txt`, and `truncated=false` checks.

If UUID matches, proceed to a narrow Reflection-rooted native-use trace for the remaining FProperty scalar/link semantics. If it mismatches, first locate/use the correct executable identity for this core; do not apply IDA offsets across builds. In either case keep `FPropertyLayoutValidated=NO` until all layout fields and relationships are independently confirmed.


## CP35 first user run — embedded core UUID equals IDA UUID; comparison-format bug corrected

User ran the initial CP35 on the existing core `/Users/denisrazuvaev/sp.multikey.core`. Source hashes and compilation passed; all five original parser self-tests passed. The probe found exactly one embedded main ARM64 `MH_EXECUTE` header:
- Header file offset `0x114000`, runtime VA `0x1004D0000`, preferred text base `0x100000000`, slide `0x4D0000`, segment index 0.
- Exactly one `LC_UUID` was found.
- Core UUID raw hex: `149022EB5FDB350F8818F8AB7AE9DAA0`.
- CP26 IDA UUID: `149022EB-5FDB-350F-8818-F8AB7AE9DAA0`.

**Interpretation correction:** these represent the exact same 16 UUID bytes. Initial CP35 returned `IDA_UUID_MATCH=NO` only because it compared an unhyphenated hex string to a hyphenated UUID literal. Its `IDENTITY_STATUS=MISMATCH` and exit code 3 are therefore invalid conclusions, not evidence of different executables. The core/IDA Mach-O UUID match is established by normalizing the formatting; exact executable SHA equality is not asserted from this LC_UUID comparison alone.

The pasted output is preserved as a normalized Chat Receipt (not byte-identical to local report/log): `archive/reports/probes/SilverPalace_Core_IDA_Image_Identity_CP35_Chat_Receipt_20261221_080109.txt`. The actual report and terminal log were separately uploaded by the user's wrapper and both Git blob/readback checks passed:
- Report: `archive/reports/probes/SilverPalace_Core_IDA_Image_Identity_CP35_Report_20261221_080109.txt`, blob `763b9335d6a2baa1113334b60d97de2322410554`, readback VERIFIED.
- Terminal log: `archive/reports/probes/SilverPalace_Core_IDA_Image_Identity_CP35_Terminal_20261221_080109.txt`, blob `cb8a899a3e3438e707bc7cf94937a5d03dc3d903`, readback VERIFIED.

The wrapper failed after those two uploads: it placed the main probe block in a `...` pipeline with `tee`, so `J_TXT_BASELINE` and other shell variables were set in a subshell and were unavailable to the parent during the final repository-invariant gate. Thus the user did **not** obtain final `ROOT_LAYOUT_VALID`, `J_TXT_UNCHANGED`, or `TREE_TRUNCATED` markers from that run. Do not claim those checks from the first run.

### CP35 source correction

The source path `archive/source/tools/core_sdk_explorer/core_ida_image_identity_probe_cp35.py` has been updated on current `main` to normalize UUIDs before comparison (remove hyphens, uppercase, validate exactly 32 hex digits). Added self-tests cover plain and hyphenated UUID normalization, mixed-format equality, and invalid input. The original source commit remains immutable and is retained for audit; the corrected run must pin the new immutable commit/blob.

**Status:** core executable `LC_UUID` equals active IDA image `LC_UUID`; corrected CP35 source committed but rerun pending. The corrected probe still reads only the existing core. The wrapper must avoid pipeline subshell variable loss (capture its main block to a log with simple redirection, then display the log) and must complete root/j.txt/tree verification after both uploads. Keep `FPropertyLayoutValidated=NO`; the next research step after the corrected gate is a targeted Reflection-native FProperty-use trace, not another broad scan.


CP35 source review follow-up: the trailing-command-bytes self-test fixture is also corrected to append exactly one zero byte (rather than the four printable bytes represented by an escaped backslash sequence). This does not change the result of the UUID comparison; it makes the malformed-command fixture precise. Current corrected source commit: `f6b93252c9b0c88c704e1a392ca30961b1e15194`, blob `6e7628059b7da285d9053b2990227f5d0ad9dcf8`. The user-visible first-run evidence remains unchanged and is archived separately.


## CP36 prepared — identify the receiver of the UE-rooted +0x38 bit-test function

### Evidence that motivates this narrow trace

CP35 established that the embedded core executable and the active IDA input share the same Mach-O LC_UUID `149022EB5FDB350F8818F8AB7AE9DAA0`. The current active IDA image can therefore be used for targeted static correlation to this core snapshot.

CP23's broad displacement scan remains rejected as semantic evidence. CP24 did, however, find a Reflection-specific cluster:
- `0x1013843C8`, `0x10138441C`, `0x101384470`, `0x1013844EC`, and `0x101384528` are pure-virtual fallback stubs for FProperty's GetCPPType / GetCPPTypeForwardDeclaration / Identical / ExportText / ImportText methods. They record UnrealType.h source locations and call the pure-virtual diagnostic helper; they are not concrete native payload implementations.
- `0x101384588` is the analogous FObjectPropertyBase::GetCPPTypeCustom pure-virtual fallback.
- `0x1013A3910` is a separate UE-anchored function whose xref context references the `UClass*` type string at `0x10A9066B8`. Its body loads a 64-bit word from receiver candidate `X0+0x38` and tests bits `0x0100000000000000` and `0x0004000000000000`. The CP24 report does not establish receiver class/provenance; it must not yet be named as an FProperty method or used to promote +0x38.

### New probe source

- Added `archive/source/tools/core_sdk_explorer/ffield_native_use_property_flags_trace_ida_cp36.py`.
- Immutable source commit: `0541342ecd299a5ed7ff265d3f5ec596b6a98621`.
- Source blob: `undefined`.
- The source is intentionally narrow: it checks the active IDA input's Mach-O LC_UUID against the CP35-confirmed UUID; inspects the full body/decompilation of `0x1013A3910`; enumerates code/data xrefs to that function and its `UClass*` string; dumps bounded qword neighborhoods around data-reference cells; and inspects xrefs to the already confirmed FProperty pure-virtual fallback anchors.
- No broad instruction census and no IDB mutation. There is no rename payload, no name/comment application, and no FProperty member-name promotion.

### Execution status / interpretation gate

**Status: PREPARED_NOT_RUN.** The source is committed and must be fetched by its immutable commit URL, syntax-checked with `python3 -m py_compile`, then run in the existing IDA database with **File → Script file…**. Do not execute it under system Python; it imports IDA modules.

Review whether the incoming xrefs establish that `0x1013A3910` is stored in a UClassProperty/FProperty-derived vtable slot or whether the code is unrelated. Only if the receiver's type/provenance is independently established can the +0x38 bits be considered property flags. Otherwise classify the candidate as unresolved and trace a different UE-rooted concrete method. `FPropertyLayoutValidated=NO` remains.


## CP36 user result — UE-rooted +0x38 bit-test candidate, receiver still unresolved (2026-12-21)

### Preserved user report

- User supplied the full 47,540-byte / 679-line CP36 IDA report as `Вставленный текст(3).txt`.
- Archived the report in full at `archive/reports/ida/SilverPalace_FProperty_Flags_Native_Trace_CP36_20261221.txt`.
- GitHub commit: `ac5b6bb961855ef0c3fa935aa6334a6ff39ff2cb`.
- Git blob: `00802c8bca401484577ae6ee32f7c87e11d768da`.
- The source file's UTF-8 byte count was verified as 47,540. GitHub text readback exactly matched the uploaded report text, and the returned blob SHA matched the current recursive tree entry.
- No separate standalone Terminal log was supplied with this upload; only the full IDA report is claimed archived.

### Input identity and safety

- IDA image base: expected/actual `0x100000000`.
- Input executable UUID: `149022EB5FDB350F8818F8AB7AE9DAA0`; exact match to the CP35 embedded core UUID.
- The report concludes `CP36_STATUS=READ_ONLY_TARGETED_XREF_TRACE_COMPLETE`.
- `IDB_MODIFIED=NO`, no function renames or comments, no byte/type/structure modifications, no process attach, no live-memory read or game write.
- `FPropertyLayoutValidated=NO` is explicitly retained.

### Function body at 0x1013A3910

- Function remains generically named `sub_1013A3910`; do not rename it yet.
- It loads a 64-bit value from receiver `X0+0x38`.
- It tests bit 56 (`0x0100000000000000`) and bit 50 (`0x0004000000000000`).
- Depending on those bits and argument `W2` bit 8 (`0x100`), it formats one of `TSubclassOf<%s>`, `T`, or `UClass*`; the `UClass*` string has one xref, from this function itself.
- The function has zero direct code references in the IDA database. Two data references store its address at `0x10B637D58` and `0x10B646A00`.
- Both data-reference neighborhoods show matching 20-qword windows centred on the target pointer: addresses 0x10B637D08..0x10B637DA0 and 0x10B6469B0..0x10B646A48, with the same preceding and following function pointers. This is consistent with duplicate copies of one vtable-like method-pointer sequence, but the report does not identify the owning C++ class or prove which object type is passed as `X0`.
- Consequently the body is strong evidence for a UE property/type-string helper candidate, but it does not yet prove that the receiver is FProperty-derived. Do not assign `PropertyFlags` to +0x38 or map bits 56/50 to CPF names from this report alone.

### FProperty fallback anchors and what they do / do not show

- The six related pure-virtual fallback anchors were examined via their incoming data xrefs and bounded qword neighborhoods: FProperty GetCPPType, GetCPPTypeForwardDeclaration, Identical, ExportText, ImportText, and FObjectPropertyBase GetCPPTypeCustom.
- Their pointers appear in multiple other method-pointer/data-table neighborhoods (counts are recorded in the raw report), but CP36 did not prove that the two `0x1013A3910` tables are one of those FProperty vtables or establish a shared class identity.
- This remains a useful lead: compare the target's complete method-pointer sequence against the concrete candidate descriptor/class tables around the FProperty fallback anchors, and inspect the target's adjacent methods such as `0x1013A3B60` and `0x1013845DC` with callers/callees to obtain type provenance. This should be a narrowly scoped follow-up, not a broad displacement scan.

### Next step

Prepare CP37 as a targeted static IDA comparison of the two exact target tables (`0x10B637D08..0x10B637DA0` and `0x10B6469B0..0x10B646A48`) against nearby FProperty/FObjectPropertyBase method-pointer tables, with function-body/caller/callee inspection for the immediate neighboring entries. The objective is to identify a concrete owning class and receiver convention, or explicitly conclude the tables are not demonstrably FProperty-derived. Do not change IDA names or comments unless the evidence establishes semantics. Keep `FPropertyLayoutValidated=NO`.


## Стратегическая коррекция после CP36 — CP37 возвращён к расширению SDK (2026-12-21)

### Почему CP37 IDA table comparison отложен

В предыдущей записи CP36 ближайшим действием был предложен статический IDA diff двух method-pointer окон вокруг `0x1013A3910`. После сверки всей последовательности CP17–CP36 с реальной структурой CP32/CP34 это признано низкоприоритетным для основной цели: оно могло бы прояснить один receiver, но не расширяло бы Reflection SDK.

Эта рекомендация **отложена, не удалена из истории**. Возвращаться к ней следует только если конкретный unresolved вопрос блокирует восстановление поля/ссылки, нужной SDK-модели. Следующее действие должно увеличивать покрытие данных SDK.

### CP37 — offline property-reference enrichment подготовлен

**Цель:** использовать уже экспортированные CP32 `source_metadata`, CP19–CP22 validation results и построенную SuperStruct graph, чтобы сформировать отдельный нормализованный слой property-reference edges. Не повторять чтение core и не модифицировать исходный CP32 gzip.

- Source: `archive/source/tools/core_sdk_explorer/reflection_catalog_property_reference_enrichment_cp37.py`.
- Immutable source commit: `c4870e8ef61f80bb8fd6ffca032c505da0b7da5e`.
- Current Git blob: `63ec76cdfaa338de16e5204176ddb3995af0d41f`; 49,857 UTF-8 bytes.
- Source path was fetched back from current `main`; returned blob matches the recorded source blob.
- Documentation: `archive/docs/SILVER_PALACE_SDK_PROPERTY_REFERENCES_CP37.md`; blob `f9be1f330aed1a4f788cdb00af73746238d865aa`.
- Exact source input is the CP32 gzip, 15,191,073 bytes, SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`; expected record counts: 40,639 types, 32,726 chains, 53 aliases, 132,274 fields, 205,693 total.
- The script refuses different input bytes/hash/counts and preserves CP32 unchanged.

### What the CP37 reference layer represents

1. **Property-link candidates** at +0x48/+0x50/+0x58/+0x60. For every non-null pointer it cross-checks the target against CP32 `sdk_field` identity/name/class/Owner, checks that the target Owner is the source Owner or a SuperStruct ancestor, and checks each per-slot graph for cycles. It retains the neutral name `PROPERTY_LINK_CANDIDATE`; it does not invent standard Unreal PropertyLink member names.

   CP19 population expectations (non-null/null): +0x48 104,863/27,411; +0x50 23,554/108,720; +0x58 10,368/121,906; +0x60 25,062/107,212.

2. **Registry type references** from the CP19 class-specific slots, including InterfaceProperty. Individual target UObject stubs and target object classes must match the CP32 metadata and CP19's full class/slot audit. Targets outside the selected 40,639 reflected-type export remain explicit registry-stub-only references rather than being dropped.

3. **Nested FField children** for Array/Map/Set/Optional. CP19 validated the complete class/slot populations as valid external FFields with Owner tag 0 pointing to the parent FField. CP32 stores the addresses but not the complete nested FField identity. CP37 therefore records the target address and CP19 validation provenance while deliberately leaving target name/class null and marking the target as not exported in CP32. This is a known SDK coverage gap, not a missing or invalid target.

4. **Scalar candidates** are available as named candidate columns in the local database: FField +0x30, +0x38, +0x44, and owner +0x58. They remain candidates, +0x38 bits remain uninterpreted, and no CPF bit names or generic Unreal member names are promoted.

### CP37 outputs and local interface

The script creates:
- a separate compressed JSONL sidecar with its own manifest and `sdk_property_ref` rows;
- a local SQLite database containing `sdk_type`, `sdk_field`, and indexed `sdk_property_ref` tables;
- a text audit report with counts, source hashes, SQLite integrity and read-only invariants.

The interactive shell is read-only and supports `refs`, `incoming`, `owner-refs`, `field`, `stats`, `help`, and `quit`.

The reference sidecar is a derived dataset and must be preserved under `archive/data/` after a successful user run; report and terminal log belong under `archive/reports/probes/`. The SQLite database remains local/reproducible, like CP34.

### Source review corrections and execution status

During source review, the initial SQL manifest placeholder count and zero-pointer handling were found and corrected before asking the user to run it. A further correction made the Owner reference column generic so nested FField Owner tag-0 references are not mislabeled as UObject/type owners. Self-tests explicitly cover the `0x0` pointer sentinel.

**Status: PREPARED_NOT_RUN.** The current source readback/blob is verified, but no claim is made that Python compilation, the 11 self-tests, the CP37 build, or database checks have run on the user's Mac. The actual runtime must be accepted only from the user's resulting report and terminal output.

### Next step after CP37 acceptance

If CP37 passes all fixed population, owner-lineage, cycle and database-integrity gates, use only its nested-child addresses to materialize the missing nested FField identities from the existing core. This must be a targeted dereference of the known Array/Map/Set/Optional addresses, not another broad core scan. Then continue the main sequence with UFunction parameter/type/return/out flags, parameter size and Func classification. Keep `FPropertyLayoutValidated=NO` until the scalar and subclass payload layouts are independently closed.


## CP37 user run — property-reference model and SQLite build completed (2026-12-21 09:33)

### Execution identity and gates

The user ran the immutable source `reflection_catalog_property_reference_enrichment_cp37.py` from commit `c4870e8ef61f80bb8fd6ffca032c505da0b7da5e`, expected blob `63ec76cdfaa338de16e5204176ddb3995af0d41f`. The user-side source Git blob matched exactly. CP32 input matched 15,191,073 bytes and SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`. macOS `py_compile` passed; all 11 CP37 self-tests passed. Build exit 0; `AUDIT_STATUS=COMPLETE`; database check exit 0.

### New typed reference layer

From the existing CP32 SDK data only:
- 40,639 type rows indexed;
- 132,274 FField rows indexed;
- 32,726 canonical chains indexed;
- 234,149 normalized `sdk_property_ref` rows produced.

Relation counts:
- `PROPERTY_LINK_CANDIDATE`: 163,847.
- `REGISTRY_TYPE_REFERENCE`: 59,518.
- `NESTED_FFIELD_CHILD`: 10,784.

Target export status:
- 163,847 targets resolve to canonical exported SDK FFields.
- 53,046 registry targets are also in the exported Reflection type set.
- 6,472 registry targets remain valid UObject registry stubs outside the selected Reflection type set.
- 10,784 nested FField child addresses are CP19-validated but their names/classes remain explicitly null because CP32 does not export their full identities.

Four link populations and graph gates:
- +0x48: 104,863 non-null / 27,411 null; cycles 0.
- +0x50: 23,554 non-null / 108,720 null; cycles 0.
- +0x58: 10,368 non-null / 121,906 null; cycles 0.
- +0x60: 25,062 non-null / 107,212 null; cycles 0.
- Owner lineage validation PASS; registry target class validation PASS; all population gates match CP19.

### SQLite navigator

Local database:
`/Users/denisrazuvaev/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`
- 998,715,392 bytes.
- SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`.
- SQLite integrity `ok`.
- Counts: 40,639 types / 132,274 fields / 234,149 property references.
- Query plan confirms the source-field lookup uses `idx_property_ref_source`.
- This derived DB remains local and reproducible; it is not uploaded to the repository.

### Archived report and terminal log

The report was archived and its fetched Git blob matches:
- `archive/reports/probes/SilverPalace_SDK_Property_Reference_Enrichment_CP37_20261221_093301.txt`
- blob `6d640b2d9a3d4a4633b98c8fc6b6beb7c7e4dbd5`, 2,950 bytes.

The terminal log was archived and its fetched Git blob matches:
- `archive/reports/probes/SilverPalace_SDK_Property_Reference_Enrichment_CP37_Terminal_20261221_093301.txt`
- blob `8f8266be9ec17dae9aaec56be50fbfc404e3dd24`, 6,645 bytes.

User-pasted run is preserved as a normalized Chat Receipt, not claimed byte-identical to local files:
- `archive/reports/probes/SilverPalace_SDK_Property_Reference_Enrichment_CP37_Chat_Receipt_20261221_093301.txt`
- commit `c4488981e280d652440c091589836a4d2f1cf4c0`.

### Binary sidecar: repository entry exists; byte readback still pending

Expected sidecar:
- Local path: `/tmp/SilverPalace_SDK_Property_References_CP37_20261221_093301.jsonl.gz`
- 6,157,162 bytes.
- SHA-256 `9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673`.

The initial Terminal wrapper printed `transform: short source buffer` while attempting `gh api -H "Accept: application/vnd.github.raw+json"` retrieval. Its final status was `REFERENCE_DATASET_READBACK=FAILED` / `GITHUB_ARCHIVE_STATUS=FAILED_OR_PARTIAL`.

A separate Git tree lookup immediately afterward confirmed that the sidecar **does exist** at:
`archive/data/SilverPalace_SDK_Property_References_CP37_20261221_093301.jsonl.gz`
with size 6,157,162 bytes and Git blob `e7e17c7bd1305088c8163a5c2f32d2f52035aed8`. Thus the upload appears to have succeeded; the failure is on the raw/text retrieval path. The exact local-vs-remote byte comparison is not yet claimed. The next check must use Git Blobs API's Base64 `content`, decode it on macOS, and compare the decoded bytes and Git blob SHA to the local gzip. Do not rerun CP37 or upload a duplicate unless that comparison shows a mismatch or the tree entry is absent.

### Safety and repository state

`CORE_READ=NO`, `NEW_CORE_CAPTURE=NO`, `PROCESS_ATTACHED=NO`, `LIVE_MEMORY_READ=NO`, `GAME_MEMORY_WRITTEN=NO`, `IDA_READ=NO`, `IDA_CHANGED=NO`, `CP32_SOURCE_MODIFIED=NO`. `FPropertyLayoutValidated=NO` remains.

At the user's initial final check: main `a9f5988633af4e05cbcece5431995b648f87b9d7`; root exactly `archive/` and `j.txt`; `j.txt` blob unchanged at `373cef88ca2876c342b2a778cafdeff4b2d68986`; recursive tree 380 entries, `truncated=false`.

### Next step after binary readback

Once the gzip byte comparison passes, mark CP37 archive complete. Then build the next SDK stage by materializing only the CP19-validated nested FField addresses to fill their missing name/class/type identities; do not repeat broad core scans. After that, progress to UFunction parameter/type/return/out flags, parameter size and `Func` classification.


## CP37 binary sidecar readback — byte-for-byte verification PASS; CP37 closed (2026-12-21)

The user ran the follow-up Git Blobs API verification against the already uploaded CP37 gzip. The verification used the Git tree entry and fetched the blob's Base64 `content`, decoded it locally, then compared the remote bytes directly with the existing local sidecar.

Exact results:
- Main before this receipt: `222164dc4896c02fe85869b72f683d35f1c1aa10`.
- Repository tree entry: `archive/data/SilverPalace_SDK_Property_References_CP37_20261221_093301.jsonl.gz`.
- Tree blob: `e7e17c7bd1305088c8163a5c2f32d2f52035aed8`; tree size 6,157,162.
- Local bytes: 6,157,162; remote decoded bytes: 6,157,162.
- Local Git blob: `e7e17c7bd1305088c8163a5c2f32d2f52035aed8`.
- Remote decoded Git blob: `e7e17c7bd1305088c8163a5c2f32d2f52035aed8`.
- Local SHA-256: `9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673`.
- Remote decoded SHA-256: `9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673`.
- `BYTE_FOR_BYTE_EQUAL=True`.
- `CP37_BINARY_ARCHIVE_READBACK=PASS`.
- `gzip -t`: `GZIP_INTEGRITY=PASS`.

This resolves the earlier misleading wrapper status `REFERENCE_DATASET_READBACK=FAILED`: the upload had succeeded; only the raw/text retrieval path failed on binary gzip. The data blob is now proven byte-identical to the local output.

The exact user-pasted terminal result is preserved as a Chat Receipt (not represented as a separately supplied local terminal log):
`archive/reports/probes/SilverPalace_SDK_Property_Reference_Enrichment_CP37_Binary_Readback_Chat_Receipt_20261221_093301.txt`
- Commit: `ec9836fb138b29881973f19ce27c01e5ee123a23`.

**CP37 is now COMPLETE, including data/report/terminal archival and binary byte readback.** Its derived artifacts are the CP37 JSONL sidecar in `archive/data/`, report and sealed terminal in `archive/reports/probes/`, and local SQLite navigator on the user's Mac. CP32 remains unchanged. `FPropertyLayoutValidated=NO` remains.

The main SDK gap exposed by CP37 is now concrete: 10,784 nested FField child references have known addresses and CP19-validated Owner-tag-0 relationships, but CP32 does not contain their complete name/class/type identities. Next stage should materialize only those already-known addresses from the existing core using the proven CP15/CP19 FField decoder, classify each target's FFieldClass, owner, name and subclass payload, and create a separate deduplicated nested-field layer. No broad rescan is justified. After nested FField identities are included, continue the primary project sequence with UFunction parameter/type/return/out flags, parameter size and `Func` classification.


## CP38 prepared — targeted materialization of CP19-validated nested FField references (2026-12-21)

### Objective and relationship to the main SDK

CP37 exposed the exact next gap: 10,784 `NESTED_FFIELD_CHILD` parent/slot relationships whose target addresses had been decoded and owner-validated by CP19, but whose nested FField identities were not part of CP32's canonical ChildProperties field set. CP38 is designed to materialize these known addresses and add their names, FFieldClass identities, raw header data, optional subclass extension data and class-specific pointer candidates to a separate SDK layer.

This is not a new general FField/ChildProperties scan. The only candidate addresses CP38 may dereference are target addresses from the pinned CP37 sidecar.

### Source, documentation and pins

- Source: `archive/source/tools/core_sdk_explorer/reflection_catalog_nested_ffield_materialization_cp38.py`.
- Current implementation commit: `7a41bba75de96e44d00c761c18c1d6bcdac44f33`.
- Current Git blob: `6ca5d772c1c5d83c711e05947a5b329842228098` (40,257 UTF-8 bytes).
- Guide: `archive/docs/SILVER_PALACE_SDK_NESTED_FFIELDS_CP38.md`.
- Guide blob: `f7f8b75641b7edc9b122c279793e9d03a4948515`.
- The CP32 and CP37 dataset paths, exact sizes and SHA-256 values are pinned in source. The existing UObject registry gzip is also size/hash-pinned. The existing core is checked by CP15 initialization for the expected size, slide, runtime UObject array and known FName controls.

CP38 uses the existing helpers, all pinned to immutable dependency revision `042a1095a7868a31bf49ca9e11f3f27646203dfc`:
- core address-space parser blob `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`;
- GUObjectArray discovery blob `4bb17b8beb7ac35745a1a78aff1e6d4628077838`;
- UObject reflection relationship reader blob `8aa08cdcd167ac89b8ffc23cc0d5203cf2a1db9f`;
- CP14 UStruct/ChildProperties validator blob `2baaf1dc62175827f23c89dff91f288f6d42b409`;
- CP15 FField reader blob `a7d8212da067a503290b2f38f96cb7b2656da1ae`;
- CP18 FField extension decoder blob `b9a1fe2df393d12190e90522a1e9226dc0aebb86`;
- CP19 nested-field signature/Owner/name validator blob `023c27669ffa2b44ee6883eddec4ed2cccfd5734`.

### Materialization gates

For each CP37 nested reference CP38 verifies that:
- its source parent address/class/name exists in CP32;
- the source pointer at the exact parent extension slot equals the CP37 target address;
- the target is external to the CP32 canonical field set and passes the same CP19 `candidate_field` signature rule;
- its FFieldClass descriptor and name resolve cleanly;
- Owner tag is 0 and Owner points to the exact parent FField;
- Array/Set/Optional exact-name and Map `_Key`/`_Value` aggregate counters match CP19.

The source review identified that 10,784 is the number of relationships, **not a known unique target-address count**. CP19 did not publish a unique-address census. CP38 therefore deduplicates by target address, allows a single target referenced from multiple slots of the same parent, rejects cross-parent reuse, and outputs separate object and relationship rows. The number of unique nested FFields is measured at runtime and is not hardcoded to 10,784.

The 0x60-byte subclass extension is read where available. If an identity/header validates but its optional extension read does not, CP38 retains the field identity with explicit extension status and marks subclass payload completeness PARTIAL rather than dropping the object or claiming the extension was read.

### Expected outputs

- Separate compressed JSONL with one deduplicated `sdk_nested_ffield` object per unique target and one `sdk_nested_ffield_relation` per source/slot relationship.
- Local SQLite with `sdk_nested_ffield` and `sdk_nested_ffield_relation` tables and name/class/parent/target indexes.
- Report with unique-target count, 10,784 relationship count, field-class histogram, CP19 name counters, extension completeness, read counters, safety invariants and SQLite integrity.

Nested-child pointers discovered inside newly materialized FFields are recorded as further candidates but are not recursively followed by CP38. This separates initial known-address materialization from any later recursive closure investigation.

### Status

**PREPARED_NOT_RUN.** The source and guide were read back from main with the recorded Git blobs. User-side downloads of the seven immutable dependencies and CP38 source, source blob checks, `py_compile`, 14 self-tests, targeted core read, JSONL/SQLite build and automatic report/dataset/terminal archival have not yet been run. No runtime completion is claimed. No IDA action is planned or required.

Safety invariants: use only existing `~/sp.multikey.core` via read-only mmap and the pinned CP32/CP37/registry inputs; do not capture another core, attach to the game, read live memory, write game memory or mutate IDA. `FPropertyLayoutValidated=NO` remains.

### Next primary SDK stage

After CP38 validates and archives, review whether its materialized nested fields contain further nested-child pointers that are needed to make container property types complete. Then progress to the main UFunction work: parameter fields and types, return/out/parm flags, parameter block size, FunctionFlags and native/thunk/interpreter `Func` classification.


## CP38 complete — nested FField objects materialized, validated and archived (2026-12-21 09:50:14)

### Execution and source verification

The user ran CP38 with tag `20261221_095014`.
- CP38 source commit used: `7a41bba75de96e44d00c761c18c1d6bcdac44f33`, blob `6ca5d772c1c5d83c711e05947a5b329842228098`.
- All seven pinned helper source blobs and CP38 source blob matched their expected immutable IDs.
- All eight Python source files passed `python3 -m py_compile`.
- CP32, CP37 and UObject registry exact byte sizes and SHA-256 values passed.
- Existing `~/sp.multikey.core` passed the 11,733,532,672-byte precheck and CP15's core/slide/runtime-array/name-state initialization.
- CP38 self-tests: 14/14 PASS, including 3 negative cases.
- Probe, database check and report acceptance all exited 0.

### Materialization results

CP38 consumed only the already CP19-validated nested child references from CP37; it did not repeat a broad FField scan.

- CP37 nested parent/slot relationships: 10,784.
- Unique nested target addresses: 10,784.
- Materialized nested FField identities: 10,784.
- Separate nested parent/slot relation rows: 10,784.
- This run establishes that these 10,784 targets were all unique in this specific input; the unique count was calculated rather than assumed.
- Class/slot populations:
  - ArrayProperty +0x78: 7,033
  - MapProperty +0x70: 1,690
  - MapProperty +0x78: 1,690
  - SetProperty +0x70: 336
  - OptionalProperty +0x70: 35
- Owner tag 0 / exact parent FField: 10,784/10,784.
- CP19 name counters reconciled:
  - ArrayProperty +0x78: 7,033
  - MapProperty +0x70: 1,683
  - MapProperty +0x78: 7
  - SetProperty +0x70: 336
  - OptionalProperty +0x70: 35
- Decoded nested FFieldClass histogram (all 10,784):
  - BoolProperty 96; ByteProperty 139; ClassProperty 89; DelegateProperty 3; DoubleProperty 40; EnumProperty 405; FieldPathProperty 1; FloatProperty 407; Int64Property 107; Int8Property 5; IntProperty 1,494; InterfaceProperty 6; NameProperty 677; ObjectProperty 1,710; SoftClassProperty 7; SoftObjectProperty 92; StrProperty 635; StructProperty 4,667; TextProperty 9; UInt16Property 4; UInt32Property 91; UInt64Property 15; WeakObjectProperty 85.
- Extension reads failed: 0. `EXTENSION_PAYLOAD_STATUS=COMPLETE`.
- Further nested-child pointer candidates discovered inside these 10,784 records: none (`FUTURE_NESTED_CHILD_CANDIDATES={}`). Therefore no recursive nested-FField closure pass is justified by CP38 output.
- Registry-type candidate slots reported as file-backed are preserved in the report; these remain candidate relations, not newly promoted semantic member names.

### Read-only and quality counters

- Core read requests/successes/failures: 117,305 / 117,305 / 0.
- Bytes returned: 5,926,649.
- FName cache entries: 7,214.
- FFieldClass descriptor cache entries: 23.
- Existing core opened via read-only mmap.
- No new core capture, process attach, live-memory read, game memory write, IDA read or IDA mutation.
- CP32 and CP37 inputs unchanged.
- `FPropertyLayoutValidated=NO` remains.

### Output artifacts and verified archive

Nested FField JSONL gzip:
- Local path at run: `/tmp/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.jsonl.gz`.
- 1,425,534 bytes.
- SHA-256 `2bd8829777164b272dd241bd86e82cd04ea93d91ebfde3e6729ba4a6a658625d`.
- Git blob `96f4a8010606e85312789dd0a99f5bdfa325042e`.
- 21,569 JSONL records: 1 manifest + 10,784 unique nested FField objects + 10,784 parent/slot relations.
- Canonical archived path: `archive/data/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.jsonl.gz`.
- Upload commit `156170854077b4cdf0389c7a6f3629534eb2a26f`; wrapper reported `ARCHIVE_READBACK=VERIFIED`.

Report:
- `archive/reports/probes/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.txt`.
- 3,662 bytes; SHA-256 `2b5e0637689a8e37f58ae93825bb3b654fc4a85255ee150bb74d92649ba9582a`.
- Git blob `93ce261a7d40f1ad4b06ae42300c8f590a35e0b1`.
- Upload commit `c44ea42b849511739c4e45c28fc79ef9cad65e38`; wrapper reported `REPORT_READBACK=VERIFIED`.

Sealed terminal log:
- `archive/reports/probes/SilverPalace_SDK_Nested_FFields_CP38_Terminal_20261221_095014.txt`.
- Git blob `6ebcd147ffc25f98baa71b1956c09bfaaa36bd6b`, 12,284 bytes per Git tree.
- Terminal archive commit `3d422fd01ed6bccf73ff5b43c078c446f3cf547b`; wrapper reported `TERMINAL_READBACK=VERIFIED`.

User-pasted output receipt:
- `archive/reports/probes/SilverPalace_SDK_Nested_FFields_CP38_Chat_Receipt_20261221_095014.md`.
- Saved from the uploaded chat receipt as a Chat Receipt (not represented as a separate original terminal log).
- Receipt commit `261b6c3eb24a004bc6ed512c1a1527e6e3b943d2`.

SQLite index (local, not uploaded):
- `/Users/denisrazuvaev/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite`.
- 53,800,960 bytes; SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`.
- `PRAGMA integrity_check=ok`.
- Tables: 10,784 `sdk_nested_ffield`, 10,784 `sdk_nested_ffield_relation`.
- Address lookup uses the table primary key.

The user wrapper reported `PROBE_EXIT_STATUS=0`, `GITHUB_ARCHIVE_STATUS=SUCCESS`, data/report/terminal readbacks VERIFIED, root exactly `archive,j.txt`, unchanged `j.txt` blob `373cef88ca2876c342b2a778cafdeff4b2d68986`, and recursive tree `truncated=false` (387 entries at that run).

### Interpretation and next project step

CP38 fills the missing container-child FField identity layer for all 10,784 CP37 nested relations. The child records include decoded field names/classes, their exact parent Owner relationship, raw FField headers, extension bytes and candidate pointer slots. The histogram shows a large set of StructProperty and ObjectProperty children, making this a real addition to the SDK model rather than merely a reference counter.

No nested-child pointers were found inside the just-materialized fields, so do not spend a cycle on recursive container expansion. The next high-value step returns to the main roadmap: **UFunction parameter model** — parameter FFields/types, CPF/property parameter flags (still unnamed until verified), return/out/parm direction, parameter block size, FunctionFlags and native/exec-thunk/Blueprint VM `Func` classification. The FProperty common layout remains explicitly unvalidated.


## CP39 prepared — targeted UFunction header / parameter candidate survey (2026-12-21)

### Project direction

CP38 completed the nested container-child FField identity layer. Its output contained no further nested-child pointers, so recursive nested-field expansion is not warranted. The next primary SDK gap is now UFunction metadata: parameter FField/type records, return/out/parm direction, parameter block size, FunctionFlags and native `Func` classification.

The evidence already available is strong enough to avoid another general reflection scan:
- CP32 has 23,141 UFUNCTION type records and their canonical ChildProperties chain references.
- CP32 exports 132,274 canonical ChildProperties FFields, including 53,057 whose canonical Owner category is UFUNCTION (CP29 confirmed the owner-category counts).
- CP32 type rows preserve the first 0x60 bytes of every type object as raw hex, a neutral raw qword candidate at +0x28, and the SuperStruct / ChildProperties references.
- CP32's shared Function/LuaFunction alias map has 53 aliases; those LuaFunction rows share the canonical Function's field chain and must not double-count direct parameter fields.
- CP12's prior UFunction +0x28 Next evidence was 20,213 SAME_OUTER links and 11 DIFFERENT_OUTER anomalies. The 11 anomalies are known LuaOverridesClass cases; they are not presumed to be malformed.

### CP39 implementation

Added source:
- `archive/source/tools/core_sdk_explorer/reflection_catalog_ufunction_header_parameter_survey_cp39.py`
- final implementation commit: `56e789e90a58ccc291c4da7f8a4564c756caabb5`
- final Git blob: `78dd0dae7f588d29c440e871f52953e65b3d0d11`
- 54,250 UTF-8 bytes.

Guide:
- `archive/docs/SILVER_PALACE_SDK_UFUNCTION_PARAMETER_SURVEY_CP39.md`
- Git blob: `ef681deeba6cfcfc95630bd1b9b394d2d9262ef6`.

CP39 imports only the previously validated CP15/CP14 read-only core helpers, pinned to immutable dependency revision `042a1095a7868a31bf49ca9e11f3f27646203dfc`:
- `core_address_space_probe.py`: `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`
- `guobjectarray_discovery_probe.py`: `4bb17b8beb7ac35745a1a78aff1e6d4628077838`
- `uobject_reflection_relationship_validation_probe.py`: `8aa08cdcd167ac89b8ffc23cc0d5203cf2a1db9f`
- `ustruct_childproperties_validation_probe.py`: `2baaf1dc62175827f23c89dff91f288f6d42b409`
- `ffield_full_chain_validation_probe.py`: `a7d8212da067a503290b2f38f96cb7b2656da1ae`.

Pinned source datasets:
- CP32: 15,191,073 bytes, SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`.
- UObject registry: 61,276,873 bytes, SHA-256 `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`.
- Existing `~/sp.multikey.core`: expected size 11,733,532,672 bytes.

### Survey design

CP39 reads a bounded 0xE0-byte window at each existing CP32 UFunction address. The 0xE0 length is a raw read window, **not** a claim about the full object allocation size. It rechecks the first 0x60 bytes byte-for-byte against CP32, then cross-checks:
- +0x28 against CP32's neutral raw qword candidate (the prior UField::Next candidate);
- +0x40 against the CP32 SuperStruct reference;
- +0x50 against the validated ChildProperties chain head.

It resolves the 53 Function/LuaFunction aliases through the CP32 alias map and counts only canonical direct FFields as the parameter-child candidate set. It requires the canonical UFunction child-field population to remain 53,057. The earlier CP12 +0x28 relationship counts (20,213 SAME_OUTER / 11 DIFFERENT_OUTER) are now an explicit reconciliation gate.

The final source review also added explicit gates for the 53 CP32 Function/LuaFunction aliases and the allowed UFunction metaclass set. Pointer-slot classification checks known SDK types before the general UObject registry so reflected type targets remain distinguishable in the sidecar. The prior CP12 +0x28 SAME_OUTER / DIFFERENT_OUTER population is required to match exactly.

The survey then reports:
- aligned raw U8/U16/U32/U64 candidate distributions from +0x60 to +0xDF;
- qword slot classifications against the embedded main image's executable and non-executable ranges, UObjects, reflected types, canonical FFields and other core file-backed addresses;
- candidate field flag-bit populations derived from raw FField +0x38 qwords;
- correlations between raw header bytes and candidate field counts / candidate flag-bit counts;
- correlations between raw header U16 words and candidate field-end extents and single-flagged-child offsets.

These are correlation/ranking statistics only. No UFunction member offsets, CPF bit names or FProperty field semantics are promoted. A qword into executable main-image space is not alone proof of a UFunction `Func` member or its dispatch role.

### Expected output

CP39 creates a separate JSONL gzip sidecar:
- 1 `sdk_ufunction_header_survey_manifest`;
- 23,141 `sdk_ufunction_header_candidate` records (canonical Functions and alias rows, with canonical mapping explicit);
- 53,057 `sdk_ufunction_child_field_candidate` records (canonical fields only).

Expected total: 76,199 rows. The sidecar includes raw UFunction windows, raw qword target classifications and canonical parameter-child field candidate values. The gzip is reopened and record counts verified before the report is accepted.

### Acceptance and safety status

**PREPARED_NOT_RUN.** The source and guide were read back from main with the recorded Git blobs. Mac-side download/blob checks, dependency/source `py_compile`, the 17 self-tests, targeted read-only core reads, output JSONL readback and automatic artifact archival are not yet run. No runtime completion is claimed.

Safety policy for the run: use only existing `~/sp.multikey.core` by read-only mmap and the pinned CP32 / registry inputs; do not capture another core, attach to the game, read live memory, write game memory or mutate IDA. CP32 and the prior SDK source datasets remain unchanged.

CP39 intentionally reports:
- `UFunctionMemberNamesPromoted=NO`
- `CPFBitNamesPromoted=NO`
- `FunctionFlagsValidated=NO`
- `ParmsSizeValidated=NO`
- `NumParmsValidated=NO`
- `ReturnValueOffsetValidated=NO`
- `NativeFuncClassificationValidated=NO`
- `FPropertyLayoutValidated=NO`.

### Next step after the user run

Use the actual CP39 correlations to select a small number of UFunction header offsets and property flag bits that have broad independent support. Then validate with representative functions with no params, ordinary params, out params and return fields, and use native-use/registration evidence where needed. Only then create a semantic follow-up that names parameter direction, return offset, parameter size and execution dispatch. IDA naming, if warranted, must be incremental and separately verified.


## CP39 first Mac attempt — self-test blocked before UFunction/core reads (2026-12-21 10:11:29)

### User-supplied result preservation

The complete user-pasted terminal excerpt is preserved as a Chat Receipt, not claimed to be a byte-identical local scrollback file:
- `archive/reports/probes/SilverPalace_SDK_UFunction_Header_Survey_CP39_Chat_Receipt_20261221_101129.txt`
- Git blob `8c1d75f9f67bd22f3003be3851de6a39653600a2`, 6,771 bytes.

The wrapper's sealed local Terminal log was separately uploaded and byte-readback verified:
- `archive/reports/probes/SilverPalace_SDK_UFunction_Header_Survey_CP39_Terminal_20261221_101129.txt`
- Git blob `26ba4c13bb7fd87fe66fd7f31938740199ad3610`, 6,045 bytes.
- Upload commit `9d5f0853c68b241e9ebf08bc0cd893f4542a6306`.
- Local/remote Git blob matched; wrapper printed `ARCHIVE_READBACK=VERIFIED`.

The wrapper's final status was `PROBE_EXIT_STATUS=1`, `PROBE_STATUS=NOT_CREATED`, `GITHUB_ARCHIVE_STATUS=FAILED_OR_PARTIAL`; data and report were not created, so no CP39 survey output exists from this attempt. Root/tree checks were skipped by the wrapper because it only performs them after data and report uploads; their NOT_VERIFIED markers are not evidence of repository corruption.

### What passed before the stop

- All six CP15/CP14/CP39 source files downloaded from immutable revisions and matched expected Git blob IDs.
- All six Python sources passed `py_compile`.
- CP32 canonical SDK input passed: 15,191,073 bytes, SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`.
- UObject registry input passed: 61,276,873 bytes, SHA-256 `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`.
- Existing `~/sp.multikey.core` size check passed at 11,733,532,672 bytes.
- GitHub authentication passed and the pre-run `j.txt` baseline matched `373cef88ca2876c342b2a778cafdeff4b2d68986`.

### Failure and correction

CP39 stopped at its synthetic self-test, before the UFunction survey build was called. The failure was:
`RuntimeError: Qword pointer summary test failed`.

Root cause: `candidate_header_summaries` uses `row["pointer_classes"].get(offset)`. When the synthetic pointer-class map omits the offset, this returns Python `None`, so `collections.Counter` stores a `None` key. The test incorrectly indexed the Counter with string `"None"`.

Corrected the self-test expectation from:
`statuses["None"]`
to:
`statuses[None]`.

This was a test-only fix. The survey algorithm, input handling, header scanning and semantic candidate ranking were not changed by this correction.

Corrected source:
- `archive/source/tools/core_sdk_explorer/reflection_catalog_ufunction_header_parameter_survey_cp39.py`
- commit `ed2461b07306cdefb7b067458ac12e9cd0027b37`
- Git blob `d602f2c9d4dc0067b30ff53117270535b4f7c079`
- 54,511 UTF-8 bytes.

The corrected source has been read back from main. The source change is a syntactically valid one-line Python subscript edit, but the corrected Mac-side `py_compile` and self-test have **not** yet been run. Do not claim CP39 self-test PASS or a survey result until the user reruns the corrected immutable source.

### Current state / next action

- CP39 status remains **PREPARED_NOT_RUN** for the actual UFunction survey.
- No CP39 UFunction header windows were read.
- No CP39 JSONL dataset or report was created.
- No new core capture, process attachment, live-memory read, game memory write, IDA read or IDA mutation occurred.
- CP32 and the existing registry/core remain unchanged.
- `FunctionFlagsValidated=NO`, `ParmsSizeValidated=NO`, `NumParmsValidated=NO`, `ReturnValueOffsetValidated=NO`, `NativeFuncClassificationValidated=NO`, and `FPropertyLayoutValidated=NO` remain.

Next step: provide a corrected Terminal wrapper pinned to immutable source commit `ed2461b07306cdefb7b067458ac12e9cd0027b37` / blob `d602f2c9d4dc0067b30ff53117270535b4f7c079`. It must rerun the six source compile checks and CP39 self-test before calling the survey build. Retain the already archived 10:11 terminal and chat receipt; do not overwrite or duplicate them.


## CP39 actual UFunction header / parameter candidate survey — COMPLETE (2026-12-21 10:33:05)

### Run and input verification

Run tag: `20261221_103305`.

The corrected CP39 source ran successfully:
- Source commit: `ed2461b07306cdefb7b067458ac12e9cd0027b37`; source blob: `d602f2c9d4dc0067b30ff53117270535b4f7c079`.
- All six CP39/dependency sources matched their immutable Git blobs and passed `py_compile`.
- CP39 self-tests: 17/17 PASS; one negative case.
- CP32: 15,191,073 bytes, SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`.
- UObject registry: 61,276,873 bytes, SHA-256 `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`.
- Existing `~/sp.multikey.core`: 11,733,532,672 bytes; read-only mmap.

### Confirmed survey invariants

- 23,141 UFunction rows and 23,088 canonical UFunctions, with 53 Function/LuaFunction aliases kept explicit.
- 53,057 canonical direct UFunction ChildProperties FFields.
- Header window: 0xE0 bytes per row; first 0x60 bytes matched CP32 for 23,141/23,141.
- UFunction SuperStruct at raw candidate +0x40 and ChildProperties at +0x50 matched CP32 for 23,141/23,141 each.
- Raw +0x28 Outer relation: SAME_OUTER=20,213; NULL=2,917; DIFFERENT_OUTER=11. Prior CP12 SAME_OUTER/DIFFERENT_OUTER baseline reconciled exactly (20,213/11).
- No header read failures. Core reads: 104,427 requests / 104,427 successes / 0 failures; 9,411,667 bytes returned.
- Sidecar exactly 76,199 rows: manifest 1, header candidates 23,141, canonical child fields 53,057.

### Highest-value correlations for the next targeted validation

- Header byte +0xB4 exactly matched the number of direct child fields with candidate FField +0x38 bit 7 in all 23,088 canonical UFunctions. This is the strongest candidate for a parameter-count byte, but is not yet named `NumParms` and bit 7 is not yet named `CPF_Parm`.
- Header U16 +0xB6 matched the maximum child-field extent for 19,193 of 19,933 comparable functions. This is a strong parameter-block size candidate, not yet validated as `ParmsSize`.
- Header U16 +0xB8 exactly matched the candidate +0x44 offset of the only direct child field carrying candidate bit 10 for 9,882 of 9,882 functions with exactly one such field. This is a strong return/output offset candidate, not yet validated as `ReturnValueOffset`.
- Header qword +0xD8 pointed into main-image executable `__TEXT` for 23,136/23,141 UFunctions. This is a strong native function-pointer candidate, not yet validated as UFunction `Func` or assigned dispatch semantics.
- Do not interpret the complete 53,057-field population as parameters: samples contain Blueprint-generated temporaries and locals. Keep field bit 7/10 and all header names as neutral candidates until independent confirmation.

### Archived artifacts

- Sidecar: `archive/data/SilverPalace_SDK_UFunction_Header_Survey_CP39_20261221_103305.jsonl.gz`; 3,129,643 bytes; SHA-256 `bb2348f0571d318fcea8a740965bd8e207fe670b4b29a5dae1a9e1deee061987`; Git blob `f0c7e3624f91a6c9765b9d6f9ce0908acbe33ce5`.
- Report: `archive/reports/probes/SilverPalace_SDK_UFunction_Header_Survey_CP39_20261221_103305.txt`; 106,139 bytes; SHA-256 `7ad74cc5f56efe9ab5e7e7c700681b04f615d7d9e7b7f61ae49b68203a47bd9c`; Git blob `c46fa8e25104f5780f54ce8060c1c5adc253a3a5`.
- Sealed terminal: `archive/reports/probes/SilverPalace_SDK_UFunction_Header_Survey_CP39_Terminal_20261221_103305.txt`; 113,260 bytes; SHA-256 `3f9638dfe98e437030155d4f67876d6bc99a421b81587b011d153b2530458000`; Git blob `b0c9d4ea1e69904fc1a4c70f838e05c95894f329`.
- Wrapper reported data/report/terminal readbacks VERIFIED.
- Final archive main commit: `c141113867f0dd86e68043ec19f035d538dd835e`.
- Repository root exactly `archive,j.txt`; unchanged `j.txt` blob `373cef88ca2876c342b2a778cafdeff4b2d68986`; recursive tree 395 entries, `truncated=false`.

### Safety and semantic state

No new core capture, process attachment, live-memory read, game memory write, IDA read or IDA mutation. CP32 and the existing registry/core were not modified.

Remain explicitly unvalidated:
- `UFunctionMemberNamesPromoted=NO`
- `CPFBitNamesPromoted=NO`
- `FunctionFlagsValidated=NO`
- `ParmsSizeValidated=NO`
- `NumParmsValidated=NO`
- `ReturnValueOffsetValidated=NO`
- `NativeFuncClassificationValidated=NO`
- `FPropertyLayoutValidated=NO`

### Next concrete step

A narrow independent validation pass should focus on +0xB4/+0xB6/+0xB8/+0xD8 and candidate FField flag bits 7/10. Select canonical UFunctions representing zero parameters, ordinary inputs, out parameters, a unique return field, multiple parameter flags and Blueprint-generated locals. Reconcile header bytes with field-chain membership/extent, then validate the candidate header fields and +0xD8 through actual code/registration references. Do not repeat broad UFunction/FField scans and do not assign standard Unreal names merely from CP39 correlations.


## CP40 prepared — UFunction header/native-use cross-check in IDA (2026-12-21)

### Objective and reason

CP39 completed its full candidate survey and ranked four header candidates:
- +0xB4 U8 correlates exactly with candidate FField +0x38 bit-7 counts for all 23,088 canonical UFunctions.
- +0xB6 U16 matches maximum child-field extent for 19,193/19,933 comparable functions.
- +0xB8 U16 matches the candidate +0x44 offset of a unique candidate-bit-10 field for 9,882/9,882 functions with exactly one such field.
- +0xD8 qword is classified as main-image executable for 23,136/23,141 UFunction rows.

These remain candidates. CP40 is the next static IDA cross-check. It must not repeat CP23's broad instruction scan, and it must not apply standard Unreal names merely from CP39 correlations.

### Source and guide

Source:
- archive/source/tools/core_sdk_explorer/ufunction_header_native_use_ida_probe_cp40.py
- Initial implementation commit: 315e5d0948e72a9a06887eb0cb0c76cd660bee10.
- Final source commit after bounding per-function disassembly windows: 1e13ef9cc45078d264b2c36c32b07e6f64dbb55f.
- Final source Git blob: 82eeadaa330f50a0f65d2940150dbb84cf52f305.
- Source readback from main matched the committed content exactly (34,353 characters).

Guide:
- archive/docs/SILVER_PALACE_SDK_UFUNCTION_NATIVE_USE_CP40.md
- Git blob: aa6499db1d2d6d3ae1fc619e75f0d78df1ca29c7.
- Guide readback matched the created UTF-8 content exactly (6,380 characters).

### Pinned CP39 sidecar / address domain

CP40 consumes only the already archived CP39 sidecar:
- archive/data/SilverPalace_SDK_UFunction_Header_Survey_CP39_20261221_103305.jsonl.gz
- 3,129,643 bytes.
- SHA-256 bb2348f0571d318fcea8a740965bd8e207fe670b4b29a5dae1a9e1deee061987.
- Git blob f0c7e3624f91a6c9765b9d6f9ce0908acbe33ce5.
- Immutable data revision for download: c141113867f0dd86e68043ec19f035d538dd835e.

Expected JSONL record counts: 1 manifest, 23,141 UFunction header candidates, 53,057 canonical child-field candidates; total 76,199. CP40 rejects incorrect byte size, SHA-256 or record counts.

Address conversion is explicit. CP35 confirmed the core executable's runtime slide is 0x4D0000, and the active IDA image base is 0x100000000. Therefore every CP39 embedded-main-image runtime function pointer is converted into the IDA preferred-VA domain by subtracting exactly 0x4D0000. The IDA input is gated by:
- 223,521,760 bytes.
- SHA-256 978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b.
- LC_UUID 149022EB5FDB350F8818F8AB7AE9DAA0.
- image base 0x100000000.

This prevents direct comparison of runtime VAs with preferred IDA EAs and refuses the probe if the active input is different.

### Probe behavior

1. **+0xD8 target map:** inspect all 23,141 UFunction rows whose CP39 +0xD8 candidate is classified as MAIN_IMAGE_EXEC; convert the target using the CP35 slide; classify as exact IDA function entry, function interior, no function, no segment, or unloaded/non-code. Report unique targets and shared target frequencies, with bounded instruction samples for exact entries.
2. **Targeted UE/UFunction code-use scan:** collect only IDA functions reached by strings or existing names containing UFunction, ProcessEvent, ProcessInternal, ParmsSize, NumParms, ReturnValueOffset, FunctionFlags, ExecFunction or CallFunction. Within those functions only, inspect exact ARM64 displacement operands +0xB4/+0xB6/+0xB8/+0xD8, then emit bounded local disassembly, callers/callees and selected Hex-Rays pseudocode.
3. **Representative sidecar cases:** select canonical UFunctions with zero candidate-bit-7 child fields, exact +0xB4/bit-7 and +0xB6/extent matches, and unique candidate-bit-10 fields whose offset matches +0xB8. Also include CP39-reported function examples where present. Print the corresponding child field identities/classes and candidate values without assigning names.

Per-function disassembly windows are capped at 12 contexts and the report decompiles only a small bounded set. No global instruction-displacement census is run.

### Safety and interpretation limits

- Existing IDA database only; static inspection.
- No process attachment, live-memory read, game write, core capture, IDB rename, comments, byte patches, type changes or structure mutation.
- No broad scan.
- +0xD8 mapping to an IDA function entry supports an executable function-pointer interpretation, but is not alone proof of UFunction::Func or native/exec-thunk/Blueprint VM dispatch semantics.
- Exact offset loads in UE/UFunction-anchored code need caller/callee and same-object-base context; a bare ARM64 displacement hit is not semantic proof.
- ChildProperties includes Blueprint-generated locals/temporaries. Candidate bits 7/10 remain unnamed.
- UFunctionMemberNamesPromoted=NO, CPFBitNamesPromoted=NO, NumParmsValidated=NO, ParmsSizeValidated=NO, ReturnValueOffsetValidated=NO, NativeFuncClassificationValidated=NO, FPropertyLayoutValidated=NO.

### Execution status / next action

**PREPARED_NOT_RUN.** The assistant has not executed this source in IDA and does not claim py_compile or IDA runtime success. The user must download the exact immutable source, verify Git blob 82eeadaa330f50a0f65d2940150dbb84cf52f305, download and verify the CP39 sidecar, run python3 -m py_compile, then execute exactly /tmp/ufunction_header_native_use_ida_probe_cp40.py in the existing IDA database through **File → Script file…**.

The script writes /tmp/SilverPalace_UFunction_Header_Native_Use_IDA_CP40_<timestamp>.txt and copies the full report to the macOS clipboard. Review the report before any semantic naming. No rename/comment/type delta is part of CP40.


## CP40 actual IDA result — all non-null +0xD8 targets are exact function entries (2026-12-21)

### User report preservation and execution identity

The user pasted the CP40 IDA output in chat. It is archived as a normalized Chat Receipt, not a byte-identical local report/Terminal file:
- `archive/reports/ida/SilverPalace_UFunction_Header_Native_Use_IDA_CP40_Chat_Receipt_20261221.txt`
- Git blob: `dcb6b8eabfcd27d75f803f03eb73a4c9a13edb50`
- 32,468 UTF-8 characters; exact GitHub content readback verified.
- Line endings/chat-rendered spacing were normalized; no byte identity with the original IDA local report is claimed.

IDA input identity passed:
- Image base `0x100000000`.
- Executable 223,521,760 bytes.
- SHA-256 `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`.
- UUID `149022EB5FDB350F8818F8AB7AE9DAA0`, equal to the CP35 embedded core UUID.
- Runtime slide `0x4D0000`; explicit runtime-to-IDA address conversion passed.
- CP39 sidecar 3,129,643 bytes, SHA-256 `bb2348f0571d318fcea8a740965bd8e207fe670b4b29a5dae1a9e1deee061987`, expected Git blob `f0c7e3624f91a6c9765b9d6f9ce0908acbe33ce5`; record counts passed (1 manifest, 23,141 UFunction headers, 53,057 child fields).

### +0xD8 pointer boundary result

- UFunction header records: 23,141.
- +0xD8 targets classified by CP39 as main-image executable: 23,136; null/missing: 5.
- All 23,136 non-null targets mapped to loaded code and are exact IDA function starts. No function-interior or unresolved targets were reported.
- Unique target/function-entry addresses: 19,257.
- Most common target: `0x1013EFAE8` / `sub_1013EFAE8`, referenced by 3,784 UFunction rows.
- Next: `0x104D046BC` by 61 rows; `0x104D04168` by 7 rows; the next displayed targets by two rows each.

Interpretation: this strongly supports the raw +0xD8 UFunction header qword as an executable function pointer for this matched core/IDA executable. It does **not** by itself prove the C++ field name `UFunction::Func`, nor classify each pointer as native thunk, exec thunk, Blueprint VM/shared dispatcher or another execution helper.

The sampled `sub_1013EFAE8` uses virtual calls through the receiver vtable at byte offsets +632 and +640, calls `sub_10129CFCC`, iterates a returned property-like structure using values at +44/+48/+56 and either zeroes output bytes or calls a virtual at +312. This looks compatible with a generic function/property/parameter execution helper but remains a hypothesis until receiver and call contract are resolved. No rename is justified.

### Anchored code-use result and false positives

- CP40 enumerated 14 UFunction/ProcessEvent-like string anchors, 16 named-function candidates and 17 anchored functions.
- The only exact candidate displacement hits were four +0xB8 sites in `sub_104CFABF4`; their actual base is SP and their target is stack local `var_78`. They are not UFunction header accesses.
- The string `attempt to call UFunction` anchors a Lua/UFunction call-guard/error path at `sub_104CFABF4`. Its body checks object/function validity and emits errors for released objects and Lua Initialize calls. This provides a useful call-path lead but does not yet prove direct reads from the UFunction +0xB4/+0xB6/+0xB8/+0xD8 header.
- Lexical ProcessEvent/ProcessInternal matches include Objective-C, Swift, FBSDK and CRI audio routines; they are false-positive name/string matches, not Unreal ProcessEvent evidence.
- Therefore CP40 did not locate genuine UE-rooted direct native-code uses of +0xB4/+0xB6/+0xB8. This is a coverage limitation of the selected anchors, not a refutation of CP39's broad metadata correlations.

### Representative data cases

- `SetWidgetAlignment`: +0xB4=6 and six candidate-bit-7 child fields; common +0xD8 target `sub_1013EFAE8`.
- `SetWidgetPadding`: +0xB4=4 and four candidate-bit-7 child fields; same common target.
- `QuickSortString`: +0xB4=4 and four candidate-bit-7 child fields; same common target.
- `OnHitPerformance`: +0xB4=5 and five candidate-bit-7 child fields; same common target.
- `Test Point for Occlusion`: +0xB4=4 and four candidate-bit-7 child fields; same common target.
- `ExecuteUbergraph_BP_Weather`: +0xB4=1 and one candidate-bit-7 field; same common target.
- Empty examples `AbilityConfirmOrCancel__DelegateSignature` and `AbilityListGranted` have +0xB4=0, +0xB6=0 and no direct child fields, with executable +0xD8 targets.
- `_GetConvertedTextFromLocalizationIdsAndTryRemember` and its `__Overridden` variant each have +0xB4=4, four candidate-bit-7 fields, +0xB6=56 exactly equal to candidate maximum field extent, and +0xB8=40 equal to the unique candidate-bit-10 `ReturnValue` offset.
- `AbandonPlotItem`: +0xB4=3, +0xB6=6, +0xB8=5; unique candidate-bit-10 `ReturnValue` at offset 5.
- `AbilityTargetDataFromActor`: +0xB4=2, +0xB6=48, +0xB8=8; unique candidate-bit-10 `ReturnValue` at offset 8.

These strongly reinforce parameter-count, parameter-size/extent, return-offset and parameter/return-field-bit candidates. However, the candidate names and CPF bit names remain unpromoted because CP40 did not find a genuine UFunction-header code-use site that independently decodes those fields.

### Status and safety

CP40 is COMPLETE as a bounded static IDA cross-check:
- `D8ExecutablePointerCandidate=STRONGLY_SUPPORTED`
- `UFunctionFuncMemberNamePromoted=NO`
- `NativeFuncClassificationValidated=NO`
- `NumParmsValidated=NO`
- `ParmsSizeValidated=NO`
- `ReturnValueOffsetValidated=NO`
- `CPFBitNamesPromoted=NO`
- `FPropertyLayoutValidated=NO`

The user report states: no IDB changes, renames, comments, byte patches, type/structure modifications, process attachment, live-memory read, game write or new core capture.

### Next concrete action

Do not repeat CP23's broad scan and do not widen generic substring searches for ProcessEvent. Use a tightly scoped static IDA trace:
1. `sub_1013EFAE8`, adjacent `sub_1013EFC04`, and `sub_10129CFCC`: establish the common +0xD8 target receiver/call contract and whether this is a shared script/parameter dispatcher.
2. `sub_104D046BC` and `sub_104D04168`: inspect the second/third most common executable targets.
3. `sub_104CFABF4`: inspect selected direct callers/callees to connect the Lua UFunction guard to actual invocation.
Collect exact function bodies, incoming code/data xrefs, direct callers/callees and vtable-call argument setup. Do not infer the meaning of +0xD8 from function-pointer shape alone. No IDA rename is part of this next trace.


## CP40 strategy decision — population-wide UFunction metadata next (2026-12-21)

The user asked whether individually dissecting selected functions contributes to the Core SDK Explorer goal. Decision: **do not turn this into one-function-at-a-time reverse engineering.** CP40's value was a bounded address-domain and function-boundary cross-check; the next primary step should be a population-wide, offline reconciliation of the CP39 metadata candidates.

### What CP40 established

- All 23,136 non-null CP39 +0xD8 executable pointers map to exact starts of loaded IDA functions; there are 19,257 unique targets. This strongly supports an executable function-pointer interpretation, but not the exact C++ member name or the per-target dispatch category.
- The most common target is 0x1013EFAE8 (3,784 UFunction rows), which is a good single representative if later classification of shared dispatch is needed.
- The only +0xB8 displacement hits in the bounded anchor scan were stack-relative accesses in sub_104CFABF4, not UFunction header accesses. Do not treat raw numeric-displacement matches as member use.
- Representative CP39 cases strengthen the candidates: +0xB4 matches the count of candidate-bit-7 child fields; +0xB6 can match the extent of those fields; +0xB8 can match the offset of a unique candidate-bit-10 ReturnValue. These remain unpromoted.

### Next primary step: CP41 population-wide UFunction metadata reconciliation

Use the existing CP39 sidecar and canonical CP32 / CP37 / CP38 data; do not rescan the core or rerun broad IDA scans. For all canonical UFunctions (separately accounting for aliases and non-Function UFunction subclasses):

1. Reconcile +0xB4 with the count of direct child fields carrying raw FProperty +0x38 candidate bit 7. Report exact denominators, mismatches and zero-field cases.
2. Reconcile +0xB6 against the maximum end of only candidate parameter fields (candidate Offset_Internal + candidate ElementSize), and compare separately with the extent of all ChildProperties. Report missing/duplicate/overlap/overflow cases; do not silently treat locals/Blueprint temporaries as parameters.
3. Reconcile +0xB8 with the unique direct child field carrying candidate bit 10. Explicitly classify no-return sentinel cases (including 0xFFFF), multiple candidate returns and mismatches.
4. Keep raw header +0xB0 and +0xD8 values and their distributions. Group +0xD8 targets by exact IDA EA and frequency; keep shared targets separate from unique targets. Do not infer native/exec-thunk/Blueprint VM semantics solely from target shape.
5. Produce a new derived CP41 sidecar/report with provenance to the exact CP39/CP32 inputs and per-function validation statuses. Do not rewrite CP32 or rename CPF bits/member fields until population-wide gates and independent evidence support promotion.

The current candidate evidence is already high-value: +0xB4 matched candidate-bit-7 counts for all 23,088 canonical functions in CP39's correlation, +0xB6 equalled the candidate parameter-field extent in 19,193 of 19,933 comparable functions, and the unique candidate-bit-10 offset matched +0xB8 in 9,882 of 9,882 one-return-field functions. CP41 must independently recompute and expose all exception classes rather than merely restating these totals.

### When pointwise IDA work is justified

After CP41, perform only a small, evidence-driven trace if it answers a specific unresolved classification question: first the shared target 0x1013EFAE8, and at most one or two distinct target groups selected from CP41's population statistics. This is for classifying the +0xD8 execution path, not for manually reconstructing every function. Skip the Lua guard call-chain trace unless CP41 or a concrete data-flow gap makes it necessary.

CP40 remains complete and read-only. No CP40 IDB mutation or semantic field promotion occurred.


## CP41 prepared — UFunction population reconciliation (2026-12-21)

The user approved proceeding with the agreed population-wide CP41 stage. The CP40 strategy is unchanged: do not manually dissect the five selected IDA functions as a prerequisite; use CP32/CP39 population data first.

### Implementation published (prepared, not yet run on the Mac datasets)

- Source: `archive/source/tools/core_sdk_explorer/reflection_catalog_ufunction_population_reconciliation_cp41.py.gz`
- Immutable source commit: `0bc9c5d9a33ef7a072edb98b1bd2b6fac0b55890`
- Compressed source blob: `eb27e009fc0ab6867efde2a20f0eda9238ee1158`
- Compressed size/SHA-256: 6,352 bytes / `70f4a41889c62ff140b4497a68bef348022e258ce3c246c870bb105e0035f306`
- Expanded source size/SHA-256: 17,790 bytes / `03cc1217bafcc24e75a24dac6512a37fa4b18617316f37d24f70f052387f551a`
- Python syntax compilation passed and the synthetic self-test passed 5/5 in the development container. This is not the actual CP41 population result.
- Detailed scope, provenance, fields and semantic limits: [CP41 guide](SILVER_PALACE_SDK_UFUNCTION_POPULATION_RECONCILIATION_CP41.md).

### Inputs and scope

- CP32 canonical SDK blob `8d90ba2217e911cb7416ca0c815a93bc12446e81`, 15,191,073 bytes, SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`.
- CP39 UFunction survey blob `f0c7e3624f91a6c9765b9d6f9ce0908acbe33ce5`, 3,129,643 bytes, SHA-256 `bb2348f0571d318fcea8a740965bd8e207fe670b4b29a5dae1a9e1deee061987`.
- CP41 checks all 23,141 UFunction rows, 23,088 canonical functions, 53 aliases, and 53,057 canonical direct child fields.
- +0xB4 is reconciled with direct-child candidate bit 7; +0xB6 is compared against all-field partial extent, strict all-field extent, and bit-7-only extent; +0xB8 is reconciled with candidate bit 10 and no-field 0xFFFF cases; +0xB0 raw views/distributions and exact +0xD8 target groups are retained.
- CP37/CP38 nested-child sidecars are referenced as context but not merged into direct ChildProperties counts.
- Per-function diagnostics retain missing/invalid extents, duplicate starts/ranges, overlaps and ends above 0xFFFF. Output has per-function, per-field and D8-group rows.

No CP41 actual dataset run, semantic promotion, IDA operation, core read, process attach, live-memory read or game write has occurred. The user must run the pinned terminal block; its wrapper auto-archives the data/report/terminal log and performs GitHub readback plus repository invariant checks. Next after receipt: analyze actual exception counts, reconcile B6 denominators and D8 groups, update this worklog and Issue #1. All UFunction/CPF semantic validation flags remain NO.


## CP41 first Mac preflight stopped — checksum-pin typo corrected (2026-12-21)

The user's Terminal run `20261221_120103` reached the input fingerprint gate. The CP41 script gzip downloaded and verified; CP32 and CP39 downloads completed. CP32 was correctly 15,191,073 bytes, but the launcher's expected CP32 SHA-256 omitted one `8` before `e65`. The actual downloaded digest shown in the user's output is `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`, which matches the CP32 object in GitHub and the CP39 actual-run report. This was an assistant-authored pin typo, not a corrupted dataset or a GitHub upload problem.

The run stopped before `py_compile`, CP41 self-test, or population analysis because the preflight shell exited nonzero. No CP41 sidecar or report was created. Its sealed Terminal log was successfully uploaded and read back:
- `archive/reports/probes/SilverPalace_SDK_UFunction_Population_Reconciliation_CP41_Terminal_20261221_120103.txt`
- Git blob `c47ed76aa09c036c56e96e9bc241158ba9dc764c`
- GitHub readback VERIFIED.
The user's pasted excerpt is separately archived as normalized Chat Receipt `archive/reports/probes/SilverPalace_SDK_UFunction_Population_Reconciliation_CP41_Chat_Receipt_20261221_120103.txt`.

Corrected dataset fingerprint:
- CP32 bytes: 15,191,073.
- CP32 SHA-256: `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`.
- CP32 Git blob: `8d90ba2217e911cb7416ca0c815a93bc12446e81`.
- The CP39 run report at `archive/reports/probes/SilverPalace_SDK_UFunction_Header_Survey_CP39_20261221_103305.txt` records the same CP32 input SHA.

Correction utility:
- `archive/source/tools/core_sdk_explorer/cp41_input_checksum_pin_fix.py`
- Commit `9ad30cb425194dd3a8e90c20353975403b92ef79`
- Blob `c68166ac414288de7359335f12617fd550d01fe1`
- Patches exactly one occurrence in expanded CP41 source, compiles it, and requires effective source SHA-256 `d81d8be3757cb04ca1171d8e04e2666eca5541d52698e5489090db8bc3afb2c8` (17,791 bytes).

Local CP41 self-test passes 5/5. A full synthetic end-to-end pass also succeeds with 2 UFunction rows, one Function/LuaFunction alias, three direct fields and one D8 target group; synthetic B4/B6/B8 cases and output record counts all pass. This does not substitute for the actual 23,141-row CP41 Mac run.

Next: reuse `/tmp/SilverPalace_CP41_20261221_120103/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz` and the downloaded CP39 archive; fetch the correction utility at the pinned commit, patch/compile/self-test CP41, then execute the full population analysis. Keep the existing CP32/CP39 datasets unchanged. No core or IDA access is required.


## CP41 actual macOS population reconciliation COMPLETE — 2026-12-21

Run tag: `20261221_121733`. The user reran CP41 with the checksum-pin patch. Input fingerprints, corrected effective source SHA, syntax compilation, self-test (5/5), full analysis, archival and readbacks all passed. `CP41_STATUS=COMPLETE`; `PROBE_EXIT_STATUS=0`; `GITHUB_ARCHIVE_STATUS=VERIFIED`.

### Exact outputs and provenance

- CP32 input: 15,191,073 bytes; SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`; Git blob `8d90ba2217e911cb7416ca0c815a93bc12446e81`.
- CP39 input: 3,129,643 bytes; SHA-256 `bb2348f0571d318fcea8a740965bd8e207fe670b4b29a5dae1a9e1deee061987`; Git blob `f0c7e3624f91a6c9765b9d6f9ce0908acbe33ce5`.
- Effective patched CP41 source: 17,791 bytes; SHA-256 `d81d8be3757cb04ca1171d8e04e2666eca5541d52698e5489090db8bc3afb2c8`. Patch utility and self-test passed.
- Sidecar: `archive/data/SilverPalace_SDK_UFunction_Population_Reconciliation_CP41_20261221_121733.jsonl.gz`; 2,488,111 bytes; SHA-256 `a2c8767c262e06d3dc77a81fe21ac66bcb4d2358037726312617bdcc2d17fcb1`; Git blob `56727eb2a42da8ea2f4eb83c94648271251286d3`; byte-readback VERIFIED.
- Report: `archive/reports/probes/SilverPalace_SDK_UFunction_Population_Reconciliation_CP41_20261221_121733.txt`; 31,604 bytes; SHA-256 `eb0ad80804944c2b93fb21031382538d8c77d5ca8f658c1807b87e2bc51dc35e`; Git blob `acea566b2118a562230d3fdc02be55b07daf7a5a`; byte-readback VERIFIED.
- Terminal log: `archive/reports/probes/SilverPalace_SDK_UFunction_Population_Reconciliation_CP41_Terminal_20261221_121733.txt`; Git blob `07e52b9407c9867f305d88aa7b0d83955dbf621a`; byte-readback VERIFIED.
- Records: 1 manifest, 23,141 UFunction reconciliation rows (23,088 canonical + 53 aliases), 53,057 direct-child field rows, and 19,258 exact +0xD8 target groups (including the NULL group).

### Population results

**Header +0xB4 vs direct ChildProperties candidate bit 7**
- `MATCH`: 19,675.
- `MATCH_ZERO_FIELDS`: 3,208.
- `MATCH_ZERO_BIT7`: 205.
- These sum to all 23,088 canonical functions. The raw +0xB4 byte equals the number of direct child fields with the raw +0x38 candidate bit 7 in every canonical case.

**Header +0xB6 vs property extent**
- All-direct-field partial extent: 19,140 MATCH, 740 MISMATCH, 3,208 NO_VALID_EXTENT.
- Strict all-direct-field extent: 19,140 MATCH, 740 MISMATCH, 3,208 EMPTY.
- Candidate-bit-7-only extent: 19,675 MATCH, 3,413 NO_BIT7_FIELDS.
- Thus +0xB6 equals the maximum end of candidate-bit-7 direct child fields in every case where such fields are present and their extent is comparable. The 740 all-field mismatches show that including every ChildProperties field is not equivalent to the candidate parameter-field extent. Do not assume that all direct child fields are function parameters.

**Header +0xB8 vs candidate bit 10**
- `MATCH_UNIQUE`: 9,882.
- `NO_BIT10_FIELD_FFFF`: 13,201.
- `NO_BIT10_FIELD_NON_SENTINEL`: 5.
- `0xFFFF` is an unconfirmed no-return sentinel candidate, not a promoted semantic value. A unique candidate-bit-10 field's offset matches +0xB8 in all 9,882 such cases.

**Header +0xD8 target population**
- 23,136 non-null executable targets; 5 NULL rows.
- 19,257 unique non-null target addresses / 19,258 groups including NULL.
- Largest group: core VA `0x1018BFAE8`, IDA EA candidate `0x1013EFAE8`, 3,784 rows (3,756 canonical + 28 aliases): 3,044 Function, 32 LuaFunction, 666 DelegateFunction, 42 SparseDelegateFunction.
- Next: core VA `0x1051D46BC` / IDA EA candidate `0x104D046BC`, 61 Function rows; then `0x1051D4168` / `0x104D04168`, 7 LuaFunction rows.
- The five NULLs are the default objects of LuaFunction, Function, DelegateFunction, SparseDelegateFunction and LinkerPlaceholderFunction.
- All target groups retain `dispatch_semantics=UNCLASSIFIED`. CP40 independently mapped all 23,136 non-null targets to exact loaded IDA function starts; the group distribution does not promote `UFunction::Func` or distinguish native thunk / exec thunk / Blueprint VM / shared dispatcher.

Raw +0xB0 byte and little-endian U8/U16/U32/U64 distributions are preserved in the report and sidecar; no enum/flag meaning is assigned here.

### Interpretation and limits

CP41 materially strengthens three structural candidates: +0xB4 is a direct count of candidate-bit-7 child fields; +0xB6 is the extent of those fields; +0xB8 is the offset of the unique candidate-bit-10 return-like field, with 0xFFFF as a possible absent-return sentinel. These remain *candidate* semantics pending an independent code-use / layout proof. The 740 all-child extent mismatches must remain visible; do not coerce them into matches by dropping fields silently.

No core read, IDA read or modification, process attachment, live-memory read, game write, CP32 rewrite or CP39 rewrite occurred during CP41. All promotion flags remain NO: UFunction member names, CPF bit names, NumParms, ParmsSize, ReturnValueOffset, UFunction::Func member name, native dispatch classification, and FProperty layout.

### Next bounded step

Do not return to one-function-at-a-time reconstruction. The population data now justifies one narrowly scoped static IDA trace of the dominant target `sub_1013EFAE8` at IDA EA `0x1013EFAE8`, with the goal of establishing receiver/call contract and whether it is a shared parameter/script dispatcher. Use only its exact function body, incoming code xrefs/callers, immediate callees and required type/field accesses. Do not repeat CP23's broad displacement scan, do not rename the candidate target or header fields, and do not classify the remaining 19,256 target groups based on address shape alone. Return to the structural FProperty/UFunction SDK model once the dispatch question is bounded.

The CP41 guide is `archive/docs/SILVER_PALACE_SDK_UFUNCTION_POPULATION_RECONCILIATION_CP41.md`; Issue #1 has the matching run result and next step.


## CP42 prepared — dominant UFunction +0xD8 target IDA trace (2026-12-21)

CP41's actual population run selected one bounded IDA follow-up: the dominant +0xD8 target at IDA EA `0x1013EFAE8`, used by 3,784 rows (3,756 canonical + 28 aliases). CP42 is prepared but **PREPARED_NOT_RUN** until the user runs it in the existing IDA database.

### Immutable source and guide

- Source: `archive/source/tools/core_sdk_explorer/ufunction_d8_dispatch_target_trace_ida_cp42.py`
- Final immutable source commit: `f800dd3dd57698b24c708d060d250f57699fddf4`
- Final source Git blob: `ec74783ef22d0259bd5e3eb015256cc1df5c3150`
- Source readback from `main`: exact.
- Guide: `archive/docs/SILVER_PALACE_SDK_UFUNCTION_D8_DISPATCH_TRACE_CP42.md`
- Guide blob: `4ecc0a432a6414aae2a1fd7ed2550afb2884f296`; exact readback.

### Scope

- Validate active IDA image base, input executable size/SHA-256 and LC_UUID against CP26/CP35.
- Require exact function start `0x1013EFAE8`; emit bounded body and optional Hex-Rays pseudocode.
- Inspect incoming code refs (sample cap 160), up to 32 caller functions with local callsite context, data refs to the exact target start, direct callees from `BL`, and indirect `BLR` sites with nearby register/stack context.
- Inspect only the two already identified support addresses `0x1013EFC04` and `0x10129CFCC`, when exact function starts.
- No sidecar download, no core read, no broad scan, no IDB rename/comment/type/structure change, no process/live-memory/game access.

The script writes `/tmp/SilverPalace_UFunction_D8_Dispatch_Trace_IDA_CP42_<timestamp>.txt` and copies its report to the macOS clipboard. User must run the downloaded script through IDA **File → Script file…**, not system Python. The Terminal launcher only downloads the immutable file, checks its Git blob and runs syntax compilation.

### Expected interpretation limits

The target's shared +0xD8 usage does not alone identify `UFunction::Func`, or distinguish native thunk, exec thunk, Blueprint VM, Lua adapter or generic parameter dispatcher. Indirect branch instructions must be interpreted from exact pseudocode and register/stack setup. No function or field rename is part of CP42. All semantic status flags remain NO: UFunction member names, CPF bits, NumParms, ParmsSize, ReturnValueOffset, UFunction::Func member name, native dispatch classification and FProperty layout.

Next after user result: archive the pasted IDA report as a normalized Chat Receipt under `archive/reports/ida/`, analyze whether receiver and call contract are actually established, update the worklog and Issue #1, then return to the core structural SDK model. CP42 must not expand into a function-by-function survey.


## CP42 actual IDA trace reviewed — direct FProperty/parameter semantics evidence (2026-12-21)

### User report preservation and binary identity

The full CP42 report pasted by the user is preserved as a normalized Chat Receipt (not a byte-identical local IDA file):
- `archive/reports/ida/SilverPalace_UFunction_D8_Dispatch_Trace_IDA_CP42_Chat_Receipt_20261221.txt`
- Git blob: `e8022ea1e13974cfd215880a9fc7123d457c8076`
- Exact GitHub readback of the normalized receipt: VERIFIED.
- Report length: 20,347 characters.

The active IDA database passed the exact identity gate: image base `0x100000000`; executable 223,521,760 bytes; SHA-256 `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`; LC_UUID `149022EB5FDB350F8818F8AB7AE9DAA0`.

### Dominant +0xD8 target

- Exact function start: `sub_1013EFAE8` at IDA EA `0x1013EFAE8`; end `0x1013EFC04`; size `0x11C`; 70 decoded instructions.
- CP41 population: 3,784 UFunction rows (3,756 canonical + 28 aliases).
- Incoming code refs to the exact start: 0. Incoming data refs: 2, at `0x10129D108` and `0x1013EF350`, both in `__text`. Those source cells/instructions were not resolved to containing functions in CP42; this remains a concrete next xref task.
- Direct callees: `sub_10129CFCC` and `j__bzero`; three indirect `BLR` sites. The function's three-register argument shape is consistent with a native function callback receiving an object/context, an FFrame-like stack/context and a result buffer, but exact C++ prototype/member name is not proven.
- The second argument contains a function/struct-like pointer at `+0x10`; the target passes it to the return-property helper. The support parser `sub_1013EFC04` reads a code pointer at context `+0x20`, advances it by opcode byte lengths, and dispatches through `qword_10D535260[opcode]`. It is therefore a table-driven bytecode/opcode path. The exact meanings of the vtable slots `+0x278` and `+0x280` and the target's complete dispatch category remain unclassified.
- On the non-bytecode branch, the target obtains a return property and iterates `ArrayDim` elements. It reads `+0x2C` as the element count, `+0x30` as the per-element stride/size, and `+0x38` as the 64-bit property flags. When mask `0x1000000200` is fully present, it calls `bzero`; otherwise it invokes the property's virtual at vtable byte offset `+0x138` on each destination element.
- The mask decomposes as `0x200 | 0x1000000000`, matching standard `CPF_ZeroConstructor` and `CPF_NoDestructor` values. The code only demonstrates that both bits are required for its memset fast path; it does not establish additional flag semantics.

### Direct flag semantics from sub_10129CFCC

CP42's strongest result is the decompilation and disassembly of `sub_10129CFCC`:
- It starts from the owner/UStruct ChildProperties head at `+0x50`.
- It traverses FField::Next at `+0x18` and uses FFieldClass descriptor metadata through the field's `+0x08` pointer (descriptor flag test at descriptor `+0x10`, mask `0x8001`).
- It reads the qword at FField/FProperty `+0x38`. Bit `0x80` (bit 7) is required for a parameter field; bit `0x400` (bit 10) identifies the return parameter, and the function returns that field.
- When the current ChildProperties chain ends, it moves to the parent struct via an indirect owner-vtable call at byte offset `+0x2D0`, so the search is not limited to the direct field chain.
- The parent traversal plus exact tests makes the helper's role a strong hypothesis: find a return-parameter property across a UStruct/SuperStruct chain. Suggested incremental IDA name: `HYP_FindReturnParmPropertyInSuperStructChain`. Do not rename `sub_1013EFAE8` or `sub_1013EFC04` based on CP42 alone.

The numeric meanings are independently consistent with Unreal's EPropertyFlags definitions: `CPF_Parm=0x80`, `CPF_OutParm=0x100`, `CPF_ZeroConstructor=0x200`, `CPF_ReturnParm=0x400`, and `CPF_NoDestructor=0x1000000000`. References consulted: `https://docs.rs/unreal_asset/latest/src/unreal_asset/flags.rs.html` and `https://github.com/jmgomez/NimForUE/blob/devel/src/nimforue/unreal/coreuobject/uobjectflags.nim`. The IDA evidence itself confirms the two parameter bits' operational roles in this binary.

### Consequences for CP39/CP41 candidates

With CP41's full-population correlations and CP42's native use of the flag bits:
- FProperty flags bit 7 is now strongly identified as `CPF_Parm`.
- FProperty flags bit 10 is now strongly identified as `CPF_ReturnParm`.
- UFunction `+0xB4` is strongly supported as `NumParms`: CP41 matched its U8 value to direct `CPF_Parm` field count for all 23,088 canonical UFunctions.
- UFunction `+0xB6` is strongly supported as `ParmsSize`: CP41's bit-7-only extent matches in all 19,675 functions with candidate parameter fields; the 740 mismatches occur only when comparing against *all* child fields, which includes non-parameter fields.
- UFunction `+0xB8` is strongly supported as `ReturnValueOffset`: 9,882/9,882 unique direct `CPF_ReturnParm` fields have the matching offset. The 13,201 no-return cases use `0xFFFF`. Five cases have no direct bit-10 field but a non-sentinel +0xB8. Since CP42 shows the helper walks SuperStruct ancestors, these five are not yet proven anomalies: the missing direct field may be inherited. Inspect these five before marking `ReturnValueOffsetValidated=YES`.
- FProperty `+0x2C` (`ArrayDim`), `+0x30` (`ElementSize`) and `+0x38` (`PropertyFlags`) now have direct consumer evidence. This validates these specific member candidates, not the entire FProperty layout.

Do not rewrite the canonical CP32 dataset. Add confirmed semantics as a versioned semantic overlay / next SDK export stage, preserving CP32's raw candidate fields. Until the five +0xB8 cases and field-chain completeness are checked, keep `ReturnValueOffsetValidated=NO`. Likewise the overall `FPropertyLayoutValidated=NO` flag remains because many other members and subclass layouts are still open.

### Safety and IDB status

The user's CP42 report confirms no rename, comment, patch, type or structure change; no process attachment, live-memory read or game write. No IDB mutation was made by CP42.

### Next bounded step (CP43)

1. Resolve the two data-reference sites to the target, `0x10129D108` and `0x1013EF350`, including containing function names and short disassembly windows, to understand how the dominant callback address is referenced/materialized.
2. Apply one incremental `HYP_` rename/comment delta to `sub_10129CFCC` only if the active IDB still has the generic name and no name collision exists. Verify the changed EA and comment; then update the cumulative rename registry. Do not rename `sub_1013EFAE8` or `sub_1013EFC04`.
3. Separately enumerate the five CP41 `NO_BIT10_FIELD_NON_SENTINEL` functions against their SuperStruct ancestry, because CP42 helper semantics show why direct-only counts may miss an inherited return property.

Do not widen to a global scan or one-function-at-a-time function reconstruction. After this bounded step return to the offline SDK semantic overlay/export.


## CP43 prepared — roadmap item 1 population-wide relationship closure (2026-12-21)

**Current roadmap position: item 1 — Reflection relationships. Item 1 is NOT closed. Do not start item 2 yet.**

### Reused completed evidence

- `SuperStruct`: CP14/CP30/CP32 establish the population graph (12,557 edges, 28,082 NULL roots, no dangling references or cycles).
- `ChildProperties` / `FField::Next +0x18`: CP15/CP16/CP30/CP31/CP32 establish 132,274 distinct FFields, 32,726 canonical chains, 99,548 Next edges, no graph cycles/missing targets; 53 Function/LuaFunction shared-chain aliases and all 139 duplicate memberships are reconciled.
- UObject `Outer`: all 356,333 non-null links resolve; chains terminate at ROOT without cycles or unresolved parents.
- These completed scans must not be repeated without a concrete reason.

### Exact remaining closure work

The current evidence does not yet close the complete UObject-level `UField` relationship graph:

1. CP12 only checked the UClass `Children +0x48` head candidates; a complete traversal of every UClass Children list through `UField::Next +0x28` has not been audited across the canonical CP32 population.
2. CP12 measured UFunction `Next +0x28` Outer relations (20,213 same-Outer, 11 different-Outer — all 11 targets are `LuaOverridesClass`, 2,917 NULL), but did not build and cycle-check the complete UField Next graph.
3. CP13's corrected CDO aggregate checked 8,556 registry targets: 8,535 ClassPrivate matches, 8,546 `Default__` names, 8,537 matching class Outer, all 8,556 Outer targets Package, plus 16 NULL and 4 non-registry in the older source population. Every remaining exception still needs a complete source/target row against the canonical 8,542 UClass rows.
4. `ClassWithin +0xE0` is supplementary: the earlier histogram showed 8,557 Class targets, 3 Package targets, 2 non-registry and 14 NULL. CP43 rechecks and preserves exceptions; this member is not allowed to delay the main graph if its role is not required for relationship closure.

### CP43 offline audit prepared (NOT RUN)

- Source: `archive/source/tools/core_sdk_explorer/reflection_relationship_closure_cp43.py`
- Immutable source commit: `d3d85fa56380252e09ad51ad268a9b2ffa697f4d`
- Source Git blob: `42effebc3a36ffe1324b6bd88bbee853998082e8`
- Guide: `archive/docs/SILVER_PALACE_SDK_REFLECTION_RELATIONSHIP_CLOSURE_CP43.md`
- Guide blob: `ba4d8fcb21e7df1799ce32995e3d83c7c41f5ea0`
- Dependencies pinned at the same immutable source commit: CP1 blob `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`; CP3 blob `4bb17b8beb7ac35745a1a78aff1e6d4628077838`; CP10 blob `8aa08cdcd167ac89b8ffc23cc0d5203cf2a1db9f`.
- CP43 reuses the existing read-only core, registry dataset and canonical CP32 export. It determines UField-derived classes from the captured UClass SuperStruct graph, reads `UField::Next +0x28`, traverses full UClass Children lists, and audits each canonical UClass CDO/ancillary ClassWithin pointer.
- CP32 input is pinned to 15,191,073 bytes / SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`.
- CP43 source compiled in the authoring environment. User-side compile, self-test and actual core run have NOT been performed. No probe result exists yet.
- No IDA work is part of CP43. No new core capture, process attachment, live-memory read, game write or IDB modification is permitted.
- Expected report: `/tmp/SilverPalace_Reflection_Relationship_Closure_CP43_<tag>.txt`; the user's Terminal block must automatically archive the report and sealed terminal log and verify GitHub readback/repository invariants.

### Direction correction

The CP42 follow-up suggestion to inspect two data references and rename a helper in IDA is deferred and is NOT the next task. It does not close roadmap item 1. Continue with CP43's population-wide offline closure audit only; review its exception rows and perform the smallest necessary offline follow-up until item 1's acceptance criteria pass. Do not begin FField/FProperty item 2 before then.


## CP43 user results — main relationship graphs clean; 58 UField/Children omissions remain (2026-12-21)

### Preserved user result and execution identity

- User ran immutable CP43 source commit `d3d85fa56380252e09ad51ad268a9b2ffa697f4d`, blob `42effebc3a36ffe1324b6bd88bbee853998082e8`; all four source hashes verified.
- User-side `py_compile` passed; CP43 self-tests passed: functional graph cycle test, multiple-cycle test and read-only source gates.
- Existing core: 11,733,532,672 bytes; slide `0x4D0000`; existing Registry: 375,561 objects; CP32: 15,191,073 bytes, SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`; 40,639 type rows, including 8,542 canonical UClass rows.
- 8,542/8,542 canonical UClass headers passed CP32 raw prefix, Registry raw header, InternalIndex, ClassPrivate and FUObjectItem reciprocal checks. No UClass header errors; UClass SuperStruct graph 0 cycles / 0 unresolved.
- UField base class resolved as `Field`; 59 UField-derived metaclass descriptors; 43,939 registry instances; all 43,939 UField-derived object headers validated.
- Probe exit status 0; `RELATIONSHIP_CLOSURE_STATUS=REVIEW_REQUIRED`. Core was read-only; no new capture, process attach, live read, game write or IDA access/change.

### Complete UField::Next +0x28 population graph

- 20,224 non-null UField::Next edges; 23,715 NULL terminals; 43,939 object headers covered.
- 0 cycles; 0 multiple-in-degree targets; 0 invalid/unresolved/non-UField targets.
- 20,213 edges are same-Outer; 11 are different-Outer. Every one of those 11 targets is a `LuaOverridesClass` object named `LUA_OVERRIDES_...`; the exact examples are preserved in the raw report.
- This is UField::Next `+0x28`; do not confuse it with the already-audited FField::Next `+0x18).

### Complete canonical UClass.Children +0x48 traversal

- 8,542 canonical UClasses: 2,255 non-NULL Children heads and 6,287 NULL heads.
- All 2,255 traversals reached NULL; 0 cycles, 0 invalid heads, 0 unreadable Next links, 0 shared members.
- 22,422 distinct chain members: 22,411 Outer matches and 11 known Lua override wrappers whose Outer is the shared LuaOverridesClass wrapper Outer.
- The important remaining exception: 22,469 UField-derived registry objects have Outer pointing to a canonical UClass, but only 22,411 of these are found as direct Outer-matching Children members. **58 objects remain absent from every canonical UClass.Children traversal.** CP43 counted these but did not print their names/types/owners/Next targets, so they are not yet explained or waived.

### ClassDefaultObject and ClassWithin

- Canonical UClass `+0x110`: 8,535 targets resolve and pass all checks: ClassPrivate equals source UClass; target name starts `Default__`; target Outer equals source class Outer; Outer resolves to Package. Targets are unique; no shared target groups.
- 7 canonical UClasses have a NULL CDO pointer. CP43 did not print their names; these must be listed and checked against any `Default__<ClassName>` registry objects before deciding whether NULL is an acceptable class state.
- Canonical UClass `+0xE0`: 8,542/8,542 targets resolve to canonical UClass rows. Keep this as supplementary candidate evidence; do not promote a member name merely from target distribution.

### CP43 artifacts / archival verification

- Raw report: `archive/reports/probes/SilverPalace_Reflection_Relationship_Closure_CP43_20261221_123047.txt`, Git blob `1582e5f4890473fa983aa7f77e5d86c03fabbc76`, 6,892 bytes, SHA-256 `f232b944108aeb0817aa8ad116ed805b437cf8d7ba4cbe46c813d69cf2bb871a`.
- Sealed terminal log: `archive/reports/probes/SilverPalace_Reflection_Relationship_Closure_CP43_Terminal_20261221_123047.txt`, Git blob `7566674d1a3038ac6b94f235f13a3961499aa97b`, 7,550 bytes, SHA-256 `81d8db1d30ff55a8b702419b35e4649ba0be4ee97bda092c563708a66618796d`.
- User-pasted terminal result preserved as normalized transcription (not byte-identical local output): `archive/reports/probes/SilverPalace_Reflection_Relationship_Closure_CP43_Chat_Receipt_20261221_123047.txt`, Git blob `bd70ce4bf35f17b7df408ca8b6cf00318ae6bacb`.
- Automatic archive reported success; report/terminal Git blob readbacks verified; root exactly `archive/` and `j.txt`; unchanged `j.txt` blob `373cef88ca2876c342b2a778cafdeff4b2d68986`; recursive tree not truncated (413 entries after probe archive).

### CP44 — exact exception details prepared; no new stage

- Continue roadmap **item 1 only**. Do not start item 2.
- CP44 source: `archive/source/tools/core_sdk_explorer/reflection_relationship_closure_exception_details_cp44.py`; immutable commit `e0f959f341d707bbd7be9ea206971ef69b1fc725`; blob `4a13f371e984867b045bea3d302887b5938e9512`; 32,626 bytes / 639 lines.
- CP44 guide: `archive/docs/SILVER_PALACE_SDK_REFLECTION_EXCEPTION_DETAIL_CP44.md`.
- CP44 prints all 58 missing UField identities with class/owner/Next metadata, all 7 NULL-CDO UClass rows and any matching `Default__` objects. It also checks that the 11 UClass.Children Outer mismatches are exactly the same 11 UField::Next different-Outer Lua override targets, with the expected wrapper names.
- CP44 still requires review while any of the 58 missing UFields remain unexplained. It does not silently waive them or declare COMPLETE.
- Dependencies CP1/CP3/CP10 are pinned to immutable CP43 dependency commit `d3d85fa56380252e09ad51ad268a9b2ffa697f4d`: blobs `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`, `4bb17b8beb7ac35745a1a78aff1e6d4628077838`, `8aa08cdcd167ac89b8ffc23cc0d5203cf2a1db9f`.
- CP44 source readback verified. User-side compile, self-test and run are pending. It is an offline core/Registry/CP32 exception-inspection probe; no IDA, new capture, live read or game write.



### CP44 source final identity correction (2026-12-21)

- Static review found that the first CP44 file revision still used CP43 in its report filename/title and self-test failure marker. This was corrected before the user run.
- Final CP44 immutable source commit: `96319d364cfee7d271cbcf6ba89b512b48f498b6`; final source blob: `6a8a49e988c968773c92ec3d12f96ba629e941dc`; 32,639 bytes / 639 lines.
- CP44 guide updated to pin the corrected source: `archive/docs/SILVER_PALACE_SDK_REFLECTION_EXCEPTION_DETAIL_CP44.md`; blob after update `36795456f052ac49d0df14d7631f3a5ae5d99cb3`.
- Use only the final source commit/blob above for download and hash verification. The earlier CP44 source blobs are superseded and must not be used.

## CP44 actual user result — 58 Children omissions classified; 7 NULL-CDO rows need reverse check (2026-12-21)

### Execution and archived evidence

- User ran final corrected CP44 source commit `96319d364cfee7d271cbcf6ba89b512b48f498b6`, blob `6a8a49e988c968773c92ec3d12f96ba629e941dc`.
- Source hashes verified; user-side `py_compile`, CP44 self-test, functional cycle test, multiple-cycle test and read-only source gates all PASS. Probe exit status 0.
- Existing core identity unchanged: 11,733,532,672 bytes, slide `0x4D0000); Registry 375,561 objects; CP32 15,191,073 bytes, SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`; 8,542 canonical UClass rows.
- Raw report: `archive/reports/probes/SilverPalace_Reflection_Relationship_Exceptions_CP44_20261221_124808.txt`; Git blob `ecad715ce9729b68ec007cead699944570321f17`; local bytes 28,621; SHA-256 `817a6590eb027a1eb3c485cdf4939f3b5c31be8a21ada7182d306a2bdb9b8e77`.
- Terminal log: `archive/reports/probes/SilverPalace_Reflection_Relationship_Exceptions_CP44_Terminal_20261221_124808.txt`; Git blob `7cc2853e6e71c51bbfc6cc1ca4114b50149077b5`; SHA-256 `7cbcd2df6a91b5e15706c9a7a1931299b3e34b1d021f29a62acde02350d429c1`.
- Both files were read back and byte-verified by the user's terminal wrapper. Archive status SUCCESS; root layout valid; `j.txt` unchanged at blob `373cef88ca2876c342b2a778cafdeff4b2d68986`; recursive tree `truncated=false` (418 entries at the CP44 archive check).
- Core access remained read-only; no new capture, process attachment, live-memory read, game write or IDA read/change.

### CP44 relationship results

- All 8,542 canonical UClass headers validated; UClass SuperStruct graph 0 cycles / 0 unresolved.
- All 43,939 UField-derived UObject headers validated. UField::Next `+0x28`: 20,224 non-null edges, 23,715 NULL terminals, 0 cycles, 0 multiple in-degree targets, 0 invalid/unresolved/non-UField targets.
- UClass.Children `+0x48`: 2,255 non-NULL heads; all chains terminate; 0 cycles, invalid heads, unreadable links or shared members; 22,422 distinct chain members.
- The 11 Outer mismatches are exactly the same 11 UField::Next different-Outer targets: `NEXT_CHILD_EXCEPTION_TARGET_SET_MATCH=1`; all 11 are named `LUA_OVERRIDES_<OwningClassName>`, class `LuaOverridesClass`, Outer `/Engine/Transient` Package; `UNKNOWN_CHILD_OUTER_MISMATCHES=0`.
- The previous 58-object gap is fully enumerated. **All 58 are objects whose metaclass is `ScriptStruct`; every name is either `AnimBlueprintGeneratedConstantData` or `AnimBlueprintGeneratedMutableData`; every object's Outer is one of 34 canonical classes of metaclass `AnimBlueprintGeneratedClass`; every UField::Next pointer is NULL.** Counts by owner and exact object addresses are in the raw CP44 report. They are not random unresolved object types: the pattern matches the fixed generated-struct names exposed by Unreal's `UAnimBlueprintGeneratedClass::GetConstantsStructName` / `GetMutablesStructName`. Epic's UE 5.5 API documentation describes these as fixed names of generated structs and describes `UAnimBlueprintGeneratedStruct` as generated by the AnimBP compiler for sparse class data / mutable data:
  - https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Engine/Animation/UAnimBlueprintGeneratedClass/GetConstantsStructName?application_version=5.5
  - https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Engine/Animation/UAnimBlueprintGeneratedClass/GetMutablesStructName?application_version=5.5
  - https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Engine/UAnimBlueprintGeneratedStruct?application_version=5.5
- Interpretation limit: in this core the 58 objects' metaclass is the base `ScriptStruct`, not the documented derived `UAnimBlueprintGeneratedStruct`; the public API name/role evidence strongly supports the generated-data interpretation, but does not prove the exact class-specific storage pointer/field in this Silver Palace build. Keep all 58 in the exception ledger until that relationship is directly established. Do not silently drop them from the graph.
- CDO `+0x110`: 8,535 targets pass ClassPrivate, `Default__` name, Outer equality and Package checks; all targets unique. Seven source UClasses have NULL CDO pointers: `Default__Class`, `Default__AnimBlueprintGeneratedClass`, `Default__BlueprintGeneratedClass`, `Default__WidgetBlueprintGeneratedClass`, `Default__MVVMInstancedViewModelGeneratedClass`, `Default__RigVMBlueprintGeneratedClass`, `Default__ControlRigBlueprintGeneratedClass`. No `Default__Default__<name>` candidate with matching ClassPrivate was found. Because these source objects themselves already have `Default__` names, test whether each is the CDO target of a different canonical UClass before treating its NULL CDO as exceptional.
- ClassWithin `+0xE0`: 8,542/8,542 targets resolve to canonical UClass.

### CP45 prepared — narrow reverse audit of the seven NULL CDO rows

- Source: `archive/source/tools/core_sdk_explorer/reflection_relationship_closure_cdo_reverse_audit_cp45.py`
- Immutable source commit: `4699129c3d058e713fe11443b4b4f036a20f7c7e`
- Source Git blob: `723a1d6d89144b5a6a89802a813195619c75aa46`
- Guide: `archive/docs/SILVER_PALACE_SDK_CDO_NULL_REVERSE_AUDIT_CP45.md`
- Guide commit: `b9fa1b7099f846b927bd3c05fd5c2d392382d933`
- CP45 repeats the CP44 relationship checks and builds the reverse map of all canonical `ClassDefaultObject +0x110` pointers. For each of the seven NULL-CDO UClass objects, it reports inbound CDO owners and requires a unique reciprocal match: target ClassPrivate equals the owner UClass, target name is exactly `Default__<owner>`, target Outer equals owner Outer, and Outer is Package. This can establish that a NULL-CDO row is itself another class's CDO and therefore is not expected to have a recursively nested CDO.
- CP45 is prepared, not run. Its source was read back from the immutable GitHub commit; independent local `py_compile` was not performed in this environment. The user's Terminal run must verify the blob and perform compile/self-tests before execution. Dependencies CP1/CP3/CP10 remain pinned to CP43 commit `d3d85fa56380252e09ad51ad268a9b2ffa697f4d` with the already recorded blobs.
- Next: user runs CP45. If all seven NULL-CDO rows are unique reciprocal CDO targets, close that exception class. Then make the smallest bounded follow-up needed to establish the dedicated generated-data relationship for the 58 AnimBlueprint ScriptStruct objects. **Remain on roadmap item 1; do not begin FField/FProperty item 2 yet.**


## CP45 actual user result — seven NULL CDOs resolved; 58 generated ScriptStructs remain (2026-12-21)

### Execution and archived evidence

- User ran final CP45 source commit `4699129c3d058e713fe11443b4b4f036a20f7c7e`, blob `723a1d6d89144b5a6a89802a813195619c75aa46`.
- CP1/CP3/CP10 dependency hashes verified; CP45 `py_compile`, self-test, cycle tests and read-only source gates PASS; probe exit 0.
- Existing core 11,733,532,672 bytes, slide `0x4D0000); Registry 375,561 objects; CP32 source 15,191,073 bytes, SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`; 8,542 canonical UClass rows.
- CP45 report: `archive/reports/probes/SilverPalace_Reflection_Relationship_Exceptions_CP45_20261221_130113_33484.txt`; blob `cc15d11672c46c6fca81f66fec54a402525ea81e`; local 32,410 bytes; SHA-256 `8840aa54f909337fa1c24f22cf0830abca8074cc3c6efb757e61f0b3bdfcbbfb`.
- CP45 Terminal log: `archive/reports/probes/SilverPalace_Reflection_Relationship_Exceptions_CP45_Terminal_20261221_130113_33484.txt`; blob `02f800afc5219658b4e0e620a0d0c19e85f9fe02`; SHA-256 `59f3838cd7ff68b8ab50ea74951dd88b86665110643fc99b66edb25e956ddaf9`.
- Report and terminal Git blob/readbacks were verified by the user's terminal wrapper. Archive SUCCESS; root exactly `archive/` and `j.txt`; `j.txt` unchanged at blob `373cef88ca2876c342b2a778cafdeff4b2d68986`; recursive tree `truncated=false` (422 entries in the immediate post-archive check).
- Read statistics: 52,483 successful reads, 0 failures, 4,159,312 bytes. Core remained read-only; no new capture, process attachment, live-memory read, game write or IDA read/change.

### Seven NULL CDO objects are explained

All seven NULL-CDO UClass objects are themselves uniquely referenced as the CDO target of their corresponding canonical class:

| CDO target object | Unique owning UClass |
|---|---|
| `Default__Class` | `Class` |
| `Default__AnimBlueprintGeneratedClass` | `AnimBlueprintGeneratedClass` |
| `Default__BlueprintGeneratedClass` | `BlueprintGeneratedClass` |
| `Default__WidgetBlueprintGeneratedClass` | `WidgetBlueprintGeneratedClass` |
| `Default__MVVMInstancedViewModelGeneratedClass` | `MVVMInstancedViewModelGeneratedClass` |
| `Default__RigVMBlueprintGeneratedClass` | `RigVMBlueprintGeneratedClass` |
| `Default__ControlRigBlueprintGeneratedClass` | `ControlRigBlueprintGeneratedClass` |

For each row, inbound CDO owner count = 1; ClassPrivate equals the owning UClass; target name is exactly `Default__<owner>`; target Outer equals owner Outer and resolves to Package. Counts: `CDO_NULL_REVERSE_VALID_TARGETS=7`, `CDO_NULL_REVERSE_UNMATCHED=0`. These NULL CDO pointers are expected: each target object is itself that class's CDO, not an unexplained object lacking a CDO relation.

### CP45 repeated graph state

- UField::Next +0x28: 20,224 edges, 23,715 NULL terminals, 0 cycles, 0 multiple in-degree targets, 0 invalid/unresolved targets.
- UClass.Children +0x48: 2,255 populated chains, all terminate NULL; 22,422 distinct members; 0 cycles, invalid heads, unreadable links or shared members.
- Eleven different-Outer edges remain the exact eleven LuaOverridesClass wrappers; target-set equality = 1; unknown mismatches = 0.
- The only remaining relationship exception is the same 58 ScriptStruct records named AnimBlueprintGeneratedConstantData / AnimBlueprintGeneratedMutableData.

### Corrected generated-struct population count

A direct recount of all 58 CP45 `MISSING_UFIELD` rows, using the archived report (not the earlier summary dictionary), gives:

- 58 total targets;
- 34 `AnimBlueprintGeneratedConstantData`;
- 24 `AnimBlueprintGeneratedMutableData`;
- 34 distinct owning `AnimBlueprintGeneratedClass` objects;
- exactly one ConstantData per owner; MutableData occurs for 24 of those owners.

The CP44 summary had said 33 owners; that count was incorrect. Use 34. All 58 rows remain in the exception ledger until their class-specific reference path is directly verified.

## CP46 prepared — direct references for all 58 generated structs (NOT RUN)

### Immutable source

- Source: `archive/source/tools/core_sdk_explorer/reflection_relationship_generated_struct_reference_audit_cp46.py`
- Final immutable source commit: `857c14fc40bf99c749820400044f1af83e980d09`
- Source Git blob: `c4933c850e85123b53c61cd085e17662d0716b9c`
- Guide: `archive/docs/SILVER_PALACE_SDK_GENERATED_STRUCT_RELATIONSHIP_AUDIT_CP46.md`
- Guide commit: `dec1fc47f616825ee9453df56126f40fe6715f24`

### Method and acceptance

- CP46 reuses the already validated CP1/CP3/CP10 readers, the existing core, canonical CP32 dataset, and CP37's SQLite reference database in read-only mode.
- Exact CP37 database input: 998,715,392 bytes; SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`. Expected rows: 40,639 sdk_type; 132,274 sdk_field; 234,149 sdk_property_ref. CP37 source DB is opened using SQLite read-only URI and `PRAGMA query_only=ON`.
- CP46 requires exact target CP32 type rows for all 58 ScriptStructs.
- For the 34 ConstantData targets, CP46 reads each of the 34 owner UClass objects, using the CP37 Class size candidate cross-checked against the raw core `Class +0x58` value to bound aligned qword scanning. It discovers a common qword slot from the owner objects (no offset is preselected), then checks that slot across all 8,542 canonical UClasses and rejects wrong-owner collisions.
- For the 24 MutableData targets, CP46 requires exactly one exported CP37 `StructProperty +0x70` registry reference owned by the exact same generated class; the 24 source FField addresses must be unique.
- It requires the complete pinned population (58/34/34/24), exactly one ConstantData per owner, no more than one MutableData per owner, Outer reciprocity, all prior graph checks, and all seven reverse CDO matches.
- The constant data slot is only reported as a build-specific offset candidate. It is not renamed to `SparseClassDataStruct` from name/correlation alone. No FProperty member names or flags are promoted.
- CP46 is prepared and read back from main; user's `py_compile`, self-test and core run have **not** occurred yet. No runtime result is claimed.
- CP46 remains offline/read-only: no new capture, attach, live read, game write or IDA access/change.

### Next step

Run CP46 with the existing CP37 SQLite database. If all 58 relationships are independently established and all repeated graph/CDO gates pass, mark roadmap item 1 complete. Otherwise keep only the exact unresolved records open and make the smallest targeted follow-up. **Do not begin roadmap item 2 before CP46 outcome.**


## CP46 actual user result — Reflection relationships closed (2026-12-21 13:19 UTC)

### Execution identity and archival

- User ran final immutable CP46 source commit 857c14fc40bf99c749820400044f1af83e980d09, Git blob c4933c850e85123b53c61cd085e17662d0716b9c.
- All four source hashes verified; py_compile=PASS; CP46 self-test and both functional-graph cycle tests PASS; read-only source gates PASS.
- Existing core: 11,733,532,672 bytes, slide 0x4D0000; Registry 375,561 objects; CP32 15,191,073 bytes, SHA-256 a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478; canonical UClass rows 8,542.
- Existing CP37 SQLite DB verified read-only by exact identity: 998,715,392 bytes; SHA-256 20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0; 40,639 sdk_type / 132,274 sdk_field / 234,149 sdk_property_ref rows; quick_check=ok.
- Report: archive/reports/probes/SilverPalace_Reflection_Relationship_Exceptions_CP46_20261221_131902_39589.txt; Git blob 05c670028625b920f90fa0200966f15ecfb20c6f; local report size 60,785 bytes; SHA-256 075faac446e3fdbe88bed4da7ad19cfc0428e4d6006e5c46606ec1082cb1ce8c.
- Sealed terminal log: archive/reports/probes/SilverPalace_Reflection_Relationship_Exceptions_CP46_Terminal_20261221_131902_39589.txt; Git blob d4e2f4d0306212ad0ff51597fcd382109d297f4a; terminal SHA-256 c7c6311e261fc2e924d8c464f5fedcd949811e99ddf060bdc293878df8f70b88.
- Both files were fetched from current main; their Git blob IDs match the user's local blob checks. The user's Terminal wrapper reports both byte readbacks VERIFIED and GITHUB_ARCHIVE_STATUS=SUCCESS.
- Post-archive repository: root exactly archive/ and j.txt; j.txt unchanged at blob 373cef88ca2876c342b2a778cafdeff4b2d68986; recursive tree truncated=false, 426 entries.
- Compile/self-tests/probe exit statuses all 0. Read statistics: 61,060 requests / 61,060 successes / 0 failures; 4,258,116 bytes returned. Core was read-only; no new capture, process attachment, live-memory read, game write or IDA read/change.

### CP46 resolved all remaining item-1 exceptions

Generated AnimBlueprint structs — 58/58 direct relationships validated.

- Exact population: 58 targets / 34 owning AnimBlueprintGeneratedClass UClasses / 34 AnimBlueprintGeneratedConstantData / 24 AnimBlueprintGeneratedMutableData.
- Every one of the 58 target objects matches an exact CP32 canonical type row (ScriptStruct / USCRIPTSTRUCT) and has Outer equal to its own canonical generated UClass.
- ConstantData: all 34 owner objects contain the corresponding target exactly once at the same aligned qword offset +0x120; the slot was discovered from the 34 owners, not preselected. Across all 8,542 canonical UClasses the slot produced exactly 34 matches and 0 wrong-owner matches.
- MutableData: all 24 targets have exactly one CP37-exported same-owner StructProperty registry reference at property slot +0x70, with exact target name/class/owner metadata. The 24 source FField addresses are unique.
- GENERATED_STRUCT_TARGETS=58; GENERATED_STRUCT_OWNING_CLASSES=34; GENERATED_CONSTANT_DATA_CLASS_POINTER_MATCHES=34; GENERATED_MUTABLE_DATA_PROPERTY_MATCHES=24; GENERATED_MUTABLE_DATA_SOURCE_FIELDS_UNIQUE=1; GENERATED_STRUCT_UNRESOLVED=0; GENERATED_STRUCT_ALL_OUTER_RECIPROCAL=1; GENERATED_STRUCT_RELATIONSHIP_CLOSURE=1.
- ConstantData's +0x120 field is recorded as a build-specific owner qword relation candidate. Do not promote the C++ member name solely from this scan/correlation; no FProperty member names or CPF bits are inferred here.

CDO exceptions — 7/7 reverse relationships validated.

- The seven NULL-CDO UClass objects are each themselves the unique ClassDefaultObject target of a matching canonical owner: Class, AnimBlueprintGeneratedClass, BlueprintGeneratedClass, WidgetBlueprintGeneratedClass, MVVMInstancedViewModelGeneratedClass, RigVMBlueprintGeneratedClass, and ControlRigBlueprintGeneratedClass.
- For all seven, inbound owner count is one; target ClassPrivate, exact Default__<owner> name, Outer equality and Package checks pass.
- CDO_NULL_REVERSE_VALID_TARGETS=7; CDO_NULL_REVERSE_UNMATCHED=0.

All Reflection relationship graph gates remain clean.

- Canonical UClass headers: 8,542/8,542; no header errors; UClass SuperStruct cycles/unresolved = 0/0.
- UField-derived population: 43,939/43,939 headers read; 20,224 UField::Next +0x28 edges; 23,715 NULL terminals; 0 cycles; 0 multiple in-degree targets; 0 invalid/unresolved targets.
- UClass.Children +0x48: 2,255 populated chains / 6,287 NULL heads; 22,422 distinct chain members; all populated chains terminate at NULL; 0 cycles, invalid heads, unreadable links, shared members or chain errors.
- The 11 different-Outer edges are exactly the same 11 LuaOverridesClass wrappers: set equality 1; valid named wrapper count 11; unknown mismatch count 0.
- The 58 generated ScriptStructs remain absent from direct UClass.Children membership by design, but their separate, exact class/property reference paths are now proven as above. They are no longer unresolved exceptions.
- ClassWithin candidate +0xE0: 8,542/8,542 values resolve to canonical UClass targets.

### Roadmap status

Roadmap item 1 — Reflection relationships: COMPLETE. Its required SuperStruct, Children, Next, ClassDefaultObject, Outer/Owner, root/termination and cycle checks are now supported by user-run reports. All previously recorded exceptions are either directly resolved or identified as explicit relation variants; none is silently omitted.

Roadmap item 2 — FField/FProperty: NOW CURRENT. Do not jump to UFunction item 3 even though CP39–CP42 UFunction survey/trace artifacts already exist in the repository. Those later-stage findings may be retained, but item 3 is not the active workstream until item 2 is complete.

### Item-2 evidence already completed — do not repeat it

- CP15/CP16 validated the captured build's common FField header, tagged Owner model, FName/FFieldClass identities and canonical ChildProperties/Next chains. Existing conclusions are scoped to this core.
- CP18 traversed all 132,274 canonical FFields and 32,726 canonical chains with zero read failures. It provides the full FFieldClass population and a 0x60-byte raw extension census. +0x30 is a strong ElementSize candidate; +0x34 and +0x40 were zero for all 132,274 nodes; +0x38 remains raw flags candidate; +0x44 is a strong Offset_Internal candidate. No ArrayDim or CPF bit names were proven.
- CP19 audited all non-null candidate link graphs at +0x48/+0x50/+0x58/+0x60: all targets are known ChildProperties FFields with Owner tag 1; zero cycles in each graph. It validated all nested Array/Map/Set/Optional candidate FField owners/names, classified all registered Struct/Object/Class/Enum/Delegate targets including InterfaceProperty, and compared candidate size values. The one special owner-size exception is PropertyCollector (/Script/UnLua), 30 unnamed fields at zero offsets, raw owner +0x58/+0x5C both 1.
- CP20 confirmed all cross-owner targets in the four candidate link graphs are owned by a true SuperStruct ancestor; all 32,726 owner SuperStruct paths terminate at ROOT; no link graph cycles. Owner +0x58 fits the max candidate Offset_Internal + ElementSize in 32,725/32,726 owners; the only failure is PropertyCollector. Owner +0x5C is not the general size slot.
- CP21 measured candidate link ordering/type transitions and owner-held heads; it did not authorize generic property-link member names.
- CP22 found repeated owner-qword to link-slot coverage patterns (+0x70→+0x48, +0x78→+0x50, +0x80→+0x58, +0x88→+0x60) with complete source coverage in their non-empty populations, but explicitly left member names as candidates because owner allocation extents/slot identity were not fully established.
- CP37 produced 234,149 typed property-reference rows from CP32: 163,847 PROPERTY_LINK_CANDIDATE, 59,518 REGISTRY_TYPE_REFERENCE, 10,784 NESTED_FFIELD_CHILD; all four property-link graphs are acyclic, owner lineage and registry target classes validate. Its sidecar and SQLite DB are already archived/readback-verified.
- CP38 materialized all 10,784 nested child FFields and 10,784 parent/slot relationships, with 0 Owner/name/extension read failures and SQLite integrity ok. Its data sidecar, report and terminal log are archived. No further nested-child pointers were found inside those 10,784 nodes.
- CP17's payload sample, CP36's earlier narrow IDA trace and CP39–CP42 later UFunction results remain historical supporting artefacts only. Do not launch new IDA work during item 2; full SDK↔IDA association remains item 6.

### Item-2 open questions and next focused work

FPropertyLayoutValidated=NO remains mandatory. Item 2 is not complete. Outstanding items are:

1. Establish build-specific meanings and widths for the scalar slots, especially +0x30, +0x34, +0x38, +0x40, +0x44. Do not call +0x34 ArrayDim or +0x38 PropertyFlags until evidence supports it; all-zero values at +0x34/+0x40 need explicit explanation, not a guessed name.
2. Close the PropertyCollector exception without folding it into ordinary UStruct bounds or dropping its 30 rows.
3. Validate BoolProperty-specific payload and field mask/byte-offset semantics; Enum/Byte underlying storage and enum references; Object/Class/Interface/Weak/Soft/Lazy metadata; StructProperty target and element-size relationships; Array/Map/Set/Optional nested identities; delegate and field-path variants. Use CP32/CP37/CP38 data already on main before any additional core read.
4. Decide whether the four +0x48/+0x50/+0x58/+0x60 link relations and owner +0x70/+0x78/+0x80/+0x88 heads can be assigned exact build-specific semantics. Existing graph/order/coverage data are candidate evidence only. No generic Unreal member names by analogy.

Next concrete step (CP47, planned, not yet sourced or run): a narrowly scoped offline audit over the existing CP32 + CP38 field datasets and CP37 property-reference DB, joined against the already validated registry/core only where required. It should first produce a reconciled per-FFieldClass matrix for the scalar slots and subclass reference/payload slots, isolate the PropertyCollector records, identify exactly which Bool/Enum/Object/Struct/Array/Map/Set/delegate classes still lack payload interpretation, and produce a finite list of unresolved questions. It must not repeat the 132,274-field broad census, rename fields, assign CPF bits or pre-promote ArrayDim/PropertyFlags. Only after that coverage matrix is reviewed should a targeted read-only core probe be designed for the remaining field classes.

## CP47 — Offline FField/FProperty reconciliation (PREPARED_NOT_RUN)

Roadmap position: **item 2 — FField/FProperty remains the current open item**. CP47 is the next bounded action within item 2. Item 1 Reflection relationships remains COMPLETE after CP46. Item 3 UFunction is NOT started by this action.

### Committed source and method
- Source: `archive/source/tools/core_sdk_explorer/ffield_offline_reconciliation_cp47.py`
- Source commit: `ff4fbc000e3d70d81bc6bc837d43c061dd3f03a8`
- Git blob: `798a1c3470fc2003c85a6a2e621fcab56cfa8048`
- Source bytes: 21,471; SHA-256: `0de339def0a33f141350e4cfb63ddc333a7946135902b3f8f75410024fa1e4bf`
- Guide: `archive/docs/SILVER_PALACE_SDK_FFIELD_OFFLINE_RECONCILIATION_CP47.md`
- Guide commit: `cd43067dfa1633d3aae89f6ce4d77d1f1117df59`
- Guide blob: `f381d97aca8f2be61b1886f3975b0c7cd8bfcc10`

CP47 operates only on the already-existing CP32 canonical SDK gzip, CP37 SQLite index, and CP38 SQLite index. It validates their exact byte sizes, SHA-256 identities, schema manifests, record counts, and opens both SQLite databases with `mode=ro` and `PRAGMA query_only=ON`. It streams the 205,693 CP32 records and compares all 40,639 sdk_type and 132,274 sdk_field rows against CP37, including complete source metadata and the five scalar candidate columns. It produces per-FFieldClass scalar and pointer-slot matrices, reconciles the complete CP37 relation matrix, and requires exact equality of all 10,784 CP37 nested references with the 10,784 CP38 nested relation rows. It reports nested-class scalar distributions and raw extension byte frequencies for Bool/Byte/Enum/FieldPath classes.

### Pinned inputs
- CP32: 15,191,073 bytes; SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`; expected 1 manifest, 40,639 sdk_type, 32,726 sdk_chain, 53 sdk_alias, 132,274 sdk_field.
- CP37 SQLite: 998,715,392 bytes; SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`; expected 40,639 sdk_type, 132,274 sdk_field, 234,149 sdk_property_ref. CP37 manifest must reference the exact CP32 hash/size.
- CP37 sidecar pinned by the CP38 manifest: SHA-256 `9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673`.
- CP38 SQLite: 53,800,960 bytes; SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`; expected 10,784 sdk_nested_ffield and 10,784 sdk_nested_ffield_relation. CP38 manifest must reference exact CP32 and CP37 hashes.

### Explicit gates and report sections
- CP32→CP37 full-identity comparison: 40,639/40,639 sdk_type and 132,274/132,274 sdk_field.
- PropertyCollector is required to remain one exact owner with 30 canonical fields; every field row is emitted, not discarded.
- Per-class values for +0x30/+0x34/+0x38/+0x40/+0x44 and candidate pointer null/non-null coverage are reported without assigning semantic names.
- Owner-size candidate bounds and exceptions are retained.
- CP37 property reference class/slot/target/export status matrix is emitted.
- StructProperty +0x70 comparison: exactly 30,440 rows against the candidate target properties-size data; differences and missing cases are retained.
- CP37↔CP38 nested relationship sets must match exactly (10,784; symmetric difference 0); every nested field must retain Owner tag 0 and parent metadata consistency.
- Finite unresolved questions are included for scalar layout, Bool, Enum/Byte, object-class references, Struct, container properties, delegate/field-path layouts and neutral link candidates.

### Execution and scope
- Required preflight: download the exact source from its immutable commit, verify Git blob `798a1c3470fc2003c85a6a2e621fcab56cfa8048`, run `python3 -m py_compile`, then `python3 <script> --self-test`.
- Audit command: `python3 <script> audit --report /tmp/SilverPalace_FField_Offline_Reconciliation_CP47_<tag>.txt`.
- Expected local inputs: `/tmp/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz`, `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`, and `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite`.
- CP47 does not open or mmap `~/sp.multikey.core`; no live process, IDA, or game memory is accessed. No semantic names are promoted.
- The source passed local `py_compile` and its 3 self-tests. **The audit itself has NOT been run on the user's Mac.** No CP47 report exists yet and no runtime results are claimed.

**Current gate remains `FPropertyLayoutValidated=NO`. CP47 status: PREPARED_NOT_RUN.** After user execution, preserve the complete report and terminal log under `archive/reports/probes/`, verify byte-identical readback plus repository invariants, then use the measured matrix to design only the minimum targeted follow-up needed for item 2. Do not advance to UFunction until item 2 is explicitly closed.


## CP47 terminal runner correction — one-command launcher (2026-12-21)

The first interactive shell wrapper sent for CP47 used a complicated nested shell function/quote structure and left the user's zsh at the continuation prompt `function dquote>`. The user interrupted it with Ctrl+C. The visible terminal receipt contained no `CP47_TAG`, `PY_COMPILE=PASS`, audit output, or report path; therefore CP47 was **not run**, and no CP47 execution result is claimed.

A simpler standalone Python launcher is now committed:
- Source: `archive/source/tools/core_sdk_explorer/ffield_offline_reconciliation_cp47_runner.py`
- Commit: `d6e95597679cf7220e0dc12efbfc4fe99514adce`
- Git blob: `87772778aa7eb164a42d2d9255a7069eda942866`

The user should run only this one-line Terminal command (no multiline shell function):

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/d6e95597679cf7220e0dc12efbfc4fe99514adce/archive/source/tools/core_sdk_explorer/ffield_offline_reconciliation_cp47_runner.py -o /tmp/sp_cp47_runner.py && python3 /tmp/sp_cp47_runner.py
```

The launcher uses the immutable CP47 source commit, verifies its Git blob and SHA-256, runs py_compile/self-tests/audit, and archives the report and terminal log under `archive/reports/probes/` through the user's existing `gh` authentication. It verifies GitHub blob IDs, byte readbacks, exact root layout, unchanged `j.txt`, and a non-truncated recursive tree. It does not open the core, access IDA, attach to the game, or write game memory. The launcher itself has been read back from main; its runtime has not yet been executed by the user.

**Current state remains: CP47 PREPARED_NOT_RUN; FPropertyLayoutValidated=NO.**


## CP47 actual user run — full offline reconciliation result (2026-12-21)

### Execution identity and archival

- User ran the one-line CP47 runner. Run tag: `20261221_143050_66165`; audit report timestamp: `20261221_153104_+0100`.
- Immutable CP47 source commit: `ff4fbc000e3d70d81bc6bc837d43c061dd3f03a8`; source Git blob `798a1c3470fc2003c85a6a2e621fcab56cfa8048`; source SHA-256 `0de339def0a33f141350e4cfb63ddc333a7946135902b3f8f75410024fa1e4bf`.
- Runner commit: `d6e95597679cf7220e0dc12efbfc4fe99514adce`; runner Git blob `87772778aa7eb164a42d2d9255a7069eda942866`.
- GitHub authentication succeeded; immutable source blob/SHA matched; `py_compile=PASS`; CP47 self-tests=3/3 PASS; audit exit=0; runner exit=0.
- CP32 input: 15,191,073 bytes, SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`.
- CP37 SQLite: 998,715,392 bytes, SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`.
- CP38 SQLite: 53,800,960 bytes, SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`.
- CP37 and CP38 manifests, schema identities and all expected table counts passed. Both SQLite indexes were opened read-only with `PRAGMA query_only=ON`.
- Report: `archive/reports/probes/SilverPalace_FField_Offline_Reconciliation_CP47_20261221_143050_66165.txt`; 191,765 bytes; SHA-256 `3bcf62110781da6126146c7d53163d9578610a7874fbd6cf57ccb7d9f2bcc73a`; Git blob `a3ebfe1ad571913cedc3e52dce50e6fff5e09eed`.
- Terminal log: `archive/reports/probes/SilverPalace_FField_Offline_Reconciliation_CP47_Terminal_20261221_143050_66165.txt`; 196,155 bytes; Git blob `b7cb02e53cd926684e373e0fa15ec69b4312273d`.
- Runner reported both archive uploads successful and both byte readbacks PASS. The exact report and log Git blobs were independently fetched from main and matched the run receipt.
- At the runner's preflight and both post-upload checks, root was exactly `archive/` + `j.txt`, `j.txt` blob was the then-expected `373cef88ca2876c342b2a778cafdeff4b2d68986`, and recursive tree was non-truncated.
- **Subsequent repository state note:** a later separate main commit `1eddb08aa6812e05e0809e07667251241a4e75c1` titled `Update j.txt` changed the current `j.txt` blob to `764560bad2fc698e137162ce0f6295f567d1f178` (202,716 bytes). The user supplied the resulting `j.txt` link for this review. Do not rewrite or restore `j.txt` without an explicit request; preserve the current user-visible file as-is. The current root still contains only `archive/` and `j.txt`; recursive tree inspection remains `truncated=false` (431 entries).

### Population-wide reconciliation

- CP32 stream counts: 1 manifest, 40,639 sdk_type, 32,726 sdk_chain, 53 sdk_alias, 132,274 sdk_field; total 205,693.
- CP32 → CP37: all 40,639 sdk_type rows and all 132,274 sdk_field rows matched. For every sdk_field, name, class, owner, Next, full source metadata and all five scalar candidate columns matched exactly.
- CP37 relationships: 163,847 `PROPERTY_LINK_CANDIDATE`, 59,518 `REGISTRY_TYPE_REFERENCE`, and 10,784 `NESTED_FFIELD_CHILD`. Registry reference populations reconciled for Byte, Class, Delegate, Enum, Interface, LazyObject, MulticastInlineDelegate, MulticastSparseDelegate, Object, SoftClass, SoftObject, Struct and WeakObject property families. These remain neutral candidate references; no generic member names were promoted.
- CP37 ↔ CP38 nested parent/slot/target relations: exactly 10,784 equal relations; symmetric difference = 0. CP38 unique nested FField population = 10,784. All 10,784 nested extensions were readable (`OK`), with Owner tag-0/parent identity inherited from the CP38 materialization gates.
- Nested field-class histogram: Bool 96, Byte 139, Class 89, Delegate 3, Double 40, Enum 405, FieldPath 1, Float 407, Int64 107, Int8 5, Int 1,494, Interface 6, Name 677, Object 1,710, SoftClass 7, SoftObject 92, String 635, Struct 4,667, Text 9, UInt16 4, UInt32 91, UInt64 15, WeakObject 85.

### Scalar candidate findings (still build-specific candidates)

- `+0x30` values are consistent with the ElementSize hypothesis across primitive and special FFieldClass families: Bool/Byte/Int8 = 1; Int16/UInt16 = 2; Int/UInt32/Float = 4; Int64/UInt64/Double/Name/Object/WeakObject = 8; Array/String/Text/Delegate/Interface/Map/Set/SoftObject/SoftClass/FieldPath have their observed distinct aggregate sizes; StructProperty is variable and generally tracks target struct size. EnumProperty is mixed (1: 4,603; 2: 11; 4: 243; 8: 1); OptionalProperty is highly variable (35 rows). Do not promote the common offset semantics solely from the aggregate distribution; use the exceptions as targeted follow-up inputs.
- `+0x34` and `+0x40` are zero for all 132,274 canonical CP32 FFields. They are also zero for all 10,784 materialized CP38 nested FFields. Their roles remain unknown; zero does not establish ArrayDim or padding.
- `+0x38` remains a raw 64-bit candidate. CP47 prints class-specific value frequencies but assigns no CPF semantics.
- `+0x44` remains an Offset_Internal candidate. The owner-size comparison produced 12,845 PASS, 1 FAIL, and 19,880 NO_SIZE owner rows. The NO_SIZE group has no candidate size in the type metadata and is not counted as a size-bound failure. The single failing type owner is PropertyCollector.

### PropertyCollector exception retained intact

- Owner `0x79136B9D0`, name `PropertyCollector`; 30 canonical fields retained and enumerated (none dropped).
- All 30 exported field names are null/None; all 30 candidate Offset_Internal values are zero. ElementSize candidates vary (1–96); their maximum candidate end is 96.
- Owner PropertiesSize candidate is 1, so it fails the candidate extent check (1 < 96). This is the sole FAIL in the 12,846 owner rows with a candidate size.
- The 30 field addresses/classes/ElementSize/raw flags remain in the CP47 report. CP20 had also recorded owner raw +0x58 and +0x5C both equal to 1. The owner/category/layout explanation remains unresolved; do not normalize it into the ordinary UStruct bound or discard it.

### StructProperty size relation

- 30,440 StructProperty +0x70 registry references compared with target type PropertiesSize candidates.
- 30,425 exact equality; 15 rows have field ElementSize greater than target PropertiesSize; there are no smaller-field cases in this comparison.
- The 15 differences are seven `AnimBlueprintGeneratedMutableData` targets and eight `UserDefinedStruct` targets (listed individually in the report). Keep all 15 as explicit exceptions; trailing alignment or a size-field distinction is not yet proven.

### BoolProperty payload clue

- All 20,576 canonical BoolProperty rows have a non-null qword at +0x70 according to the raw candidate-pointer census, but this qword is not a CP37 registry reference and must not automatically be treated as a pointer.
- CP38's 96 nested BoolProperty samples have identical bytes at extension +0x70..+0x73: `01 00 01 FF` (field-size/byte-offset/byte-mask/field-mask interpretations are only hypotheses; no names promoted).
- This is the highest-value next narrow target: extract the raw +0x70 qword/byte components across all canonical BoolProperty rows, compare to the 96 nested Bool samples, and determine whether any variants or packing modes exist before choosing a targeted core read.

### Current interpretation and next action

CP47 has done its intended job: all three existing data layers reconcile exactly, and it has narrowed the next unknowns rather than validating FProperty layout. It did **not** close the PropertyCollector case, BoolProperty payload, +0x34/+0x40 meanings, full +0x38 flag semantics, the 15 StructProperty size differences, or the subclass-specific object/delegate/container/FieldPath payload semantics.

Next step should be a bounded **CP48 offline payload audit**, not a new full core scan: (1) decode and tabulate raw +0x70..+0x77 components for the 20,576 canonical BoolProperties and compare with CP38's 96 Bool nested fields; (2) query PropertyCollector's sdk_type metadata (object class, source category, SuperStruct/Outer) and all 30 associated FField raw metadata/reference rows; (3) print full details of the 15 StructProperty target-size exceptions. Only after CP48 should we design the smallest read-only core probe needed to confirm any unresolved per-class layout. No IDA work during item 2.

**Roadmap item 2 remains OPEN; `FPropertyLayoutValidated=NO`. CP47 status: OFFLINE_RECONCILIATION_COMPLETE. Do not advance to UFunction item 3.**


## CP48 prepared — targeted BoolProperty / PropertyCollector / Struct size audit (2026-12-21)

Roadmap item 2 — FField/FProperty remains current and open. CP47's actual offline reconciliation completed successfully and was archived; CP48 is a bounded follow-up using only the already-built CP37 and CP38 SQLite indexes. It does not open the core, read live memory, inspect IDA, or write game memory.

### New CP48 source, runner and guide
- Audit source: `archive/source/tools/core_sdk_explorer/ffield_payload_exception_reconciliation_cp48.py`
- Final source commit: `92e9cb292e453724ccab1134367f0fb553078082`
- Source Git blob: `19787a4acd3200fabcd708fe2e73e3395985d6b7`
- Runner: `archive/source/tools/core_sdk_explorer/ffield_payload_exception_reconciliation_cp48_runner.py`
- Runner commit: `e554041e25766de0006f68323f724d8a3ac0626b`
- Runner Git blob: `8adbf5d80fe63129996ce6fd0a9260e5fd2444ff`
- Guide: `archive/docs/SILVER_PALACE_SDK_FFIELD_PAYLOAD_EXCEPTION_AUDIT_CP48.md`
- Guide commit: `3036df731bd74087a054c30be5995875990dac23`
- Guide Git blob: `204fb329b3f2e7381b520f25508f84459b3ecfc7`

### Scope
1. Read all 20,576 canonical BoolProperty rows from CP37 and decode the raw +0x70 qword into eight little-endian bytes. Compare exact qwords and byte distributions with all 96 nested BoolProperty raw extension windows from CP38. Print candidate target-status evidence and samples, but do not assign BoolProperty member names.
2. Query the exact PropertyCollector sdk_type row and all 30 owned sdk_field rows, including raw pointer candidates and every CP37 typed reference row for those fields. Require exact owner address `0x79136B9D0` and 30 fields.
3. Re-evaluate all 30,440 StructProperty +0x70 target rows, classifying exact target PropertiesSize equality, exact 8-byte round-up, other differences and missing size/target rows. Print every non-equal row.

Inputs are pinned by exact size/SHA-256 and CP37/CP38 manifests. Both DBs are opened with `mode=ro` and `PRAGMA query_only=ON`. The CP37 manifest pins CP32; the CP38 manifest pins CP32 and the CP37 sidecar. No semantic promotions are performed.

### CP47-derived hypotheses to test, not assume
- The 96 nested BoolProperty samples all showed bytes +0x70..+0x73 = `01 00 01 FF`; the 20,576 canonical BoolProperty records have a non-null qword at +0x70, but it is not a classified CP37 registry reference. CP48 must determine whether the qword/byte pattern matches and whether variants exist.
- All 15 CP47 StructProperty rows with ElementSize greater than target PropertiesSize numerically equal the target size rounded up to 8 bytes (examples: 44→48, 25→32, 113→120). CP48 must test this across the full 30,440-row population; do not promote the rule beyond the observed relation.
- PropertyCollector remains unresolved: 30 fields, all names None and Offset_Internal candidates zero; max candidate end 96 while owner PropertiesSize candidate is 1.

### One-line user command

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/e554041e25766de0006f68323f724d8a3ac0626b/archive/source/tools/core_sdk_explorer/ffield_payload_exception_reconciliation_cp48_runner.py -o /tmp/sp_cp48_runner.py && python3 /tmp/sp_cp48_runner.py
```

The runner pins CP48's immutable source Git blob, executes `py_compile`, five source self-tests and the audit, then auto-archives the report and terminal log with Git blob/byte-readback checks. It also checks root layout and non-truncated tree. Since the user supplied the updated root `j.txt` as a CP47 receipt, the runner treats current blob `764560bad2fc698e137162ce0f6295f567d1f178` as preserve-only; it never writes or restores `j.txt`.

**Current state: CP48 PREPARED_NOT_RUN. CP47 OFFLINE_RECONCILIATION_COMPLETE. `FPropertyLayoutValidated=NO`. No IDA/core action. Do not advance to UFunction item 3.**


## CP48 actual run — BoolProperty payload, PropertyCollector and StructProperty exceptions (2026-12-21)

Roadmap item 2 — FField/FProperty remains current and OPEN. CP48 was actually run by the user after CP47. This is the completed bounded offline audit, not a prepared-only script.

### Execution and archived evidence
- CP48 run tag: `20261221_144402_70664`; report timestamp: `20261221_154405_+0100`.
- Audit source commit: `92e9cb292e453724ccab1134367f0fb553078082`; source blob: `19787a4acd3200fabcd708fe2e73e3395985d6b7`.
- Runner commit: `e554041e25766de0006f68323f724d8a3ac0626b`; runner blob: `8adbf5d80fe63129996ce6fd0a9260e5fd2444ff`.
- GitHub authentication=PASS; immutable source identity=PASS; `py_compile=PASS`; 5/5 self-tests PASS; audit exit=0; runner exit=0.
- CP37 SQLite: 998,715,392 bytes; SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`. CP38 SQLite: 53,800,960 bytes; SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`. Both opened read-only with `PRAGMA query_only=ON`.
- Report: `archive/reports/probes/SilverPalace_FField_Payload_Exception_CP48_20261221_144402_70664.txt`; 56,360 bytes; SHA-256 `e44f0ca2fc271498d981d2d6fc6dfc8ed4c2da8714df0577e84c6a4a2f0e3759`; Git blob `98f423527415bbacc652fe7edab7f7d5e01d99c6`.
- Terminal log: `archive/reports/probes/SilverPalace_FField_Payload_Exception_CP48_Terminal_20261221_144402_70664.txt`; Git blob `02cf3d204f337e9e245eda7929d4d13ab017f4a3`.
- Both files were uploaded to main and byte-identical readback passed. Runner post-check: root entries exactly `archive/` and `j.txt`; current `j.txt` blob `764560bad2fc698e137162ce0f6295f567d1f178` unchanged; recursive tree not truncated (436 entries). Preserve this newer user-supplied j.txt; do not restore the earlier blob.
- No core reads, live-process access, IDA access, or game memory writes.

### BoolProperty payload observations (not yet semantic promotions)
- 20,576 canonical BoolProperty rows: no null/zero +0x70 qwords; none has a CP37 registry-target row at +0x70.
- Little-endian byte distributions across +0x70..+0x77: +0x70 is 1 for all 20,576; +0x71 is 0 for all; +0x72 is a one-bit mask (1: 18,198; 2: 636; 4: 448; 8: 352; 16: 280; 32: 246; 64: 224; 128: 192); +0x73 is 255 for 17,068, otherwise equals the corresponding mask (1: 1,130; 2: 636; 4: 448; 8: 352; 16: 280; 32: 246; 64: 224; 128: 192); +0x74..+0x77 are zero for all rows.
- All 96 nested BoolProperty samples have the same bytes `01 00 01 FF 00 00 00 00`; their qword value is present in the canonical population. Exact qword overlap count=96.
- The four-byte pattern is strongly consistent with a BoolProperty storage descriptor analogous to FieldSize / ByteOffset / ByteMask / FieldMask, but those member names are NOT promoted yet. The code check confirmed CP48 decodes the qword little-endian; the displayed qword frequencies and byte distributions are consistent.
- Next validation must group canonical BoolProperty rows by exact owner and Offset_Internal and test mask disjointness/overlap, repeated masks, and field-mask variants. Do not assign member names or CPF bits solely from the byte pattern.

### PropertyCollector exception
- Exact owner: ScriptStruct `PropertyCollector`, address `0x79136B9D0`, Outer package `/Script/UnLua`, no SuperStruct; PropertiesSize candidate=1.
- Exactly 30 child FFields, all Owner tag-1 and owner-matched; chain NULL-terminated. Field classes: 23 StructProperty, 2 EnumProperty, 1 BoolProperty, 2 ObjectProperty, 1 IntProperty, 1 StrProperty.
- All 30 exported names are None and Offset_Internal candidates are zero; max candidate field end=96. All remain retained as an explicit exception; explanation unresolved.
- 27 typed registry refs: 25 at +0x70 and 2 at +0x78. No field was dropped or normalized.

### StructProperty target-size relation
- 30,440 StructProperty +0x70 registry references: 30,425 exact target PropertiesSize equality; 14 exact 8-byte round-ups; 1 OTHER_DIFFERENCE; no missing target/size and no smaller ElementSize cases.
- The 15 exceptions comprise 7 AnimBlueprintGeneratedMutableData targets and 8 UserDefinedStruct targets. The sole non-round-up case is `ST_WaterfallSettings_Material_Sewage`: target PropertiesSize=200, ElementSize candidate=208 (delta +8). Six of the other seven UserDefinedStruct exceptions and all seven generated-mutable exceptions are exact 8-byte round-ups. Keep all 15 explicit; do not generalize a universal alignment rule.

### CP48 conclusion and next action
CP48 completed its requested offline reconciliation but did not validate the overall FProperty layout. It narrowed the next work to (1) BoolProperty mask/offset grouping, (2) target-struct child-field extent analysis for the 15 StructProperty size exceptions, and (3) the still-unexplained PropertyCollector owner/field metadata. Prefer a bounded offline CP49 using the existing CP37/CP38 indexes. Only if the offline checks cannot decide the captured-build layout should a targeted read-only core probe be designed. No broad rescan and no IDA work during item 2.

**Roadmap item 2 remains OPEN; `FPropertyLayoutValidated=NO`. Do not advance to UFunction item 3.**


## CP49 prepared — BoolProperty owner/offset masks and StructProperty child extents (2026-12-21)

Roadmap item 2 — FField/FProperty remains current and OPEN. CP49 is PREPARED_NOT_RUN; it is the next bounded offline audit after CP48. It does not open or mmap the core, access a live process, inspect IDA, or write game memory.

### CP49 artifacts
- Audit source: `archive/source/tools/core_sdk_explorer/ffield_bool_mask_struct_extent_cp49.py`
- Source commit: `923bebdf8b167c20a5d5d726a064bd9aa270f4b2`
- Source Git blob: `5c488a307c1ffb35b48884ac4eb1dfc816d1fd5f`
- One-command runner: `archive/source/tools/core_sdk_explorer/ffield_bool_mask_struct_extent_cp49_runner.py`
- Runner commit: `4aed416fedc0a597a1204192d8d8d1a27b7527b1`
- Runner Git blob: `a1cf7af41c1524ff4e570dc3a77d3e651042637b`
- Guide: `archive/docs/SILVER_PALACE_SDK_FFIELD_BOOL_MASK_STRUCT_EXTENT_CP49.md`
- Guide commit: `8c804b124406564fd44157c5a30fb37a5f5cda2c`
- Guide Git blob: `13b94a133ed5bbbd25b35a4715ce319a4c04237a`
- Source, runner and guide were read back from main with exact content matches. Local py_compile was not performed in this execution environment because it could not resolve raw.githubusercontent.com; the runner performs py_compile and six self-tests on the user's Mac before any audit.

### Scope
1. For all 20,576 canonical BoolProperty rows, decode +0x70..+0x77, group by exact Owner + Offset_Internal candidates, measure duplicate/overlapping/disjoint masks and compare with all 96 nested BoolProperty samples. No member names or CPF bits are promoted.
2. For every unique target type in the 15 non-equal CP48 StructProperty references, enumerate its canonical child fields and calculate maximum candidate Offset_Internal + ElementSize. Compare that extent against target PropertiesSize and report parent reference ElementSize populations.
3. Carry PropertyCollector's 30-field exception forward as unresolved; do not omit or normalize it.

### User command
```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/4aed416fedc0a597a1204192d8d8d1a27b7527b1/archive/source/tools/core_sdk_explorer/ffield_bool_mask_struct_extent_cp49_runner.py -o /tmp/sp_cp49_runner.py && python3 /tmp/sp_cp49_runner.py
```

The runner pins the immutable source Git blob, executes py_compile, self-tests and the offline audit, then archives the full report and terminal log with Git blob and byte-identical readback checks. It requires root exactly archive/ + j.txt, preserves current j.txt blob `764560bad2fc698e137162ce0f6295f567d1f178`, and requires recursive tree truncated=false.

**Status: CP49 PREPARED_NOT_RUN. CP48 is the latest completed probe. `FPropertyLayoutValidated=NO`; item 2 remains OPEN. Do not advance to UFunction item 3.**


## CP49 failed first run and descriptor-width correction (2026-12-21)

The user supplied the first CP49 run output. Preserve it as a normalized chat receipt (not claimed byte-identical to the local terminal file):
- User receipt: `archive/reports/probes/SilverPalace_FField_Bool_Mask_Struct_Extent_CP49_Chat_Receipt_20261221_145920_76211.txt`; Git blob `7d5f3d73328e70f4bd33301750c08283fcd19d72`; 4,117 bytes; readback exact against the submitted transcription.
- Runner terminal log: `archive/reports/probes/SilverPalace_FField_Bool_Mask_Struct_Extent_CP49_Terminal_20261221_145920_76211.txt`; Git blob `1bbf5e5216bf864bc51680c69fc1c4c335284c75`; byte-readback PASS.
- Run tag `20261221_145920_76211`; source blob and GitHub authentication passed; initial repository invariant check passed; py_compile PASS; 6/6 original self-tests PASS.
- Audit exit=1 at `descriptor_valid(bytes(descriptor))`: the caller supplied a 4-byte tuple of descriptor components but the helper required len(data)==8. This is a CP49 code contract bug; it occurs before substantive audit output and is not evidence of invalid CP37/CP38 data.
- No audit report was created. The terminal log itself was successfully uploaded/read back. Runner correctly reported `GITHUB_ARCHIVE_STATUS=FAILED` and `RUNNER_EXIT_STATUS=1`; repository root and j.txt checks remained PASS.

### Corrected CP49 artifacts
- Updated source: `archive/source/tools/core_sdk_explorer/ffield_bool_mask_struct_extent_cp49.py`; commit `eb636c4373003525bc248a65016ef6b368c33283`; blob `5df2188efcfeea6bef1bf86aa36f1d09b7e47d45`.
- Updated runner pinned to that source: `archive/source/tools/core_sdk_explorer/ffield_bool_mask_struct_extent_cp49_runner.py`; commit `be0c8d75dc9a384e55b5ad25a2cc0b67396dd12a`; blob `405b286e09ca710d380f53e4bcc3a32a59554016`.
- Fix: `descriptor_valid` now requires at least four bytes and interprets only the first four descriptor bytes. Added an explicit four-byte descriptor self-test; self-test count is now 7. Corrected source and runner were read back from main with exact content matches.
- Updated guide: `archive/docs/SILVER_PALACE_SDK_FFIELD_BOOL_MASK_STRUCT_EXTENT_CP49.md`; commit `87bd0ce74f922f801997e35ba349d0660caddad2`; blob `eb0dfa7eb21c36bdb1065eec626992dade8001b1`. It documents the failed attempt and correction.
- The corrected source was not run locally in this environment; the corrected runner will perform py_compile and seven self-tests on the user's Mac before the next audit. Do not claim CP49 passed until a real successful run.

**Current status: CP49 CORRECTED_PREPARED_NOT_RUN. CP48 remains the latest completed probe. `FPropertyLayoutValidated=NO`; item 2 remains OPEN.**


## CP49 actual successful run — BoolProperty mask grouping and StructProperty extents (2026-12-21)

CP49 was rerun from the corrected immutable runner by the user. This is the actual successful run; it supersedes the earlier failed attempt and the PREPARED_NOT_RUN state.

### Execution identity and scope
- Run tag: \`20261221_150744_79229\`.
- Corrected audit source commit: \`eb636c4373003525bc248a65016ef6b368c33283\`; Git blob: \`5df2188efcfeea6bef1bf86aa36f1d09b7e47d45\`.
- Corrected runner commit: \`be0c8d75dc9a384e55b5ad25a2cc0b67396dd12a\`; Git blob: \`405b286e09ca710d380f53e4bcc3a32a59554016\`.
- Source \`py_compile=PASS\`; seven self-tests PASS; audit exit=0; runner exit=0.
- Input CP37 SQLite: 998,715,392 bytes; SHA-256 \`20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0\`.
- Input CP38 SQLite: 53,800,960 bytes; SHA-256 \`17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd\`.
- CP37/CP38 manifests and expected table counts passed. Both SQLite DBs were opened read-only with \`PRAGMA query_only=ON\`.
- Scope was strictly offline CP37/CP38 reconciliation: no core reads, live-process access, IDA access, or game-memory writes.

### BoolProperty descriptor and owner/offset grouping
- All 20,576 canonical BoolProperty rows had valid four-byte descriptors; invalid rows=0.
- Exact descriptor combinations:
  - \`(1,0,1,255)\`: 17,068
  - \`(1,0,1,1)\`: 1,130
  - \`(1,0,2,2)\`: 636
  - \`(1,0,4,4)\`: 448
  - \`(1,0,8,8)\`: 352
  - \`(1,0,16,16)\`: 280
  - \`(1,0,32,32)\`: 246
  - \`(1,0,64,64)\`: 224
  - \`(1,0,128,128)\`: 192
- There were 18,230 distinct exact Owner + Offset_Internal candidate groups; 653 groups had multiple BoolProperty fields.
- All 653 multi-field groups had pairwise-disjoint masks: duplicate-mask groups=0, groups with overlap=0, overlapping pairs=0.
- All 96 nested BoolProperty samples had the descriptor \`(1,0,1,255)\`, consistent with the canonical population.
- Interpretation: the descriptor behaves like a one-byte BoolProperty bit/storage descriptor, and the mask values are consistent with bitfield packing at a shared owner/offset. The data strongly supports the four-byte descriptor hypothesis, but CP49 did not prove the exact member names or the semantic distinction represented by the fourth byte. Do not yet promote names such as FieldSize/ByteOffset/ByteMask/FieldMask, and do not infer CPF flag bits from this result.

### StructProperty target child extents
- The 15 CP48 non-equal StructProperty references resolved to 12 unique target types.
- Every target's child fields had candidate offsets and sizes (missing=0), and maximum child-field end exactly equaled its target PropertiesSize candidate (max-end delta=0 for all 12).
- This confirms that the target child-field extents themselves are internally consistent for this exception set. It does not explain why the referencing StructProperty ElementSize is sometimes larger.
- The target \`ST_WaterfallSettings_Material_Sewage\` has PropertiesSize=200 and child max-end=200, while its sole referencing StructProperty ElementSize candidate is 208. Preserve this +8 discrepancy as unresolved; do not normalize it as universal alignment.
- The seven AnimBlueprintGeneratedMutableData targets and eight UserDefinedStruct references remain individually preserved in the CP49 report; their repeated targets account for 12 unique target types.

### Explicit unresolved case and archived outputs
- PropertyCollector remains unresolved: retain its exact 30 fields; do not reinterpret its PropertiesSize=1 or drop/normalize its fields.
- Report: \`archive/reports/probes/SilverPalace_FField_Bool_Mask_Struct_Extent_CP49_20261221_150744_79229.txt\`; 43,842 bytes; SHA-256 \`f74e8fe9bf43996d15a5a8cb6ea4ab5cd59f4a0bd23ea53350a739bbb7ac875d\`; Git blob \`b00693a4be9a24108840cd35285c2d5d5df3313e\`.
- Terminal log: \`archive/reports/probes/SilverPalace_FField_Bool_Mask_Struct_Extent_CP49_Terminal_20261221_150744_79229.txt\`; Git blob \`bcbc8742cc109269bbe90c8a833e24f49bc4040c\`.
- Both files were fetched from main; their blob IDs match the user's successful runner output. The runner reported both byte readbacks PASS and both archive statuses SUCCESS.
- Post-archive invariants: root exactly \`archive/\` + \`j.txt\`; current \`j.txt\` blob \`764560bad2fc698e137162ce0f6295f567d1f178\` unchanged; recursive tree \`truncated=false\` (443 entries in the post-run verification). CP49 report/log add two entries beyond the preceding 441-entry tree.

### Next bounded step
CP50 should use only the already verified CP37/CP38 SQLite inputs to investigate EnumProperty/ByteProperty payloads:
1. Reconcile canonical EnumProperty +0x78 targets with UEnum registry identities, and ByteProperty +0x70 optional UEnum targets (including the 454 NULL cases).
2. Inspect the still-unclassified EnumProperty +0x70 candidate pointer across canonical and materialized nested EnumProperty fields; determine whether it resolves to canonical/nested FField objects, UObjects, or only file-backed/unknown addresses.
3. For nested EnumProperty/ByteProperty records, compare raw +0x70/+0x78 pointer slots and any known target identities with the canonical population.
4. Report ElementSize candidate distributions by resolved underlying-property class where identity is available; retain unresolved pointers for a later targeted read-only core probe if offline evidence cannot resolve them.
No new broad core scan, no IDA work, and no semantic member-name promotion. This CP50 audit must not treat a file-backed pointer as a validated FField. After CP50, decide whether the EnumProperty underlying-property relation requires a small, read-only materialization of only its exact candidate addresses.

**Roadmap item 2 — FField/FProperty remains OPEN. \`FPropertyLayoutValidated=NO\`. UFunction/item 3 is still blocked. CP49 status: OFFLINE_TARGETED_AUDIT_COMPLETE.**


## CP50 prepared — EnumProperty / ByteProperty candidate payload audit (2026-12-21)

Roadmap item 2 — FField/FProperty remains the current OPEN item. CP49 actual run has been completed and archived; CP50 is prepared but has **not** been run. \`FPropertyLayoutValidated=NO\` remains mandatory. This action does not start UFunction item 3.

### CP49 closure evidence relevant to CP50
- Successful CP49 run: \`20261221_150744_79229\`; corrected source commit \`eb636c4373003525bc248a65016ef6b368c33283\`, blob \`5df2188efcfeea6bef1bf86aa36f1d09b7e47d45\`; runner commit \`be0c8d75dc9a384e55b5ad25a2cc0b67396dd12a\`, blob \`405b286e09ca710d380f53e4bcc3a32a59554016\`.
- py_compile PASS, seven self-tests PASS, audit/runner exit 0.
- 20,576/20,576 BoolProperty descriptors valid. Exact Owner + Offset groups: 18,230; multi-field groups: 653; all 653 mask sets pairwise disjoint; overlap groups/pairs=0. All 96 nested BoolProperty descriptors match \`(1,0,1,255)\`.
- 15 StructProperty non-equal references point to 12 unique targets. All 12 targets' maximum child-field end exactly equals target PropertiesSize. This does not explain the separate reference ElementSize=208 vs target PropertiesSize=200 case \`ST_WaterfallSettings_Material_Sewage\`; preserve +8 as unresolved.
- Report: \`archive/reports/probes/SilverPalace_FField_Bool_Mask_Struct_Extent_CP49_20261221_150744_79229.txt\`, SHA-256 \`f74e8fe9bf43996d15a5a8cb6ea4ab5cd59f4a0bd23ea53350a739bbb7ac875d\`, Git blob \`b00693a4be9a24108840cd35285c2d5d5df3313e\`.
- Terminal: \`archive/reports/probes/SilverPalace_FField_Bool_Mask_Struct_Extent_CP49_Terminal_20261221_150744_79229.txt\`, Git blob \`bcbc8742cc109269bbe90c8a833e24f49bc4040c\`. Both files were fetched from main and blob IDs matched the successful user run; runner reported byte readback PASS.

### CP50 source, runner and guide
- Audit source: \`archive/source/tools/core_sdk_explorer/ffield_enum_byte_payload_audit_cp50.py\`
  - Commit: \`d2c17cb8c04d684aebdd25d15b03e3d9e8d7137e\`
  - Blob: \`fb5a6b7e5bf207947cb9b913dc3dd966a18a5e92\`
  - 19,217 UTF-8 bytes; 362 lines.
- One-command runner: \`archive/source/tools/core_sdk_explorer/ffield_enum_byte_payload_audit_cp50_runner.py\`
  - Corrected final commit: \`981595c14e2df7f8547514f13b4a03231fe39be4\`
  - Blob: \`6fd030a41c776dc7fe2cc406911c3afc0fd4e618\`
  - Its immutable source URL and local temporary filename both point to the exact \`ffield_enum_byte_payload_audit_cp50.py\` name. The intermediate initial runner commit \`43c470635fce7c9e1ef824da4832662e64ae5605\` had a source filename mismatch and must not be used.
- Guide: \`archive/docs/SILVER_PALACE_SDK_FFIELD_ENUM_BYTE_PAYLOAD_AUDIT_CP50.md\`
  - Commit: \`d14208f026f945f9190d1513d1f61f3f12ed759c\`
  - Blob: \`1809bb7f8176a50f39f849a72a25d2a18fdf5333\`
- The source, corrected runner and guide were individually fetched back from main. Each exact authored content matched its readback.

### CP50 method and acceptance
1. Pin CP37/CP38 byte sizes, SHA-256, schema manifests, record counts and SQLite integrity; open both SQLite files read-only with \`PRAGMA query_only=ON\`.
2. Reconcile all 4,858 canonical EnumProperty +0x78 candidates with the typed CP37 registry-reference rows and their exact target pointers/classes.
3. Reconcile canonical ByteProperty +0x70 optional enum candidates: 1,614 expected non-null Enum/UserDefinedEnum targets and 454 expected NULL cases.
4. Inspect the +0x70 underlying-property candidate for canonical EnumProperty and +0x70/+0x78 slots for 405 nested EnumProperty and 139 nested ByteProperty records.
5. Classify pointers only when the exact target address exists in the canonical FField index, the CP38 materialized nested FField index, or the exported Reflection type index; optionally retain raw candidate metadata, otherwise mark unresolved. A merely file-backed address is never promoted to FField identity.
6. Tabulate canonical EnumProperty ElementSize candidate distributions by resolved underlying target class where an identity exists. No semantic member names or flags are promoted.

Pinned inputs:
- CP37 SQLite: 998,715,392 bytes; SHA-256 \`20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0\`.
- CP38 SQLite: 53,800,960 bytes; SHA-256 \`17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd\`.
- Upstream CP32 provenance: 15,191,073 bytes; SHA-256 \`a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478\`.

The one-line Terminal command is:

\`\`\`bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/981595c14e2df7f8547514f13b4a03231fe39be4/archive/source/tools/core_sdk_explorer/ffield_enum_byte_payload_audit_cp50_runner.py -o /tmp/sp_cp50_runner.py && python3 /tmp/sp_cp50_runner.py
\`\`\`

The runner pins CP50 source blob \`fb5a6b7e5bf207947cb9b913dc3dd966a18a5e92\`, executes \`py_compile\`, eight self-tests and the audit, then auto-archives the full report and terminal output under \`archive/reports/probes/\`. It verifies Git blob identities, byte readbacks, root exactly \`archive/\` + \`j.txt\`, unchanged \`j.txt\` blob \`764560bad2fc698e137162ce0f6295f567d1f178\`, and recursive \`truncated=false\`.

**CP50 status: PREPARED_NOT_RUN. No user-side py_compile, self-test or audit result is claimed yet.** No core reads, live-process access, IDA access, or game-memory writes are part of CP50.

### Next decision gate
After CP50 runs, inspect whether canonical EnumProperty +0x70 resolves to exact canonical/nested FField identities, exported Reflection types, raw UObjects, or unresolved file-backed pointers. If the offline catalogs do not resolve the addresses, the next action may be a narrowly scoped read-only materialization of only those unique EnumProperty +0x70 candidate addresses using the proven CP15/CP19 FField signature and Owner checks. Do not follow arbitrary pointers or repeat a broad FField scan. Keep the 454 NULL ByteProperty enum references, PropertyCollector's 30 records, all four scalar ambiguities (+0x34/+0x38/+0x40 etc.), link semantics, and StructProperty +8 exception explicit.

**Roadmap item 2 — FField/FProperty remains OPEN. \`FPropertyLayoutValidated=NO\`. UFunction/item 3 is still blocked.**


## CP50 first user run — assistant-authored provenance-check bug (2026-12-21)

- User run tag: `20261221_152607_86268`.
- Scope: offline CP37/CP38 SQLite only. No core read, process access, IDA access, or game-memory write.
- py_compile passed; all 8 original self-tests passed. CP50 audit exited 1 in `verify_manifests()` before property-row queries and before any audit report was emitted.
- Exact failure: `RuntimeError: CP38 upstream provenance mismatch`.
- Root cause confirmed by reading CP38 source and CP37/CP38 source reports: CP38 writes `sdk_nested_manifest.cp37_sha256` from the CP37 compressed reference sidecar SHA-256 `9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673`; CP50 incorrectly compared it with the CP37 SQLite database SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`. These are distinct artifacts, not inconsistent database contents.
- CP37 SQLite pinned identity: 998,715,392 bytes, SHA `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`.
- CP37 sidecar pinned identity: 6,157,162 bytes, SHA `9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673`.
- CP38 source confirms the SQLite manifest fields `cp32_sha256` and `cp37_sha256` are written from input gzip hashes. CP37 docs/report confirm the database has its own separate hash.
- This is a CP50 validation-code bug introduced by the assistant. It is not evidence that the user's SQLite files are corrupt. Because manifest validation stopped the audit, CP50 produced no substantive EnumProperty/ByteProperty findings and no report file.
- Runner correctly archived its terminal log: `archive/reports/probes/SilverPalace_FField_Enum_Byte_Payload_CP50_Terminal_20261221_152607_86268.txt`; Git blob `cb7561306cbb687fe2066c76049e9db5f2530c1b`; archive commit `2523cddcf44755bab226d8ef1c3071887fa1119c`; byte readback PASS. The runner's archived log ends before its own final archive-status lines; therefore the full pasted console output was also preserved as a separate normalized transcription (not claimed byte-identical): `archive/reports/probes/SilverPalace_FField_Enum_Byte_Payload_CP50_Chat_Receipt_20261221_152607_86268.txt`.
- First-run repository invariants passed: root exactly `archive/` + `j.txt`; j.txt blob `764560bad2fc698e137162ce0f6295f567d1f178`; recursive tree not truncated. The final post-log tree contained 447 entries.

### CP50 correction

- Corrected source now distinguishes `CP37_SQLITE_SHA256` from `CP37_SIDECAR_SHA256`, checks each at the correct layer, reports a specific CP38 sidecar provenance mismatch, and adds a ninth self-test enforcing the distinct identities.
- Corrected source commit `1524d15668746495b40ba9a6ccb1f28ab05536c8`, blob `5186849c13063104b323bce079a20bfce95aeb85`.
- Corrected runner commit `47240c1c9e7507128844e936bb9d8730c6f87903`, blob `df3c126ca1b954ffa2da1ba3404c525c33bafac6`; it pins the corrected immutable source.
- Guide updated; exact rerun command points to the immutable corrected runner revision.

**CP50 status: CORRECTED_PREPARED_NOT_RUN.** The corrected source/runner have not yet been executed on the user's Mac. Item 2 remains OPEN, `FPropertyLayoutValidated=NO`. Do not advance to UFunction/item 3.


## CP50 second user run and expanded code review (2026-12-21)

### Second user run — `sqlite3.Row.get` failure

- User run tag: `20261221_153336_88946`.
- CP50 source/runner from the prior correction were fetched successfully by the user's Mac; repository invariants passed; source `py_compile=PASS`; all 9 then-current self-tests passed.
- Audit exited 1 in `verify_manifests()` with `AttributeError: 'sqlite3.Row' object has no attribute 'get'` at the CP38 sidecar-provenance diagnostic f-string. Python eagerly evaluates the f-string before calling `require()`; therefore `.get()` failed even when the SHA comparison itself was true.
- This was another assistant-authored implementation defect, not invalid user databases. The audit stopped before any data-row queries and produced no CP50 report. Scope remained offline CP37/CP38 SQLite; no core read, process access, IDA access, or game-memory write.
- Complete user console output is preserved as a normalized (not byte-identical) receipt: `archive/reports/probes/SilverPalace_FField_Enum_Byte_Payload_CP50_Chat_Receipt_20261221_153336_88946.txt`; Git blob `ee71cfe3e01c22bc7bba62e18c1548e18a97ee28`.
- Runner terminal log: `archive/reports/probes/SilverPalace_FField_Enum_Byte_Payload_CP50_Terminal_20261221_153336_88946.txt`; Git blob `2a02f97fd8380e62c9ff4a94bed3fcb41aad919f`; runner reported byte readback PASS. No separate audit report was emitted.

### Second correction and additional latent bug found by review

- Added `require_manifest_value(row, key, expected, label)` using `row[key]` and routed CP38 `cp37_sha256` validation through it.
- Added real in-memory SQLite self-tests using `sqlite3.Row` for both matching and mismatching provenance paths; mismatch must raise the intended `RuntimeError` containing the actual value, never `AttributeError`.
- Manual review of the next audit stage found another latent bug before the next user run: `sizes_by_class` was created as a flat `Counter` but later indexed as a nested class→size counter. Changed it to `collections.defaultdict(collections.Counter)`.
- Fixed the nested EnumProperty size summary: CP38 nested rows do not contain `element_size_candidate`, so they must not generate a fabricated `"None"` size bucket.
- Added synthetic summarize regression tests for canonical ElementSize-by-target-class aggregation and nested rows without ElementSize. CP50 self-tests now report 12 cases.

### Current immutable artifacts

- Corrected audit source: `archive/source/tools/core_sdk_explorer/ffield_enum_byte_payload_audit_cp50.py`
  - Commit: `70225d86d0fe2876008348e0733e7e4fd1f7c974`
  - Git blob: `72cbbaa7009077c8657b34c3cfa344f6e69a4fdb`
- Corrected one-command runner: `archive/source/tools/core_sdk_explorer/ffield_enum_byte_payload_audit_cp50_runner.py`
  - Commit: `e9ac0e6aacfbdca6ab060a7237fbfd9b6f1d0310`
  - Git blob: `9e5ae49256d0e411029d1bb80687a52b543b3614`
  - Runner pins exactly the source commit/blob above.

### Synthetic validation performed in the assistant environment

- `sqlite3.Row` helper test: matching provenance and mismatching diagnostic PASS (9 ms).
- Synthetic CP37/CP38 SQLite `verify_manifests()` exercise using the required row counts: correct provenance PASS; deliberately incorrect provenance rejected with the intended diagnostic PASS (386 ms).
- Synthetic `summarize()` tests: canonical ElementSize-by-target-class PASS; nested EnumProperty without an ElementSize field produces no invented bucket PASS (4 ms).
- These checks exercise copied/isolated logic with real in-memory SQLite row objects. They do NOT constitute a run of the full CP50 source against the user's actual two databases. The assistant container could not resolve `raw.githubusercontent.com` (curl exit 6), so no local full-source `py_compile` or full audit is claimed. The runner will perform `py_compile`, all 12 self-tests and the actual audit on the user's Mac.
- Runner pin, source/runner/guide readbacks, current main, root, unchanged `j.txt`, and recursive non-truncated tree were checked after publication. At the last verification: root exactly `archive/` + `j.txt`; `j.txt` blob `764560bad2fc698e137162ce0f6295f567d1f178`; tree count 450; `truncated=false`.

Use only the latest runner revision:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/e9ac0e6aacfbdca6ab060a7237fbfd9b6f1d0310/archive/source/tools/core_sdk_explorer/ffield_enum_byte_payload_audit_cp50_runner.py -o /tmp/sp_cp50_runner.py && python3 /tmp/sp_cp50_runner.py
```

**CP50 status: SECOND_CORRECTION_PREPARED_NOT_RUN.** The actual EnumProperty/ByteProperty audit has not completed. Roadmap item 2 remains OPEN; `FPropertyLayoutValidated=NO`. Do not advance to UFunction/item 3.

### Timing accountability

Starting with this run, record the assistant work-cycle start and end timestamps and the start/end/duration of each meaningful tool or repository action. Record parallel operations as a timed batch with each sub-call's duration. Distinguish tool execution from reasoning/wait gaps; if a gap was not independently timed, label it unmeasured rather than inventing an activity or duration. Present the timestamps in Europe/Brussels local time and retain UTC source timestamps where available.


## CP50 successful user run — EnumProperty / ByteProperty candidate audit (2026-12-21)

This entry supersedes the earlier `SECOND_CORRECTION_PREPARED_NOT_RUN` status. CP50 has now completed successfully on the user's Mac.

### Execution identity and scope

- User run tag: `20261221_155149_95831`.
- Source commit/blob: `70225d86d0fe2876008348e0733e7e4fd1f7c974` / `72cbbaa7009077c8657b34c3cfa344f6e69a4fdb`.
- Runner commit/blob: `e9ac0e6aacfbdca6ab060a7237fbfd9b6f1d0310` / `9e5ae49256d0e411029d1bb80687a52b543b3614`.
- `py_compile=PASS`; all 12 self-tests PASS; audit exit 0; runner exit 0; `GITHUB_ARCHIVE_STATUS=SUCCESS`.
- Input CP37 SQLite: 998,715,392 bytes; SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`.
- Input CP38 SQLite: 53,800,960 bytes; SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`.
- CP37/CP38 counts matched: 40,639 SDK types; 132,274 canonical fields; 234,149 property references; 10,784 nested FFields; 10,784 nested relations.
- Both SQLite inputs were opened read-only with `PRAGMA query_only=ON`. No core read, process access, IDA access, or game-memory write.

### Findings

- Canonical EnumProperty: 4,858 rows. All 4,858 +0x78 pointers reconcile exactly with CP37 registry-reference rows; target class is Enum; all are retained as `UOBJECT_REGISTRY_STUB_ONLY`; mismatches=0.
- Canonical ByteProperty: 2,068 rows. At +0x70, 1,614 non-NULL optional enum references (1,565 Enum, 49 UserDefinedEnum) reconcile exactly with CP37 references; 454 NULL cases are preserved; mismatches=0.
- Nested EnumProperty: 405 rows. +0x78 raw target metadata identifies Enum targets and names; identity class remains `RAW_CANDIDATE_METADATA`, not an exact indexed UObject identity.
- Nested ByteProperty: 139 rows. +0x70 has 45 file-backed non-NULL raw Enum target candidates and 94 NULLs; no semantic promotion.
- Nested EnumProperty +0x70: all 405 pointers are FILE_BACKED, but none match the CP32 canonical FField index, CP38 nested FField index, or exported Reflection type index. There are exactly 405 unique unresolved target addresses, one per source row. File-backed status alone does not establish FField identity.
- Canonical EnumProperty +0x70: all 4,858 source metadata records lack a `candidate_pointer_targets` slot entry (`missing_slot=4858`). This means CP50 did not have that slot in its offline metadata; it does NOT establish a NULL qword or absence of an underlying-property pointer. Consequently the reported zero numeric-class matches for canonical EnumProperty +0x70 is not a meaningful negative finding.
- The +0x78 EnumProperty ElementSize distribution does not classify the +0x70 underlying-property candidate. Do not infer the underlying numeric class from that distribution.
- No FField member names or flags were promoted. `FPropertyLayoutValidated=NO` remains.

### Archived artifacts and repository verification

- Report: `archive/reports/probes/SilverPalace_FField_Enum_Byte_Payload_CP50_20261221_155149_95831.txt`; 29,863 bytes; SHA-256 `3cfd596912fd3f7f00c583c8fa5b6f4e0b5e300316ad5452f7c4b893b1e4f9d4`; Git blob `b6e8f99d20cd884246977f2bdf4ed45bbb36bd6d`; byte readback PASS.
- Terminal log: `archive/reports/probes/SilverPalace_FField_Enum_Byte_Payload_CP50_Terminal_20261221_155149_95831.txt`; Git blob `c2a9289dfaed3fff882dbdb74119e38c5d670cb2`; byte readback PASS.
- User-supplied finalization tail: `archive/reports/probes/SilverPalace_FField_Enum_Byte_Payload_CP50_Finalization_Receipt_20261221_155149_95831.txt`.
- At the user runner's post-archive check: root exactly `archive/` + `j.txt`; j.txt blob `764560bad2fc698e137162ce0f6295f567d1f178`; tree 452 entries; `truncated=false`.
- Subsequent documentation/readback commits may advance the current tree count; each final check records the actual head and tree count rather than relying on the runner's earlier snapshot.

### Next bounded step — CP51 design gate

Prepare a targeted read-only materialization of the EnumProperty +0x70 relation, without broad scanning:
1. Use only the 4,858 canonical EnumProperty source addresses from CP32/CP37 and 405 nested EnumProperty source addresses from CP38.
2. Read exactly qword +0x70 from each known source FField in the existing core. For nested fields, compare direct core reads with CP38's saved raw pointer.
3. For each distinct non-NULL candidate target address, reuse CP15/CP19 FField header/class/name validation. Capture vtable, class descriptor, FName, raw Owner tag/pointer and source relation.
4. Classify Owner from actual bytes; allow parent-FField owner (tag 0), UObject owner (tag 1), other FField, NULL, or unresolved. Do not assume the target must be owned by its source.
5. Do not follow any secondary pointers or target child pointers.
6. Keep existing core mmap read-only. No new capture, live process, IDA, or game writes.
7. Preserve every source and every null, unmapped, UOBJECT, invalid signature, incomplete descriptor and Owner mismatch case.

The purpose is to determine whether the 405 nested file-backed pointers are true numeric FFields and to recover canonical EnumProperty +0x70 values that CP37 metadata did not include. Promote no member name or semantic relation until the full populations reconcile.

**CP50: COMPLETE for its stated offline scope. Roadmap item 2 — FField/FProperty remains OPEN. UFunction/item 3 is still blocked.**


## CP51 prepared — targeted EnumProperty +0x70 materialization (2026-12-21)

CP50 is complete for its stated offline catalog-reconciliation scope. CP51 now implements the next targeted check from the previous CP50 decision gate. **CP51 is PREPARED_NOT_RUN: no actual core read, CP51 self-test, compile, or Mac audit result is claimed yet.** Roadmap item 2 remains OPEN; `FPropertyLayoutValidated=NO`; do not start UFunction/item 3.

Historical status note: this PREPARED_NOT_RUN section records the state before the user's successful CP51 execution. It is superseded by the later `## Actual user run — CP51 COMPLETE` section below; retain it as history.

### Exact scope and method

- Source populations are pinned by the validated CP37/CP38 SQLite catalogs: 4,858 canonical EnumProperty rows and 405 nested EnumProperty rows.
- CP51 opens both SQLite databases with `mode=ro` and `PRAGMA query_only=ON`, verifies exact file sizes, SHA-256, schema/provenance manifests, expected table counts and SQLite integrity.
- It reuses CP15 core initialization and the existing `~/sp.multikey.core` read-only mmap. CP15 rechecks the embedded UObject array and FName pool against the captured-build controls.
- For each known source address, CP51 reads only the qword at +0x70. It preserves NULL and failed-read cases; compares nested values with the saved CP38 `pointer_slots_raw` slot; and records/reconciles any canonical CP37 +0x70 metadata slot that is present.
- It deduplicates non-NULL targets and validates each distinct target once. It first classifies exact canonical FField, nested FField, exported Reflection type, and UObject registry identities. Otherwise it reuses CP19.candidate_field and CP15.read_field to inspect the FField header, vtable, FFieldClass descriptor/name, FName and Owner.
- Owner is classified from the actual raw/tagged pointer: exact referencing parent, another EnumProperty source, another canonical/nested FField, UObject, NULL or unresolved. It is not assumed to be the source field.
- It does not scan for unknown addresses, follow Next/ChildProperties or secondary payload pointers, create a new core, attach to a live process, access IDA or write game memory. No member name, flags or property semantics are promoted.

### Immutable CP51 artifacts

- Source: `archive/source/tools/core_sdk_explorer/ffield_enumproperty_underlying_pointer_materialization_cp51.py`
  - commit `d545785e53bee661e28f3fce531d13192767a689`
  - Git blob `49d49a3dc221d96c4b2b3728cc01dc5267a8a8f5`
- Runner: `archive/source/tools/core_sdk_explorer/ffield_enumproperty_underlying_pointer_materialization_cp51_runner.py`
  - commit `92a417d6497074dbcd8aee00d43f98e2fcd12ef9`
  - Git blob `d094e77484b5887e2c1ca081483f8813b9b0f1b1`
- Guide: `archive/docs/SILVER_PALACE_SDK_ENUMPROPERTY_UNDERLYING_CP51.md`
  - Git blob `ee405e31b6e0660489f1707e9455e655e490f3bc`
- Seven helper modules are pinned to immutable commit `042a1095a7868a31bf49ca9e11f3f27646203dfc`; their exact Git blob IDs are listed in the CP51 guide and are rechecked by the runner.

### Runner behavior and execution state

The one-command runner checks the existing GitHub CLI authentication and repository invariants, downloads CP51 plus all seven pinned dependencies, verifies their Git blob hashes, compiles all eight Python files, runs 13 CP51 self-tests, then runs the targeted audit. It automatically uploads the report, terminal log and finalization receipt to `archive/reports/probes/`, verifies Git blob hashes and byte-for-byte readbacks, and rechecks the root layout, unchanged `j.txt`, and non-truncated recursive tree.

The assistant environment did not execute CP51 against the user's local core or SQLite databases. The runner is responsible for doing the actual compile/self-tests/audit on the user's Mac. Do not mark the source or audit as tested until the user supplies a successful runner result.

Use only this immutable runner command:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/92a417d6497074dbcd8aee00d43f98e2fcd12ef9/archive/source/tools/core_sdk_explorer/ffield_enumproperty_underlying_pointer_materialization_cp51_runner.py -o /tmp/sp_cp51_runner.py && python3 /tmp/sp_cp51_runner.py
```

After the result, preserve the complete terminal output, review every source/target/read/Owner classification, update this worklog and Issue #1, and verify repository invariants. Even a successful CP51 audit is not by itself stage-2 acceptance: the full FField/FProperty layout reconciliation remains required and `FPropertyLayoutValidated=NO`.


## Actual user run — CP51 COMPLETE (2026-12-21)

### Execution identity
- Run tag: `20261221_164510_14961`.
- Tested source commit/blob: `d545785e53bee661e28f3fce531d13192767a689` / `49d49a3dc221d96c4b2b3728cc01dc5267a8a8f5`.
- Executed runner commit/blob: `92a417d6497074dbcd8aee00d43f98e2fcd12ef9` / `d094e77484b5887e2c1ca081483f8813b9b0f1b1`.
- Subsequent runner receipt-label correction: commit `911513a0869e9a62f4a4227a1577d4c7c071e136`, blob `1df87ca3fc6198af4509c0df46ecd61244755ef7`; not rerun, no audit logic change.
- `py_compile=PASS` for all 8 files; 13/13 self-tests PASS; audit exit=0; runner exit=0; final archive status SUCCESS.
- CP37/CP38 manifests, schema, table counts and SQLite integrity passed; both databases read-only/query-only.
- Existing core only, read-only mmap. Core requests=91,832; successes=91,832; failures=0; bytes returned=4,523,107. No new capture, process attach, live read, IDA access, game write or core modification.

### Findings
- Exact source coverage: 4,858 canonical CP37 EnumProperty rows + 405 nested CP38 EnumProperty rows = 5,263.
- Source qword +0x70 read status: OK for 5,263/5,263; NULL=0; read failures=0; every target FILE_BACKED.
- Canonical CP37 metadata still lacks a saved +0x70 slot for all 4,858 records; CP51 recovered those qwords directly from the existing core.
- Nested CP38 +0x70 saved-pointer comparison: 405 MATCH; 0 mismatch.
- Unique non-null targets: 5,263; every one referenced by one source only.
- Target header validation: 5,263/5,263 `F_FIELD_HEADER_AND_NAMES_VALIDATED`; vtable and FFieldClass pointers FILE_BACKED; class/name decoders status OK.
- Target FName: `UnderlyingType` for all 5,263.
- Owner: tag 0 for 5,263/5,263; Owner pointer exactly matched the referencing EnumProperty source address; mismatches=0.
- Target Next raw value was NULL for 5,263/5,263 and was not followed.
- Target FFieldClass distribution:

| FFieldClass | Canonical | Nested | Total |
|---|---:|---:|---:|
| ByteProperty | 4,586 | 371 | 4,957 |
| IntProperty | 190 | 11 | 201 |
| Int8Property | 17 | 0 | 17 |
| Int64Property | 1 | 0 | 1 |
| UInt16Property | 11 | 2 | 13 |
| UInt32Property | 53 | 21 | 74 |
| Total | 4,858 | 405 | 5,263 |

- Supported build-specific relation: EnumProperty +0x70 points to its owned child FField named `UnderlyingType`; target class is one of the numeric types above. Do not infer a C++ member spelling from this alone.
- Raw flags retained only: 0x00000001=538, 0x00000040=2, 0x00000045=4,723; no bit names promoted.
- Six vtables and six FFieldClass descriptors observed; these remain captured-build observations.

### Archived evidence
- Report: `archive/reports/probes/SilverPalace_FField_EnumProperty_Underlying_CP51_20261221_164510_14961.txt`; 9,038,088 bytes; SHA-256 `698dc54d38139ac83b14a2a4a15fade8fae77c6981cd422085c953558e920e8b`; blob `879d1306c0cd63aaecd25979bcd56c4958c2902b`; byte readback VERIFIED.
- Terminal log: `archive/reports/probes/SilverPalace_FField_EnumProperty_Underlying_CP51_Terminal_20261221_164510_14961.txt`; blob `c62dfec21a0870a802f08c5b658cb6a07727b998`; byte readback VERIFIED.
- Finalization receipt: `archive/reports/probes/SilverPalace_FField_EnumProperty_Underlying_CP51_Finalization_20261221_164510_14961.txt`; blob `ed87c184900d622cf2e4d28e18cbd01b08532da6`; readback VERIFIED. Its pre-self-upload status field says IN_PROGRESS; subsequent runner terminal output confirms final GITHUB_ARCHIVE_STATUS=SUCCESS and receipt readback VERIFIED.
- User chat output normalized as a receipt with username redacted: `archive/reports/probes/SilverPalace_FField_EnumProperty_Underlying_CP51_Chat_Receipt_20261221_164510_14961.txt`; blob `01a0cfa61627f59c3d1acdf1153f726a184a00ae`.
- Root remained exactly archive/ + j.txt; j.txt blob `764560bad2fc698e137162ce0f6295f567d1f178` unchanged; recursive tree was non-truncated, 459 entries in final runner output.

### Next step
CP51 closes the EnumProperty underlying-property relation. It does not complete item 2. Next bounded investigation should resolve the identity of nested EnumProperty +0x78 enum targets and nested ByteProperty +0x70 enum candidates against the exact UObject registry, using only existing CP38 nested field source addresses and the existing core/registry. Then return to PropertyCollector, scalar slots, BoolProperty member semantics, StructProperty +8 size difference and remaining subclass payload coverage. Keep `FPropertyLayoutValidated=NO`; no UFunction transition.


## CP52 prepared — nested EnumProperty / ByteProperty UEnum identity validation (2026-12-21)

CP51 completed the EnumProperty +0x70 underlying-property relation. CP52 is the next bounded probe within stage 2. **CP52 status: PREPARED_NOT_RUN.** The source and runner are committed, but no compile, self-test, core read or user-Mac audit result is claimed yet. `FPropertyLayoutValidated=NO`; UFunction/item 3 remains blocked.

### Scope and method

Use only the 544 already-materialized CP38 nested FField rows:
- 405 nested EnumProperty sources; read exactly qword +0x78 (enum reference).
- 139 nested ByteProperty sources; read exactly qword +0x70 (optional enum reference), preserving 45 previously observed non-null candidates and 94 NULLs.

For each source row, CP52 reads exactly one qword from that known source address in the existing core and compares the direct value with CP38's saved `pointer_slots_raw` address/status. For each non-null value, it checks the exact address against the existing UObject registry and compares the saved CP38 UObject metadata (`name`, class type, class name, outer name, registry index) with the registry identity. It does not read the target UObject's memory or follow any secondary pointer.

Expected positive result:
- 405/405 nested EnumProperty +0x78 values are exact UObjects with class type Enum, saved pointer and metadata match CP38.
- 45/45 non-null nested ByteProperty +0x70 values are exact UObjects with class type Enum and saved metadata matches CP38.
- 94/94 nested ByteProperty +0x70 NULL values remain NULL and match CP38.

Every mismatch, wrong UObject class, file-backed unresolved address, failed source read or missing saved identity is retained per row. No general memory scan, new core capture, live process, IDA or game write.

### Immutable artifacts and runner

- Source: `archive/source/tools/core_sdk_explorer/nested_enum_byte_uobject_reference_validation_cp52.py`
  - commit `0a0969335db92516ec64675dbcd58cb5808319be`
  - Git blob `cea619967c0e5f69894d8896ae304ef9d1fb2656`
  - 19 self-test cases.
- Runner: `archive/source/tools/core_sdk_explorer/nested_enum_byte_uobject_reference_validation_cp52_runner.py`
  - commit `26aa99d79dba1b518a5e209e3410928b85589274`
  - Git blob `eb7af5c56c5fce5940fd59ce0f352588896080b1`
- Guide: `archive/docs/SILVER_PALACE_SDK_NESTED_ENUM_BYTE_UOBJECT_CP52.md`
  - latest Git blob `6b798fa271586a44a0aa488575d94f9cc4856762`
  - latest guide formatting correction commit `7708feb0a2e974a4e2b19582cfe8c78fb6c871d3`.
- Six helper modules are pinned to immutable commit `042a1095a7868a31bf49ca9e11f3f27646203dfc`; their exact blob hashes are listed in the CP52 guide and verified by the runner.

The runner checks GitHub auth and repository invariants, downloads CP52 and all six dependencies, verifies Git blob hashes, compiles all seven Python files, runs 19 self-tests, executes the targeted audit, then archives report, terminal log and finalization receipt under `archive/reports/probes/` with Git blob/byte readback and root/j/tree checks. Probe and archive statuses remain separate. This runner has not yet been executed by the user.

Use only this immutable one-command runner:

\`\`\`bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/26aa99d79dba1b518a5e209e3410928b85589274/archive/source/tools/core_sdk_explorer/nested_enum_byte_uobject_reference_validation_cp52_runner.py -o /tmp/sp_cp52_runner.py && python3 /tmp/sp_cp52_runner.py
\`\`\`

After the user's run, preserve the complete terminal output, inspect both identity validation flags and every source/target row, update this worklog and Issue #1, and verify repository invariants. Even a successful CP52 run closes only nested UEnum reference identity; it does not accept all of stage 2. Keep `FPropertyLayoutValidated=NO`.



## CP52 actual user run — nested EnumProperty / ByteProperty UEnum identity COMPLETE (2026-12-21)

This entry supersedes the earlier **PREPARED_NOT_RUN** state above. The user executed the immutable CP52 runner on macOS and supplied the complete terminal output.

### Execution identity and scope

- Run tag: `20261221_171950_28107`.
- Source commit/blob: `0a0969335db92516ec64675dbcd58cb5808319be` / `cea619967c0e5f69894d8896ae304ef9d1fb2656`.
- Runner commit/blob: `26aa99d79dba1b518a5e209e3410928b85589274` / `eb7af5c56c5fce5940fd59ce0f352588896080b1`.
- Six pinned helper modules downloaded with their expected Git blob IDs verified.
- All 7 Python files passed `py_compile`; 19/19 self-tests passed; audit exit=0; runner exit=0; final `GITHUB_ARCHIVE_STATUS=SUCCESS`.
- Existing `~/sp.multikey.core` only, read-only mmap. The audit read exactly one configured qword from each of 544 known CP38 nested FField sources. It did not read target UObject memory or follow secondary pointers.
- `NO_NEW_CORE_CAPTURE=YES`; `LIVE_PROCESS=NO`; `IDA_ACCESS=NO`; `GAME_MEMORY_WRITE=NO`.

### Findings — all 544 source rows reconcile

Source qword read and saved CP38 slot comparison:

| Population / slot | Sources | Read OK | Non-null UEnum | NULL | Saved-slot match |
|---|---:|---:|---:|---:|---:|
| Nested EnumProperty +0x78 | 405 | 405 | 405 | 0 | 405 |
| Nested ByteProperty +0x70 | 139 | 139 | 45 | 94 | 139 |
| **Total** | **544** | **544** | **450** | **94** | **544** |

- Report identity counts: `UENUM_REGISTRY=450`, `NULL=94`.
- All 450 non-null targets have UObject class type `Enum`.
- Saved CP38 UObject identity comparisons: `MATCH=450`; the compared identity includes VA, name, class type, class name, outer name and registry index.
- Both explicit gates passed:
  - `NESTED_ENUMPROPERTY_PLUS_0x78_UENUM_IDENTITY_VALIDATED=YES`
  - `NESTED_BYTEPROPERTY_PLUS_0x70_UENUM_IDENTITY_VALIDATED=YES`
- The report contains 167 unique non-null target VAs shared by the 450 source references.
- Independent row-level reconciliation of the archived report parsed all 544 `SOURCE_ROW` records: source reads=544 OK; saved raw slots=544 exact; EnumProperty=405/405 registry identity and saved identity matches; ByteProperty=45/45 non-null registry identity and saved identity matches plus 94/94 NULL; all 450 target class types are `Enum`; **mismatches=0**.
- This validates the captured-build nested relations: nested EnumProperty +0x78 and the non-null nested ByteProperty +0x70 each reference an exact UObject-registry Enum. The 94 null ByteProperty slots remain null. This does not establish a generic C++ member spelling or complete all FProperty subclass layouts.

### Archived evidence

- Exact report: `archive/reports/probes/SilverPalace_Nested_Enum_Byte_UObject_References_CP52_20261221_171950_28107.txt`; 477,717 bytes; SHA-256 `cd24fba0f7dd2580e051c7f336bedcdbd023e52328f677748656851afabdc355`; blob `d6395170e386dcc1ae98bafaaf6dd48243cf66de`; readback VERIFIED.
- Exact Terminal log: `archive/reports/probes/SilverPalace_Nested_Enum_Byte_UObject_References_CP52_Terminal_20261221_171950_28107.txt`; 8,490 bytes; SHA-256 `0fab7daabcb1760efdaa570352766c051944d781b98948b495e36fc721047a11`; blob `2de06dd450de6f79ae05880d4a7581459dd1b711`; readback VERIFIED.
- Finalization receipt: `archive/reports/probes/SilverPalace_Nested_Enum_Byte_UObject_References_CP52_Finalization_20261221_171950_28107.txt`; 1,314 bytes; blob `bcf7577792955b68e39c75f8958422e0722597d0`; readback VERIFIED. Its embedded archive status predates its self-upload; the separately archived terminal log proves final `GITHUB_ARCHIVE_STATUS=SUCCESS` and receipt readback VERIFIED.
- User-pasted terminal result normalized as a chat receipt (not byte-identical to the terminal session): `archive/reports/probes/SilverPalace_Nested_Enum_Byte_UObject_References_CP52_Chat_Receipt_20261221_171950_28107.txt`; 3,660 bytes; blob `4a632039836a97e22597017a799feb7400547d88`; readback verified. Local shell username/home-path details were omitted.
- Runner preflight and final checks: root exactly `archive/` + `j.txt`; `j.txt` blob `764560bad2fc698e137162ce0f6295f567d1f178` unchanged; final recursive tree 466 entries, `truncated=false`. After adding the chat receipt, the assistant rechecked main: root still exactly `archive/` + `j.txt`; j.txt blob unchanged; recursive tree 467 entries, `truncated=false`.

### Item-2 state and next bounded work

CP52 closes the nested enum-reference identity question only. **Roadmap item 2 — FField/FProperty remains OPEN; `FPropertyLayoutValidated=NO`. UFunction/item 3 is still blocked.** No IDA work is authorized during stage 2.

Do not repeat the already completed CP49 BoolProperty owner/offset mask grouping, CP49 StructProperty child-extent analysis, CP50 canonical EnumProperty/ByteProperty reconciliation, CP51 EnumProperty +0x70 underlying-FField materialization, or CP52 nested UEnum identity scan.

Next bounded task: return to the still-open PropertyCollector and scalar-layout uncertainties using existing CP32/CP37/CP38 data first. Keep explicit:
1. PropertyCollector's 30 child fields (23 StructProperty, 2 EnumProperty, 1 BoolProperty, 2 ObjectProperty, 1 IntProperty, 1 StrProperty), all exported names null and Offset_Internal candidates zero; its PropertiesSize candidate is 1 while max candidate field end is 96. Do not discard these fields or fold them into ordinary UStruct bounds.
2. +0x34 and +0x40 remain zero across 132,274 canonical and 10,784 nested FFields; their meaning remains unknown.
3. +0x38 remains raw flags with no promoted CPF bit names.
4. +0x44 remains an Offset_Internal candidate; preserve the PropertyCollector exception.
5. The StructProperty +8 discrepancy for `ST_WaterfallSettings_Material_Sewage` (target PropertiesSize/child max-end 200, referencing ElementSize candidate 208) remains unresolved; do not generalize alignment.
6. Remaining per-class payload coverage for Object/Class/Interface/Weak/Soft/Lazy, Array/Map/Set/Optional, delegates and FieldPath still needs an evidence-based matrix.

Begin CP53 with a bounded offline-first residual coverage/reconciliation pass over the already archived CP32/CP37/CP38 indexes and relevant reports. Its output should identify which exact per-class slots and semantic questions remain genuinely unclassified, distinguish known exact UObject/FField relations from file-backed candidates, and isolate PropertyCollector without rerunning the broad census. Only after reviewing that matrix should any new core read be proposed, and then only for finite known source addresses. Do not infer generic Unreal member names or flags from zeroes or offsets by analogy.



## CP53 prepared — offline residual FField/FProperty coverage audit (2026-12-21)

Status: **PREPARED_NOT_RUN**. This is the next bounded stage-2 action after the completed CP52 nested UEnum identity validation. No real audit has yet been run against the user's CP37/CP38 SQLite files. FPropertyLayoutValidated=NO; UFunction/item 3 is blocked.

### Scope and method

CP53 is offline-first and opens only the existing CP37 and CP38 SQLite indexes read-only with PRAGMA query_only=ON. It checks input sizes/SHA-256, schema versions, provenance hashes and exact table counts. It does not open the core, use a live process, access IDA or write game memory.

The audit is intentionally broader than a repeat of PropertyCollector's old report:
1. Reconcile all 234,149 CP37 typed-reference rows against the source field's raw qword, saved candidate-target row, exact target identity/class, export status and validation status. Expected totals: 163,847 PROPERTY_LINK_CANDIDATE, 59,518 REGISTRY_TYPE_REFERENCE, 10,784 NESTED_FFIELD_CHILD.
2. Reconstruct expected per-class/per-slot counts for link, registry and nested relations, including null/non-null cases and class allowlists.
3. Reconcile all 10,784 CP38 nested parent/slot/child rows against the canonical source pointer, exact child row, child class/name, Owner tag 0 and parent Owner reference. Preserve the existing Map name-rule mismatch distribution (Map +0x70: 1,683 matches; +0x78: 7 matches).
4. Reconstruct PropertyCollector (0x79136B9D0) from ChildProperties.head by following sdk_field.next_field_ref; detect cycles, missing/out-of-owner addresses and incomplete sets. Preserve all 30 fields and all 27 typed references.
5. Produce per-class scalar candidate matrices for +0x30/+0x34/+0x38/+0x40/+0x44; require the canonical and nested +0x34/+0x40 populations to remain all-zero without assigning meanings.
6. Enumerate nonzero raw qwords without a typed relation separately as opaque raw values, not assumed pointers.
7. Recompute the owner-size bounds profile and retain the PropertyCollector exception.

The expected PropertyCollector profile is 30 children (23 StructProperty, 2 EnumProperty, 1 BoolProperty, 2 ObjectProperty, 1 IntProperty, 1 StrProperty); null-terminated Next chain; all names None; all +0x44 offset candidates zero; max candidate field end 96; PropertiesSize candidate 1; typed references: 25 at +0x70 and 2 at +0x78. CP47's prior owner-bounds profile is 12,845 PASS, 1 FAIL (PropertyCollector), 19,880 NO_SIZE.

A consistency failure writes its report and causes a nonzero runner result; the runner still attempts to archive report and terminal log. CP53_STATUS=OFFLINE_RESIDUAL_COVERAGE_COMPLETE is emitted only when all pinned checks pass. No semantics or generic C++ names are promoted.

### Immutable source and runner

All source modules are pinned to commit 2fc52e4d643bb629668cc76753355499ef83d3fb:
- ffield_residual_coverage_audit_cp53_schema.py blob db7ee31c48ec6a411f41c7195a20e0abfd8f1882.
- ffield_residual_coverage_audit_cp53_checks.py blob f57faa2a907d365414f8512784c4969ce85b034f.
- ffield_residual_coverage_audit_cp53.py blob cd1e5e9582e73bec3e6a2a458ea4df9a32945813.

Runner commit/blob: 7576b4635575f5c7b42e3389c772a57d48500bd6 / b63d0c8651a010399e59bbdca256d2a1a921fc89.
Guide: archive/docs/SILVER_PALACE_SDK_FFIELD_RESIDUAL_COVERAGE_CP53.md, blob 846e5336bca1deeeede3920c22df7d2fe0de88ed.

The runner checks gh auth status and repository invariants, downloads all three source modules from the immutable commit, verifies exact Git blob hashes, compiles all three files, runs 10 self-tests, executes the audit using the default CP37/CP38 files under the user's home directory, then automatically archives report, terminal log and finalization receipt in archive/reports/probes/. Every upload is Git-blob and byte-readback verified; root layout, unchanged j.txt, and non-truncated recursive tree are checked before/after.

Use only this immutable one-line command:
    curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/7576b4635575f5c7b42e3389c772a57d48500bd6/archive/source/tools/core_sdk_explorer/ffield_residual_coverage_audit_cp53_runner.py -o /tmp/sp_cp53_runner.py && python3 /tmp/sp_cp53_runner.py

Local syntax compilation and the 10 built-in self-tests for the authored modules passed in the assistant environment. This is not a real audit result: the assistant environment does not contain the user's CP37/CP38 databases, and CP53 has not been run on the user's Mac. Do not mark the audit complete until the user supplies the runner output and the report has been reviewed.

### Next action and acceptance

The user runs the immutable one-line CP53 runner. Review:
- exact module download hashes, PY_COMPILE=PASS, self-test 10/10;
- manifest/table counts and exact relation totals;
- typed-reference and expected-slot mismatch counts;
- nested Owner/name/identity reconciliation;
- PropertyCollector chain order, 30-row set, owner profile and typed references;
- scalar +0x34/+0x40 all-zero totals and residual opaque slot matrix;
- owner bounds;
- CP53_CONSISTENCY_STATUS=PASS, CP53_STATUS=OFFLINE_RESIDUAL_COVERAGE_COMPLETE;
- separate probe/archive statuses and readback/invariant checks.

Even a clean CP53 result only closes this offline residual coverage audit; it does not by itself accept all FField/FProperty semantics. Keep FPropertyLayoutValidated=NO, do not start UFunction, and choose the next finite unresolved subclass payload investigation based on CP53's output. No broad core scan or IDA work during stage 2.


## CP53 actual user run — offline residual FField/FProperty coverage COMPLETE (2026-12-21)

This entry supersedes the earlier CP53 PREPARED_NOT_RUN section. The user executed the immutable CP53 runner and supplied the complete terminal output. Run tag: `20261221_175803_41668`.

### Execution identity and scope

- CP53 source commit: `2fc52e4d643bb629668cc76753355499ef83d3fb`.
  - Schema module blob: `db7ee31c48ec6a411f41c7195a20e0abfd8f1882`.
  - Checks module blob: `f57faa2a907d365414f8512784c4969ce85b034f`.
  - Audit module blob: `cd1e5e9582e73bec3e6a2a458ea4df9a32945813`.
- Runner commit/blob: `7576b4635575f5c7b42e3389c772a57d48500bd6` / `b63d0c8651a010399e59bbdca256d2a1a921fc89`.
- All 3 source modules downloaded with exact Git blob verification; `py_compile` PASS; 10/10 self-tests PASS; audit exit=0; runner exit=0.
- Final statuses: `CP53_CONSISTENCY_STATUS=PASS`, `CP53_STATUS=OFFLINE_RESIDUAL_COVERAGE_COMPLETE`, `GITHUB_ARCHIVE_STATUS=SUCCESS`.
- The audit opened existing CP37/CP38 SQLite databases read-only with `query_only=ON`; `CORE_READS=0`; no live-process access, IDA, game-memory writes or new core capture.

### Full consistency results

- CP37: 40,639 SDK types, 132,274 fields, 234,149 typed property references.
- CP38: 10,784 nested FField rows and 10,784 nested relations.
- Relation totals: 163,847 `PROPERTY_LINK_CANDIDATE`, 59,518 `REGISTRY_TYPE_REFERENCE`, 10,784 `NESTED_FFIELD_CHILD`.
- Typed-reference mismatches=0; expected-slot relation mismatches=0; nested relation mismatches=0; PropertyCollector profile mismatches=0; scalar zero-profile mismatches=0; relation-total failures=0.
- All typed property references reconcile to their expected raw qword, saved target identity/class, export and validation state. CP38 nested parent/slot/child relationships reconcile; Owner tag0 parent references are exact. The two Map nested name rules remain asymmetrical (+0x70 1,683 name matches; +0x78 7 matches), but this is retained as a name-rule observation, not a relation identity failure.

### PropertyCollector — complete chain, exceptional bounds

Owner: `/Script/UnLua/PropertyCollector`, ScriptStruct `0x79136B9D0`.
- ChildProperties chain is NULL-terminated and contains 30/30 children; no chain error.
- Owner tag1 and exact Owner pointer match: 30/30; owner mismatch/other tag=0.
- Classes: 23 StructProperty, 2 EnumProperty, 1 BoolProperty, 2 ObjectProperty, 1 IntProperty, 1 StrProperty.
- All 30 exported names are None; all +0x44 Offset_Internal candidates are zero.
- Maximum candidate field end=96 while owner PropertiesSize candidate=1.
- 27 exact UObject registry type references: 25 at +0x70, 2 at +0x78.
- Thus the sole `OWNER_BOUND=FAIL` is this exact object and is a recorded special metadata/bounds exception. The field chain is not broken: every child and Owner link reconciles.

Owner bounds across the audited set: PASS=12,845; FAIL=1 (PropertyCollector); NO_SIZE=19,880. Interpret NO_SIZE only as the absence of a usable owner PropertiesSize candidate, not as proven structural corruption.

### Scalar and residual payload matrix

- +0x34: zero for 132,274/132,274 canonical fields and 10,784/10,784 nested fields. Meaning remains unknown.
- +0x40: zero for 132,274/132,274 canonical fields and 10,784/10,784 nested fields. Meaning remains unknown.
- +0x38: retained as a raw 64-bit flags candidate; no CPF flag names or bit meanings promoted.
- +0x44: remains an Offset_Internal candidate; do not generalize owner bounds over PropertyCollector.
- The +0x30 ElementSize candidate retains class-specific populations; notably MapProperty=80 for 1,690 rows and SetProperty=80 for 336 rows. These values are evidence for the next layout investigation, not accepted generic semantics by themselves.
- Nonzero raw qwords with no typed relation remain opaque values, not assumed pointers. Particularly useful bounded populations for a later targeted audit:
  - MapProperty +0x80: 1,690 rows, 131 unique values; +0x88: 1,690 rows, 99 unique values.
  - SetProperty +0x78: 336 rows, 15 unique values; +0x80: 336 rows, 19 unique values; +0x88: 336 rows, 15 unique values.
  - FieldPathProperty +0x70: 12 rows, 3 unique values.
- Other Object/Class/Interface/Weak/Soft/Lazy/delegate registry targets and container child FField relations are exact, but semantic member names and constraint distinctions are not promoted.
- StructProperty `ST_WaterfallSettings_Material_Sewage` remains unresolved: target PropertiesSize/child extent=200, referencing ElementSize candidate=208.

### Prior closures not repeated

CP53 did not re-run the completed CP49 BoolProperty descriptor grouping or StructProperty extent audit, CP51 EnumProperty +0x70 UnderlyingType materialization, or CP52 nested UEnum identity check. Those results remain as previously documented.

### Archived evidence

- Report: `archive/reports/probes/SilverPalace_FField_Residual_Coverage_CP53_20261221_175803_41668.txt`; 285,562 bytes; SHA-256 `b04260d3a18b930a31427d9ea25fbd5f163b7f81844d0808fe2f8a0d6a880b84`; blob `3eeaafb53a2992cd1680b2ee55df31660992dc1f`; readback VERIFIED.
- Terminal log: `archive/reports/probes/SilverPalace_FField_Residual_Coverage_CP53_Terminal_20261221_175803_41668.txt`; 5,170 bytes; SHA-256 `5fde40c97e059bf769894c997f89d0f17ba5909d8cce62ff0b30106784f1a5a3`; blob `2ad9001e03561163419054a5553ee4fbaa66ee21`; readback VERIFIED.
- Finalization receipt: `archive/reports/probes/SilverPalace_FField_Residual_Coverage_CP53_Finalization_20261221_175803_41668.txt`; blob `187976a50b16671ba7269d2e5febc943c6ebd0f3`; readback VERIFIED.
- User-supplied terminal output, normalized with local account and absolute home paths redacted: `archive/reports/probes/SilverPalace_FField_Residual_Coverage_CP53_Chat_Receipt_20261221_175803_41668.txt`; blob `1d972653909bbf67195f13bf5dec4ca883efca0e`; readback verified after commit.

Runner final repository checks: root exactly `archive/` + `j.txt`; j.txt blob `764560bad2fc698e137162ce0f6295f567d1f178` unchanged; recursive tree 475 entries, `truncated=false`. After the chat receipt was separately committed, main was re-read: root still exactly `archive/` + `j.txt`; j.txt blob unchanged; tree 476 entries, `truncated=false`.

### Stage-2 state and next bounded task

CP53 closes only the offline residual coverage/reconciliation pass. **Roadmap item 2 — FField/FProperty remains OPEN; `FPropertyLayoutValidated=NO`. UFunction/item 3 remains blocked.** No IDA work during stage 2.

The next useful finite investigation is CP54: an offline MapProperty/SetProperty payload-correlation audit over CP37/CP38 only. Use the already validated nested child relations and exact class identities; examine MapProperty +0x80/+0x88 and SetProperty +0x78/+0x80/+0x88 as raw scalar candidates, splitting qwords into 32-bit halves and correlating with child ElementSize candidates and parent +0x30. Do not assign member names such as ValueOffset or layout offsets until a single explicit formula is independently checked against all applicable rows and exceptions. Preserve every row and mismatch. No core reads, no broad scan, no live process, no IDA, and no game writes. Keep PropertyCollector and the StructProperty 200/208 exception separately open; CP54 must not silently close either.


## CP54 prepared — MapProperty/SetProperty numeric payload correlation (2026-12-21)

Status: **PREPARED_NOT_RUN**. This is the next bounded audit under roadmap item 2, using CP37 and CP38 SQLite indexes only. It does not interpret opaque payloads as pointers or assign C++ member names.

### Scope

- CP37 MapProperty parents: 1,690; CP38 child relations: +0x70 (1,690) and +0x78 (1,690).
- CP37 SetProperty parents: 336; CP38 child relation: +0x70 (336).
- Total targeted nested relations: 3,716.
- MapProperty raw qword candidates: +0x80 and +0x88.
- SetProperty raw qword candidates: +0x78, +0x80 and +0x88.
- Each qword is split into low/high uint32 halves. Both halves are compared numerically with the parent +0x30 ElementSize candidate and child +0x30_i32 candidates (individual children, sum of available child sizes, maximum child size). These are equality/correlation statistics only; they do not prove member names or structure layout.
- Every targeted nested relation is revalidated against parent raw slot, candidate role, exact CP38 child row/class/name, Owner tag0 parent pointer and CP38 validation status.
- Inputs are immutable CP37/CP38 databases, hash-verified and opened SQLite read-only with `query_only=ON`. No core, live process, IDA or game memory is accessed.

### Source, runner and validation boundary

- Audit source commit: `8f49867ac80b602b56fb251bd5a0bf55c0114f73`; blob `b21b65512affa0e6620980fac5098e75ae706bab`.
- Runner commit: `bba90a448255c88a7c01b10ab2f2e922ac79a7a9`; blob `dc8c615539afd2259a1f93b1a87f5eeea8f42c54`.
- Runner source pin was checked against the exact committed source blob. The runner was compiled in the authoring environment. A locally authored draft of the audit passed syntax checking and 10 self-tests; the exact committed audit source is hash-pinned and will be compiled and self-tested by the runner on the user's Mac before any database audit. No CP54 audit against user databases has been performed.
- Guide: `archive/docs/SILVER_PALACE_SDK_MAP_SET_PAYLOAD_CP54.md`, latest blob `6bf101b0a007d79f3b73c368a6fb029dc6818ae9`.

Run command:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/bba90a448255c88a7c01b10ab2f2e922ac79a7a9/archive/source/tools/core_sdk_explorer/map_set_payload_audit_cp54_runner.py -o /tmp/sp_cp54_runner.py && python3 /tmp/sp_cp54_runner.py
```

The runner checks existing gh authentication and repo invariants; downloads the exact pinned audit source; verifies its Git blob; py_compiles and runs the 10 self-tests; performs the offline audit; and archives the report, terminal log and finalization receipt with byte-for-byte GitHub readback checks. It also checks root layout, unchanged j.txt blob and non-truncated recursive tree.

Expected baseline counts are pinned to CP53: MapProperty 1,690, SetProperty 336, and nested relation counts as listed above. Any mismatch exits nonzero and is archived for review; a successful consistency run does not mean FPropertyLayoutValidated=YES. CP54 does not resolve PropertyCollector's special bounds case, the ST_WaterfallSettings_Material_Sewage 200/208 discrepancy, general +0x34/+0x40 meaning, +0x38 flag names or +0x44 Offset_Internal semantics. `FPropertyLayoutValidated=NO`; item 2 remains open and UFunction/item 3 is blocked.


## CP54 actual user run — MapProperty / SetProperty payload layout correlation COMPLETE (2026-12-21)

This entry supersedes the earlier CP54 PREPARED_NOT_RUN section. User executed the immutable runner on macOS. Run tag: `20261221_181508_47519`.

### Execution and consistency

- Source commit/blob: `8f49867ac80b602b56fb251bd5a0bf55c0114f73` / `b21b65512affa0e6620980fac5098e75ae706bab`.
- `py_compile` PASS; 10/10 self-tests PASS; audit exit=0; runner exit=0; `CP54_CONSISTENCY_STATUS=PASS`; `CP54_STATUS=OFFLINE_MAP_SET_PAYLOAD_AUDIT_COMPLETE`; GitHub archive SUCCESS.
- CP37/CP38 read-only/query-only; 1,690 MapProperty parents, 336 SetProperty parents, all 3,716 nested relations revalidated with zero failures. `CORE_READS=0`; no live process, IDA, game-memory writes or new core capture during CP54.
- All parent +0x30 ElementSize candidates are 80: MapProperty 1,690/1,690; SetProperty 336/336.
- CP54 per-parent JSONL contains 2,026 rows and was independently parsed for the following correlations.

### SetProperty — exact captured-build layout sequence, 336/336

The CP37/CP38 exact child relation at +0x70 identifies the ElementProp child. Splitting the three following qwords into consecutive little-endian uint32 values gives this row-complete pattern:

| Field-relative dword | Captured role supported by formula | Validation |
|---|---|---:|
| +0x78 | HashNextIdOffset | `Align(child ElementSize, 4)` = 336/336 |
| +0x7C | HashIndexOffset | previous + 4 = 336/336 |
| +0x80 | FScriptSetLayout.Size | `Align(HashNextIdOffset + 8, Alignment)` = 336/336 |
| +0x84 | SparseArrayLayout.Alignment | values 4=204, 8=131, 16=1 |
| +0x88 | SparseArrayLayout.Size | equals +0x80 Size = 336/336 |

The 33 EnumProperty children with ElementSize=1 are the only cases where HashNextIdOffset is not numerically equal to the child ElementSize: it is rounded up to 4. The relationship is consistent with the 4-byte alignment required by the hash-next ID. The one Set with a StructProperty child ElementSize=192 and Alignment=16 produces Size=208 (= Align(192+8,16)); this is an expected alignment case, not a mismatch.

This is strong captured-build evidence for the in-memory order of the documented FScriptSetLayout / FScriptSparseArrayLayout fields. It is not a claim that arbitrary UE versions use the same offsets.

### MapProperty — first four layout dwords and pending tail

CP37/CP38 exact child relations at +0x70 and +0x78 identify the KeyProp and ValueProp candidates. The qwords at +0x80 and +0x88 split into four consecutive uint32 candidates:

| Field-relative dword | Captured role supported by formula | Validation |
|---|---|---:|
| +0x80 | FScriptMapLayout.ValueOffset candidate | 1,690 parent rows retained; offset remains a candidate for final tail verification |
| +0x84 | embedded SetLayout.HashNextIdOffset candidate | every row is consistent with `Align(ValueOffset + Value ElementSize, Alignment)` for at least one Alignment in {4,8,16}; actual Alignment not read in CP54 |
| +0x88 | embedded SetLayout.HashIndexOffset candidate | HashNextIdOffset + 4 = 1,690/1,690 |
| +0x8C | embedded SetLayout.Size candidate | equals `Align(HashNextIdOffset + 8, Alignment)`; 1,629 rows use +8 and 61 use +16 |

The 61 +16 cases are the padded cases; they cannot be treated as an exception without reading the actual pair Alignment. The CP54 report does not include MapProperty +0x90. FScriptMapLayout is documented as ValueOffset followed by FScriptSetLayout; therefore the next two dwords are expected to be SparseArrayLayout.Alignment and SparseArrayLayout.Size, but those two Map tail values remain unverified. Do not call MapProperty's complete layout accepted until CP55 validates them directly.

### Official structure-name references (used only after row-complete arithmetic correlation)

- FMapProperty: KeyProp, ValueProp, MapLayout — https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/FMapProperty
- FScriptMapLayout: ValueOffset, SetLayout — https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/FScriptMapLayout
- FSetProperty: ElementProp, SetLayout — https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/FSetProperty
- FScriptSetLayout: HashIndexOffset, HashNextIdOffset, Size, SparseArrayLayout — https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/FScriptSetLayout
- FScriptSparseArrayLayout: Alignment, Size — https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/FScriptSparseArrayLayout

The exact captured-build arithmetic is direct evidence; API member labels are a naming reference. Do not transfer offsets blindly across engine versions/builds.

### Archived evidence

- Report: `archive/reports/probes/SilverPalace_Map_Set_Payload_CP54_20261221_181508_47519.txt`; 1,771,171 bytes; SHA-256 `df7c2f1ec8ffff2dd69192a89d05239936913a3b69e02b9e650e5b846a990875`; blob `17286f0d8a243b62e4e3c48230851b737d6b71f8`; readback VERIFIED.
- Terminal log: `archive/reports/probes/SilverPalace_Map_Set_Payload_CP54_Terminal_20261221_181508_47519.txt`; 2,890 bytes; SHA-256 `c379489e395aa8da734737deff9f7945683d150dc145c3e9dad9de947783fd32`; blob `e19831ee25d1778c1b2f04845e548ae70c16c803`; readback VERIFIED.
- Finalization receipt: `archive/reports/probes/SilverPalace_Map_Set_Payload_CP54_Finalization_20261221_181508_47519.txt`; 1,186 bytes; SHA-256 `e501ca76f5eaf99161bd702255ac04fd57576927b0f7a15f416098850ad8ab70`; blob `63499205633253444f0fb19239f24460309f7977`; readback VERIFIED.
- User-supplied terminal output, normalized with local username and absolute home paths redacted: `archive/reports/probes/SilverPalace_Map_Set_Payload_CP54_Chat_Receipt_20261221_181508_47519.txt`; blob `bbe8dd5dec59890fa7c5bebd851ae681882e008c`; readback verified after commit.

Runner repository checks: root exactly `archive/` + `j.txt`; j.txt blob `764560bad2fc698e137162ce0f6295f567d1f178` unchanged; final recursive tree 482 entries, `truncated=false`. After the chat receipt commit, main was re-read separately.

### Stage-2 state and next bounded task

CP54 supports a high-confidence captured-build identification of the SetProperty layout and the first four MapProperty layout dwords. **Roadmap item 2 remains OPEN; `FPropertyLayoutValidated=NO`; UFunction/item 3 is blocked.** PropertyCollector, the StructProperty 200/208 difference, raw scalar/flag semantics and other subclasses remain open.

Next bounded probe CP55: use the existing `~/sp.multikey.core` strictly read-only and the 1,690 already-known MapProperty source addresses from the immutable CP54 report; read exactly one qword at +0x90 per source (13,520 bytes total). Verify +0x90.low = SparseArrayLayout.Alignment and +0x90.high = SparseArrayLayout.Size equals the recorded +0x8C SetLayout.Size for all 1,690; also use the observed alignment to validate the Map HashNextIdOffset and Size formulas on every row. Reuse the validated `core_address_space_probe.py` reader pinned at commit `042a1095a7868a31bf49ca9e11f3f27646203dfc`, blob `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`. No broad scan, no new core, no live process, no IDA, no game writes.


## CP55 prepared — MapProperty embedded SparseArrayLayout tail validation (2026-12-21)

Status: **PREPARED_NOT_RUN**. This follows the completed CP54 Map/Set payload correlation. It is the next finite operation under roadmap item 2 only.

### Purpose and exact read scope

CP54 strongly correlated the first four dwords of MapProperty's captured-build layout with FScriptMapLayout + embedded FScriptSetLayout:
- +0x80.low ValueOffset candidate
- +0x84 HashNextIdOffset candidate
- +0x88.low HashIndexOffset candidate
- +0x8C SetLayout.Size candidate

CP55 reads exactly one qword at +0x90 from each of the 1,690 already-known MapProperty source addresses listed in the immutable CP54 report. Total intended reads: 1,690; requested bytes: 13,520. It does not enumerate addresses or scan other core regions.

The qword is split into:
- low uint32: candidate embedded SparseArrayLayout.Alignment;
- high uint32: candidate embedded SparseArrayLayout.Size.

Per-row checks:
1. Alignment is a power of two and >=4.
2. CP54 HashNextIdOffset = Align(ValueOffset + exact nested ValueProp ElementSize, Alignment).
3. CP54 HashIndexOffset = HashNextIdOffset + 4.
4. CP54 SetLayout.Size = Align(HashNextIdOffset + 8, Alignment).
5. CP55 SparseArrayLayout.Size = CP54 SetLayout.Size.

Every source mapping/read result and every formula mismatch is retained; the runner exits nonzero on any failed row/check. This is a finite direct read-only mmap over the existing core, not a broad scan. No live process, IDA, game writes, core modifications or new core capture.

### Immutable inputs and artifacts

- CP54 immutable report commit/path: commit `73013fa7abd3dce17ce16b70e263ee8331c4274b`, `archive/reports/probes/SilverPalace_Map_Set_Payload_CP54_20261221_181508_47519.txt`.
  - Bytes 1,771,171; SHA-256 `df7c2f1ec8ffff2dd69192a89d05239936913a3b69e02b9e650e5b846a990875`; Git blob `17286f0d8a243b62e4e3c48230851b737d6b71f8`.
- Core reader helper: commit `042a1095a7868a31bf49ca9e11f3f27646203dfc`; `core_address_space_probe.py` blob `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`.
- CP55 audit source commit/blob: `c1c1af8f5841e416e6957342ef2abdb699bf43fe` / `a759212973ce1d3319d321fe59798f5c382a82ce`.
- CP55 runner commit/blob: `5569492add9fab014d844f137b22ad995ba9b06f` / `d6e0f527b50065e2379fa84a837cfb80dc3be2d4`.
- Guide: `archive/docs/SILVER_PALACE_SDK_MAP_SPARSE_LAYOUT_TAIL_CP55.md`, blob `5bf381d226aa9f88fd68ab7d973ee509b3402037`.

Runner checks GitHub auth and repository invariants; fetches and verifies exact source, helper and CP54 report by commit/blob (also CP54 SHA-256/size); compiles both Python modules; runs 10 self-tests; executes the finite audit; and archives report, terminal log and finalization receipt with Git blob/byte readback. It verifies root layout, unchanged j.txt and non-truncated recursive tree.

Use only this immutable command:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/5569492add9fab014d844f137b22ad995ba9b06f/archive/source/tools/core_sdk_explorer/map_sparse_layout_tail_validation_cp55_runner.py -o /tmp/sp_cp55_runner.py && python3 /tmp/sp_cp55_runner.py
```

**Preparation only:** CP55 has not been run on the user's Mac. The runner is committed and source/runner pins were read back, but py_compile, self-tests and actual core reads remain unexecuted. Do not claim a CP55 validation result until the full terminal output is supplied and reviewed. `FPropertyLayoutValidated=NO`; item 2 remains open; UFunction/item 3 is blocked.


## CP55 first invocation — core reads completed, report generation failed (2026-12-21)

User run tag: 20261221_182856_52646. The old runner pinned source c1c1af8f5841e416e6957342ef2abdb699bf43fe / a759212973ce1d3319d321fe59798f5c382a82ce. Download/blob verification, py_compile of both modules and 10/10 old self-tests passed. The audit failed with NameError: name 'args' is not defined at the CP55_TAG report-header line inside audit().

Important execution-order correction: this exception happened after the finite read loop, not before it. The audit reached report-header construction only after all 1,690 source rows had been processed, space.read_requests == 1690 passed, bytes_requested == 13,520 passed, and the record/read-failure accounting assertion passed. A row is appended to records only after read.status == OK and exactly 8 bytes are returned; because the accounting assertion passed, all 1,690 rows produced valid read records. Thus CP55 performed 1,690/1,690 successful read-only qword reads (13,520 bytes requested) from the known CP54 MapProperty source addresses. The five per-row formula checks were calculated, but their counters and row data remained in memory and were lost when report header construction raised. No formula outcome is claimed from this attempt.

User-pasted terminal output was preserved as a normalized transcription (local username and opaque temp path redacted; not a byte-identical local log): archive/reports/probes/SilverPalace_Map_Sparse_Layout_CP55_Failed_Run_Chat_Receipt_20261221_182856_52646.txt.

Runner-generated archived evidence:
- Diagnostic report: archive/reports/probes/SilverPalace_Map_Sparse_Layout_CP55_20261221_182856_52646.txt; 335 bytes; SHA-256 0d2d8c0315acce97859f3304549ca8206627688312763e1f3db1fd72df2b1048; blob 17a9798052b6afa34068e2a0d51e454c0c8ce76e.
- Terminal log: archive/reports/probes/SilverPalace_Map_Sparse_Layout_CP55_Terminal_20261221_182856_52646.txt; 5,446 bytes; SHA-256 8592bb0885f326841c81f50745057d81e1b5400b61920210336a0de5f91b7c44; blob f2bcfe6319a63694e5bedca6cc83722f1bc2e5ef.
- Finalization receipt: archive/reports/probes/SilverPalace_Map_Sparse_Layout_CP55_Finalization_20261221_182856_52646.txt; 1,278 bytes; SHA-256 05d9ae2622a20b4bb9021ebac09529be9aa5811d069f8f0cb402fc56a3f41a89; blob 1a6ce9dd0152b8ee0aeb68c79cf39e94e6484a1c.
- Runner archive status was SUCCESS; root was exactly archive/ plus j.txt, j.txt blob 764560bad2fc698e137162ce0f6295f567d1f178, recursive tree 489 entries and truncated=false.

Correction prepared and read back from main:
- Source: archive/source/tools/core_sdk_explorer/map_sparse_layout_tail_validation_cp55.py; commit 1c9f4b18fd8e45cc3928fbdcb2376419e4df77ea; blob 2f9ae427fa92efdada17b89afa20d1a782465c84. audit() now accepts tag as an explicit argument; main() passes args.tag; a report_tag_line() helper and regression self-test raise the self-test count to 11. The source also fixes the read-failure row-accounting key to SOURCE_QWORD_MAPPING_OR_READ_FAILED.
- Runner: archive/source/tools/core_sdk_explorer/map_sparse_layout_tail_validation_cp55_runner.py; commit aeffabcb4d41a18b0a09298ca7a48fc7f5fb978c; blob 29ce8bcfa48579355a3f5d34c02622833428f204. It pins the corrected source commit/blob and runs the self-test count dynamically.
- Guide: archive/docs/SILVER_PALACE_SDK_MAP_SPARSE_LAYOUT_TAIL_CP55.md; commit 511c61060f75c5d56c73b17417af329a8c2f6076; blob c355c92912c409d4533a97c35a34ec435ca5df74.

Corrected runner command:
    curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/aeffabcb4d41a18b0a09298ca7a48fc7f5fb978c/archive/source/tools/core_sdk_explorer/map_sparse_layout_tail_validation_cp55_runner.py -o /tmp/sp_cp55_runner.py && python3 /tmp/sp_cp55_runner.py

State: the corrected source and runner are committed and individually read back. Their new py_compile, 11 self-tests and report generation have not yet been executed on the user's Mac. CP55's qword reads are completed, but the report/formula evidence must be regenerated to recover outcomes. Roadmap item 2 remains OPEN; FPropertyLayoutValidated=NO; UFunction/item 3 is blocked.


## CP55 actual successful run — MapProperty sparse-layout tail COMPLETE (2026-12-21)

User run tag: `20261221_183523_55349`. This supersedes the earlier CP55 PREPARED state and the first attempt's report-assembly failure. The first attempt's 1,690 reads were successful, but report assembly failed at `args.tag`; the corrected source/runner resolved this and the second run is the accepted complete result.

### Execution and integrity

- Corrected source commit/blob: `1c9f4b18fd8e45cc3928fbdcb2376419e4df77ea` / `2f9ae427fa92efdada17b89afa20d1a782465c84`; downloaded 15,176 bytes; exact Git blob verified.
- Corrected runner commit/blob: `aeffabcb4d41a18b0a09298ca7a48fc7f5fb978c` / `29ce8bcfa48579355a3f5d34c02622833428f204`.
- Core reader helper commit/blob: `042a1095a7868a31bf49ca9e11f3f27646203dfc` / `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`.
- CP54 immutable report input verified by exact Git blob, SHA-256 and 1,771,171-byte size.
- `py_compile` passed for both Python files; 11/11 CP55 self-tests passed; audit exit=0; runner exit=0; final `GITHUB_ARCHIVE_STATUS=SUCCESS`.
- `CP55_STATUS=MAP_SPARSE_LAYOUT_TAIL_VALIDATED`; `CP55_CONSISTENCY_STATUS=PASS`.

### Actual core reads

- Existing `~/sp.multikey.core` only, read-only mmap; no new capture, no live process, no IDA, no game writes, no core modification.
- Exactly 1,690 already-known MapProperty source rows, one qword at +0x90 per source; 13,520 bytes requested and returned.
- `CORE_READS=1690`; `CORE_READ_SUCCESSES=1690`; `CORE_READ_FAILURES=0`; `CORE_READ_BYTES=13520`.
- Every source mapping was FILE_BACKED (1,690/1,690); 1,690 validated rows; 0 failure rows.

### Five row-complete validations

All five checks passed on 1,690/1,690 MapProperty rows:
1. SparseArrayLayout Alignment is a power of two and >=4.
2. `HashNextIdOffset = Align(ValueOffset + Value ElementSize, Alignment)`.
3. `HashIndexOffset = HashNextIdOffset + 4`.
4. `SetLayout.Size = Align(HashNextIdOffset + 8, Alignment)`.
5. `SparseArrayLayout.Size = SetLayout.Size`.

Observed `SparseArrayLayout.Alignment`: 4 = 418; 8 = 1,211; 16 = 61. Padding between `ValueOffset + Value ElementSize` and `HashNextIdOffset`: 0 = 1,487; 2 = 24; 3 = 42; 4 = 122; 5 = 2; 6 = 3; 7 = 10. Every row matched its directly observed Alignment; no formula mismatch.

### Captured-build layout interpretation

Combined with CP54's validated 336/336 SetProperty payloads, CP55 closes MapProperty's remaining captured-build SetLayout/SparseArrayLayout tail. CP37/CP38 child relations +0x70/+0x78 supply KeyProp/ValueProp candidates. MapProperty payload is row-completely supported as:
- +0x80.low ValueOffset;
- +0x84 SetLayout.HashNextIdOffset;
- +0x88.low SetLayout.HashIndexOffset;
- +0x8C SetLayout.Size;
- +0x90.low SparseArrayLayout.Alignment;
- +0x94 SparseArrayLayout.Size, equal to SetLayout.Size 1,690/1,690.

This is confirmed for the captured Silver Palace build and the complete known sample, not a universal UE offset guarantee. Official structure labels are documented in the CP55 guide; do not infer offsets across engine versions/builds.

### Archived evidence and verification

- Report: `archive/reports/probes/SilverPalace_Map_Sparse_Layout_CP55_20261221_183523_55349.txt`; 1,160,140 bytes; SHA-256 `f88e4dedddd07a5c6fce29c492e180e438382a3fb709da92495c1a2931450f14`; blob `cf0f8438550b18990e90561464b49603450bd3d6`.
- Terminal log: `archive/reports/probes/SilverPalace_Map_Sparse_Layout_CP55_Terminal_20261221_183523_55349.txt`; 5,107 bytes; SHA-256 `8a4d4072477e000864e39351974f3067d746be54860e054db9ce607b07961456`; blob `734572a25ff438be41fd45b40b3bb268710940bf`.
- Finalization receipt: `archive/reports/probes/SilverPalace_Map_Sparse_Layout_CP55_Finalization_20261221_183523_55349.txt`; 1,282 bytes; SHA-256 `209a506bee57690072633f9e37b39ce02d97b0a793dae73d1a93c29b0c3b928f`; blob `2caea7f768ef4467e7e913f4d9053b23e5322b05`.
- Normalized user terminal-output Chat Receipt: `archive/reports/probes/SilverPalace_Map_Sparse_Layout_CP55_Chat_Receipt_20261221_183523_55349.txt`; 8,122 characters; blob `af8fff17bede8cd7e7fa78b22d9b112f6bc8d8fd`.
- All four evidence blobs were independently fetched from GitHub after archival and matched their expected blob IDs. Runner finalization verified root exactly `archive/` + `j.txt`, unchanged `j.txt` blob `764560bad2fc698e137162ce0f6295f567d1f178`, and recursive tree 493 entries with `truncated=false` (the Chat Receipt was committed after runner finalization).

### Roadmap state and next work

CP54 + CP55 complete the MapProperty/SetProperty numeric layout subtask. They do NOT close roadmap item 2. `FPropertyLayoutValidated=NO`; UFunction/item 3 is still blocked. Remaining stage-2 work includes PropertyCollector owner-size/bounds exception (30/30 chain intact but PropertiesSize candidate 1 vs max field end 96), the StructProperty `ST_WaterfallSettings_Material_Sewage` 200/208 difference, semantics of generic +0x34/+0x38/+0x40/+0x44 slots and the remaining per-subclass payload matrix. Continue bounded offline-first probes only; do not begin UFunction yet.


## CP56 prepared — PropertyCollector synthetic-owner exception and UStruct MinAlignment correlation (2026-12-21)

Status: **PREPARED_NOT_RUN**. This is the next bounded action under roadmap item 2 only. It consumes the immutable CP49 report and the user's already-existing CP37 SQLite database in read-only/query-only mode. It performs no core reads, no fresh capture, no live-process access, no IDA and no game-memory writes.

### Why this probe exists

Two stage-2 exceptions may share standard Unreal layout behavior:
- PropertyCollector (`0x79136B9D0`, `/Script/UnLua/PropertyCollector`) has PropertiesSize candidate 1, but 30 linked child FFields and max candidate child end 96.
- `ST_WaterfallSettings_Material_Sewage` has PropertiesSize 200 and child max-end 200, but its sole referring StructProperty ElementSize is 208.

Epic's UStruct API distinguishes PropertiesSize (total property size; allocation may be larger due to alignment) from MinAlignment (structure memory alignment) and GetStructureSize (actual allocated structure size). Epic's UE-36849 description explicitly gives `GetStructureSize() = Align(PropertiesSize, MinAlignment)`. This makes a +0x5C MinAlignment candidate plausible: Align(200,16)=208. CP56 will test this across the full CP49 exception set rather than assume it.

### PropertyCollector fingerprint and upstream source match

Existing CP48 report and CP53 residual audit retain the full exception. Captured metadata:
- Owner is ScriptStruct at `0x79136B9D0`, path `/Script/UnLua/PropertyCollector`, no SuperStruct, outer `/Script/UnLua`.
- raw owner +0x58 / PropertiesSize candidate = 1; raw +0x5C dword candidate = 1.
- ChildProperties chain is NULL-terminated, 30/30 Owner matches.
- 30 FFields: 23 StructProperty, 2 EnumProperty, 2 ObjectProperty, 1 BoolProperty, 1 IntProperty, 1 StrProperty.
- All 30 names are None and Offset_Internal candidates are zero; 27 registry references: +0x70=25 and +0x78=2.
- CP53 separately confirmed the single owner-bound FAIL is this owner; its chain and typed references are intact. The mismatch is not evidence that the chain is corrupt.

A public immutable Tencent/UnLua source revision provides a near-exact explanation:
- Header commit `3f112e8689405eaad79bd1f8f0bc8d598c8f7fc1`, blob `49d624278f4ecf327b6f5bb7f2af5e1354b21163`, declares `USTRUCT(noexport) struct FPropertyCollector { };`.
- PropertyRegistry implementation at the same commit, blob `58cdab1ee4bc00d8002d56c36cad80f39a78ccbd`, locates that UScriptStruct and constructs synthetic properties owned by it with NAME_None, RF_Transient and offset zero. Its type-dispatch creates ObjectProperty, StructProperty and EnumProperty descriptors for UClass/UScriptStruct/UEnum, with a nested enum UnderlyingType; it also caches basic Lua primitive descriptors.
- The captured 30-field class/reference/name/offset fingerprint matches this design: 27 dynamic type descriptors (23 struct, 2 enum, 2 object) plus 3 observed primitive descriptors (bool/int/string).
- This strongly explains why 30 synthetic linked FFields are attached to a one-byte empty marker struct yet do not describe 96 bytes of native storage. The exact commit of the UnLua fork shipped inside Silver Palace is NOT established; record this as an upstream implementation fingerprint, not byte-identical plugin provenance.

### CP56 inputs and exact audit

CP49 immutable report:
- Path `archive/reports/probes/SilverPalace_FField_Bool_Mask_Struct_Extent_CP49_20261221_150744_79229.txt`.
- Commit `4cd207af52b75a78305de059a0d85e38f4444245`; blob `b00693a4be9a24108840cd35285c2d5d5df3313e`.
- 43,842 bytes; SHA-256 `f74e8fe9bf43996d15a5a8cb6ea4ab5cd59f4a0bd23ea53350a739bbb7ac875d`.
- 12 unique target structs representing 15 StructProperty references.

CP37 existing local database:
- `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`.
- 998,715,392 bytes; SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`.
- Manifest must report schema `silver-palace-core-sdk-property-refs/1`, CP32 provenance, and 40,639 sdk_type / 132,274 sdk_field / 234,149 sdk_property_ref.
- Local database is opened using SQLite mode=ro and PRAGMA query_only=ON; it is not modified or uploaded.

For all 12 target structs CP56 independently queries CP37, checks target name/class/source category/SuperStruct/PropertiesSize identity against CP49, reads +0x58 and +0x5C candidates from preserved owner metadata (cross-check raw header dwords where present), enumerates all canonical child fields, and re-queries every exact StructProperty +0x70 registry reference. It compares all 15 ElementSize counts to CP49 and tests every reference against `Align(PropertiesSize, +0x5C candidate)`. Every target must also retain complete child offsets/sizes and max child end equal to PropertiesSize.

For PropertyCollector CP56 separately verifies the exact type identity, +0x58=1, +0x5C=1, 30 child fields, complete expected class distribution, all None names, all zero offsets, and +0x70/+0x78 typed-reference counts 25/2.

Expected key test (not yet a result): `ST_WaterfallSettings_Material_Sewage` should have +0x5C candidate 16 and `Align(200,16)=208`. The other 11 target rows also decide whether this raw dword is consistently MinAlignment rather than an unrelated small scalar. No +0x5C semantic name is promoted before the row-complete output passes.

### CP56 artifacts and run state

- Audit source path: `archive/source/tools/core_sdk_explorer/propertycollector_struct_alignment_validation_cp56.py`; commit `f096c59143b5b737f434b31d4981f852fa6b6dbd`; blob `4b0350070d1dc1ba8af3b396dddfd7c12ab2ec61`.
- Runner path: `archive/source/tools/core_sdk_explorer/propertycollector_struct_alignment_validation_cp56_runner.py`; commit `6227a628e8c9bf3615e9212b4f9cc596082a98ed`; blob `5d8d66b0909d497acd72da9821d22e03b5c652bb`.
- Guide: `archive/docs/SILVER_PALACE_SDK_PROPERTYCOLLECTOR_STRUCT_ALIGNMENT_CP56.md`; blob `ff00d747fd518f93cee459c99755690e2b0a787f`.
- Source includes 12 self-tests. Runner pins immutable source + CP49 report, verifies the local CP37 database bytes/SHA, compiles the source, runs self-tests, executes the SQLite-only audit, then auto-archives report, terminal log and finalization receipt with Git blob/byte readback checks. It also checks root layout, unchanged j.txt and non-truncated recursive tree.

Run only this immutable command:

    curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/6227a628e8c9bf3615e9212b4f9cc596082a98ed/archive/source/tools/core_sdk_explorer/propertycollector_struct_alignment_validation_cp56_runner.py -o /tmp/sp_cp56_runner.py && python3 /tmp/sp_cp56_runner.py

**PREPARED_NOT_RUN:** source, runner and guide are committed and read back; their py_compile, 12 self-tests and actual SQLite audit have not been run on the user's Mac. CP56 will distinguish probe status from archive status. `FPropertyLayoutValidated=NO`; roadmap item 2 remains OPEN; UFunction/item 3 is blocked. If CP56 passes, the PropertyCollector bounds exception and the 200/208 StructProperty size discrepancy can be reconciled, but the remaining generic scalar/flag slots and other subclass payloads still need investigation.


## CP56 first user run failed at SQL column name; corrected runner prepared (2026-12-21)

The user executed the initial CP56 runner with run tag 20261221_185623_62850. Preserve the exact outcome as a failed audit, not a probe success.

### Actual first-run results

- GitHub authentication succeeded; repo preflight passed.
- Root remained exactly archive/ + j.txt; j.txt blob remained 764560bad2fc698e137162ce0f6295f567d1f178; recursive tree was not truncated.
- Initial CP56 source commit/blob f096c59143b5b737f434b31d4981f852fa6b6dbd / 4b0350070d1dc1ba8af3b396dddfd7c12ab2ec61 downloaded at 23,755 bytes; local Git blob exact.
- CP49 report downloaded and verified: 43,842 bytes, SHA-256 f74e8fe9bf43996d15a5a8cb6ea4ab5cd59f4a0bd23ea53350a739bbb7ac875d, blob b00693a4be9a24108840cd35285c2d5d5df3313e.
- CP37 DB verified: 998,715,392 bytes, SHA-256 20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0.
- py_compile=PASS; 12/12 self-tests PASS.
- Audit exit=1 at query_struct_references: sqlite3.OperationalError: no such column: f.source_owner_type_ref. The CP37 sdk_field schema stores the owner relation as owner_type_ref; source_owner_type_ref belongs to sdk_property_ref. This was a script SQL projection bug, not an input DB hash/manifest failure.
- Audit stopped before computing any target formula or alignment result. No report was produced; no result is inferred from this attempt.
- No core reads, new capture, live-process access, IDA or game-memory writes.
- Runner correctly archived its generated terminal log and finalization receipt with exact Git blob/byte readback, but had no report to archive and finished with GITHUB_ARCHIVE_STATUS=FAILED, RUNNER_EXIT_STATUS=1.

### User evidence archived

- Normalized Chat Receipt: archive/reports/probes/SilverPalace_PropertyCollector_Struct_Alignment_CP56_Chat_Receipt_20261221_185623_62850.txt; blob ebfd55082fa3fb5630013208b7cf898c61943624.
- Runner terminal log: archive/reports/probes/SilverPalace_PropertyCollector_Struct_Alignment_CP56_Terminal_20261221_185623_62850.txt; blob 52d5a44f6d23dfb6ead89b80ca69b19aa767afbd; 4,821 bytes; SHA-256 fd0aa5c97698c5ae7010b75cac472bdf797927d5c83e750510718c0266638dc1.
- Runner finalization receipt: archive/reports/probes/SilverPalace_PropertyCollector_Struct_Alignment_CP56_Finalization_20261221_185623_62850.txt; blob cab8e6521dd020a571ff8d8df0b44cad691feb62; 867 bytes; SHA-256 12133aa20186606476733c15deae578dbd0b93a59ae067fe7b9fc074ff2bb150.

### Correction and regression test

- Corrected query now selects f.owner_type_ref AS source_owner_type_ref from sdk_field, preserving the selected dictionary key used in the audit output.
- Added a 13th self-test that builds a minimal CP37-shaped in-memory SQLite schema and executes the same query_struct_references function, confirming the owner alias and ElementSize projection. This specifically guards against repeating the schema mismatch.
- Corrected source: archive/source/tools/core_sdk_explorer/propertycollector_struct_alignment_validation_cp56.py; commit/blob 305923dedb06595a17e7c7a01108b66b3d82da84 / d9ec3bf7a172035ef20d4f4ba0eb66d419516398.
- Corrected runner: archive/source/tools/core_sdk_explorer/propertycollector_struct_alignment_validation_cp56_runner.py; commit/blob d131ff337e445b8dc70bc3ab66c41c48f1ba2b48 / cfd62b102df07c756483cf0563dd2c0f5a7c6fdc; runner pins the corrected source.
- The corrected source and runner have been fetched back and content-compared. No corrected Mac-side compile, 13 self-test run or actual CP37 audit has yet occurred.

### Current command and gate

    curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/d131ff337e445b8dc70bc3ab66c41c48f1ba2b48/archive/source/tools/core_sdk_explorer/propertycollector_struct_alignment_validation_cp56_runner.py -o /tmp/sp_cp56_runner.py && python3 /tmp/sp_cp56_runner.py

Current state: CP56 CORRECTED_PREPARED_NOT_RUN. Run tag above is a failed SQL-query attempt only. FPropertyLayoutValidated=NO; roadmap item 2 remains OPEN; UFunction/item 3 is blocked. On the next actual successful audit, verify all 12 target identities, all 15 StructProperty references, child extents, every +0x5C alignment formula and the 30-field PropertyCollector fingerprint. Do not claim the PropertyCollector/200→208 explanations as fully validated until that run passes.


## CP56 corrected run succeeded — PropertyCollector and UStruct alignment reconciled (2026-12-21)

The user executed the corrected immutable CP56 runner on macOS with run tag `20261221_190237_65056`. This supersedes the earlier `CORRECTED_PREPARED_NOT_RUN` state and the first SQL-query failure as the current status; the original failed attempt remains preserved above as historical evidence.

### Actual execution

- Corrected runner downloaded the immutable source at commit `305923dedb06595a17e7c7a01108b66d3b82da84`, blob `d9ec3bf7a172035ef20d4f4ba0eb66d419516398`, 24,887 bytes; source SHA-256 `18bb57cec01ebd30618a6417e245ef4bdbe6d0a725aff281c74dbf852bfba7eb`.
- CP49 report input verified: 43,842 bytes, SHA-256 `f74e8fe9bf43996d15a5a8cb6ea4ab5cd59f4a0bd23ea53350a739bbb7ac875d`, Git blob `b00693a4be9a24108840cd35285c2d5d5df3313e`.
- Existing CP37 DB verified: 998,715,392 bytes, SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`.
- `py_compile=PASS`; all 13 self-tests passed.
- Offline audit exited 0 with `CP56_CONSISTENCY_STATUS=PASS` and `CP56_STATUS=PROPERTYCOLLECTOR_AND_STRUCT_ALIGNMENT_RECONCILED`.
- 12/12 unique Struct targets passed the alignment formula; all 15 StructProperty references reconciled; 12/12 child extents matched PropertiesSize.
- PropertyCollector identity was reconciled with 30 linked fields and `PROPERTYCOLLECTOR_ALIGNMENT=1`; `CP56_FAILURE_ROWS=0`.
- Explicit safety/scope markers: `CORE_READS=0`, `LIVE_PROCESS_ACCESS=NO`, `IDA_ACCESS=NO`, `GAME_MEMORY_WRITES=NO`.
- Report: `archive/reports/probes/SilverPalace_PropertyCollector_Struct_Alignment_CP56_20261221_190237_65056.txt`; 17,553 bytes; SHA-256 `e0076f0fa3cacf6785e39ff5301b918401c2ee582fce3a63af03c3a2de8df33f`; blob `23bfae08d828a61f6df2e668bf6dc6627340a653`; readback verified.
- Terminal log: `archive/reports/probes/SilverPalace_PropertyCollector_Struct_Alignment_CP56_Terminal_20261221_190237_65056.txt`; 4,578 bytes; SHA-256 `8bb2a9c3c6a91d505c9f3a32bfe1a51c6c5df5353bfb5f2758eedaf6465cbfc1`; blob `ceb00ef78d89e009b3bda10a82a8266a07df933c`; readback verified.
- Finalization receipt: `archive/reports/probes/SilverPalace_PropertyCollector_Struct_Alignment_CP56_Finalization_20261221_190237_65056.txt`; 1,238 bytes; SHA-256 `ed01b7917ea954a7bd223a5a78bae9ef1d371d1aaaf1e7f1590558f047975821`; blob `639b9e81a76cd34895bf321d0f90f9fe5001968e`; readback verified.
- User-supplied output archived separately as normalized transcription (absolute local paths/account name redacted): `archive/reports/probes/SilverPalace_PropertyCollector_Struct_Alignment_CP56_Chat_Receipt_20261221_190237_65056.txt`.
- Runner reported `GITHUB_ARCHIVE_STATUS=SUCCESS`; final root `archive/` + `j.txt`; j.txt blob unchanged at `764560bad2fc698e137162ce0f6295f567d1f178`; recursive tree 503 entries, `truncated=false`.

### Interpretation and remaining gate

CP56 closes the two exceptions it was designed to test: (1) the 30 PropertyCollector FFields are now reconciled against the 1-byte alignment candidate and the captured registry shape; (2) all 12 target Struct layouts, including the 200-byte Sewage target referenced with ElementSize 208, pass the alignment formula and child-extent checks.

This does **not** close roadmap item 2. `FPropertyLayoutValidated=NO` remains in force until the generic FProperty scalar/flag slots (+0x34/+0x38/+0x40/+0x44) and the remaining subclass payload matrix are verified. No IDA work or UFunction/item 3 is authorized. Next probe should continue item 2 with the generic FProperty slots and remaining subclass payloads, using only existing offline evidence and updating this worklog after the result.


## CP57 FieldPathProperty +0x70 target materialization prepared (2026-12-21)

CP56 is complete as recorded above. The next bounded stage-2 question is the still-opaque FieldPathProperty qword at field-relative +0x70.

### Existing evidence / why this target set

- CP17 full ChildProperties walk: 12 FieldPathProperty nodes; +0x70 was FILE_BACKED for all 12.
- CP53 residual coverage: FieldPathProperty +0x70 has 12 nonzero rows and 3 unique raw targets. It was intentionally left opaque because these targets were not registered UObjects or already typed CP37 property relations.
- Sample CP53 references:
  - BoundPropertyPath / PropertyToEdit -> 0x10D6EB710.
  - Property -> 0x10D6EB710.
  - Value -> 0x10D6EA680.
- Unreal's public FFieldPathProperty API documents a member named PropertyClass typed FFieldClass*. This is a hypothesis source only; it does not establish the game build's exact member offset or name. CP57 will test the captured bytes and preserve neutral labels.

### CP57 exact scope

- CP37 database only: 12 exact sdk_field rows where field_class=FieldPathProperty; exactly one saved candidate pointer item at +0x70 per row; exactly 3 distinct non-null targets.
- CP37 is verified by 998,715,392 bytes and SHA-256 20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0; manifest/schema/counts, CP32 SHA and CP32 byte count 15,191,073 are checked. SQLite opens mode=ro with query_only=ON and integrity_check.
- For each of 12 source FFields, CP15 read_field reads only the known 0x30-byte header and validates decoded class name, FName, and Owner pointer/tag against the CP37 row. A separate exact qword read at source+0x70 must equal the saved CP37 candidate.
- Only the 3 unique target addresses are read, exactly 0x20 bytes each. CP57 decodes the first FName through the established CP14/CP15 FName/FFieldClass descriptor path. It records the bounded raw descriptor bytes and raw qwords at +0x08/+0x10/+0x18 without interpreting or following them.
- The three target addresses are checked against the CP37 canonical FField/type indexes and loaded UObject registry to avoid conflating them with known typed identities.
- No broad address-space scan, new core, live-process attach/read, IDA access, or game-memory write.

### Immutable CP57 artifacts

- Source: `archive/source/tools/core_sdk_explorer/fieldpath_property_target_materialization_cp57.py`
  - Commit: `cafea866d3bc39cef795ec4a24ea9811cb425faf`
  - Blob: `9c5f639dfd55e699c09b6df683a88e61705a8e4a`.
- Runner: `archive/source/tools/core_sdk_explorer/fieldpath_property_target_materialization_cp57_runner.py`
  - Commit: `d16c07451465ba16150ed9b9e627b8e56658e2bd`
  - Blob: `195862ef1b53a4b95aeecb75f01c09694849d9fe`.
- Pinned dependencies at commit `042a1095a7868a31bf49ca9e11f3f27646203dfc`:
  - `core_address_space_probe.py`: `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`
  - `guobjectarray_discovery_probe.py`: `4bb17b8beb7ac35745a1a78aff1e6d4628077838`
  - `uobject_reflection_relationship_validation_probe.py`: `8aa08cdcd167ac89b8ffc23cc0d5203cf2a1db9f`
  - `ustruct_childproperties_validation_probe.py`: `2baaf1dc62175827f23c89dff91f288f6d42b409`
  - `ffield_full_chain_validation_probe.py`: `a7d8212da067a503290b2f38f96cb7b2656da1ae`
- Guide: `archive/docs/SILVER_PALACE_SDK_FIELDPATHPROPERTY_TARGET_CP57.md`; blob `252c1d55cf8524f81c065391f7a0b67edb4f690b`.
- Runner verifies immutable Git blobs, runs py_compile and 8 self-tests, executes CP57, then auto-archives report, terminal log and finalization receipt with exact Git blob/byte readback and root/j/tree invariant checks.

### Run command and current status

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/d16c07451465ba16150ed9b9e627b8e56658e2bd/archive/source/tools/core_sdk_explorer/fieldpath_property_target_materialization_cp57_runner.py -o /tmp/sp_cp57_runner.py && python3 /tmp/sp_cp57_runner.py
```

**PREPARED_NOT_RUN:** source, runner and guide are committed and read back. Their macOS py_compile, 8 self-tests and actual CP37/core target audit have not yet been executed. Do not claim the 12/12 or 3/3 target validation until the user-run transcript confirms it.

### Stage-2 gate remains open

Even if CP57 validates all three target descriptors, `PropertyClass` stays a supported candidate interpretation only; CP57 does not promote the member name into the SDK. Generic `+0x34/+0x40` remain zero-valued but semantically unnamed; `+0x38` remains a raw flags candidate; `+0x44` remains an Offset_Internal candidate. `FPropertyLayoutValidated=NO`; item 2 remains OPEN; do not start UFunction/item 3 or IDA association.


## CP57 first user run failed before core reads; corrected source prepared (2026-12-22)

### User run CP57 tag 20261222_040530_25891

- Runner downloaded the intended CP57 source and all five pinned dependencies. All Git blob checks passed.
- `py_compile=PASS` for six files.
- CP57 source self-test passed 8/8.
- CP57 audit exited 1 before calling `cp15.initialize_core()`:
  - `RuntimeError: Expected exactly one candidate pointer at +0x70; got 0`.
  - Failure occurred in `load_source_rows()` while attempting to extract a `candidate_pointer_targets` item from CP37 metadata.
- This is an assistant probe-assumption bug, not evidence of CP37 corruption or core-memory failure. CP37 typed relation construction deliberately recognizes only the defined link, nested-property and registry-pointer roles. CP53 had already recorded FieldPathProperty +0x70 as a nonzero raw qword candidate without a typed relation. Therefore a saved CP37 candidate pointer is not present and must not be required.
- The failed run stopped before core mapping/read: `CORE_ACCESS=READ_ONLY_OR_NOT_STARTED`; there were zero CP57 direct core reads and no target descriptor results.
- Runner archive succeeded and all three generated artefacts were read back:
  - Diagnostic report: [CP57 first-run report](../reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_20261222_040530_25891.txt), blob `78fff2ffd447ed62aef719e7753d5abca458aca8`, 340 bytes, SHA-256 `45039276b8606fa5ca3683bc913dfd7293db56bff73d728fe06f7fcab69d52e3`.
  - Terminal log: [CP57 first-run terminal log](../reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_Terminal_20261222_040530_25891.txt), blob `553d0326ca897263dcfe62ec9eb2e1175b04c0dd`, 8,431 bytes, SHA-256 `37e418748a8a273bf868e18df84a8eece3adde16e249e4c2a21e0effbb65c495`.
  - Finalization receipt: [CP57 first-run receipt](../reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_Finalization_20261222_040530_25891.txt), blob `d5623f62fe5ac602d432f5a03654a8997e51e971`, 1,291 bytes, SHA-256 `6d89da146b83934d531c2ace366a34c4a4ccebc9ccdef646a90b078701374c89`.
  - User-pasted terminal transcript, separately preserved as a normalized transcription (not byte-identical local log): [CP57 Chat Receipt](../reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_Chat_Receipt_20261222_040530_25891.txt), blob `009124f940bce0cd5a16121022881d9ae821a8db`, 9,696 chars. Local temp paths/account identifiers normalized; credentials remain redacted.
- Automatic GitHub archival status was SUCCESS. Root layout remained `archive/` + `j.txt`; j.txt blob unchanged; recursive tree not truncated.

### Corrected CP57 source and runner

- Removed the requirement for a saved `candidate_pointer_targets` item at +0x70. CP37 is used only for the 12 known source addresses, source field names/classes and Owner references.
- The corrected audit reads one qword directly from the existing core at each exact known `source+0x70` address, then derives the distinct target set from those 12 observed values. It still refuses to scan the address space or follow target tail pointers.
- Added explicit source metadata validation tests; self-test count is now 10.
- All discovered target descriptors must decode by the existing CP14/CP15 FName method to one of the known 30 FFieldClass names, and must not collide with CP37 canonical FFields, exported types or UObject registry entries.
- Source: `archive/source/tools/core_sdk_explorer/fieldpath_property_target_materialization_cp57.py`
  - Corrected commit: `4eefa61fdac92c3016ed3ffe86838a49c0685f8d`
  - Blob: `94ac1082a6ea0236f5ee60d9b29362a1732e8d95`.
- Runner: `archive/source/tools/core_sdk_explorer/fieldpath_property_target_materialization_cp57_runner.py`
  - Corrected commit: `bd74b89f12eb70c68cfb4dfb68ca78742cdf5244`
  - Blob: `a7400cab354fb16bc0720ceeba2cd8a085baafbb`.
- Guide: `archive/docs/SILVER_PALACE_SDK_FIELDPATHPROPERTY_TARGET_CP57.md`; corrected blob `111005018e2170550a1b00e073ea2c8b9e3dcbfc`.
- Work state: `CORRECTED_PREPARED_NOT_RUN`. The corrected source and 10 tests have not been executed on the user's Mac. Do not claim a corrected compile/self-test/audit result.

### Corrected immutable run command

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/bd74b89f12eb70c68cfb4dfb68ca78742cdf5244/archive/source/tools/core_sdk_explorer/fieldpath_property_target_materialization_cp57_runner.py -o /tmp/sp_cp57_runner.py && python3 /tmp/sp_cp57_runner.py
```

Even a successful CP57 is only one subclass payload closure. `FPropertyLayoutValidated=NO`; item 2 remains OPEN; do not start UFunction/item 3 or IDA association.


## CP57 second user run — source pass, base FFieldClass names rejected by incomplete whitelist (2026-12-22)

### User run tag `20261222_041109_28033`

- The corrected source and five pinned dependencies downloaded with exact Git blob verification.
- `py_compile=PASS` for six Python files; CP57 self-test passed 10/10.
- CP37 remained the pinned 998,715,392-byte SQLite dataset with SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`, opened read-only/query-only.
- All 12 source FFields passed header, FieldClass, Name and Owner checks. All 12 exact `source+0x70` qword reads succeeded and were nonzero. Three unique target addresses were derived.
- Target names decoded correctly as:
  - `0x10D6EA680`: `Field`, referenced by one source.
  - `0x10D6EB710`: `Property`, referenced by ten sources.
  - `0x10D6EB750`: `ArrayProperty`, referenced by one source.
- The two reported failure rows were caused by the probe's hardcoded 30-name allowlist, not a read or identity collision. It incorrectly excluded the base names `Field` and `Property`. The prior CP15 full-chain report also proves the allowlist was incomplete: its ordinary FieldClass histograms include `Int16Property`, omitted from the 30-name set.
- Exact target bytes from the user report:
  - `Field`: `e5cb020000000000010000000000000001000000000000000000000000000000`; raw qwords +0x08=1 and +0x10=1.
  - `Property`: `2a2a000000000000008000000000000001800000000000000000000000000000`; raw qwords +0x08=0x8000 and +0x10=0x8001.
  - `ArrayProperty`: `4000000000000000000020000000000001802000000000000000000000000000`; raw qwords +0x08=0x200000 and +0x10=0x208001.
- The Epic API describes FFieldClass as the type object for an FField and lists Name, Id, CastFlags and ClassFlags members. Its EClassCastFlags documentation says cast flags are inherited. The observed +0x08/+0x10 pairs are consistent with candidate Id/CastFlags fields, but the exact offsets/member names remain candidates for this captured build; no offset semantics are promoted. References: [FFieldClass API](https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/FFieldClass) and [EClassCastFlags](https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/EClassCastFlags).
- Core access: 56 read requests, 0 failures, 2,575 bytes returned. Read-only mmap. No new core capture, process attach, live-memory read, IDA access/change or game-memory write.
- `CP57_FAILURE_ROWS=2`; `CP57_CONSISTENCY_STATUS=FAIL`; `CP57_STATUS=INCOMPLETE_OR_FAILED`; `FPropertyLayoutValidated=NO`. This was a false-negative allowlist failure after successful source and target reads, not a complete CP57 pass.
- Archived user-run report: `archive/reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_20261222_041109_28033.txt`, blob `9b6fc0c14777511e8d7db4905320cc3689fe9ba0`, reported 15,031 bytes, SHA-256 `090dec54c9c81b835e9ee00d5413b1faa68aaac577f7601d3d9198c12a248fe6`.
- Archived terminal log: `archive/reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_Terminal_20261222_041109_28033.txt`, blob `f448032d684b2124f289d1bcffb0e48270b1c268`, reported 22,225 bytes, SHA-256 `4078733fa16245fcef4961791f7922d4dfb2c6691a7f565eae3320844284c1e1`.
- Archived finalization receipt: `archive/reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_Finalization_20261222_041109_28033.txt`, blob `1347a27f2b755d3e923ed11e593af5921e9dd20c`.
- User's pasted transcript: `archive/reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_Chat_Receipt_20261222_041109_28033.txt`, blob `5a7eb431f47b12b5691d3cb10d33e73bbf3084ec`; normalized transcript, not byte-identical to terminal log. Automatic runner archival succeeded; root layout, unchanged j.txt and non-truncated tree passed.

### Third CP57 source revision — broader descriptor evidence, still candidate-only

- Replaced the incomplete 30-name set with all 31 non-None ordinary FFieldClass names seen in CP15's full-chain histogram, including Int16Property.
- Added separate base descriptor checks for `Field` and `Property`; they are accepted only when their FName and exact captured raw +0x08/+0x10 signatures match:
  - Field: 1 / 1.
  - Property: 0x8000 / 0x8001.
- The ordinary known-name set recognizes ArrayProperty. The code keeps qwords raw and reports +0x08/+0x10 as Id/CastFlags candidates; it does not rename captured members or promote these offsets.
- Added self-tests for the missing Int16Property name, the two base-name signatures and mismatches. Source self-test marker is now 19 cases.
- Source: `archive/source/tools/core_sdk_explorer/fieldpath_property_target_materialization_cp57.py`, commit `f33680cf32d24ae4177ee1207e41e65342be537d`, blob `34ae05b066af98d861f2630f50fe66e4d496a151`.
- Runner: `archive/source/tools/core_sdk_explorer/fieldpath_property_target_materialization_cp57_runner.py`, commit `bf664c029d5d37eec65bf813df30f06144d3cae1`, blob `a5a8354b3bbefc9593df1737cdb23ef1a1a2df4b`. It pins that exact source commit/blob and the same five CP15/CP14 dependencies.
- Guide: `archive/docs/SILVER_PALACE_SDK_FIELDPATHPROPERTY_TARGET_CP57.md`, blob `8f21acc7eb443e24ae01a1f5d4f28eeec67d2c15`.
- The source/runner/guide have been committed and read back. The third revision has NOT been executed on the user's Mac: its py_compile, 19 self-tests and actual core audit are not yet established.

Exact next command:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/bf664c029d5d37eec65bf813df30f06144d3cae1/archive/source/tools/core_sdk_explorer/fieldpath_property_target_materialization_cp57_runner.py -o /tmp/sp_cp57_runner.py && python3 /tmp/sp_cp57_runner.py
```

Stage-2 remains OPEN. `FPropertyLayoutValidated=NO`; the generic scalar/flags and remaining subclass payload matrix are still unresolved. Do not start UFunction/item 3 or IDA association.


---

## CP57 third user run — FieldPathProperty +0x70 targets validated (2026-12-22)

Run tag: \`20261222_041845_30687\`. This successful third revision supersedes the earlier two CP57 failures while retaining both failures as historical evidence.

### Execution and integrity

- Immutable runner commit \`bf664c029d5d37eec65bf813df30f06144d3cae1\`; runner blob \`a5a8354b3bbefc9593df1737cdb23ef1a1a2df4b\`.
- Immutable source commit \`f33680cf32d24ae4177ee1207e41e65342be537d\`; source blob \`34ae05b066af98d861f2630f50fe66e4d496a151\`.
- Five pinned dependencies all downloaded and matched their expected blobs: CP15 address-space, GUObjectArray, UObject relationship, UStruct ChildProperties and FField chain readers.
- \`py_compile=PASS\` for all six Python files; CP57 self-tests \`19/19 PASS\`; audit and runner both exited 0.
- The same local CP37 SQLite database was verified (998,715,392 bytes; SHA-256 \`20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0\`) and opened read-only/query-only.
- Existing \`~/sp.multikey.core\` only: 11,733,532,672 bytes, 9,736 segments, computed slide \`0x4D0000\`. Core mode was read-only mmap.

### Confirmed source-to-target mapping

All 12 CP37 FieldPathProperty source rows passed field header, FieldClass name, field name and Owner validation. Each exact \`source+0x70\` qword was read from the existing core; all 12 reads were successful/nonzero. The three unique targets were derived from these qwords, not loaded from a stored CP37 pointer table.

| Source address | Field name | CP37 Owner | +0x70 target | Decoded target name |
|---|---|---|---|---|
| \`0x789CA32B0\` | BoundPropertyPath | \`0x7912DAA10\` | \`0x10D6EB710\` | Property |
| \`0x789E25690\` | PropertyToEdit | \`0x79135DCF0\` | \`0x10D6EB710\` | Property |
| \`0x78A0A72B0\` | Property | \`0x7911AE850\` | \`0x10D6EB710\` | Property |
| \`0x78A0D1E10\` | Property | \`0x7911BF2D0\` | \`0x10D6EB710\` | Property |
| \`0x78A0D1FF0\` | Property | \`0x7911BF3B0\` | \`0x10D6EB710\` | Property |
| \`0x78A5240B0\` | Value | \`0x78A4FBB10\` | \`0x10D6EA680\` | Field |
| \`0x78A76C010\` | Attribute | \`0x791159510\` | \`0x10D6EB710\` | Property |
| \`0x78A7B1EB0\` | Property | \`0x79116A4D0\` | \`0x10D6EB750\` | ArrayProperty |
| \`0x78A7B2130\` | Property | \`0x79116A5B0\` | \`0x10D6EB710\` | Property |
| \`0x78A7B2630\` | Property | \`0x79116A770\` | \`0x10D6EB710\` | Property |
| \`0x78A7D0AB0\` | ResolveParamsProperty | \`0x79117C470\` | \`0x10D6EB710\` | Property |
| \`0x78A7F1370\` | BoundObjectProperty | \`0x791185C10\` | \`0x10D6EB710\` | Property |

### Target descriptor evidence

- \`0x10D6EA680\`: FName \`Field\`; descriptor bytes \`e5cb020000000000010000000000000001000000000000000000000000000000\`; raw qwords +0x08=1, +0x10=1. The specific captured base-descriptor signature matched.
- \`0x10D6EB710\`: FName \`Property\`; descriptor bytes \`2a2a000000000000008000000000000001800000000000000000000000000000\`; raw qwords +0x08=\`0x8000\`, +0x10=\`0x8001\`. The specific captured base-descriptor signature matched.
- \`0x10D6EB750\`: FName \`ArrayProperty\`; descriptor bytes \`4000000000000000000020000000000001802000000000000000000000000000\`; raw qwords +0x08=\`0x200000\`, +0x10=\`0x208001\`. Its name matched the CP15 observed ordinary FFieldClass-name set.
- All three targets were file-backed and decoded successfully. None is a CP37 canonical FField, CP37 exported type or UObject registry entry. No collision rows remained.
- Summary gates: \`CP57_SOURCE_FIELDS_VALIDATED=12\`; \`CP57_SOURCE_FAILURE_ROWS=0\`; \`CP57_SOURCE_SLOT_READS_OK=12\`; \`CP57_SOURCE_NONZERO_POINTERS=12\`; \`CP57_UNIQUE_TARGETS=3\`; \`CP57_TARGET_DESCRIPTORS_KNOWN_FFIELDCLASS=3\`; \`CP57_TARGET_BASE_CLASS_CANDIDATES=2\`; \`CP57_FAILURE_ROWS=0\`; \`CP57_CONSISTENCY_STATUS=PASS\`; \`CP57_STATUS=FIELD_PATHPROPERTY_PLUS_0X70_FFIELDCLASS_TARGETS_VALIDATED\`.
- Core accounting: 56 read requests, 0 read failures, 2,575 bytes returned. \`CORE_ACCESS=READ_ONLY\`; \`CORE_MODIFIED=NO\`; no new capture, process attach, live-memory read, IDA access/change or game-memory write.

### Interpretation boundary

The direct source qwords and target descriptor evidence establish that this captured \`FieldPathProperty +0x70\` slot points to FFieldClass-like descriptors named \`Field\`, \`Property\` or \`ArrayProperty\`. The two base descriptors additionally pass their captured raw-signature checks. The Unreal API's \`FFieldPathProperty.PropertyClass : FFieldClass*\` remains a supported member interpretation, but the exact API member name/offset is **not promoted** from this probe. The report explicitly retains \`CP57_PROPERTYCLASS_INTERPRETATION=SUPPORTED_CANDIDATE_ONLY; API MEMBER NAME NOT PROMOTED\`.

\`FPropertyLayoutValidated=NO\` remains unchanged. Stage 2 is still OPEN: the generic scalar/flags candidates (including +0x34/+0x38/+0x40/+0x44) and the remaining subclass payload matrix are not fully closed. UFunction/item 3 and IDA association remain unstarted/blocked.

### Archived artifacts

- Raw audit report: \`archive/reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_20261222_041845_30687.txt\`; 14,283 bytes; SHA-256 \`d71ffdaf71601cd8871f858ba550633b35504820be3b2e68b54f4f17ce5e81ef\`; Git blob \`074befe5eed6a81c83cfef20cc7c4210255e6bce\`; readback verified.
- Terminal log: \`archive/reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_Terminal_20261222_041845_30687.txt\`; 21,531 bytes; SHA-256 \`a104a184c43ccc726de95ad1a2c745d056ba7963a36b4fdf44cce627e177f5d4\`; Git blob \`fac082ab5627f3511949d6f373cb989ee171f6fc\`; readback verified.
- Finalization receipt: \`archive/reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_Finalization_20261222_041845_30687.txt\`; 1,294 bytes; SHA-256 \`cde9f7b6000b1bb830812306e4a23f4e1ce4a53e627adfe01c1729f74801f156\`; Git blob \`b6a77f56567394d65afb820a00a610bed53bdd44\`; readback verified.
- User-pasted terminal result is additionally normalized into \`archive/reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_Chat_Receipt_20261222_041845_30687.txt\`; it is not byte-identical to the local terminal log.

Runner archival finished with \`GITHUB_ARCHIVE_STATUS=SUCCESS\`, \`RUNNER_EXIT_STATUS=0\`. Final root layout was exactly \`archive/\` and \`j.txt\`; j.txt remained blob \`764560bad2fc698e137162ce0f6295f567d1f178\`; recursive tree inspection passed with 518 entries and \`truncated=false\` before this assistant's documentation update.


## CP58 FProperty common-header direct reconciliation prepared (2026-12-22)

Following the user's decision to treat UE 5.4/5.5 as an approximate working reference and skip a separate exact-version task, stage 2 continues directly. The version estimate is context only; no offsets or member names are promoted from it.

### CP58 purpose and bounded scope

- Directly re-read the existing common scalar window at each known CP37 canonical and CP38 nested FField address.
- Expected rows: 132,274 canonical + 10,784 nested = 143,058.
- For each row, reuse CP15's established 0x30-byte FField header reader to validate FieldClass, FName and Owner. Canonical Owner must be tag 1 and point to CP37 owner_type_ref; nested Owner must be tag 0 and point to CP38 owner_parent_field_ref.
- Read exactly 0x18 bytes at field-relative +0x30 and decode only as raw candidates: +0x30 u32, +0x34 i32, +0x38 u64, +0x40 u32, +0x44 i32.
- Compare direct core values to saved CP37/CP38 candidate values wherever those values exist. Missing saved candidate values are counted rather than invented.
- Reconfirm +0x34/+0x40 zeros; report +0x30 size and +0x44 offset histograms; keep +0x38 as opaque raw flags and report bit frequencies only.
- Reproduce the CP53 owner-bound control from CP37's saved scalar columns (rather than changing the prior population definition): PASS 12,845; FAIL 1 (PropertyCollector); NO_SIZE 19,880.
- No broad core scan, no new capture, no live-process memory, no IDA, no game writes, and no FProperty semantic promotion.

### CP58 immutable artifacts

- Source: archive/source/tools/core_sdk_explorer/fproperty_common_header_direct_reconciliation_cp58.py
  - Commit: 831ba641692a75f9cb34d334c07ba3f692e0a787
  - Blob: eb7c8f4aecdbf24220bead4b6e23d895d7d05311
- Runner: archive/source/tools/core_sdk_explorer/fproperty_common_header_direct_reconciliation_cp58_runner.py
  - Commit: 32e8f769edfc3a0f7553f72b206a0564d4933073
  - Blob: 250f944e0ae6adc710e6c6f5792ced971a927f98
- The runner pins five existing CP15/CP14 dependencies to commit 042a1095a7868a31bf49ca9e11f3f27646203dfc, verifies source Git blobs, runs py_compile and 18 self-test cases, then executes CP58 and automatically archives report, terminal log and finalization receipt to archive/reports/probes/.

### Exact run command

    curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/32e8f769edfc3a0f7553f72b206a0564d4933073/archive/source/tools/core_sdk_explorer/fproperty_common_header_direct_reconciliation_cp58_runner.py -o /tmp/sp_cp58_runner.py && python3 /tmp/sp_cp58_runner.py

**Status: PREPARED_NOT_RUN.** The source and runner are committed/read back. No claim is made that the user's Mac has compiled the source, passed self-tests, or completed the core audit. FPropertyLayoutValidated=NO; stage 2 remains OPEN; UFunction/item 3 and IDA association remain blocked. Next action is the user-run CP58 command above, then preserve its complete terminal result as a normalized Chat Receipt and update this worklog plus Issue #1.


## CP58 actual user run — COMPLETE / PASS (2026-12-22)

Run tag: \`20261222_044534_41439\`. The user supplied the terminal transcript via the current repository \`j.txt\`; it matches the separately archived runner output after line-ending normalization and shell-prompt removal.

- \`py_compile=PASS\` for six files; CP58 self-tests \`18/18 PASS\`; audit/runner exit 0.
- Exact CP37/CP38 inputs verified. Total 143,058 known fields: 132,274 canonical + 10,784 nested.
- Header identity + Owner checks 143,058/143,058. Scalar reads 143,058/143,058 at field+0x30, zero failures.
- Saved value comparisons: all five slots (+0x30/+0x34/+0x38/+0x40/+0x44) compared 143,058/143,058, no missing values and no mismatches (715,290 total comparisons).
- +0x34 and +0x40 are zero for all 143,058 fields.
- CP53 owner-bound profile exactly reproduced: PASS 12,845; FAIL 1 (PropertyCollector); NO_SIZE 19,880.
- +0x38 bit frequencies include bit 9=112,114; bit 30=79,510; bit 36=113,393; bit 51=111,817; bit 52=94,917; bit 56=6,709. Bit 56 is consistent with UE5.4+ CPF_TObjectPtr, increasing confidence that +0x38 is EPropertyFlags; this remains a hypothesis pending full mask validation.
- Core read-only: 393,637 read requests, zero failures. No new capture/live memory/IDA/game writes.
- Report: \`archive/reports/probes/SilverPalace_FProperty_Common_Header_CP58_20261222_044534_41439.txt\` (blob \`a84cdcaf615ac27839f8bfa20b620c34969d631c\`).
- Terminal log: \`archive/reports/probes/SilverPalace_FProperty_Common_Header_CP58_Terminal_20261222_044534_41439.txt\` (blob \`df902b1581c1f866183766299afbf2973cb6bce1\`).
- Finalization receipt: \`archive/reports/probes/SilverPalace_FProperty_Common_Header_CP58_Finalization_20261222_044534_41439.txt\` (blob \`265f3651b89c72cd032043ab0a04bf0dfbabdced\`).
- Runner automatic archival and readback passed for all three artifacts.

The current main \`j.txt\` was subsequently committed by the user as blob \`14e89f27bdb478bc3e0357b42366823d5b2cc785\` (2,711,449 bytes; commit \`deea63192361f4e3ba5417c7ae1de684c30b152a\`, “Update j.txt”). The runner's own preflight/finalization checks at run time had confirmed the prior expected blob \`764560bad2fc698e137162ce0f6295f567d1f178\`; do not overwrite or restore the user's newer j.txt without explicit instruction.

### Next subtask

CP59: validate the entire raw +0x38 bitset against the UE EPropertyFlags values. Use the user's UE5.4/5.5 working estimate; account for CPF_TObjectPtr bit 56 and 5.5 additions, count every used/unused/reserved/unknown bit, test mutual-exclusion/invariant groups, and report class-specific populations. Do not assign flag names just from frequency or a couple of examples. Keep \`FPropertyLayoutValidated=NO\` until all remaining subclass payload gates also close.


## CP59 EPropertyFlags full-mask reconciliation prepared (2026-12-22)

### Purpose and scope

Continue stage 2 directly; no separate exact-engine-version task. Use the user's approximate UE5.4/5.5 reference without promoting member names from version assumptions. CP59 checks all saved +0x38 64-bit candidates against the pinned EPropertyFlags enum.

- Inputs are CP37 read-only SQLite (132,274 canonical FFields) and CP38 read-only SQLite (10,784 nested FFields), exact sizes, hashes, schemas, manifests and row counts pinned.
- CP58 already re-read +0x30..+0x47 from the existing core for all 143,058 fields, matched all five scalar values at every row and recorded exact +0x38 bit frequencies. CP59 therefore uses only the saved CP37/CP38 databases; CORE_READS=0.
- Downloads ObjectMacros.h from pinned public source snapshot commit 57158df66100894d30bfab1ef1050c8ca62b4707, blob 4356a27f915d034143c55e2be691a0823c7ffdb5; parses EPropertyFlags directly.
- Checks one-hot flag definitions, unique bit positions, all 64 observed CP58 bit frequencies, unknown bits, UE5.4/5.5 ceiling bit 60, NativeAccessSpecifier mutual exclusion, and parameter flag implications.
- Prints per-bit totals, per-class bit profiles, full per-class mask histograms and TObjectPtr class breakdown.
- The exact-version hints for bits56–60 are reference metadata only; the engine's exact minor version/fork remains unverified.

### Immutable CP59 artifacts

- Source: archive/source/tools/core_sdk_explorer/fproperty_flags_mask_reconciliation_cp59.py
  - Commit 54d7923d56a784c9a05dd02b7e38173506d27006
  - Blob 78e5cb6ad6b371c4c8eb6a3a3af49efdc8fbddb1
- Runner: archive/source/tools/core_sdk_explorer/fproperty_flags_mask_reconciliation_cp59_runner.py
  - Commit a725b18043131fa4e60bf634e41d862c7cd5db42
  - Blob 9e24f4069a7b7383ee84dd36cfaa43d091ad4bd0
- Pinned external header:
  UnrealEngine/UnrealEngine/Engine/Source/Runtime/CoreUObject/Public/UObject/ObjectMacros.h
  at commit 57158df66100894d30bfab1ef1050c8ca62b4707, blob 4356a27f915d034143c55e2be691a0823c7ffdb5.
- Runner checks immutable blobs, runs py_compile and 24 self-tests, executes CP59, then auto-archives report, terminal log and finalization receipt. It verifies report/log/receipt byte readback and repository invariants.
- Expected current j.txt blob is pinned to 14e89f27bdb478bc3e0357b42366823d5b2cc785; root remains exactly archive/ plus j.txt.

### Exact run command

    curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/a725b18043131fa4e60bf634e41d862c7cd5db42/archive/source/tools/core_sdk_explorer/fproperty_flags_mask_reconciliation_cp59_runner.py -o /tmp/sp_cp59_runner.py && python3 /tmp/sp_cp59_runner.py

Status: PREPARED_NOT_RUN. No claim is made that the user's Mac has compiled the source, passed self-tests or audited CP37/CP38. FPropertyLayoutValidated=NO; stage 2 remains OPEN; UFunction/item 3 and IDA association remain blocked. Next action is the CP59 command above, then preserve the complete terminal output and update this worklog plus Issue #1.


## CP59 preflight failure and corrected retry preparation (2026-12-22)

### First user invocation — FAILED BEFORE DATABASE AUDIT

Run tag: `20261222_051251_51018`.

- The immutable source and pinned ObjectMacros.h both downloaded with exact blob verification. `py_compile` passed.
- The self-test exited 1 before opening CP37/CP38. The first negative enum fixture put multiple enumerators on one line; the line-oriented parser therefore emitted `Unparsed EPropertyFlags line` instead of reaching the expected non-one-hot check. The duplicate-bit fixture had the same malformed shape.
- Reviewing the rest of the source exposed two further blockers before any database audit: the sample enum omitted `CPF_ReturnParm` and `CPF_ReferenceParm` even though the implication test reads them; and `inspect_flag_rows()` referenced `name_to_value` without receiving it as an argument.
- No CP37/CP38 database was opened, no rows were audited, and no core reads/live process/IDA/game writes occurred. No mask conclusion is drawn from CP59 attempt 1.

### Failure evidence retained

The runner automatically archived and read back:
- Diagnostic report: `archive/reports/probes/SilverPalace_FProperty_Flags_Mask_CP59_20261222_051251_51018.txt`; blob `9abb3bf8cee9334f2b9f95c26c7e91b55f1acb1c`; SHA-256 `03835eb31949bfbc3dc565724d622a06e4e29558d0bf72f8d418643a8dba9e36`.
- Full terminal log: `archive/reports/probes/SilverPalace_FProperty_Flags_Mask_CP59_Terminal_20261222_051251_51018.txt`; blob `0b13c472d955feae893eeeba3ae4f52e6551137c`; SHA-256 `bba8083002b23f8d097c58e1f784fcf294839feb004ec0545dcf0d011921ae95`.
- Failure finalization receipt: `archive/reports/probes/SilverPalace_FProperty_Flags_Mask_CP59_Finalization_20261222_051251_51018.txt`; blob `e3987859fda0a48bba6885c8e567fc980842b927`; SHA-256 `c63b76cc3a1dfc690a0184681b22234156156ec8bc318eb46cb4d1915a0e8f7b`.
- Runner confirmed repository root exactly `archive/` + `j.txt`, j.txt blob `14e89f27bdb478bc3e0357b42366823d5b2cc785` unchanged, recursive tree not truncated. Preserve this user's j.txt version.

### Corrections committed and read back

1. Both negative enum fixtures now use one enumerator per line, so the one-hot and duplicate-bit checks reach their intended assertions.
2. The synthetic header now contains `CPF_ReturnParm` (bit 10) and `CPF_ReferenceParm` (bit 27), required by the parameter implication helper.
3. `inspect_flag_rows(rows, bit_to_name, name_to_value)` now receives the parsed flag-name map; the audit call passes it. A synthetic full-row-inspector test was added, bringing the self-test count to 25.
4. Assistant-side syntax and regression execution of the corrected implementation passed: `CP59_SELF_TEST=PASS`, `CP59_SELF_TEST_CASES=25`, and the new inspector integration case passed. This is not a CP37/CP38 audit and does not replace the user's full runner invocation.

Immutable corrected artifacts:
- Source: `archive/source/tools/core_sdk_explorer/fproperty_flags_mask_reconciliation_cp59.py`
  - Commit `d28be40b8686f6be906a8241c247431e536afdd8`
  - Blob `d3ddfe7dbcc8a0811ac642bcc143c89c00a811fc`
- Runner (pins the corrected source commit/blob and unchanged pinned header):
  - Commit `01757c2e1dc212d59e2205fed8c48199fe27c8c0`
  - Blob `09f121d049405e8e9f2d23cf3d2ce7304268a357`
- Guide: `archive/docs/SILVER_PALACE_SDK_FPROPERTY_FLAGS_MASK_CP59.md`
  - Commit `cdfa6eced1001f57513e87fde57dc280eb30de09`
  - Blob `db536e07ac27f06b87646889a06d43072d63d7d9`

Corrected runner remains PREPARED_NOT_RUN on the user's Mac. Next action is the immutable command in the updated CP59 guide. On a user run, confirm py_compile, all 25 self-tests, then inspect every CP59 audit gate and archive readbacks before any semantic conclusion. `FPropertyLayoutValidated=NO`; roadmap item 2 remains OPEN; UFunction/item 3 and IDA association remain blocked.


## CP59 actual user run — full +0x38 mask reconciled; ReferenceParm contract anomaly OPEN (2026-12-22)

Run tag: `20261222_052405_55097`.

### Execution and input verification

- Corrected immutable source commit/blob: `d28be40b8686f6be906a8241c247431e536afdd8` / `d3ddfe7dbcc8a0811ac642bcc143c89c00a811fc`.
- Corrected immutable runner commit/blob: `01757c2e1dc212d59e2205fed8c48199fe27c8c0` / `09f121d049405e8e9f2d23cf3d2ce7304268a357`.
- `py_compile=PASS`; all `25/25` self-tests passed, including 3 negative cases; self-test exit 0.
- CP37/CP38 files passed byte-size, SHA-256, schema, manifest and row-count checks; SQLite read-only/query-only.
- Audit processed 132,274 canonical + 10,784 nested FFields = 143,058. No core reads, no live process, no IDA, no game writes, no new capture.
- Audit exit 1 / runner exit 1 because its parameter-flag contract gate found inconsistencies; this is a completed data audit with a reported consistency failure, not a Python exception or self-test failure.

### What passed

- All 64 bit-frequency counts match CP58's direct reads exactly; mismatches=0.
- Pinned header: 60 enum entries including CPF_None; 59 nonzero one-hot bits; highest defined bit 61.
- No unknown set bits; no bits outside the chosen UE5.4/5.5 profile (0–60).
- NativeAccessSpecifier mutual-exclusion conflicts=0.
- +0x38 supports an EPropertyFlags-compatible 64-bit mask.
- Used bits are 0–11, 13–19, 21, 24–25, 27–34, 36, 39–44, 46–56. Highest used bit=56.
- CPF_TObjectPtr bit 56 count=6,709. Zero-mask fields=6,615; nonzero=136,443; unique class/mask pairs=3,183; unique raw masks=2,039.

### Unresolved ReferenceParm contract inconsistency

- Bit 27 / CPF_ReferenceParm appears in 4,828 rows.
- CP59 applies the header contract that CPF_ReferenceParm should also carry CPF_Parm (bit 7) and CPF_OutParm (bit 8).
- Its displayed first 100 examples all lack one or both required companion bits; the samples shown have neither bit 7 nor bit 8. The diagnostic array is capped at 100, so `PARAMETER_FLAG_IMPLICATION_FAILURES=100` is a sample-cap count, **not an exact population count**. Exact rows missing Parm, OutParm, or both remain unknown.
- The pinned ObjectMacros.h at commit `57158df66100894d30bfab1ef1050c8ca62b4707`, blob `4356a27f915d034143c55e2be691a0823c7ffdb5`, explicitly comments on CPF_ReferenceParm: “Value is passed by reference; CPF_OutParam and CPF_Param should also be set.” The contract must not be deleted to force PASS.
- CP59 aggregate `CP59_FAILURE_ROWS=1`; `CP59_CONSISTENCY_STATUS=FAIL`. It is not evidence that the dump or +0x38 slot is corrupt. Need classify flagged rows by canonical/nested kind, exact Owner object class/name, field class, flag combination, and nested parent context before assigning cause.
- In particular, determine whether CPF_ReferenceParm-only rows are owned by Function/DelegateFunction/SparseDelegateFunction or by ordinary Class/ScriptStruct owners. CP37 stores `owner_type_ref` and joins it to `sdk_type.name/object_class/source_category`; CP38 nested rows point to their parent FField. Use these existing relations rather than a new core/live/IDA probe.

### Archived evidence

Runner archived and byte-readback verified:
- Report: `archive/reports/probes/SilverPalace_FProperty_Flags_Mask_CP59_20261222_052405_55097.txt`; blob `85de2e3a7d30bfc7416e4ee255f25b9608332e4a`; SHA-256 `a1c68894dc7e3b6b56de3966c378297dee2fa239bd719fbd4c3521d4da2d5665`.
- Terminal log: `archive/reports/probes/SilverPalace_FProperty_Flags_Mask_CP59_Terminal_20261222_052405_55097.txt`; blob `65b59fd1ce41463197746f9fe334c49593e39ba6`; SHA-256 `6b45497e96045097d9ddd6b6c94c429dd82056d6e6dbf140ec14d461c090c8af`.
- Finalization receipt: `archive/reports/probes/SilverPalace_FProperty_Flags_Mask_CP59_Finalization_20261222_052405_55097.txt`; blob `1d9c917be9749d2783caf4924804f4c13f385b4e`; SHA-256 `c33384d79e51da935f079f5db53508a30112c3fee40d1b83b082ba455f955711`.
- Runner finalization confirmed root exactly `archive/` + `j.txt`, j.txt blob `14e89f27bdb478bc3e0357b42366823d5b2cc785` unchanged, recursive tree not truncated.

### Correct interpretation and next action

Earlier assistant wording that the ReferenceParm implication was an over-strict/unsupported rule was incorrect. The pinned header itself specifies the companion flags, so preserve the contract. The exact anomaly population and owner context must be extracted with a focused CP37/CP38-only diagnostic before changing any mask or gate. CP59's current `PARAMETER_FLAG_IMPLICATION_FAILURES=100` reporting cap must not be reused as a total.

Stage 2 remains OPEN; `FPropertyLayoutValidated=NO`; UFunction/item 3 and IDA association remain blocked. Next bounded diagnostic: exact ReferenceParm flag-combination counts and Owner/parent classification using existing CP37/CP38 SQLite only.


## CP60 prepared — exact CPF_ReferenceParm owner and nested-parent context diagnostic (2026-12-22)

### Goal

CP59 completed the full +0x38 EPropertyFlags mask audit and matched its complete bit-frequency vector to CP58, but reported at least 100 rows that violated the pinned CPF_ReferenceParm companion-flag comment. The earlier CP59 sample cap meant the exact anomaly count and owner distribution were not known. CP60 is a diagnostic over the existing CP37/CP38 SQLite databases only; it does not change or suppress the CP59 contract.

### Implementation

- Source: `archive/source/tools/core_sdk_explorer/fproperty_referenceparm_owner_context_cp60.py`; commit `82cc29797b02f2d33d9925bfe2d9b691e17670a0`; blob `f6a0e4c6e9bd0a5d8704a18a21a51da75d09c87a`.
- Runner: `archive/source/tools/core_sdk_explorer/fproperty_referenceparm_owner_context_cp60_runner.py`; final commit `f3bb874400a84d1a6af74b0329c842ac2bad263b`; blob `586b51b71a2f6219ea326852bf53aa16229adcba`.
- Guide: `archive/docs/SILVER_PALACE_SDK_FPROPERTY_REFERENCEPARM_CONTEXT_CP60.md`.
- CP60 pins the exact CP37/CP38 sizes and SHA-256 values already established in CP47/CP56/CP58, the CP59 helper source commit/blob, and the same pinned upstream `ObjectMacros.h` commit/blob used by CP59.
- All 132,274 canonical CP37 fields resolve `owner_type_ref` into `sdk_type`, including owner name, object class and source category.
- All 10,784 CP38 nested fields resolve their owner-parent FField through the canonical CP37 address map. Their CP38 parent/slot relation is checked against the exact nested Owner pointer. CP37 and CP38 are separate SQLite databases; they are opened separately and linked in Python via the validated CP37 canonical map, not with an invalid cross-database SQL JOIN.
- CP60 reports exact Parm/OutParm/ReturnParm combinations, canonical/nested and FieldClass distributions, all owner-context groups, and every contract-anomaly row without the earlier 100-row sample cap.
- Contract anomalies are diagnostic findings, not CP60 processing failures. CP60 exits 0 only when the exact CPF_ReferenceParm population reconciles to CP59's 4,828 rows and all CP37/CP38 Owner/parent/slot contexts resolve. The report still states explicitly whether contract anomalies remain.

### Pre-run checks

- Local CP60 source py_compile: PASS; exact local Git blob matches the committed GitHub source.
- Local CP60 runner py_compile and module initialization: PASS; exact local Git blob matches the committed GitHub runner.
- The earlier assistant-side note claimed 22/22 synthetic tests passed, but the first actual macOS run exposed that the fixture failed at the parser's 45-entry minimum before the suite completed. That claim is superseded by the documented failure and corrected fixture below.
- The actual CP37/CP38 audit has NOT been run yet. No exact ReferenceParm anomaly count or owner distribution is claimed.
- Runner verifies both Python source blobs and the pinned ObjectMacros header, compiles both Python files, runs all self-tests, and automatically archives the report, terminal transcript and finalization receipt with Git blob/byte readback. It also checks root layout, unchanged `j.txt`, and `truncated=false` on the recursive tree.

### Inputs and scope

CP37: `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`, 998,715,392 bytes, SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`.

CP38: `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite`, 53,800,960 bytes, SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`.

The exact user command is in the CP60 guide. Scope is read-only CP37/CP38 SQLite only; no core reads, new capture, live process, IDA, game writes or database mutation.

`FPropertyLayoutValidated=NO` remains; item 2 is OPEN. Do not start UFunction/item 3 or IDA association until all FField/FProperty layout gates close.


## CP60 first actual user invocation failed before SQLite; synthetic header fixture corrected (2026-12-22)

### User run — tag 20261222_054523_62883

The user ran the first CP60 runner. Preserve this as a preflight failure, not a database audit.

- Repository preflight passed: root exactly \`archive/\` + \`j.txt\`; j.txt blob \`14e89f27bdb478bc3e0357b42366823d5b2cc785\`; recursive tree \`truncated=false\`.
- CP60 source, CP59 helper and pinned ObjectMacros header downloaded with exact Git blob matches.
- \`py_compile=PASS\` for both Python files.
- CP60 self-test exited 1 immediately in \`parse_reference_flags_header(header)\`: the synthetic fixture had only five entries, while the shared CP59 parser enforces \`line_count >= 45\`. Error: \`Unexpectedly small EPropertyFlags enum: 5 entries\`.
- **The failure occurred before CP37 or CP38 SQLite was opened.** No database rows were audited; no owner distribution or exact contract-anomaly count is available. No core read, new capture, live process, IDA or game write occurred.
- Runner automatically archived and read back report blob \`8fcd070c59ea56bf5b16058fef5c1158685778b7\`, terminal blob \`c042cebe4f9ec487dfe01db2ec0af27cb876b331\`, and finalization receipt blob \`c549a8a596f9b0a3dfd170e63d755d272e9e935c\`.
- The user-pasted full output is separately preserved as a normalized Chat Receipt (not byte-identical local output): \`archive/reports/probes/SilverPalace_FProperty_ReferenceParm_Owner_Context_CP60_Failed_Run_Chat_Receipt_20261222_054523_62883.txt\`, blob \`0103887a73b176366ea36b7f5074250ede317fcf\`.
- j.txt remained unchanged at blob \`14e89f27bdb478bc3e0357b42366823d5b2cc785\`; root/tree invariants passed at runner finalization.

### Root cause and correction

The production CP59 parser is intentionally strict and was not wrong. The CP60 synthetic header was under-specified: it tested required flag constants with only five enum entries, contradicting the parser's 45-entry minimum.

- Corrected source: \`archive/source/tools/core_sdk_explorer/fproperty_referenceparm_owner_context_cp60.py\`; commit/blob \`996f7a93678a84d095781e44ee0a25c6bb87dc32\` / \`5987e72f12924b19a5347bcd5b0c5feafdd20536\`.
- The positive synthetic header now contains 45 distinct entries, including CPF_None and CPF_Parm/OutParm/ReturnParm/ReferenceParm. The filler flags are one-hot and skip bits 6, 7, 8, 10 and 27.
- The negative header is derived from the same valid 45-entry fixture and changes only CPF_Parm from 0x80 to 0x40. Bit 6 is left unused so the shared parser reaches the intended required-flag mismatch rather than a duplicate-bit error.
- The production parser and its minimum 45-entry condition are unchanged.
- Isolated parser-fixture verification: 45 enum entries, 44 distinct nonzero bits, positive parse PASS, negative fixture parsed structurally and reached the expected CPF_Parm value mismatch. This is a fixture-level check, **not** a full CP60 self-test suite or actual database audit.
- Corrected runner: \`archive/source/tools/core_sdk_explorer/fproperty_referenceparm_owner_context_cp60_runner.py\`; commit/blob \`2d109fbeee15f352a451b538501d845e4fd4692c\` / \`23312a413592fe54e3f33900699b100ee923ef4f\`. It pins the corrected source. It still verifies the CP59 helper and ObjectMacros header blobs, compiles both source files, runs 23 self-tests, then audits CP37/CP38 and archives evidence automatically.

### Next action and gates

Use the exact command in \`archive/docs/SILVER_PALACE_SDK_FPROPERTY_REFERENCEPARM_CONTEXT_CP60.md\` for the corrected runner. The corrected Mac-side compile and 23/23 test pass are not yet established; the actual CP37/CP38 audit remains NOT RUN.

\`FPropertyLayoutValidated=NO\`; roadmap item 2 remains OPEN. UFunction/item 3 and IDA association remain blocked. No user databases, core files or game state were modified.


### Independent verification of corrected CP60 self-test logic

After preparing the corrected source/runner, an independent Python harness reproduced the CP60 helper/parser logic, the 45-entry synthetic header, all 23 self-test assertions, and the separate in-memory CP37/CP38 SQLite fixtures.

- Result: 23/23 checks passed.
- The positive header parsed 45 entries with 44 distinct nonzero one-hot bits. The negative header retained all 45 entries and reached the intended CPF_Parm value mismatch.
- Separate database fixtures validated canonical owner resolution, nested parent and slot resolution, exact combination counts and owner grouping; four database-relationship failure scenarios were correctly rejected.
- This is an independent harness of the CP60 self-test logic, **not** a claim that the exact pinned CP60 script or macOS runner has been executed after correction. The next user runner invocation must still pass its own py_compile and 23 self-tests before opening the real databases.


### CP60 actual user execution and exact anomaly classification — 20261222_055708_67488 (2026-12-22)

The corrected immutable CP60 runner was executed successfully on the user's Mac. This supersedes the pending-run status recorded above.

- Exact runner result: exit 0. CP59 helper + CP60 source `py_compile=PASS` (2/2); exact CP60 self-test `PASS` (23/23, including four negative cases); audit exit 0; consistency PASS.
- Pinned DB identity verified: CP37 SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`; CP38 SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`. Populations: CP37 132,274 canonical fields; CP38 10,784 nested FFields; total 143,058.
- Exact ReferenceParm count: 4,828, matching CP59. All 4,828 are canonical rows; none is nested. Owner contexts reconcile: 4,171 distinct owner-context groups overall, 84 anomaly owner-context groups.
- Companion-flag combinations: 119 `Parm=0/OutParm=0/ReturnParm=0`; 22 `Parm=1/OutParm=0/ReturnParm=0`; 4,556 `Parm=1/OutParm=1/ReturnParm=0`; 131 `Parm=1/OutParm=1/ReturnParm=1`. Result: 4,687 contract-valid rows and 141 anomalies (119 missing both Parm and OutParm; 22 missing OutParm only). No anomaly row carries ReturnParm.
- All 141 anomalies are canonical fields whose owner source category is `UFUNCTION` and owner class is `Function`. They span 84 unique owner Function addresses; all 141 owner identities resolve. No anomaly row has a nested parent/slot context.
- The 119 missing-both rows are all ArrayProperty, spanning 62 owner Functions. Field names: 52 `K2Node_MakeArray_Array`, 63 `CallFunc_*` generated output/temporary names, and 4 `Temp_object_Variable`. Naming strongly suggests Blueprint-generated local/temporary fields, but that is an interpretation, not a proven explanation for the raw flag assignment.
- The 22 Parm-without-OutParm rows span 22 distinct owner Functions: 14 StructProperty, 6 ArrayProperty, 2 TextProperty. All 22 carry `CPF_ConstParm=0x2` and `CPF_Parm=0x80`, but lack `CPF_OutParm=0x100`. They are const-qualified reference parameters according to these flags. The pinned ObjectMacros header's CPF_ReferenceParm comment still explicitly expects both CPF_OutParam and CPF_Param, so they remain contract anomalies under this pinned contract.
- Do not merge the two anomaly populations or suppress/rename bits. The public pinned header is a working contract only; the shipping fork's exact source/version remains unverified.
- Full report: `archive/reports/probes/SilverPalace_FProperty_ReferenceParm_Owner_Context_CP60_20261222_055708_67488.txt`, 659,348 bytes, SHA-256 `29c27d03b107709bae4007ddaa309be839bc78794afe49095b3c0e0b6804d10d`, Git blob `ae2ad69334ba86314718d45931a5b333063afdcb`.
- Runner terminal log: `archive/reports/probes/SilverPalace_FProperty_ReferenceParm_Owner_Context_CP60_Terminal_20261222_055708_67488.txt`, 4,882 bytes, SHA-256 `1293920a4cf3a053a0d2dadb3778e099d6aa2facf9c013f4b5d42d34ab4770a5`, Git blob `9df354cdebd534a6e641910f6544422e193c3d76`.
- Finalization receipt: `archive/reports/probes/SilverPalace_FProperty_ReferenceParm_Owner_Context_CP60_Finalization_20261222_055708_67488.txt`, Git blob `920429019250a417c41071e64fc9b53448b2a74f`. The user's pasted terminal output is separately preserved as normalized chat receipt `archive/reports/probes/SilverPalace_FProperty_ReferenceParm_Owner_Context_CP60_Chat_Receipt_20261222_055708_67488.txt` (not byte-identical to the local terminal log).
- Runner finalization verified root exactly `archive/` + `j.txt`, unchanged `j.txt` blob `14e89f27bdb478bc3e0357b42366823d5b2cc785`, complete recursive tree (`truncated=false`), and successful report/log/receipt GitHub readback.

Status remains `FPropertyLayoutValidated=NO`; roadmap item 2 is OPEN. CP60 is a complete diagnostic with contract anomalies, not a property-layout validation. Do not start UFunction/item 3 or IDA association yet. Next bounded investigation: explain the two distinct raw-flag populations using existing saved evidence only; no new core capture, live process, IDA or game writes.


### CP60 source-origin review — 2026-12-22

Source review completed using the pinned upstream snapshot `57158df66100894d30bfab1ef1050c8ca62b4707`. This was a code/documentation review only: no SQLite/core reads, no database changes, no live process, no IDA, and no game writes.

**119 missing-both rows: mechanism confirmed.**
- KismetCompiler.cpp blob: `dbb43540a49a59d27aa525cdd1ef66026c8a8451`.
- `CreateLocalVariablesForFunction()` creates `Context.Locals` and `Context.EventGraphLocals` with `CPF_None` while passing `bPropertiesAreParameters=true` into `CreatePropertiesFromList()` (source lines 1659–1673).
- The ArrayProperty branch in `CreatePropertiesFromList()` adds `CPF_ReferenceParm`; it adds `CPF_OutParm` only if incoming `PropertyFlags` contains `CPF_Parm` (around lines 1493–1518).
- This yields ReferenceParm-only local array properties, exactly matching all 119 CP60 rows. They are all ArrayProperty; names include 52 `K2Node_MakeArray_Array`, 63 `CallFunc_*`, and 4 `Temp_object_Variable`; they span 62 owner Functions.
- Interpretation: this is a compiler-generated local-array property pattern, not evidence that the SQLite flags are corrupt. Keep raw flags unchanged; revise the audit classification so these local fields are not mistaken for ordinary CPF_Parm parameter defects.

**22 Parm+ConstParm+ReferenceParm rows without OutParm: UHT Net/RPC path matches, but owner proof remains pending.**
- UhtFunctionParser.cs blob: `f6d2e9f16199c744085cf7fe417850d42bd083c3`. It chooses `ReplicatedParameter` for functions with `EFunctionFlags.Net` and later adds `CPF_Parm` (around lines 628–640).
- UhtPropertyParser.cs blob: `fa93216c695b2bda9a27b3b149570976dc3e57e8`. When parsing '&', the RegularParameter path adds OutParm; the ReplicatedParameter path adds ReferenceParm without OutParm. Const is independently recorded as ConstParm.
- This is an exact implementation path for the 22 observed flag combinations. Their owner names are Server*/Client*/NetMulticast_* and therefore strongly resemble RPC functions.
- But CP60 did not inspect UFunction FunctionFlags. Existing CP39 left `FunctionFlagsValidated=NO`; the owner names are not proof of `FUNC_Net`. Do not promote the 22 to row-level confirmed RPC cases yet.
- Their extra bit `0x0010000000000000` is `CPF_NativeAccessSpecifierPublic`, a property flag, not `FUNC_Net`.

**Contract interpretation.** Keep all 141 raw mismatches visible. They are two distinct implementation patterns: 119 source-explained local arrays and 22 source-matched but not yet owner-verified UHT Net/RPC const-reference parameters. Do not clear, rename, or suppress CPF_ReferenceParm. Do not start UFunction/item 3 or IDA association as part of this source review.

Detailed source notes and paths are in `archive/reports/probes/SilverPalace_FProperty_ReferenceParm_Origin_Source_Analysis_20261222.txt` and in the updated CP60 guide.

Stage 2 remains OPEN; `FPropertyLayoutValidated=NO`. Next later decision: retain the 22-owner FUNC_Net proof as explicitly unverified until item sequencing permits that metadata validation.


## CP61 prepared — object/class/interface/weak/soft/lazy/delegate reference-target semantics (2026-12-22)

### Goal and rationale

Continue roadmap item 2 without starting UFunction/item 3. CP53/CP37 already resolve registry-reference candidate slots to exact UObject registry addresses and allowed object-class families, but deliberately leave the semantic member names unpromoted. This CP61 pass tests those existing targets against pinned Unreal type declarations and checks one previously unclassified slot: `SoftClassProperty +0x78`.

CP53 showed `SoftClassProperty +0x78 NONZERO_ROWS=49 UNIQUE_RAW_VALUES=25`, but its `REGISTRY_SLOTS` map included only SoftClassProperty +0x70. Thus +0x78 was retained as opaque, not guessed as a target. Pinned `UnrealType.h` at commit `57158df66100894d30bfab1ef1050c8ca62b4707`, blob `6390b9fba64668ba1123cc6667759b5e9a5ed885`, declares `FSoftClassProperty::MetaClass` at line 3566, inherited `FObjectPropertyBase::PropertyClass` at line 2789, `FClassProperty::MetaClass` at line 3481, `FInterfaceProperty::InterfaceClass` at line 3647, and delegate `SignatureFunction` members at lines 6503/6574. This is source evidence for candidate labels, not a row-level proof by itself.

### CP61 immutable source and runner

- Source: `archive/source/tools/core_sdk_explorer/fproperty_reference_target_semantic_audit_cp61.py`
  - Commit: `7ed832fd4c79705c75e323dbf08647a47a05a7dc`
  - Git blob: `1649e1285dc156381f39e60c4f8c32256d888522`
- Runner: `archive/source/tools/core_sdk_explorer/fproperty_reference_target_semantic_audit_cp61_runner.py`
  - Commit: `cad02427ca75fe0ea9d6960feaa22fe7a362b48e`
  - Git blob: `fe30b533e968605032e72a425fe5583983f63c8e`
- Guide: `archive/docs/SILVER_PALACE_SDK_FPROPERTY_REFERENCE_TARGETS_CP61.md` (committed with the CP61 preparation record).

### Inputs, scope, and checks

- CP37 only: `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`; expected 998,715,392 bytes and SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`.
- Manifest: `silver-palace-core-sdk-property-refs/1`; expected 40,639 sdk_type, 132,274 sdk_field and 234,149 sdk_property_ref rows; exact CP32 provenance is checked.
- The target index is built entirely from the already saved 59,518 CP37 registry-reference rows plus 40,639 exported sdk_type rows. CP61 does not read a new address from core or memory.
- Known object/class/soft/interface/weak/lazy/delegate slots are checked against exact CP37 `REGISTRY_TYPE_REFERENCE` rows, expected non-null/null counts, candidate raw address, allowed target class, and target name.
- The new SoftClassProperty +0x78 candidate is checked for all 49 source rows. Its addresses are resolved from existing CP37 target indices; unresolved targets are counted and shown, not silently omitted. Expected target family is UClass-derived classes (Class / BlueprintGeneratedClass / WidgetBlueprintGeneratedClass).
- Read-only SQLite: `mode=ro`, `PRAGMA query_only=ON`. No database writes.
- Runner performs immutable source blob check, `py_compile`, 13 self-tests, and CP37 hash/schema/count gates before the database audit.
- It auto-archives the report, terminal log and finalization receipt to `archive/reports/probes/` and checks readbacks plus root/j.txt/tree invariants.

### Status and command

**PREPARED_NOT_RUN.** The assistant's current environment is network-isolated, so a separate local py_compile/self-test run could not be performed here. The exact macOS runner must report its compile and all 13 self-tests as PASS before opening CP37. Do not treat preparation or the pinned upstream declaration as an audit result.

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/cad02427ca75fe0ea9d6960feaa22fe7a362b48e/archive/source/tools/core_sdk_explorer/fproperty_reference_target_semantic_audit_cp61_runner.py -o /tmp/sp_cp61_runner.py && python3 /tmp/sp_cp61_runner.py
```

No new core capture, core reads, live-process access, IDA, game writes or SQLite mutation in this preparation. `FPropertyLayoutValidated=NO`; item 2 OPEN; UFunction/item 3 and IDA association remain blocked. Next action is the user's one-command CP61 run, then inspect all 49 SoftClass MetaClass candidates and every known-slot reconciliation result before deciding what remains in the payload matrix.


## CP61 first user execution — probe-source defect found and corrected (2026-12-22)

### First-run evidence

The user executed CP61 with tag `20261222_062136_76118`.

- Scope markers: `ROADMAP_ITEM=2_FField_FProperty`, `SCOPE=READ_ONLY_CP37_SQLITE_ONLY`, `CORE_READS=0`, `LIVE_PROCESS=NO`, `IDA_ACCESS=NO`, `GAME_MEMORY_WRITE=NO`.
- Immutable source download was verified against the then-current source commit/blob.
- `py_compile=PASS`.
- The original 13 self-tests passed, including one negative conflict test.
- The actual audit exited 1 at `audit_database()`, line 249: `NameError: name 'target_unique_sets' is not defined`.
- Static review found a second uninitialized local, `unresolved_soft_samples`, which would have raised later in the unresolved-target path. No SoftClass +0x78 mapping or CP61 semantic finding can be claimed from this run.
- The failure report is diagnostic only: `archive/reports/probes/SilverPalace_FProperty_Reference_Target_Semantic_CP61_20261222_062136_76118.txt`, 347 bytes, SHA-256 `1531aba67faca44485b6c3fcce711753bf5679c3d61ae56329cf945fa3fcfb6a`, Git blob `a882c3662963bed7207bf3d5c7e81950967fe077`.
- Full terminal log: `archive/reports/probes/SilverPalace_FProperty_Reference_Target_Semantic_CP61_Terminal_20261222_062136_76118.txt`, 2,841 bytes, SHA-256 `dcf487f88d082da191b17d45f666e36276ced2b421eaf4d12579c5af6d15f4ba`, Git blob `99cc4943652ade25ffeb0877ae793851ccf7347a`.
- Finalization receipt: `archive/reports/probes/SilverPalace_FProperty_Reference_Target_Semantic_CP61_Finalization_20261222_062136_76118.txt`, Git blob `ef58cc07221c3cbf94e2a622ec84b5b626803d18`.
- The runner archived report, terminal log and receipt and verified all readbacks. `GITHUB_ARCHIVE_STATUS=SUCCESS_WITH_PROBE_FAILURE`. Root layout, unchanged `j.txt` blob `14e89f27bdb478bc3e0357b42366823d5b2cc785`, and non-truncated tree all passed.

### Corrected immutable revision

- Corrected source: commit `8ee76171dc2a7b2d981d488d2ff41b572e8a8d2f`, blob `d7def513d865ad73597b38ecb448574038169029`.
- The source now creates both tracking containers before the audit loops through the helper `new_audit_tracking()`: a `collections.defaultdict(set)` for unique targets and a list for unresolved samples.
- The self-test suite now has 14 cases; its new regression check validates both initialized containers.
- Corrected runner: commit `0178c09fb5df8e1411a9a433c611d583129e2be3`, blob `1562cbb5a4aaff64dff62e63e24057da368d117d`. It pins the corrected source commit/blob and requires the explicit `CP61_SELF_TEST_CASES=14` line before it opens CP37.
- Both corrected files were read back from `main`. The current recursive tree was complete (`truncated=false)); root remained exactly `archive` and `j.txt`; `j.txt` blob was unchanged.

### Current state / next action

**CORRECTED_RUNNER_READY_NOT_YET_EXECUTED.** The first CP61 run is a probe-code failure, not a CP37 semantic result. The next action is to rerun using the immutable corrected runner URL in `SILVER_PALACE_SDK_FPROPERTY_REFERENCE_TARGETS_CP61.md`, then review the full report. Keep `FPropertyLayoutValidated=NO`; do not start UFunction/item 3, CP38, core, live process, or IDA. CP61 remains restricted to the saved CP37 SQLite database in read-only mode.


## CP61 successful corrected execution — reference-target/member audit complete (2026-12-22)

User-run tag: `20261222_062718_78112`. This successful run supersedes the prior prepared/failed/ready states while retaining those entries as history.

### Execution and integrity

- Corrected immutable source commit/blob verified: `8ee76171dc2a7b2d981d488d2ff41b572e8a8d2f` / `d7def513d865ad73597b38ecb448574038169029`.
- Runner source commit/blob: `0178c09fb5df8e1411a9a433c611d583129e2be3` / `1562cbb5a4aaff64dff62e63e24057da368d117d`.
- `py_compile=PASS`; CP61 self-test PASS, 14 cases including one negative; audit exit 0.
- CP37 verified: 998,715,392 bytes; SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`; counts `sdk_type=40,639`, `sdk_field=132,274`, `sdk_property_ref=234,149`. SQLite is `mode=ro`, `PRAGMA query_only=ON`.
- Target index consists of 59,518 registry-reference rows and 40,639 sdk_type rows, yielding 43,151 unique target addresses.
- Strict scope: CP37 SQLite only; CORE_READS=0; no new core capture, no live process, no IDA, no game writes, no DB writes.

### Existing reference slots

Every existing known slot reconciled to its exact non-null CP37 registry relation and allowed target class, with no failures. Total typed non-null rows checked: 22,606.

| Field class / slot | Rows | Non-null | Null | Unique targets |
|---|---:|---:|---:|---:|
| ClassProperty +0x70 PropertyClass | 746 | 746 | 0 | 3 |
| ClassProperty +0x78 MetaClass | 746 | 746 | 0 | 191 |
| DelegateProperty +0x70 SignatureFunction | 244 | 244 | 0 | 102 |
| InterfaceProperty +0x70 InterfaceClass | 124 | 124 | 0 | 40 |
| LazyObjectProperty +0x70 PropertyClass | 6 | 6 | 0 | 4 |
| MulticastInlineDelegateProperty +0x70 SignatureFunction | 857 | 857 | 0 | 574 |
| MulticastSparseDelegateProperty +0x70 SignatureFunction | 40 | 40 | 0 | 40 |
| ObjectProperty +0x70 PropertyClass | 18,601 | 18,568 | 33 | 2,058 |
| SoftClassProperty +0x70 PropertyClass | 49 | 49 | 0 | 1 |
| SoftObjectProperty +0x70 PropertyClass | 433 | 433 | 0 | 122 |
| WeakObjectProperty +0x70 PropertyClass | 793 | 793 | 0 | 203 |

The ObjectProperty null population (33) is preserved and matches the expected null count; it was not treated as an unresolved pointer. Typed relations for all non-null rows passed exact-address, validation/raw-target status, class-family and nonempty-name checks. Total 22,606 non-null references.

### Newly classified SoftClassProperty +0x78

- 49 source rows; 49 non-null; 0 null.
- 49 resolved from the combined existing CP37 target index; 0 unresolved.
- 25 distinct target addresses; class distribution is `Class=49`.
- Identity origin distribution: 44 target addresses are available in both registry-reference and sdk_type sources; 5 are available only in sdk_type.
- 12 of the 25 unique addresses overlap the ClassProperty +0x78 MetaClass target set.
- Existing typed registry relations already present for SoftClassProperty +0x78: 0. Resolution used exact raw pointer addresses against the CP37 index and did not insert/update any `sdk_property_ref` row.
- With the pinned Unreal `FSoftClassProperty::MetaClass` declaration (UnrealType.h commit `57158df66100894d30bfab1ef1050c8ca62b4707`, blob `6390b9fba64668ba1123cc6667759b5e9a5ed885`, line 3566), the 49/49 UClass-object targets strongly corroborate the +0x78 MetaClass member mapping for the captured build.

### CP61 final result and artifacts

- `CP61_CONSISTENCY_STATUS=PASS`.
- `CP61_FAILURE_ROWS=0`.
- `CP61_SOFTCLASS_METACLASS_STATUS=RESOLVED`.
- `CP61_STATUS=REFERENCE_TARGET_MEMBER_AUDIT_COMPLETE`.
- Full report: `archive/reports/probes/SilverPalace_FProperty_Reference_Target_Semantic_CP61_20261222_062718_78112.txt`; 6,786 bytes; SHA-256 `80db2b2bd644f4d97e0b4fd22178b5d21d7ead5a7a98e740eda458d1c65814a8`; Git blob `8e01b39645c773d2ba8c2080222b67245bd1f62f`; commit `147174ada92a189be800a4f2db9355b12c5ba724`.
- Terminal log: `archive/reports/probes/SilverPalace_FProperty_Reference_Target_Semantic_CP61_Terminal_20261222_062718_78112.txt`; 2,373 bytes; SHA-256 `bd0a014b4c2934463cc765cafb09d269e73eeb72ae9a72b645416432db557919`; Git blob `79640e7aa227e229fc60b0b17b6dc5fd557094b7`; commit `37b353bf857ef7dc3269ead6d6789fe442c55148`.
- Finalization receipt: `archive/reports/probes/SilverPalace_FProperty_Reference_Target_Semantic_CP61_Finalization_20261222_062718_78112.txt`; 1,620 bytes; SHA-256 `65f40f099949eb0bca5e381df723514e8aee672dfc390b2959c048615e5ee412`; Git blob `c1c9fda7a73f9c992cfe44a5245dd9dc6d55541f`; commit `9b5793793cae33f7bc8fa20bba350a5150118d9a`.
- All report/log/receipt readbacks were verified. Runner reports `GITHUB_ARCHIVE_STATUS=SUCCESS`; root exactly `archive` + `j.txt`; j.txt blob `14e89f27bdb478bc3e0357b42366823d5b2cc785` unchanged; recursive tree not truncated.
- User-pasted terminal output is separately archived as a normalized Chat Receipt, not byte-identical to the local terminal log.

### Next step / unchanged gate

CP61 closes only the scoped reference-target/member audit. It does **not** close the full FField/FProperty layout stage. Keep `FPropertyLayoutValidated=NO` and roadmap item 2 OPEN. Next bounded action: inventory unresolved subclass payload/common-header evidence and validate remaining candidate semantics from saved CP37/CP38 metadata, especially flags and the unresolved +0x34/+0x40/+0x44 common-header slots, without inferring member names from repeated zero or offset patterns. No UFunction/item 3, core/live-process, IDA or game writes until all Stage 2 gates close.


## CP62 prepared — OptionalProperty value-child / ValueProperty correlation (2026-12-22)

### Why this next bounded stage

CP61 closes the scoped reference-target audit, but Stage 2 still has subclass payload coverage gaps. CP53 already showed 35 canonical `OptionalProperty` rows and 35 exact CP38 nested-child relations at `+0x70`. That makes OptionalProperty the next narrow opportunity to connect a captured-build child pointer with a pinned semantic member declaration without reopening core or relying on a conventional offset table.

Pinned public Unreal source at commit `57158df66100894d30bfab1ef1050c8ca62b4707`, header `Engine/Source/Runtime/CoreUObject/Public/UObject/PropertyOptional.h`, blob `72736c4bd37b629105cf2d37f21179680141d0d4`:
- `FOptionalPropertyLayout::ValueProperty` is `FProperty*` (line 149).
- `GetValueProperty()` returns that member (lines 20–23).
- `FOptionalProperty` inherits `FProperty` and `FOptionalPropertyLayout` (line 185).
- A constructor initializes the layout base with an `FProperty*` (lines 195–201).

This is source-side member evidence, not captured-offset proof. CP62 will test the exact stored CP37 +0x70 pointer against the corresponding CP38 nested child and all saved relation/Owner identities.

### Inputs / exact scope

- CP37: `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`; 998,715,392 bytes; SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`.
- CP38: `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite`; 53,800,960 bytes; SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`.
- CP37 manifest/provenance/counts and CP38 manifest/provenance/counts are pinned, including the distinction between CP37 SQLite SHA and CP37 sidecar SHA stored by CP38.
- CP62 reads only those saved SQLite databases in `mode=ro` and `PRAGMA query_only=ON`. No core, live process, IDA, game writes or database writes.

### Planned checks

- Exactly 35 CP37 `OptionalProperty` parent rows and 35 CP38 nested relation rows for parent class OptionalProperty / slot `+0x70`.
- Exact raw CP37 `+0x70` pointer equals the CP38 nested child address.
- Relation parent/child address, parent/child names and field classes agree exactly with their CP37/CP38 rows.
- CP38 child Owner parent equals the CP37 parent, Owner tag is 0, and nested metadata Owner agrees.
- The CP37 candidate target descriptor is FILE_BACKED and carries the nested-FField candidate role; the nested relation has the expected validation status and name-rule match.
- Child field class is present in the existing canonical CP37 FieldClass population; parent Owner resolves in CP37 sdk_type.
- Reconcile CP58 common-header values for this subclass: `+0x34=0` and `+0x40=0` across 35 rows each, without assigning member names. Preserve raw +0x38 and +0x44 candidate histograms.
- Compare parent and nested-child `+0x30` ElementSize candidates and emit per-row details. This is correlation only: do not claim `FOptionalPropertyLayout::CalcSize()` has been reconstructed because child `GetMinAlignment` and intrusive-unset-state state are not available in the CP37/CP38 schemas.

### Immutable source and runner

- Source: `archive/source/tools/core_sdk_explorer/optionalproperty_value_child_semantic_audit_cp62.py`
  - Commit `268a062b1be924f176a1ff430a6d79d9a4db6ae7`
  - Blob `40a313f640c8a1ba94a3c8bb3a2cb3a4af9639ac`
- Runner: `archive/source/tools/core_sdk_explorer/optionalproperty_value_child_semantic_audit_cp62_runner.py`
  - Commit `a9bb8d0e780b1e33b9317965850859ba5d7c5081`
  - Blob `1202e636ed40ef1f9fa2dad0f90f823ab431815b`
- Runner pins the source, runs py_compile, requires all 20 self-tests, verifies both DB hashes/manifests/counts, then audits CP37/CP38 only. It automatically archives report, terminal log and finalization receipt with Git blob/byte readback and root/j/tree checks.

### Command / status

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/a9bb8d0e780b1e33b9317965850859ba5d7c5081/archive/source/tools/core_sdk_explorer/optionalproperty_value_child_semantic_audit_cp62_runner.py -o /tmp/sp_cp62_runner.py && python3 /tmp/sp_cp62_runner.py
```

**PREPARED_NOT_RUN.** The assistant's network-isolated environment could not run the exact pinned file's py_compile or self-test suite. No CP37/CP38 audit result is claimed. The macOS runner must show `py_compile=PASS` and 20/20 before it audits the two DBs. Preserve all row-level results; no target or size semantics are promoted on preparation alone.

### Stage-2 gate unchanged

CP62, even if fully successful, validates only the OptionalProperty value-child relation. Keep `FPropertyLayoutValidated=NO` and roadmap item 2 OPEN until the remaining common-header and subclass payload gates close. Do not start UFunction/item 3, CP38/core live reads, IDA association or game writes.


## CP62 result — OptionalProperty ValueProperty relation validated (2026-12-22)

### Execution and input verification

- Run tag: 20261222_064654_85146.
- The user-run macOS runner downloaded the pinned CP62 source and reported DOWNLOAD_CP62_SOURCE=VERIFIED.
- py_compile=PASS; all 20 self-tests passed, including 12 negative cases. Audit exit status 0; CP62_CONSISTENCY_STATUS=PASS; CP62_FAILURE_ROWS=0.
- Scope remained READ_ONLY_CP37_CP38_SQLITE_ONLY: CP37 and CP38 SQLite only, no core reads or new core capture, no live process, no IDA, no game-memory writes, and no database writes.
- CP37 identity verified: 998,715,392 bytes; SHA-256 20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0; counts sdk_type=40,639, sdk_field=132,274, sdk_property_ref=234,149.
- CP38 identity verified: 53,800,960 bytes; SHA-256 17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd; counts sdk_nested_ffield=10,784, sdk_nested_ffield_relation=10,784.

### Captured-build result

- OPTIONALPROPERTY_ROWS=35; OPTIONALPROPERTY_PLUS0X70_RELATIONS=35; 35 unique nested children; zero row failures.
- Exact CP37 parent raw pointer to CP38 nested child address: 35/35.
- Relation name-rule match: 35/35.
- Child Owner parent identity and Owner tag 0: 35/35.
- Child FFieldClass belongs to the canonical CP37 field-class set: 35/35.
- Owner source categories: 13 UCLASS and 22 USCRIPTSTRUCT.
- Child classes: BoolProperty=2, DoubleProperty=2, EnumProperty=4, FloatProperty=12, IntProperty=1, ObjectProperty=1, StructProperty=13.
- Together with the pinned PropertyOptional.h declaration (FOptionalPropertyLayout::ValueProperty is an FProperty*; FOptionalProperty inherits the layout), the row-level evidence validates the captured-build mapping OptionalProperty +0x70 to FOptionalPropertyLayout::ValueProperty.
- Parent +0x34 and +0x40 are zero across 35/35 rows each, but remain semantically unnamed. Parent +0x38 remains a raw flags-mask observation; +0x44 remains a raw Offset_Internal candidate. No member-name promotion was made for these fields.
- Parent and child ElementSize candidates were both present for all 35 rows; parent candidate was greater than child candidate in all 35/35 comparisons. This is correlation only. FOptionalPropertyLayout::CalcSize() was not validated because child GetMinAlignment and intrusive-unset-state data are absent from CP37/CP38.

### Archived artifacts and repository checks

- Full report: archive/reports/probes/SilverPalace_OptionalProperty_ValueChild_CP62_20261222_064654_85146.txt; 29,567 bytes; SHA-256 04cd3d0ca7a24f7580526caef9648b53a918cea69f6bed489f59defe13e0e12b; Git blob a4784ebb9026db9516eaaae6ec7ba7db6555fe41; report commit 51c0be01a94dba5db3e4b406faf7c6f37dcc7bd5.
- Runner terminal log: archive/reports/probes/SilverPalace_OptionalProperty_ValueChild_CP62_Terminal_20261222_064654_85146.txt; 2,430 bytes; SHA-256 883d11fd5067785b281cbf55121b39e1835c8afc6a691aa6b7d4798a388238df; Git blob ec127f27fe2e30f8dec5ee7b2193d91d854125b4; commit 8339a33002767c96e3baf219ef1826b9c9a0c004.
- Finalization receipt: archive/reports/probes/SilverPalace_OptionalProperty_ValueChild_CP62_Finalization_20261222_064654_85146.txt; 1,597 bytes; SHA-256 50883598b19057fa2095613b874628f4aaed6b9f3a993c172221edbdc7d1ce02; Git blob 45ed67b16a0e70efa304769a8e429a9d0fb98b03; commit cddd02f5d54c77ec6c5c3d5892ce1f3b4263d557.
- User-provided terminal output is preserved separately as a normalized Chat Receipt (not byte-identical to the local terminal log): archive/reports/probes/SilverPalace_OptionalProperty_ValueChild_CP62_Chat_Receipt_20261222_064654_85146.txt. Git blob f87ee3f5e0846784a60245718bcee62df72e1a01.
- The runner verified all three generated artifacts by readback. Its final repository checks passed: root exactly archive/ + j.txt; j.txt blob 14e89f27bdb478bc3e0357b42366823d5b2cc785 unchanged; recursive tree complete (truncated=false, 562 entries at runner finalization).
- Assistant-side commit adds the Chat Receipt and updates this worklog and the CP62 guide; the post-commit readback and repository invariants are recorded after the commit is created.

### Unchanged Stage-2 gate and next bounded work

CP62 validates one subclass payload relation, not the entire FField/FProperty layout. Keep FPropertyLayoutValidated=NO and roadmap item 2 OPEN. Do not start UFunction/item 3 or IDA association. Continue within saved offline CP37/CP38 evidence only, focusing on the still-unresolved common-header semantics (+0x34, +0x40, +0x44) and remaining subclass payload gates. Do not infer names from zero values or offset patterns.


## CP63 prepared — discriminate +0x34 ArrayDim and +0x40 RepIndex candidates (2026-12-22)

### Rationale and pinned source

CP62 validated the captured-build OptionalProperty +0x70 ValueProperty relationship, but Stage 2 still has common-header semantic gaps. CP58 had already directly reconciled the saved scalar window for 143,058 canonical+nested FFields: +0x34 and +0x40 are zero for every row; +0x30 is positive everywhere; +0x44 is nonnegative everywhere and remains only an Offset_Internal candidate.

CP63 tests two explicit candidate mappings against immutable upstream source at commit 57158df66100894d30bfab1ef1050c8ca62b4707:

- UnrealType.h blob 6390b9fba64668ba1123cc6667759b5e9a5ed885: ArrayDim is int32 (line 193), RepIndex is uint16 (line 198), GetSize() returns ArrayDim * GetElementSize() (line 1225), and Offset_Internal is declared at line 222 and used in container pointer/bounds logic.
- Class.cpp blob 0daf1bcff30958cf04e8021054027cb054834e54: direct CPF_Net properties owned by a UCLASS receive unique RepIndex values, with ClassReps advanced once per ArrayDim element (lines 5683-5740).
- ObjectMacros.h blob 4356a27f915d034143c55e2be691a0823c7ffdb5: CPF_Net = 0x20. CP59 had counted 270 such rows.

The upstream snapshot is an explicit reference, not proof the game's fork is identical. If either candidate is falsified, no alternative field name will be guessed.

### CP63 source and runner

- Source path: archive/source/tools/core_sdk_explorer/fproperty_header_candidate_discrimination_cp63.py
- Source commit/blob: 9fdd2bb59525908261934a2043674e1c745140b3 / 85637ba87a45cb399e879880478d50a5db77c9fb.
- Runner path: archive/source/tools/core_sdk_explorer/fproperty_header_candidate_discrimination_cp63_runner.py
- Runner commit/blob: aef4860af8d6702ed888c24f02a3684875363b22 / 5661b6d6a93bf8c40323878ca535399181314be4.
- The source has 19 self-tests. Runner pins and downloads the exact source plus all three upstream source files and verifies their Git blobs before running py_compile and the 19 self-tests. Only after those gates does it open CP37 and CP38 in SQLite read-only mode with PRAGMA query_only=ON.

### Exact saved inputs and constraints

- CP37 local path ~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite; 998,715,392 bytes; SHA-256 20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0; counts sdk_type=40,639 / sdk_field=132,274 / sdk_property_ref=234,149.
- CP38 local path ~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite; 53,800,960 bytes; SHA-256 17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd; counts sdk_nested_ffield=10,784 / sdk_nested_ffield_relation=10,784.
- Scope is strictly READ_ONLY_CP37_CP38_SQLITE_ONLY. No core reads or new capture, no live process, no IDA, no game writes, no DB writes.

### Planned discrimination

- +0x34: test all 143,058 candidates for zero/positive/negative. Since a usable ArrayDim must be positive under the pinned GetSize contract, any nonpositive row falsifies +0x34=ArrayDim. ElementSize context must be present and positive for all rows, consistent with CP58.
- +0x40: parse the pinned EPropertyFlags enum and require CPF_Net=0x20; resolve canonical CPF_Net owners through sdk_type; group only direct UCLASS owner populations. Test the candidate as a full uint16 and check duplicates only where one UCLASS has multiple CPF_Net properties. Any duplicate or out-of-range value falsifies the RepIndex hypothesis. If no suitable multi-property owner group exists, report NOT_DISPROVEN rather than claiming validation.
- +0x44: retain as Offset_Internal candidate; report missing/negative/nonnegative coverage only. No semantic promotion.

### Command and status

\`\`\`bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/aef4860af8d6702ed888c24f02a3684875363b22/archive/source/tools/core_sdk_explorer/fproperty_header_candidate_discrimination_cp63_runner.py -o /tmp/sp_cp63_runner.py && python3 /tmp/sp_cp63_runner.py
\`\`\`

**PREPARED_NOT_RUN.** No compile, self-test or audit pass is claimed until the user's Mac runner executes. The runner archives report, terminal log and finalization receipt automatically and verifies readback and repository invariants.

### Gate remains unchanged

CP63 can only falsify or leave unresolved the two tested candidate mappings. Keep FPropertyLayoutValidated=NO and roadmap item 2 OPEN. Do not start UFunction/item 3 or IDA association.


## CP63 executed — +0x34 ArrayDim and +0x40 RepIndex candidates falsified (2026-12-22)

### Run and gates

User-run tag: `20261222_070950_93420`. The user supplied the complete terminal transcript; it is archived separately as a normalized Chat Receipt (not byte-identical to the local terminal log).

- Scope: `READ_ONLY_CP37_CP38_SQLITE_ONLY`.
- No new core capture; core reads 0; no live process, IDA access, game-memory writes, or SQLite database writes.
- CP37 identity verified: 998,715,392 bytes; SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`; counts 40,639 sdk_type / 132,274 sdk_field / 234,149 sdk_property_ref.
- CP38 identity verified: 53,800,960 bytes; SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`; counts 10,784 sdk_nested_ffield / 10,784 sdk_nested_ffield_relation.
- Immutable source and all three pinned upstream files downloaded and verified against Git blobs.
- `py_compile=PASS`; 19/19 self-tests passed (2 negative cases); audit exit 0; consistency PASS; failure rows 0; runner exit 0.

### Confirmed negative results

**`+0x34 = FProperty::ArrayDim` is falsified for the captured candidate population.**

- All 143,058 canonical+nested rows had `+0x34=0`; positive=0; negative=0.
- The pinned upstream `FProperty::GetSize()` contract returns `ArrayDim * GetElementSize()`; a usable array dimension must be positive.
- `+0x30` ElementSize-like candidate was positive in 143,058/143,058 rows, with 0 missing and 0 nonpositive.
- No alternate member name is assigned to `+0x34`.

**`+0x40 = FProperty::RepIndex` is falsified for the captured candidate population.**

- All 143,058 candidate rows had `+0x40=0`.
- Pinned `CPF_Net=0x20` mask matched 270 canonical rows; nested CPF_Net rows=0.
- All 270 canonical CPF_Net owners resolved and all had source category UCLASS.
- Owner grouping produced 52 UCLASS groups; 33 groups had multiple CPF_Net properties. All candidate +0x40 values in these groups were 0, yielding 218 duplicate collisions across the 33 groups.
- No candidate value was outside uint16 range; unresolved owners=0.
- The pinned `Class.cpp` source assigns distinct RepIndex values to eligible direct CPF_Net properties owned by a UCLASS and advances ClassReps per ArrayDim. The repeated zero candidates contradict that contract.
- No alternate member name is assigned to `+0x40`.

**`+0x44` remains an unconfirmed `Offset_Internal` candidate.**

- Nonnegative=143,058; negative=0; missing=0.
- CP58 owner-bounds profile remains PASS 12,845 / FAIL 1 / NO_SIZE 19,880; the single failure is the known PropertyCollector synthetic-owner exception.
- CP63 does not independently promote the semantic name. The pinned upstream commit is a reference snapshot only; the exact Silver Palace engine fork/revision is not proven identical.

### Archived evidence

- Full raw report: `archive/reports/probes/SilverPalace_FProperty_Header_Candidate_CP63_20261222_070950_93420.txt` (18,087 bytes; SHA-256 `2e6d2ad2ccc6b696e8a2078204bbb8d88d6e6a7f147f583c090c2ca55c986b57`; Git blob `fa5b0de15cec716a8a06b7254565e2202b60f23b`).
- Runner terminal log: `archive/reports/probes/SilverPalace_FProperty_Header_Candidate_CP63_Terminal_20261222_070950_93420.txt` (3,269 bytes; SHA-256 `ef0eb7f1f0aac28d59142c83f964b10eed19134dfec1e6bab1f6806b118e3971`; Git blob `9b4e959236f73cf75722beab5ecec9e6e4433eb2`).
- Finalization receipt: `archive/reports/probes/SilverPalace_FProperty_Header_Candidate_CP63_Finalization_20261222_070950_93420.txt` (1,594 bytes; Git blob `2f7dbda7603e3e8706aa1bb9de216c4ef2f7cc31`).
- User-pasted output: `archive/reports/probes/SilverPalace_FProperty_Header_Candidate_CP63_Chat_Receipt_20261222_070950_93420.txt`, explicitly normalized rather than byte-identical to the local terminal log.

Runner GitHub archive succeeded: report, terminal log and finalization receipt each had verified Git blob/byte readback. Initial HTTP 404 existence checks were expected for not-yet-created timestamped paths; they did not prevent successful upload. Runner's final checks: root exactly `archive/` + `j.txt`; j.txt blob unchanged `14e89f27bdb478bc3e0357b42366823d5b2cc785`; recursive tree complete, `truncated=false`, 569 entries at runner finalization.

### Interpretation and next bounded work

The two candidate slots are now rejected, but their actual member meanings remain unknown. Do not assign substitute names from positional expectations or upstream member order. Keep +0x30 as ElementSize-like, +0x38 as raw flags, and +0x44 as Offset_Internal candidate until direct captured evidence closes each mapping.

Next bounded probe should focus on +0x44 / Offset_Internal: extend the owner-bounds analysis for the 19,880 rows with no available owner size, isolate the single PropertyCollector synthetic-owner exception, and seek independent owner-relative or source-level confirmation. Keep all work on saved CP37/CP38 SQLite and pinned source references. Do not use a zeroed candidate as evidence for another member name.

### Stage-2 gate unchanged

`FPropertyLayoutValidated=NO`; roadmap item 2 remains OPEN. Do not begin UFunction/item 3 or IDA association.

## CP64 prepared — +0x44 / Offset_Internal owner-context audit (2026-12-22)

### Rationale

CP63 falsified the explicit captured-slot candidates +0x34=ArrayDim and +0x40=RepIndex. It retained +0x44 only as an Offset_Internal candidate. CP58 canonical-owner bound profile for +0x44 plus ElementSize was PASS 12,845 / FAIL 1 / NO_SIZE 19,880. The one failing owner is PropertyCollector; CP56 established a strong synthetic empty-UnLua-UScriptStruct fingerprint. The 19,880 NO_SIZE groups are not failures: CP37 properties_size_candidate is populated from source metadata only for UCLASS and USCRIPTSTRUCT records. CP64 must classify their actual category/class rather than assume it.

### CP64 source and runner

- Source path: archive/source/tools/core_sdk_explorer/fproperty_offset_internal_owner_bounds_audit_cp64.py
- Source commit/blob: 22ed1127f51a28fe51c399078c2a2723f52df355 / bd03679ac22e48388f94d7a47a3fa3fdc6b94b9c.
- Runner path: archive/source/tools/core_sdk_explorer/fproperty_offset_internal_owner_bounds_audit_cp64_runner.py
- Runner commit/blob: 625e8dc0bf125c9acb2f15cc4bf564a61f8133c2 / 26aec9847bdf7504b98a1d32b58d80b4bf8759ff.
- Source self-test suite: 21 cases. Runner pins 21, plus immutable UnrealType.h source blob 6390b9fba64668ba1123cc6667759b5e9a5ed885 at commit 57158df66100894d30bfab1ef1050c8ca62b4707 and CP56 report commit/blob/bytes/SHA fingerprint.
- Runner requires py_compile and 21/21 self-tests before opening CP37/CP38. It verifies both SQLite inputs and provenance in read-only/query-only mode, then automatically archives report, terminal log and finalization receipt under archive/reports/probes/ with Git blob and byte readback plus root/j.txt/tree checks.
- No local CP64 compile, self-test or dataset audit has been run or claimed in the assistant environment.

### Exact CP64 purpose and checks

- Recompute the CP58 profile using canonical CP37 fields and candidate end = +0x44 Offset_Internal + ElementSize.
- Require all CP37 owner refs resolve; offsets nonmissing/nonnegative; ElementSizes nonmissing/positive; no end overflow; exact profile PASS 12,845 / FAIL 1 / NO_SIZE 19,880.
- Split sized-owner pass/failure counts by source_category and object_class; report owners whose max end equals versus falls below PropertiesSize.
- Classify all 19,880 NO_SIZE groups by actual source_category/object_class, total field counts per category/class, metadata key frequencies, parameter/size/offset-like keys, max-end percentiles, and a bounded sample. A null PropertiesSize does not mean a failed storage bound; do not infer or import UFunction ParmsSize.
- Recheck PropertyCollector at 0x79136B9D0: ScriptStruct/USCRIPTSTRUCT, /Script/UnLua/PropertyCollector, no super, PropertiesSize 1, exactly 30 children, exact class histogram, all names None, all offsets zero, positive ElementSizes, max end 96, exactly one null-terminated Next chain without cycles. Cross-check all these fingerprints and +0x70/+0x78 typed-reference counts against the pinned CP56 report.
- Pinned UnrealType.h establishes public upstream behavior of Offset_Internal at declaration line 222, ContainerPtrToValuePtr line 759, and IsInContainer lines 877–882. This is reference evidence only; it does not prove the target game fork exact layout.

### Inputs and scope

CP37: ~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite, 998,715,392 bytes, SHA-256 20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0, counts sdk_type=40,639 / sdk_field=132,274 / sdk_property_ref=234,149.

CP38: ~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite, 53,800,960 bytes, SHA-256 17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd, counts sdk_nested_ffield=10,784 / sdk_nested_ffield_relation=10,784. CP38 is verified as a source/provenance/integrity control; offset-owner grouping remains canonical CP37 only, consistent with CP58.

Scope strictly READ_ONLY_CP37_CP38_SQLITE_ONLY: no core reads or capture, live process, IDA, game-memory writes, or database writes. No UFunction/ParmsSize stage.

Guide: [SILVER_PALACE_SDK_FPROPERTY_OFFSET_INTERNAL_CP64.md](SILVER_PALACE_SDK_FPROPERTY_OFFSET_INTERNAL_CP64.md).

### Exact runner command

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/625e8dc0bf125c9acb2f15cc4bf564a61f8133c2/archive/source/tools/core_sdk_explorer/fproperty_offset_internal_owner_bounds_audit_cp64_runner.py -o /tmp/sp_cp64_runner.py && python3 /tmp/sp_cp64_runner.py
```

**PREPARED_NOT_RUN.** Wait for the user-run transcript before recording any CP64 result. Keep FPropertyLayoutValidated=NO, roadmap item 2 OPEN, and UFunction/item 3 plus IDA association blocked.
## CP64 executed — +0x44 owner-context audit complete; UFUNCTION NO_SIZE population classified (2026-12-22)

Run tag: `20261222_072728_99908`. User supplied the full terminal output; normalized Chat Receipt archived separately.

### Execution and integrity

- Scope: `READ_ONLY_CP37_CP38_SQLITE_ONLY`; `CORE_READS=0`, `NO_NEW_CORE_CAPTURE=YES`, `LIVE_PROCESS=NO`, `IDA_ACCESS=NO`, `GAME_MEMORY_WRITE=NO`, `DATABASE_WRITES=NO`.
- CP37 verified: 998,715,392 bytes; SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`; counts 40,639 sdk_type / 132,274 sdk_field / 234,149 sdk_property_ref.
- CP38 verified: 53,800,960 bytes; SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`; counts 10,784 sdk_nested_ffield / 10,784 sdk_nested_ffield_relation.
- Immutable CP64 source, pinned UnrealType.h and CP56 PropertyCollector report downloads all passed blob/fingerprint checks.
- `py_compile=PASS`; self-tests 21/21 PASS (2 negative); audit exit 0; `CP64_CONSISTENCY_STATUS=PASS`; `CP64_FAILURE_ROWS=0`; `PROBE_EXIT_STATUS=0`; runner exit 0; GitHub auto-archive SUCCESS.

### Owner bounds

- Canonical CP37 FFields audited: 132,274. Offset candidate coverage: missing=0, negative=0, nonnegative=132,274. ElementSize coverage: missing=0, nonpositive=0, positive=132,274. Offset+ElementSize int32 overflow=0.
- CP58 owner-bound control reproduced exactly: PASS=12,845; FAIL=1; NO_SIZE=19,880.
- Sized owner groups=12,846; fields in those groups=79,217; candidate rows in passing bounds=79,187. PASS group max end equals PropertiesSize for 7,700 and is below it for 5,145.
- Category breakdown: UCLASS PASS=5,454; USCRIPTSTRUCT PASS=7,391 / FAIL=1; UFUNCTION NO_SIZE=19,880.
- NO_SIZE object classes: Function=19,319; DelegateFunction=519; SparseDelegateFunction=42. They contain 53,057 fields: Function=52,121; DelegateFunction=831; SparseDelegateFunction=105. Thus all 19,880 CP37 NO_SIZE owners are positively identified as UFUNCTION, rather than an unexplained mixed population.
- NO_SIZE max candidate end percentiles: p50=16 / p90=88 / p99=417 / max=8,640. CP37 has no PropertiesSize storage-bound candidate for this owner category; CP64 did not infer or import ParmsSize.

### PropertyCollector

- Exact identity: `0x79136B9D0`, ScriptStruct/USCRIPTSTRUCT `/Script/UnLua/PropertyCollector`, no SuperStruct, PropertiesSize candidate=1.
- 30/30 child fields; class histogram exact (23 StructProperty, 2 EnumProperty, 1 BoolProperty, 2 ObjectProperty, 1 IntProperty, 1 StrProperty); all names None; all candidate offsets zero; all ElementSizes positive; maximum candidate end=96.
- Next chain exact: one head, 30 nodes visited, null-terminated, no cycle. Every independent CP56 report comparison passed.
- This confirms the known sole size-bound exception is consistent with the previously documented synthetic/transient owner pattern. The exact shipped UnLua plugin source version remains unverified.

### Interpretation

- `+0x44 + ElementSize` fits PropertiesSize for all applicable sized owners. Status is `SUPPORTED_BY_USTRUCT_BOUNDS_NOT_PROMOTED` / `CP64_OFFSET_INTERNAL_STATUS=SUPPORTED_NOT_PROMOTED`.
- Pinned upstream UnrealType.h at commit `57158df66100894d30bfab1ef1050c8ca62b4707` declares `int32 Offset_Internal` at line 222, uses it for container value addressing at line 759 and in `IsInContainer` bounds at lines 877–882. This is a source contract only, not proof the Silver Palace fork's captured member layout is byte-identical.
- The 19,880 NO_SIZE group has no storage-size failures hidden in it: it is entirely UFUNCTION. A ParmsSize comparison is item-3 work and remains blocked until Stage 2 closes.
- CP63's `+0x34=ArrayDim` and `+0x40=RepIndex` hypotheses remain falsified; no alternative slot names are assigned. CP59's +0x38 flags mask result is unchanged.
- `FPropertyLayoutValidated=NO`; roadmap item 2 remains OPEN. Do not start UFunction/item 3 or IDA association.

### Archived artifacts

- Report: `archive/reports/probes/SilverPalace_FProperty_Offset_Internal_Owner_Bounds_CP64_20261222_072728_99908.txt` — 15,681 bytes; SHA-256 `795323772e763485be919210b0e8f225b4e47970f92b895fd7fc742674ea9855`; Git blob `023c714f327938bba3a1bd901e7cd5c4dcc0f062`; readback VERIFIED.
- Terminal log: `archive/reports/probes/SilverPalace_FProperty_Offset_Internal_Owner_Bounds_CP64_Terminal_20261222_072728_99908.txt` — 3,150 bytes; SHA-256 `f55b7a88008706d44378a0f3a83de66c2f5aa7231267a3f3449e06fe6b043ace`; Git blob `873da509aadbce58845e1f381487171c517d2a1b`; readback VERIFIED.
- Finalization receipt: `archive/reports/probes/SilverPalace_FProperty_Offset_Internal_Owner_Bounds_CP64_Finalization_20261222_072728_99908.txt` — 1,630 bytes; SHA-256 `50c3367030664269734bc8287722362361a590add06592e39bfe52c06615494d`; Git blob `60877f4c62ed5da9df72e63997d78b7de0f4f1a4`; readback VERIFIED.
- Normalized user Chat Receipt: `archive/reports/probes/SilverPalace_FProperty_Offset_Internal_Owner_Bounds_CP64_Chat_Receipt_20261222_072728_99908.txt`; absolute account-specific paths shortened to `~/`.
- Runner archive exit statuses for initial timestamped existence checks were expected HTTP 404 before creation; report, terminal and receipt uploads then completed and their blob/byte readbacks passed.
- Runner final invariants: root exactly `archive/` + `j.txt`; j.txt blob unchanged `14e89f27bdb478bc3e0357b42366823d5b2cc785`; final tree 576 entries; `truncated=false`.

### Next bounded Stage-2 work

CP64 closes the owner-bounds classification subtask, not the overall FProperty layout. Do not use the newly classified UFUNCTION population to jump ahead into ParmsSize validation. Continue Stage 2 with the remaining unclosed property-subclass payload semantics from the CP53 residual inventory, keeping `+0x30` as ElementSize-like and +0x34/+0x40 unnamed. Choose the next finite payload gate from saved CP37/CP38 evidence only; no core, live process, IDA or game writes.

## CP65 prepared — BoolProperty payload semantic reconciliation (2026-12-22)

### Rationale

CP49 observed four-byte BoolProperty descriptor patterns in the candidate +0x70 payload but intentionally left the generic member names as hypotheses. Pinned UnrealType.h at commit 57158df66100894d30bfab1ef1050c8ca62b4707 explicitly documents FBoolProperty members FieldSize, ByteOffset, ByteMask and FieldMask and their read/write behavior. CP65 tests those semantics against all saved canonical and nested BoolProperty rows.

### CP65 source and runner

- Source: archive/source/tools/core_sdk_explorer/boolproperty_payload_semantic_reconciliation_cp65.py
- Source commit/blob: b38330d75a605f6599d385a14ea21db27b5c0279 / 8add20abc1c7e54ceb678af7d78dc9ba4b00d2c0.
- Runner: archive/source/tools/core_sdk_explorer/boolproperty_payload_semantic_reconciliation_cp65_runner.py
- Runner commit/blob: 7bce3f2624e893ffa54d78a931a8decd93131920 / 7414e4311e179f62551e3f8c958d352b0b4c6091.
- CP65 self-test suite: 21 cases. Runner pins source and UnrealType.h blob 6390b9fba64668ba1123cc6667759b5e9a5ed885, requires py_compile and all 21 cases before the dataset audit, and auto-archives report, terminal log and finalization receipt with Git blob/byte readback and root/j/tree checks.
- Assistant environment did not run CP65 py_compile/self-tests against the user's datasets; no pass is claimed before the user's immutable runner executes.

### Exact CP65 checks

- Verify CP37/CP38 hashes, sizes, schema, provenance, table counts and SQLite integrity using read-only/query-only mode.
- Canonical: query all 20,576 BoolProperty rows. Decode the first four little-endian bytes of saved candidate_pointer_values[+0x70] as FieldSize/ByteOffset/ByteMask/FieldMask; compare FieldSize against sdk_field.element_size_candidate.
- Nested: query all 96 BoolProperty rows. Decode descriptor bytes at parent-relative +0x70 from raw_extension_0x30_to_0x8F_hex and compare FieldSize against the +0x30 dword in that extension.
- Validate FieldSize 1..8, ByteOffset 0..7, one-hot ByteMask, and either native-bool FieldMask=0xFF with ByteMask=1 or bitfield FieldMask=ByteMask. Reconcile all descriptor distributions against CP49's exact baseline.
- Recompute the 18,230 canonical owner+Offset_Internal groups and 653 multi-field groups. Require zero ByteMask overlap, but separately report effective FieldMask overlap because native-bool FieldMask=0xFF is deliberately distinct from its ByteMask=1 write bit.
- Report native bool vs bitfield counts, FieldSize/ElementSize matches, ByteOffset distributions, descriptor histograms, samples, and any effective mask overlaps. Never reinterpret raw +0x70 as a pointer.

### Pinned source and data

UnrealType.h commit: 57158df66100894d30bfab1ef1050c8ca62b4707; Git blob: 6390b9fba64668ba1123cc6667759b5e9a5ed885. Relevant source lines: FieldSize 2613; ByteOffset 2615; ByteMask 2617; FieldMask 2619; GetPropertyValue 2698–2703; SetPropertyValue 2720–2725; IsNativeBool 2744–2747.

CP49 baseline report: archive/reports/probes/SilverPalace_FField_Bool_Mask_Struct_Extent_CP49_20261221_150744_79229.txt; 43,840 bytes; blob b00693a4be9a24108840cd35285c2d5d5df3313e. Canonical 20,576 rows: native bool descriptor (1,0,1,255)=17,068; bitfield descriptors total=3,508. Nested 96/96 rows=(1,0,1,255). CP49 groups=18,230; multi-field groups=653; prior ByteMask overlap=0. CP65 recomputes all values independently from CP37/CP38.

Inputs: CP37 998,715,392 bytes, SHA-256 20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0; CP38 53,800,960 bytes, SHA-256 17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd.

Scope strictly READ_ONLY_CP37_CP38_SQLITE_ONLY; no core, live process, IDA, game-memory or database writes. `FPropertyLayoutValidated=NO`; item 2 stays OPEN; UFunction/item 3 and IDA association stay blocked.

Guide: [SILVER_PALACE_SDK_FPROPERTY_BOOLPROPERTY_CP65.md](SILVER_PALACE_SDK_FPROPERTY_BOOLPROPERTY_CP65.md).

### Exact runner command

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/7bce3f2624e893ffa54d78a931a8decd93131920/archive/source/tools/core_sdk_explorer/boolproperty_payload_semantic_reconciliation_cp65_runner.py -o /tmp/sp_cp65_runner.py && python3 /tmp/sp_cp65_runner.py
```

**PREPARED_NOT_RUN.** Await the user-run transcript; no semantic promotion or Stage-2 closure is implied.
## CP65 executed — BoolProperty payload semantics reconciled (2026-12-22)

Run tag: `20261222_074020_4858`. User-supplied terminal output is preserved separately as a normalized Chat Receipt.

### Execution and integrity

- Scope: `READ_ONLY_CP37_CP38_SQLITE_ONLY`; `NO_NEW_CORE_CAPTURE=YES`, `CORE_READS=0`, `LIVE_PROCESS=NO`, `IDA_ACCESS=NO`, `GAME_MEMORY_WRITE=NO`, `DATABASE_WRITES=NO`.
- CP37: 998,715,392 bytes; SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`; 40,639 sdk_type / 132,274 sdk_field / 234,149 sdk_property_ref; manifest/schema pass.
- CP38: 53,800,960 bytes; SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`; 10,784 sdk_nested_ffield / 10,784 sdk_nested_ffield_relation; manifest/schema pass.
- Source commit/blob `b38330d75a605f6599d385a14ea21db27b5c0279` / `8add20abc1c7e54ceb678af7d78dc9ba4b00d2c0` and UnrealType.h commit/blob `57158df66100894d30bfab1ef1050c8ca62b4707` / `6390b9fba64668ba1123cc6667759b5e9a5ed885` downloaded and verified.
- `py_compile=PASS`; self-tests 21/21 PASS, 5 negative; audit exit=0; `CP65_CONSISTENCY_STATUS=PASS`; `CP65_FAILURE_ROWS=0`; probe/runner exit 0; auto GitHub archival SUCCESS.

### Canonical BoolProperty results

- All 20,576 descriptors valid and exactly match CP49's captured histogram.
- Native bool `(1,0,1,255)`: 17,068 rows. Bitfield rows: 3,508, comprising `(1,0,1,1)=1,130`, `(1,0,2,2)=636`, `(1,0,4,4)=448`, `(1,0,8,8)=352`, `(1,0,16,16)=280`, `(1,0,32,32)=246`, `(1,0,64,64)=224`, `(1,0,128,128)=192`.
- FieldSize distribution `{1: 20,576}`; ByteOffset `{0: 20,576}`. FieldSize/ElementSize mismatches=0; missing names=0; missing owner/offset=0.
- Owner+Offset_Internal groups=18,230; multi-field=653. ByteMask overlap groups/pairs=0/0; effective FieldMask overlap groups/pairs=0/0; mixed native bool/bitfield groups=0.

### Nested BoolProperty results

- All 96 nested descriptors equal `(1,0,1,255)` and classify as native bool.
- Saved ElementSize at +0x30 is 1 in 96/96; FieldSize mismatch=0; ByteOffset zero=96/96; missing names=0; missing parent references=0.

### Combined interpretation

- 20,672/20,672 canonical+nested rows: native bool=17,164; bitfield=3,508; invalid descriptors=0; FieldSize equals ElementSize in every row.
- Observed layout follows pinned FBoolProperty behavior: native bool `FieldMask=0xFF`, `ByteMask=1`; bitfield `FieldMask=ByteMask`; shared owner+offset bitfields have disjoint masks. There were no mixed native-bool/bitfield groups.
- The +0x70 descriptor candidate is strongly supported by full population and pinned source, but source contract does not prove that the game's fork has identical physical member layout. Keep `FieldSize`, `ByteOffset`, `ByteMask`, `FieldMask` and captured +0x70 member location as `SUPPORTED_NOT_PROMOTED`; no IDA changes.
- `CP65_BOOLPROPERTY_PAYLOAD_STATUS=SUPPORTED_NOT_PROMOTED`; `FPropertyLayoutValidated=NO`. This closes BoolProperty payload semantics only, not Stage 2 as a whole. UFunction/item 3 and IDA association remain blocked.

### Archived evidence

- Report: `archive/reports/probes/SilverPalace_BoolProperty_Payload_Semantic_CP65_20261222_074020_4858.txt` — 9,691 bytes, SHA-256 `8a47da6c650c6dd1d5c0c12a4a70884f789870813914cdd2ba86a43ca791ab5b`, blob `362d3650529d1937e0b2a580fe72e67059a8391c`, readback VERIFIED.
- Terminal log: `archive/reports/probes/SilverPalace_BoolProperty_Payload_Semantic_CP65_Terminal_20261222_074020_4858.txt` — 2,907 bytes, SHA-256 `b817da164c6aa233b3f303466a28513ec909022c02a0158b50daa2a53bc2964b`, blob `e8acae1a35524a2ea9d7c08934d078c7346d183a`, readback VERIFIED.
- Finalization receipt: `archive/reports/probes/SilverPalace_BoolProperty_Payload_Semantic_CP65_Finalization_20261222_074020_4858.txt` — 1,598 bytes, SHA-256 `53fe5bd20db0690f8d9c99bc5527401f5a9d5ee4d27b0f8614ea1d9bdce97cfb`, blob `07ae4fd57c0cb52f2ec8086d28b2f61fcdd9f30b`, readback VERIFIED.
- Normalized user Chat Receipt: `archive/reports/probes/SilverPalace_BoolProperty_Payload_Semantic_CP65_Chat_Receipt_20261222_074020_4858.txt`.
- Runner confirmed report/log/receipt Git blob and byte-identical readback. Initial HTTP 404 timestamped-path checks were expected pre-upload checks; subsequent archive statuses passed.
- Runner final invariants: root exactly `archive/` + `j.txt`; j.txt blob unchanged `14e89f27bdb478bc3e0357b42366823d5b2cc785`; tree 583 entries; `truncated=false`.

### Next Stage-2 direction

CP65 closes the BoolProperty payload semantic subtask. Continue the CP53 residual subclass-payload inventory with the next finite, saved-data-backed class; preserve the UFunction/item-3 gate. No broad core scan, live process, IDA or memory writes. The common +0x34/+0x40 windows remain unnamed; do not infer further member names from adjacency or upstream source order.


## CP66 prepared — common FProperty +0x68 RepNotify FName reconciliation (2026-12-22)

### Rationale and relationship to completed work

CP65 closes the BoolProperty payload check, while the CP53 residual inventory still contains opaque common qwords without typed relationships. The next candidate is the FProperty common slot at field-relative +0x68. The pinned UnrealType.h declares `FName RepNotifyFunc` after the four FProperty link members (+0x48, +0x50, +0x58, +0x60 already covered by the link audits). This is a strong source-layout hypothesis, not a promotion based on member order.

Independent pinned source behavior provides a useful discriminator:
- UHT writes RepNotifyName to RepNotifyFuncUTF8.
- Property.cpp serializes and copies RepNotifyFunc.
- DataReplication.cpp checks CPF_RepNotify before resolving Property->RepNotifyFunc.
- RepLayout.cpp resolves the same FName to a UFunction.

CP66 therefore performs a whole-population identity audit, not a one-off offset scan. It reuses the saved canonical/nested FField metadata and exported UFunction name/Outer relationships.

### Exact audit scope

- CP37 read-only SQLite: 132,274 canonical sdk_field rows, 40,639 sdk_type rows, 234,149 sdk_property_ref rows.
- CP38 read-only SQLite: 10,784 sdk_nested_ffield rows and 10,784 validated nested relation rows.
- Total audited FFields: 143,058.
- No core reads, new capture, live process, IDA, game-memory writes, or SQLite writes.
- SQLite connections use URI mode=ro and PRAGMA query_only=ON; database integrity and exact pinned hashes/schema/counts are checked.

### Full-population checks

1. Compare every saved canonical/nested FField name pair to the raw FField header at +0x20 (CP37 name_entry_id/name_number_raw; CP38 field_name_id/field_name_number). The +0x10 slot is Owner; +0x18 is Next.
2. Read +0x68 from the retained raw +0x30..+0x8F extension bytes. For canonical records, compare with candidate_pointer_values[+0x68] whenever that candidate is present. Never dereference the qword as a pointer.
3. Independently decode +0x38 from raw extension bytes and reconcile it to the saved CPF mask column for canonical rows; classify the CPF_RepNotify bit (bit 32) versus +0x68 zero/nonzero values. CPF_Net (bit 5) is counted separately and is not assumed to be a required companion.
4. Split +0x68 into two raw little-endian uint32 words. Compare the exact pair with the raw UObject FName at +0x18 for every exported UFUNCTION. Keep the second word uninterpreted.
5. For each nonzero target pair, classify exact UFunction-name matches by direct owner, inherited SuperStruct owner, same global function name under another owner, ambiguous, or unresolved. For nested fields, resolve the CP38 Owner-parent chain to its canonical CP37 owner and validate it against the CP38 relation table.
6. Apply the previously supported captured-snapshot FNameEntryId candidate formula only as a bounded range observation: high16 block, low16 multiplied by two for byte offset, against known initialized block indices and the active-block cursor. This does not claim full FNamePool layout or decoding.

### Pinned external source identities

All files are pinned at UnrealEngine/UnrealEngine commit `57158df66100894d30bfab1ef1050c8ca62b4707` and are blob-checked by the runner:
- UnrealType.h: `6390b9fba64668ba1123cc6667759b5e9a5ed885`
- NameTypes.h: `5d87c755ad6e036c37207175c564bc8f5bacd6c9`
- ObjectMacros.h: `4356a27f915d034143c55e2be691a0823c7ffdb5`
- UhtProperty.cs: `222bac7ca0fb06b849a3ffe5d0ff1fcd32e80f84`
- Property.cpp: `309d43fd659a98057f424c7045c8e6ed9879a910`
- DataReplication.cpp: `346305269f69fd67463965796120ced62feaa0c7`
- RepLayout.cpp: `04340381f6c4a13c3739e8ac4ecf9d6aa750916f`

### Immutable CP66 artifacts

Source: `archive/source/tools/core_sdk_explorer/fproperty_repnotify_fname_audit_cp66.py`
- Commit: `2ef7c0ba1ea84d9213602357e98f24eab3432412`
- Blob: `7355e9282dd9c8712bee5acf0ace48938eab3a77`
- 20 synthetic self-tests (3 negative cases), including exact expected-column guards for all four SQLite input tables; audit verifies CP37/CP38 read-only identities and records row-level anomalies.

Runner: `archive/source/tools/core_sdk_explorer/fproperty_repnotify_fname_audit_cp66_runner.py`
- Commit: `c3eb8b7f039a8e0df87f429115cc8aa79a0c49fc`
- Blob: `2ca9d7ff336a42dd65c51da514f1913949b6729c`
- Pins source commit/blob and all seven upstream source blobs; requires py_compile and all 20 self-tests before opening the databases; verifies the exact schemas of sdk_type, sdk_field, sdk_nested_ffield and sdk_nested_ffield_relation before issuing the main SELECTs.
- Automatically archives full report, terminal log and finalization receipt under archive/reports/probes/ with blob/byte readback; checks root, j.txt and non-truncated full tree.

Guide: `archive/docs/SILVER_PALACE_SDK_FPROPERTY_REPNOTIFY_FNAME_CP66.md`, blob `6e77477c393380337c72afe70dc519fb62f1de70`.

Exact macOS command:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/c3eb8b7f039a8e0df87f429115cc8aa79a0c49fc/archive/source/tools/core_sdk_explorer/fproperty_repnotify_fname_audit_cp66_runner.py -o /tmp/sp_cp66_runner.py && python3 /tmp/sp_cp66_runner.py
```

### Current gate

**CP66 = PREPARED_NOT_RUN.** The current assistant environment did not execute the user's local CP37/CP38 databases. The runner must report py_compile PASS, all 15 self-tests PASS, exact input/source blob checks, and then the full audit before any semantic conclusion. Keep `REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED`, second FName word `RAW_UNINTERPRETED`, full FNamePool `NOT_VALIDATED`, `FPropertyLayoutValidated=NO`, and roadmap item 2 OPEN. Do not start UFunction/item 3, ParmsSize/FunctionFlags validation or IDA association in CP66.


### CP66 first user run — runner succeeded, SQL schema defect corrected (2026-12-22)

User-run tag: `20261222_080705_14224`.

- GitHub authentication, repository preflight and all repository invariants passed.
- CP66 source blob and all seven pinned upstream source blobs passed exact Git blob verification.
- `py_compile=PASS`; the original 15/15 self-tests passed.
- The main audit stopped at its first `sdk_type` SELECT with `sqlite3.OperationalError: no such column: canonical_type_ref`. The user database was not malformed: the authoritative CP37 table definition contains `super_struct_ref` but no `canonical_type_ref`. No FField row was processed, so this run produced **no evidence about +0x68**.
- The full user terminal transcript was preserved in `archive/reports/probes/SilverPalace_FProperty_RepNotify_FName_CP66_Chat_Receipt_20261222_080705_14224.txt` (Git blob `4394b95b2f0abe31af8beae20208885e60f4318c`).
- The runner archived its diagnostic report (blob `d27fb6d77cc0711966a78a5bbb25450f9d9395ed`), complete terminal log (blob `2a7ef5935c2f576aa3626e00c4b7ea85ed68e5e1`) and finalization receipt (blob `0c28263f0b5d0451910114cfd27e622e9794426a`); all readbacks passed. Final root layout and unchanged j.txt passed.

### CP66 source correction — retry prepared

- Corrected the CP37 `sdk_type` query to use only actual columns: `address,name,object_class,source_category,super_struct_ref,source_metadata_json`. Removed the nonexistent `canonical_type_ref` access.
- Added exact `PRAGMA table_info` schema guards for all four consumed tables: CP37 `sdk_type`, CP37 `sdk_field`, CP38 `sdk_nested_ffield`, and CP38 `sdk_nested_ffield_relation`.
- Expanded the synthetic suite to 20 tests (3 negative cases), including positive schema checks for all four tables and a negative check proving that a nonexistent `canonical_type_ref` is rejected before the audit.
- Added an explicit canonical/nested FField address-disjointness gate.
- Corrected source commit/blob: `2ef7c0ba1ea84d9213602357e98f24eab3432412` / `7355e9282dd9c8712bee5acf0ace48938eab3a77`.
- Corrected immutable runner commit/blob: `c3eb8b7f039a8e0df87f429115cc8aa79a0c49fc` / `2ca9d7ff336a42dd65c51da514f1913949b6729c`.
- Updated guide: `archive/docs/SILVER_PALACE_SDK_FPROPERTY_REPNOTIFY_FNAME_CP66.md`, blob `6e77477c393380337c72afe70dc519fb62f1de70`.
- Exact retry command:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/c3eb8b7f039a8e0df87f429115cc8aa79a0c49fc/archive/source/tools/core_sdk_explorer/fproperty_repnotify_fname_audit_cp66_runner.py -o /tmp/sp_cp66_runner.py && python3 /tmp/sp_cp66_runner.py
```

**Status at the end of the schema-correction cycle: superseded by the second user run below.** The initial corrected SQL implementation was not the final CP66 state. Keep `REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED`, `FPropertyLayoutValidated=NO`, Stage-2 item 2 OPEN; no UFunction/item-3 or IDA work.

### CP66 second user run — FField Name header offset defect found (2026-12-22)

User-run tag: `20261222_082321_20111`.

- GitHub authentication passed. Repository preflight passed with root `archive/` + `j.txt`, unchanged `j.txt` blob `14e89f27bdb478bc3e0357b42366823d5b2cc785`, complete recursive tree and no truncation.
- Corrected SQL source commit/blob `2ef7c0ba1ea84d9213602357e98f24eab3432412` / `7355e9282dd9c8712bee5acf0ace48938eab3a77` and all seven pinned upstream source blobs verified.
- `py_compile=PASS`; all 20/20 self-tests passed (3 negative cases).
- Main audit then failed on the first canonical FField at `0x75A040010`: CP66 reported `raw=(3435095057, 7)` and `saved=(7631020, 0)`. It failed in `validate_field_header` before the complete population was processed. No +0x68 row results or semantic conclusion were produced.
- Root cause: CP66 extracted the FName pair at header offset +0x10. The established FField header layout is vtable +0x00, FFieldClass* +0x08, Owner raw/tagged pointer +0x10, Next +0x18, FName pair +0x20, and flags +0x28. CP15 `read_field()` directly unpacks Owner from +0x10, Next from +0x18, and FName words from +0x20. CP58 independently used that CP15 reader to verify CP37/CP38 names/classes/Owners against the existing core. CP32's export serializes `name_entry_id`, `name_number_raw` and `raw_field_header_hex` from that same CP15 field object. CP38's nested materialization retains the equivalent saved pair and raw header. The failed raw pair was thus Owner's two uint32 halves, not FName. This is a CP66 bug; it does not indicate malformed CP37/CP38 data.
- The full user transcript was archived at `archive/reports/probes/SilverPalace_FProperty_RepNotify_FName_CP66_Chat_Receipt_20261222_082321_20111.txt`, blob `f04b3ebcbf42926810cb8fb34959b14aeb74462a` (credential redacted; home path normalized).
- Runner diagnostic report blob: `75e907f910a0e98e1cc90ad2e46f45d36e3be26b`, path `archive/reports/probes/SilverPalace_FProperty_RepNotify_FName_CP66_20261222_082321_20111.txt`.
- Complete terminal log blob: `b889d1c46baaef2023a5205b42fec8950a3a8567`, path `archive/reports/probes/SilverPalace_FProperty_RepNotify_FName_CP66_Terminal_20261222_082321_20111.txt`.
- Finalization receipt blob: `1db54f3cc541bd152370aaf0b2de076e28a2131f`, path `archive/reports/probes/SilverPalace_FProperty_RepNotify_FName_CP66_Finalization_20261222_082321_20111.txt`. Runner status was `SUCCESS_WITH_PROBE_FAILURE`; its archive readbacks and final repository invariants passed.

### CP66 FField Name-offset correction — third run prepared, not yet user-executed

- Corrected source now declares `FFIELD_OWNER_OFFSET = 0x10` and `FFIELD_NAME_OFFSET = 0x20`, validates each canonical/nested saved Name pair at +0x20, and explicitly documents +0x10 as Owner.
- The 20-case self-test now writes separate synthetic Owner and FName values into +0x10/+0x20 and verifies both slot interpretations; it retains 3 negative cases.
- Corrected immutable source commit/blob: `362254ae82f7a39643716c94ade5f278e4356fdb` / `2d834bc2a4edab15c6100b0ee99dd611ca6a2839`.
- Corrected runner commit/blob at canonical archive path: `774d567cdbe2208feae84e1e06a4c475362dddc7` / `53c38d71932494f9186d8a702ebd12a0d35ce0e7`. It pins the corrected source commit/blob and retains all seven upstream pins and auto-archival behavior.
- The assistant-side source/runner content and GitHub blob readbacks were verified. The corrected source's py_compile/self-tests and actual CP37/CP38 audit have **not** yet been executed on the user's Mac.
- During runner repinning, a path-only API argument briefly created a duplicate runner at repository root. This was corrected with a Git tree move: the same runner blob is now only at `archive/source/tools/core_sdk_explorer/fproperty_repnotify_fname_audit_cp66_runner.py`. Root was rechecked as exactly `archive/`, `j.txt`; j.txt remains blob `14e89f27bdb478bc3e0357b42366823d5b2cc785`; full recursive tree count 594 at the move readback, `truncated=false`.
- Updated CP66 guide: `archive/docs/SILVER_PALACE_SDK_FPROPERTY_REPNOTIFY_FNAME_CP66.md`, blob `cee4750be9c5f86a21a209c9ccfb7f5d93c165e1`.
- Second-run Chat Receipt, diagnostic report, terminal log and finalization receipt remain immutable under `archive/reports/probes/`.

Exact next macOS command:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/774d567cdbe2208feae84e1e06a4c475362dddc7/archive/source/tools/core_sdk_explorer/fproperty_repnotify_fname_audit_cp66_runner.py -o /tmp/sp_cp66_runner.py && python3 /tmp/sp_cp66_runner.py
```

**Current gate: RETRY_PREPARED_FFIELD_FNAME_OFFSET_FIXED_NOT_RUN.** Run must first pass py_compile, all 20 self-tests, exact source/upstream pins, database hashes and schema guards. Then inspect the full output/report. Keep `REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED`, second +0x68 FName word `RAW_UNINTERPRETED`, full FNamePool layout `NOT_VALIDATED`, `FPropertyLayoutValidated=NO`, roadmap item 2 OPEN. Do not start UFunction/item 3, FunctionFlags/ParmsSize interpretation or IDA association.


## CP66 successful full-population run — RepNotify FName correlation (2026-12-22)

User-run tag: `20261222_083341_23927`.

### Execution / provenance
- Corrected source commit/blob: `362254ae82f7a39643716c94ade5f278e4356fdb` / `2d834bc2a4edab15c6100b0ee99dd611ca6a2839`.
- Corrected runner commit/blob: `774d567cdbe2208feae84e1e06a4c475362dddc7` / `53c38d71932494f9186d8a702ebd12a0d35ce0e7`.
- Exact source and all seven pinned upstream files at `57158df66100894d30bfab1ef1050c8ca62b4707` verified by Git blob.
- `py_compile=PASS`; 20/20 self-tests pass, with 3 negative cases.
- CP37 DB: 998,715,392 bytes, SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`. CP38 DB: 53,800,960 bytes, SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`. Both read-only SQLite checks/manifests/counts passed.
- Audit exit 0. No core reads, new capture, live process, IDA access, game writes or SQLite writes.

### Complete FField population gates
- CP37 canonical FFields 132,274; CP38 nested FFields 10,784; total 143,058.
- Saved FName ID/second-word pairs matched raw FField headers at +0x20 for 143,058/143,058. Header layout explicitly records Owner at +0x10, Next at +0x18, FName at +0x20, flags at +0x28.
- All 10,784 CP38 relation rows retained their validated status; all 10,784 nested fields resolved through parent chains to a canonical owner.

### +0x68 / CPF_RepNotify / UFunction results
- `CPF_RepNotify` rows: 80. Nonzero +0x68 qwords: 80. Zero +0x68 qwords: 142,978.
- `FLAGGED_WITH_ZERO_FNAME=0`; `NONZERO_FNAME_WITHOUT_REPNOTIFY_FLAG=0`.
- All 80 also have CPF_Net; no RepNotify row lacks CPF_Net.
- RepNotify-bearing classes: ArrayProperty 12, BoolProperty 15, ClassProperty 2, DoubleProperty 1, FloatProperty 5, IntProperty 2, NameProperty 2, ObjectProperty 17, SoftObjectProperty 1, StrProperty 1, StructProperty 20, WeakObjectProperty 2. Distribution spans 12 common FProperty subclasses.
- Of 23,141 exported UFunction rows, all 80 nonzero +0x68 values matched an exact two-word raw FName pair. All 80 were classified as a direct-owner match (`Outer == FField Owner`); inherited 0, same-name other-owner 0, unresolved 0, ambiguous 0.
- The 80 candidate FNameEntryIds fell within the current observed FName block/cursor range. This is only a bounded range consistency check; full FNamePool layout/decoding remains unvalidated.

### Code review clarification
The report prose line saying “only its low uint32 is tested against saved FNameEntryId-based UFunction identities” is imprecise. The source first forms a tuple from both uint32 words of the +0x68 qword, and indexes exported UFunctions by their complete raw two-word UObject FName pair at +0x18. It then performs `function_by_name_pair.get(pair, [])`. Therefore every one of the 80 UFunction matches requires exact equality of both raw words. Only the separate FNameEntryId range check interprets the first uint32 as an ID candidate. The second uint32 remains semantically unnamed even though its raw bits participate in exact tuple equality. No code change was required for this clarification; it documents the behavior of the pinned source that actually ran.

### Assessment / next step
The captured-build evidence strongly supports +0x68 as `FName RepNotifyFunc`: 1:1 correlation with CPF_RepNotify, no false positives/negatives in the complete 143,058-field population, and exact raw FName-pair + direct Owner-to-UFunction resolution for all 80 nonzero cases. However, the CP66 generated result intentionally retains `REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED`. Keep that status until the individual 80 field-to-function links are exported and reviewed; do not treat this as proof that the full FProperty layout is complete.

Next bounded Stage-2 task: **CP67 read-only row-level RepNotify mapping export** from existing CP37/CP38 SQLite only. Emit each of the 80 mappings with field address/name/class, canonical owner, full raw +0x68 pair, UFunction address/name/Outer, exact match multiplicity and direct-owner resolution. Do not read the core, inspect FunctionFlags/ParmsSize, or access/modify IDA. Review mapping and duplicate/ambiguity cases before promoting the single +0x68 member label. The overall `FPropertyLayoutValidated=NO` gate remains unchanged.

### Archived artifacts
- Generated CP66 report: `archive/reports/probes/SilverPalace_FProperty_RepNotify_FName_CP66_20261222_083341_23927.txt`, blob `85af2c2c2f82964777e1f1c00f70153d11378a92`, 8,158 bytes, SHA-256 `89364782c04df6052d0057e6d91d192a26e0d184f39f34dc079f730000aa268a`.
- Runner terminal log: `archive/reports/probes/SilverPalace_FProperty_RepNotify_FName_CP66_Terminal_20261222_083341_23927.txt`, blob `abbaf6a5522dc85c2b0be5dfcf4ab2c7b5405431`.
- Finalization receipt: `archive/reports/probes/SilverPalace_FProperty_RepNotify_FName_CP66_Finalization_20261222_083341_23927.txt`, blob `e99fc93b1964567e8ac393686beef1c9b34ce957`.
- User transcript Chat Receipt: `archive/reports/probes/SilverPalace_FProperty_RepNotify_FName_CP66_Chat_Receipt_20261222_083341_23927.txt`, blob `119c970c7c4fe002e879f324a55061c01357c8ca` (credential masked; home path normalized).
- Runner archive readbacks passed; final runner status `SUCCESS`. Root exactly `archive/` + `j.txt`; j.txt blob unchanged `14e89f27bdb478bc3e0357b42366823d5b2cc785`; full recursive tree non-truncated.

**Current CP66/Stage-2 status:** CP66 complete with consistency PASS. Next: CP67 row-level RepNotify mapping export. Keep `REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED`, `FNAME_SECOND_WORD_STATUS=RAW_UNINTERPRETED`, `FNAMEPOOL_FULL_LAYOUT_STATUS=NOT_VALIDATED`, `FPropertyLayoutValidated=NO`, roadmap item 2 OPEN. Do not start UFunction/item 3, FunctionFlags/ParmsSize work or IDA association.


## CP67 prepared — row-level RepNotify FName to UFunction mapping export (2026-12-22)

### Purpose and hard scope

CP66 completed the whole-population consistency audit and found 80 nonzero FProperty-relative +0x68 qwords. All 80 matched the complete two-word raw FName pair of an exported UFunction, and all 80 were direct-owner matches. The member remains `REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED` until those individual links have been exported and reviewed.

CP67 is limited to emitting those 80 records as a machine-readable JSONL file and an accompanying text report. It reads only the existing CP37/CP38 SQLite files in read-only/query-only mode. It does not read the core, create a capture, access a live process, write either database, inspect IDA, or write game memory.

### Exact export content

One JSON object is emitted for each nonzero +0x68 field. Each object includes:
- canonical/nested source, FField address/name/class, immediate owner reference and owner tag;
- the nested-owner resolution path to the canonical CP37 sdk_type owner;
- canonical owner address/name/object class/source category/SuperStruct reference;
- the original +0x68 qword and both raw little-endian uint32 words, with the second word expressly uninterpreted;
- exact full-pair UFunction match multiplicity, direct-owner multiplicity, inherited-owner multiplicity and other-Outer multiplicity;
- every exact-pair UFunction candidate's address/name/object class/Outer address and saved Outer name/class;
- a per-row resolution result that retains duplicate or wrong-Outer candidates rather than silently discarding them.

CP67 rechecks the CP37/CP38 manifest and pinned hashes, exact table schemas/counts, all 143,058 FField saved-name/header pairs, all 10,784 validated CP38 parent relations, and equality of the CPF_RepNotify address set with the nonzero +0x68 address set. It expects exactly 80 mapping rows and reports the multiplicity histograms and reused function targets. Unrelated CPF_Net-only fields are not treated as a mapping failure.

The unique direct-owner gate requires every one of the 80 rows to have exactly one exported UFunction matching the complete two-word raw FName pair and exactly one matching UFunction whose Outer is the canonical owner. Any discrepancy remains visible in JSONL/report and produces `CP67_MAPPING_GATE_REVIEW_REQUIRED`.

### Immutable implementation

Source: `archive/source/tools/core_sdk_explorer/fproperty_repnotify_mapping_export_cp67.py`
- Commit: `554e088f77285c42bac89635bc01996bc7919788`
- Blob: `90e7c5837f85943d36f40ad5ecb85449d93634a9`

Runner: `archive/source/tools/core_sdk_explorer/fproperty_repnotify_mapping_export_cp67_runner.py`
- Commit: `2e45eeb3dc8036d9fb7126688174e9963ae2ed34`
- Blob: `4a1fbf1b74268db275bde33ea31da39a51090358`
- Pins the source and CP66 dependency by immutable commit/blob, compiles both, runs nine synthetic tests, then executes the read-only export.
- Automatically archives the text report, JSONL rows, full terminal log and finalization receipt in `archive/reports/probes/`; it checks Git blob hashes and byte-identical readbacks and verifies repository invariants.

Guide: `archive/docs/SILVER_PALACE_SDK_FPROPERTY_REPNOTIFY_MAPPING_CP67.md`
- Blob: `d61e219ee771d155159192cfb42a4fd28d7bfa92`

Exact macOS command:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/2e45eeb3dc8036d9fb7126688174e9963ae2ed34/archive/source/tools/core_sdk_explorer/fproperty_repnotify_mapping_export_cp67_runner.py -o /tmp/sp_cp67_runner.py && python3 /tmp/sp_cp67_runner.py
```

### Execution status and gates

**CP67 = PREPARED_NOT_RUN.** The current assistant environment has not run `py_compile`, the nine self-tests, or the user's local CP37/CP38 audit for CP67. No 80-row CP67 result is claimed yet. The user's runner will perform compile/self-test, exact CP37/CP38 hash/schema checks, export, and automatic archival.

Even after a clean CP67 mapping gate:
- retain `REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED` pending review of the exported 80 records;
- retain `FNAME_SECOND_WORD_STATUS=RAW_UNINTERPRETED`;
- retain `FNAMEPOOL_FULL_LAYOUT_STATUS=NOT_VALIDATED`;
- retain `FPropertyLayoutValidated=NO` and roadmap item 2 OPEN;
- do not begin UFunction/item 3, FunctionFlags/ParmsSize interpretation, or IDA association.

Next step: execute the exact command and review the complete report plus the 80 JSONL records, especially duplicate exact-pair candidates, owner multiplicity and any non-direct Outer cases.


## CP67 first user execution — CLI path-type integration defect (2026-12-22)

User-run tag: `20261222_084946_29634`.

- Pinned CP67 source/CP66 dependency downloaded and Git blob verified. CP66 + CP67 `py_compile=PASS`; all 9 original CP67 self-tests passed.
- CP67 audit exited 1 before SQLite row processing. The runner passes `args.cp37_db` and `args.cp38_db` as `str`, while CP66 `verify_input()` calls `.stat()` directly. Exact error: `AttributeError: 'str' object has no attribute 'stat'`. This is a CP67 integration bug; it is not a failure of CP37/CP38 hashes, schema or data.
- `ROWS_EXISTS=NO`; no 80-row map was produced, and no CP67 mapping or promotion conclusion is claimed.
- Scope markers from the user run: `CORE_READS=0`, `NEW_CORE_CAPTURE=NO`, `LIVE_PROCESS=NO`, `IDA_ACCESS=NO`, `GAME_MEMORY_WRITE=NO`, `DATABASE_WRITES=NO`.
- Diagnostic report: `archive/reports/probes/SilverPalace_FProperty_RepNotify_Mapping_CP67_20261222_084946_29634.txt`; 425 bytes; SHA-256 `0109904a6e00e0821c9517d817b28aa517ce79b58ce37f34a351d509cab22c92`; blob `3f0a4d5f86df5f4eca648b2840d4a1787ef0a088`.
- Full terminal log: `archive/reports/probes/SilverPalace_FProperty_RepNotify_Mapping_CP67_Terminal_20261222_084946_29634.txt`; 4,620 bytes; SHA-256 `9f1770a6b39315960530bc7986a663583e4fb89398c52a60a2bb069411104025`; blob `4e067107fa55c8684e6d5be305263c16556063d7`.
- Failure finalization receipt: `archive/reports/probes/SilverPalace_FProperty_RepNotify_Mapping_CP67_Finalization_20261222_084946_29634.txt`; 969 bytes; SHA-256 `01a242bb66c1f76fb34ecde6a0949c1005568fc0cdc61a4b51be7c5c6d59ef69`; blob `8e6633a67cd043cbd68ec66d75736fb48bcc955a`.
- The runner initially saw a transient 404 on post-upload readback; its failure recovery subsequently found the report. The corrected runner implements up to 8 readback attempts with one-second intervals.
- User-pasted terminal output is separately preserved at `archive/reports/probes/SilverPalace_FProperty_RepNotify_Mapping_CP67_Chat_Receipt_20261222_084946_29634.txt`, labeled normalized transcription rather than byte-identical local log.

### Corrected retry

- CP67 source now converts both CLI database inputs to expanded `pathlib.Path` objects before calling CP66 `verify_input()` and `open_readonly()`. A tenth synthetic self-test asserts string-to-Path normalization.
- Updated runner pins the corrected source, requires 10 self-tests, and retries transient GitHub readback 404s.
- Corrected source commit/blob: `24e7df037ec9ca549b85d1dd5403d8b933fb868f` / `c987d76cfd64f004fba260ee65a0b9852fcb7922`.
- Corrected runner commit/blob: `2926cfc79d52a9ad68b7caa092741bcb114d2dc6` / `ca03cae53bd4346662ee31553fcd0407c1b27203`.
- Guide: `archive/docs/SILVER_PALACE_SDK_FPROPERTY_REPNOTIFY_MAPPING_CP67.md` now records the failed execution, correction, exact retry command and preserved gate state.

Exact next macOS command:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/2926cfc79d52a9ad68b7caa092741bcb114d2dc6/archive/source/tools/core_sdk_explorer/fproperty_repnotify_mapping_export_cp67_runner.py -o /tmp/sp_cp67_runner.py && python3 /tmp/sp_cp67_runner.py
```

Status: `CP67_RETRY_PREPARED_NOT_RUN`. Do not treat the first CP67 run as data evidence. Do not promote +0x68. Retain `REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED`, `FNAME_SECOND_WORD_STATUS=RAW_UNINTERPRETED`, `FNAMEPOOL_FULL_LAYOUT_STATUS=NOT_VALIDATED`, `FPropertyLayoutValidated=NO`, roadmap item 2 OPEN; no Stage 3, FunctionFlags/ParmsSize, or IDA association.


## CP67 second user execution — owner-scoped mapping review and gate correction (2026-12-22)

User-run tag: `20261222_085839_33090`.

The corrected path-normalization source passed CP66/CP67 compile checks and all 10 then-current CP67 tests. CP37/CP38 audits emitted the complete 80-row JSONL, but old gate exited 1 with `CP67_MAPPING_GATE_REVIEW_REQUIRED`. This was a false negative in owner-scoped mapping classification, not a row extraction or database error.

### 80-row evidence review

- 80 JSONL rows and 80 unique field addresses.
- All 80 carry `direct_owner_match_multiplicity=1`; independently selecting each row's candidates where `ufunction_outer == canonical_owner_address` yields exactly one candidate. Zero owner-scoped violations.
- Exact-pair global multiplicities: 71 rows with one candidate, 4 rows with two, and 5 rows with five. Nine rows have same-name UFunctions from other classes.
- Collision groups: `OnRep_bEnabled` across AtomGameplayVolume/SkyLight/AudioVolume/Light/ExponentialHeightFog (5); `OnRep_PlayerState` across Pawn/Controller (2); `OnRep_StaticMesh` across LightWeightInstanceStaticMeshManager/StaticMeshComponent (2). Every row in each group has exactly one direct-owner UFunction.
- Root cause in `build_mapping_row()`: old logic only labelled a row `DIRECT_OWNER_EXACT_PAIR_UNIQUE` when both `len(matches)==1` and `len(direct)==1`. If one direct candidate existed alongside same-name functions under other Outers, the code fell through to `EXACT_PAIR_MATCH_OTHER_OUTER`. The aggregate gate counted that label, so it reported 71 instead of the correct 80 direct-owner mappings.
- The gate now means exactly one direct-owner exact-pair match per field. Rows with extra global candidates get `DIRECT_OWNER_EXACT_PAIR_UNIQUE_WITH_OTHER_OUTER_MATCHES`; candidate multiplicity remains fully visible.
- Old `REUSED_UFUNCTION_TARGETS` summed every matching candidate from every row, so the 9 global collision rows created misleading cross-row target-reuse counts. The corrected `REUSED_DIRECT_OWNER_UFUNCTION_TARGETS` only counts exact candidates where `Outer == canonical owner`.
- Actual direct-owner target reuse: `SceneComponent::OnRep_Transform` (`0x78A55D610`) is referenced by six transform fields (bAbsoluteScale, bAbsoluteRotation, bAbsoluteLocation, RelativeScale3D, RelativeRotation, RelativeLocation); `AbilitySystemComponent::OnRep_OwningActor` (`0x78A77A010`) is referenced by AvatarActor and OwnerActor.
- Correct interpretation of the existing exported rows: 80/80 direct-owner mappings unique; the 9 other-Outer names are normal class-scoped FName collisions, not unresolved/ambiguous property targets.

### Trace of repeated-looking failures

1. CP66 first attempt: incorrect SQL schema assumption (`canonical_type_ref` vs actual `super_struct_ref`).
2. CP66 second attempt: FField header FName offset was incorrectly read at +0x10 instead of +0x20.
3. CP67 first attempt: CLI path strings were passed to CP66's `verify_input()` which requires `Path`; fixed by normalizing both paths.
4. CP67 second attempt: owner-scoped mapping was mistakenly gated on global FName-pair uniqueness; the data was exported completely, but the code labelled 9 valid matches as review-required.
5. The apparent multiple error lines in this run were not separate executions. `CP67_AUDIT_EXIT=1` and `PROBE_EXIT_STATUS=1` are the same audit status; `RUNNER_EXIT_STATUS=1` propagates it. Existence-check HTTP 404 responses occur before upload because the unique new artifact path does not yet exist; all subsequent report/JSONL/log/receipt readbacks were verified. Updated runner suppresses expected pre-upload 404s as `NOT_FOUND=EXPECTED`.

The common process weakness was insufficient integration-level synthetic coverage: earlier tests exercised single owner/unique name cases but omitted CLI-path integration and same-FName UFunctions across multiple classes. CP67 source now has an 11-case synthetic suite including five different class owners that share `OnRep_bEnabled`, direct-owner filtering, and a check that unrelated global candidates are not reported as reused direct targets.

### Corrected implementation commits

- Source commit/blob: `da4a2a62e31dedf0107a56dd5076611629a5575f` / `e20f0e638e756284ec5acd2f7e10525ba22bebb3`.
- Runner commit/blob: `d07f4b9a87dfd7f7bee34885343ec88ca6c74e1c` / `7e11efdc6a8e4e093bb2ec08f751c9d47b4bd6fb`.
- New source classifies a unique direct owner separately from other-Outer collisions, gates on `direct_owner_match_multiplicity==1`, reports global collision rows separately, and counts reused targets only after direct Outer filtering. On a clean 80/80 gate it emits `REPNOTIFYFUNC_OFFSET_STATUS=CONFIRMED_IN_CAPTURED_BUILD`.
- Runner pins the corrected source, requires 11 tests, and logs expected pre-upload 404s as `NOT_FOUND=EXPECTED`.
- The source and runner blobs were read back from GitHub. The new 11-case suite has not been run on the user's Mac in this cycle. The already-archived JSONL was independently checked and satisfies the corrected gate, so rerunning the large CP37/CP38 extraction is not necessary to establish the current mapping result.

### Archived second-run artifacts

- Report `archive/reports/probes/SilverPalace_FProperty_RepNotify_Mapping_CP67_20261222_085839_33090.txt`, blob `4070b9b6d398511a731316c63a441dcef46b01df`, 19,989 bytes, SHA-256 `56c3de21b2d47c1045501c858f9243d819b56a118febd34211479783014e5508`.
- JSONL `archive/reports/probes/SilverPalace_FProperty_RepNotify_Mapping_CP67_Rows_20261222_085839_33090.jsonl`, blob `7b970bfdae6d107846ea3a6fd52a702338d0c4a1`, 87,823 bytes, SHA-256 `8ec4d42e3073eab2a3c047336218831994aa757e736dc1c06394040d1a6c1c55`.
- Terminal `archive/reports/probes/SilverPalace_FProperty_RepNotify_Mapping_CP67_Terminal_20261222_085839_33090.txt`, blob `87be0e008dbe8e51459d7c0166a513dd22c65a89`, SHA-256 `b4df3be2c27b67841cdfe617ffeec09f5eb5fd586591f362615634ff25ea4775`.
- Finalization receipt `archive/reports/probes/SilverPalace_FProperty_RepNotify_Mapping_CP67_Finalization_20261222_085839_33090.txt`, blob `e5f6eded61156f43f4790c2c776a7f4aa4f4c98a`, SHA-256 `a37406c1d46cbd8a4b4d80700d3571ccf4da2e4c41596c8a399ee655ab9d98e4`.
- User Chat Receipt is committed separately at `archive/reports/probes/SilverPalace_FProperty_RepNotify_Mapping_CP67_Chat_Receipt_20261222_085839_33090.txt`.

### Stage-2 status after reviewing the data

Promote the captured-build member identity to `FProperty +0x68 = FName RepNotifyFunc` (`REPNOTIFYFUNC_OFFSET_STATUS=CONFIRMED_IN_CAPTURED_BUILD`), because all 80 actual rows have one exact-pair direct-owner UFunction. Keep `FPropertyLayoutValidated=NO`: this confirms one member only, not the complete FProperty layout. Keep `FNAME_SECOND_WORD_STATUS=RAW_UNINTERPRETED`, `FNAMEPOOL_FULL_LAYOUT_STATUS=NOT_VALIDATED`, roadmap item 2 OPEN. Do not start Stage 3, FunctionFlags/ParmsSize, or IDA association.


## Systemic probe-handoff correction — mandatory pre-delivery validation (2026-12-22)

The user correctly called out a repeated pattern: successive probes were being delivered after compile/helper tests but before the full integration contract had been exercised. This shifted debugging and test cycles onto the user's Mac. This is an assistant-side process defect, not random user-machine instability.

### Root causes evidenced by the CP66/CP67 history

1. CP66 first attempt: SQL selected nonexistent `canonical_type_ref`; actual CP37 schema uses `super_struct_ref`. The source was not gated against the exact table schema.
2. CP66 second attempt: FName was read from FField Owner slot +0x10 rather than FName +0x20. A header test did not use distinct synthetic Owner/Next/FName words to assert every offset.
3. CP67 first attempt: actual CLI entrypoint passed `argparse` string paths to CP66 `verify_input()`, which expected `pathlib.Path`. Helper tests did not invoke the real CLI entrypoint with parsed types.
4. CP67 second attempt: same complete FName pairs across several class Outers were classified as globally ambiguous. Tests did not model cross-class duplicate function names or separately verify row classification and gate aggregation.
5. The old CP67 reused-target histogram counted all global candidate matches, not only exact direct-owner matches.
6. New GitHub paths naturally returned 404 on existence checks before upload; the runner logged these expected not-found responses with failure-looking exit markers.

### New mandatory standard

Added [`archive/docs/PROBE_PREDELIVERY_VALIDATION.md`](PROBE_PREDELIVERY_VALIDATION.md) and rule 11 to `archive/docs/REPOSITORY_RULES.md`. Future user-run commands require, as applicable:
- pinned source/dependency/runner blob verification and compilation;
- unit tests plus permanent regression tests for all previous failures;
- exact CLI entrypoint integration with actual parsed argument types;
- SQLite fixtures matching exact `PRAGMA table_info` schemas, manifests and metadata, using read-only/query-only mode;
- external runner simulation for expected 404, upload/readback, transient failure, conflicts and separate probe/archive statuses;
- exact handoff/pin/default-path review before producing a command.

A probe is NOT READY when only `py_compile` and helper tests pass. Do not deliver "it compiles, try it". If a required preflight cannot be run in the current environment, state that explicitly; do not imply it passed.

### Reuse existing user-side data

CP67 already produced an 80-row JSONL and all 80 were independently validated by owner-scoped matching. The fixed classifier/aggregate logic was reprocessed against the saved rows. A full 998 MB/54 MB CP37/CP38 scan is unnecessary for that correction and must not be repeated.

### Current CP67 implementation state

- Source with owner-scoped resolution, direct-only reuse histogram and five-owner duplicate-name regression: commit `da4a2a62e31dedf0107a56dd5076611629a5575f`, blob `e20f0e638e756284ec5acd2f7e10525ba22bebb3`.
- Runner pins that source and requires 11 self-tests; expected existence-check 404s are labeled as expected: commit `d07f4b9a87dfd7f7bee34885343ec88ca6c74e1c`, blob `7e11efdc6a8e4e093bb2ec08f751c9d47b4bd6fb`.
- The archived user JSONL was verified separately: 80/80 exactly one direct-owner full-pair UFunction, zero owner-scoped violations. Real direct-target reuse only: `SceneComponent::OnRep_Transform` for six fields; `AbilitySystemComponent::OnRep_OwningActor` for two.
- The 11 revised tests are committed but have not been executed in the user's Mac environment in this cycle. Do not claim them as run/passed. The assistant's current environment could not resolve external GitHub DNS, so local execution of those exact source files was not possible here either. This limitation must be stated when relevant.
- Captured-build member status is `REPNOTIFYFUNC_OFFSET_STATUS=CONFIRMED_IN_CAPTURED_BUILD`; overall `FPropertyLayoutValidated=NO`, second FName word raw/uninterpreted, full FNamePool layout not validated, roadmap item 2 remains OPEN. No Stage 3/FunctionFlags/ParmsSize/IDA work.

The new validation standard applies to every future probe, not just CP67.


## CP67 independent data recheck and handoff QA — 2026-12-22

### Archived row-level evidence re-read

The 80-row JSONL was fetched by its committed Git blob `7b970bfdae6d107846ea3a6fd52a702338d0c4a1` and independently re-evaluated, rather than relying only on the previous summary:

- JSONL lines: 80; unique FField addresses: 80.
- Exact-pair global multiplicity histogram: `1:71, 2:4, 5:5`.
- Direct-owner multiplicity histogram: `1:80`.
- Filtering each row's actual candidate records by `ufunction_outer == canonical_owner_address` gives exactly one direct candidate for all 80 rows; owner-scoped violations: 0.
- Reused direct-owner target addresses: `0x78A55D610` for six fields and `0x78A77A010` for two fields.
- This reconfirms the row-level evidence for `FProperty +0x68 = FName RepNotifyFunc` in the captured build. The complete FProperty layout remains unvalidated.

### Current CP67 source/runner static review

Active source commit/blob: `da4a2a62e31dedf0107a56dd5076611629a5575f` / `e20f0e638e756284ec5acd2f7e10525ba22bebb3`.

Active runner commit/blob: `d07f4b9a87dfd7f7bee34885343ec88ca6c74e1c` / `7e11efdc6a8e4e093bb2ec08f751c9d47b4bd6fb`.

CP66 dependency commit/blob: `362254ae82f7a39643716c94ade5f278e4356fdb` / `2d834bc2a4edab15c6100b0ee99dd611ca6a2839`.

The exact pinned files were read back from GitHub and inspected. Static review found that the current runner is still not a valid user handoff:

1. The source reports 11 synthetic cases, but those tests do not invoke the exact `argparse` CLI entrypoint. The added path test checks `normalize_database_path()`, not the complete parsed-arguments → `main()` → `audit()` boundary.
2. The runner runs only `py_compile` and the 11 source helper tests before immediately scanning the user's real CP37/CP38 files. There is no reduced SQLite fixture that exercises the exact consumed schema, manifest metadata, read-only path and success/failure relationships.
3. There is no fake-`gh` runner simulation for expected initial 404, identical/conflicting existing files, upload, readback, transient/permanent 404, non-404 errors, byte mismatch, authentication and independent probe/archive statuses.
4. On the success path, the finalization receipt hardcodes `REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED`, contradicting the source's `CONFIRMED_IN_CAPTURED_BUILD` status after a clean 80/80 gate.
5. The runner writes and archives its terminal log before the finalization receipt and final invariant checks. Since `LOG.exists()` is then true, the `finally` block does not rewrite it; the archived terminal log omits the final sequence of events.

These findings are implementation/handoff defects. They do not invalidate the already archived CP67 row data. The old 10-test runner at `2926cfc...` is superseded; the current 11-test runner has **not** been executed in this cycle. The assistant environment could read the pinned GitHub files but local download/compile was unavailable because `raw.githubusercontent.com` DNS resolution failed. No current compile/test pass is claimed and no new Terminal command is authorized.

### Required correction before the next CP67 handoff

- Add actual CLI entrypoint integration using the same `argparse` types/defaults the user path invokes.
- Add disposable CP37/CP38 SQLite fixtures matching the exact production `PRAGMA table_info`, manifests and metadata; cover at least successful output, missing columns, malformed/empty metadata, dangling owner, duplicate identity and nested-parent failure; verify read-only/query-only and unchanged DBs.
- Add a fake-`gh` executable/process adapter suite covering auth, expected not-found, identical/conflicting existing file, upload, readback, transient/permanent 404, non-404 failure, byte mismatch and separate probe/archive status.
- Derive the receipt's RepNotify status from the actual probe result; never hardcode the stale state.
- Make the terminal log complete without circularly claiming its own upload/readback in a log that had to be uploaded earlier. Use a staged/final event journal plus a final local log snapshot and receipt ordering, with tests for the final bytes/readback.
- Execute every applicable gate against exact immutable source/dependency/runner pins before any user command.

### Stage-2 roadmap status

- `FProperty +0x68 = FName RepNotifyFunc`: `CONFIRMED_IN_CAPTURED_BUILD` from the 80/80 owner-scoped row evidence.
- `FPropertyLayoutValidated=NO`; roadmap item 2 remains OPEN.
- Keep the second FName word raw/uninterpreted and full FNamePool layout not validated.
- Do not begin Stage 3, FunctionFlags/ParmsSize or IDA association until Stage 2's complete acceptance criteria are met.



## CP68 static declaration-to-residual reconciliation — 2026-12-22

This was a source/report reconciliation only. It reused the committed CP53 residual-coverage report and pinned public Unreal declarations. No CP37/CP38 SQLite database, core dump, live process, IDA database or game state was read or changed.

### ByteProperty +0x70 — Enum member candidate

The CP53 report's exact typed-reference inventory records:

- `ByteProperty +0x70 REGISTRY_TYPE_REFERENCE=1614`; 454 of 2,068 ByteProperty rows are NULL.
- The 1,614 non-null targets split into 1,565 `UEnum / Enum` and 49 `UEnum / UserDefinedEnum` registry matches.
- Every non-null target is marked `UOBJECT_REGISTRY_TARGET_VERIFIED` and `UOBJECT_REGISTRY_MATCH`; NULL values remain legitimate nulls and are not failures.

The pinned Unreal declaration at `UnrealEngine/UnrealEngine`, commit `57158df66100894d30bfab1ef1050c8ca62b4707`, file `Engine/Source/Runtime/CoreUObject/Public/UObject/UnrealType.h`, blob `6390b9fba64668ba1123cc6667759b5e9a5ed885`, declares `TObjectPtr<UEnum> Enum` in `FByteProperty` at line 2211.

This is strong cross-evidence for the semantic candidate `FByteProperty::Enum` at captured slot +0x70. Because this public header contains 5.8-era conditional/deprecation material and is not the shipping game's exact source snapshot, retain the member label as `SUPPORTED_CANDIDATE_ONLY`; do not claim exact-build source identity.

### StructProperty +0x70 — Struct member candidate

The same CP53 inventory records:

- `StructProperty +0x70 REGISTRY_TYPE_REFERENCE=30440`.
- All 30,440 targets are exact USTRUCT registry matches: 30,370 `UScriptStruct / ScriptStruct` and 70 `UScriptStruct / UserDefinedStruct`.
- All targets are marked `UOBJECT_REGISTRY_TARGET_VERIFIED` and `UOBJECT_REGISTRY_MATCH`.

The same pinned `UnrealType.h` blob declares `TObjectPtr<class UScriptStruct> Struct` in `FStructProperty` at line 6408. This strongly supports `FStructProperty::Struct` for captured +0x70, but remains `SUPPORTED_CANDIDATE_ONLY` pending an exact shipping-build source/constructor cross-check.

### Boundary on other raw windows

The pinned `EnumProperty.h` at the same upstream commit (blob `745ea4f20fdc884b360e524df1ed6eb402881c42`) declares `FEnumProperty::UnderlyingProp` and `FEnumProperty::Enum`; the already completed CP51/CP52 row-level checks cover the nested UnderlyingType and UEnum slots. Do not reinterpret the separate residual +0x80/+0x88 qwords from CP53 as those members.

The pinned `Field.h` blob `7f3d26ab5d1754c76dca54f70bfc8a9ced23288c` shows that `FFieldClass` stores its name, class/id/cast flags, superclass, default object and `ConstructFn`; it exposes no `GetSize` or class-size member. Therefore the captured FFieldClass descriptor cannot, by itself, certify the allocation extent of an individual property object. Raw qwords at +0x78/+0x80/+0x88 outside the already proven class members remain opaque until exact object-size/constructor evidence exists.

The same upstream header makes some fields conditional on `WITH_EDITORONLY_DATA`, `WITH_METADATA` and `UE_WITH_CONSTINIT_UOBJECT`; for example, `FBoolProperty::SetBitFunc` exists only under `UE_WITH_CONSTINIT_UOBJECT`. The current public source also carries 5.8-era deprecation annotations. These declarations are useful semantic references, not an offset template for the estimated UE 5.4/5.5 target. No member name or offset was promoted from compile-condition assumptions.

### Current Stage-2 interpretation

- `FByteProperty +0x70 -> Enum`: `SUPPORTED_CANDIDATE_ONLY`; 1,614 exact UEnum targets, 454 NULL.
- `FStructProperty +0x70 -> Struct`: `SUPPORTED_CANDIDATE_ONLY`; 30,440 exact UScriptStruct targets.
- CP51/CP52 enum and nested-byte relations remain closed under their prior row-level evidence.
- The unresolved nonzero qwords beyond confirmed class members are not automatically property payloads; allocation boundary remains unproven.
- `FPropertyLayoutValidated=NO`; Stage 2 stays OPEN. No Stage 3/UFunction or IDA association.

### Next bounded investigation

Continue from existing reports only. Prioritize a class-by-class inventory that distinguishes (1) source-declared subclass members already covered by exact CP53/CP51/CP52 references, (2) conditional members whose compile-time feature is unknown, and (3) qwords outside any established class member range. Do not schedule a new broad core/SQLite scan until a specific unresolved relation needs row-level evidence.


## CP69 exact FField allocation-boundary route — 2026-12-22

### Finding

A more direct target-size mechanism was identified in the pinned public Unreal source:

- Upstream repository: `UnrealEngine/UnrealEngine`
- Commit: `57158df66100894d30bfab1ef1050c8ca62b4707`
- `Engine/Source/Runtime/CoreUObject/Public/UObject/Field.h`
- Blob: `7f3d26ab5d1754c76dca54f70bfc8a9ced23288c`

The base `FField` virtual `GetFieldSize() const` returns `sizeof(FField)` (around line 633). The `DECLARE_FIELD_API(TClass, ...)` macro declares the override to return `sizeof(TClass)` (around line 347). The same macro's allocation uses `FMemory::Malloc(InSize)`; `IMPLEMENT_FIELD(TClass)` constructs the concrete class with `new TClass(InOwner, InName)`.

This means a target build retaining this engine mechanism can expose the exact concrete FField allocation size through its vtable. This is preferable to inferring the allocation end from the last raw qword or from an unrelated owner PropertiesSize.

**Not yet confirmed in the Silver Palace binary.** The source is a public newer Unreal source snapshot, not the exact game's source. Target vtable slot and returned constant remain hypotheses until checked against the existing IDA database.

### Why the vtable data is already available

CP32's canonical SDK export retains the original FField `raw_field_header_hex` in `sdk_field.source_metadata_json`; CP37 preserves that metadata JSON. CP38 nested FField metadata explicitly contains `vtable`, `field_class_descriptor`, and `raw_field_header_hex`. Thus both canonical and nested vtable pointers can be recovered from existing CP37/CP38 databases without reopening the core dump.

Existing local input pins:
- CP37: `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`; 998,715,392 bytes; SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`.
- CP38: `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite`; 53,800,960 bytes; SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`.

The vtable is the first uint64 at FField header +0x00; ClassPrivate is +0x08; Owner +0x10; Next +0x18; FName +0x20. CP38's explicit `vtable` must match the raw-header qword. Any discrepancy is a hard failure.

### Target vtable method slot is conditional

In the public header, `GetFieldClassPrivate()` is a virtual method before `GetFieldSize()` only under `UE_WITH_CONSTINIT_UOBJECT`. Therefore the likely target slot for `GetFieldSize()` is:
- slot 0 when that compile feature is absent;
- slot 1 when present.

Do not assume which configuration Silver Palace used. The future IDA probe must inspect both slots and identify the size method by its body/decompiled return value, while independently recognizing the class-descriptor-returning method when present. It must not infer the role from slot number alone.

Existing static IDA/core identity pins: image base `0x100000000`; runtime slide `0x4D0000`; static EA = runtime VA - slide; executable 223,521,760 bytes; SHA-256 `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`; UUID `149022EB5FDB350F8818F8AB7AE9DAA0`.

### Acceptance conditions for the future bounded probe

- Extract one representative sample and every distinct vtable per class from CP37+CP38, with exact class/descriptor/header checks.
- Map each slot 0/1 target through the established slide and require a loaded executable IDA segment/function.
- Prove the candidate function returns a constant SIZE_T for the concrete class. It must be consistent across all vtables of that class; same function address across equal-size classes is permitted.
- Independently disambiguate `GetFieldClassPrivate` from `GetFieldSize` by descriptor-pointer evidence where present.
- Cover every field class represented by canonical+nested populations; unresolved or mixed slot behavior blocks promotion.
- Compare each returned size against all independently validated member ends. Explicitly check MapProperty through +0x98 and SetProperty's complete sparse-layout tail.
- Report all classes and vtables, not only a histogram; no IDB changes or semantic renames.

This future probe is IDA-static plus read-only CP37/CP38 SQLite. It requires no core reads, no new capture, no live process, no game writes.

### Pre-delivery state

A research note was added at `archive/docs/SILVER_PALACE_SDK_FPROPERTY_GETFIELDSIZE_VTABLE_BOUNDARY_CP69.md`. This is preparation only: no source/runner probe has been built or executed, no target vtable slot has been identified, and no `sizeof` value has been recovered from Silver Palace. There is no user command.

Before handoff, apply all applicable gates in `PROBE_PREDELIVERY_VALIDATION.md`: unit/regression, actual entrypoint, exact SQLite fixtures, IDA API shim, fake-`gh` archive simulation, pinned source/dependency/runner hashes, and repo invariants. Since these checks are not yet run, retain `FPropertyLayoutValidated=NO`, Stage 2 OPEN, and keep Stage 3/UFunction blocked.

## CP69 vtable slot declaration-order verification — 2026-12-22

The public-source slot prediction was checked against the actual declaration order and the Itanium C++ ABI before probe implementation:

- In the pinned Field.h blob 7f3d26ab5d1754c76dca54f70bfc8a9ced23288c, conditional FField::GetFieldClassPrivate() is declared at lines 618–620; FField::GetFieldSize() is declared at 633–636; the explicit virtual destructor ~FField() is declared later at line 670.
- DECLARE_FIELD_API places the conditional override declaration before the GetFieldSize override point (lines 304–309). The conditional implementation returns &TClass::ConstInitClass (lines 290–292, 367–368), which gives the expected descriptor-pointer role to identify in the target.
- Itanium C++ ABI §2.5.2 orders virtual function entries by declaration order and allocates a pair of entries for a virtual destructor. Because ~FField() is declared after the earlier methods, those destructor entries follow them. It does not shift GetFieldSize to slots 2/3.
- Therefore the pinned-source prediction remains: no UE_WITH_CONSTINIT_UOBJECT → GetFieldSize slot 0; feature enabled → GetFieldClassPrivate slot 0 and GetFieldSize slot 1.

This closes only the source/ABI ordering ambiguity. The Silver Palace feature configuration, actual vtable contents, method bodies, returned sizes and class-by-class consistency remain unverified. Keep inspection of both slots, require descriptor-return disambiguation where present, and retain every vtable row. No target IDA database was accessed in this static review; no probe was built/run or command authorized. CP69 note: archive/docs/SILVER_PALACE_SDK_FPROPERTY_GETFIELDSIZE_VTABLE_BOUNDARY_CP69.md, blob d3030fea62caf9bc7b67a2c45ec40f0e1ad49690.

The initial suspicion that the virtual destructor might occupy slots 0/1 and shift the relevant methods to 2/3 was rejected after checking the ABI's explicit declaration-order rule. Do not revive that discarded assumption.



## CP68 follow-up — class-by-class FProperty residual matrix (2026-12-22)

A static reconciliation was added at [SILVER_PALACE_SDK_FPROPERTY_RESIDUAL_CLASS_MATRIX_AFTER_CP68.md](SILVER_PALACE_SDK_FPROPERTY_RESIDUAL_CLASS_MATRIX_AFTER_CP68.md), commit `72f3c799429fd48bf495972860960aa6a17e3210`, blob `adfb20626fb669daf486696eb68f2a2339096e73`.

This work re-read the committed CP53 residual report and reconciled its class/slot list against CP50–CP67. No CP37/CP38 local database, core, live process, IDA database or game state was opened; no probe was built/run and no Terminal command was authorized.

### Reconciliation results

- Removed from the old CP53 opaque list: common +0x68 rows, now `FName RepNotifyFunc CONFIRMED_IN_CAPTURED_BUILD` after CP66/CP67; Map/Set payload tails after CP54/CP55; SoftClassProperty +0x78 after CP61; FieldPathProperty +0x70 descriptor identity after CP57 (member name remains candidate only).
- Preserved as supported/candidate payload relations: BoolProperty +0x70 descriptor semantics (20,672 rows, names/physical offset not promoted); ByteProperty +0x70 UEnum references (canonical and nested NULLs preserved); EnumProperty +0x70 UnderlyingType child and +0x78 UEnum; OptionalProperty +0x70 ValueProperty (35/35); reference-family +0x70 slots; StructProperty +0x70 USTRUCT references (30,440, member label candidate only); MapProperty and SetProperty tails; ArrayProperty +0x78 nested-child relation.
- Residual opaque slots are now enumerated exactly by class/offset/count in the matrix: BoolProperty +0x78/+0x80; ByteProperty +0x78/+0x80; EnumProperty +0x80/+0x88; FloatProperty +0x70/+0x78; IntProperty +0x70/+0x78; NameProperty +0x70/+0x78; ObjectProperty +0x78/+0x80; StructProperty +0x78/+0x80; TextProperty +0x70/+0x78. These are raw values only: no in-object, pointer or function-pointer claim is made.
- Common-header status remains explicit: +0x34 and +0x40 are zero for 143,058/143,058 and the ArrayDim/RepIndex candidates are falsified; +0x38 is EPropertyFlags-compatible with the ReferenceParm exceptions still visible; +0x44 remains an Offset_Internal candidate supported by owner-bound checks but not exact-build member-name promoted.
- Two separate exceptions remain: 22 Parm+ConstParm+ReferenceParm rows without OutParm (RPC/Net explanation is a strong match but FUNC_Net has not been validated); and StructProperty ST_WaterfallSettings_Material_Sewage child extent/PropertiesSize 200 versus ElementSize candidate 208. PropertyCollector remains the separately documented synthetic-owner exception.

### Next bounded step and guardrails

Proceed with an offline, read-only CP37/CP38 opaque-tail identity reconciliation limited to the exact class/slot list in the matrix. Match only against existing validated canonical/nested FField, FFieldClass descriptor and UObject identity indexes; retain null/unresolved/duplicate outcomes; do not promote member names from identity matches alone. No broad core scan is justified.

CP69 remains DEFERRED. Revisit GetFieldSize/vtable only if the residual identity pass exposes a concrete question that depends on the object-allocation boundary. Stage 2 remains OPEN; no Stage 3/UFunction, FunctionFlags/ParmsSize interpretation or IDA association.

No probe command is authorized: Rule 11 exact CLI, SQLite-fixture, fake-gh and remaining pre-delivery validation gates must be completed before any handoff.


## CP70 — FProperty opaque-tail identity reconciliation prepared and pre-delivery-tested (2026-12-22)

CP70 implements the next bounded Stage-2 task from the CP68 residual class matrix. It reads only the existing CP37 Property Navigator and CP38 Nested FFields SQLite databases in read-only mode. It does not open the core, create a dump, attach to the game, read live memory, use IDA, or write game state.

The residual canonical CP37 list is exactly 18 class/slot combinations:
- BoolProperty +0x78/+0x80; ByteProperty +0x78/+0x80; EnumProperty +0x80/+0x88.
- FloatProperty +0x70/+0x78; IntProperty +0x70/+0x78; NameProperty +0x70/+0x78.
- ObjectProperty +0x78/+0x80; StructProperty +0x78/+0x80; TextProperty +0x70/+0x78.

Canonical CP37 rows and nested CP38 rows are classified and reported separately. CP53's expected opaque counts (nonzero rows / unique raw values) are applied only to canonical rows. CP38 nested relation counts are independently checked: ArrayProperty +0x78=7,033; MapProperty +0x70=1,690; MapProperty +0x78=1,690; SetProperty +0x70=336; OptionalProperty +0x70=35.

Identity lookup is restricted to existing indexed identities: canonical FField, nested FField, FFieldClass descriptors (corroborated with raw header +0x08), and UObject identities from CP37's validated registry relations plus CP38 nested `pointer_slots_raw[].uobject` entries whose embedded identity address exactly equals the raw slot address. Conflicting identities are retained as AMBIGUOUS; NULL, unresolved and unreadable-extension outcomes remain explicit. An address match does not, by itself, prove a C++ member name, physical in-object membership, pointer-vs-scalar semantics or a function pointer.

Pinned existing local inputs:
- CP37 `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`: 998,715,392 bytes; SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`.
- CP38 `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite`: 53,800,960 bytes; SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`.
Expected rows: CP37 sdk_type=40,639, sdk_field=132,274, sdk_property_ref=234,149; CP38 sdk_nested_ffield=10,784, sdk_nested_ffield_relation=10,784.

Committed artifacts:
- Source `archive/source/tools/core_sdk_explorer/ffield_opaque_tail_identity_reconciliation_cp70.py`; immutable source commit `a185b0ee91c3f165006cfd4a1f6a81e16f1348f1`; blob `0882ec1c1d7219b97dce588313f11aafda0941c1`.
- Runner `archive/source/tools/core_sdk_explorer/ffield_opaque_tail_identity_reconciliation_cp70_runner.py`; immutable runner commit `4619b05f97b67045d58722f51f560dd8e120b0a6`; blob `26b6be07b8008d56a2df60c55b7f200267fc5766`.
- Guide `archive/docs/SILVER_PALACE_SDK_FPROPERTY_OPAQUE_TAIL_IDENTITY_CP70.md`; blob `c0873b5a685fafa0f14712250e287c8de61a44ca`.

Actual pre-delivery validation executed on the exact locally tested source/runner bytes:
- Source `py_compile` and runner `py_compile`: PASS.
- CP70 self-test and exact CLI/SQLite fixtures: 26 tests PASS, including 8 negative and 4 ambiguity cases. These exercised valid output, exact schema and declared-type checks, manifest/integrity gates, read-only writes rejected, fixture DB bytes unchanged, report overwrite refusal, missing input/column/slot, malformed/duplicate JSON metadata, dangling owner, raw-header descriptor mismatch, nested-parent failures, nested UObject address/identity conflict and unreadable extension.
- Fake `gh` runner integration: 13 cases PASS (auth, expected 404, upload/readback, identical/conflicting file, transient/permanent readback failure, non-404 API failure, upload failure, byte mismatch, truncated tree, invalid root and probe/archive status separation).
- Full runner entrypoint end-to-end: success fixture PASS (probe exit 0, archive SUCCESS, 3 archived files); intentionally failed audit PASS (probe exit 1, archive SUCCESS, 3 diagnostic files archived).
- The test fixtures are synthetic and do not stand in for the user's full databases.

**Real CP37/CP38 audit has NOT yet been run.** The databases exist on the user's Mac but are not available in this assistant runtime. The one remaining user-side action is to run the immutable runner once against those already-existing databases. It automatically archives the report, terminal log and finalization receipt and verifies their Git blob and byte-for-byte readback. The exact command is:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/4619b05f97b67045d58722f51f560dd8e120b0a6/archive/source/tools/core_sdk_explorer/ffield_opaque_tail_identity_reconciliation_cp70_runner.py -o /tmp/sp_cp70_runner.py &&
test "$(git hash-object /tmp/sp_cp70_runner.py)" = "26b6be07b8008d56a2df60c55b7f200267fc5766" &&
python3 /tmp/sp_cp70_runner.py
```

The runner validates the repository root is exactly `archive/` + `j.txt`, keeps `j.txt` unchanged, and requires a complete non-truncated recursive tree. The final status fields must be reviewed separately: `PROBE_EXIT_STATUS`, `GITHUB_ARCHIVE_STATUS`, `REPORT_READBACK`, `TERMINAL_READBACK`, `J_TXT_UNCHANGED`, `ROOT_LAYOUT_VALID`, and `TREE_TRUNCATED`.

CP70 identity results alone do not close FProperty layout. Keep `FPropertyLayoutValidated=NO`, Stage 2 OPEN, Stage 3/UFunction blocked and CP69 deferred. No IDA work is authorized.


## CP70 first real invocation and timeout correction — 2026-12-22

The user ran the original CP70 runner with tag `20261222_120434_2427`. The user-provided terminal transcript was archived at `archive/reports/probes/SilverPalace_FProperty_Opaque_Tail_CP70_Chat_Transcript_20261222_120434_2427.md`; diagnostic report, terminal log and finalization receipt were also committed by the runner under `archive/reports/probes/`.

What passed in that run:
- GitHub authentication and repository preflight (root exactly `archive/` + `j.txt`, unchanged `j.txt` blob, recursive tree not truncated).
- Immutable CP70 source blob verification and Python compilation.
- CP70 self-test / CLI / SQLite fixtures: 26 tests PASS (8 negative, 4 ambiguity).
- Fake-`gh` archive simulation: 13 cases PASS.
- Automatic archival of the diagnostic report, terminal log and receipt: byte readback verified; GitHub archive status SUCCESS.

What did not happen:
- The real CP37/CP38 audit subprocess exceeded a hardcoded 30-second limit in the original runner and raised `TimeoutExpired`.
- The original runner left `PROBE_EXIT_STATUS=NOT_RUN`; this marker was misleading because the audit had been started and killed by the timeout. No real-data identity result was produced.
- The diagnostic report explicitly says `DATABASE_WRITES=NO`, `CORE_READS=0`, `IDA_ACCESS=NO`. No core scan, new dump, live process, IDA or game-memory operation occurred.

Runner-only correction (audit source unchanged):
- Helper/network commands keep their 30-second timeout.
- The real SQLite audit receives a 900-second timeout.
- Timeout handling now preserves captured stdout, logs an explicit timeout marker and reports exit code 124; it no longer leaves the status as NOT_RUN.
- Locally mirrored runner regression: Python compile PASS; a deliberate 0.2-second child timeout returned 124 and preserved partial stdout; fake-`gh` suite re-run PASS, 13/13.
- Corrected runner commit: `ccc2d7b1aaf4aaa7699d8b0bbd08e42d5f353828`; blob `4bb0cb66a5057f5b4f25d20cae2f2554eecb901b`.
- CP70 analyzer source remains unchanged at commit `a185b0ee91c3f165006cfd4a1f6a81e16f1348f1`, blob `0882ec1c1d7219b97dce588313f11aafda0941c1`.

The real-data CP70 audit remains PENDING. Reuse the same local CP37/CP38 databases in mode=ro; do not rebuild or re-export them. No findings from the timed-out run may be interpreted as positive or negative identity matches. Keep `FPropertyLayoutValidated=NO`, Stage 2 OPEN, Stage 3/UFunction blocked and CP69 deferred.


## CP70 second real invocation — CP38 nested UObject metadata schema mismatch and correction (2026-12-22)

User run tag `20261222_130211_24993`. The 900-second timeout correction worked: the real CP37/CP38 audit launched and exited 1 during identity-index construction, before any residual opaque-tail classifications. The failure was a CP70/CP38 metadata schema mismatch, not a database write, timeout, or evidence that the audited opaque qword was NULL.

CP38's `pointer_details()` stores CP18 `object_meta()` output directly. CP18's exact object schema is `va`, `name`, `class_type`, `class_name`, `outer_name`, `index`. CP70 incorrectly requested `address` and `object_class`; therefore `uobject.get("address")` returned None and generated the misleading `UObject address is NULL` error at nested FField `0x75A1463B0`, extension offset `+0x70`. CP70 now validates raw pointer against `va` and indexes identity using `name` and `class_type`. Positive fixtures were corrected to match the real CP38 schema; the raw/metadata mismatch fixture remains a hard-failure test.

Actual run status:
- `PROBE_EXIT_STATUS=1`; no identity findings and no success report.
- `GITHUB_ARCHIVE_STATUS=SUCCESS`; diagnostic report, terminal output and finalization receipt were archived and their readbacks verified.
- User transcript was archived at `archive/reports/probes/SilverPalace_FProperty_Opaque_Tail_CP70_Chat_Transcript_20261222_130211_24993.md` and read back exactly.
- Root remained `archive/` + `j.txt`; j.txt blob unchanged `14e89f27bdb478bc3e0357b42366823d5b2cc785`; final recursive tree 624 entries, `truncated=false`.
- Read-only scope held: `DATABASE_WRITES=NO`, `CORE_READS=0`, `IDA_ACCESS=NO`, `LIVE_PROCESS_ACCESS=NO`, `GAME_MEMORY_WRITES=NO`.

Artifacts for run `20261222_130211_24993`:
- Diagnostic report blob `f30ca7250bd083c3d8795e734574a1b001d6a7b1`.
- Terminal log blob `f542b51f8c493428c736e24e9ffc910114815306`.
- Finalization receipt blob `08d6d2351328b7f0f6b4496c7a591a446f0f1fe8`.

Corrected immutable analyzer source commit/blob: `d55c8538cd91af4ac6d9f23b51f74fc5411a3f32` / `676a4c79ab19f9fe1ad504f91e8fb553fee3e5a0`. Corrected runner commit/blob: `0df63e6604961acc91468431916acd1d078943e5` / `6d5c5728e7cf7c9659748ff0661f07fdf56c1dc1`; source pin readback verified. Runner retains the 900-second audit timeout and runs its compile, self-test and fake-GitHub checks before the real DB audit.

Next: rerun exactly once against the same CP37/CP38 read-only SQLite databases with the new immutable runner. Exact command:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/0df63e6604961acc91468431916acd1d078943e5/archive/source/tools/core_sdk_explorer/ffield_opaque_tail_identity_reconciliation_cp70_runner.py -o /tmp/sp_cp70_runner.py &&
test "$(git hash-object /tmp/sp_cp70_runner.py)" = "6d5c5728e7cf7c9659748ff0661f07fdf56c1dc1" &&
python3 /tmp/sp_cp70_runner.py
```

No new extraction, dump, DB rebuild, live process, IDA or Stage 3 task. Keep `FPropertyLayoutValidated=NO`, Stage 2 OPEN, Stage 3/UFunction blocked and CP69 deferred.


## CP70 — independent CP37/CP38 read-only contract reconnaissance prepared (2026-12-22)

State: the two earlier CP70 production attempts yielded no identity findings. Do not execute the old `ffield_opaque_tail_identity_reconciliation_cp70_runner.py` until the producer contract has been inspected.

First CP70 run `20261222_120434_2427` was interrupted by a hardcoded 30-second audit timeout. Second run `20261222_130211_24993` reached the real SQLite scan, then exposed a CP70 consumer assumption: it looked for nested UObject metadata keys `address`/`object_class`, while CP38 directly stores CP18 `object_meta()` keys `va`/`name`/`class_type`/`class_name`/`outer_name`/`index`. Neither run produced identity findings.

The mandatory next action is a separate read-only reconnaissance pass over the already-existing CP37/CP38 SQLite databases. Its source inventories actual schemas, manifests, row counts, quick_check, JSON keysets/types, pointer-slot states, nested UObject identity states and CP37↔CP38 relation consistency. It re-hashes both files after the scan and requires equality with their before-scan hashes. SQLite opens with `mode=ro` and `PRAGMA query_only=ON`; no core, live process, IDA, game-memory or database writes.

Recon source:
- path `archive/source/tools/core_sdk_explorer/ffield_opaque_tail_sqlite_contract_recon_cp70.py`
- commit `4a0925a99094cfa3e1ffdfe11a13583b887634a2`
- blob `63bf9078e9b8c18d12b90008fe03827bebfc8802`

Recon runner:
- path `archive/source/tools/core_sdk_explorer/ffield_opaque_tail_sqlite_contract_recon_cp70_runner.py`
- commit `ff74622ab894307d56680c4acf764ac17897b997`
- blob `67499bb60f6fc30df27a8a746d87be98bcf1bd9b`
- exact source pin in runner verified by GitHub readback.

Before opening the real databases, the runner executes py_compile, the scout's 9-case test suite (producer-shaped CP37/CP38 fixtures plus full CLI integration), and 13 fake-GitHub archive cases. The assistant verified GitHub blob identities and pin consistency but did not execute Python here: the isolated execution container could not resolve `raw.githubusercontent.com`. This is explicit; do not mark assistant-side preflight as passed. The runner must stop/archive failure if any local deterministic test fails before the real DB scan.

One local command (default paths are the previously recorded existing databases):
```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/ff74622ab894307d56680c4acf764ac17897b997/archive/source/tools/core_sdk_explorer/ffield_opaque_tail_sqlite_contract_recon_cp70_runner.py -o /tmp/sp_cp70_recon_runner.py &&
test "$(git hash-object /tmp/sp_cp70_recon_runner.py)" = "67499bb60f6fc30df27a8a746d87be98bcf1bd9b" &&
python3 /tmp/sp_cp70_recon_runner.py
```

The runner archives report, terminal log and finalization receipt and keeps `PROBE_EXIT_STATUS` separate from `GITHUB_ARCHIVE_STATUS`. After reviewing the scout report, reconcile the main CP70 consumer against actual producer keys/types/NULL/status combinations; only then run the identity audit.

Roadmap remains unchanged: `FPropertyLayoutValidated=NO`, Stage 2 OPEN, Stage 3/UFunction BLOCKED, CP69/GetFieldSize DEFERRED. No new extraction, dump, rebuild or IDA analysis.


## CP70 — actual CP37/CP38 producer-contract reconnaissance complete; hardened identity audit prepared (2026-12-22)

The separate CP70 input scout actually ran on the user's Mac, tag `20261222_155138_91351`, and completed with `PROBE_EXIT_STATUS=0` and `GITHUB_ARCHIVE_STATUS=SUCCESS`. It passed GitHub auth and repo invariant checks, 13 fake-GitHub archive cases, exact source blob pin, `py_compile`, all 9 scout self-tests and the full CLI integration before opening the real databases.

Both existing SQLite inputs were opened read-only (`mode=ro`, `PRAGMA query_only=ON`). Initial/final file sizes and SHA-256 values match. No core, live process, IDA or game memory was accessed.

Inputs and counts:
- CP37 `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`: 998,715,392 bytes, SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`; `sdk_type=40,639`, `sdk_field=132,274`, `sdk_property_ref=234,149`.
- CP38 `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite`: 53,800,960 bytes, SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`; `sdk_nested_ffield=10,784`, `sdk_nested_ffield_relation=10,784`.

CP37 findings:
- All 132,274 field metadata rows use one 16-key source shape; no malformed JSON or SQL-column/JSON identity mismatches.
- Every raw 0x30-byte header's +0x08 descriptor matches `field_class_descriptor`.
- All canonical field addresses and Owner references validate.
- All 59,518 registry-type references have `UOBJECT_REGISTRY_TARGET_VERIFIED` and `UOBJECT_REGISTRY_MATCH`; there are no per-address identity conflicts.
- `sdk_type` vs registry identity counts: 6,049 exact matches; 2,512 registry-reference-only; 34,590 sdk_type-only. Different producer coverage is expected; do not force sets to be equal.
- All 18 canonical CP68 residual groups exactly match CP53 row/unique counts, with every nonzero value lacking a candidate-target entry at that slot. Total: 924 distinct canonical opaque values.

CP38 findings:
- All 10,784 nested rows use one 34-key metadata shape; no malformed JSON or column/metadata mismatches.
- All addresses, parent canonical references, Owner tags, descriptors and raw-header +0x08 comparisons validate.
- Every extension is `OK`; every nested row has all nine qword slots +0x48..+0x88, with no duplicates.
- The 18 corresponding residual slots are present and NULL in this nested population. This is a separate population from canonical CP37; it does not contradict CP37's 924 nonzero opaque values.
- 7,196 nonzero UObject metadata entries from other nested qword offsets have exact six-key CP18 shape (`va`, `name`, `class_type`, `class_name`, `outer_name`, `index`) and `raw address == va`.
- All 10,784 nested relationships pass all seven checks: canonical parent, materialized child, verified status, parent identity, child identity, child Owner and parent raw-pointer match. Relation child set equals the materialized nested set.
- MapProperty +0x78 has 1,683 `name_rule_match=0` and 7 matches; MapProperty +0x70 has 1,683 matches and 7 non-matches. These still pass parent/child address, Owner and raw-pointer checks. Keep this as a separate name-rule quality observation, not a failed relationship.

Scout archive, all three artifacts verified by blob and byte readback:
- Report `archive/reports/probes/SilverPalace_FProperty_Contract_Recon_CP70_20261222_155138_91351.txt`, blob `87e79b4666e829d8d6fc2532b37f8ab1e8d51aa3`, 2,442,813 bytes.
- Full terminal `archive/reports/probes/SilverPalace_FProperty_Contract_Recon_CP70_Terminal_20261222_155138_91351.txt`, blob `dcc779114047a0b48d6b70fb3234e7a327d65b14`, 2,450,520 bytes.
- Receipt `archive/reports/probes/SilverPalace_FProperty_Contract_Recon_CP70_Finalization_20261222_155138_91351.txt`, blob `81e7ca2eb3d119226018d2568a7a35c8fcf1f27c`, 1,156 bytes.
- Post-run repository invariants PASS: root `archive/` + `j.txt`, j.txt blob unchanged `14e89f27bdb478bc3e0357b42366823d5b2cc785`, full recursive tree not truncated.

Hardened main CP70 identity analyzer:
- source path `archive/source/tools/core_sdk_explorer/ffield_opaque_tail_identity_reconciliation_cp70.py`
- commit/blob `2f28020bdea14cc54b78d0eccc3a4fce378171aa` / `bcbe960e2f48844946e59d22a83c3533cd0b7148`
- validates boolean-vs-NULL address parsing, exact raw header length, CP38 metadata identity and status fields, all nine complete-extension slot offsets, duplicate/unexpected offsets, raw address/status pairs, exact six-key UObject shape and address/va equality, integer index and required string values. It validates CP37 registry target_kind/export status and records nested-vs-canonical address overlap without promoting ambiguity to semantics. Four extra negative fixtures cover bad UObject keys, raw-pointer status mismatch, missing slot on an OK extension, and duplicate slot.
- **Not yet executed:** the updated source's self-tests have not been run after this commit. Do not mark the analyzer as tested until the next runner returns PASS.

Pinned CP70 identity runner:
- path `archive/source/tools/core_sdk_explorer/ffield_opaque_tail_identity_reconciliation_cp70_runner.py`
- commit/blob `868494c27db4574a0329c9fd0b56210013ceae97` / `0587886278bc7c1194241fe433cdf846326879ed`
- exact source pin points to the hardened analyzer commit/blob above. Its audit timeout remains 900 seconds.
- local next command is in `archive/docs/SILVER_PALACE_SDK_FPROPERTY_OPAQUE_TAIL_IDENTITY_CP70.md`; it verifies runner blob, then runs `py_compile`, the 30-case source self-test suite (12 negative, 4 ambiguity), 13 fake-GitHub archive cases, and only then the real read-only identity audit.

Current status remains: CP70 identity audit PENDING; `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED; CP69/GetFieldSize DEFERRED. No new extraction, core dump, database rebuild, live process or IDA analysis.


## CP70 — actual opaque-tail identity audit completed; CP69 boundary question now actionable (2026-12-22)

This section supersedes the preceding CP70 identity-audit `PENDING` note. The user ran the exact pinned runner on the Mac; the archived report, terminal and receipt were read back from GitHub.

Run identity:
- Tag: `20261222_161859_525`.
- Runner commit/blob: `868494c27db4574a0329c9fd0b56210013ceae97` / `0587886278bc7c1194241fe433cdf846326879ed`.
- Analyzer commit/blob: `2f28020bdea14cc54b78d0eccc3a4fce378171aa` / `bcbe960e2f48844946e59d22a83c3533cd0b7148`.
- `py_compile`, 30 analyzer tests (12 negative, 4 ambiguity), 13 fake-GitHub archive cases and actual CLI integration passed.
- Real audit: `PROBE_EXIT_STATUS=0`; GitHub archive: `GITHUB_ARCHIVE_STATUS=SUCCESS`.
- CP37 and CP38 opened read-only (`mode=ro`, `PRAGMA query_only=ON`); before/after hashes match. `CORE_READS=0`, `IDA_ACCESS=NO`, `LIVE_PROCESS_ACCESS=NO`, `GAME_MEMORY_WRITES=NO`, `DATABASE_WRITES=NO`.

Confirmed result:
- Canonical FField identities: 132,274; nested FField identities: 10,784.
- FFieldClass descriptor conflicts: 0; nested/canonical address overlap: 0.
- Existing nested UObject identity metadata indexed: 7,196. This only reuses CP18 metadata; it creates no UObject reconstruction task.
- All 18 CP68 canonical residual class/slot groups exactly match the CP53 counts: 924 nonzero rows and 924 unique raw values. No existing candidate target metadata was found for these slots; all 924 remain canonical UNRESOLVED. The corresponding 18 CP38 nested slot populations are NULL.
- `CANONICAL_CANDIDATE_METADATA_COUNTS={}`. CP70 promotes no semantic member names and no pointer roles.

Artifacts (all archived and byte-readback verified):
- Report `archive/reports/probes/SilverPalace_FProperty_Opaque_Tail_CP70_20261222_161859_525.txt`, blob `3f64797bc13608381805f49e101e43d7c1fabc88`, 57,288 bytes.
- Terminal `archive/reports/probes/SilverPalace_FProperty_Opaque_Tail_CP70_Terminal_20261222_161859_525.txt`, blob `b0eecb505712644c033ab30f1e82853cdb46a585`, 64,632 bytes.
- Receipt `archive/reports/probes/SilverPalace_FProperty_Opaque_Tail_CP70_Finalization_20261222_161859_525.txt`, blob `a099845ea0d108bdffab6b15b694472f2801061d`.

Interpretation and next bounded task:
- CP70 closes the requested identity reconciliation, not semantic interpretation or object-size validation.
- The concrete remaining question is whether the 924 raw values at the 18 class/slot groups are inside their concrete FField allocations or outside the allocation boundary.
- The already researched CP69 `FField::GetFieldSize()` vtable route directly addresses this boundary question. CP70's unresolved results make that route relevant; it is no longer merely speculative follow-up.
- CP69 remains PREPARATION ONLY: no probe has yet been built or executed. Follow the contract-first protocol and all gates in `PROBE_PREDELIVERY_VALIDATION.md` before any user command. The probe must stay read-only: CP37/CP38 SQLite + existing IDA database only; no core, live process, game writes or IDB modifications.

Roadmap remains `FPropertyLayoutValidated=NO`, Stage 2 OPEN, Stage 3/UFunction BLOCKED. Do not start Stage 3 or IDA association until Stage 2 is closed.


## CP69 SQLite vtable inventory scout prepared — 2026-12-22

The CP70 real-data identity pass made the allocation-boundary question actionable: the 924 canonical residual qwords remain unresolved across 18 class/slot groups. CP69 therefore proceeds through the existing FField vtable, but first needs an exact inventory of the real vtable addresses retained in CP37/CP38.

Committed source:
- `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_sqlite_vtable_recon.py`
- commit `9c2aa4d802cf6b128687f63f19f8bb7666ce67e5`
- blob `47a764210ed9f509c0543094c33dc3a77d3dcf8d`

Committed runner:
- `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_sqlite_vtable_recon_runner.py`
- latest commit `a7d00801df1dd7782782b82ee4a659d7cba5cfe2`
- blob `862f85dddb367aa756f625276065a5d5d2ee3b23`

The scout is CP37/CP38 SQLite read-only only. It checks pinned file sizes/SHA-256, producer table/metadata shapes, raw 0x30-byte headers, vtable +0x00, FFieldClass descriptor +0x08, and gathers every distinct (field_class, vtable, descriptor) triple with populations and representative raw-header evidence. It does not open the core, touch the live game, access IDA or write either SQLite database. The runner pins the source, runs compilation/helper self-tests, executes the scout and archives report/terminal/receipt with readback and repository invariants.

Validation is intentionally NOT marked complete: local working copies passed py_compile/helper tests and a local runner mirror passed 13 fake-GitHub archive cases, but their Git blob hashes did not match the committed source/runner hashes. Thus these are not exact-commit pre-delivery passes. The committed runner has not been executed on the user's Mac, no actual vtable inventory report exists, and the IDA API shim/target slot/body have not been validated. No invocation command is authorized yet.

Keep IDA database unchanged. Stage 2 stays OPEN; `FPropertyLayoutValidated=NO`; Stage 3/UFunction remains BLOCKED.


## CP69 SQLite vtable scout — next authorized read-only invocation (2026-12-22)

The immutable scout and runner are committed:
- Scout commit/blob: `9c2aa4d802cf6b128687f63f19f8bb7666ce67e5` / `47a764210ed9f509c0543094c33dc3a77d3dcf8d`.
- Runner commit/blob: `a7d00801df1dd7782782b82ee4a659d7cba5cfe2` / `862f85dddb367aa756f625276065a5d5d2ee3b23`.

This is a distinct first read-only reconnaissance invocation, not the final IDA probe. The runner must verify its downloaded source blob, compile runner and source, run the source's five helper self-tests and the fake-GitHub archive simulation before it opens CP37/CP38. Then the scout checks pinned local SQLite sizes/SHA-256, exact metadata shapes, raw 0x30-byte headers and vtable/descriptor consistency, and records every distinct class/vtable/descriptor tuple. It opens only the existing CP37/CP38 databases with `mode=ro` and `PRAGMA query_only=ON`; no core, live process, IDA or game memory is accessed, and no SQLite/database writes are performed.

The scout's first real-database read is intentionally the data-reconnaissance step: its entire purpose is to inventory the vtable addresses not retained in the earlier CP70 report. It is not an analyzer that classifies results or promotes any target method. Stop if any internal preflight fails; do not treat report/archive success as a completed CP69 layout result. The terminal transcript and report must be reviewed before writing the IDA-side probe.

Only the SQLite vtable scout command is authorized at this point. No IDA script, IDB modification, semantic rename, slot promotion, or Stage 3/UFunction work is authorized yet. Stage 2 stays OPEN; `FPropertyLayoutValidated=NO`.


## CP69 first Mac invocation failed on a malformed CP38 digest pin; correction committed (2026-12-22)

Run tag: `20261222_170850_17438`.

Observed execution:
- GitHub authentication and repository-root/`j.txt`/full-tree invariants passed.
- All 13 fake-GitHub archive cases passed.
- The original immutable scout blob was downloaded and verified; Python compilation and its five helper self-tests passed.
- The real SQLite scout stopped at `CP38 SHA-256 mismatch` before producing any vtable inventory. This is a failed reconnaissance invocation, not a partial vtable result.
- Error report, full terminal transcript, and receipt were uploaded and byte-readback verified; GitHub archiving succeeded. No CP37/CP38 write, core read, IDA access, live-process access, or game-memory write occurred.

Contract-first root cause:
- CP38 producer report `archive/reports/probes/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.txt`, blob `93ce261a7d40f1ad4b06ae42300c8f590a35e0b1`, records the 53,800,960-byte SQLite output and SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`.
- The successful CP70 analyzer independently pins the identical 64-character SHA-256.
- The user's Mac output for `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite` reports the same 64-character digest.
- The CP69 scout mistakenly contained `17fb9412c030d3d2940f0e5dddef712d26f6db6dc91044a70d147bed9540bd`, a 62-character malformed literal missing `0a`. The database did not change; the CP69 source pin was wrong.

Corrected source/runner on `main`:
- Scout commit/blob: `5629ac72e2a0676a6801d9fd869d6aa1e3433ec2` / `510e70c77880afff81bd4dda0a4f4ac71ea5fb41`.
- Runner commit/blob: `33e51d7c788d48fb27efebd7dc1aa76caf6f7f45` / `8c9fb3b675cf2e7be0ff94eeddb28e54006f1d99`.
- Added a self-test requiring both pinned SHA values to be 64 lowercase hexadecimal characters.
- Readback verified for both exact updated files. The CP69 technical boundary note was also updated (commit/blob `fc0dcf11ae23b208fd59316d2a62bddfe737babc` / `d6f0a5bfac2bdaeb5e47737f4f69c69ae6df4f14`).

The corrected runner has not yet been executed on the Mac; no actual vtable inventory exists. Next action remains the corrected read-only SQLite scout only. Review every class/vtable/descriptor row before preparing the IDA static probe. No IDB modification, semantic rename, slot promotion, or Stage 3/UFunction work is authorized. `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3 BLOCKED.


## CP69 read-only SQLite vtable inventory completed; IDA static step prepared (2026-12-22)

Run tag: `20261222_171315_19005`.

The corrected runner completed:
- `PROBE_EXIT_STATUS=0`, `GITHUB_ARCHIVE_STATUS=SUCCESS`.
- CP37: 998,715,392 bytes, SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`, 132,274 canonical fields.
- CP38: 53,800,960 bytes, SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`, 10,784 nested fields.
- Both SQLite read-only integrity checks passed. No database writes, core reads, IDA access, live-process access, or game-memory writes occurred.

Verified inventory:
- 40 distinct class/vtable/descriptor triples: 31 class names, 40 unique vtable addresses, 31 unique descriptor addresses.
- Population sums exactly reconcile to 132,274 CP37 and 10,784 CP38 rows.
- CP37-only triples: 17; CP38-only: 0; shared CP37/CP38: 23.
- Nine class names have two distinct vtables but one shared FFieldClass descriptor: BoolProperty, ByteProperty, EnumProperty, FloatProperty, IntProperty, NameProperty, ObjectProperty, StructProperty, TextProperty.
- Eight classes have only CP37 population in this capture: ArrayProperty, Int16Property, LazyObjectProperty, MapProperty, MulticastInlineDelegateProperty, MulticastSparseDelegateProperty, OptionalProperty, SetProperty.
- Do not interpret these variants as errors or promote them to semantic class distinctions. No slot/function role has been assigned.

Archived artifacts:
- Report `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Recon_CP69_20261222_171315_19005.txt`, blob `0a0421f7c5f6f00abf53602a5b66517cc3e003c2`.
- Full terminal `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Recon_CP69_Terminal_20261222_171315_19005.txt`, blob `4e7d66baae3c622975c8a28d14b16870e98dfb83`.
- Finalization receipt `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Recon_CP69_Finalization_20261222_171315_19005.txt`, blob `35b580a53f590c575f27c8221c0369e26a749e5f`.
- All artifacts have successful byte-readback verification.

Prepared IDA static probe:
- Path: `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_ida_vtable_static_probe.py`.
- Commit/blob: `070df13376db39ab1d0d88111a0edb791c3c658d` / `b0fa1e54a856bacb05fb248c580cdeacef1d28ea`.
- All 40 embedded candidates match the archived inventory row-for-row.
- Exact source blob was matched to the local tested file. `py_compile` passed. Five self-tests passed. A mock IDA API harness validated 40 vtable reads / 160 slots, disassembly-window handling and report entrypoint/file creation.
- Real IDA API integration is still `NOT_RUN_HERE`; no IDA result or size constant is claimed. The probe checks the expected image base `0x100000000` before reading addresses and performs no IDB changes.
- Next evidence required: for all 40 vtables, confirm vtable addresses are mapped/readable, examine the first four target pointers, inspect slot-0/slot-1 code bodies, and compare slot-0 return behavior to each corresponding descriptor. Keep alternate vtables as separate rows.

Roadmap status is unchanged: `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED. No IDB edit, semantic rename, slot promotion or Stage 3 work is authorized before reviewing the real IDA report.


## CP69 IDA vtable static pass — all 40 candidates readable; slot 2/3 body inspection next (2026-12-22)

User-supplied IDA 9.4 output for the existing SilverPalaceClient IDB reports:
- `ActualImageBase=0x100000000`; source inventory tag `20261222_171315_19005`.
- 40/40 vtables read from `__const`, with 160 first-four-slot entries pointing to aligned functions in `__text`; no missing vtable segments or unreadable vtable bytes.
- 31 FField classes, 40 unique vtable addresses, 31 descriptor addresses.
- Unique slot targets: slot 0 = 40, slot 1 = 40, slot 2 = 16, slot 3 = 1. The single common slot-3 target is `0x1012DA0D8`.
- Static probe reported no IDB mutations, renames, comments, byte patches, type changes, debugger/live process/core access.

Behavioural observations (not semantic promotions):
- Slot 0 entries commonly branch to `nullsub_1458`; nontrivial container-property entries perform cleanup-shaped access around +0x70/+0x78.
- Slot 1 wrappers commonly call `nullsub_1458` and branch to the IDA-labelled `operator delete(void*)`, consistent with a deleting-destructor entry. Slot 0 is a paired complete-object-destructor candidate.
- Slot 2 maps all 40 vtable rows to 16 unique targets. Their full bodies remain uninspected.
- Slot 3 maps all 40 rows to one shared target, whose body remains uninspected.

The first-pass output therefore does **not** establish a GetFieldSize slot or any returned size. Public Field.h declaration order does not line up directly with the destructor-pair pattern observed in the target binary. Keep the binary observations separate from the public-source prediction and resolve the discrepancy from actual method bodies; do not promote slot names based on ordinals.

An analyst-generated findings summary (not a verbatim copy of the entire user transcript) is archived:
- `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_IDA_VTable_CP69_20261222_Findings_Summary.txt`, blob `19f2bf09963dd768dd6524c97cb9018df1c86c60`.

Next exact immutable IDA source:
- `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_slot2_targets_probe.py`
- commit/blob `ab6cae1eca74c788cc73337dbe9d64f121f44469` / `6defe4b61039f02b217dfe2ea230206c75834c73`.
- It inspects 16 slot-2 functions plus the common slot-3 function with full disassembly, optional Hex-Rays pseudocode and xrefs. It does not modify the IDB.

Validation of this next script in the assistant environment:
- Exact local source Git blob matches committed blob.
- `py_compile=PASS`.
- Four helper self-tests pass (valid target matrix, duplicate target rejection, below-image rejection, missing-class rejection).
- Mock IDA entrypoint passes for all 17 targets and report creation/clipboard invocation. This is a mock API test only, not a real IDA integration pass.

Stage 2 remains OPEN; `FPropertyLayoutValidated=NO`; Stage 3/UFunction BLOCKED.


The slot-target probe was tightened before handoff: its report is now created with exclusive file-open mode, and the mock entrypoint regression explicitly verifies an existing report is not overwritten. The exact updated source is blob `6defe4b61039f02b217dfe2ea230206c75834c73`; the overwrite-refusal test passed.


## CP69 slot-2 / slot-3 target bodies inspected — actual IDA result (2026-12-22)

The user executed the immutable read-only IDA probe against the existing SilverPalaceClient IDB:
- Source commit/blob: `ab6cae1eca74c788cc73337dbe9d64f121f44469` / `6defe4b61039f02b217dfe2ea230206c75834c73`.
- `CP69_SLOT_TARGET_SELF_TESTS=PASS`, 4 cases; `SLOT2_UNIQUE_TARGETS=16`; `SOURCE_CLASS_COVERAGE=31`; `TARGETS_INSPECTED=17`.
- Actual image base matched `0x100000000`; all 17 targets were in `__text` and had IDA function records. Full disassembly and Hex-Rays pseudocode were emitted.
- IDB remained unchanged: zero renames/comments/patches/type changes. No core/live-process/debugger access or game memory writes.

Confirmed behavioural findings:
- All 16 unique slot-2 targets call/delegate to `sub_101378AE8` as their common base routine.
- `sub_101378AE8` operates on a cursor/end stream pair under its second argument (+0x08), checks and consumes 1/2/4/8-byte values, uses direct fast reads and virtual archive-read dispatch at vtable byte offset +0x178, and writes common state into its first argument at offsets including +0x2C, +0x30, +0x38 and +0x40. The slot-specific bodies then process subtype metadata/references for object, enum, bool, array, map, set, optional, struct and other property families.
- This is strongly consistent with reflected FProperty archive serialization/deserialization. The exact virtual declaration name is not established; slot 2 remains semantically UNRESOLVED and is not GetFieldSize evidence.
- Common slot-3 target `0x1012DA0D8` is a three-instruction forwarding thunk: load the receiver vtable, load the function pointer at byte offset +0x40, and branch to it. This proves forwarding only; the destination method name is unknown.
- No concrete sizeof constant or FProperty allocation boundary was established.

New analyst findings summary:
- `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_IDA_Slot2_Slot3_CP69_20261222_Findings_Summary.txt`; includes exact matrix of 16 targets and scope/limitations.

Next bounded task: inspect the remaining entries for the actual 40-vtable inventory in a separate read-only IDA reconnaissance pass. First derive each table's data-backed extent and raw pointer sequence; then inspect candidate method bodies for a concrete size-returning implementation. Do not infer semantic method names from slot ordinals. `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.


## CP69 vtable-tail reconnaissance — contract established before implementation (2026-12-22)

A bounded read-only IDA pass is being prepared to inspect raw qwords after the first four entries of the 40 actual FField vtable address points. The input contract is recorded at:
- `archive/docs/CP69_IDA_VTABLE_TAIL_RECON_CONTRACT.md`.

Contract provenance:
- Real 40-row CP37/CP38 inventory report blob `0a0421f7c5f6f00abf53602a5b66517cc3e003c2`.
- Exact committed IDA address matrix source `ffield_getfieldsize_cp69_ida_vtable_static_probe.py`, commit/blob `070df13376db39ab1d0d88111a0edb791c3c658d` / `b0fa1e54a856bacb05fb248c580cdeacef1d28ea`.
- Actual IDA result confirms 40/40 address points are readable in `__const`, with the first four entries resolving to code in `__text`, image base `0x100000000`. It does not confirm the tables' total lengths.

The next probe consumes only those 40 (class, vtable EA) pairs and the existing IDB. It will read exact 8-byte qwords within the loaded vtable segment, with a 0x200-byte observation cap and the next known vtable start as hard read bounds. These are observation limits, not asserted table extents. It must report raw values, target segments, IDA function records, data references, unreadable/NULL/non-code statuses, and the exact stop reason. It must not infer that every pointer after slot 3 is a vtable method or assign method names.

No SQLite/core/live-process/debugger/game-memory/IDB mutation is permitted. The actual table lengths, all method roles, GetFieldSize location, and concrete allocation sizes remain UNKNOWN. Stage 2 stays OPEN; `FPropertyLayoutValidated=NO`; Stage 3/UFunction BLOCKED.


## CP69 vtable-tail raw reconnaissance probe prepared (2026-12-22)

The input contract is documented in `archive/docs/CP69_IDA_VTABLE_TAIL_RECON_CONTRACT.md`. The read-only IDA script is committed:
- `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_vtable_tail_recon_probe.py`
- Commit/blob: `84952f32dbe9b095affc316f08b76c22a11615e2` / `9120e20a78b4ad5baefbed6f43871e795bcc343c`.

Validation:
- Exact local source `git hash-object` matches the committed Git blob.
- `python3 -m py_compile`: PASS.
- Five helper/inventory self-tests: PASS.
- 40 distinct address points and all 31 source classes accepted by the exact inventory matrix.
- Real IDA API integration: NOT RUN; this limitation remains explicit.

The script only reads the existing IDB. For each of the 40 known address points, it records a bounded raw qword window (maximum 0x200 bytes, clipped before the next known vtable address and by the containing segment), the target segment, IDA function-record presence, and data references from each storage qword. It does not treat the window as the full vtable, does not assign method names, and does not infer a GetFieldSize implementation. It creates a new report with exclusive file-open mode and copies the full output to the clipboard.

Next action is the actual user-side IDA 9.4 run against the existing SilverPalaceClient IDB. No new core, SQLite scan, live process, debugger, or IDB modification is requested. Review the raw qword sequence and stop reasons before preparing any body-inspection consumer. `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.


Pre-delivery bound sanity check on the exact committed source:
- 40 unique vtable addresses.
- Minimum gap between adjacent known address points: `0x1B0`.
- Thus the next-known-vtable limit cannot truncate the first four qwords (0x20 bytes) already verified by the prior IDA pass.
- This is address spacing only, not a vtable-size claim.


## CP69 vtable-tail raw reconnaissance — actual uploaded IDA report (2026-12-22)

The user uploaded the generated IDA report; it was archived byte-identically at:
- `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Tail_CP69_20261222_184307.txt`
- Git blob: `5ba5ea712e400559df1749d8cb10bc2e63b219c5`
- Original upload was removed from the repository root only after the archived blob SHA matched exactly.

Actual report result:
- 40/40 known vtable address points were in `__const`; 2,511 qwords read; 160 first-four entries rechecked; zero unreadable qwords.
- 33 windows stopped at the explicit 0x200 observation cap; 7 stopped at the next known vtable address; zero reached the segment end.
- In the common span +0x20 through +0x198, every one of 40 tables has a contiguous 48-qword run (1,920 entries total) classified as function pointers with IDA function records in `__text`. This yields 660 distinct function targets in that common span and gives a lower-bound observed pointer span of 0x1A0 bytes from each address point. It does NOT establish the complete vtable extent.
- Frequently repeated targets: +0x40 -> `0x1012DA0D4` (40/40); +0xD8 -> `0x10129F00C` (40/40, function size 0x20); +0x108/+0x110/+0x118/+0x120/+0x128/+0x130 -> six common functions each 35/40; +0x150 -> `0x1013794FC` (33/40); +0x178 -> `0x10137AE70` (34/40); +0x180/+0x188/+0x190 -> common implementations reused by 29–30/40; +0x198 -> `0x101379650` (22/40).
- From +0x1A0 onward the matrix becomes mixed (code, non-text, NULL, unmapped); the next-vtable/cap limits prevent inferring a full extent. Keep every tail value as raw evidence.

Analyst summary:
- `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Tail_CP69_20261222_184307_Findings_Summary.txt` (created from the actual report; preserves the observation limits and the no-promotion rule).

Interpretation: no GetFieldSize slot/body, full vtable extent, or FProperty allocation size has yet been confirmed. Next bounded task is a static read-only scan of the 660 distinct function targets in the common span, prioritizing short scalar-return bodies and targets shared at identical offsets. In particular inspect `sub_10129F00C` and the repeated function families above. A constant return alone is not enough to assign a GetFieldSize role. `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.


## CP69 vtable target-body scan — contract established before implementation (2026-12-22)

The exact saved tail report is now the sole input for the next static IDA body scan:
- Report path: `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Tail_CP69_20261222_184307.txt`
- Report blob: `5ba5ea712e400559df1749d8cb10bc2e63b219c5`.
- Producer script commit/blob: `84952f32dbe9b095affc316f08b76c22a11615e2` / `9120e20a78b4ad5baefbed6f43871e795bcc343c`.

Contract is recorded in `archive/docs/CP69_IDA_VTABLE_TARGET_BODY_RECON_CONTRACT.md`.

Actual report reconnaissance:
- The common span from +0x20 through +0x198 contains exactly 48 aligned qword offsets, each observed in all 40 vtable windows and each classified `TARGET_HAS_FUNCTION` in `__text`.
- This yields 1,920 real pointer rows and 660 unique function targets after deduplication by raw target EA.
- Function start/end/name, source class, offset, and occurrence count are retained from the report. The new IDA pass will re-check every function range before inspecting it.
- Targets beyond +0x198 are excluded because the later region is mixed code/non-text/NULL/unmapped and not a common, complete span.

Next consumer scans only this exact 660-target inventory in the existing IDB. It records function bodies and conservative scalar immediate-return candidates; it does not promote a method name or infer GetFieldSize from a constant alone. The target `0x10129F00C` at +0xD8 in all 40 tables is explicitly included.

No core, SQLite, live process, debugger or IDB modification. `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.


## CP69 common-span function-body scan — exact source committed and pre-delivery checks (2026-12-22)

The implementation is committed and readback matched the exact locally tested source:
- Path: `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_target_body_recon_probe.py`
- Commit: `fe0f663621c0ff54a832199710613bc09af33c19`
- Git blob: `ed027baa08214e1d99095475a3eef60435159197`.

Important implementation detail:
- The script does NOT embed a static list of 660 function records and does NOT read the saved report file at runtime. The saved CP69 tail report path/blob is pinned as provenance only.
- Instead it re-reads the 40 × 48 qwords in the common +0x20..+0x198 span directly from the currently open IDB, then builds a target inventory from current IDA function records.
- It requires all 1,920 rows to be readable and resolve to `__text` functions, exactly 40 rows per offset, exactly 660 unique target EAs, and full coverage of all 31 source classes. Any mismatch stops the scan before body inspection.
- It inspects each function body (maximum 512 instructions, truncation explicit), records immediate W0/X0 writes, and marks two candidate patterns only. No method is renamed or semantically promoted.
- Report path is under /tmp, opened exclusively; terminal output is copied to clipboard. No automatic GitHub report upload is implemented.

Exact-source validation:
- Local `git hash-object` and GitHub readback blob both equal `ed027baa08214e1d99095475a3eef60435159197`.
- `python3 -m py_compile`: PASS.
- Two local helper tests: PASS (40-vtable/31-class/48-offset matrix and immediate-operand parser).
- Real IDA API integration: NOT RUN.

Next step remains the actual read-only run in existing IDA Pro 9.4. No core, SQLite, live process, debugger or IDB modification. `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.


## CP69 vtable common-span function-body scan — actual report and goal check (2026-12-22)

Actual IDA report archived byte-identically at:
- `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_Target_Bodies_CP69_20261222_185901.txt`
- Git blob: `0e4e6f4c4e7048ee2dc2e0ca6e8e0a84e104b94a`.

Actual execution:
- 1,920 pointer rows from 40 vtables / 48 offsets; exactly 660 unique functions inspected.
- `FUNC_ITEMS_ERRORS=0`; 264 functions <=0x20 bytes; 30 high-support functions (>=20 rows).
- 64 pure immediate scalar-return patterns; 20 broader immediate-write-with-return patterns.
- Hex-Rays 104 OK / 0 no-pseudocode / 0 errors.
- `GETFIELDSIZE_IDENTIFIED=NO`; `IDB_MODIFIED=NO`; no process/core/SQLite/live-memory operations.

Key results:
- The common +0xD8 pointer target `0x10129F00C` is an 8-instruction forwarding thunk. It moves/adjusts arguments, loads the current object's vtable pointer, loads the function at vtable +0xE8 and tail-branches to it. Do not label +0xD8 as GetFieldSize.
- +0xE8 contains 18 distinct implementation targets across the 40 vtables. They are larger, nontrivial methods with calls/loads/branches; the current report captures compact metrics for most, so a dedicated full inspection is still needed.
- +0x160 has pure immediate returns matching property payload/value representation widths (e.g. Byte=1, Int/UInt32/Float=4, Int64/UInt64/Double=8, Int8=1, Int16/UInt16=2); some composite properties dispatch through nested objects or read a nested dword. Strongly consistent with element/value size rather than sizeof(FProperty), but exact method name still unconfirmed.
- No FField/FProperty allocation size was established. These findings keep the main task on track: distinguish property payload width from FField object allocation size.

Findings summary:
- `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_Target_Bodies_CP69_20261222_185901_Findings_Summary.txt`.

Next bounded action: dedicated static/read-only IDA body inspection of the exact 18 +0xE8 targets (full disassembly, pseudocode, direct call targets and xrefs), because the common +0xD8 thunk forwards there. Then trace the actual FFieldClass/allocator/GetFieldSize contract. Stage 2 remains OPEN; `FPropertyLayoutValidated=NO`; Stage 3/UFunction remains BLOCKED.


## CP69 vtable slot +0xE8 target-body probe prepared — input contract and preflight (2026-12-22)

The next bounded action remains Stage 2 only: inspect the exact 18 unique functions reached by the vtable qword at +0xE8 across the 40 saved CP69 FField vtable address points. The existing common +0xD8 thunk `0x10129F00C` loads the current object's vtable entry at +0xE8 and tail-branches to it; this does not establish that +0xE8 is GetFieldSize.

### Contract-first evidence

Before implementing this probe, both immutable saved inputs were re-read and reconciled:
- Vtable tail report: `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Tail_CP69_20261222_184307.txt`, blob `5ba5ea712e400559df1749d8cb10bc2e63b219c5`, 742,771 bytes / 3,987 lines.
- Tail producer: `ffield_getfieldsize_cp69_vtable_tail_recon_probe.py`, commit/blob `84952f32dbe9b095affc316f08b76c22a11615e2` / `9120e20a78b4ad5baefbed6f43871e795bcc343c`.
- Previous target-body report: `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_Target_Bodies_CP69_20261222_185901.txt`, blob `0e4e6f4c4e7048ee2dc2e0ca6e8e0a84e104b94a`, 413,014 bytes / 4,797 lines.
- Previous target-body producer: `ffield_getfieldsize_cp69_target_body_recon_probe.py`, commit/blob `fe0f663621c0ff54a832199710613bc09af33c19` / `ed027baa08214e1d99095475a3eef60435159197`.

The exact saved tail data has 40/40 readable +0xE8 qwords classified as IDA function targets, representing exactly 18 unique target EAs. Filtering the previous 660-target body report for offset +0xE8 yields the same 18 functions. All 40 source rows reconciled to those 18 function start/end/name records with **zero boundary mismatches**.

The independent input contract is committed at:
- `archive/docs/CP69_IDA_VTABLE_SLOT_E8_TARGET_BODY_RECON_CONTRACT.md`
- Contract blob: `2a640602fbbc5d067cc14c862675938619b81e8d`
- Contract commit: `390d93b56bec13616f208d8974aad5ec3c9aae18`

It pins the exact 40-row (class, vtable EA, expected qword) matrix and all 18 expected exclusive function ranges. No role is assigned to +0xE8. The runtime IDA probe must re-read every qword and verify all boundaries before decoding any function.

### Committed IDA-only probe

- Source: `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_slot_e8_target_body_probe.py`
- Final source commit: `74d346fc5088dea7227a2672b0d5210fca1a0f4b` (restored on top of the current main tree after final integrity validation).
- Final Git blob: `4a421e6f552c38c1deda08ae8768c51ac35cd8a3`

The probe:
- validates the existing IDB image base is `0x100000000`;
- requires all 40 current +0xE8 qwords to match the pinned target values and validates the exact 18 function records before any body scan;
- captures IDA FuncItems disassembly, direct code xrefs from instructions, incoming code xrefs to each target, and Hex-Rays status for each function;
- distinguishes indirect BLR/BR dispatches from direct code-reference targets;
- reports decode/decompiler/xref failures or truncation, and only emits `READ_ONLY_STATIC_COMPLETE` when all 18 bodies decode without truncation/errors and xref/decompiler APIs complete;
- writes an exclusive report to `/tmp` and copies report text to Clipboard. It does **not** upload reports to GitHub automatically.

No functions are renamed; no IDB comments, bytes, types or structures are changed. No SQLite/core/live process/debugger/game memory is accessed.

### Pre-delivery validation

The exact final source was fetched back from the immutable commit and byte-matched to the locally tested file:
- Git blob / local `git hash-object`: `4a421e6f552c38c1deda08ae8768c51ac35cd8a3`.
- `python3 -m py_compile`: PASS.
- Five helper tests: PASS (40-row/31-class/18-target matrix, duplicate/missing/unknown-target and function-boundary rejection).
- Mock IDA API end-to-end harness: PASS; 40 vtable rows validated, 18 functions visited, 36 fixture instruction items decoded, 18 Hex-Rays fixture results and incoming/outgoing xref paths exercised.
- Negative preflight: wrong vtable qword and wrong function boundary both abort before any body decode.
- Partial-result guard: simulated FuncItems failure or xref API failure yields `READ_ONLY_STATIC_WITH_LIMITATIONS`, not a false complete status.
- IDAPython reference documentation confirms `idautils.CodeRefsFrom`, `CodeRefsTo` and `FuncItems` are available utility APIs (https://python.docs.hex-rays.com/idautils/index.html).
- Real IDA 9.4 / user's existing IDB integration: **NOT RUN in this environment**. The mock harness is not represented as a real IDA execution.

The next unavoidable integration step is to run this exact pinned file once in the existing IDA database and inspect the resulting report. If any function fails the range gate, stop without attempting to adjust the address matrix; trace the difference against the saved inputs first.

Stage 2 remains OPEN; `FPropertyLayoutValidated=NO`; Stage 3/UFunction remains BLOCKED.


## CP69 actual slot +0xE8 run — identified as ExportText_Internal; sizing branch closed (2026-12-22)

The user ran the committed static IDA probe in the existing SilverPalaceClient IDB and uploaded the report.

Report (moved byte-identically from repository root into the canonical probe archive):
- `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_SlotE8_Targets_CP69_20261222_193044.txt`
- Git blob `b4b7553f9f711b5e2c0d9287074b704a1b519d07`; 407,186 bytes; 6,177 lines.

Actual result:
- Self-tests PASS (5).
- IDA image base `0x100000000`.
- 40/40 source vtable rows validated; 40 unique tables; 31 class labels; 18 unique +0xE8 function targets.
- All 18 function start/end records matched exactly.
- 18/18 bodies fully decoded; 2,722 instruction items; zero decode failures.
- Hex-Rays 18/18 OK; zero truncation, no-pseudocode, errors or unavailable cases.
- IDB remained unchanged. No process attach/live-memory/core/SQLite/debugger/game-memory operation.
- Final flags: `GETFIELDSIZE_IDENTIFIED=NO`, `FPropertyLayoutValidated=NO`, Stage 2 OPEN, Stage 3/UFunction BLOCKED.

### Semantic result

The +0xE8 implementations are high-confidence per-class implementations of `FProperty::ExportText_Internal`, not `GetFieldSize`. Their decompiled receiver-plus-seven-argument signatures match the official UE 5.5 documented signature: output `FString&`, property value/container pointer, `EPropertyPointerType`, default value, parent, PortFlags and ExportRootScope (https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UObject/FProperty/ExportText_Internal?application_version=5.5).

The body semantics confirm this:
- BoolProperty formats textual true/false; EnumProperty resolves enumerator text/invalid values.
- Numeric implementations convert scalar values to text.
- Name, Str and Text paths produce textual values; object/class/interface/soft-object/delegate paths export object references or names.
- Array, Map, Set, Optional and Struct paths create composite textual representations and delegate nested property exports.
- The common append-style helper `sub_100F84DBC` is called directly 41 times across the 18 functions.

The common +0xD8 thunk `0x10129F00C` is an 8-instruction argument adapter: it shifts X3/X4/X5/X6 into X4/X5/X6/X7, loads the current object's vtable target at +0xE8, sets W3=0, then tail-branches. This strongly matches a legacy ExportTextItem-style wrapper inserting the `EPropertyPointerType` parameter for ExportText_Internal. Keep the exact +0xD8 method name as UNKNOWN; no IDA rename.

There were zero direct incoming code xrefs to each function entry; this is not evidence that virtual methods are unused because calls can be made through vtable data. The report's `DIRECT_CODE_XREF_TARGET` aggregate includes intra-function branch destinations and must not be read as an external callee-only list.

### Revised next step

The +0xD8/+0xE8 path is closed for GetFieldSize; do not issue another probe for it. Reprocess the already archived CP69 660-target common-span report and the 40-vtable tail report offline. Group constant-return candidates by exact vtable offset and class provenance, excluding the +0x160 payload/value-width family. Determine whether another observed slot returns per-class object-size constants. If not, trace the real FFieldClass construction/allocation/GetFieldSize call path in the current static IDA database.

No allocation size has yet been confirmed. Stage 2 stays OPEN; `FPropertyLayoutValidated=NO`; Stage 3/UFunction stays BLOCKED.


## CP69 tail +0x1A0…+0x1F8 target-body probe source committed — NOT READY (2026-12-22)

The raw CP69 tail report was normalized into a lossless row matrix and its contract committed before the consumer. The matrix contains 431 rows across 40 vtable windows: 310 function pointers (206 unique targets), 72 non-text targets, 34 null qwords and 15 targets without a segment. Nine of the unique function targets were already inspected in the saved 660-target common-span report; 197 function bodies are new.

New read-only IDA consumer source:
- `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_vtable_tail_target_body_probe.py`
- Commit: `0d1fa5b832a729263b8de0ff3ba7ff399627ae81`
- Git blob: `31a4eac5319eb853ccaabf551c6d05b4499113ae`

The source:
- consumes the normalized, pinned matrix JSON from `/tmp/SilverPalace_FProperty_GetFieldSize_VTable_Tail_CP69_Analysis_Matrix.json`;
- verifies the exact matrix Git blob before parsing;
- re-reads all 431 qword locations from the existing IDA database;
- checks source vtable segments, exact raw qword values and producer classifications;
- requires all 310 function targets to be in `__text` and their live IDA start/end/name records to match exactly;
- skips nine previously inspected functions and inspects the 197 new target bodies once each;
- records full decoded disassembly, scalar immediate writes, function completeness and Hex-Rays status;
- writes a local `/tmp` report and copies output to Clipboard; no automatic GitHub upload;
- makes no IDB changes and performs no core/SQLite/live-process/debugger/game-memory operation.

Additional integrity evidence from the saved matrix:
- All 310 function pointer values are in `__text`.
- All 310 raw function pointer values equal their saved IDA function entry start addresses.
- All per-function row occurrence counts are retained in the matrix; the latest source now checks row-derived occurrence counts as well as classes, offsets and vtable provenance.

**Important handoff status: NOT READY.** I reviewed the committed source and hardened the live checks, but I could not execute `python3 -m py_compile`, the seven embedded matrix self-tests, or the mock IDA API end-to-end harness in this environment. Real IDA integration is also NOT RUN. The user must not be used as the first syntax/mock integration test. No Terminal download block or IDA launch instruction is authorized yet.

Next engineering action: run syntax validation on the exact immutable source, run all seven matrix self-tests against the exact pinned JSON matrix, and exercise the mock IDA harness including success and negative paths (raw qword mismatch, classification mismatch, non-`__text` function pointer, function range/name mismatch, instruction decode failure/truncation and Hex-Rays unavailable/error/truncated/complete). Only then, if all gates pass, provide the immutable download and exact IDA File → Script file… command.

This remains the bounded CP69 Stage 2 investigation. Do not reopen +0xD8/+0xE8 for GetFieldSize; +0xE8 is identified as `FProperty::ExportText_Internal`. Stage 2 remains OPEN; `FPropertyLayoutValidated=NO`; Stage 3/UFunction BLOCKED.


## CP69 tail target-body consumer — matrix occurrence-count defect corrected, preflight still blocked (2026-12-23)

Exact preflight against the committed matrix found a real consumer/data-contract mismatch:
- All 206 entries in matrix `functions[]` have no `rows` field.
- The previous consumer compared `item.get("rows")` against a count derived from `rows[]`; this necessarily rejected the genuine matrix before any IDA read.
- The consumer was corrected to derive expected per-target occurrence counts from the exact 431 `rows[]` records and compare each count with the live IDA qword-readback aggregation.

Corrective source:
- Commit: `f5874a5382cdd0b6412c4c50b85003c45174eb9b`
- Blob: `629d4fb677157bfd63702982de535976a42728b4`

Updated contract:
- Commit: `f0c1a5d5ef6eb56bad495a0df335ce328d81f2da`
- Blob: `b29a5b5b757341a84cfe5dc54ed0c59f9c858a2c`

Independent exact-matrix check confirmed provenance and all structural populations after excluding the nonexistent duplicated `functions[].rows` field: 40 windows, 431 qword rows, 310 function rows, 206 unique targets, 9 previous targets, 197 new targets, and all per-offset populations. The six negative matrix mutations also rejected their malformed fixtures in the separate JavaScript contract check. This is data-contract verification, not Python execution of the consumer.

**Handoff remains NOT READY.** The corrected exact source has still not passed `python3 -m py_compile`, the consumer's embedded seven-case Python self-test, or a mock IDA API end-to-end harness. Real IDA integration is not run. No Terminal download block or IDA launch instruction is authorized. Do not treat the JavaScript matrix check as a substitute for these gates.

Next: execute syntax and unit tests on the exact corrected immutable source, then mock IDA success and negative paths before asking the user to run it in the existing IDA database. Stage 2 OPEN; `FPropertyLayoutValidated=NO`; Stage 3/UFunction BLOCKED.

## CP69 tail target-body consumer — syntax, matrix and mock full-run preflight PASSED (2026-12-23)

The corrected immutable consumer passed the full non-IDA preflight on a standard public GitHub-hosted Ubuntu runner. The exact source and matrix blobs were asserted before tests:
- Source 629d4fb677157bfd63702982de535976a42728b4.
- Matrix 0827803dfaf9aa40483a2baeff5c963c7820accd.

Results:
- Python 3.14.4 python3 -m py_compile: PASS.
- Consumer's embedded matrix self-tests: 7/7 PASS against the exact saved matrix.
- Mock IDA live inventory: 431/431 qword rows, 310/310 function pointer rows, 206/206 unique function targets.
- Negative cases: raw qword mismatch, non-text classification mismatch, non-text function pointer, and function-boundary mismatch all rejected.
- Body/decompiler cases: complete body, decode failure, instruction truncation, Hex-Rays unavailable, decompiler error, pseudocode truncation, and FuncItems error all produced the expected states.
- Full mocked run(): 197 new function bodies inspected; 197/197 bodies decoded completely; 197/197 Hex-Rays pseudocode results returned; final marker CP69_TAIL_TARGET_BODY_RECON=READ_ONLY_STATIC_COMPLETE.

Successful Actions run:
- Run ID 51238048910: https://github.com/skirkzhdimenya-source/neznay/actions/runs/51238048910
- Tested commit 55226e582f891ca3528df61771aee638335cc664.
- The first harness attempt exposed an incorrect expectation in the mock test itself (two mocked failures but expected one); the test was corrected to provide one instruction, then the full run passed.
- The temporary workflow was deleted in cleanup commit 165c8ab14c7245ce724d3e8f3aa14a8bafd2c6e7; root invariant was restored and rechecked.

**Handoff status: READY FOR REAL IDA INTEGRATION.** This does not claim a real IDA run. Next, run the exact immutable source against the existing IDA database using the pinned JSON in /tmp, then review the produced report. Do not modify the IDB. Until the real report is reviewed, keep GETFIELDSIZE_IDENTIFIED=NO, FPropertyLayoutValidated=NO, Stage 2 OPEN, and Stage 3/UFunction BLOCKED.


## CP69 tail target-body consumer — real IDA integration complete; GetFieldSize still unresolved (2026-12-23)

The user ran the immutable consumer against the existing static SilverPalaceClient IDA database. The full report was uploaded to the repository; it was moved out of the repository root into the required canonical probe archive, with exact blob readback verified:
- Raw report: `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Tail_TargetBodies_CP69_20261223_043220.txt`
- Git blob: `e9c0dfc11efe30167ff39cd3a4e6bfb05fec440f`
- Compact findings: `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Tail_TargetBodies_CP69_20261223_Findings_Summary.txt`

Real-run validation:
- Actual image base: `0x100000000`.
- Exact matrix: 40 vtable windows, 431 qword rows, 310 function-pointer rows, 206 unique targets.
- Nine previously inspected targets skipped; 197 new target bodies inspected.
- All 197 bodies decoded completely; 0 decode failures and 0 FuncItems errors.
- Hex-Rays: 197/197 OK; 0 truncations, 0 missing pseudocode, 0 errors, 0 unavailable.
- `IDB_MODIFIED=NO`; no IDB renames/comments/patches/type/structure changes.
- No process attach, live-memory read, game write, core/SQLite read or debugger use.

High-confidence semantic API-equivalence identifications, cross-checked against the official UE 5.5 `FNumericProperty` documentation:
- `+0x1A0` = `FNumericProperty::IsFloatingPoint()`: Float/Double classes return 1; integral numeric classes return 0.
- `+0x1A8` = `FNumericProperty::IsInteger()`: inverse result pattern.
- `+0x1B0` = `FNumericProperty::GetIntPropertyEnum()`: most numeric classes return null; ByteProperty returns the qword at `this + 0x70`.
- Reference: https://dev.epicgames.com/documentation/en-us/unreal-engine/API/Runtime/CoreUObject/UObject/FNumericProperty?application_version=5.5
- No IDA labels were changed; these names are analytical identifications, not IDB mutations.

The scan inspected 197 new bodies in the recorded tail window `+0x1A0..+0x1F8`. It classified 26 pure immediate-return candidates and four immediate scalar-write-with-return candidates. The newly identified numeric functions are type-category predicates / enum access, not object-size functions. No `GetFieldSize` or concrete `FProperty` allocation size was identified. Keep the separate `+0x160` payload/value-width evidence distinct.

**State:** real CP69 tail IDA integration is complete; the bounded scan is closed. `GETFIELDSIZE_IDENTIFIED=NO`; `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.

Next bounded investigation: stop extending the `+0x1A0..+0x1F8` scan and trace the actual `FField::GetFieldSize` / concrete field-size path through FFieldClass construction/registration and allocation behavior in the existing static IDA database. Do not create another core dump, attach to the game, read live memory, mutate the IDB, or proceed to UFunction until the Stage 2 gate is independently met.


## CP71 FFieldClass registration/construction trace — input contract, consumer and mock preflight completed (2026-12-23)

Scope remains roadmap item 2 only. The next bounded investigation is to trace class-name string xrefs and confirmed FFieldClass descriptor references toward registration, ConstructFn initialization, FField::Construct and concrete property allocation. It must not be confused with CP26's separate FProperty_RegisterTypeDescriptor helper at sub_1012D9708.

Contract-first input provenance is committed in:
- `archive/docs/CP69_FFIELDCLASS_REGISTRATION_AND_CONSTRUCTION_TRACE_CONTRACT.md`
- Latest contract readback SHA is recorded in GitHub.

Confirmed input anchors:
- CP51 source: `ffield_enumproperty_underlying_pointer_materialization_cp51.py`, blob `49d49a3dc221d96c4b2b3728cc01dc5267a8a8f5`.
- CP51 actual report: `SilverPalace_FField_EnumProperty_Underlying_CP51_20261221_164510_14961.txt`, blob `879d1306c0cd63aaecd25979bcd56c4958c2902b`.
- CP51 descriptor runtime/core VA `0x10D6EBB50`, name ByteProperty, name ID 3, exact 0x20 bytes `0300000000000000400000000000000041800001000000000000000000000000`.
- With the established core/IDA slide `0x4D0000`, the static IDA EA candidate is `0x10D21BB50`. Never pass the runtime/core VA directly to IDA segment or xref APIs.
- CP15 producer verifies FField header +0x08 points to the class descriptor and that a 0x20-byte descriptor was read. It does not prove full FFieldClass layout or object size.
- Expected opened executable: 223,521,760 bytes, SHA-256 `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`, IDA imagebase `0x100000000`.

New read-only consumer:
- `archive/source/tools/core_sdk_explorer/ffieldclass_registration_construction_trace_cp71.py`
- Blob: `5726b2733e397dc6814fc8d337cc26aad594d05c`
- It normalizes runtime-to-static address and requires both full 0x20-byte segment coverage and exact byte match before enumerating descriptor xrefs. It searches concrete property-class strings plus FField/FFieldClass/FProperty API vocabulary, captures string xrefs and owner functions, inspects bounded function bodies/callees, enumerates direct code/data xrefs to the descriptor, and attempts Hex-Rays where available. Output is bounded; omitted xrefs/functions and incomplete bodies are marked.
- It does not read core/SQLite, attach to the game, use a debugger, mutate the IDB, or infer GetFieldSize from method order or class payload widths.
- It writes unique report + receipt under /tmp, copies the finished report, and attempts to archive report/receipt into `archive/reports/probes/` via the user's `gh` CLI with root/`j.txt` checks.

Preflight harness:
- `archive/source/tools/core_sdk_explorer/test_ffieldclass_registration_construction_trace_cp71.py`
- Blob: `4761fe48437a941b6a1b2a56ca7fef7b0caa6dc6`
- Six top-level test groups cover positive mocked main path; missing segment/missing bytes/raw mismatch; function boundaries/decode failure/truncation; Hex-Rays unavailable/error/truncation; input identity abort; GitHub archiver success/readback and root/`j.txt` failures; plus static forbidden-IDB-write token checks.

Successful preflight:
- GitHub Actions run 51241915662: https://github.com/skirkzhdimenya-source/neznay/actions/runs/51241915662
- Tested commit `bbf8449ca4f9cbe5410c7e9e390ef46d0d461ebd`.
- Python 3.11.18.
- `py_compile` on source and harness PASS.
- `CP71_PREFLIGHT=PASS`, `CP71_PREFLIGHT_CASES=6`.
- Real IDA integration NOT RUN; fake IDA/gh APIs are not substitutes.
- Summary report: `archive/reports/probes/SilverPalace_FFieldClass_Registration_Construction_CP71_Preflight_20261223.txt`, blob `9a519da3d000e1786e6a6fb37a4cb30cc26b80bb`.

**Next handoff:** provide the immutable probe download and exact IDA File → Script file… command. The actual run must still verify input identity, imagebase, static anchor segment/raw bytes and actual xrefs. If anchor verification fails, the script deliberately skips descriptor xref following; do not attempt manual offset guessing. The probe report is needed before selecting the next registration/allocator subpath.

No stage advancement: `GETFIELDSIZE_IDENTIFIED=NO`; `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.


## CP71 final consumer revision — direct FFieldClass window, BLR tracing and Python 3.11 preflight PASS (2026-12-23)

The CP71 consumer was extended before handoff so it covers indirect construction dispatch as well as direct calls:
- Direct `BL` and indirect `BLR` sites are recorded; if IDA cannot resolve an indirect target, the report explicitly says `INDIRECT_OR_UNRESOLVED`.
- After confirming the CP51 ByteProperty descriptor bytes at the normalized static IDA EA `0x10D21BB50`, and only if a segment covers all 0x20 anchor bytes, the probe reads a maximum 0x80-byte observation window clipped at the segment boundary.
- The window is reported as raw qwords with segment and exact-function-start classification. Only qwords equal to exact IDA function starts become priority body candidates.
- The 0x80-byte observation cap is explicitly not an inferred FFieldClass object extent, member layout or object size.
- Anchor segment absent, fewer than 0x20 covered bytes, raw bytes unavailable or byte mismatch all prevent xref enumeration.

Final source:
- `archive/source/tools/core_sdk_explorer/ffieldclass_registration_construction_trace_cp71.py`
- Git blob: `6ced795e15b8ea233f83c85accbc8800706c1e3a`
- Commit: `19a7ed475268ddb3c161b4f0e8363622b516071c`

Final mock test harness:
- `archive/source/tools/core_sdk_explorer/test_ffieldclass_registration_construction_trace_cp71.py`
- Git blob: `f679040a3896006c8887eb419c2a5e0a0617fbc5`
- Commit: `b486ed4fa42a67e8a1af98fb4004d3874e2b4c97`

Final preflight record:
- `archive/reports/probes/SilverPalace_FFieldClass_Registration_Construction_CP71_Preflight_20261223.txt`
- Git blob: `93db19b5fdb401de1630cccfce184348880b26c4`

Final successful GitHub Actions run:
- Run ID `51242533597`: https://github.com/skirkzhdimenya-source/neznay/actions/runs/51242533597
- Tested commit `b486ed4fa42a67e8a1af98fb4004d3874e2b4c97`.
- Python 3.11.18.
- `python -m py_compile` on both files PASS.
- `CP71_PREFLIGHT=PASS`; six top-level mock groups PASS.
- Covers positive main path; correct runtime-to-IDA address normalization; valid/missing/mismatched anchor; full-segment-coverage check; qword-to-function-start discovery in the 0x80 window; direct BL and indirect BLR; body boundaries, decode error/truncation; Hex-Rays unavailable/error/truncation; input identity abort; mocked GitHub archival/readback and root/`j.txt` invariant failure; prohibited IDB mutation token checks.

The Actions mock harness uses fake IDA and fake GH APIs. It does NOT prove the actual user IDA database or actual Mac upload. `REAL_IDA_INTEGRATION=NOT_RUN`.

The temporary workflow `.github/workflows/cp71-preflight.yml` has been deleted after the passing run; final repository root invariant and exact `j.txt` blob are to be checked after cleanup.

**Handoff:** the exact pinned consumer is ready for one actual run in the existing SilverPalaceClient IDA database. It must still confirm the expected input identity, imagebase and the static anchor; if anchor validation fails, do not hand-adjust addresses. Archive and review the real report before selecting the next allocator/ConstructFn investigation.

No Stage 2 change: `GETFIELDSIZE_IDENTIFIED=NO`; `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.


## CP71 preflight cleanup and repository invariant verification (2026-12-23)

After the final passing workflow run 51242533597, the temporary workflow `.github/workflows/cp71-preflight.yml` was deleted in cleanup commit `ce40c2b58e3b0aacbed22671763e80c2bdb63165`.

Final repository readback:
- HEAD: `ce40c2b58e3b0aacbed22671763e80c2bdb63165`.
- Root entries exactly `archive` and `j.txt`.
- Recursive tree: 667 entries; `truncated=false`.
- `j.txt` blob unchanged: `14e89f27bdb478bc3e0357b42366823d5b2cc785`.
- Temporary `.github/workflows/cp71-preflight.yml` and `.github` directory absent.
- Final source blob `6ced795e15b8ea233f83c85accbc8800706c1e3a), test blob `f679040a3896006c8887eb419c2a5e0a0617fbc5), contract blob `01a0fda9c9ceab01a502d85c36057391f56ee32f), preflight summary blob `93db19b5fdb401de1630cccfce184348880b26c4`.
- Worklog and all updated files were fetched back and hash-checked.

No Stage 2 advancement: `GETFIELDSIZE_IDENTIFIED=NO`, `FPropertyLayoutValidated=NO`, Stage 2 OPEN, Stage 3/UFunction BLOCKED. Real IDA integration remains NOT RUN.


## CP71 actual IDA result — input passed, FFieldClass anchor failed, static data xrefs isolated (2026-12-23)

The user uploaded the CP71 finalization receipt. The actual report was fetched from the exact archived path and the Git blob matched the receipt:
- `archive/reports/probes/SilverPalace_FFieldClass_Registration_Construction_CP71_20261223_051013.txt`
- Blob `56021954741f1dca725d3dd02f0f3f3be86b65ad`; 45,397 bytes in the receipt.
- `IDB_MODIFIED=NO`; report archive readback verified; clipboard copy OK.

Input identity passed:
- File size 223,521,760 bytes.
- SHA-256 `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`.
- Imagebase `0x100000000`.

**The ByteProperty FFieldClass anchor did not map in the actual IDB.**
- CP51 runtime/core VA: `0x10D6EBB50`.
- CP71 tried static EA `0x10D21BB50` after subtracting `0x4D0000`.
- IDA returned `ANCHOR_SEGMENT=None`, no segment coverage of 0x20 bytes, and 32 bytes of `FF`.
- Anchor raw-byte match NO; descriptor xref enumeration and 0x80-byte observation window SKIPPED.
- This is not proof the descriptor object is absent. It means this EA is not a verified mapping in the current static IDB. Do not retry by guessing another slide/address.

String xref findings:
- 26 property-related string objects found.
- 40 total xref rows.
- 25 code references to one function `HYP_NameRegistry_Init` at `0x101182B5C–0x10118438C`, size `0x1830`.
- The observed instruction prefix passes property name strings to `HYP_NameRegistry_FindOrAdd` at `0x10118438C` and stores returned 32-bit values in an indexed name array. That confirms the observed prefix is name-registry initialization, not FFieldClass construction.
- 15 xrefs are data cells, split across the `0x10CAF...` and `0x10B7F...` regions. Exact rows and addresses are in the CP72 input contract below.
- Name-registry function body was capped at 180 instructions; pseudocode at 8,000 characters, both incomplete/truncated.

CP71 consumer defect found from its actual output:
- It printed direct call-site rows to `0x10118438C`, but `DIRECT_CALLEE_INVENTORY count=0`.
- Source review showed the aggregation loop was incorrectly indented beneath the condition `len(candidate_starts) > MAX_CANDIDATE_FUNCTIONS`.
- Corrected consumer source:
  - `archive/source/tools/core_sdk_explorer/ffieldclass_registration_construction_trace_cp71.py`
  - commit `f1cc9d92e317db8ff6373c5cf23f217879b71c33`
  - blob `2a77d0f846b2fcdfcc5c52780f242316e38cc3cf`
- Regression harness:
  - `archive/source/tools/core_sdk_explorer/test_ffieldclass_registration_construction_trace_cp71.py`
  - commit `329ed81b84b3e91755a6272b19dd5d755fe20ecb`
  - blob `f1d7b1dadbe04aee70daaf10acfa6ae7452843bd`
- The combined CP71/CP72 workflow below passed the corrected CP71 regression.

## CP72 static property-name data-xref reconciliation — consumer ready for real IDA integration (2026-12-23)

Input contract committed before the CP72 consumer:
- `archive/docs/CP72_STATIC_PROPERTY_NAME_DATA_XREF_RECON_CONTRACT.md`
- Final contract blob `2357717a138932c8439c53b03ec6b9727f04f7fa`.

CP72 source:
- `archive/source/tools/core_sdk_explorer/ffieldclass_data_xref_reconciliation_cp72.py`
- Blob `34c4bdb204e6059fb678062f87a7a12fd5b27b71`.

CP72 preflight harness:
- `archive/source/tools/core_sdk_explorer/test_ffieldclass_data_xref_reconciliation_cp72.py`
- Blob `e0c3b165d043c2af84905ecd8b6bf275947a57b3`.

CP72 source is based on the actual 15 data-xref rows in the CP71 report. It:
- rechecks 9 exact property-name strings and all 15 expected `XrefsTo` source-cell relationships;
- reads clipped local windows around each cell, groups overlapping windows only when the exact segment identity matches, and records raw bytes/qwords;
- classifies each qword conservatively, and captures `XrefsFrom` plus incoming `XrefsTo` at each exact source cell;
- inspects the full bounded body/decompiler output for `HYP_NameRegistry_Init` and `HYP_NameRegistry_FindOrAdd` separately from any FFieldClass claim;
- checks executable size/SHA and imagebase before substantive analysis;
- performs no IDB mutation, core/SQLite read, process attach, debugger, live-memory read or game-memory write;
- creates a unique report and receipt, copies the report, and attempts verified archival through the authenticated `gh` CLI.

Combined CP71/CP72 preflight:
- GitHub Actions run [51245841701](https://github.com/skirkzhdimenya-source/neznay/actions/runs/51245841701).
- Tested commit `265df9776e685e6d187408092919e46f8f222269`.
- Python 3.11.18.
- CP71 source/test `py_compile`: PASS.
- CP72 source/test `py_compile`: PASS.
- Corrected CP71 direct-callee aggregation regression: PASS; CP71 mock preflight 6/6 PASS.
- CP72 mock preflight 6/6 PASS.
- Workflow conclusion SUCCESS.
- Preflight record: `archive/reports/probes/SilverPalace_FFieldClass_Data_Xref_CP72_Preflight_20261223.txt`, blob `7cf0787805c7718131c65d40adb26566429304d0`.

**Real CP72 IDA integration is NOT RUN.** The next handoff is one run in the existing SilverPalaceClient IDA database using the immutable CP72 source. The actual report must show the live status of the 15 xrefs, data segments/windows, qword contents, incoming/outgoing references and NameRegistry function boundaries before any table interpretation.

State unchanged: `FIELDCLASS_REGISTRY_IDENTIFIED=NO`; `CONSTRUCTFN_IDENTIFIED=NO`; `ALLOCATION_SIZE_IDENTIFIED=NO`; `GETFIELDSIZE_IDENTIFIED=NO`; `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.


## CP72 preflight cleanup and repository invariant verification (2026-12-23)

The temporary workflow `.github/workflows/cp72-preflight.yml` was deleted after the combined successful run. Cleanup commit: `bb8200a4af6b9cb6e666e0ce3005279a8d9287a3`.

Final repository verification:
- HEAD `bb8200a4af6b9cb6e666e0ce3005279a8d9287a3`.
- Root entries exactly `archive` and `j.txt`.
- Recursive tree: 673 entries; `truncated=false`.
- `j.txt` blob unchanged: `14e89f27bdb478bc3e0357b42366823d5b2cc785`.
- Temporary `.github/workflows/cp72-preflight.yml` and empty `.github` directory absent.
- CP71 fixed source/test hashes, CP72 source/test hashes, CP72 contract and preflight report were fetched back and matched their pinned blobs.
- CP72 summary report: `archive/reports/probes/SilverPalace_FFieldClass_Data_Xref_CP72_Preflight_20261223.txt`, blob `7cf0787805c7718131c65d40adb26566429304d0`.

Real CP72 integration is still NOT RUN. The next step is to run the exact immutable CP72 source in the existing SilverPalaceClient IDA database, then analyze the resulting archived data-window report.


## CP72 actual IDA integration reviewed — property-name xrefs do not expose FFieldClass storage (2026-12-23)

The user supplied the CP72 finalization receipt. The exact report was fetched from the repository and its Git blob matched the receipt:
- Report: `archive/reports/probes/SilverPalace_FFieldClass_Data_Xref_CP72_20261223_052411.txt`
- Blob: `1dda18cce50b7e40f92a5b20d3c9eed9287a5e96`
- Receipt: 183,804 bytes; archive status UPLOADED_AND_VERIFIED; clipboard OK.

Input identity passed:
- SilverPalaceClient executable size: 223,521,760 bytes.
- SHA-256: `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`.
- IDA imagebase: `0x100000000`.

Actual CP72 findings:
- All 9 expected property-name strings were found at their pinned EAs.
- All 15/15 exact CP71 string-data XrefTo rows were revalidated with no mismatches.
- Every one of the 15 xref source cells returned `segment=None`; all bounded data windows were therefore skipped. `WINDOW_GROUP_COUNT=0`, `TOTAL_DATA_QWORDS=0`, `TOTAL_OUTGOING_XREFS=0`.
- Each source cell had one incoming data xref from another cell that also had no IDA segment. These address relationships do not establish table membership or record semantics.
- `HYP_NameRegistry_Init` and `HYP_NameRegistry_FindOrAdd` were fully decoded/decompiled within their exact function bounds. The observed calls pass property-name strings into the name registry and store returned name IDs; this is not FFieldClass construction or registration.
- The corrected direct-callee inventory contains 17 functions. Keep the two NameRegistry labels hypothetical.

Final CP72 state:
- `FIELDCLASS_REGISTRY_IDENTIFIED=NO`
- `FFIELD_CONSTRUCT_PATH_IDENTIFIED=NO`
- `CONSTRUCTFN_IDENTIFIED=NO`
- `ALLOCATION_SIZE_IDENTIFIED=NO`
- `GETFIELDSIZE_IDENTIFIED=NO`
- `FPropertyLayoutValidated=NO`
- Stage 2 OPEN; Stage 3/UFunction BLOCKED.
- `IDB_MODIFIED=NO`; no IDB mutations, core/SQLite reads, process attach, live-memory reads, debugger use or game-memory writes.

Decision:
- CP71/CP72 property-name string xref branch is CLOSED. Do not repeat NameRegistry inspection, retry the unsegmented cells, or guess an alternate slide.
- The next Stage-2 investigation should use already validated runtime FFieldClass descriptor addresses from the CP69 CP37/CP38 inventory and the existing core address-space reader. CP15/CP51 had read only the first 0x20 bytes of each descriptor. A new contract-first probe may inspect only the previously unobserved, bounded descriptor tail, validating the existing descriptor name and clipping every read to the exact core file-backed segment and the next known descriptor address. All tail qwords remain raw observations until independently classified; no ConstructFn, function-pointer, descriptor-size or allocation-size semantics may be inferred from adjacency or a readable value.


## CP73 FFieldClass descriptor-tail reconnaissance — contract, consumer and preflight READY (2026-12-23)

Roadmap item 2 only. CP72's property-name xref branch remains closed. CP73 takes the next narrow route through the 31 already inventoried runtime FFieldClass descriptor addresses, reading only the previously unobserved descriptor bytes after +0x20 from the existing core. It does not revisit the unsegmented CP72 IDA cells or perform guessed runtime-to-IDA address conversion.

### Contract-first evidence

The input contract was committed before the consumer:
- Contract: `archive/docs/CP73_FFIELDCLASS_DESCRIPTOR_TAIL_RECON_CONTRACT.md`
- Contract commit: `489aa61a897fa0720050e4f32dd7b94cdcd55c07`
- Blob: `208ac3419486d8af0a226b0c01b94d1bf3f6f475`

The contract pins and reconciles:
- Actual CP69 CP37/CP38 vtable inventory report blob `0a0421f7c5f6f00abf53602a5b66517cc3e003c2`.
- Exact 31 unique descriptor runtime VAs and expected decoded FName strings.
- CP15 actual report blob `76c2ba7a9f849aea21cb3e86c488468c83f29d2f`, and exact CP15/CP14 producer/dependency source blobs.
- Five raw descriptor-prefix controls (ArrayProperty, ByteProperty, IntProperty, ObjectProperty, StructProperty).
- Existing core size `11,733,532,672` bytes and existing read-only registry gzip size/SHA-256.

The descriptor-tail window is capped at total descriptor observation width 0x40 (therefore tail at most 0x20), and clipped to both the exact segment's file-backed end and the next greater known descriptor address in that same segment. All bytes/qwords are output raw; qword values receive only an address-space classification. No targets are dereferenced, no function-pointer or ConstructFn role is assigned, and adjacency is not treated as an object-size or allocation-boundary proof.

### Committed consumer, tests and runner

Consumer:
- Path: `archive/source/tools/core_sdk_explorer/ffieldclass_descriptor_tail_recon_cp73.py`
- Git blob: `3afc831569c448a65083c00485e1841bb3dfa911`
- Immutable source commit used by runner: `b5e03bfed528dcd822bdd53f5e0bb01212d49f7a`.

Mock test harness:
- Path: `archive/source/tools/core_sdk_explorer/test_ffieldclass_descriptor_tail_recon_cp73.py`
- Git blob: `21e8640a4fde1bca9ab90de9ef2c68357a2bf284`
- Immutable test commit used by runner: `8aa46868c42f151d6aa0bd81f57d10a1c560c0ce`.

Runner:
- Path: `archive/source/tools/core_sdk_explorer/ffieldclass_descriptor_tail_recon_cp73_runner.py`
- Git blob: `2f2bf659f9755cf103fdd1214bda19ad38ae94ab`
- Immutable runner commit: `43c6e15849c8c006a0345e22ab7203bd5c9b3a61`.

The runner downloads and checks the exact consumer, test, five CP15 dependencies, CP73 contract, CP69 inventory and CP15 report; compiles every pinned Python source; runs consumer self-tests and the complete mock suite; then invokes the real read-only existing-core probe. It preserves partial/nonzero probe results, uploads report/terminal log/finalization receipt under `archive/reports/probes/`, verifies Git blob and byte-identical readback, and checks root/`j.txt`/recursive-tree invariants.

### Pre-delivery checks performed

- Exact Git blob readback on main: contract, consumer, test, runner and worklog all matched their pinned blobs.
- Python syntax compilation of exact local consumer, test and runner sources: PASS.
- Consumer self-test: PASS.
- Mock test harness: 12/12 PASS, including complete 31-descriptor mock flow; exact pinned matrix and raw controls; next-descriptor and segment-end clipping; NULL/unmapped qword classification; ambiguous and unmapped descriptors; wrong decoded name; raw-prefix mismatch; short tail read; report no-overwrite; and forbidden runtime imports.
- The first mock attempt exposed a missing fake-state initialization in one qword test; the fixture was corrected and the complete 12-test suite rerun successfully.
- Runner mock sanity suite: 5/5 PASS for Git blob computation, process output/exit capture, repository invariants, pinned download verification, and mock report/log/receipt archival/readback with a partial probe exit preserved.
- These are syntax/unit/mock checks only. The real existing-core CP73 integration has **NOT RUN**; no CP73 runtime findings are claimed.

### Final repository readback before handoff

- HEAD: `43c6e15849c8c006a0345e22ab7203bd5c9b3a61`.
- Root entries exactly `archive` and `j.txt`.
- Recursive tree: 679 entries; `truncated=false`.
- `j.txt` unchanged, blob `14e89f27bdb478bc3e0357b42366823d5b2cc785`.
- All CP73 contract/source/test/runner blobs and the updated worklog were fetched back and matched exactly.

Handoff: run the exact pinned CP73 runner in Terminal against the existing `~/sp.multikey.core`. The runner also requires the existing registry gzip at `/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz` and authenticated `gh` CLI for archival. Use Python 3.11+. The probe does not use IDA and does not touch SQLite files.

Status remains unchanged until the actual report is reviewed:
- `FIELDCLASS_REGISTRY_IDENTIFIED=NO`
- `CONSTRUCTFN_IDENTIFIED=NO`
- `ALLOCATION_SIZE_IDENTIFIED=NO`
- `GETFIELDSIZE_IDENTIFIED=NO`
- `FPropertyLayoutValidated=NO`
- Stage 2 OPEN; Stage 3/UFunction BLOCKED.


## CP73 first real runner attempt — stopped before core read because local registry gzip was not staged (2026-12-23)

User ran CP73 runner tag `20261223_053211_16842` with Python `3.15.2`.

What passed:
- Runner download and hash passed.
- GitHub authentication passed.
- Repository preflight invariants passed.
- Exact CP73 consumer, test, CP73 contract, CP69 report, CP15 report and five dependency downloads all matched their pinned Git blobs.
- Seven Python sources compiled; CP73 self-test 5/5 passed; consumer mock suite 12/12 passed.
- Automatic upload and byte-identical readback succeeded for the failed CP73 report, full terminal transcript and finalization receipt.
- No core dump was created/replaced; no live process, debugger, IDA, SQLite or game memory was accessed.

Actual archived failure evidence:
- Report: `archive/reports/probes/SilverPalace_FFieldClass_Descriptor_Tail_CP73_20261223_053211_16842.txt`, blob `2f857745b5b3b8ac1e65fc9455d59a85a2f758e0`.
- Terminal: `archive/reports/probes/SilverPalace_FFieldClass_Descriptor_Tail_CP73_Terminal_20261223_053211_16842.txt`, blob `b3ce4ef317d3736007617b4c45bea9132ab0dbed`.
- Receipt: `archive/reports/probes/SilverPalace_FFieldClass_Descriptor_Tail_CP73_Finalization_20261223_053211_16842.txt`, blob `4074fe277d6432bd55bd43cc811d76646ee527a7`.
- All three were fetched back from GitHub and their exact blobs matched the terminal receipt.

Root cause:
- CP15 initialization requires `/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz`. That local file was absent, and the original CP73 runner did not stage it before calling CP15.
- The report states `CORE_ACCESS=READ_ONLY_OR_NOT_STARTED`; the traceback stops at CP15's initial `DATASET.is_file()` test. Therefore **the existing 11.7-GB core was not opened or read**. CP73 did not inspect any descriptor tail.
- The old runner's receipt printed `REAL_CORE_INTEGRATION=COMPLETED`; this label was inaccurate. It meant the probe subprocess had returned and its failed report was archived, not that core integration ran. The corrected runner receipt now uses `REAL_CORE_INTEGRATION=ATTEMPTED`, with explicit successful registry staging recorded separately.

## CP73 archived registry recovery — exact CP6 input pinned (2026-12-23)

The missing local file is not a missing or unrecoverable project artifact. The exact CP6 gzip is already committed:
- Archive path: `archive/data/SilverPalace_UObject_Registry_20261220.jsonl.gz`.
- Immutable source commit: `92013e72c32d1b0b3019f35b95677de80eb7f8b0`.
- Git blob: `6fb7d26285cf26c56af9b535167f11fe40437300`.
- Size: 61,276,873 bytes.
- SHA-256: `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`.
- CP6 export report blob: `2456915134bfed7545e35c21211f023f571a5da9`.

The CP6 report identifies 379,591 JSONL rows, full gzip readback in exact registry-index order, 375,561 OK rows, 4,030 NULL_ITEM rows and zero partial rows or row exceptions.

Contract addendum:
- `archive/docs/CP73_FFIELDCLASS_DESCRIPTOR_TAIL_RECON_CONTRACT.md`
- Updated blob: `ba04a90b83f0b78ac47cf08e86dfc482ca06e1c1`.
- It now pins the immutable CP6 archive source, exact Git blob, byte size and SHA-256, and specifies safe local staging.
- If the expected local file already exists, the corrected runner verifies size, SHA-256 and Git blob and refuses to overwrite a mismatch. If absent, it downloads only from the pinned CP6 commit into a unique temporary file, verifies all three values, then uses a same-directory atomic hard link to create the target without overwriting a path that appeared concurrently.
- CP15 still performs its own SHA-256, JSONL order/count, object count, NULL count, categories and record validations while loading read-only.

Updated CP73 consumer:
- Commit: `c810a6532ad185e184db1ca63281848aae67621e`.
- Blob: `8713220ed332255f339ece0d3f75af91e9c25668`.
- Its report now includes registry archive commit/path/blob/expected bytes/SHA provenance.

Updated registry-staging test harness:
- Commit: `cba350e00f3e701c24c0410ca471101f5c196253`.
- Blob: `f8186d472bf6e0293c46d3c90bb856930286428a`.
- Adds five tests: Git blob/SHA calculation and valid existing input; download and atomic staging of exact bytes; refusal to overwrite a mismatched existing input; rejection/cleanup of a bad download; refusal to overwrite a concurrently appearing target.

Corrected runner:
- Final commit: `0575d3c4f1d0d7a17e9f29158478e2fd2668fc73`.
- Blob: `4c00980725a15d861080b5a9da26922974a80d01`.
- Pins the updated consumer/test/contract; stages and verifies the archived CP6 gzip before invoking CP73; includes its own file in `py_compile`; passes its exact local path to runner-specific tests; records verified registry staging in the receipt; labels the subsequent core subprocess honestly as `ATTEMPTED`.

## CP73 corrected staging preflight — Python 3.11.18 PASS (2026-12-23)

Temporary GitHub Actions run:
- Run ID `51258121185`.
- Commit tested: `ab2593dc0d4bb885e330bd2e87409ecec6cc755c`.
- Result: SUCCESS.
- Python: 3.11.18.
- Exact contract/consumer/test/runner Git blob pins: PASS.
- `py_compile` for consumer, test, runner and five dependencies: PASS.
- CP73 consumer self-test: 5/5 PASS.
- Consumer + runner registry-staging mock suite: 17/17 PASS.
- Five added runner tests all passed, including bad download and race/overwrite protection.
- This workflow used only mock bytes for registry staging; it did not download the 61-MB dataset, open the real core, or run the real CP73 probe. `REAL_CORE_INTEGRATION=NOT_RUN`.

The temporary workflow `.github/workflows/cp73-preflight.yml` was deleted in cleanup commit `fa451aca8df6c240c03f696e3800802a0e1f2bbe`.

Final repository verification after cleanup:
- HEAD: `fa451aca8df6c240c03f696e3800802a0e1f2bbe`.
- Root entries exactly `archive` and `j.txt`.
- Recursive tree: 682 entries; `truncated=false`.
- `j.txt` unchanged, blob `14e89f27bdb478bc3e0357b42366823d5b2cc785`.
- Contract, consumer, test and runner were fetched back; all four Git blobs matched exactly.
- The original failed CP73 report, terminal log and receipt remain archived unchanged.

**Next handoff:** use the corrected runner below. It first performs the exact-source/dependency preflight and 17 tests, then stages the exact CP6 registry gzip to the CP15 path. Only after size/SHA/Git-blob verification does it attempt the real CP73 existing-core probe. It does not create a new core or use IDA/SQLite/live memory.

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/0575d3c4f1d0d7a17e9f29158478e2fd2668fc73/archive/source/tools/core_sdk_explorer/ffieldclass_descriptor_tail_recon_cp73_runner.py -o /tmp/ffieldclass_descriptor_tail_recon_cp73_runner.py && test "$(git hash-object /tmp/ffieldclass_descriptor_tail_recon_cp73_runner.py)" = "4c00980725a15d861080b5a9da26922974a80d01" && python3 -m py_compile /tmp/ffieldclass_descriptor_tail_recon_cp73_runner.py && python3 /tmp/ffieldclass_descriptor_tail_recon_cp73_runner.py
```

No Stage 2 promotion: `FIELDCLASS_REGISTRY_IDENTIFIED=NO`, `CONSTRUCTFN_IDENTIFIED=NO`, `ALLOCATION_SIZE_IDENTIFIED=NO`, `GETFIELDSIZE_IDENTIFIED=NO`, `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.


## CP73 actual FFieldClass descriptor-tail result — 2026-12-23

User executed the corrected CP73 runner against the existing `~/sp.multikey.core`. This was a real existing-core, read-only integration, not the earlier precheck failure.

Pinned actual report:
- Path: `archive/reports/probes/SilverPalace_FFieldClass_Descriptor_Tail_CP73_20261223_054153_20021.txt`.
- Report commit: `dd5dc4fa361d465e91ba361c89ebf81ddea980c6`.
- Git blob: `8ea8d4d03e4c699c5585de1309adf7d4dd92e1ec`.
- 45,067 bytes; SHA-256 `7b3cad15b122f4187e3e3a570f4f37bc02a86f5d140e84b9b173b71c6d303f39`.
- CP73: COMPLETE; 31/31 descriptors complete; all 31 decoded FNames match; no descriptor limitations.
- Existing core: 11,733,532,672 bytes; ARM64 MH_CORE; 9,736 segments; computed image slide 0x4D0000; runtime UObject array 0x10DA05EB8; 2/2 FName controls.
- Existing registry gzip was staged from the exact archived CP6 artifact and verified: 61,276,873 bytes; SHA-256 `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`; Git blob `6fb7d26285cf26c56af9b535167f11fe40437300`.
- UObject reciprocal validation: UCLASS 8,576/8,576; USCRIPTSTRUCT 8,956/8,956; UFUNCTION 23,141/23,141.
- Core read stats: 81,478 requests; 81,478 successes; zero failures; 4,234,129 bytes returned.
- Read-only controls: core unmodified; no new capture; no live process/debugger/game write; no IDA or SQLite access.

Raw CP73 descriptor-tail observations:
- All 31 descriptor prefixes at +0x00..+0x1F decode to their expected property FNames.
- +0x20 contains six unique file-backed qword targets, with source-row frequencies 13, 4, 10, 2, 1, 1:
  - 0x10D6EB710 (13)
  - 0x10D6EB790 (4)
  - 0x10D6EBDD0 (10)
  - 0x10D6EBCD0 (2)
  - 0x10D6EC090 (1; exact known ObjectProperty descriptor)
  - 0x10D6EC190 (1; exact known SoftObjectProperty descriptor)
- Two direct raw links are especially informative:
  - ClassProperty descriptor 0x10D6EBB90 -> ObjectProperty descriptor 0x10D6EC090.
  - SoftClassProperty descriptor 0x10D6EC150 -> SoftObjectProperty descriptor 0x10D6EC190.
  These make a parent/superclass interpretation of +0x20 a strong hypothesis, but CP73 alone does not establish member semantics.
- +0x28 and +0x38 are zero in all 31 rows.
- +0x30 is 31 unique file-backed target addresses, one per descriptor. Their individual values are preserved verbatim in the CP73 report; no ConstructFn/callback semantics or function-start status are assigned.
- CP73 final status remains: FIELDCLASS_REGISTRY_IDENTIFIED=NO; CONSTRUCTFN_IDENTIFIED=NO; ALLOCATION_SIZE_IDENTIFIED=NO; GETFIELDSIZE_IDENTIFIED=NO; FPropertyLayoutValidated=NO; Stage 2 OPEN; Stage 3/UFunction BLOCKED.

## CP74 parent-target / code-target follow-up prepared — 2026-12-23

Exact CP74 contract:
- `archive/docs/CP74_FFIELDCLASS_PARENT_TARGET_AND_CALLBACK_POINTER_RECON_CONTRACT.md`.
- Commit `9ff9250e172a74afe332308f4e4f880415264b8d`; final actual Git blob `a85619911d603bb6c337801fe7dbc30562c2c671`.
- It pins the actual CP73 report and all six +0x20 targets plus all 31 +0x30 target addresses.

CP74 consumer:
- `archive/source/tools/core_sdk_explorer/ffieldclass_parent_target_and_callback_pointer_recon_cp74.py`.
- Final source commit `28d4c383031e6b46d9c7d1f84bf7bbc0814803df`; Git blob `1b109b33f1d7c2a8f419e6ebab674529bff975c0`.
- It verifies the actual CP73 report's byte count, SHA-256, Git blob, exact 31-row matrix and name controls.
- It reuses the already validated CP14/CP15 FName decoder and read-only core address-space mapping.
- It reads exactly 0x20 bytes at the six +0x20 target addresses and decodes each target FName; known ObjectProperty and SoftObjectProperty targets are positive controls.
- It classifies all 31 +0x30 target addresses, records exact segment identity/protection and reads only the first 0x10 bytes when the entire window remains within the same file-backed segment.
- It does not convert runtime addresses to IDA EAs, assign semantic field/function names, infer struct/allocation size, or modify IDA/SQLite/live memory.

CP74 mock test harness:
- `archive/source/tools/core_sdk_explorer/test_ffieldclass_parent_target_and_callback_pointer_recon_cp74.py`.
- Final commit `53f455a68d4cb1ac97641a89adf777d0078c49eb`; Git blob `3c748b9ea57dc4ebb7debc5baffc6ffb6c934b99`.
- 15 test cases include the actual pinned CP73 report integration check, exact target-matrix validation, tampered/missing rows, parent FName decode and mismatch, unmapped/ambiguous targets, file-backed segment boundary clipping, executable/non-executable target protection, non-file-backed target, short read, and forbidden runtime/database imports.

CP74 runner:
- `archive/source/tools/core_sdk_explorer/ffieldclass_parent_target_and_callback_pointer_recon_cp74_runner.py`.
- Final commit `54a49b235c0f7f4ddb1402b4f5934e95a80cd01d`; Git blob `8084cf2d06a9ceb5a04ed5a71d78c1a9aea7add9`.
- It pins the CP74 contract, source, tests, actual CP73 report, five reader/dependency sources, and archived CP6 registry; validates exact Git blobs; stages the registry safely without overwriting a mismatched local file; runs syntax/self/mock gates; then invokes the actual core probe and archives report/log/receipt with byte-identical readback.
- A contract blob constant was corrected in the final source and runner to the actual CP74 contract blob above. No probe logic changed in this correction.

CP74 preflight:
- GitHub Actions run `51259921305`: `CP74 offline preflight`, SUCCESS, Python 3.11.18.
- `py_compile=PASS`; self-test 4/4; mock suite 15/15, including successful validation of the actual archived CP73 report.
- This preflight did not open the real core. The final source/runner commits after the run only corrected the pinned CP74 contract blob constant; the test logic and probe logic were unchanged.
- Temporary `.github/workflows/cp74-preflight.yml` was deleted after the preflight. Final repository root was verified as exactly `archive` and `j.txt`; recursive tree is complete (`truncated=false`); `j.txt` remains blob `14e89f27bdb478bc3e0357b42366823d5b2cc785`.

CP74 remains prepared but not yet run against the real core. Its output must be inspected before accepting the +0x20 parent hypothesis or assigning any role to +0x30. Stage 2 remains OPEN; Stage 3/UFunction remains BLOCKED.


## CP74 actual FFieldClass parent-target / code-target result — 2026-12-23

User executed CP74 against the existing `~/sp.multikey.core`. The real-core probe completed with zero core read failures.

Pinned actual CP74 report:
- Path: `archive/reports/probes/SilverPalace_FFieldClass_Parent_Target_Callback_CP74_20261223_072435_54913.txt`.
- Report commit: `646e7fe5d3624638b3f196177851e044e538e5c8`.
- Git blob: `af0991118b72746588bfc4f0b77c88f443dd64d5`.
- Bytes: 17,985; SHA-256: `f5b119b2c3512042ef2914bd75ae7bd6c50d3604a4c9e7cfc6fa5ce823cb4cf4`.
- Terminal log path: `archive/reports/probes/SilverPalace_FFieldClass_Parent_Target_Callback_CP74_Terminal_20261223_072435_54913.txt`; Git blob `90e5a73f875e7a3ce448c3569ff1c5b9b36556dc`; SHA-256 `2f47b6b21fbe9acd7ca38fced904963d9474c51598ec708dd2e61d191273c6d2`.
- Finalization receipt path: `archive/reports/probes/SilverPalace_FFieldClass_Parent_Target_Callback_CP74_Finalization_20261223_072435_54913.txt`; Git blob `07f8259a7e12570bada5691cdde8cdc793c5d0ce`; SHA-256 `7bd6000357ede599b6f925cc9e874a05ea40fab61962fc207edad3c055a574d9`.
- CP74_STATUS=COMPLETE; 6/6 parent targets and 31/31 code targets read; all 31 code targets are in the same executable core segment (segment 0, initprot 0x5, VM_PROT_EXECUTE=YES); zero core read failures; 81,403 read requests/successes; 4,232,417 bytes returned.
- Existing core 11,733,532,672 bytes; slide 0x4D0000; 9,736 segments; UObject reciprocal checks 40,673/40,673; FName controls 2/2; exact archived CP6 registry input verified.
- No new core capture, process attach, live memory, debugger, game memory write, IDA or SQLite access.

### CP74 decoded +0x20 target topology

All six raw targets decoded successfully:

| Runtime VA | Decoded FFieldClass name | Source descriptor count |
|---|---|---:|
| `0x10D6EB710` | `Property` | 13 |
| `0x10D6EB790` | `ObjectPropertyBase` | 4 |
| `0x10D6EBDD0` | `NumericProperty` | 10 |
| `0x10D6EBCD0` | `MulticastDelegateProperty` | 2 |
| `0x10D6EC090` | `ObjectProperty` | 1 |
| `0x10D6EC190` | `SoftObjectProperty` | 1 |

All 31 descriptors now show a coherent property-class hierarchy:
- EnumProperty, FieldPathProperty, ArrayProperty, BoolProperty, DelegateProperty, InterfaceProperty, MapProperty, NameProperty, OptionalProperty, SetProperty, StructProperty, StrProperty and TextProperty point to Property.
- ByteProperty, Int8/Int16/Int32/Int64, UInt16/UInt32/UInt64, FloatProperty and DoubleProperty point to NumericProperty.
- ObjectProperty, LazyObjectProperty, SoftObjectProperty and WeakObjectProperty point to ObjectPropertyBase.
- MulticastInlineDelegateProperty and MulticastSparseDelegateProperty point to MulticastDelegateProperty.
- ClassProperty -> ObjectProperty.
- SoftClassProperty -> SoftObjectProperty.

This is strong build-specific evidence that the descriptor qword at +0x20 is the FFieldClass superclass link. It agrees with Epic's documented FFieldClass API, which exposes a SuperClass member and constructor parameter. The CP74 raw report itself did not assign the semantic name; record the interpretation as a high-confidence validated hypothesis until a direct binary-use/constructor check closes it.

### CP74 decoded +0x30 targets

- All 31 +0x30 values are distinct runtime VAs.
- All 31 are uniquely file-backed in the same executable core segment: index 0, VM range `0x1004D0000..0x10BA50000`, file-backed size `0xB580000`, maxprot/initprot `0x5`.
- First 16 bytes form two repeated AArch64-looking prologue patterns: 25 targets have `ff8301d1fa6701a9f85f02a9f65703a9`; 6 have `ff0301d1f65701a9f44f02a9fd7b03a9`.
- Segment execute permission plus distinct targets plus repeated entry-like prologues strongly supports that +0x30 is a function-pointer field. With +0x20 now strongly established as SuperClass and the Epic FFieldClass API documenting a ConstructFn member/constructor parameter, +0x30 is a high-confidence ConstructFn candidate.
- Do not mark `CONSTRUCTFN_IDENTIFIED=YES` until the 31 target addresses are individually mapped to the exact loaded IDA image, their first bytes match, and the function bodies/call paths are reviewed for FField construction behavior.

### CP74 report provenance correction

The CP74 runner used by the user pinned consumer commit `72f8a8b0182cc946d430254c8f107c9644a00d56`, blob `3dc5bd9c1d291ff5e5fc003aecc357c179866d15`. Its report printed the stale `CONTRACT_BLOB=ba04a90b83f0b78ac47cf08e86dfc482ca06e1c1` (the CP73 contract blob), rather than the actual CP74 contract blob `a85619911d603bb6c337801fe7dbc30562c2c671`.

This is a metadata/provenance defect only:
- The corrected consumer commit `28d4c383031e6b46d9c7d1f84bf7bbc0814803df`, blob `1b109b33f1d7c2a8f419e6ebab674529bff975c0`, differs from the actually executed consumer only by this one literal contract-blob string. A byte-for-byte normalized comparison confirmed there are no other source changes.
- The actual CP73 report commit/blob/SHA, actual core size, registry SHA/blob, 31 source rows, six target values, all 31 +0x30 target addresses and all expected tests are independently pinned and validated.
- Do not alter the original archived CP74 report or pretend the printed contract blob is correct. The report remains valid evidence for its raw observations; its one contract provenance line is flagged as stale.
- Corrected CP74 runner commit `714760d923ba1cb7492c4d40ccc99054a2c00adb`, blob `7e5676aa24fabadc2f09b475580d73cc04d90b8f`, now pins the corrected consumer commit/blob and correct CP74 contract blob.
- No rerun is necessary solely to change this non-behavioral header constant.

CP74 did not validate the object layout/ConstructFn implementation, GetFieldSize, allocation size or full FProperty layout. Status remains: FIELDCLASS_REGISTRY_IDENTIFIED=NO; CONSTRUCTFN_IDENTIFIED=NO; ALLOCATION_SIZE_IDENTIFIED=NO; GETFIELDSIZE_IDENTIFIED=NO; FPropertyLayoutValidated=NO; Stage 2 OPEN; Stage 3/UFunction BLOCKED.


## CP75 IDA association of FFieldClass +0x30 targets prepared — 2026-12-23

CP75 exact input contract:
- `archive/docs/CP75_IDA_CONSTRUCTFN_TARGET_ASSOCIATION_CONTRACT.md`.
- Commit `02d26139dd76fa3e131ca13e32484c63a6366280`; Git blob `769615f661f0a562b6ced93fc4d4dd16645b0d11`.
- It pins the exact CP74 report, exact 31 target runtime VAs and 16-byte windows, CP71 executable fingerprint and imagebase, and the per-address candidate translation formula. The translation is not accepted unless IDA segment/bytes independently match.
- CP71 exact input fingerprint used by the current IDA database: file size 223,521,760; SHA-256 `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`; imagebase `0x100000000`.
- CP74 runtime code targets lie in core segment 0 at `0x1004D0000`, with execute permission and slide `0x4D0000`. Static candidate EA is runtime VA minus `0x4D0000`; each of 31 candidate EAs must independently match the exact CP74 16-byte window in IDA.

CP75 consumer:
- `archive/source/tools/core_sdk_explorer/ffieldclass_constructfn_ida_association_cp75.py`.
- Final source commit `7690522f08762d36b367802ddb72d54b9a9e330c`; Git blob `bed1abe264aec3cf24383c7a94a9273190145400`.
- Parses and verifies the exact CP74 report byte count, SHA-256 and Git blob; validates 31 unique targets and exact segment metadata before accessing IDA.
- Independently validates the active IDA input path, executable size/SHA-256 and imagebase before per-target inspection.
- For every target, performs a read-only segment lookup, execute-permission check, exact 16-byte byte comparison, code-flag observation and existing function-boundary lookup.
- Distinguishes EXACT_FUNCTION_START, INSIDE_EXISTING_FUNCTION and NO_DEFINED_FUNCTION. It does not create missing functions or alter any IDB item.
- Existing functions are disassembled with 160-instruction / 0x600-byte caps; direct/indirect call sites are recorded.
- Report, complete terminal transcript and finalization receipt are automatically archived with Git blob/readback and root/unchanged-`j.txt`/recursive-tree checks. Failure reports and logs are also archived best-effort.
- CP75 explicitly records the CP74 stale contract-blob metadata issue without modifying the original report.

CP75 tests:
- `archive/source/tools/core_sdk_explorer/test_ffieldclass_constructfn_ida_association_cp75.py`.
- Final commit `da433b12083798b19af7d4265b2fcf514446c69b`; Git blob `4c89be4c2be87ee24b0a5c963132b0e36f336bfa`.
- 12 tests passed: actual CP74 archived report integrity and matrix; candidate translation; missing/tampered report; exact function start and call site; existing-function interior vs exact start; no defined function; non-executable segment; byte mismatch; 16-byte segment boundary; instruction cap; no IDB mutation APIs.

CP75 preflight:
- Final run `51277008151`, workflow `CP75 IDA association preflight`, SUCCESS on Python 3.11.18.
- `py_compile=PASS`; CP75 self-test 5/5; unit/mock suite 12/12.
- The final run occurred after adding full report contents to the terminal log and best-effort archival of failure outputs.
- Preflight did not import/run a real IDA database and did not modify any database. It validates syntax, parser, target matrix, mock IDA function lookup, byte comparisons, bounded disassembly/call-site reporting and no-write constraints only.

Temporary workflow `.github/workflows/cp75-preflight.yml` is to be removed after preflight. CP75 remains prepared but **not yet run in the user's existing IDA database**. Do not mark +0x30 as ConstructFn solely from executable-segment membership/prologue bytes. Require exact 31/31 IDA byte matches and inspect the resulting function boundaries/call paths before promoting the semantic label. `CONSTRUCTFN_IDENTIFIED=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.


## CP75 IDAPython segment lookup compatibility failure and correction — 2026-12-23

First real IDA Pro 9.4 invocation:
- CP75 tag: `20261223_075145_63079`.
- Failure report path: `archive/reports/probes/SilverPalace_FFieldClass_ConstructFn_IDA_Association_CP75_FAILURE_20261223_075145_63079.txt`; Git blob `7b600e681adcc12705ddff7ee1ceb49e91c0584e`; SHA-256 `4b69a5e8bf67e3087125233caab2b41631254442722351d2731329bd24000753`.
- Terminal log path: `archive/reports/probes/SilverPalace_FFieldClass_ConstructFn_IDA_Association_CP75_FAILURE_Terminal_20261223_075145_63079.txt`; Git blob `04b0370fff8c45a00e6f6dd9ce9833b765a706b8`; SHA-256 `01ec679dc170fcb9aa0b68359881244fdbf70521b4bf9624ab21c260ad9b1d01`.
- Finalization receipt path: `archive/reports/probes/SilverPalace_FFieldClass_ConstructFn_IDA_Association_CP75_FAILURE_Finalization_20261223_075145_63079.txt`; Git blob `704e69fcb072a2822752128ec1632de7d461b430`.
- Root cause: `segment_info()` called `ida_segment.get_segm_by_ea(ea)`, which is not an available API symbol in the real IDA 9.4 module. The failure happened before any target segment/byte/function observations.
- Actual failure report confirms `IDB_MODIFIED=NO`, all write counters zero, no core/SQLite/live-process/debugger access and no game-memory write.

API correction contract:
- `archive/docs/CP75_IDA_SEGMENT_API_COMPATIBILITY_CORRECTION.md`, commit `1227a84cef0411c52c6bab10a8795f182561eb8f`, Git blob `168b7ae709578552433d73ea91a2328ebe3b555e`.
- Official Hex-Rays IDAPython API reference documents `ida_segment.getseg(ea) -> segment_t *` for obtaining the segment containing a linear address. The original `get_segm_by_ea` symbol was incorrect.
- The frozen CP75 input contract and original CP74 report were not modified.

Correction:
- CP75 consumer now calls `ida_segment.getseg(ea)`. Source commit `70344cdaab680f4f47d4760fe4dc484a35c61caa`, Git blob `ba3e16a7bf5dbb097987ece4609bcc478897d7f4`.
- CP75 test fake now exposes `getseg(ea)` and no longer exposes the nonexistent `get_segm_by_ea(ea)`. Test commit `2363dd94625527a188b6778cfe33fe604e38da4b`, Git blob `847361e901b696adf3eb237537f242c99987bdf8`.
- Readback confirmed the old symbol is absent from both updated files and the documented API name is present. No other code path, target matrix, IDA fingerprint, CP74 hash controls, segment/byte/function checks or no-write gates were intentionally changed.

Validation status after correction:
- `SOURCE_READBACK=PASS`; `TEST_READBACK=PASS`; `API_REFERENCE_CHECK=PASS`.
- `SYNTAX_TESTED=NOT_RUN_AFTER_CORRECTION`; `UNIT_TESTED=NOT_RUN_AFTER_CORRECTION`; the previous 12/12 preflight applies to the pre-fix source/mock only and must not be attributed to this corrected version.
- `INTEGRATION_TESTED=FAILED_BEFORE_TARGET_INSPECTION`; no target was inspected by the failed run.
- A fresh syntax/unit preflight is required before another IDA invocation. Then rerun CP75 read-only in the same existing IDA database and review its actual archived report.
- `CONSTRUCTFN_IDENTIFIED=NO`; `FPropertyLayoutValidated=NO`; `GETFIELDSIZE_IDENTIFIED=NO`; Stage 2 remains OPEN; Stage 3/UFunction remains BLOCKED.

Repository state after correction commits:
- HEAD `2363dd94625527a188b6778cfe33fe604e38da4b`.
- Root entries remain exactly `archive`, `j.txt`; recursive tree 699 entries, `truncated=false`.
- `j.txt` remains unchanged, Git blob `14e89f27bdb478bc3e0357b42366823d5b2cc785`.


## CP75 local preflight test bootstrap failure and correction — 2026-12-23

Second invocation attempt used the corrected CP75 consumer and updated unit-test file from `/tmp`, with `CP75_CP74_REPORT` explicitly set to the downloaded CP74 report. CP75's 5-case self-test passed. The unit-test module then failed during import, before unittest discovery:

- Error: `IndexError: 4` at `Path(__file__).resolve().parents[4]`.
- Cause: `os.environ.get("CP75_CP74_REPORT", expensive_default)` evaluates `expensive_default` before calling `get`, even when the environment override exists. Because the test file was intentionally downloaded to `/tmp`, it has fewer than five parents.
- This is a test bootstrap/path-resolution error, not a CP75 IDA-probe or CP74 input failure.

Correction:
- Updated `archive/source/tools/core_sdk_explorer/test_ffieldclass_constructfn_ida_association_cp75.py`.
- New source commit: `07aa38fe8df74ccac518022eb60fcafd4749da89`.
- New Git blob: `f61b0e98aa4f141cc94f3cd89a3d3d66444fc1fe`.
- `resolve_cp74_report_path()` now checks the explicit environment override first; only when absent does it try the in-repository path, and when the test file is outside the repository it falls back to the canonical CP74 report filename under `/tmp`.
- The CP75 consumer source and IDA behavior were not changed by this correction.

Validation:
- New test source readback confirms the eager-default expression is removed.
- Isolated regression checks for explicit environment override and `/tmp` fallback both passed in the Python runtime available in this assistant environment.
- Full `py_compile` and 12-test unittest suite have **not** been executed against the downloaded complete files in this environment; the earlier suite never reached test discovery. Do not mark the suite passed until the updated test file is run.
- CP75's own 5-case self-test passed in the user's Terminal before this test-import failure.
- No new IDA run has occurred; no target addresses have been checked.

Status:
- `SYNTAX_TESTED=NOT_VERIFIED_FOR_UPDATED_TEST_FILE`
- `UNIT_TESTED=NOT_RUN_AFTER_PATH_FIX`
- `INTEGRATION_TESTED=FAILED_DURING_TEST_MODULE_IMPORT; IDA_TARGET_INSPECTION_NOT_RUN`
- `CONSTRUCTFN_IDENTIFIED=NO`; `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.


## CP75 real IDA Pro 9.4 run completed — 2026-12-23

Actual run:
- CP75 tag: `20261223_080201_63079`.
- Report: `archive/reports/probes/SilverPalace_FFieldClass_ConstructFn_IDA_Association_CP75_20261223_080201_63079.txt`.
- Report commit: `8957746fd0a1e9a6a76c5b8787559b80fde27f0f`; blob `c9c6328064827cb86fdf4b1417df4eb665301ede`; 175,983 bytes; SHA-256 `7196c9b2812839a3a561945838170ebc75c7ee79bf4f0ecfe63be6bca2127514`.
- Terminal log: `archive/reports/probes/SilverPalace_FFieldClass_ConstructFn_IDA_Association_CP75_Terminal_20261223_080201_63079.txt`; commit `ae308bbf10a46571b764af5f2244890078dd0327`; blob `d8fbfd69aa1488e10c7d9f1ae07cdc83fdbae5a5`; 176,306 bytes; SHA-256 `7062556ec1c35d46dff482e497c1c8c66b01594183900028d379d76b2af2875f`.
- Finalization receipt: `archive/reports/probes/SilverPalace_FFieldClass_ConstructFn_IDA_Association_CP75_Finalization_20261223_080201_63079.txt`; blob `8609a4a24d9faef1a4de113cde41663ac853faf6`.
- Report and terminal log archive/readback status: `UPLOADED_AND_VERIFIED`; archive receipts include unchanged `j.txt` blob `14e89f27bdb478bc3e0357b42366823d5b2cc785`.

Input identity and address association:
- Active IDA input path, size 223,521,760 bytes, SHA-256 `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`, and imagebase `0x100000000` all matched the pinned executable identity.
- `TARGET_TRANSLATION_MATCHED=31/31`.
- `TARGET_BYTE_MATCHED=31/31`: each 16-byte IDA window exactly matched the corresponding CP74 report window.
- `TARGET_EXECUTABLE_SEGMENT=31/31`.
- `EXACT_FUNCTION_START=31`; `INSIDE_EXISTING_FUNCTION=0`; `NO_DEFINED_FUNCTION=0`.
- `FUNCTION_DISASSEMBLY_COMPLETE=31`; `FUNCTION_DISASSEMBLY_TRUNCATED=0`; no decode errors in any recorded body.
- Actual IDA names for FieldPathProperty and ArrayProperty were `FFieldPathProperty_CreateRegistrationDescriptor` at `0x1012DB9E4` and `FArrayProperty_CreateRegistrationDescriptor` at `0x10137B0E8`. Other targets retained their existing generic `sub_<EA>` names. The report shows a common call pattern across the family, including calls to `sub_100FEB818`, `sub_1012D9F9C` and `sub_1012DCEBC`, plus type-specific callees.
- These results establish all 31 candidate address associations and existing function-entry boundaries for this IDA input. They do **not** by themselves establish that the member at +0x30 is semantically `ConstructFn`; registration-descriptor function names/call paths require careful semantic interpretation. Do not rename or apply semantic labels.
- `CONSTRUCTFN_IDENTIFIED=NO`; `FPropertyLayoutValidated=NO`; `GETFIELDSIZE_IDENTIFIED=NO`; Stage 2 remains OPEN; Stage 3/UFunction remains BLOCKED.

Read-only boundary:
- `IDA_ACCESSED=YES`; `IDB_MODIFIED=NO`.
- All counters remain zero: renames, comments, patches, types, structures, segments, flags and functions created.
- No core, SQLite, live process, debugger or game-memory write access occurred.

## CP75 IDA-visible SystemExit(0) suppression — 2026-12-23

The successful IDA execution surfaced a Python `SystemExit: 0` traceback solely because the module entrypoint used `raise SystemExit(main())`. IDA's `IDAPython_ExecScript` displays the caught `SystemExit` object as a traceback even when the exit code is zero. This is noisy UI output, not a probe failure; the archived CP75 report above proves the run completed.

Correction to avoid this on future runs:
- CP75 source now ends with a plain `main()` call instead of `raise SystemExit(main())`; the IDA runner no longer receives the normal-exit exception.
- Added the missing `sys` import used by the failure-report path's stderr messages.
- Updated source commit: `e5abd7b56a6eeb6f22245050c1fe605811ed789e`; Git blob `c5c0678e7ef5c047515b1df559b2bb288455f7d9`.
- This is a source/UI cleanup only. It does not change the already completed CP75 observations or the IDB. Do not rerun CP75 merely to suppress the old benign message.


## CP76 incoming xref provenance probe prepared — 2026-12-23

Question and contract:
- CP76 follows CP75's verified 31 exact function-entry associations by enumerating incoming IDA xrefs to each target. CP75 alone recorded outgoing calls; it did not identify the storage/dispatch references that point at the 31 entries.
- Contract: `archive/docs/CP76_FFIELDCLASS_CONSTRUCTFN_INCOMING_XREF_CONTRACT.md`.
- Contract commit: `41aff8c898c60a60c78fbab714a2901dc891b9c8`; Git blob: `dec73db694ac7b4e6d4f0098fa0cd1114063418b`.
- The contract pins the actual CP75 report by byte count, SHA-256 and Git blob, and the active IDA binary by path, size, SHA-256 and imagebase.
- The xref producer API is grounded in the already executed CP71 code: `idautils.XrefsTo(ea, 0)`, `xref.frm`, `xref.type`, `idc.generate_disasm_line`, `ida_funcs.get_func`. CP71 successfully enumerated real IDA string xrefs. CP76 preserves raw numeric xref kinds plus `idautils.XrefTypeName` classification.
- Code, data and unknown xref types remain separate. The detailed-report limit is 64 xrefs per target, but totals by type count every API-returned xref. Non-executable source qwords are read only for emitted rows; pointer-match metrics explicitly state that capped scope. A data xref alone does not promote `+0x30 = ConstructFn`.

CP76 consumer:
- `archive/source/tools/core_sdk_explorer/ffieldclass_constructfn_incoming_xrefs_cp76.py`.
- Final source commit: `b292e83268212daa6d052e19b445db99cbb2e1bd`.
- Final Git blob: `09ded5c9c78e3fa0e6ad23aa4ca18df1572af76e`.
- It strictly parses the archived CP75 report, verifies size/SHA-256/Git blob, requires 31 exact byte-match/function-start rows and verifies the active IDA binary identity before querying xrefs.
- For each target it calls `XrefsTo` once; records returned/emitted/omitted counts, source location/segment/owning function, xref type and bounded source context. It optionally reads an 8-byte little-endian qword for emitted non-executable-segment source references only.
- It does not create IDB objects, rename, patch, comment, create xrefs, alter types, structures, functions, data items, flags or segments. It does not read core/SQLite or access a live process/debugger.
- Normal completion uses a plain `main()` call and prints only two compact summary lines in IDA; it does not raise `SystemExit` or dump the complete report into the IDA output pane. Full report/terminal log/receipt are clipboard/archive outputs.
- Failure handling also archives failure report, terminal log and receipt best-effort without propagating an exception into the IDA output pane.

Tests:
- `archive/source/tools/core_sdk_explorer/test_ffieldclass_constructfn_incoming_xrefs_cp76.py`.
- Commit: `2ddc2b743a5c218677c7e70dfd91181eaf128250`.
- Git blob: `3095133f01fe14afff0c69d4527bf4c0717d7336`.
- Final GitHub Actions preflight run: `51285140413`, conclusion SUCCESS, Python 3.13.
- `py_compile` passed for consumer and test source.
- 6/6 unit tests passed:
  1. actual archived CP75 report validates against pinned hashes and yields 31 targets;
  2. tampered CP75 report is rejected;
  3. Code/Data/Unknown xref type classification;
  4. all returned xrefs are counted even when details are capped at 64;
  5. executable-segment bytes are never misinterpreted as stored pointer qwords;
  6. a changed IDA function boundary aborts before calling XrefsTo.
- The test suite runs only in GitHub Actions; the user is not asked to run a test harness in IDA.

Temporary workflow cleanup:
- The temporary `.github/workflows/cp76-preflight.yml` workflow was removed after the final successful run.
- The final preflight commit was `c8ac36d47bc3f679426ccb943fff31f8e64279b0`; successful run `51285140413`.
- Workflow deletion commit: `cd613e981d7723f75bcec802739254e43b58f8d0`.

Status and next step:
- CP76 is `SYNTAX_TESTED=PASS`, `UNIT_TESTED=6/6 PASS`.
- `INTEGRATION_TESTED=NOT RUN`: the actual CP76 read-only incoming-xref probe has not yet been executed in the user's existing IDA database.
- The next operational step is one real CP76 run in the current IDA database, then review the archived incoming xrefs before deciding whether any static data references support a callback-pointer interpretation.
- Do not infer `ConstructFn` from xref presence alone. `CONSTRUCTFN_IDENTIFIED=NO`; `FPropertyLayoutValidated=NO`; `GETFIELDSIZE_IDENTIFIED=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.

Repository state at this worklog append:
- Previous verified head before this append: `cd613e981d7723f75bcec802739254e43b58f8d0`.
- Root entries exactly `archive`, `j.txt`; recursive tree 705 entries, `truncated=false`.
- `j.txt` remains unchanged, Git blob `14e89f27bdb478bc3e0357b42366823d5b2cc785`.


## CP76 real IDA incoming-xref run reviewed; CP77 callback-flow probe prepared — 2026-12-23

### CP76 actual integration result

User-provided CP76 finalization receipt and complete archived report were reviewed. The report's Git blob and byte count match the receipt.

- Actual tag: `20261223_082759_63079`; status `COMPLETE`.
- Report: `archive/reports/probes/SilverPalace_FFieldClass_ConstructFn_Incoming_Xrefs_CP76_20261223_082759_63079.txt`.
- Archive commit: `607c188aa20311252470dbb04df3f26cf8472c00`.
- Git blob: `f6c8aab19d44aa2d108fb96aafb7fe1aefb7ed75`.
- Bytes: `51,708`; SHA-256: `e2d2dad9ad6d028b18fd450ad87414fa4ca23ca61705dacc492c049d736dcfef`.
- Terminal log archive commit: `53a90652c91b3a1e6d429967ffa06b217dc58d5b`; Git blob `f0acdb20d1a233213bb7d90bcc3d660f23d34379`; bytes 52,029; SHA-256 `192fa5bb48beadd41d4e50254dd12ca94a74685113b1206776c72a21a575a8a1`.
- Input executable identity matched CP75: 223,521,760 bytes; SHA-256 `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`; imagebase `0x100000000`.
- 31/31 targets had xrefs; 39 total: 37 `Data_Offset`, 2 `Code_Near_Call`, 0 unknown; 0 omitted rows; 38 unique owner functions.
- Crucial interpretation after reading every xref block: all 37 `Data_Offset` sources are inside executable `__text`, and every source instruction is `ADRL X5, target`. These are code references to callback-like addresses loaded into X5, not qword cells in a non-executable data segment. The CP76 qword read correctly did not apply to executable sources.
- The 37 ADRL X5 sites divide into 25 small registration wrappers whose terminal branch is `B FProperty_RegisterTypeDescriptor` or `B j_FProperty_RegisterTypeDescriptor`, and 12 distinct static-initialization wrapper functions whose bodies call `sub_107C07528`, `sub_107C0738C`, `sub_107C07530`, `sub_107C07514` and `___cxa_atexit`.
- The two direct calls originate in `sub_101346B2C`: `Int64Property` target `0x1013B5068` and `SetProperty` target `0x1013C20A8`. These remain a separate path from the 37 ADRL X5 references.
- All targets had zero omitted xrefs; report final summary shows 0 enumeration errors.
- IDB unchanged; all mutation counters zero; no core, SQLite, live process, debugger or Frida access.
- State remains `CONSTRUCTFN_IDENTIFIED=NO`, `FPropertyLayoutValidated=NO`, Stage 2 OPEN, Stage 3/UFunction BLOCKED.

### CP77 contract-first preparation

Question: trace the code that loads the 31 target function addresses into X5 and determine what the common registration helper does with the callback. Keep registration wrappers, static-init wrappers and direct calls distinct. This is helper-flow reconnaissance only; it must not assign a semantic name to descriptor +0x30.

Contract:
- `archive/docs/CP77_FFIELDCLASS_REGISTRATION_CALLBACK_FLOW_CONTRACT.md`.
- Commit: `e05b5f6e6c74c7d4a1c2c0c5a11c4ca7883c9cf4`.
- Git blob: `e95530a9525d44be1b0892f76ba5c19810f9b863`.
- Contract pins the exact CP75 and CP76 reports by bytes, SHA-256 and Git blob and the exact active IDA executable identity.
- It establishes expected xref groups 25/12/2 and demands live xref/source operand checks, complete owner-function bodies, registration tail target resolution, helper body/X5/W5/store inspection, helper incoming xrefs, and decompilation when Hex-Rays is available.
- It explicitly forbids promotion of `+0x30` from callback passing alone.

Consumer:
- `archive/source/tools/core_sdk_explorer/ffieldclass_registration_callback_flow_cp77.py`.
- Initial source commit `eec5a97c23301ae5c108136c11dad49965d9ed43`; corrected source commit `dc1f37aee65e8e5682132422f7bf45e61961a000`.
- Final Git blob: `7f2b81888f31db8f40ef8596889c75b33fe1e3ca`.
- The static-init path collects direct calls throughout the owner function, both before and after the ADRL callback load.
- Consumer validates both archived report hashes and parses exact CP75/CP76 producer format; it re-verifies 39 live xrefs and actual ADRL/BL operands in IDA, verifies owner-function bounds, decodes full owner functions, resolves registration tail branches and dumps unique helpers' disassembly, X5/W5 uses, stores, incoming xrefs and Hex-Rays pseudocode where available.
- The probe is read-only. It uses no core, SQLite, live process, debugger, Frida or game memory. The entrypoint calls plain `main()`; it does not raise `SystemExit` or dump full report into IDA output. It leaves `CONSTRUCTFN_IDENTIFIED=NO` and `FPropertyLayoutValidated=NO`.

Focused tests:
- `archive/source/tools/core_sdk_explorer/test_ffieldclass_registration_callback_flow_cp77.py`.
- Commit: `a3c9a3cb9796b480d14ec69ce280f82e7078e2ad`.
- Final Git blob: `b843c0f282dbb76b4f8a4786737619aecf3c2ce8`.
- Tests use the actual archived CP75/CP76 reports and validate pinned hashes, 31 targets, 39 xrefs, 25/12/2 grouping, all 37 executable ADRL X5 sources, the two direct calls, the named CP75 creator targets, a negative classifier case, and tampered-report rejection.
- Temporary GitHub Actions run `51288394085` completed SUCCESS on Python 3.11.18. Both `py_compile` steps passed; 7/7 producer-backed unit tests passed.
- Temporary `.github/workflows/cp77-preflight.yml` was removed after success. Workflow deletion commit: `11fc1a7aa9d9455dc47d03a6feb30f980da89b67`.

### CP77 status and next action

- `SYNTAX_TESTED=PASS`.
- `UNIT_TESTED=7/7 PASS` against actual archived producer reports.
- `INTEGRATION_TESTED=NOT RUN`: CP77 has not yet been executed in the user's existing IDA database. Unit/preflight success does not claim IDA integration.
- Next step: one actual CP77 read-only run in the existing SilverPalaceClient IDA database, then review the archived report for the resolved registration helper, callback argument flow, helper bodies, and any incomplete function decodes.
- Do not infer the meaning of +0x30 unless the code shows how the callback is consumed and independent structure/layout evidence supports that member role.
- `CONSTRUCTFN_IDENTIFIED=NO`; `GETFIELDSIZE_IDENTIFIED=NO`; `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.

Repository state at this CP77 preparation append:
- The temporary CP77 preflight workflow has been deleted.
- Root entries must remain exactly `archive`, `j.txt`; `j.txt` blob remains `14e89f27bdb478bc3e0357b42366823d5b2cc785`; recursive tree must remain `truncated=false`.



## CP77 first IDA execution failed during report assembly; collector revised — 2026-12-23

### Actual user-run result

- Run tag: `20261223_084035_63079`.
- User's IDA output: `CP77 failed: KeyError: 'targets'; report=UPLOADED_AND_VERIFIED log=UPLOADED_AND_VERIFIED`.
- Archived failure report: `archive/reports/probes/SilverPalace_FFieldClass_Registration_Callback_Flow_CP77_20261223_084035_63079.txt`; Git blob `5b0d811c9b2220b6d08de57145453c007e21270f`; 383 bytes.
- Archived terminal log: `archive/reports/probes/SilverPalace_FFieldClass_Registration_Callback_Flow_CP77_Terminal_20261223_084035_63079.txt`; Git blob `038630b47b7c9a0bc198525a0cd30628f3a78dc5`; 33 bytes.
- Archived finalization receipt: `archive/reports/probes/SilverPalace_FFieldClass_Registration_Callback_Flow_CP77_Finalization_20261223_084035_63079.txt`; it verifies report/log uploads and preserves the CP76 `j.txt` blob invariant.

### Confirmed failure mechanism

- The parser returned two separate dictionaries: CP76 provenance (`path`, `bytes`, `sha256`, `git_blob`) and parsed CP76 counts (`targets`, `xrefs`, `groups`, etc.).
- `build_report()` required fields from both dictionaries, but the caller passed only the provenance dictionary. Report formatting therefore raised `KeyError: 'targets'`.
- This exception occurred after live xref verification, owner-function disassembly and candidate-target analysis had run, but before the full report was written. Those in-memory findings were not archived and must not be treated as available evidence. The three archived CP77 files above contain only the failure record; there is no complete CP77 analysis report from this run.

### Revised CP77 scope and output discipline

- Existing consumer path retained: `archive/source/tools/core_sdk_explorer/ffieldclass_registration_callback_flow_cp77.py`.
- Final revised source commit: `1dc4cd6ef72c053c1ab2272a3d11a1ad6c07b84d`.
- Final source Git blob: `a1d40c03b3be29549e2be86638d2eff880a65bc5`.
- Report metadata now combines the pinned CP76 provenance dictionary with its parsed counters before report construction.
- The collector no longer chooses the last `B` instruction after an `ADRL X5` as a presumed helper. It records every direct `B`, `BL`, conditional `B.*`, `CBZ`, `CBNZ`, `TBZ` and `TBNZ` destination after each ADRL X5 reference, preserving source address, target address, instruction text, and owner-function-relative relation. Register-indirect `BR`/`BLR` remain in the full disassembly without invented destinations.
- Each unique destination receives read-only segment and IDA function-boundary/name information. This pass does not select or decompile helper bodies; the candidate list must be reviewed from the actual report before the next targeted investigation.
- If a pinned CP75/CP76 local `/tmp` copy is absent, the consumer streams that exact archived report from GitHub into memory and still verifies its byte count, SHA-256 and Git blob. It does not create local replacement copies.
- A successful run now creates one local full-report file, copies it to the clipboard and archives that one report. It does not create a terminal-log file, finalization receipt, JSON upload-body files or a `cp77_archive_*` directory. The GitHub request body is streamed through `gh api --input -`.
- The CP77-specific parser-only test module was removed: it did not cover IDA-side collection and is not used as evidence for this probe.
- Updated contract: `archive/docs/CP77_FFIELDCLASS_REGISTRATION_CALLBACK_FLOW_CONTRACT.md`, final commit `e77150cebcfb833d45fef3d456a06f105defea33`, blob `13f0ac124c430a3792fae2730502652e16b343ef`.
- Test-module deletion commit: `61d01cdcc6621421f593c731923c6cd0c4669a0d`.

### Current research state

- No complete CP77 function-flow report exists yet. The corrected collector has not been run in IDA.
- CP75 and CP76 reports remain the authoritative inputs and are already archived in the repository; local copies in `/tmp` are conveniences, not the only copies.
- `CONSTRUCTFN_IDENTIFIED=NO`; `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.
- Next action: one corrected CP77 run in the existing IDA database, then inspect its one archived full report before deciding which destination functions warrant a separate probe.

## CP78 real IDA consumption report reviewed; CP79 read-side consumer probe prepared — 2026-12-23

### CP78 actual run

- User confirmed CP78 ran successfully; the archived report is archive/reports/probes/SilverPalace_FFieldClass_Register_Descriptor_Consumption_CP78_20261223_091657_63079.txt.
- Archive commit: 01478f5043d3072fc847d1101c0075e853ddf0c8; Git blob: d0db07eb2b4f04eae493aa9461813462450b3acc; size: 29,643 bytes.
- Producer source: archive/source/tools/core_sdk_explorer/ffieldclass_register_descriptor_consumption_cp78.py; final source blob 1d79025e278474d8aa92231e76ac949eb910c899.
- Input executable identity matched the prior runs: 223,521,760 bytes; SHA-256 978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b; imagebase 0x100000000.
- CP78 status COMPLETE; 7 CP77 transfer targets and 2 CP77 direct-call targets inspected; 9 functions total; both direct-call sites verified; no IDB mutations.

### Confirmed write-side result

- In FProperty_RegisterTypeDescriptor at 0x1012D9708, the live instruction at 0x1012D972C is STR X5, [X0,#0x30].
- The decompiler expresses the same operation as *(_QWORD *)(a1 + 48) = a6. The function retains X0 as the record base; therefore the sixth argument X5 is stored at offset +0x30 from that record base.
- The same routine initializes fields at offsets +0x00, +0x08, +0x10, +0x18, +0x20, +0x28, +0x30, and +0x38, then appends the record through qword_10D21A500 and passes it into a routine using qword_10D21A840.
- CP78 also resolves the CP77 thunks: 0x107C07514 -> 0x1013ED0C4, 0x107C07524 -> 0x1013ED158, 0x107C0752C -> 0x1013ED168, and 0x107C07530 -> 0x1013ED170. Only the thunk bodies were inspected; the underlying destinations remain unexplored.
- The two direct-call targets remain separate: Int64Property at 0x1013B5068 and SetProperty at 0x1013C20A8. Their constructor-like bodies were inspected, but their semantics are not being promoted from their CP75 labels.

### Interpretation boundary

- Confirmed: a callback value supplied in X5 is written to offset +0x30 of the record passed in X0 to FProperty_RegisterTypeDescriptor.
- Not yet confirmed: that this registration record is the exact FFieldClass object represented by the CP74/CP75 targets, or that its member's semantic name is ConstructFn.
- Keep CONSTRUCTFN_IDENTIFIED=NO, FPropertyLayoutValidated=NO, Stage 2 OPEN, and Stage 3/UFunction BLOCKED pending read-side evidence and object-identity confirmation.

### CP79 next probe

- Contract: archive/docs/CP79_REGISTRATION_DESCRIPTOR_CALLBACK_CONSUMPTION_CONTRACT.md; blob 0f50c56c0576ee65630b07ce172d0caa535cb003.
- Source: archive/source/tools/core_sdk_explorer/ffieldclass_descriptor_callback_consumers_cp79.py; final source blob a083f16d9bf1db2223b100105deffa6b91fc2247; source commit a3661d1ccae6a1f568a1133b1a6999a34a1138f0.
- CP79 is read-only reconnaissance from the single pinned CP78 report. It verifies the exact live ADRL anchors for qword_10D21A508 at 0x1012D975C, qword_10D21A500 at 0x1012D977C, and qword_10D21A840 at 0x1012D97B0, then enumerates their xrefs and owner-function bodies.
- It records all visible memory operands using offset +0x30 and all BR/BLR sites. Co-occurrence in one function is not treated as proof that the loaded value is passed to the indirect call.
- No tests or GitHub Actions workflow were added. The user-side run is intended to create one CP79 report only; no terminal log, receipt, JSON, or temporary directory is created. If the pinned CP78 /tmp copy is absent, its GitHub copy is streamed into memory.
- CP79 has not yet been run in IDA.

### Repository state at this append

- Root entries remain SilverPalace_FFieldClass_Registration_Callback_Flow_CP77_20261223_090620_63079.txt, archive, and j.txt. The root CP77 report is a byte-identical duplicate of its archived copy and is left untouched.
- j.txt remains blob 14e89f27bdb478bc3e0357b42366823d5b2cc785.
- Recursive tree: 719 entries, truncated=false.

## CP79 read-side dispatch confirmed; ConstructFn allocation bounds recovered from saved CP75 code — 2026-12-23

This closes the narrow CP77–CP79 callback-tracing branch. No new IDA run was needed for the allocation-size reconciliation below; it was derived from the already archived CP73/CP75/CP70 reports.

### 1. FFieldClass +0x30 dispatch chain

- CP73 report: archive/reports/probes/SilverPalace_FFieldClass_Descriptor_Tail_CP73_20261223_054153_20021.txt; blob 8ea8d4d03e4c699c5585de1309adf7d4dd92e1ec. It contains 31 named class descriptors and 31 non-null +0x30 code pointers.
- CP75 report: archive/reports/probes/SilverPalace_FFieldClass_ConstructFn_IDA_Association_CP75_20261223_080201_63079.txt; blob c9c6328064827cb86fdf4b1417df4eb665301ede. The 31 CP73 +0x30 runtime values match the 31 CP75 runtime_va targets exactly, class by class. CP75 verified all 31 as exact function starts with byte matches and complete, non-truncated bodies.
- CP77 report: archive/reports/probes/SilverPalace_FFieldClass_Registration_Callback_Flow_CP77_20261223_090620_63079.txt; blob c628dec75007983065035ddc8c4024a05e53d310. Its 39 live xrefs cover all 31 targets; the target EAs match CP75's 31 IDA EAs exactly.
- CP78 report: archive/reports/probes/SilverPalace_FFieldClass_Register_Descriptor_Consumption_CP78_20261223_091657_63079.txt; blob d0db07eb2b4f04eae493aa9461813462450b3acc. At 0x1012D972C, FProperty_RegisterTypeDescriptor executes STR X5,[X0,#0x30]. The function also inserts the record pointer into the registry array qword_10D21A500 and the name lookup structure qword_10D21A840.
- CP79 actual report: archive/reports/probes/SilverPalace_FFieldClass_Descriptor_Callback_Consumers_CP79_20261223_092650_63079.txt; blob a280c7c8ffb9d2ac1383a63e43402253f9169bf4; CP79_STATUS=COMPLETE. Both lookup paths resolve an entry in qword_10D21A840 (24-byte entries: name key at +0x00, descriptor pointer at +0x08), load the descriptor's +0x30 pointer, move call arguments into X0-X2, and branch through X3:
  - sub_1012D9524: LDR X8,[X9,#8] at 0x1012D95D8, LDR X3,[X8,#0x30] at 0x1012D95E0, BR X3 at 0x1012D95FC.
  - sub_1012DA5A0: resolves the same descriptor pointer from the hash entry, LDR X3,[X8,#0x30] at 0x1012DA660, BR X3 at 0x1012DA67C.
- This identifies the FFieldClass descriptor registry and its +0x30 callback/ConstructFn behavior from the target's write path, lookup path, indirect dispatch, and exact 31/31 pointer-set match. This is target-behavior evidence; it does not claim that a public upstream source snapshot is the exact shipping source revision.
- Set CONSTRUCTFN_IDENTIFIED=YES and FIELDCLASS_REGISTRY_IDENTIFIED=YES. Do not continue tracing the 31 callback addresses one by one.

### 2. Concrete per-class allocation-size arguments already present in CP75

Offline parsing of the 31 complete CP75 callback bodies found that every target calls the same allocation helper sub_100FEB818 exactly once. Immediately before each call, W0 receives one class-specific immediate size and W1 is zero. The returned pointer is then initialized as the corresponding concrete property object (including its class vtable and base/subclass members). No callback body was truncated.

| Requested size | Property classes | Count |
|---:|---|---:|
| 0x70 | NameProperty, Int8Property, Int16Property, IntProperty, Int64Property, UInt16Property, UInt32Property, UInt64Property, FloatProperty, DoubleProperty, StrProperty, TextProperty | 12 |
| 0x78 | FieldPathProperty, BoolProperty, ByteProperty, DelegateProperty, InterfaceProperty, LazyObjectProperty, MulticastInlineDelegateProperty, MulticastSparseDelegateProperty, ObjectProperty, OptionalProperty, SoftObjectProperty, StructProperty, WeakObjectProperty | 13 |
| 0x80 | EnumProperty, ArrayProperty, ClassProperty, SoftClassProperty | 4 |
| 0x90 | SetProperty | 1 |
| 0xA0 | MapProperty | 1 |

The known payload extents independently agree with these sizes: FProperty common header ends at +0x70; Array/Enum/Class/SoftClass known fields reach +0x80; SetProperty's final known tail reaches +0x90; MapProperty's final known tail reaches +0xA0. This is stronger than treating +0x160 property value width as object size; those are separate measurements.

Status: ALLOCATION_SIZE_IDENTIFIED=YES for the 31 registered property classes by their complete ConstructFn allocation paths. GETFIELDSIZE_IDENTIFIED remains NO: the specific virtual method named GetFieldSize has not been identified, and its absence does not erase the concrete constructor allocation evidence.

### 3. CP70 opaque tail rows now fall outside the concrete object extents

CP70 report: archive/reports/probes/SilverPalace_FProperty_Opaque_Tail_CP70_20261222_161859_525.txt; blob 3f64797bc13608381805f49e101e43d7c1fabc88. Its 18 unresolved class/slot groups total 924 canonical nonzero rows. Comparing each slot offset with the CP75 allocation size for that class shows that all 18 groups begin exactly at or beyond the allocation boundary:

- BoolProperty size 0x78; residual +0x78/+0x80.
- ByteProperty size 0x78; residual +0x78/+0x80.
- EnumProperty size 0x80; residual +0x80/+0x88.
- FloatProperty size 0x70; residual +0x70/+0x78.
- IntProperty size 0x70; residual +0x70/+0x78.
- NameProperty size 0x70; residual +0x70/+0x78.
- ObjectProperty size 0x78; residual +0x78/+0x80.
- StructProperty size 0x78; residual +0x78/+0x80.
- TextProperty size 0x70; residual +0x70/+0x78.

These 924 values are therefore outside the corresponding allocated FProperty object, not unresolved in-object subclass members. Keep their raw values in the source evidence, but remove them from the in-object member-candidate set. No further pointer-type/identity scan of these 18 slots is warranted.

### 4. Stage-2 direction after CP79

- The callback-specific IDA branch CP77–CP79 is complete. Do not build another per-address callback probe.
- Reconcile the 31-class allocation-size table with the existing CP37/CP38 canonical and nested FField populations and the CP68 common/subclass matrix. Preserve exact sizes and unknown field meanings separately.
- Remaining Stage-2 issues are the generic common-header meanings (+0x34 and +0x40 are zero; ArrayDim/RepIndex hypotheses were falsified; +0x44 Offset_Internal remains a strongly supported candidate), the 22 Parm+ConstParm+ReferenceParm rows without OutParm, and member-name promotion boundaries for Bool/Byte/Struct/FieldPath payloads.
- Next work should update the existing offline FField/FProperty layout/export model using these already archived results, not collect more individual function addresses. No additional IDA handoff is needed for the callback branch.
- Keep FPropertyLayoutValidated=NO until the integrated schema and remaining common-header contracts are reconciled. Stage 2 stays OPEN; Stage 3/UFunction stays BLOCKED.
