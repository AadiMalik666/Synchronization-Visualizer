/* simclock.h - a pausable, scalable simulation clock.
 *
 * All delays and time stamps use simulated milliseconds, so the user can
 * slow down, speed up, pause or single-step without changing the logic. */
#ifndef SIMCLOCK_H
#define SIMCLOCK_H

#include <stdbool.h>

void   simclock_init(double speed);
double simclock_now(void);
void   simclock_set_speed(double speed);
void   simclock_pause(void);
void   simclock_resume(void);
void   simclock_step(void);          /* run until one more operation passes */
void   simclock_stop(void);          /* wake every sleeper for shutdown     */

/* Sleep for sim_ms simulated milliseconds. Returns false on shutdown. */
bool   simclock_sleep(double sim_ms);

/* Called before each traced operation: blocks while paused. */
void   simclock_gate(void);

#endif
