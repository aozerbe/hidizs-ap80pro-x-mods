CC ?= cc
CFLAGS ?= -O2 -Wall
USB_CFLAGS := $(shell pkg-config --cflags libusb-1.0 2>/dev/null)
USB_LIBS := $(shell pkg-config --libs libusb-1.0 2>/dev/null)
ifeq ($(USB_LIBS),)
USB_LIBS := -lusb-1.0
endif

all: legacy_adb adb_probe

legacy_adb: legacy_adb.c
	$(CC) $(CFLAGS) $(USB_CFLAGS) -o $@ $< $(USB_LIBS)

adb_probe: adb_probe.c
	$(CC) $(CFLAGS) $(USB_CFLAGS) -o $@ $< $(USB_LIBS)

clean:
	rm -f legacy_adb adb_probe

.PHONY: all clean
