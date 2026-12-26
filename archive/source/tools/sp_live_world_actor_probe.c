#include <errno.h>
#include <inttypes.h>
#include <mach/mach.h>
#include <mach/mach_vm.h>
#include <mach/task_info.h>
#include <mach-o/loader.h>
#include <mach-o/dyld_images.h>
#include <math.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define IDA_GAMEENGINE_SLOT 0x10D57B620ULL
#define IDA_FNAME_REGISTRY 0x10D6BDE00ULL
#define OFF_ENGINE_CONTEXTS 0xFD0
#define OFF_ENGINE_CONTEXTS_NUM 0xFD8
#define OFF_CONTEXT_GAMEINSTANCE 0x208
#define OFF_GAMEINSTANCE_LOCALPLAYERS 0x38
#define OFF_GAMEINSTANCE_LOCALPLAYERS_NUM 0x40
#define OFF_LOCALPLAYER_CONTROLLER 0x30
#define OFF_CONTROLLER_PAWN 0x2D0
#define OFF_PAWN_ROOT 0x1A0
#define OFF_ROOT_LOCATION 0x210
#define OFF_UOBJECT_CLASS 0x10
#define OFF_UOBJECT_FNAME 0x18
#define OFF_UOBJECT_OUTER 0x20
#define UObject_HEADER_SIZE 0x28
#define FNAME_ALLOCATOR_OFFSET 0xC0
#define FNAME_BLOCKS_OFFSET 0xD0
#define FNAME_BLOCK_SIZE 0x20000
#define MAX_FNAME_BLOCKS 4096
#define WORLD_SCAN_SIZE 0x1000
#define LEVEL_SCAN_SIZE 0x800
#define MAX_WORLD_LEVELS 512
#define MAX_LEVEL_ACTORS 50000
#define NEAR_RADIUS 2500.0

typedef struct {
    uint64_t vtable;
    uint32_t flags;
    int32_t internal_index;
    uint64_t class_private;
    uint32_t fname_entry_id;
    uint32_t fname_number;
    uint64_t outer;
} UObjectHeader;

typedef struct {
    task_t task;
    uint64_t registry;
    uint32_t current_block;
    uint32_t current_cursor;
} FNamePool;

typedef struct {
    uint64_t data;
    uint32_t num;
    uint32_t max;
    uint32_t offset;
    int sample_count;
    int valid_objects;
    int outer_matches;
    int root_matches;
    double score;
} ArrayCandidate;

typedef struct {
    uint64_t address;
    char object_name[160];
    char class_name[160];
} LevelEntry;

static bool valid_address(uint64_t p) {
    return p >= 0x100000000ULL && p < 0x0001000000000000ULL;
}

static bool valid_ptr(uint64_t p) {
    return valid_address(p) && (p & 7ULL) == 0;
}

static bool read_remote(task_t task, uint64_t address, void *buffer, size_t size) {
    if (!valid_address(address) || size == 0) return false;
    mach_vm_size_t copied = 0;
    kern_return_t kr = mach_vm_read_overwrite(
        task,
        (mach_vm_address_t)address,
        (mach_vm_size_t)size,
        (mach_vm_address_t)(uintptr_t)buffer,
        &copied
    );
    return kr == KERN_SUCCESS && copied == size;
}

static bool read_u64(task_t task, uint64_t address, uint64_t *value) {
    return read_remote(task, address, value, sizeof(*value));
}

static bool read_u32(task_t task, uint64_t address, uint32_t *value) {
    return read_remote(task, address, value, sizeof(*value));
}

static bool read_remote_string(task_t task, uint64_t address, char *out, size_t capacity) {
    if (!valid_address(address) || capacity < 2) return false;
    for (size_t used = 0; used + 1 < capacity; used++) {
        char value = 0;
        if (!read_remote(task, address + used, &value, 1)) return false;
        out[used] = value;
        if (value == '\0') return true;
    }
    out[capacity - 1] = '\0';
    return false;
}

static bool read_object_header(task_t task, uint64_t address, UObjectHeader *out) {
    uint8_t raw[UObject_HEADER_SIZE];
    if (!valid_ptr(address) || !read_remote(task, address, raw, sizeof(raw))) return false;
    memcpy(out, raw, sizeof(*out));
    return valid_ptr(out->class_private) &&
           out->internal_index >= 0 &&
           out->internal_index < 2000000;
}

