#!/usr/bin/env python3
import gzip
import hashlib
import json
import sys
import time
import traceback
from collections import Counter, defaultdict
from pathlib import Path

INPUT = Path('/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz')
OUTPUT = Path('/tmp/SilverPalace_UObject_Outer_Analysis_20261220.txt')
EXPECTED_SIZE = 61_276_873
EXPECTED_SHA256 = 'ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672'
EXPECTED_RECORDS = 379_591
EXPECTED_OBJECTS = 375_561
MAX_CHAIN_DEPTH = 256
MAX_TOP = 250
MAX_META_PER_CLASS = 1200
STRUCTURAL_TYPES = {
    'Class', 'ScriptStruct', 'Function', 'Enum', 'Package', 'MetaData',
    'BlueprintGeneratedClass', 'WidgetBlueprintGeneratedClass',
    'AnimBlueprintGeneratedClass', 'DynamicClass', 'UserDefinedStruct',
    'UserDefinedEnum',
}


def fail(message):
    raise RuntimeError(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def object_label(node):
    name = node['name'] or '<unnamed>'
    return f"{name} [idx={node['index']}]"


def resolve_outer_chain(start_va, nodes):
    chain = []
    seen = set()
    current = start_va
    terminal = 'UNKNOWN'
    terminal_address = None

    while current and current != '0x0':
        if current in seen:
            terminal = 'CYCLE'
            terminal_address = current
            break
        if current not in nodes:
            terminal = 'OUTER_NOT_IN_REGISTRY'
            terminal_address = current
            break
        if len(chain) >= MAX_CHAIN_DEPTH:
            terminal = 'DEPTH_LIMIT'
            terminal_address = current
            break

        seen.add(current)
        chain.append(current)
        parent = nodes[current]['outer_va']
        if not parent or parent == '0x0':
            terminal = 'ROOT'
            break
        current = parent

    labels = [object_label(nodes[address]) for address in reversed(chain)]
    if terminal == 'OUTER_NOT_IN_REGISTRY':
        labels.insert(0, f'<UNRESOLVED {terminal_address}>')
    elif terminal in {'CYCLE', 'DEPTH_LIMIT'}:
        labels.insert(0, f'<{terminal} {terminal_address}>')
    return terminal, ' / '.join(labels), len(chain), terminal_address


def fmt_count_table(title, counter, limit=MAX_TOP):
    lines = ['', title, '-' * len(title)]
    for key, count in counter.most_common(limit):
        lines.append(f'{count:>8}  {key}')
    if len(counter) > limit:
        lines.append(f'... {len(counter) - limit} additional keys omitted')
    return lines


def analyse():
    started = time.perf_counter()
    if not INPUT.is_file():
        fail(f'Input gzip not found: {INPUT}')
    size = INPUT.stat().st_size
    if size != EXPECTED_SIZE:
        fail(f'Input size mismatch: expected={EXPECTED_SIZE}, actual={size}')
    digest = sha256_file(INPUT)
    if digest != EXPECTED_SHA256:
        fail(f'Input SHA256 mismatch: expected={EXPECTED_SHA256}, actual={digest}')

    records = 0
    row_statuses = Counter()
    nulls_by_chunk = Counter()
    objects = {}
    duplicate_addresses = []
    object_names = Counter()
    class_names = Counter()
    immediate_pairs = Counter()
    parent_names = Counter()
    parent_classes = Counter()
    roots_by_class = Counter()
    roots = []
    structural_by_class = defaultdict(list)
    classes_with_missing_name = 0
    classes_with_missing_parent = 0
    objects_with_outer = 0
    objects_outer_in_registry = 0
    objects_outer_missing = 0
    objects_outer_null = 0
    malformed_rows = 0
    max_index = -1

    with gzip.open(INPUT, 'rt', encoding='utf-8', newline='') as handle:
        for expected_index, line in enumerate(handle):
            if not line.endswith('\n'):
                fail(f'JSONL line {expected_index} lacks newline terminator')
            row = json.loads(line)
            if row.get('record_type') != 'uobject_registry_entry':
                fail(f'Unexpected record_type at line {expected_index}')
            index = row.get('registry_index')
            if index != expected_index:
                fail(f'Index/order mismatch at line {expected_index}: {index!r}')
            records += 1
            max_index = index
            status = row.get('row_status', 'MISSING_STATUS')
            row_statuses[status] += 1
            if status == 'NULL_ITEM':
                nulls_by_chunk[row.get('chunk_index', -1)] += 1
                continue

            obj = row.get('object')
            cls = row.get('class')
            if not isinstance(obj, dict) or not isinstance(cls, dict):
                malformed_rows += 1
                continue

            object_va = row.get('object_va')
            object_name = (obj.get('name') or {}).get('base_name')
            object_name_status = (obj.get('name') or {}).get('decode_status')
            class_name = (cls.get('class_name') or {}).get('base_name')
            class_name_status = (cls.get('class_name') or {}).get('decode_status')
            class_va = cls.get('class_va')
            outer_va = row.get('outer_va') or '0x0'
            outer_status = row.get('outer_pointer_status') or 'UNKNOWN'

            if object_name_status != 'OK' or object_name is None:
                object_name = '<NAME_DECODE_FAILED>'
            if class_name_status != 'OK' or class_name is None:
                class_name = '<CLASS_NAME_DECODE_FAILED>'
                classes_with_missing_name += 1

            node = {
                'index': index,
                'va': object_va,
                'name': object_name,
                'class_name': class_name,
                'class_va': class_va,
                'outer_va': outer_va,
                'outer_status': outer_status,
                'internal_index_match': obj.get('internal_index_match'),
                'class_registry_match': cls.get('class_registry_match'),
            }
            if object_va in objects:
                duplicate_addresses.append((object_va, objects[object_va]['index'], index))
            else:
                objects[object_va] = node

            object_names[object_name] += 1
            class_names[class_name] += 1
            if outer_va == '0x0':
                objects_outer_null += 1
                roots_by_class[class_name] += 1
                if len(roots) < 5000:
                    roots.append(node)
            else:
                objects_with_outer += 1

            if class_name in STRUCTURAL_TYPES or class_name.endswith('Class') or 'Function' in class_name or 'Struct' in class_name or 'Enum' in class_name:
                if len(structural_by_class[class_name]) < MAX_META_PER_CLASS:
                    structural_by_class[class_name].append(node)

    if records != EXPECTED_RECORDS:
        fail(f'Record count mismatch: read={records} expected={EXPECTED_RECORDS}')
    if max_index != EXPECTED_RECORDS - 1:
        fail(f'Maximum index mismatch: {max_index}')
    if len(objects) != EXPECTED_OBJECTS:
        fail(f'Object count mismatch: unique objects={len(objects)} expected={EXPECTED_OBJECTS}')
    if duplicate_addresses:
        fail(f'Duplicate object registry addresses detected: {len(duplicate_addresses)}')

    for node in objects.values():
        parent_va = node['outer_va']
        if parent_va == '0x0':
            continue
        parent = objects.get(parent_va)
        if parent is None:
            objects_outer_missing += 1
            parent_names[f'<NOT_IN_REGISTRY> {parent_va}'] += 1
            classes_with_missing_parent += 1
            immediate_pairs[(node['class_name'], '<NOT_IN_REGISTRY>')] += 1
        else:
            objects_outer_in_registry += 1
            parent_names[parent['name']] += 1
            parent_classes[parent['class_name']] += 1
            immediate_pairs[(node['class_name'], parent['class_name'])] += 1

    path_examples = defaultdict(list)
    chain_statuses = Counter()
    max_depth = 0
    for node in objects.values():
        terminal, path, depth, terminal_address = resolve_outer_chain(node['va'], objects)
        chain_statuses[terminal] += 1
        max_depth = max(max_depth, depth)
        if node['class_name'] in STRUCTURAL_TYPES or node['class_name'].endswith('Class') or 'Function' in node['class_name'] or 'Struct' in node['class_name'] or 'Enum' in node['class_name']:
            bucket = path_examples[node['class_name']]
            if len(bucket) < MAX_META_PER_CLASS:
                bucket.append((node['index'], node['va'], node['name'], path, terminal, depth))

    lines = [
        'SILVER PALACE UObject OUTER HIERARCHY ANALYSIS',
        '==============================================',
        f'Input={INPUT}',
        f'InputBytes={size}',
        f'InputSHA256={digest}',
        f'JSONLRecords={records}',
        f'MaxRegistryIndex={max_index}',
        f'UniqueObjectAddresses={len(objects)}',
        f'DuplicateObjectAddresses={len(duplicate_addresses)}',
        f'MalformedRows={malformed_rows}',
        f'RowsWithClassNameDecodeFailure={classes_with_missing_name}',
        f'RowsWithOuterMissingFromRegistry={classes_with_missing_parent}',
        f'ObjectsWithNullOuter={objects_outer_null}',
        f'ObjectsWithNonNullOuter={objects_with_outer}',
        f'NonNullOuterResolvedToRegistry={objects_outer_in_registry}',
        f'NonNullOuterNotInRegistry={objects_outer_missing}',
        f'MaxOuterChainDepth={max_depth}',
        '',
        'ROW STATUS COUNTS',
        '-----------------',
    ]
    for key, count in sorted(row_statuses.items()):
        lines.append(f'{key}={count}')
    lines.extend(['', 'NULL SLOTS BY CHUNK', '-------------------'])
    for chunk, count in sorted(nulls_by_chunk.items()):
        lines.append(f'chunk_{chunk}={count}')
    lines.extend(fmt_count_table('OBJECT CLASS COUNTS', class_names, 400))
    lines.extend(fmt_count_table('ROOT OBJECT COUNTS BY CLASS (OUTER NULL)', roots_by_class, 250))
    lines.extend(fmt_count_table('MOST COMMON PARENT CLASS NAMES', parent_classes, 250))
    lines.extend(fmt_count_table('MOST COMMON PARENT OBJECT NAMES', parent_names, 250))

    pair_counter = Counter({f'{child} -> {parent}': count for (child, parent), count in immediate_pairs.items()})
    lines.extend(fmt_count_table('MOST COMMON CHILD CLASS -> PARENT CLASS OUTER EDGES', pair_counter, 400))

    lines.extend(['', 'STRUCTURAL OBJECT CANDIDATES', '----------------------------'])
    for class_name in sorted(structural_by_class):
        bucket = path_examples.get(class_name, [])
        lines.extend([
            '',
            f'[{class_name}] total_class_instances={class_names[class_name]} listed={len(bucket)}',
        ])
        for index, va, name, path, terminal, depth in bucket:
            lines.append(
                f'idx={index} va={va} name={name!r} depth={depth} '
                f'chain_status={terminal} outer_path={path}'
            )

    lines.extend(['', 'ROOT OBJECT SAMPLES', '-------------------'])
    for node in roots[:250]:
        lines.append(
            f"idx={node['index']} va={node['va']} class={node['class_name']} name={node['name']!r}"
        )

    lines.extend(['', 'OUTER CHAIN TERMINAL STATUSES', '-----------------------------'])
    for key, count in sorted(chain_statuses.items()):
        lines.append(f'{key}={count}')

    lines.extend([
        '',
        'OUTER CHAIN TERMINAL STATUSES',
        '-----------------------------',
    ])
    for key, count in sorted(chain_statuses.items()):
        lines.append(f'{key}={count}')

    lines.extend([
        '',
        'INTERPRETATION LIMITS',
        '---------------------',
        'Object names are base FNameEntry strings only; FName word 1 remains uninterpreted.',
        'Outer paths are reconstructed only by exact pointer equality against the UObject registry.',
        'No UClass superclass or UStruct/FField property layout is inferred from this report.',
        'All registry rows and hierarchy links must be inspected before promoting structural conclusions.',
        '',
        f'ElapsedSeconds={time.perf_counter() - started:.3f}',
    ])

    if OUTPUT.exists():
        fail(f'Refusing to overwrite existing output: {OUTPUT}')
    OUTPUT.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines[:90]))
    print(f'REPORT_PATH={OUTPUT}')
    print(f'REPORT_BYTES={OUTPUT.stat().st_size}')


