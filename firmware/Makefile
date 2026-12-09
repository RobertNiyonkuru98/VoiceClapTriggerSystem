# Host-side build & tests for the portable core.  Usage:  make -C firmware test
CC      ?= gcc
CFLAGS  ?= -std=c99 -O1 -g -Wall -Wextra -Wpedantic -Werror
SAN     ?= -fsanitize=address,undefined -fno-omit-frame-pointer
BUILD   := build

.PHONY: test lib clean
test: $(BUILD)/test_core
	$(BUILD)/test_core

$(BUILD)/test_core: tests/test_core.c core/mteas_core.c core/mteas_core.h
	@mkdir -p $(BUILD)
	$(CC) $(CFLAGS) $(SAN) tests/test_core.c core/mteas_core.c -lm -o $@

# shared library used by tests/test_firmware_parity.py (C vs Python)
lib: $(BUILD)/libmteas_core.so
$(BUILD)/libmteas_core.so: core/mteas_core.c core/mteas_core.h
	@mkdir -p $(BUILD)
	$(CC) $(CFLAGS) -fPIC -shared core/mteas_core.c -o $@

clean:
	rm -rf $(BUILD)
