/* libjvm.so uses this function of glibc 2.18, the only one that is newer than the glibc 2.17 in the sandbox.
   It runs destructors at the end of a thread, the last one first. */

typedef unsigned int pthread_key_t;
int pthread_key_create(pthread_key_t *, void (*)(void *));
void *pthread_getspecific(pthread_key_t);
int pthread_setspecific(pthread_key_t, const void *);
void *malloc(unsigned long);
void free(void *);

struct entry {
    void (*function)(void *);
    void *object;
    struct entry *next;
};

static pthread_key_t key;

static void run(void *first)
{
    struct entry *entry = first;
    while (entry) {
        struct entry *next = entry->next;
        entry->function(entry->object);
        free(entry);
        entry = next;
    }
}

__attribute__((constructor)) static void create(void)
{
    pthread_key_create(&key, run);
}

int __cxa_thread_atexit_impl(void (*function)(void *), void *object, void *library)
{
    struct entry *entry = malloc(sizeof(*entry));
    (void)library;
    if (!entry)
        return -1;
    entry->function = function;
    entry->object = object;
    entry->next = pthread_getspecific(key);
    return pthread_setspecific(key, entry);
}
