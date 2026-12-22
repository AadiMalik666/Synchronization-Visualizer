/* producer_consumer.c - bounded buffer with three strategies:
 *   semaphore  counting semaphores empty/full plus a binary mutex
 *   monitor    one lock with condition variables not_full/not_empty
 *   none       no synchronization, to demonstrate race conditions */
#include "problems.h"
#include "rng.h"
#include "simclock.h"
#include "trace.h"
#include "tsync.h"

static const config_t *cfg;

/* Shared state, changed only between trace_begin() and trace_end(). */
static int  buffer[MAX_CAPACITY];      /* 0 = empty slot */
static int  in, out, count;
static int  next_item;
static long produced, consumed;

static tsem_t empty, full, mutex;
static tmutex_t lock;
static tcond_t not_full, not_empty;

static int thread_count(const config_t *c) { return c->group_a + c->group_b; }

static void setup(const config_t *c)
{
    char name[16];
    cfg = c;
    for (int i = 0; i < c->group_a; i++) {
        snprintf(name, sizeof name, "P%d", i + 1);
        trace_add_thread(name, "producer");
    }
    for (int i = 0; i < c->group_b; i++) {
        snprintf(name, sizeof name, "C%d", i + 1);
        trace_add_thread(name, "consumer");
    }
    if (c->strategy == STRAT_PC_SEM) {
        tsem_init(&empty, "empty", (unsigned)c->capacity);
        tsem_init(&full, "full", 0);
        tsem_init(&mutex, "mutex", 1);
    } else if (c->strategy == STRAT_PC_MONITOR) {
        tmutex_init(&lock, "lock");
        tcond_init(&not_full, "not_full");
        tcond_init(&not_empty, "not_empty");
    }
}

static void snapshot(FILE *f)
{
    fprintf(f, "\"buffer\":[");
    for (int i = 0; i < cfg->capacity; i++)
        fprintf(f, "%s%d", i ? "," : "", buffer[i]);
    fprintf(f, "],\"in\":%d,\"out\":%d,\"count\":%d,\"produced\":%ld,"
            "\"consumed\":%ld", in, out, count, produced, consumed);
}

/* ---- buffer operations; caller must be inside the critical section --- */

static bool insert_item(int tid, int item)
{
    char note[32];
    if (!trace_begin())
        return false;
    buffer[in] = item;
    in = (in + 1) % cfg->capacity;
    count++;
    produced++;
    snprintf(note, sizeof note, "item %d", item);
    trace_write(tid, "insert", "buffer", ST_CRITICAL, note);
    trace_end();
    return true;
}

static bool remove_item(int tid)
{
    char note[32];
    if (!trace_begin())
        return false;
    int item = buffer[out];
    buffer[out] = 0;
    out = (out + 1) % cfg->capacity;
    count--;
    consumed++;
    snprintf(note, sizeof note, "item %d", item);
    trace_write(tid, "remove", "buffer", ST_CRITICAL, note);
    trace_end();
    return true;
}

static bool leave(int tid)
{
    if (!trace_begin())
        return false;
    trace_write(tid, "leave", "buffer", ST_EXITING, "");
    trace_end();
    return true;
}

/* ---- strategy: semaphores -------------------------------------------- */

static bool sem_transfer(int tid, int item, double cs, bool producer)
{
    tsem_t *need = producer ? &empty : &full;
    tsem_t *give = producer ? &full : &empty;

    /* Order matters: taking mutex first could block while holding it,
     * and then nobody could ever change the buffer (deadlock). */
    if (!tsem_wait(need, tid) || !tsem_wait(&mutex, tid))
        return false;
    if (!(producer ? insert_item(tid, item) : remove_item(tid)))
        return false;
    if (!simclock_sleep(cs) || !leave(tid))
        return false;
    tsem_post(&mutex, tid);
    tsem_post(give, tid);
    return true;
}

/* ---- strategy: monitor ----------------------------------------------- */

