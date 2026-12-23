// Calls a function that bionic has since API level 37.

#include <sched.h>

#include <cstdio>
#include <cstdlib>

int main() {
    sched_attr attr = {};
    if (sched_getattr(0, &attr, sizeof(attr), 0) != 0) {
        perror("sched_getattr");
        return EXIT_FAILURE;
    }
    printf("sched_getattr() of API level 37: policy %u\n", attr.sched_policy);
    return attr.sched_policy == SCHED_OTHER ? EXIT_SUCCESS : EXIT_FAILURE;
}
