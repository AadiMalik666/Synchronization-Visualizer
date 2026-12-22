/* trace.h - totally ordered event log and per-thread statistics.
 *
 * Every visible change of shared state happens between trace_begin() and
 * trace_end(). The trace lock makes the snapshot in each event consistent
 * and puts events in one global order. It is held only for the instant of
 * the update; it does NOT provide the mutual exclusion being demonstrated,
 * because each critical section spans several events and a sleep. */
#ifndef TRACE_H
#define TRACE_H

#include <stdbool.h>
#include <stdio.h>
#include "config.h"

typedef enum {
    ST_WORKING,    /* outside the critical section                   */
    ST_WAITING,    /* trying to enter                                */
    ST_CRITICAL,   /* using the shared resource                      */
    ST_EXITING,    /* finished, running its exit protocol            */
    ST_KEEP        /* pass to trace_write(): leave the state as is   */
} tstate_t;

/* Writes the problem's shared state as the inside of a JSON object. */
typedef void (*snapshot_fn)(FILE *out);

void trace_init(const config_t *cfg, snapshot_fn snapshot);
int  trace_add_thread(const char *name, const char *role);
int  trace_add_object(const char *name, const char *kind, int value);
void trace_header(void);

bool trace_begin(void);          /* gate + lock; false once stopping      */
bool trace_begin_nogate(void);   /* same, but not held back by pause      */
void trace_end(void);

/* The functions below must be called between begin and end. */
void trace_object_add(int obj, int delta);
void trace_write(int tid, const char *op, const char *obj,
                 tstate_t state, const char *note);
void trace_anomaly(int tid, const char *kind, const char *note);
tstate_t trace_state(int tid);

void trace_tick(void);           /* publish the current simulated time    */
void trace_close(void);          /* freeze the log; begin() now fails     */
void trace_summary(void);        /* final statistics, after joining       */

#endif
