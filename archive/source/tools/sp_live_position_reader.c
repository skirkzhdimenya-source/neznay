#include <errno.h>
#include <inttypes.h>
#include <limits.h>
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
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

#define IDA_GAMEENGINE_SLOT 0x10D57B620ULL
#define OFF_ENGINE_CONTEXTS 0xFD0
#define OFF_ENGINE_CONTEXTS_NUM 0xFD8
#define OFF_CONTEXT_GAMEINSTANCE 0x208
#define OFF_GAMEINSTANCE_LOCALPLAYERS 0x38
#define OFF_GAMEINSTANCE_LOCALPLAYERS_NUM 0x40
#define OFF_LOCALPLAYER_CONTROLLER 0x30
#define OFF_CONTROLLER_PAWN 0x2D0
#define OFF_PAWN_ROOT 0x1A0
#define OFF_ROOT_ROTATION 0x1F0
#define OFF_ROOT_LOCATION 0x210
#define POLL_NS 200000000L

static volatile sig_atomic_t g_stop = 0;

static void on_signal(int sig) {
    (void)sig;
    g_stop = 1;
}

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
    size_t used = 0;
    while (used + 1 < capacity) {
        size_t chunk = capacity - used - 1;
        if (chunk > 128) chunk = 128;
        if (!read_remote(task, address + used, out + used, chunk)) {
            if (used == 0) return false;
            break;
        }
        void *zero = memchr(out + used, '\0', chunk);
        if (zero) return true;
        used += chunk;
    }
    out[capacity - 1] = '\0';
    return used > 0;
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
        if (!read_remote_string(task, (uint64_t)(uintptr_t)image_info.imageFilePath, path, sizeof(path))) continue;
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
        for (uint32_t n = 0; n < header.ncmds && offset + sizeof(struct load_command) <= header.sizeofcmds; n++) {
            struct load_command *lc = (struct load_command *)(commands + offset);
            if (lc->cmdsize < sizeof(struct load_command) || offset + lc->cmdsize > header.sizeofcmds) break;
            if (lc->cmd == LC_SEGMENT_64 && lc->cmdsize >= sizeof(struct segment_command_64)) {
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
        printf("Image: %s\n", path);
        printf("Image header: 0x%llX\n", (unsigned long long)header_address);
        printf("__TEXT vmaddr: 0x%llX\n", (unsigned long long)found_text_vmaddr);
        printf("Runtime slide: 0x%llX\n", (unsigned long long)(header_address - found_text_vmaddr));
        return true;
    }
    return false;
}