static bool mon_transfer(int tid, int item, double cs, bool producer)
{
    tcond_t *need = producer ? &not_full : &not_empty;
    tcond_t *give = producer ? &not_empty : &not_full;
    int blocked_at = producer ? cfg->capacity : 0;
    bool ok = true;

    tmutex_lock(&lock, tid);
    /* while, not if: the condition may be false again after waking. */
    while (ok && count == blocked_at)
        ok = tcond_wait(need, &lock, tid);
    ok = ok && (producer ? insert_item(tid, item) : remove_item(tid));
    ok = ok && simclock_sleep(cs) && leave(tid);
    if (ok)
        tcond_signal(give, tid);
    tmutex_unlock(&lock, tid);      /* always release, even on shutdown */
    return ok;
}

/* ---- strategy: none (deliberately wrong) ----------------------------- */

static bool unsafe_transfer(int tid, int item, double cs, bool producer)
{
    int blocked_at = producer ? cfg->capacity : 0;
    int local;
    char note[64];

    /* Step 1: read the counter, busy-waiting while we cannot proceed. */
    if (!trace_begin())
        return false;
    if (count == blocked_at)
        trace_write(tid, "spin", "count", ST_WAITING,
                    producer ? "buffer looks full" : "buffer looks empty");
    while (count == blocked_at) {
        trace_end();
        if (!simclock_sleep(40) || !trace_begin_nogate())
            return false;
    }
    local = count;
    snprintf(note, sizeof note, "read count = %d", local);
    trace_write(tid, "read", "count", ST_CRITICAL, note);
    trace_end();

    /* Step 2: the race window. Another thread may change count now. */
    if (!simclock_sleep(cs) || !trace_begin())
        return false;

    /* Step 3: write back a result computed from the stale value. */
    if (producer) {
        if (buffer[in] != 0) {
            snprintf(note, sizeof note, "item %d overwritten by item %d",
                     buffer[in], item);
            trace_anomaly(tid, "overwrite", note);
        }
        buffer[in] = item;
        in = (in + 1) % cfg->capacity;
        produced++;
    } else {
        item = buffer[out];
        if (item == 0)
            trace_anomaly(tid, "empty_read", "consumed from an empty slot");
        buffer[out] = 0;
        out = (out + 1) % cfg->capacity;
        consumed++;
    }
    if (count != local) {
        snprintf(note, sizeof note, "count was %d, but %d was used", count,
                 local);
        trace_anomaly(tid, "lost_update", note);
    }
    count = producer ? local + 1 : local - 1;
    snprintf(note, sizeof note, "item %d, count = %d", item, count);
    trace_write(tid, producer ? "insert" : "remove", "buffer", ST_CRITICAL,
                note);
    trace_end();
    return leave(tid);
}

/* ---- thread body ----------------------------------------------------- */

static bool transfer(int tid, int item, double cs, bool producer)
{
    switch (cfg->strategy) {
    case STRAT_PC_SEM:     return sem_transfer(tid, item, cs, producer);
    case STRAT_PC_MONITOR: return mon_transfer(tid, item, cs, producer);
    default:               return unsafe_transfer(tid, item, cs, producer);
    }
}

/* Work outside the critical section: make an item, or use one up. */
static bool work(int tid, const char *op, int item, double ms)
{
    char note[32] = "";
    if (!trace_begin())
        return false;
    if (item)
        snprintf(note, sizeof note, "item %d", item);
    trace_write(tid, op, "", ST_WORKING, note);
    trace_end();
    return simclock_sleep(ms);
}

static int new_item(void)
{
    if (!trace_begin_nogate())
        return 0;
    int item = ++next_item;
    trace_end();
    return item;
}

static void *thread_main(void *arg)
{
    int tid = *(int *)arg;
    bool producer = tid < cfg->group_a;
    rng_t rng;
    rng_seed(&rng, cfg->seed, tid);

    bool ok = true;
    while (ok) {
        double cs = rng_around(&rng, cfg->cs_ms);
        if (producer) {
            int item = new_item();
            ok = work(tid, "produce", item, rng_around(&rng, cfg->work_a_ms))
                 && transfer(tid, item, cs, true);
        } else {
            ok = transfer(tid, 0, cs, false)
                 && work(tid, "consume", 0, rng_around(&rng, cfg->work_b_ms));
        }
    }
    return NULL;
}

const problem_ops_t producer_consumer_ops = {
    setup, thread_main, snapshot, thread_count
};
