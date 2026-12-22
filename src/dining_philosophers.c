/* dining_philosophers.c - N philosophers share N forks:
 *   naive    left fork, then right fork; can deadlock
 *   ordered  lower-numbered fork first; breaks circular wait
 *   waiter   at most N-1 philosophers may reach for forks
 *   monitor  Tanenbaum's solution: take both forks or neither */
#include "deadlock.h"
#include "problems.h"
#include "rng.h"
#include "simclock.h"
#include "trace.h"
#include "tsync.h"

static const config_t *cfg;

static int  owner[MAX_THREADS];        /* fork -> philosopher, or -1      */
static int  wants[MAX_THREADS];        /* philosopher -> fork, or -1      */
static long meals;
static bool deadlock_reported;

static tsem_t fork_sem[MAX_THREADS];
static tsem_t room;                    /* the waiter: N-1 seats           */

typedef enum { THINKING, HUNGRY, EATING } phil_t;
static phil_t   phil[MAX_THREADS];     /* protected by the monitor lock   */
static tmutex_t lock;
static tcond_t  self[MAX_THREADS];

static int left_fork(int p)  { return p; }
static int right_fork(int p) { return (p + 1) % cfg->group_a; }
static int left_of(int p)    { return (p + cfg->group_a - 1) % cfg->group_a; }
static int right_of(int p)   { return (p + 1) % cfg->group_a; }

static int thread_count(const config_t *c) { return c->group_a; }

static void setup(const config_t *c)
{
    char name[16];
    cfg = c;
    if (c->strategy == STRAT_DP_WAITER)
        tsem_init(&room, "room", (unsigned)c->group_a - 1);
    if (c->strategy == STRAT_DP_MONITOR)
        tmutex_init(&lock, "lock");
    for (int i = 0; i < c->group_a; i++) {
        snprintf(name, sizeof name, "Ph%d", i + 1);
        trace_add_thread(name, "philosopher");
        owner[i] = wants[i] = -1;
        if (c->strategy == STRAT_DP_MONITOR) {
            snprintf(name, sizeof name, "self%d", i + 1);
            tcond_init(&self[i], name);
        } else {
            snprintf(name, sizeof name, "fork%d", i + 1);
            tsem_init(&fork_sem[i], name, 1);
        }
    }
}

static void snapshot(FILE *f)
{
    fprintf(f, "\"owner\":[");
    for (int i = 0; i < cfg->group_a; i++)
        fprintf(f, "%s%d", i ? "," : "", owner[i]);
    fprintf(f, "],\"wants\":[");
    for (int i = 0; i < cfg->group_a; i++)
        fprintf(f, "%s%d", i ? "," : "", wants[i]);
    fprintf(f, "],\"meals\":%ld", meals);
}

/* Build the wait-for graph and report a cycle once. An edge p -> q exists
 * when p wants a fork that q owns. Caller is between begin and end. */
static void check_deadlock(int tid)
{
    int waits_for[MAX_THREADS], cycle[MAX_THREADS];
    if (deadlock_reported)
        return;
    for (int i = 0; i < cfg->group_a; i++)
        waits_for[i] = wants[i] >= 0 ? owner[wants[i]] : -1;
    int len = wfg_find_cycle(waits_for, cfg->group_a, cycle);
    if (len == 0)
        return;
    char note[128];
    int used = 0;
    for (int i = 0; i <= len; i++)
        used += snprintf(note + used, sizeof note - (size_t)used, "%sPh%d",
                         i ? " -> " : "", cycle[i % len] + 1);
    deadlock_reported = true;
    trace_anomaly(tid, "deadlock", note);
}

/* ---- semaphore-based strategies -------------------------------------- */

static bool take_fork(int tid, int f)
{
    if (!trace_begin_nogate())
        return false;
    wants[tid] = f;                /* new edge: may complete a cycle */
    check_deadlock(tid);
    trace_end();
    if (!tsem_wait(&fork_sem[f], tid) || !trace_begin_nogate())
        return false;
    wants[tid] = -1;
    owner[f] = tid;                /* others may already want this fork */
    trace_write(tid, "take", fork_sem[f].name, ST_KEEP, "");
    check_deadlock(tid);
    trace_end();
    return true;
}

