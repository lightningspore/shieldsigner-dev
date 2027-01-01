# SPDX-License-Identifier: MIT
# Run from micropython/ so the firmware manifest resolves the same frozen files.
export BM_NATIVE_UI := 1
BUILD := $(abspath ../build/web/mp)
include $(abspath ../.tools/micropython)/py/mkenv.mk
CC = emcc
AR = emar
FROZEN_MANIFEST = ../simulator/web/manifest.py
MAKE_MANIFEST = $(PYTHON) $(abspath ../tools/freeze_manifest.py) $(TOP)/tools/makemanifest.py
QSTR_DEFS = qstrdefsport.h
QSTR_GLOBAL_DEPENDENCIES += ../simulator/web/Makefile
MICROPY_ROM_TEXT_COMPRESSION = 0
include $(TOP)/py/py.mk
CFLAGS += -DBM_FULL_PICO_LCD=1 -DBM_NATIVE_UI=1 -I. -I$(TOP) -I$(BUILD) \
  -I../.tools/secp256k1/include -I../build/web/regex -std=gnu11 -Os -DNDEBUG
vpath %.c ../simulator/web
SRC_C = browser.c shared/runtime/stdout_helpers.c extmod/modjson.c extmod/modbinascii.c extmod/modrandom.c \
        modcamera.c moddisplay.c modui.c modqr.c modregex.c modnativehash.c modunicode.c modmemory.c modsecp.c
SRC_QSTR += $(SRC_C)
OBJ = $(PY_O) $(addprefix $(BUILD)/,$(SRC_C:.c=.o))
all: $(BUILD)/libmicropython.a
include $(TOP)/py/mkrules.mk
