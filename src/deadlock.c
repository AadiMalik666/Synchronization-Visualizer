/* deadlock.c - see deadlock.h */
#include "deadlock.h"

int wfg_find_cycle(const int *waits_for, int n, int *cycle)
{
    for (int start = 0; start < n; start++) {
        int len = 0;
        int node = start;
        /* A cycle through start returns to it within n steps. */
        while (node != -1 && len < n) {
            cycle[len++] = node;
            node = waits_for[node];
            if (node == start)
                return len;
        }
    }
    return 0;
}
