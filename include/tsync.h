/* tsync.h - traced wrappers around POSIX semaphores, mutexes and
 * condition variables. The real primitive does the blocking; the wrapper
 * only reports what happened. */
#ifndef TSYNC_H
#define TSYNC_H

#include <pthread.h>
#include <semaphore.h>
#include <stdbool.h>

typedef struct { sem_t sem;            int obj; char name[16]; } tsem_t;
typedef struct { pthread_mutex_t lock; int obj; char name[16]; } tmutex_t;
typedef struct { pthread_cond_t cond;  int obj; char name[16]; } tcond_t;

void tsem_init(tsem_t *s, const char *name, unsigned value);
bool tsem_wait(tsem_t *s, int tid);    /* P(); false = shutting down */
void tsem_post(tsem_t *s, int tid);    /* V()                        */

void tmutex_init(tmutex_t *m, const char *name);
void tmutex_lock(tmutex_t *m, int tid);
void tmutex_unlock(tmutex_t *m, int tid);

void tcond_init(tcond_t *c, const char *name);
/* Caller holds m, and still holds it on return. false = shutting down. */
bool tcond_wait(tcond_t *c, tmutex_t *m, int tid);
void tcond_signal(tcond_t *c, int tid);

void tsync_kick_all(void);     /* wake blocked threads during shutdown */
void tsync_destroy_all(void);

#endif
