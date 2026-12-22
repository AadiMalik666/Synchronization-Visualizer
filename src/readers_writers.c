/* readers_writers.c - many readers or one writer, with three policies:
 *   readers-pref  first readers-writers solution; writers can starve
 *   writers-pref  second solution; readers can starve
 *   fair          a queue semaphore makes both groups line up together */
#include "problems.h"
#include "rng.h"
#include "simclock.h"
#include "trace.h"
#include "tsync.h"

static const config_t *cfg;

static int read_count;       /* readers counted by the protocol           */
static int write_count;      /* writers interested (writers-pref only)    */
static int active_readers, active_writers;
static int version;          /* the shared data                           */

/* resource must be a semaphore, not a mutex: the last reader releases it,
 * and that may be a different thread from the first reader who took it. */
static tsem_t resource, rmutex, wmutex, read_try, queue;

static int thread_count(const config_t *c) { return c->group_a + c->group_b; }

static void setup(const config_t *c)
{
    char name[16];
    cfg = c;
    for (int i = 0; i < c->group_a; i++) {
        snprintf(name, sizeof name, "R%d", i + 1);
        trace_add_thread(name, "reader");
    }
    for (int i = 0; i < c->group_b; i++) {
        snprintf(name, sizeof name, "W%d", i + 1);
        trace_add_thread(name, "writer");
    }
    tsem_init(&resource, "resource", 1);
    tsem_init(&rmutex, "rmutex", 1);
    if (c->strategy == STRAT_RW_WRITERS) {
        tsem_init(&wmutex, "wmutex", 1);
        tsem_init(&read_try, "read_try", 1);
    } else if (c->strategy == STRAT_RW_FAIR) {
        tsem_init(&queue, "queue", 1);
    }
}

static void snapshot(FILE *f)
{
    fprintf(f, "\"readers\":%d,\"writers\":%d,\"read_count\":%d,"
            "\"write_count\":%d,\"version\":%d",
            active_readers, active_writers, read_count, write_count, version);
}

/* Change a protocol counter and return its new value, or -1 on shutdown. */
static int adjust(int tid, int *counter, int delta, const char *name)
{
    char note[32];
    if (!trace_begin())
        return -1;
    *counter += delta;
    int now = *counter;
    snprintf(note, sizeof note, "%s = %d", name, now);
    trace_write(tid, delta > 0 ? "increment" : "decrement", name, ST_KEEP,
                note);
    trace_end();
    return now;
}

/* Use the resource itself: start event, sleep, end event. */
static bool access_data(int tid, bool is_writer, double cs)
{
    char note[32];
    if (!trace_begin())
        return false;
    if (is_writer)
        active_writers++;
    else
        active_readers++;
    snprintf(note, sizeof note, "version %d",
             is_writer ? version + 1 : version);
    trace_write(tid, is_writer ? "write_start" : "read_start", "data",
                ST_CRITICAL, note);
    trace_end();

    if (!simclock_sleep(cs) || !trace_begin())
        return false;
    if (is_writer) {
        version++;
        active_writers--;
    } else {
        active_readers--;
    }
    trace_write(tid, is_writer ? "write_end" : "read_end", "data",
                ST_EXITING, "");
    trace_end();
    return true;
}

/* ---- reader ---------------------------------------------------------- */

static bool reader(int tid, double cs)
{
    /* Optional outer gate: this is what separates the three policies. */
    tsem_t *gate = cfg->strategy == STRAT_RW_WRITERS ? &read_try
                 : cfg->strategy == STRAT_RW_FAIR    ? &queue : NULL;
    int n;

    if (gate && !tsem_wait(gate, tid))
        return false;
    if (!tsem_wait(&rmutex, tid))
        return false;
    if ((n = adjust(tid, &read_count, +1, "read_count")) < 0)
        return false;
    if (n == 1 && !tsem_wait(&resource, tid))   /* first reader locks */
        return false;
    tsem_post(&rmutex, tid);
    if (gate)
        tsem_post(gate, tid);

    if (!access_data(tid, false, cs))
        return false;

    if (!tsem_wait(&rmutex, tid))
        return false;
    if ((n = adjust(tid, &read_count, -1, "read_count")) < 0)
        return false;
    if (n == 0)                                 /* last reader unlocks */
        tsem_post(&resource, tid);
    tsem_post(&rmutex, tid);
    return true;
}

/* ---- writer ---------------------------------------------------------- */

static bool writer(int tid, double cs)
{
    bool pref = cfg->strategy == STRAT_RW_WRITERS;
    bool fair = cfg->strategy == STRAT_RW_FAIR;
    int n;

    if (pref) {
        if (!tsem_wait(&wmutex, tid))
            return false;
        if ((n = adjust(tid, &write_count, +1, "write_count")) < 0)
            return false;
        if (n == 1 && !tsem_wait(&read_try, tid)) /* stop new readers */
            return false;
        tsem_post(&wmutex, tid);
    }
    if (fair && !tsem_wait(&queue, tid))
        return false;
    if (!tsem_wait(&resource, tid))
        return false;
    if (fair)
        tsem_post(&queue, tid);

    if (!access_data(tid, true, cs))
        return false;
    tsem_post(&resource, tid);

    if (pref) {
        if (!tsem_wait(&wmutex, tid))
            return false;
        if ((n = adjust(tid, &write_count, -1, "write_count")) < 0)
            return false;
        if (n == 0)                             /* let readers in again */
            tsem_post(&read_try, tid);
        tsem_post(&wmutex, tid);
    }
    return true;
}

static void *thread_main(void *arg)
{
    int tid = *(int *)arg;
    bool is_writer = tid >= cfg->group_a;
    rng_t rng;
    rng_seed(&rng, cfg->seed, tid);

    for (;;) {
        if (!trace_begin())
            return NULL;
        trace_write(tid, "work", "", ST_WORKING, "");
        trace_end();
        if (!simclock_sleep(rng_around(&rng, is_writer ? cfg->work_b_ms
                                                       : cfg->work_a_ms)))
            return NULL;
        double cs = rng_around(&rng, cfg->cs_ms);
        if (!(is_writer ? writer(tid, cs) : reader(tid, cs)))
            return NULL;
    }
}

const problem_ops_t readers_writers_ops = {
    setup, thread_main, snapshot, thread_count
};
