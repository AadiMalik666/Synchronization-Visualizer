# Synchronization Visualizer

Operating Systems semester project. It runs real POSIX threads that compete
for shared resources and shows live who is working, waiting, or inside the
critical section.

![Dining philosophers in deadlock](docs/screenshots/dp_deadlock.png)

| Member | Roll number |
|---|---|
| Muhammad Zia Ullah | 01-134242-155 |
| Abdul Ahad Razaq | 01-134242-154 |
| Muhammad Abdullah | 01-134242-058 |

## Problems and strategies

| Problem | Strategy | What it shows |
|---|---|---|
| Producer–Consumer (`pc`) | `semaphore` | counting semaphores and a binary mutex |
| | `monitor` | mutex with condition variables |
| | `none` | race conditions: lost updates, overwritten items |
| Readers–Writers (`rw`) | `readers-pref` | parallel reading; writers can starve |
| | `writers-pref` | writers go first; readers can starve |
| | `fair` | one queue for everybody |
| Dining Philosophers (`dp`) | `naive` | deadlock, detected with a wait-for graph |
| | `ordered` | prevention by resource ordering |
| | `waiter` | at most N-1 philosophers compete |
| | `monitor` | Tanenbaum's solution: both forks or none |

## Build and run (Ubuntu 22.04 or later)

    sudo apt install build-essential python3-tk
    make            # build the C engine
    make run        # open the GUI
    make test       # unit and integration tests
    make tsan       # optional: build with ThreadSanitizer

On Windows with Python 3 and MSYS2 gcc, double-click `run_windows.bat`.

## Using the GUI

1. Choose a problem and a strategy, and set the sliders.
2. Press **Start**. Slider changes apply at the next start; **Speed** applies
   at once.
3. Use **Pause** and **Step** to follow single operations.
4. Look at the tabs: **Timeline** (Gantt chart), **Code** (the line one thread
   is executing), **Event log**, **Statistics**, and **Compare** (all
   strategies with the same settings).

Keys: F5 start, F6 pause, F7 step, F8 stop.

## Using the command line

    build/syncviz pc --strategy monitor --a 2 --b 4 --capacity 3
    build/syncviz dp --force-deadlock --duration 5000
    build/syncviz --help

## How it works

    C engine (src/)                                  Python GUI (gui/)
    threads -> semaphores, monitors -> event log --> model -> drawings
                 ^                      JSON lines
                 +------ pause, resume, step, speed, stop ------ buttons

All synchronization happens in C. The GUI only draws the events it receives.

| File | Purpose |
|---|---|
| `src/main.c` | starts threads, reads commands, shuts down cleanly |
| `src/config.c` | command-line options |
| `src/producer_consumer.c`, `readers_writers.c`, `dining_philosophers.c` | the three problems |
| `src/tsync.c` | semaphores, mutexes, condition variables with logging |
| `src/trace.c` | ordered event log and statistics |
| `src/simclock.c` | clock that can pause, step and change speed |
| `src/deadlock.c` | cycle detection in the wait-for graph |
| `gui/` | window, animation, charts, engine connection |
| `tests/` | unit tests, test cases, independent trace checker |
| `samples/` | sample commands and outputs |

## Limitations

- POSIX semaphores do not promise first-come, first-served order, so `fair`
  prevents one group from overtaking forever but not every reordering.
- A deadlocked run is reported, not recovered; press Stop or Restart.
- The statistics measure simulated delays, not the raw cost of the primitives.
