/* config.c - command-line parsing and validation. */
#include "config.h"

#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { problem_t problem; strategy_t id; const char *name; } entry_t;

static const char *const problem_names[] = { "pc", "rw", "dp" };

/* The first strategy listed for a problem is its default. */
static const entry_t strategies[] = {
    { PROB_PC, STRAT_PC_SEM,     "semaphore"    },
    { PROB_PC, STRAT_PC_MONITOR, "monitor"      },
    { PROB_PC, STRAT_PC_NONE,    "none"         },
    { PROB_RW, STRAT_RW_READERS, "readers-pref" },
    { PROB_RW, STRAT_RW_WRITERS, "writers-pref" },
    { PROB_RW, STRAT_RW_FAIR,    "fair"         },
    { PROB_DP, STRAT_DP_NAIVE,   "naive"        },
    { PROB_DP, STRAT_DP_ORDERED, "ordered"      },
    { PROB_DP, STRAT_DP_WAITER,  "waiter"       },
    { PROB_DP, STRAT_DP_MONITOR, "monitor"      },
};
#define N_STRATEGIES ((int)(sizeof strategies / sizeof strategies[0]))

static void print_help(void)
{
    puts(
"Usage: syncviz PROBLEM [options]\n"
"\n"
"Problems and strategies (first is the default):\n"
"  pc   producer-consumer     semaphore | monitor | none\n"
"  rw   readers-writers       readers-pref | writers-pref | fair\n"
"  dp   dining philosophers   naive | ordered | waiter | monitor\n"
"\n"
"Options:\n"
"  --strategy NAME   synchronization strategy\n"
"  --a N             producers, readers or philosophers (default 3, 4, 5)\n"
"  --b N             consumers or writers (default 3, 2)\n"
"  --capacity N      buffer slots, 1-12 (default 5)\n"
"  --work-a MS       mean time group A spends outside (default 1000)\n"
"  --work-b MS       mean time group B spends outside (default 1000)\n"
"  --cs MS           mean time in the critical section (default 600)\n"
"  --duration MS     simulated run time, 0 = until Ctrl+C (default 10000)\n"
"  --speed X         simulation speed, 0.1-50 (default 1)\n"
"  --seed N          random seed (default 1)\n"
"  --force-deadlock  dp: all philosophers reach for a fork together\n"
"  --json            print JSON lines (used by the GUI)\n"
"  --control         read pause/resume/step/speed X/stop from stdin\n"
"  --help            show this help");
}

static cfg_result_t fail(const char *msg, const char *arg)
{
    fprintf(stderr, "syncviz: %s '%s' (try --help)\n", msg, arg);
    return CFG_ERROR;
}

static bool parse_int(const char *s, long min, long max, long *out)
{
    char *end;
    errno = 0;
    long v = strtol(s, &end, 10);
    if (end == s || *end != '\0' || errno || v < min || v > max)
        return false;
    *out = v;
    return true;
}

static bool set_strategy(config_t *cfg, const char *name)
{
    for (int i = 0; i < N_STRATEGIES; i++) {
        if (strategies[i].problem == cfg->problem &&
            (!name || strcmp(strategies[i].name, name) == 0)) {
            cfg->strategy = strategies[i].id;
            cfg->strategy_name = strategies[i].name;
            return true;
        }
    }
    return false;
}

cfg_result_t config_parse(int argc, char **argv, config_t *cfg)
{
    if (argc < 2) {
        print_help();
        return CFG_ERROR;
    }
    if (strcmp(argv[1], "--help") == 0 || strcmp(argv[1], "-h") == 0) {
        print_help();
        return CFG_EXIT_OK;
    }

    int p = 0;
    while (p < 3 && strcmp(argv[1], problem_names[p]) != 0)
        p++;
    if (p == 3)
        return fail("unknown problem", argv[1]);

    static const int default_a[] = { 3, 4, 5 };
    static const int default_b[] = { 3, 2, 0 };
    *cfg = (config_t){
        .problem = (problem_t)p, .problem_name = problem_names[p],
        .group_a = default_a[p], .group_b = default_b[p],
        .capacity = 5, .work_a_ms = 1000, .work_b_ms = 1000, .cs_ms = 600,
        .duration_ms = 10000, .speed = 1.0, .seed = 1
    };
    set_strategy(cfg, NULL);

    for (int i = 2; i < argc; i++) {
        const char *opt = argv[i];
        if (strcmp(opt, "--help") == 0) {
            print_help();
            return CFG_EXIT_OK;
        }
        if (strcmp(opt, "--json") == 0) { cfg->json = true; continue; }
        if (strcmp(opt, "--control") == 0) { cfg->control = true; continue; }
        if (strcmp(opt, "--force-deadlock") == 0) {
            cfg->force_deadlock = true;
            continue;
        }

        const char *val = i + 1 < argc ? argv[i + 1] : NULL;
        if (!val)
            return fail("unknown option or missing value for", opt);
        i++;
        long n = 0;
        bool ok = true;
        if (strcmp(opt, "--strategy") == 0) {
            ok = set_strategy(cfg, val);
        } else if (strcmp(opt, "--a") == 0) {
            ok = parse_int(val, p == PROB_DP ? 2 : 1, 8, &n);
            cfg->group_a = (int)n;
        } else if (strcmp(opt, "--b") == 0) {
            if (p == PROB_DP)
                return fail("dp does not use", opt);
            ok = parse_int(val, 1, 8, &n);
            cfg->group_b = (int)n;
        } else if (strcmp(opt, "--capacity") == 0) {
            ok = parse_int(val, 1, MAX_CAPACITY, &n);
            cfg->capacity = (int)n;
        } else if (strcmp(opt, "--work-a") == 0) {
            ok = parse_int(val, 0, 60000, &n);
            cfg->work_a_ms = (int)n;
        } else if (strcmp(opt, "--work-b") == 0) {
            ok = parse_int(val, 0, 60000, &n);
            cfg->work_b_ms = (int)n;
        } else if (strcmp(opt, "--cs") == 0) {
            ok = parse_int(val, 1, 60000, &n);
            cfg->cs_ms = (int)n;
        } else if (strcmp(opt, "--duration") == 0) {
            ok = parse_int(val, 0, INT_MAX, &n);
            cfg->duration_ms = n;
        } else if (strcmp(opt, "--seed") == 0) {
            ok = parse_int(val, 0, INT_MAX, &n);
            cfg->seed = (unsigned)n;
        } else if (strcmp(opt, "--speed") == 0) {
            char *end;
            cfg->speed = strtod(val, &end);
            ok = end != val && *end == '\0' && cfg->speed >= 0.1 &&
                 cfg->speed <= 50;
        } else {
            return fail("unknown option", opt);
        }
        if (!ok) {
            fprintf(stderr, "syncviz: invalid value '%s' for %s "
                    "(try --help)\n", val, opt);
            return CFG_ERROR;
        }
    }
    return CFG_RUN;
}
