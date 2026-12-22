/* trace.c - see trace.h */
#include "trace.h"
#include "simclock.h"

#include <pthread.h>

#define MAX_OBJECTS 24

typedef struct {
    char name[16];
    const char *role;
    tstate_t state;
    double wait_since;
    double wait_total, wait_max;
    long waits, ops;
} thread_info_t;

typedef struct {
    char name[16];
    const char *kind;
    int value;
} object_info_t;

static const char *const state_name[] = {
    "working", "waiting", "critical", "exiting"
};

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static const config_t *cfg;
static snapshot_fn snapshot;
static thread_info_t threads[MAX_THREADS];
static object_info_t objects[MAX_OBJECTS];
static int n_threads, n_objects;
static long seq, anomalies;
static bool closed, deadlocked;
static double end_time;

void trace_init(const config_t *c, snapshot_fn fn)
{
    cfg = c;
    snapshot = fn;
}

int trace_add_thread(const char *name, const char *role)
{
    thread_info_t *t = &threads[n_threads];
    snprintf(t->name, sizeof t->name, "%s", name);
    t->role = role;
    return n_threads++;
}

int trace_add_object(const char *name, const char *kind, int value)
{
    object_info_t *o = &objects[n_objects];
    snprintf(o->name, sizeof o->name, "%s", name);
    o->kind = kind;
    o->value = value;
    return n_objects++;
}

void trace_header(void)
{
    if (!cfg->json) {
        printf("%s / %s: %d threads\n\n", cfg->problem_name,
               cfg->strategy_name, n_threads);
        return;
    }
    printf("{\"ev\":\"start\",\"problem\":\"%s\",\"strategy\":\"%s\","
           "\"capacity\":%d,\"threads\":[",
           cfg->problem_name, cfg->strategy_name, cfg->capacity);
    for (int i = 0; i < n_threads; i++)
        printf("%s{\"name\":\"%s\",\"role\":\"%s\"}", i ? "," : "",
               threads[i].name, threads[i].role);
    printf("],\"objects\":[");
    for (int i = 0; i < n_objects; i++)
        printf("%s{\"name\":\"%s\",\"kind\":\"%s\",\"value\":%d}",
               i ? "," : "", objects[i].name, objects[i].kind,
               objects[i].value);
    printf("],\"shared\":{");
    snapshot(stdout);
    printf("}}\n");
    fflush(stdout);
}

bool trace_begin_nogate(void)
{
    pthread_mutex_lock(&lock);
    if (closed) {
        pthread_mutex_unlock(&lock);
        return false;
    }
    return true;
}

bool trace_begin(void)
{
    simclock_gate();            /* never wait at the gate holding lock */
    return trace_begin_nogate();
}

void trace_end(void)
{
    fflush(stdout);
    pthread_mutex_unlock(&lock);
}

void trace_object_add(int obj, int delta) { objects[obj].value += delta; }

tstate_t trace_state(int tid) { return threads[tid].state; }

static void finish_wait(thread_info_t *t, double now)
{
    double w = now - t->wait_since;
    t->wait_total += w;
    if (w > t->wait_max)
        t->wait_max = w;
}

static void change_state(thread_info_t *t, tstate_t next, double now)
{
    if (next == ST_KEEP || next == t->state)
        return;
    if (t->state == ST_WAITING)
        finish_wait(t, now);
    if (next == ST_WAITING) {
        t->wait_since = now;
        t->waits++;
    }
    if (next == ST_CRITICAL)
        t->ops++;
    t->state = next;
}

void trace_write(int tid, const char *op, const char *obj,
                 tstate_t state, const char *note)
{
    thread_info_t *t = &threads[tid];
    double now = simclock_now();
    change_state(t, state, now);
    seq++;
    if (!cfg->json) {
        printf("[%8.3fs] %-4s %-11s %-11s %-9s %s\n", now / 1000, t->name,
               op, obj, state_name[t->state], note);
        return;
    }
    printf("{\"ev\":\"op\",\"seq\":%ld,\"t\":%.1f,\"tid\":%d,\"op\":\"%s\","
           "\"obj\":\"%s\",\"state\":\"%s\",\"note\":\"%s\",\"values\":[",
           seq, now, tid, op, obj, state_name[t->state], note);
    for (int i = 0; i < n_objects; i++)
        printf("%s%d", i ? "," : "", objects[i].value);
    printf("],\"shared\":{");
    snapshot(stdout);
    printf("}}\n");
}

void trace_anomaly(int tid, const char *kind, const char *note)
{
    double now = simclock_now();
    anomalies++;
    if (kind[0] == 'd')         /* "deadlock" */
        deadlocked = true;
    if (cfg->json)
        printf("{\"ev\":\"anomaly\",\"t\":%.1f,\"tid\":%d,\"kind\":\"%s\","
               "\"note\":\"%s\"}\n", now, tid, kind, note);
    else
        printf("[%8.3fs] %-4s *** %s: %s\n", now / 1000,
               threads[tid].name, kind, note);
}

void trace_tick(void)
{
    if (!cfg->json || !trace_begin_nogate())
        return;
    printf("{\"ev\":\"tick\",\"t\":%.1f}\n", simclock_now());
    trace_end();
}

void trace_close(void)
{
    pthread_mutex_lock(&lock);
    if (!closed) {
        closed = true;
        end_time = simclock_now();
        /* Count waits still in progress, or starvation would be hidden. */
        for (int i = 0; i < n_threads; i++)
            if (threads[i].state == ST_WAITING)
                finish_wait(&threads[i], end_time);
    }
    pthread_mutex_unlock(&lock);
}

void trace_summary(void)
{
    long ops = 0;
    for (int i = 0; i < n_threads; i++)
        ops += threads[i].ops;
    double secs = end_time / 1000;
    double rate = secs > 0 ? (double)ops / secs : 0;

    if (cfg->json) {
        printf("{\"ev\":\"summary\",\"t\":%.1f,\"ops\":%ld,"
               "\"throughput\":%.3f,\"anomalies\":%ld,\"deadlock\":%s,"
               "\"threads\":[", end_time, ops, rate, anomalies,
               deadlocked ? "true" : "false");
        for (int i = 0; i < n_threads; i++) {
            const thread_info_t *t = &threads[i];
            printf("%s{\"name\":\"%s\",\"role\":\"%s\",\"ops\":%ld,"
                   "\"waits\":%ld,\"wait_total\":%.1f,\"wait_max\":%.1f}",
                   i ? "," : "", t->name, t->role, t->ops, t->waits,
                   t->wait_total, t->wait_max);
        }
        printf("],\"shared\":{");
        snapshot(stdout);
        printf("}}\n");
    } else {
        printf("\n%-6s %-12s %6s %14s %14s\n", "Thread", "Role", "Ops",
               "Avg wait (ms)", "Max wait (ms)");
        for (int i = 0; i < n_threads; i++) {
            const thread_info_t *t = &threads[i];
            printf("%-6s %-12s %6ld %14.1f %14.1f\n", t->name, t->role,
                   t->ops, t->waits ? t->wait_total / (double)t->waits : 0.0,
                   t->wait_max);
        }
        printf("\nTime %.2f s | %ld critical sections | %.2f per second | "
               "anomalies %ld | deadlock %s\n", secs, ops, rate, anomalies,
               deadlocked ? "YES" : "no");
    }
    fflush(stdout);
}
