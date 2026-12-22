"""Problems, strategies, parameters and the code shown in the Code tab.

Code lines are (text, keys). A key is "operation:object" as printed by the
engine, with digits removed, and links the line to the running thread."""

_SEM_PC = {
    "producer": [
        ("while (true) {", ""),
        ("    item = produce();", "produce:"),
        ("    sem_wait(&empty);     // wait for a free slot",
         "wait:empty acquire:empty"),
        ("    sem_wait(&mutex);     // lock the buffer",
         "wait:mutex acquire:mutex"),
        ("    buffer[in] = item;", "insert:buffer"),
        ("    in = (in + 1) % N;", "leave:buffer"),
        ("    sem_post(&mutex);     // unlock", "post:mutex"),
        ("    sem_post(&full);      // one more item", "post:full"),
        ("}", "")],
    "consumer": [
        ("while (true) {", ""),
        ("    sem_wait(&full);      // wait for an item",
         "wait:full acquire:full"),
        ("    sem_wait(&mutex);     // lock the buffer",
         "wait:mutex acquire:mutex"),
        ("    item = buffer[out];", "remove:buffer"),
        ("    out = (out + 1) % N;", "leave:buffer"),
        ("    sem_post(&mutex);     // unlock", "post:mutex"),
        ("    sem_post(&empty);     // one more free slot", "post:empty"),
        ("    consume(item);", "consume:"),
        ("}", "")],
}
_MON_PC = {
    "producer": [
        ("while (true) {", ""),
        ("    item = produce();", "produce:"),
        ("    pthread_mutex_lock(&lock);", "wait:lock acquire:lock"),
        ("    while (count == N)", ""),
        ("        pthread_cond_wait(&not_full, &lock);",
         "cond_wait:not_full cond_wake:not_full"),
        ("    buffer[in] = item; count++;", "insert:buffer leave:buffer"),
        ("    pthread_cond_signal(&not_empty);", "signal:not_empty"),
        ("    pthread_mutex_unlock(&lock);", "unlock:lock"),
        ("}", "")],
    "consumer": [
        ("while (true) {", ""),
        ("    pthread_mutex_lock(&lock);", "wait:lock acquire:lock"),
        ("    while (count == 0)", ""),
        ("        pthread_cond_wait(&not_empty, &lock);",
         "cond_wait:not_empty cond_wake:not_empty"),
        ("    item = buffer[out]; count--;", "remove:buffer leave:buffer"),
        ("    pthread_cond_signal(&not_full);", "signal:not_full"),
        ("    pthread_mutex_unlock(&lock);", "unlock:lock"),
        ("    consume(item);", "consume:"),
        ("}", "")],
}
_NONE_PC = {
    "producer": [
        ("while (true) {", ""),
        ("    item = produce();", "produce:"),
        ("    while (count == N) ;   // busy wait", "spin:count"),
        ("    local = count;         // may become stale", "read:count"),
        ("    buffer[in] = item;     // RACE: slot may be taken", ""),
        ("    count = local + 1;     // RACE: lost update",
         "insert:buffer leave:buffer"),
        ("}", "")],
    "consumer": [
        ("while (true) {", ""),
        ("    while (count == 0) ;   // busy wait", "spin:count"),
        ("    local = count;         // may become stale", "read:count"),
        ("    item = buffer[out];    // RACE: slot may be empty", ""),
        ("    count = local - 1;     // RACE: lost update",
         "remove:buffer leave:buffer"),
        ("    consume(item);", "consume:"),
        ("}", "")],
}


def _reader(gate):
    before = after = []
    if gate:
        before = [("    sem_wait(&%s);" % gate,
                   "wait:%s acquire:%s" % (gate, gate))]
        after = [("    sem_post(&%s);" % gate, "post:%s" % gate)]
    return ([("while (true) {", ""), ("    do_other_work();", "work:")]
            + before + [
        ("    sem_wait(&rmutex);", "wait:rmutex acquire:rmutex"),
        ("    if (++read_count == 1)", "increment:read_count"),
        ("        sem_wait(&resource);   // first reader locks",
         "wait:resource acquire:resource"),
        ("    sem_post(&rmutex);", "post:rmutex")]
            + after + [
        ("    read(data);                // CRITICAL SECTION",
         "read_start:data read_end:data"),
        ("    sem_wait(&rmutex);", "wait:rmutex acquire:rmutex"),
        ("    if (--read_count == 0)", "decrement:read_count"),
        ("        sem_post(&resource);   // last reader unlocks",
         "post:resource"),
        ("    sem_post(&rmutex);", "post:rmutex"),
        ("}", "")])


_WRITE = [
    ("    sem_wait(&resource);", "wait:resource acquire:resource"),
    ("    write(data);               // CRITICAL SECTION",
     "write_start:data write_end:data"),
    ("    sem_post(&resource);", "post:resource")]
_TOP = [("while (true) {", ""), ("    do_other_work();", "work:")]

_WRITERS = {
    "readers-pref": _TOP + _WRITE + [("}", "")],
    "writers-pref": _TOP + [
        ("    sem_wait(&wmutex);", "wait:wmutex acquire:wmutex"),
        ("    if (++write_count == 1)", "increment:write_count"),
        ("        sem_wait(&read_try);   // hold back new readers",
         "wait:read_try acquire:read_try"),
        ("    sem_post(&wmutex);", "post:wmutex")] + _WRITE + [
        ("    sem_wait(&wmutex);", "wait:wmutex acquire:wmutex"),
        ("    if (--write_count == 0)", "decrement:write_count"),
        ("        sem_post(&read_try);", "post:read_try"),
        ("    sem_post(&wmutex);", "post:wmutex"), ("}", "")],
    "fair": _TOP + [
        ("    sem_wait(&queue);          // stand in line",
         "wait:queue acquire:queue"),
        _WRITE[0],
        ("    sem_post(&queue);", "post:queue")] + _WRITE[1:] + [("}", "")],
}


