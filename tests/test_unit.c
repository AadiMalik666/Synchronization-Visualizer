/* test_unit.c - unit tests for modules that need no running simulation. */
#include <stdio.h>

#include "deadlock.h"
#include "rng.h"
#include "simclock.h"

static int failed, total;

#define CHECK(cond) do {                                              \
        total++;                                                      \
        if (!(cond)) {                                                \
            failed++;                                                 \
            printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);    \
        }                                                             \
    } while (0)

static void test_cycles(void)
{
    int cycle[5];
    int nobody[]   = { -1, -1, -1 };
    int chain[]    = { 1, 2, -1 };           /* waiting, but no circle */
    int ring[]     = { 1, 2, 3, 4, 0 };
    int pair[]     = { -1, 2, 1, 0 };
    int tail[]     = { 1, 2, 1 };            /* 0 leads into 1 <-> 2   */

    CHECK(wfg_find_cycle(nobody, 3, cycle) == 0);
    CHECK(wfg_find_cycle(chain, 3, cycle) == 0);
    CHECK(wfg_find_cycle(ring, 5, cycle) == 5);
    CHECK(cycle[0] == 0 && cycle[4] == 4);
    CHECK(wfg_find_cycle(pair, 4, cycle) == 2);
    CHECK(cycle[0] == 1 && cycle[1] == 2);
    CHECK(wfg_find_cycle(tail, 3, cycle) == 2);
}

static void test_rng(void)
{
    rng_t a, b;
    int in_range = 1, same = 1;
    rng_seed(&a, 7, 0);
    rng_seed(&b, 7, 0);
    for (int i = 0; i < 10000; i++) {
        double x = rng_around(&a, 1000);
        in_range = in_range && x >= 500 && x < 1500;
        same = same && x == rng_around(&b, 1000);
    }
    CHECK(in_range);
    CHECK(same);                             /* equal seeds repeat */
}

static void test_clock(void)
{
    simclock_init(10);
    CHECK(simclock_sleep(200));              /* 20 ms of real time */
    CHECK(simclock_now() >= 200);
    simclock_pause();
    double t = simclock_now();
    CHECK(simclock_now() == t);              /* frozen while paused */
    simclock_resume();
    simclock_stop();
    CHECK(!simclock_sleep(100000));          /* returns at shutdown */
}

int main(void)
{
    test_cycles();
    test_rng();
    test_clock();
    printf("unit tests: %d of %d checks passed\n", total - failed, total);
    return failed != 0;
}