static bool read_fname_text(FNamePool *pool, uint32_t entry_id, char *out, size_t capacity) {
    if (out == NULL || capacity < 2) return false;
    out[0] = '\0';

    uint32_t block_index = entry_id >> 16;
    uint32_t offset_bytes = (entry_id & 0xFFFFU) * 2U;
    if (block_index > pool->current_block || block_index >= MAX_FNAME_BLOCKS ||
        offset_bytes + 2U > FNAME_BLOCK_SIZE) return false;
    if (block_index == pool->current_block && offset_bytes >= pool->current_cursor) return false;

    uint64_t block = 0;
    if (!read_u64(pool->task, pool->registry + FNAME_BLOCKS_OFFSET + (uint64_t)block_index * 8ULL, &block) ||
        !valid_ptr(block)) return false;

    uint16_t header = 0;
    if (!read_remote(pool->task, block + offset_bytes, &header, sizeof(header))) return false;
    bool wide = (header & 1U) != 0;
    uint32_t length = header >> 6;
    if (length == 0 || length > 512) return false;

    uint32_t payload_bytes = length * (wide ? 2U : 1U);
    if (offset_bytes + 2U + payload_bytes > FNAME_BLOCK_SIZE) return false;
    if (block_index == pool->current_block &&
        offset_bytes + 2U + payload_bytes > pool->current_cursor) return false;

    uint8_t payload[1024];
    if (payload_bytes > sizeof(payload) ||
        !read_remote(pool->task, block + offset_bytes + 2U, payload, payload_bytes)) return false;

    size_t written = 0;
    for (uint32_t i = 0; i < length && written + 1 < capacity; i++) {
        uint32_t ch = wide
            ? ((uint32_t)payload[i * 2U] | ((uint32_t)payload[i * 2U + 1U] << 8))
            : payload[i];
        if (ch >= 32 && ch <= 126) out[written++] = (char)ch;
        else if (ch == 9) out[written++] = ' ';
        else out[written++] = '?';
    }
    out[written] = '\0';
    return written > 0;
}


static void probe_fname_allocator_layout(task_t task, uint64_t candidate_base,
                                         uint32_t offset, const char *source,
                                         uint32_t *matches) {
    uint32_t current_block = 0;
    uint32_t current_cursor = 0;
    uint64_t first_block = 0;

    uint64_t allocator = candidate_base + offset;
    if (!read_u32(task, allocator + 8, &current_block) ||
        !read_u32(task, allocator + 12, &current_cursor) ||
        !read_u64(task, allocator + 16, &first_block)) return;

    if (current_block >= MAX_FNAME_BLOCKS || current_cursor == 0 ||
        current_cursor > FNAME_BLOCK_SIZE || !valid_ptr(first_block)) return;

    uint16_t header = 0;
    bool header_read = read_remote(task, first_block, &header, sizeof(header));
    uint32_t length = header >> 6;
    bool wide = (header & 1U) != 0;
    char first_name[96] = {0};
    bool name_read = false;

    if (header_read && length > 0 && length <= 64) {
        uint32_t payload_bytes = length * (wide ? 2U : 1U);
        uint8_t payload[128] = {0};
        if (payload_bytes <= sizeof(payload) &&
            read_remote(task, first_block + 2, payload, payload_bytes)) {
            size_t written = 0;
            for (uint32_t i = 0; i < length && written + 1 < sizeof(first_name); i++) {
                uint32_t ch = wide
                    ? ((uint32_t)payload[i * 2U] | ((uint32_t)payload[i * 2U + 1U] << 8))
                    : payload[i];
                first_name[written++] = (ch >= 32 && ch <= 126) ? (char)ch : '?';
            }
            first_name[written] = '\0';
            name_read = written > 0;
        }
    }

    printf("FNAME_LAYOUT_CANDIDATE source=%s base=0x%llX offset=0x%X block=%u cursor=0x%X first_block=0x%llX header_read=%s header=0x%04X first_name=%s none_match=%s\n",
           source, (unsigned long long)candidate_base, offset,
           current_block, current_cursor, (unsigned long long)first_block,
           header_read ? "YES" : "NO", header,
           name_read ? first_name : "<unreadable>",
           (name_read && strcmp(first_name, "None") == 0) ? "YES" : "NO");
    (*matches)++;
}

static void diagnose_fname_layouts(task_t task, uint64_t registry) {
    uint64_t indirect = 0;
    uint32_t matches = 0;
    bool indirect_read = read_u64(task, registry, &indirect);
    printf("FNAME_REGISTRY_FIRST_QWORD readable=%s value=0x%llX valid_pointer=%s\n",
           indirect_read ? "YES" : "NO", (unsigned long long)indirect,
           (indirect_read && valid_ptr(indirect)) ? "YES" : "NO");

    for (uint32_t offset = 0; offset <= 0x200; offset += 8) {
        probe_fname_allocator_layout(task, registry, offset, "direct", &matches);
        if (indirect_read && valid_ptr(indirect)) {
            probe_fname_allocator_layout(task, indirect, offset, "indirect", &matches);
        }
    }

    printf("FNAME_LAYOUT_SCAN matches=%u scanned_offsets=65 indirect_base=%s\n",
           matches, (indirect_read && valid_ptr(indirect)) ? "YES" : "NO");
}

