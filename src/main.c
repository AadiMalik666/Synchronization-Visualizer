/* main.c - starts the simulation, handles control input and shutdown. */
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "config.h"
#include "problems.h"
#include "simclock.h"
#include "trace.h"
#include "tsync.h"

static volatile sig_atomic_t interrupted;
static atomic_bool stop_requested;
static atomic_int  alive;              /* simulation threads still running */

static const problem_ops_t *const all_ops[] = {
    &producer_consumer_ops, &readers_writers_ops, &dining_philosophers_ops
};
static const problem_ops_t *ops;

static void on_sigint(int sig)
{
    (void)sig;
    interrupted = 1;
}

static void nap(long ms)
{
    struct timespec ts = { ms / 1000, (ms % 1000) * 1000000L };
    nanosleep(&ts, NULL);
}

static void *run_thread(void *arg)
{
    ops->thread(arg);
    atomic_fetch_sub(&alive, 1);
    return NULL;
}

static void run_command(const char *cmd)
{
    if (strcmp(cmd, "pause") == 0) {
        simclock_pause();
    } else if (strcmp(cmd, "resume") == 0) {
        simclock_resume();
    } else if (strcmp(cmd, "step") == 0) {
        simclock_step();
    } else if (strcmp(cmd, "stop") == 0) {
        atomic_store(&stop_requested, true);
    } else if (strncmp(cmd, "speed ", 6) == 0) {
        double s = atof(cmd + 6);
        if (s >= 0.1 && s <= 50)
            simclock_set_speed(s);
    }
}

/* Reads commands with read(), not fgets(): a thread blocked in stdio would
 * hold stdin's lock and could hang exit(). End of input means the GUI is
 * gone, so the engine stops too. */
static void *control_thread(void *arg)
{
    char line[64];
    size_t len = 0;
    char ch;
    (void)arg;
    while (read(STDIN_FILENO, &ch, 1) == 1) {
        if (ch == '\r')
            continue;
        if (ch != '\n') {
            if (len < sizeof line - 1)
                line[len++] = ch;
            continue;
        }
        line[len] = '\0';
        len = 0;
        run_command(line);
    }
    atomic_store(&stop_requested, true);
    return NULL;
}

int main(int argc, char **argv)
{
    config_t cfg;
    cfg_result_t r = config_parse(argc, argv, &cfg);
    if (r != CFG_RUN)
        return r == CFG_EXIT_OK ? EXIT_SUCCESS : EXIT_FAILURE;

    signal(SIGINT, on_sigint);
    ops = all_ops[cfg.problem];
    trace_init(&cfg, ops->snapshot);
    ops->setup(&cfg);
    trace_header();
    simclock_init(cfg.speed);

    pthread_t tid[MAX_THREADS];
    int id[MAX_THREADS];
    int n = ops->thread_count(&cfg);
    int started = 0;
    int status = EXIT_SUCCESS;
    for (; started < n; started++) {
        id[started] = started;
        atomic_fetch_add(&alive, 1);
        if (pthread_create(&tid[started], NULL, run_thread, &id[started])) {
            fprintf(stderr, "syncviz: cannot create thread %d\n", started);
            atomic_fetch_sub(&alive, 1);
            atomic_store(&stop_requested, true);
            status = EXIT_FAILURE;
            break;
        }
    }
    if (cfg.control) {
        pthread_t ctl;
        if (pthread_create(&ctl, NULL, control_thread, NULL) == 0)
            pthread_detach(ctl);
    }

    while (!interrupted && !atomic_load(&stop_requested) &&
           (cfg.duration_ms == 0 ||
            simclock_now() < (double)cfg.duration_ms)) {
        nap(25);
        trace_tick();
    }

    /* Shutdown: freeze the log, wake sleepers, then keep waking threads
     * blocked on a primitive (even deadlocked ones) until all have left. */
    trace_close();
    simclock_stop();
    while (atomic_load(&alive) > 0) {
        tsync_kick_all();
        nap(2);
    }
    for (int i = 0; i < started; i++)
        pthread_join(tid[i], NULL);

    trace_summary();
    tsync_destroy_all();
    return status;
}