static const char *read_position(task_t task, uint64_t engine_slot,
                                 uint64_t *engine_out, uint64_t *context_out,
                                 uint64_t *gameinstance_out, uint64_t *localplayer_out,
                                 uint64_t *controller_out, uint64_t *pawn_out,
                                 uint64_t *root_out, double xyz[3], double *yaw_degrees) {
    uint64_t engine = 0, contexts = 0, context = 0, gameinstance = 0;
    uint64_t localplayers = 0, localplayer = 0, controller = 0, pawn = 0, root = 0;
    uint32_t context_count = 0, localplayer_count = 0;

    if (!read_u64(task, engine_slot, &engine) || !valid_ptr(engine)) return "GameEngine pointer unavailable";
    if (!read_u64(task, engine + OFF_ENGINE_CONTEXTS, &contexts) || !valid_ptr(contexts)) return "WorldContexts array unavailable";
    if (!read_u32(task, engine + OFF_ENGINE_CONTEXTS_NUM, &context_count) ||
        context_count == 0 || context_count > 64) return "WorldContexts count invalid";
    if (!read_u64(task, contexts, &context) || !valid_ptr(context)) return "WorldContext[0] unavailable";

    if (!read_u64(task, context + OFF_CONTEXT_GAMEINSTANCE, &gameinstance) || !valid_ptr(gameinstance))
        return "GameInstance unavailable";
    if (!read_u64(task, gameinstance + OFF_GAMEINSTANCE_LOCALPLAYERS, &localplayers) || !valid_ptr(localplayers))
        return "LocalPlayers array unavailable";
    if (!read_u32(task, gameinstance + OFF_GAMEINSTANCE_LOCALPLAYERS_NUM, &localplayer_count) ||
        localplayer_count == 0 || localplayer_count > 32) return "LocalPlayers count invalid";
    if (!read_u64(task, localplayers, &localplayer) || !valid_ptr(localplayer)) return "LocalPlayer[0] unavailable";
    if (!read_u64(task, localplayer + OFF_LOCALPLAYER_CONTROLLER, &controller) || !valid_ptr(controller))
        return "PlayerController unavailable";
    if (!read_u64(task, controller + OFF_CONTROLLER_PAWN, &pawn) || !valid_ptr(pawn))
        return "Current Pawn unavailable";
    if (!read_u64(task, pawn + OFF_PAWN_ROOT, &root) || !valid_ptr(root))
        return "Pawn RootComponent unavailable";
    if (!read_remote(task, root + OFF_ROOT_LOCATION, xyz, sizeof(double) * 3))
        return "RootComponent location unreadable";
    if (!isfinite(xyz[0]) || !isfinite(xyz[1]) || !isfinite(xyz[2]) ||
        fabs(xyz[0]) > 1000000000.0 || fabs(xyz[1]) > 1000000000.0 ||
        fabs(xyz[2]) > 1000000000.0) return "Location vector failed sanity check";

    if (yaw_degrees) *yaw_degrees = NAN;
    double rotation[4] = {0.0, 0.0, 0.0, 0.0};
    if (yaw_degrees && read_remote(task, root + OFF_ROOT_ROTATION, rotation, sizeof(rotation))) {
        bool rotation_valid = true;
        double norm_squared = 0.0;
        for (size_t i = 0; i < 4; i++) {
            if (!isfinite(rotation[i])) rotation_valid = false;
            norm_squared += rotation[i] * rotation[i];
        }
        if (rotation_valid && isfinite(norm_squared) &&
            norm_squared >= 0.25 && norm_squared <= 4.0) {
            double inverse_norm = 1.0 / sqrt(norm_squared);
            double qx = rotation[0] * inverse_norm;
            double qy = rotation[1] * inverse_norm;
            double qz = rotation[2] * inverse_norm;
            double qw = rotation[3] * inverse_norm;
            double yaw_radians = atan2(
                2.0 * (qw * qz + qx * qy),
                1.0 - 2.0 * (qy * qy + qz * qz)
            );
            double yaw = yaw_radians * 57.29577951308232;
            if (isfinite(yaw)) {
                *yaw_degrees = fmod(yaw + 360.0, 360.0);
            }
        }
    }

    *engine_out = engine;
    *context_out = context;
    *gameinstance_out = gameinstance;
    *localplayer_out = localplayer;
    *controller_out = controller;
    *pawn_out = pawn;
    *root_out = root;
    return NULL;
}

static double now_seconds(void) {
    struct timeval tv;
    gettimeofday(&tv, NULL);
    return (double)tv.tv_sec + (double)tv.tv_usec / 1000000.0;
}

static void write_json(const char *path, pid_t pid, uint64_t seq, const char *error,
                       double xyz[3], double yaw_degrees, uint64_t engine, uint64_t context,
                       uint64_t gameinstance, uint64_t localplayer,
                       uint64_t controller, uint64_t pawn, uint64_t root) {
    char temp_path[PATH_MAX];
    if (snprintf(temp_path, sizeof(temp_path), "%s.tmp.XXXXXX", path) >= (int)sizeof(temp_path)) return;

    int temp_fd = mkstemp(temp_path);
    if (temp_fd < 0) return;
    if (fchmod(temp_fd, 0644) != 0) {
        close(temp_fd);
        unlink(temp_path);
        return;
    }
    FILE *f = fdopen(temp_fd, "w");
    if (!f) {
        close(temp_fd);
        unlink(temp_path);
        return;
    }
    char yaw_text[64];
    if (isfinite(yaw_degrees)) {
        snprintf(yaw_text, sizeof(yaw_text), "%.9f", yaw_degrees);
    } else {
        strcpy(yaw_text, "null");
    }

    if (error) {
        fprintf(f, "{\"status\":\"error\",\"pid\":%d,\"sequence\":%" PRIu64
                   ",\"unix_time\":%.6f,\"error\":\"%s\"}\n",
                pid, seq, now_seconds(), error);
    } else {
        fprintf(f, "{\"status\":\"ok\",\"pid\":%d,\"sequence\":%" PRIu64
                   ",\"unix_time\":%.6f,\"x\":%.9f,\"y\":%.9f,\"z\":%.9f,\"yaw\":%s"
                   ",\"game_engine\":\"0x%llX\",\"world_context\":\"0x%llX\""
                   ",\"game_instance\":\"0x%llX\",\"local_player\":\"0x%llX\""
                   ",\"player_controller\":\"0x%llX\",\"pawn\":\"0x%llX\""
                   ",\"root_component\":\"0x%llX\"}\n",
                pid, seq, now_seconds(), xyz[0], xyz[1], xyz[2], yaw_text,
                (unsigned long long)engine, (unsigned long long)context,
                (unsigned long long)gameinstance, (unsigned long long)localplayer,
                (unsigned long long)controller, (unsigned long long)pawn,
                (unsigned long long)root);
    }
    fflush(f);
    int fd = fileno(f);
    if (fd >= 0) fchmod(fd, 0644);
    fclose(f);
    rename(temp_path, path);
}

