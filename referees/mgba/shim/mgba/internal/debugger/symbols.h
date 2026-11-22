/* SPDX-License-Identifier: MPL-2.0
 * Stands in for an mGBA header (Copyright (c) Jeffrey Pfau, MPL-2.0); see referees/README.md. */
/* Stand-in for mGBA's debugger/symbols.h, which the pinned tree's decoder includes but the
 * fetched tree does not carry: the one declaration decoder.c uses. */
#pragma once
#include <stdint.h>
struct mDebuggerSymbols;
const char* mDebuggerSymbolReverseLookup(const struct mDebuggerSymbols*, uint32_t value, int segment);
