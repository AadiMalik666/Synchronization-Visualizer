# Synchronization Visualizer
#   make         build the engine        make run     build and open the GUI
#   make test    run all tests           make tsan    build with ThreadSanitizer
#   make clean   remove build output

CC       ?= gcc
CFLAGS   ?= -O2 -g
CPPFLAGS += -Iinclude -D_POSIX_C_SOURCE=200809L
WARN     := -std=c11 -Wall -Wextra -Wshadow -Wconversion
PYTHON   ?= python3

BUILD := build
SRC   := $(wildcard src/*.c)
OBJ   := $(SRC:src/%.c=$(BUILD)/%.o)
BIN   := $(BUILD)/syncviz

.PHONY: all run test tsan clean

all: $(BIN)

$(BIN): $(OBJ)
	$(CC) $(CFLAGS) $(LDFLAGS) -pthread -o $@ $^

$(BUILD)/%.o: src/%.c | $(BUILD)
	$(CC) $(CPPFLAGS) $(CFLAGS) $(WARN) -pthread -MMD -MP -c -o $@ $<

$(BUILD)/test_unit: tests/test_unit.c src/deadlock.c src/simclock.c | $(BUILD)
	$(CC) $(CPPFLAGS) $(CFLAGS) $(WARN) -pthread -o $@ $^

$(BUILD):
	mkdir -p $(BUILD)

run: $(BIN)
	$(PYTHON) gui/app.py

test: $(BIN) $(BUILD)/test_unit
	$(BUILD)/test_unit
	$(PYTHON) tests/run_tests.py

tsan: | $(BUILD)
	$(CC) $(CPPFLAGS) -O1 -g -fsanitize=thread $(WARN) -pthread \
		-o $(BUILD)/syncviz-tsan $(SRC)

clean:
	rm -rf $(BUILD)

-include $(OBJ:.o=.d)
