/* rng.h - small per-thread random generator (xorshift32).
 * rand() shares hidden state between threads, so each thread owns one. */
#ifndef RNG_H
#define RNG_H

#include <stdint.h>

typedef struct { uint32_t s; } rng_t;

static inline void rng_seed(rng_t *r, unsigned seed, int tid)
{
    r->s = ((seed + 1u) * 2654435761u) ^ (((uint32_t)tid + 1u) * 40503u);
    if (r->s == 0)
        r->s = 1;
}

/* Random duration between 50% and 150% of the mean. */
static inline double rng_around(rng_t *r, int mean_ms)
{
    r->s ^= r->s << 13;
    r->s ^= r->s >> 17;
    r->s ^= r->s << 5;
    return mean_ms * (0.5 + (r->s % 1000) / 1000.0);
}

#endif