int main(int argc, char **argv) {
    if (argc != 3) {
        fprintf(stderr, "Usage: sudo %s <SilverPalaceClient-PID> <output-json-path>\n", argv[0]);
        return 2;
    }

    char *end = NULL;
    long pid_value = strtol(argv[1], &end, 10);
    if (!end || *end != '\0' || pid_value <= 0 || pid_value > 999999) {
        fprintf(stderr, "Invalid PID: %s\n", argv[1]);
        return 2;
    }
    pid_t pid = (pid_t)pid_value;
    const char *output_path = argv[2];

    signal(SIGINT, on_signal);
    signal(SIGTERM, on_signal);

    task_t task = MACH_PORT_NULL;
    kern_return_t kr = task_for_pid(mach_task_self(), pid, &task);
    if (kr != KERN_SUCCESS) {
        fprintf(stderr, "TASK_FOR_PID_FAILED: %d (%s)\n", kr, mach_error_string(kr));
        return 3;
    }

    printf("Task port acquired. Read-only polling active.\n");
    printf("PID: %d\n", pid);

    uint64_t image_header = 0, text_vmaddr = 0;
    if (!find_main_image(task, &image_header, &text_vmaddr)) {
        fprintf(stderr, "MAIN_IMAGE_NOT_FOUND: SilverPalaceClient\n");
        mach_port_deallocate(mach_task_self(), task);
        return 4;
    }
    if (IDA_GAMEENGINE_SLOT < text_vmaddr) {
        fprintf(stderr, "IDA_GLOBAL_BEFORE_TEXT_SEGMENT\n");
        mach_port_deallocate(mach_task_self(), task);
        return 5;
    }
    uint64_t engine_slot = image_header + (IDA_GAMEENGINE_SLOT - text_vmaddr);
    printf("Runtime GameEngine global slot: 0x%llX\n", (unsigned long long)engine_slot);
    printf("Output JSON: %s\n", output_path);
    printf("Polling interval: 200 ms (5 Hz). Press Ctrl+C to stop.\n");
    fflush(stdout);

    struct timespec delay = { .tv_sec = 0, .tv_nsec = POLL_NS };
    uint64_t sequence = 0;
    while (!g_stop) {
        if (kill(pid, 0) != 0 && errno == ESRCH) {
            write_json(output_path, pid, ++sequence, "SilverPalaceClient process exited",
                       NULL, NAN, 0, 0, 0, 0, 0, 0, 0);
            break;
        }

        double xyz[3] = {0, 0, 0};
        double yaw_degrees = NAN;
        uint64_t engine = 0, context = 0, gameinstance = 0, localplayer = 0;
        uint64_t controller = 0, pawn = 0, root = 0;
        const char *error = read_position(task, engine_slot, &engine, &context,
                                          &gameinstance, &localplayer, &controller,
                                          &pawn, &root, xyz, &yaw_degrees);
        write_json(output_path, pid, ++sequence, error, xyz, yaw_degrees, engine, context,
                   gameinstance, localplayer, controller, pawn, root);
        nanosleep(&delay, NULL);
    }

    write_json(output_path, pid, ++sequence, "Reader stopped", NULL, NAN, 0, 0, 0, 0, 0, 0, 0);
    mach_port_deallocate(mach_task_self(), task);
    printf("Reader stopped.\n");
    return 0;
}