static bool init_fname_pool(task_t task, uint64_t registry, FNamePool *pool) {
    uint32_t current_block = 0;
    uint32_t current_cursor = 0;
    if (!valid_ptr(registry) ||
        !read_u32(task, registry + FNAME_ALLOCATOR_OFFSET + 8, &current_block) ||
        !read_u32(task, registry + FNAME_ALLOCATOR_OFFSET + 12, &current_cursor)) return false;
    if (current_block >= MAX_FNAME_BLOCKS || current_cursor == 0 ||
        current_cursor > FNAME_BLOCK_SIZE) return false;

    pool->task = task;
    pool->registry = registry;
    pool->current_block = current_block;
    pool->current_cursor = current_cursor;

    char none_name[32];
    return read_fname_text(pool, 0, none_name, sizeof(none_name)) &&
           strcmp(none_name, "None") == 0;
}

static void diagnose_fname_pool(task_t task, uint64_t registry) {
    uint32_t current_block = 0;
    uint32_t current_cursor = 0;
    uint64_t first_block = 0;
    uint16_t first_header = 0;
    bool block_read = read_u32(task, registry + FNAME_ALLOCATOR_OFFSET + 8, &current_block);
    bool cursor_read = read_u32(task, registry + FNAME_ALLOCATOR_OFFSET + 12, &current_cursor);
    bool first_block_read = read_u64(task, registry + FNAME_BLOCKS_OFFSET, &first_block);
    bool header_read = false;
    bool none_read = false;
    char first_name[128] = {0};

    if (first_block_read && valid_ptr(first_block)) {
        header_read = read_remote(task, first_block, &first_header, sizeof(first_header));
        if (header_read) {
            uint32_t length = first_header >> 6;
            bool wide = (first_header & 1U) != 0;
            uint32_t payload_bytes = length * (wide ? 2U : 1U);
            if (length > 0 && length <= 64 && payload_bytes <= 128) {
                uint8_t payload[128] = {0};
                if (read_remote(task, first_block + 2, payload, payload_bytes)) {
                    size_t written = 0;
                    for (uint32_t i = 0; i < length && written + 1 < sizeof(first_name); i++) {
                        uint32_t ch = wide
                            ? ((uint32_t)payload[i * 2U] | ((uint32_t)payload[i * 2U + 1U] << 8))
                            : payload[i];
                        first_name[written++] = (ch >= 32 && ch <= 126) ? (char)ch : '?';
                    }
                    first_name[written] = '\0';
                    none_read = written > 0;
                }
            }
        }
    }

    printf("FNAME_DIAG registry=0x%llX allocator_block_read=%s block=%u allocator_cursor_read=%s cursor=0x%X blocks_read=%s first_block=0x%llX header_read=%s first_header=0x%04X first_name=%s none_match=%s\n",
           (unsigned long long)registry,
           block_read ? "YES" : "NO", current_block,
           cursor_read ? "YES" : "NO", current_cursor,
           first_block_read ? "YES" : "NO", (unsigned long long)first_block,
           header_read ? "YES" : "NO", first_header,
           none_read ? first_name : "<unreadable>",
           (none_read && strcmp(first_name, "None") == 0) ? "YES" : "NO");
}

static bool read_object_names(FNamePool *pool, uint64_t object,
                              UObjectHeader *header, char *object_name,
                              size_t object_capacity, char *class_name,
                              size_t class_capacity) {
    UObjectHeader class_header;
    if (!read_object_header(pool->task, object, header) ||
        !read_object_header(pool->task, header->class_private, &class_header)) return false;
    if (!read_fname_text(pool, header->fname_entry_id, object_name, object_capacity)) {
        snprintf(object_name, object_capacity, "FNAME_%u", header->fname_entry_id);
    }
    if (!read_fname_text(pool, class_header.fname_entry_id, class_name, class_capacity)) {
        snprintf(class_name, class_capacity, "CLASS_FNAME_%u", class_header.fname_entry_id);
    }
    return true;
}