def _philosopher(first, second, room=False):
    lines = [("while (true) {", ""), ("    think();", "think:")]
    if room:
        lines.append(("    sem_wait(&room);         // at most N-1 seated",
                      "wait:room acquire:room"))
    lines += [
        ("    sem_wait(&fork[%s]);" % first,
         "wait:fork acquire:fork take:fork"),
        ("    sem_wait(&fork[%s]);" % second,
         "wait:fork acquire:fork take:fork"),
        ("    eat();                   // CRITICAL SECTION", "eat: finish:"),
        ("    sem_post(&fork[%s]);" % second, "put:fork post:fork"),
        ("    sem_post(&fork[%s]);" % first, "put:fork post:fork")]
    if room:
        lines.append(("    sem_post(&room);", "post:room"))
    return {"philosopher": lines + [("}", "")]}


_MON_DP = {"philosopher": [
    ("while (true) {", ""),
    ("    think();", "think:"),
    ("    pthread_mutex_lock(&lock);", "wait:lock acquire:lock"),
    ("    state[i] = HUNGRY;  test(i);", ""),
    ("    while (state[i] != EATING)", ""),
    ("        pthread_cond_wait(&self[i], &lock);",
     "cond_wait:self cond_wake:self"),
    ("    pthread_mutex_unlock(&lock);", "unlock:lock"),
    ("    eat();                   // CRITICAL SECTION", "eat: finish:"),
    ("    pthread_mutex_lock(&lock);", "wait:lock acquire:lock"),
    ("    state[i] = THINKING;     // puts down both forks", "put:forks"),
    ("    test(LEFT); test(RIGHT); // wake hungry neighbours",
     "signal:self"),
    ("    pthread_mutex_unlock(&lock);", "unlock:lock"),
    ("}", "")]}

# A parameter is (engine option, label, minimum, maximum, default, step).
PROBLEMS = {
    "pc": {
        "title": "Producer–Consumer",
        "params": [("--a", "Producers", 1, 8, 3, 1),
                   ("--b", "Consumers", 1, 8, 3, 1),
                   ("--capacity", "Buffer slots", 1, 12, 5, 1),
                   ("--work-a", "Produce time (ms)", 100, 4000, 1200, 100),
                   ("--work-b", "Consume time (ms)", 100, 4000, 1200, 100),
                   ("--cs", "Critical section (ms)", 100, 2000, 500, 100)],
        "strategies": {
            "semaphore": ("Semaphores", _SEM_PC,
                "Counting semaphores track free and filled slots; a binary "
                "semaphore protects the buffer."),
            "monitor": ("Monitor", _MON_PC,
                "One mutex with two condition variables. Threads sleep "
                "until the buffer changes."),
            "none": ("No synchronization", _NONE_PC,
                "Deliberately wrong. Threads overwrite each other's items "
                "and updates to the counter are lost."),
        }},
    "rw": {
        "title": "Readers–Writers",
        "params": [("--a", "Readers", 1, 8, 4, 1),
                   ("--b", "Writers", 1, 8, 2, 1),
                   ("--work-a", "Reader rest (ms)", 100, 4000, 1000, 100),
                   ("--work-b", "Writer rest (ms)", 100, 4000, 1000, 100),
                   ("--cs", "Access time (ms)", 100, 2000, 700, 100)],
        "strategies": {
            "readers-pref": ("Readers preference",
                {"reader": _reader(None), "writer": _WRITERS["readers-pref"]},
                "Readers enter whenever another reader is inside. Writers "
                "can starve."),
            "writers-pref": ("Writers preference",
                {"reader": _reader("read_try"),
                 "writer": _WRITERS["writers-pref"]},
                "A waiting writer holds back new readers. Readers can "
                "starve."),
            "fair": ("Fair queue",
                {"reader": _reader("queue"), "writer": _WRITERS["fair"]},
                "Everyone passes through one queue semaphore, so neither "
                "group can keep overtaking the other."),
        }},
    "dp": {
        "title": "Dining Philosophers",
        "params": [("--a", "Philosophers", 2, 8, 5, 1),
                   ("--work-a", "Thinking time (ms)", 100, 4000, 1000, 100),
                   ("--cs", "Eating time (ms)", 100, 2000, 800, 100)],
        "strategies": {
            "naive": ("Naive (can deadlock)", _philosopher("left", "right"),
                "Everyone takes the left fork first. If all do so at once, "
                "they wait for each other forever."),
            "ordered": ("Resource ordering", _philosopher("low", "high"),
                "Always take the lower-numbered fork first. A circular "
                "wait becomes impossible."),
            "waiter": ("Waiter", _philosopher("left", "right", True),
                "Only N-1 philosophers may reach for forks, so at least "
                "one can always eat."),
            "monitor": ("Monitor", _MON_DP,
                "Tanenbaum's solution: take both forks together, or wait "
                "holding none."),
        }},
}


def current_line(code, path):
    """Index of the code line a thread is at, given its recent operations.

    A lock may appear twice (entry and exit), so each operation is matched
    to the next suitable line, searching forward and wrapping around."""
    line = 0
    for op, obj in path:
        key = op + ":" + obj.rstrip("0123456789")
        # Only a new wait or put moves past a line with the same key.
        start = line + 1 if op in ("wait", "put") else line
        for i in range(len(code)):
            j = (start + i) % len(code)
            if key in code[j][1].split():
                line = j
                break
    return line
