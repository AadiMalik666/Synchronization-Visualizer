/* deadlock.h - cycle detection in a wait-for graph. */
#ifndef DEADLOCK_H
#define DEADLOCK_H

/* waits_for[i] is the thread that thread i waits for, or -1. With at most
 * one outgoing edge per thread, following edges from each node suffices.
 * Stores the cycle in cycle[] (room for n) and returns its length, or 0. */
int wfg_find_cycle(const int *waits_for, int n, int *cycle);

#endif
