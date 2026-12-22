/* config.h - run-time configuration of one simulation. */
#ifndef CONFIG_H
#define CONFIG_H

#include <stdbool.h>

#define MAX_THREADS  16   /* upper bound on simulated threads */
#define MAX_CAPACITY 12   /* upper bound on buffer slots      */

typedef enum { PROB_PC, PROB_RW, PROB_DP } problem_t;

typedef enum {
    /* producer-consumer */
    STRAT_PC_SEM, STRAT_PC_MONITOR, STRAT_PC_NONE,
    /* readers-writers */
    STRAT_RW_READERS, STRAT_RW_WRITERS, STRAT_RW_FAIR,
    /* dining philosophers */
    STRAT_DP_NAIVE, STRAT_DP_ORDERED, STRAT_DP_WAITER, STRAT_DP_MONITOR
} strategy_t;

typedef struct {
    problem_t  problem;
    strategy_t strategy;
    const char *problem_name;
    const char *strategy_name;
    int  group_a;        /* producers | readers | philosophers         */
    int  group_b;        /* consumers | writers | (unused)             */
    int  capacity;       /* bounded-buffer slots                       */
    int  work_a_ms;      /* mean time group A spends outside the CS    */
    int  work_b_ms;      /* mean time group B spends outside the CS    */
    int  cs_ms;          /* mean time spent inside the CS              */
    long duration_ms;    /* simulated run length, 0 = until stopped    */
    double speed;        /* simulated ms per real ms                   */
    unsigned seed;
    bool force_deadlock; /* philosophers: everyone starts at once      */
    bool json;           /* JSON lines instead of readable text        */
    bool control;        /* accept commands on stdin                   */
} config_t;

typedef enum { CFG_RUN, CFG_EXIT_OK, CFG_ERROR } cfg_result_t;

/* Parse argv into cfg. Prints help or an error message when needed. */
cfg_result_t config_parse(int argc, char **argv, config_t *cfg);

#endif