static bool find_main_image(task_t task, uint64_t *image_header, uint64_t *text_vmaddr) {
    task_dyld_info_data_t dyld_info;
    mach_msg_type_number_t count = TASK_DYLD_INFO_COUNT;
    kern_return_t kr = task_info(task, TASK_DYLD_INFO, (task_info_t)&dyld_info, &count);
    if (kr != KERN_SUCCESS || !valid_ptr((uint64_t)dyld_info.all_image_info_addr)) return false;

    struct dyld_all_image_infos all_infos;
    if (!read_remote(task, (uint64_t)dyld_info.all_image_info_addr, &all_infos, sizeof(all_infos))) return false;
    if (all_infos.infoArrayCount == 0 || all_infos.infoArrayCount > 8192 ||
        !valid_ptr((uint64_t)(uintptr_t)all_infos.infoArray)) return false;

    for (uint32_t i = 0; i < all_infos.infoArrayCount; i++) {
        struct dyld_image_info image_info;
        uint64_t entry = (uint64_t)(uintptr_t)all_infos.infoArray + (uint64_t)i * sizeof(image_info);
        if (!read_remote(task, entry, &image_info, sizeof(image_info))) continue;

        char path[1024] = {0};
        uint64_t path_address = (uint64_t)(uintptr_t)image_info.imageFilePath;
        if (!read_remote_string(task, path_address, path, sizeof(path))) continue;
        if (strstr(path, "/SilverPalaceClient") == NULL &&
            strcmp(path, "SilverPalaceClient") != 0) continue;

        uint64_t header_address = (uint64_t)(uintptr_t)image_info.imageLoadAddress;
        struct mach_header_64 header;
        if (!read_remote(task, header_address, &header, sizeof(header))) continue;
        if (header.magic != MH_MAGIC_64 || header.ncmds == 0 ||
            header.ncmds > 4096 || header.sizeofcmds == 0 ||
            header.sizeofcmds > 4 * 1024 * 1024) continue;

        uint8_t *commands = malloc(header.sizeofcmds);
        if (!commands) return false;
        bool got_commands = read_remote(task, header_address + sizeof(header), commands, header.sizeofcmds);
        if (!got_commands) {
            free(commands);
            continue;
        }

        uint64_t found_text_vmaddr = 0;
        size_t offset = 0;
        for (uint32_t n = 0; n < header.ncmds &&
             offset + sizeof(struct load_command) <= header.sizeofcmds; n++) {
            struct load_command *lc = (struct load_command *)(commands + offset);
            if (lc->cmdsize < sizeof(struct load_command) ||
                offset + lc->cmdsize > header.sizeofcmds) break;
            if (lc->cmd == LC_SEGMENT_64 &&
                lc->cmdsize >= sizeof(struct segment_command_64)) {
                struct segment_command_64 *seg = (struct segment_command_64 *)lc;
                if (strncmp(seg->segname, "__TEXT", 16) == 0) {
                    found_text_vmaddr = seg->vmaddr;
                    break;
                }
            }
            offset += lc->cmdsize;
        }
        free(commands);

        if (found_text_vmaddr == 0 || header_address < found_text_vmaddr) continue;
        *image_header = header_address;
        *text_vmaddr = found_text_vmaddr;
        printf("IMAGE path=%s header=0x%llX text_vmaddr=0x%llX slide=0x%llX\n",
               path, (unsigned long long)header_address,
               (unsigned long long)found_text_vmaddr,
               (unsigned long long)(header_address - found_text_vmaddr));
        return true;
    }
    return false;
}

static bool read_player_chain(task_t task, uint64_t engine_slot,
                              uint64_t *engine_out, uint64_t *context_out,
                              uint64_t *gameinstance_out, uint64_t *localplayer_out,
                              uint64_t *controller_out, uint64_t *pawn_out,
                              uint64_t *root_out, double xyz[3]) {
    uint64_t engine = 0, contexts = 0, context = 0, gameinstance = 0;
    uint64_t localplayers = 0, localplayer = 0, controller = 0, pawn = 0, root = 0;
    uint32_t context_count = 0, localplayer_count = 0;

    if (!read_u64(task, engine_slot, &engine) || !valid_ptr(engine)) return false;
    if (!read_u64(task, engine + OFF_ENGINE_CONTEXTS, &contexts) || !valid_ptr(contexts)) return false;
    if (!read_u32(task, engine + OFF_ENGINE_CONTEXTS_NUM, &context_count) ||
        context_count == 0 || context_count > 64) return false;
    if (!read_u64(task, contexts, &context) || !valid_ptr(context)) return false;
    if (!read_u64(task, context + OFF_CONTEXT_GAMEINSTANCE, &gameinstance) ||
        !valid_ptr(gameinstance)) return false;
    if (!read_u64(task, gameinstance + OFF_GAMEINSTANCE_LOCALPLAYERS, &localplayers) ||
        !valid_ptr(localplayers)) return false;
    if (!read_u32(task, gameinstance + OFF_GAMEINSTANCE_LOCALPLAYERS_NUM, &localplayer_count) ||
        localplayer_count == 0 || localplayer_count > 32) return false;
    if (!read_u64(task, localplayers, &localplayer) || !valid_ptr(localplayer)) return false;
    if (!read_u64(task, localplayer + OFF_LOCALPLAYER_CONTROLLER, &controller) ||
        !valid_ptr(controller)) return false;
    if (!read_u64(task, controller + OFF_CONTROLLER_PAWN, &pawn) || !valid_ptr(pawn)) return false;
    if (!read_u64(task, pawn + OFF_PAWN_ROOT, &root) || !valid_ptr(root)) return false;
    if (!read_remote(task, root + OFF_ROOT_LOCATION, xyz, sizeof(double) * 3)) return false;
    if (!isfinite(xyz[0]) || !isfinite(xyz[1]) || !isfinite(xyz[2]) ||
        fabs(xyz[0]) > 1000000000.0 || fabs(xyz[1]) > 1000000000.0 ||
        fabs(xyz[2]) > 1000000000.0) return false;

    *engine_out = engine;
    *context_out = context;
    *gameinstance_out = gameinstance;
    *localplayer_out = localplayer;
    *controller_out = controller;
    *pawn_out = pawn;
    *root_out = root;
    return true;
}

