/* problems.h - the three classic synchronization problems. */
#ifndef PROBLEMS_H
#define PROBLEMS_H

#include <stdio.h>
#include "config.h"

typedef struct {
    void  (*setup)(const config_t *cfg);   /* register threads, objects  */
    void *(*thread)(void *tid);            /* body; arg = int thread id  */
    void  (*snapshot)(FILE *out);          /* shared state as JSON       */
    int   (*thread_count)(const config_t *cfg);
} problem_ops_t;

extern const problem_ops_t producer_consumer_ops;
extern const problem_ops_t readers_writers_ops;
extern const problem_ops_t dining_philosophers_ops;

#endif