def self_test():
    nodes = {
        '0x1': {'index': 1, 'name': 'PackageA', 'outer_va': '0x0'},
        '0x2': {'index': 2, 'name': 'Widget', 'outer_va': '0x1'},
        '0x3': {'index': 3, 'name': 'FunctionX', 'outer_va': '0x2'},
        '0x4': {'index': 4, 'name': 'Orphan', 'outer_va': '0x999'},
        '0x5': {'index': 5, 'name': 'CycleA', 'outer_va': '0x6'},
        '0x6': {'index': 6, 'name': 'CycleB', 'outer_va': '0x5'},
    }
    terminal, path, depth, _ = resolve_outer_chain('0x3', nodes)
    if terminal != 'ROOT' or depth != 3 or 'PackageA' not in path or 'FunctionX' not in path:
        fail(f'Root path self-test failed: {terminal}, {path}, {depth}')
    terminal, path, depth, _ = resolve_outer_chain('0x4', nodes)
    if terminal != 'OUTER_NOT_IN_REGISTRY' or 'Orphan' not in path:
        fail(f'Unresolved path self-test failed: {terminal}, {path}')
    terminal, path, depth, _ = resolve_outer_chain('0x5', nodes)
    if terminal != 'CYCLE':
        fail(f'Cycle self-test failed: {terminal}, {path}')
    print('SELF_TEST=PASS')
    print('ROOT_CHAIN=PASS')
    print('UNRESOLVED_OUTER=PASS')
    print('CYCLE_DETECTION=PASS')


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--self-test':
        self_test()
    else:
        try:
            analyse()
        except Exception as exc:
            print(f'ANALYSIS_STATUS=FAILED: {type(exc).__name__}: {exc}', file=sys.stderr)
            print(traceback.format_exc(), file=sys.stderr)
            raise SystemExit(1)