static bool read_array_header(task_t task, uint64_t owner, uint32_t offset,
                              uint64_t *data, uint32_t *num, uint32_t *max) {
    uint8_t raw[16];
    if (!read_remote(task, owner + offset, raw, sizeof(raw))) return false;
    memcpy(data, raw, 8);
    memcpy(num, raw + 8, 4);
    memcpy(max, raw + 12, 4);
    return valid_ptr(*data) && *num > 0 && *num <= *max;
}

static int discover_world_levels(task_t task, FNamePool *pool, uint64_t world,
                                 uint64_t *out_levels, int capacity) {
    ArrayCandidate best;
    memset(&best, 0, sizeof(best));
    best.score = 0.0;

    for (uint32_t offset = 0x28; offset + 16 <= WORLD_SCAN_SIZE; offset += 8) {
        uint64_t data = 0;
        uint32_t num = 0, max = 0;
        if (!read_array_header(task, world, offset, &data, &num, &max)) continue;
        if (num > MAX_WORLD_LEVELS || max > 2048) continue;

        int sample = (num < 16) ? (int)num : 16;
        int valid = 0, level_matches = 0;
        for (int i = 0; i < sample; i++) {
            uint64_t object = 0;
            UObjectHeader header;
            char object_name[160], class_name[160];
            if (!read_u64(task, data + (uint64_t)i * 8ULL, &object) ||
                !valid_ptr(object) ||
                !read_object_names(pool, object, &header,
                                   object_name, sizeof(object_name),
                                   class_name, sizeof(class_name))) continue;
            valid++;
            if (strcmp(class_name, "Level") == 0) level_matches++;
        }
        if (valid == 0 || level_matches == 0) continue;
        double ratio = (double)level_matches / (double)sample;
        if (ratio > best.score ||
            (fabs(ratio - best.score) < 0.0001 && num > best.num)) {
            best.data = data;
            best.num = num;
            best.max = max;
            best.offset = offset;
            best.sample_count = sample;
            best.valid_objects = valid;
            best.outer_matches = level_matches;
            best.score = ratio;
        }
    }

    if (best.score < 0.60) return 0;
    printf("WORLD_LEVELS_ARRAY offset=0x%X data=0x%llX num=%u max=%u sample=%d valid=%d LevelClassMatches=%d ratio=%.3f\n",
           best.offset, (unsigned long long)best.data, best.num, best.max,
           best.sample_count, best.valid_objects, best.outer_matches, best.score);

    int written = 0;
    uint32_t limit = best.num < (uint32_t)capacity ? best.num : (uint32_t)capacity;
    for (uint32_t i = 0; i < limit; i++) {
        uint64_t object = 0;
        UObjectHeader header;
        char object_name[160], class_name[160];
        if (!read_u64(task, best.data + (uint64_t)i * 8ULL, &object) ||
            !valid_ptr(object) ||
            !read_object_names(pool, object, &header,
                               object_name, sizeof(object_name),
                               class_name, sizeof(class_name))) continue;
        if (strcmp(class_name, "Level") != 0) continue;

        bool duplicate = false;
        for (int j = 0; j < written; j++) {
            if (out_levels[j] == object) duplicate = true;
        }
        if (!duplicate) {
            out_levels[written++] = object;
            printf("WORLD_LEVEL index=%u object=0x%llX name=%s internal_index=%d outer=0x%llX\n",
                   i, (unsigned long long)object, object_name,
                   header.internal_index, (unsigned long long)header.outer);
        }
    }
    return written;
}

static bool inspect_actor_array_candidate(task_t task, uint64_t level,
                                          uint32_t offset, ArrayCandidate *candidate) {
    uint64_t data = 0;
    uint32_t num = 0, max = 0;
    if (!read_array_header(task, level, offset, &data, &num, &max)) return false;
    if (num < 2 || num > MAX_LEVEL_ACTORS || max > 100000) return false;

    int sample = num < 16 ? (int)num : 16;
    int nonnull = 0, valid = 0, outer_matches = 0, root_matches = 0;
    for (int i = 0; i < sample; i++) {
        uint64_t actor = 0;
        if (!read_u64(task, data + (uint64_t)i * 8ULL, &actor) || actor == 0) continue;
        nonnull++;
        UObjectHeader header;
        if (!read_object_header(task, actor, &header)) continue;
        valid++;
        if (header.outer == level) outer_matches++;
        uint64_t root = 0;
        double xyz[3];
        if (read_u64(task, actor + OFF_PAWN_ROOT, &root) && valid_ptr(root) &&
            read_remote(task, root + OFF_ROOT_LOCATION, xyz, sizeof(xyz)) &&
            isfinite(xyz[0]) && isfinite(xyz[1]) && isfinite(xyz[2]) &&
            fabs(xyz[0]) < 1000000000.0 && fabs(xyz[1]) < 1000000000.0 &&
            fabs(xyz[2]) < 1000000000.0) root_matches++;
    }
    if (nonnull == 0 || valid < (int)ceil(nonnull * 0.75) ||
        outer_matches < (int)ceil(nonnull * 0.70)) return false;

    candidate->data = data;
    candidate->num = num;
    candidate->max = max;
    candidate->offset = offset;
    candidate->sample_count = nonnull;
    candidate->valid_objects = valid;
    candidate->outer_matches = outer_matches;
    candidate->root_matches = root_matches;
    candidate->score = (double)outer_matches / (double)nonnull +
                       0.25 * (double)root_matches / (double)nonnull;
    return true;
}

