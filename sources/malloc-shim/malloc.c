// A minimal allocator to preload when running x86_64 binaries on the bionic
// that Android 17 has for Linux workstations.
//
// The allocator of that libc.so keeps its state in emulated thread local
// storage, which is itself allocated by calling malloc(). That recurses until
// the stack is exhausted. As the call can be interposed, having another
// malloc() is all it takes. Device builds of bionic use real thread local
// storage and do not have this problem.
//
// Memory is never reused, which is fine for short lived tests.

#include <errno.h>
#include <malloc.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>

#define ARENA_SIZE (1UL << 36)  // address space only, until it is used
#define MIN_ALIGNMENT 16

static _Atomic(uintptr_t) next;
static uintptr_t end;

__attribute__((constructor(101))) static void init(void) {
    if (atomic_load(&next)) return;
    void* arena = mmap(NULL, ARENA_SIZE, PROT_READ | PROT_WRITE,
                       MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    if (arena == MAP_FAILED) abort();
    end = (uintptr_t)arena + ARENA_SIZE;
    atomic_store(&next, (uintptr_t)arena);
}

// The size of an allocation is stored in front of it
void* memalign(size_t alignment, size_t size) {
    // libc.so allocates memory before our constructor is called. There is only
    // one thread by then.
    if (!atomic_load(&next)) init();

    if (alignment < MIN_ALIGNMENT) alignment = MIN_ALIGNMENT;
    if (size > ARENA_SIZE || alignment > ARENA_SIZE) {
        errno = ENOMEM;
        return NULL;
    }
    uintptr_t start = atomic_fetch_add(&next, size + alignment + MIN_ALIGNMENT);
    uintptr_t result = (start + MIN_ALIGNMENT + alignment - 1) & ~(uintptr_t)(alignment - 1);
    if (result + size > end) {
        errno = ENOMEM;
        return NULL;
    }
    ((size_t*)result)[-1] = size;
    return (void*)result;
}

void* malloc(size_t size) { return memalign(MIN_ALIGNMENT, size); }

void free(void* ptr __attribute__((unused))) {}

static size_t allocated_size(const void* ptr) { return ptr ? ((const size_t*)ptr)[-1] : 0; }

size_t malloc_usable_size(const void* ptr) { return allocated_size(ptr); }

// Fresh memory is zero already
void* calloc(size_t count, size_t size) {
    size_t total;
    if (__builtin_mul_overflow(count, size, &total)) {
        errno = ENOMEM;
        return NULL;
    }
    return malloc(total);
}

void* realloc(void* ptr, size_t size) {
    size_t old_size = allocated_size(ptr);
    if (ptr && size <= old_size) return ptr;
    void* result = malloc(size);
    if (result && ptr) memcpy(result, ptr, old_size);
    return result;
}

void* aligned_alloc(size_t alignment, size_t size) { return memalign(alignment, size); }

int posix_memalign(void** result, size_t alignment, size_t size) {
    *result = memalign(alignment, size);
    return *result ? 0 : ENOMEM;
}
