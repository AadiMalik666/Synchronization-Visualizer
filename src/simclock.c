/* simclock.c - see simclock.h */
#include "simclock.h"

#include <pthread.h>
#include <time.h>

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t  changed = PTHREAD_COND_INITIALIZER;
static double speed = 1.0;
static double base_sim, base_real;   /* simulated time at a real instant */
static bool paused, stepping, stopping;

static double real_ms(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1000.0 + (double)ts.tv_nsec / 1e6;
}

static bool running(void) { return !paused || stepping; }

static double now_locked(void)
{
    return running() ? base_sim + (real_ms() - base_real) * speed : base_sim;
}

/* Must run before speed, paused or stepping changes. */
static void rebase(void)
{
    base_sim = now_locked();
    base_real = real_ms();
}

void simclock_init(double s)
{
    speed = s;
    base_sim = 0;
    base_real = real_ms();
    paused = stepping = stopping = false;
}

double simclock_now(void)
{
    pthread_mutex_lock(&lock);
    double t = now_locked();
    pthread_mutex_unlock(&lock);
    return t;
}

void simclock_set_speed(double s)
{
    pthread_mutex_lock(&lock);
    rebase();
    speed = s;
    pthread_cond_broadcast(&changed);
    pthread_mutex_unlock(&lock);
}

static void set_mode(bool p, bool s)
{
    pthread_mutex_lock(&lock);
    rebase();
    paused = p;
    stepping = s;
    pthread_cond_broadcast(&changed);
    pthread_mutex_unlock(&lock);
}

void simclock_pause(void)  { set_mode(true, false); }
void simclock_resume(void) { set_mode(false, false); }
void simclock_step(void)   { set_mode(true, true); }

void simclock_stop(void)
{
    pthread_mutex_lock(&lock);
    stopping = true;
    pthread_cond_broadcast(&changed);
    pthread_mutex_unlock(&lock);
}

bool simclock_sleep(double sim_ms)
{
    pthread_mutex_lock(&lock);
    double deadline = now_locked() + sim_ms;
    while (!stopping) {
        double left = deadline - now_locked();
        if (left <= 0)
            break;
        if (!running()) {
            pthread_cond_wait(&changed, &lock);
            continue;
        }
        /* pthread_cond_timedwait() takes an absolute CLOCK_REALTIME. */
        struct timespec ts;
        clock_gettime(CLOCK_REALTIME, &ts);
        long long ns = ts.tv_nsec + (long long)(left / speed * 1e6) + 1;
        ts.tv_sec += (time_t)(ns / 1000000000LL);
        ts.tv_nsec = (long)(ns % 1000000000LL);
        pthread_cond_timedwait(&changed, &lock, &ts);
    }
    bool ok = !stopping;
    pthread_mutex_unlock(&lock);
    return ok;
}

void simclock_gate(void)
{
    pthread_mutex_lock(&lock);
    while (!stopping && !running())
        pthread_cond_wait(&changed, &lock);
    if (stepping) {            /* this operation uses up the single step */
        rebase();
        stepping = false;
    }
    pthread_mutex_unlock(&lock);
}