static bool discover_actor_array(task_t task, uint64_t level,
                                 ArrayCandidate *best) {
    memset(best, 0, sizeof(*best));
    for (uint32_t offset = 0x28; offset + 16 <= LEVEL_SCAN_SIZE; offset += 8) {
        ArrayCandidate candidate;
        memset(&candidate, 0, sizeof(candidate));
        if (!inspect_actor_array_candidate(task, level, offset, &candidate)) continue;

        printf("LEVEL_ACTOR_ARRAY_CANDIDATE level=0x%llX offset=0x%X data=0x%llX num=%u max=%u sample=%d valid=%d outer_matches=%d root_matches=%d score=%.3f\n",
               (unsigned long long)level, candidate.offset,
               (unsigned long long)candidate.data, candidate.num, candidate.max,
               candidate.sample_count, candidate.valid_objects,
               candidate.outer_matches, candidate.root_matches, candidate.score);

        if (candidate.score > best->score ||
            (fabs(candidate.score - best->score) < 0.0001 && candidate.num > best->num)) {
            *best = candidate;
        }
    }
    return best->score >= 0.70;
}

static double distance3(const double a[3], const double b[3]) {
    double dx = a[0] - b[0];
    double dy = a[1] - b[1];
    double dz = a[2] - b[2];
    return sqrt(dx * dx + dy * dy + dz * dz);
}

static bool contains_case_insensitive(const char *text, const char *needle) {
    if (text == NULL || needle == NULL) return false;
    size_t n = strlen(needle);
    if (n == 0) return true;
    for (const char *p = text; *p; p++) {
        size_t i = 0;
        while (i < n && p[i] &&
               (p[i] == needle[i] ||
                (p[i] >= 'A' && p[i] <= 'Z' &&
                 p[i] + ('a' - 'A') == needle[i]) ||
                (needle[i] >= 'A' && needle[i] <= 'Z' &&
                 needle[i] + ('a' - 'A') == p[i]))) i++;
        if (i == n) return true;
    }
    return false;
}

static void scan_actor_array(task_t task, FNamePool *pool, uint64_t level,
                             const ArrayCandidate *array,
                             const double player_xyz[3],
                             const double user_target[3],
                             const double task_spawn[3],
                             uint64_t *total_scanned,
                             uint64_t *near_count,
                             uint64_t *steel_safe_count) {
    uint32_t limit = array->num;
    if (limit > MAX_LEVEL_ACTORS) limit = MAX_LEVEL_ACTORS;

    for (uint32_t i = 0; i < limit; i++) {
        uint64_t actor = 0;
        UObjectHeader header;
        if (!read_u64(task, array->data + (uint64_t)i * 8ULL, &actor) ||
            !valid_ptr(actor) ||
            !read_object_header(task, actor, &header) ||
            header.outer != level) continue;
        (*total_scanned)++;

        uint64_t root = 0;
        double xyz[3];
        if (!read_u64(task, actor + OFF_PAWN_ROOT, &root) ||
            !valid_ptr(root) ||
            !read_remote(task, root + OFF_ROOT_LOCATION, xyz, sizeof(xyz)) ||
            !isfinite(xyz[0]) || !isfinite(xyz[1]) || !isfinite(xyz[2]) ||
            fabs(xyz[0]) > 1000000000.0 || fabs(xyz[1]) > 1000000000.0 ||
            fabs(xyz[2]) > 1000000000.0) continue;

        double d_player = distance3(xyz, player_xyz);
        double d_target = distance3(xyz, user_target);
        double d_spawn = distance3(xyz, task_spawn);
        if (d_player > NEAR_RADIUS && d_target > NEAR_RADIUS && d_spawn > NEAR_RADIUS) continue;

        char object_name[160], class_name[160];
        UObjectHeader named_header;
        if (!read_object_names(pool, actor, &named_header,
                               object_name, sizeof(object_name),
                               class_name, sizeof(class_name))) continue;

        bool safe_match = contains_case_insensitive(object_name, "SteelSafe") ||
                          contains_case_insensitive(class_name, "SteelSafe");
        (*near_count)++;
        if (safe_match) (*steel_safe_count)++;

        printf("NEAR_ACTOR level=0x%llX array_index=%u actor=0x%llX internal_index=%d name=%s name_number=%u class=%s class_ptr=0x%llX root=0x%llX xyz=(%.3f,%.3f,%.3f) dist_player=%.2f dist_user_target=%.2f dist_task_spawn=%.2f steel_safe_name_match=%s\n",
               (unsigned long long)level, i, (unsigned long long)actor,
               header.internal_index, object_name, header.fname_number,
               class_name, (unsigned long long)header.class_private,
               (unsigned long long)root, xyz[0], xyz[1], xyz[2],
               d_player, d_target, d_spawn, safe_match ? "YES" : "NO");
    }
}

