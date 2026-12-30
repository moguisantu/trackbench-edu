/*
 * Hosted, synthetic TBLOG/1 emitter. No hardware I/O.
 * Port tblog_format to your acquisition loop; send exactly the returned bytes.
 */
#include <inttypes.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

static int tblog_format(char *out, size_t capacity, uint32_t boot,
                        uint16_t seq, uint32_t t_ms, bool line,
                        int32_t left_mm_s, int32_t right_mm_s)
{
    int n;
    /* Match the replay tool's documented bounds. */
    if (left_mm_s < -1000000000L || left_mm_s > 1000000000L ||
        right_mm_s < -1000000000L || right_mm_s > 1000000000L)
        return -1;
    n = snprintf(out, capacity,
                 "{\"boot\":%" PRIu32 ",\"seq\":%" PRIu16 ",\"t_ms\":%" PRIu32
                 ",\"line\":%s,\"left_mm_s\":%" PRId32 ",\"right_mm_s\":%" PRId32 "}\n",
                 boot, seq, t_ms, line ? "true" : "false", left_mm_s, right_mm_s);
    return n < 0 || (size_t)n >= capacity ? -1 : n;
}

int main(void)
{
    unsigned i;
    char frame[160];
    for (i = 0; i < 4; ++i) {
        const int n = tblog_format(frame, sizeof frame, 8, (uint16_t)(65534u + i),
                                   UINT32_MAX - UINT32_C(19) + (uint32_t)i * UINT32_C(20),
                                   i != 1 && i != 2, 175, 180);
        if (n < 0 || fwrite(frame, 1, (size_t)n, stdout) != (size_t)n)
            return 1;
    }
    return fflush(stdout) == 0 ? 0 : 1;
}