static bool put_fork(int tid, int f)
{
    if (!trace_begin())
        return false;
    owner[f] = -1;                 /* clear ownership before releasing */
    trace_write(tid, "put", fork_sem[f].name, ST_KEEP, "");
    trace_end();
    tsem_post(&fork_sem[f], tid);
    return true;
}

static bool eat(int tid, double cs, bool take_both)
{
    if (!trace_begin())
        return false;
    if (take_both)
        owner[left_fork(tid)] = owner[right_fork(tid)] = tid;
    meals++;
    trace_write(tid, "eat", "", ST_CRITICAL, "has both forks");
    trace_end();
    if (!simclock_sleep(cs) || !trace_begin())
        return false;
    trace_write(tid, "finish", "", ST_EXITING, "");
    trace_end();
    return true;
}

static bool dine_with_semaphores(int tid, double cs)
{
    int first = left_fork(tid), second = right_fork(tid);
    if (cfg->strategy == STRAT_DP_ORDERED && first > second) {
        int tmp = first;
        first = second;
        second = tmp;
    }
    bool waiter = cfg->strategy == STRAT_DP_WAITER;

    if (waiter && !tsem_wait(&room, tid))
        return false;
    /* The pause between the forks makes the dangerous window visible. */
    if (!take_fork(tid, first) || !simclock_sleep(cs / 2) ||
        !take_fork(tid, second))
        return false;
    if (!eat(tid, cs, false))
        return false;
    if (!put_fork(tid, second) || !put_fork(tid, first))
        return false;
    if (waiter)
        tsem_post(&room, tid);
    return true;
}

/* ---- monitor strategy ------------------------------------------------ */

/* Let p eat if it is hungry and neither neighbour eats. Holds lock. */
static bool try_to_eat(int p)
{
    if (phil[p] == HUNGRY && phil[left_of(p)] != EATING &&
        phil[right_of(p)] != EATING) {
        phil[p] = EATING;
        return true;
    }
    return false;
}

static bool dine_with_monitor(int tid, double cs)
{
    bool ok = true;

    tmutex_lock(&lock, tid);
    phil[tid] = HUNGRY;
    try_to_eat(tid);
    while (ok && phil[tid] != EATING)
        ok = tcond_wait(&self[tid], &lock, tid);
    tmutex_unlock(&lock, tid);
    if (!ok || !eat(tid, cs, true))
        return false;

    tmutex_lock(&lock, tid);
    if (trace_begin()) {
        owner[left_fork(tid)] = owner[right_fork(tid)] = -1;
        trace_write(tid, "put", "forks", ST_KEEP, "both forks");
        trace_end();
    }
    phil[tid] = THINKING;
    if (try_to_eat(left_of(tid)))
        tcond_signal(&self[left_of(tid)], tid);
    if (try_to_eat(right_of(tid)))
        tcond_signal(&self[right_of(tid)], tid);
    tmutex_unlock(&lock, tid);
    return true;
}

static void *thread_main(void *arg)
{
    int tid = *(int *)arg;
    bool first_round = true;
    rng_t rng;
    rng_seed(&rng, cfg->seed, tid);

    for (;;) {
        double think = rng_around(&rng, cfg->work_a_ms);
        double cs = rng_around(&rng, cfg->cs_ms);
        if (first_round && cfg->force_deadlock) {
            think = cfg->work_a_ms;     /* everybody gets hungry together */
            cs = cfg->cs_ms;            /* and pauses equally long        */
        }
        first_round = false;

        if (!trace_begin())
            return NULL;
        trace_write(tid, "think", "", ST_WORKING, "");
        trace_end();
        if (!simclock_sleep(think))
            return NULL;
        if (!(cfg->strategy == STRAT_DP_MONITOR
                  ? dine_with_monitor(tid, cs)
                  : dine_with_semaphores(tid, cs)))
            return NULL;
    }
}

const problem_ops_t dining_philosophers_ops = {
    setup, thread_main, snapshot, thread_count
};