int main(int argc, char **argv) {
    if (argc != 3) {
        fprintf(stderr, "Usage: sudo %s <SilverPalaceClient-PID> <report-path>\n", argv[0]);
        return 2;
    }

    char *end = NULL;
    long pid_value = strtol(argv[1], &end, 10);
    if (!end || *end != '\0' || pid_value <= 0 || pid_value > 999999) {
        fprintf(stderr, "Invalid PID: %s\n", argv[1]);
        return 2;
    }

    FILE *report = freopen(argv[2], "w", stdout);
    if (report == NULL) {
        fprintf(stderr, "REPORT_OPEN_FAILED path=%s errno=%d\n", argv[2], errno);
        return 3;
    }
    setvbuf(stdout, NULL, _IOLBF, 0);
    fchmod(fileno(stdout), 0644);

    pid_t pid = (pid_t)pid_value;
    printf("SILVER PALACE LIVE WORLD ACTOR PROBE\n");
    printf("Mode=READ_ONLY | CoreDump=NO | UObjectArrayScan=NO | ProcessWideScan=NO\n");
    printf("UserTarget=(63577.000,98120.000,36434.000)\n");
    printf("Task11264504Spawn=(63085.760,98317.280,36254.210)\n");
    printf("NearRadius=%.1f\n", NEAR_RADIUS);

    task_t task = MACH_PORT_NULL;
    kern_return_t kr = task_for_pid(mach_task_self(), pid, &task);
    if (kr != KERN_SUCCESS) {
        printf("TASK_FOR_PID_FAILED code=%d reason=%s\n", kr, mach_error_string(kr));
        return 4;
    }

    uint64_t image_header = 0, text_vmaddr = 0;
    if (!find_main_image(task, &image_header, &text_vmaddr)) {
        printf("MAIN_IMAGE_NOT_FOUND\n");
        mach_port_deallocate(mach_task_self(), task);
        return 5;
    }
    if (IDA_GAMEENGINE_SLOT < text_vmaddr || IDA_FNAME_REGISTRY < text_vmaddr) {
        printf("IDA_GLOBAL_BEFORE_TEXT_SEGMENT\n");
        mach_port_deallocate(mach_task_self(), task);
        return 6;
    }

    uint64_t slide = image_header - text_vmaddr;
    uint64_t engine_slot = image_header + (IDA_GAMEENGINE_SLOT - text_vmaddr);
    uint64_t fname_registry = image_header + (IDA_FNAME_REGISTRY - text_vmaddr);
    printf("RUNTIME_GAMEENGINE_SLOT=0x%llX\n", (unsigned long long)engine_slot);
    printf("RUNTIME_FNAME_REGISTRY=0x%llX\n", (unsigned long long)fname_registry);
    printf("SLIDE=0x%llX\n", (unsigned long long)slide);

    uint64_t engine_probe = 0;
    bool engine_slot_read = read_u64(task, engine_slot, &engine_probe);
    printf("GAMEENGINE_SLOT_CHECK readable=%s value=0x%llX valid_pointer=%s\n",
           engine_slot_read ? "YES" : "NO", (unsigned long long)engine_probe,
           (engine_slot_read && valid_ptr(engine_probe)) ? "YES" : "NO");

    diagnose_fname_pool(task, fname_registry);
    diagnose_fname_layouts(task, fname_registry);

    FNamePool pool;
    if (!init_fname_pool(task, fname_registry, &pool)) {
        printf("FNAME_POOL_VALIDATION_FAILED\n");
        mach_port_deallocate(mach_task_self(), task);
        return 7;
    }
    printf("FNAME_POOL_VALIDATION=PASS current_block=%u current_cursor=0x%X block_size=0x%X\n",
           pool.current_block, pool.current_cursor, FNAME_BLOCK_SIZE);

    uint64_t engine = 0, context = 0, gameinstance = 0, localplayer = 0;
    uint64_t controller = 0, pawn = 0, root = 0;
    double player_xyz[3] = {0, 0, 0};
    if (!read_player_chain(task, engine_slot, &engine, &context,
                           &gameinstance, &localplayer, &controller,
                           &pawn, &root, player_xyz)) {
        printf("PLAYER_CHAIN_READ_FAILED\n");
        mach_port_deallocate(mach_task_self(), task);
        return 8;
    }

    printf("PLAYER_CHAIN engine=0x%llX context=0x%llX gameinstance=0x%llX localplayer=0x%llX controller=0x%llX pawn=0x%llX root=0x%llX\n",
           (unsigned long long)engine, (unsigned long long)context,
           (unsigned long long)gameinstance, (unsigned long long)localplayer,
           (unsigned long long)controller, (unsigned long long)pawn,
           (unsigned long long)root);
    printf("PLAYER_LOCATION=(%.3f,%.3f,%.3f)\n",
           player_xyz[0], player_xyz[1], player_xyz[2]);

    UObjectHeader pawn_header, player_level_header, world_header;
    char pawn_name[160], pawn_class[160];
    char level_name[160], level_class[160];
    char world_name[160], world_class[160];

    if (!read_object_names(&pool, pawn, &pawn_header,
                           pawn_name, sizeof(pawn_name),
                           pawn_class, sizeof(pawn_class)) ||
        !read_object_names(&pool, pawn_header.outer, &player_level_header,
                           level_name, sizeof(level_name),
                           level_class, sizeof(level_class)) ||
        !valid_ptr(player_level_header.outer) ||
        !read_object_names(&pool, player_level_header.outer, &world_header,
                           world_name, sizeof(world_name),
                           world_class, sizeof(world_class))) {
        printf("PLAYER_OUTER_CHAIN_FAILED pawn=0x%llX\n", (unsigned long long)pawn);
        mach_port_deallocate(mach_task_self(), task);
        return 9;
    }

    uint64_t player_level = pawn_header.outer;
    uint64_t world = player_level_header.outer;
    printf("PLAYER_PAWN name=%s class=%s outer=0x%llX\n",
           pawn_name, pawn_class, (unsigned long long)pawn_header.outer);
    printf("PLAYER_LEVEL object=0x%llX name=%s class=%s outer_world=0x%llX\n",
           (unsigned long long)player_level, level_name, level_class,
           (unsigned long long)world);
    printf("WORLD object=0x%llX name=%s class=%s outer=0x%llX\n",
           (unsigned long long)world, world_name, world_class,
           (unsigned long long)world_header.outer);

    double user_target[3] = {63577.0, 98120.0, 36434.0};
    double task_spawn[3] = {63085.76, 98317.28, 36254.21};
    uint64_t levels[MAX_WORLD_LEVELS];
    int level_count = discover_world_levels(task, &pool, world,
                                            levels, MAX_WORLD_LEVELS);
    if (level_count == 0) {
        printf("WORLD_LEVELS_ARRAY_NOT_FOUND fallback=PLAYER_LEVEL_ONLY\\n");
    }
    bool player_level_added = false;
    for (int i = 0; i < level_count; i++) {
        if (levels[i] == player_level) player_level_added = true;
    }
    if (!player_level_added && level_count < MAX_WORLD_LEVELS) {
        levels[level_count++] = player_level;
        printf("WORLD_LEVEL_FALLBACK_PLAYER_LEVEL object=0x%llX name=%s\n",
               (unsigned long long)player_level, level_name);
    }
    if (level_count == 0) {
        levels[level_count++] = player_level;
        printf("WORLD_LEVELS_ARRAY_NOT_FOUND fallback=PLAYER_LEVEL\n");
    }
    printf("WORLD_LEVEL_COUNT=%d\n", level_count);

    uint64_t total_scanned = 0, near_count = 0, steel_safe_count = 0;
    int levels_with_actor_array = 0;
    for (int i = 0; i < level_count; i++) {
        uint64_t level = levels[i];
        UObjectHeader header;
        char object_name[160], class_name[160];
        if (!read_object_names(&pool, level, &header,
                               object_name, sizeof(object_name),
                               class_name, sizeof(class_name))) continue;

        printf("SCAN_LEVEL index=%d object=0x%llX name=%s class=%s\n",
               i, (unsigned long long)level, object_name, class_name);

        ArrayCandidate actors;
        if (!discover_actor_array(task, level, &actors)) {
            printf("LEVEL_ACTOR_ARRAY_NOT_FOUND level=0x%llX name=%s\n",
                   (unsigned long long)level, object_name);
            continue;
        }

        levels_with_actor_array++;
        printf("LEVEL_ACTORS_SELECTED level=0x%llX offset=0x%X data=0x%llX num=%u max=%u\n",
               (unsigned long long)level, actors.offset,
               (unsigned long long)actors.data, actors.num, actors.max);
        scan_actor_array(task, &pool, level, &actors,
                         player_xyz, user_target, task_spawn,
                         &total_scanned, &near_count, &steel_safe_count);
    }

    printf("SUMMARY levels=%d levels_with_actor_array=%d actors_scanned=%llu near_actors=%llu steel_safe_name_matches=%llu\n",
           level_count, levels_with_actor_array,
           (unsigned long long)total_scanned,
           (unsigned long long)near_count,
           (unsigned long long)steel_safe_count);
    printf("END\n");

    mach_port_deallocate(mach_task_self(), task);
    return levels_with_actor_array > 0 ? 0 : 10;
}
