/* tsync.c - see tsync.h
 *
 * Ordering rule: a release is logged in the same trace section that
 * performs it, and an acquire is logged after the primitive returns.
 * Therefore the log never shows an acquire before the release that
 * allowed it, and logged semaphore values never become negative. */
#include "tsync.h"
#include "trace.h"

#include <errno.h>

#define MAX_PRIMS 24

static tsem_t   *sems[MAX_PRIMS];
static tmutex_t *mutexes[MAX_PRIMS];
static tcond_t  *conds[MAX_PRIMS];
static int n_sems, n_mutexes, n_conds;

/* Waiting to enter counts as WAITING. Waiting inside an exit protocol
 * keeps its state, so it does not distort the waiting-time metric. */
static tstate_t wait_state(int tid)
{
    return trace_state(tid) == ST_WORKING ? ST_WAITING : ST_KEEP;
}

/* ---- semaphores ------------------------------------------------------ */

void tsem_init(tsem_t *s, const char *name, unsigned value)
{
    sem_init(&s->sem, 0, value);
    snprintf(s->name, sizeof s->name, "%s", name);
    s->obj = trace_add_object(name, "semaphore", (int)value);
    sems[n_sems++] = s;
}

bool tsem_wait(tsem_t *s, int tid)
{
    if (!trace_begin())
        return false;
    trace_write(tid, "wait", s->name, wait_state(tid), "");
    trace_end();

    while (sem_wait(&s->sem) == -1 && errno == EINTR)
        ;                                   /* retry if a signal hit us */

    if (!trace_begin_nogate())
        return false;
    trace_object_add(s->obj, -1);
    trace_write(tid, "acquire", s->name, ST_KEEP, "");
    trace_end();
    return true;
}

void tsem_post(tsem_t *s, int tid)
{
    if (!trace_begin())
        return;
    sem_post(&s->sem);
    trace_object_add(s->obj, +1);
    trace_write(tid, "post", s->name, ST_KEEP, "");
    trace_end();
}

/* ---- monitor lock ---------------------------------------------------- */

void tmutex_init(tmutex_t *m, const char *name)
{
    pthread_mutex_init(&m->lock, NULL);
    snprintf(m->name, sizeof m->name, "%s", name);
    m->obj = trace_add_object(name, "mutex", 1);
    mutexes[n_mutexes++] = m;
}

void tmutex_lock(tmutex_t *m, int tid)
{
    if (trace_begin()) {
        trace_write(tid, "wait", m->name, wait_state(tid), "");
        trace_end();
    }
    pthread_mutex_lock(&m->lock);
    if (trace_begin_nogate()) {
        trace_object_add(m->obj, -1);
        trace_write(tid, "acquire", m->name, ST_KEEP, "");
        trace_end();
    }
}

void tmutex_unlock(tmutex_t *m, int tid)
{
    bool traced = trace_begin();
    pthread_mutex_unlock(&m->lock);         /* always, even at shutdown */
    if (traced) {
        trace_object_add(m->obj, +1);
        trace_write(tid, "unlock", m->name, ST_KEEP, "");
        trace_end();
    }
}

/* ---- condition variables --------------------------------------------- */

void tcond_init(tcond_t *c, const char *name)
{
    pthread_cond_init(&c->cond, NULL);
    snprintf(c->name, sizeof c->name, "%s", name);
    c->obj = trace_add_object(name, "condition", 0);   /* value = waiters */
    conds[n_conds++] = c;
}

bool tcond_wait(tcond_t *c, tmutex_t *m, int tid)
{
    if (!trace_begin())
        return false;
    trace_object_add(c->obj, +1);
    trace_object_add(m->obj, +1);
    trace_write(tid, "cond_wait", c->name, wait_state(tid),
                "releases the lock and sleeps");
    trace_end();

    pthread_cond_wait(&c->cond, &m->lock);

    if (!trace_begin_nogate())
        return false;
    trace_object_add(c->obj, -1);
    trace_object_add(m->obj, -1);
    trace_write(tid, "cond_wake", c->name, ST_KEEP,
                "woke up holding the lock");
    trace_end();
    return true;
}

void tcond_signal(tcond_t *c, int tid)
{
    if (!trace_begin())
        return;
    pthread_cond_signal(&c->cond);
    trace_write(tid, "signal", c->name, ST_KEEP, "");
    trace_end();
}

/* ---- shutdown -------------------------------------------------------- */

/* Called repeatedly after trace_close(): every wait then returns false. */
void tsync_kick_all(void)
{
    for (int i = 0; i < n_sems; i++)
        sem_post(&sems[i]->sem);
    for (int i = 0; i < n_conds; i++)
        pthread_cond_broadcast(&conds[i]->cond);
}

void tsync_destroy_all(void)
{
    for (int i = 0; i < n_sems; i++)
        sem_destroy(&sems[i]->sem);
    for (int i = 0; i < n_conds; i++)
        pthread_cond_destroy(&conds[i]->cond);
    for (int i = 0; i < n_mutexes; i++)
        pthread_mutex_destroy(&mutexes[i]->lock);
}
