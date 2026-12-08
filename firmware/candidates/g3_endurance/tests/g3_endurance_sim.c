/* G3 endurance candidate: host-side virtual-time simulation of the REAL session core.
 *
 * Compiles the candidate g1.c + acquisition.c + canonical packet_framing.c and drives
 * them with the same 1 ms owner-loop cadence as firmware/candidates/g3_endurance/main
 * (app_main.c / usb_transport.c). Time is VIRTUAL, so 1,800 s of device time runs in
 * seconds. The microphone is a MODEL (not physical hardware): it produces a 256-sample
 * block every 5333.33 us into a bounded ring, drops when full, and can inject faults.
 *
 * This proves core-logic limits, counters, timestamps, STOP and recovery behaviour. It
 * is NOT evidence of physical I2S/DMA/USB behaviour on the ESP32-S3.
 */
#include "g1.h"
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* The same simulator also builds against the frozen G2 core for an A/B limit proof. */
#ifndef G3_ENDURANCE_MIN_SAMPLES
#define G3_ENDURANCE_MIN_SAMPLES 86400000ULL
#endif
typedef struct { int32_t s[256]; uint64_t first, time; } SimBlock;
#ifndef G3_FIELDS
#define G3_FIELDS 1
#endif
typedef struct {
    uint64_t target_samples;
    uint32_t mic_queue_blocks, stall_period_s, stall_ms, mic_fault_block, usb_fault_s;
    int no_stop, recover;
} SimConfig;
typedef struct {
    uint64_t audio_frames, samples_received, status_frames, errors_rx, stop_ack;
    uint32_t crc_bad, seq_gap_events, seq_dups, index_discontinuities, ts_regressions, payload_errors;
    uint64_t seq_missing, index_missing, first_ts, last_ts, min_step, max_step;
    uint32_t flag_discont, flag_usb_ovf, flag_dma_ovf;
    uint64_t ack_generated, ack_dropped, ack_queued, last_status_generated;
    uint32_t ack_stop_reason, ack_error, status_regress;
    uint32_t transport_faults, stalls;
    uint64_t virtual_us;
    int completed, timed_out, have_seq, have_ts;
    uint32_t expected_seq; uint64_t expected_idx;
    uint64_t session_id;
} SimStats;

static G1Session S;
static SimConfig C;
static uint64_t vnow;
/* ---- microphone model ---- */
static SimBlock ring[64];
static unsigned rhead, rcount;
static uint64_t captured, mic_target, mic_dropped, mic_ring_ovf, mic_blocks, mic_start_us, anchor_us;
static uint32_t dma_ovf;
static int mic_active, anchored, mic_faulted;
static uint32_t jitter_state = 12345;

static uint32_t rnd(void) { jitter_state = jitter_state * 1664525U + 1013904223U; return jitter_state >> 16; }

static void mic_produce(void) {
    while (mic_active && !mic_faulted && captured < mic_target) {
        uint64_t due = mic_start_us + ((mic_blocks + 1) * 256ULL * 1000000ULL) / 48000ULL;
        if (vnow < due) break;
        mic_blocks++;
        if (C.mic_fault_block && mic_blocks == C.mic_fault_block) {
            mic_faulted = 1; mic_active = 0; dma_ovf++; break;
        }
        SimBlock b;
        b.first = captured; captured += 256;
        uint64_t observed = due + (rnd() % 900U) - 5333U; /* completion jitter, as esp_timer_get_time()-5333 */
        if (!anchored) { anchor_us = observed; anchored = 1; }
        b.time = anchor_us + (b.first * 1000000ULL) / 48000ULL;
        for (unsigned i = 0; i < 256; ++i) b.s[i] = g1_sample(b.first + i);
        if (rcount >= C.mic_queue_blocks) { mic_dropped += 256; mic_ring_ovf++; }
        else ring[(rhead + rcount++) % 64] = b;
    }
}
static ProtocolStatus a_start(uint64_t target) {
    mic_target = target;
    rhead = rcount = 0; captured = mic_dropped = mic_ring_ovf = mic_blocks = 0; dma_ovf = 0;
    anchored = 0; mic_faulted = 0; mic_active = 1; mic_start_us = vnow;
    return PROTOCOL_OK;
}
static AcquisitionMeta stats_meta(void) {
    return (AcquisitionMeta){.generated = captured, .dropped = mic_dropped,
        .dma_overflows = dma_ovf, .ring_overflows = (uint32_t)mic_ring_ovf};
}
static ProtocolStatus a_read(int32_t *out, uint16_t n, AcquisitionMeta *m) {
    if (n != 256) return PROTOCOL_ERR_INVALID_PARAM;
    if (!rcount) return mic_active ? PROTOCOL_ERR_INCOMPLETE : PROTOCOL_ERR_INVALID_PARAM;
    SimBlock b = ring[rhead]; rhead = (rhead + 1) % 64; rcount--;
    memcpy(out, b.s, sizeof(b.s));
    *m = stats_meta(); m->first_sample = b.first; m->timestamp_us = b.time;
    return PROTOCOL_OK;
}
static AcquisitionMeta a_stop(void) {
    if (mic_active || rcount) { mic_dropped += (uint64_t)rcount * 256; rcount = 0; }
    mic_active = 0;
    return stats_meta();
}

/* ---- host model ---- */
static uint32_t le32(const uint8_t *p) { return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24; }

static void analyze(const uint8_t *b, size_t n, SimStats *st) {
    ProfileBHeader h;
    packet_decode_header_profile_b(b, &h);
    if (le32(b + n - 4) != crc32_compute(b, n - 4)) { st->crc_bad++; return; }
    if (h.msg_type == MSG_TYPE_AUDIO_DATA) {
        if (st->have_seq) {
            if (h.sequence_id > st->expected_seq) { st->seq_gap_events++; st->seq_missing += h.sequence_id - st->expected_seq; }
            else if (h.sequence_id < st->expected_seq) st->seq_dups++;
        }
        st->have_seq = 1; st->expected_seq = h.sequence_id + 1;
        if (h.sample_index_start != st->expected_idx) {
            st->index_discontinuities++;
            if (h.sample_index_start > st->expected_idx) st->index_missing += h.sample_index_start - st->expected_idx;
        }
        st->expected_idx = h.sample_index_start + h.sample_count;
        if (st->have_ts) {
            if (h.timestamp_us <= st->last_ts) st->ts_regressions++;
            else {
                uint64_t step = h.timestamp_us - st->last_ts;
                if (!st->min_step || step < st->min_step) st->min_step = step;
                if (step > st->max_step) st->max_step = step;
            }
        } else st->first_ts = h.timestamp_us;
        st->have_ts = 1; st->last_ts = h.timestamp_us;
        for (unsigned i = 0; i < h.sample_count; ++i) {
            int32_t v = (int32_t)le32(b + 40 + 4 * i);
            if (v != g1_sample(h.sample_index_start + i)) { st->payload_errors++; break; }
        }
        if (h.flags & FRAME_FLAG_SAMPLE_DISCONTINUITY) st->flag_discont++;
        if (h.flags & FRAME_FLAG_USB_QUEUE_OVERFLOW) st->flag_usb_ovf++;
        if (h.flags & FRAME_FLAG_DMA_BUFFER_OVERFLOW) st->flag_dma_ovf++;
        st->audio_frames++; st->samples_received += h.sample_count;
    } else if (h.msg_type == MSG_TYPE_HEARTBEAT_STATUS) {
        StatusTelemetryPayload t;
        packet_decode_status_telemetry(b + 40, &t);
        if (t.generated_samples < st->last_status_generated) st->status_regress++;
        st->last_status_generated = t.generated_samples;
        st->status_frames++;
    } else if (h.msg_type == MSG_TYPE_STREAM_STOP_ACK) {
        StatusTelemetryPayload t;
        packet_decode_status_telemetry(b + 40, &t);
        st->ack_generated = t.generated_samples; st->ack_dropped = t.dropped_samples;
        st->ack_queued = t.fully_queued_samples;
        st->ack_stop_reason = t.stop_reason; st->ack_error = t.error_code;
        st->stop_ack++; st->completed = 1;
    } else if (h.msg_type == MSG_TYPE_ERROR_NOTIFICATION) st->errors_rx++;
    else if (h.msg_type == MSG_TYPE_STREAM_START_ACK) {
        StartAckPayload a; packet_decode_start_ack(b + 40, &a); st->session_id = a.session_id;
    }
}

static void send(const uint8_t *p, size_t n) { g1_receive(&S, p, n, vnow); }

static void run_session(uint64_t target, SimStats *st) {
    uint8_t pkt[128]; size_t len;
    memset(st, 0, sizeof(*st));
    packet_build_hello_req(0x1234, pkt, sizeof(pkt), &len); send(pkt, len);
    StartReqPayload r = {.sample_rate_hz = 48000, .target_samples = target, .source_mode = 0,
                         .encoding = 1, .channels = 1, .profile_id = 2};
    packet_build_start_req(&r, pkt, sizeof(pkt), &len); send(pkt, len);
    uint64_t t0 = vnow, last_progress = vnow, next_stall = vnow + 3000000ULL, stall_until = 0;
    uint64_t limit = t0 + target * 1000000ULL / 48000ULL + 90000000ULL;
    uint8_t cur[PROFILE_B_FRAME_TOTAL_BYTES]; size_t curlen = 0;
    int stop_sent = 0; uint64_t fault_at = C.usb_fault_s ? t0 + (uint64_t)C.usb_fault_s * 1000000ULL : 0;
    uint32_t faults_before = S.telemetry.usb_timeout_events;
    (void)faults_before;
    for (;;) {
        vnow += 1000;
        mic_produce();
        if (C.stall_period_s && vnow >= next_stall) {
            stall_until = vnow + (uint64_t)C.stall_ms * 1000ULL;
            next_stall += (uint64_t)C.stall_period_s * 1000000ULL; st->stalls++;
        }
        int stalled = vnow < stall_until;
        g1_tick(&S, vnow, !stalled);
        unsigned budget = stalled ? 0 : 1200U; /* bytes per ms ~ 1.2 MB/s full-speed CDC */
        int wrote = 0;
        for (unsigned k = 0; k < 4 && budget; ++k) {
            const G1Packet *p = g1_peek(&S);
            if (!p) break;
            size_t plen = p->length, rem = p->length - p->offset;
            size_t n = rem < budget ? rem : budget;
            memcpy(cur + curlen, p->bytes + p->offset, n); curlen += n; budget -= (unsigned)n;
            g1_written(&S, n); wrote = 1;
            if (curlen == plen) {
                analyze(cur, curlen, st);
                int audio_done = st->have_seq && st->expected_idx >= target;
                if ((audio_done || cur[5] == MSG_TYPE_ERROR_NOTIFICATION) && !stop_sent && !C.no_stop) {
                    StopReqPayload sp; (void)sp;
                    packet_build_stop_req(st->session_id, pkt, sizeof(pkt), &len); send(pkt, len); stop_sent = 1;
                }
                curlen = 0;
            }
        }
        if (wrote || (!g1_peek(&S) && !stalled)) last_progress = vnow;
        if (vnow - last_progress > 1000000ULL || (fault_at && vnow >= fault_at)) {
            g1_transport_fault(&S); st->transport_faults++; last_progress = vnow; fault_at = 0;
            curlen = 0; a_stop(); break;
        }
        if (S.state == G1_USB_READY && st->transport_faults == 0 && S.telemetry.usb_timeout_events) {
            st->transport_faults++; st->timed_out = 1; break; /* session-deadline fault inside g1_tick */
        }
        if (st->completed) break;
        if (vnow > limit) { st->timed_out = 1; break; }
    }
    st->virtual_us = vnow - t0;
}

static void print_stats(const char *tag, const SimStats *st) {
    printf("\"%s\":{\"completed\":%d,\"timed_out\":%d,\"virtual_s\":%.3f,\"audio_frames\":%" PRIu64
        ",\"samples_received\":%" PRIu64 ",\"status_frames\":%" PRIu64 ",\"crc_bad\":%u,"
        "\"seq_gap_events\":%u,\"seq_missing\":%" PRIu64 ",\"seq_dups\":%u,"
        "\"index_discontinuities\":%u,\"index_missing\":%" PRIu64 ",\"ts_regressions\":%u,"
        "\"min_ts_step_us\":%" PRIu64 ",\"max_ts_step_us\":%" PRIu64 ",\"payload_errors\":%u,"
        "\"flag_discontinuity_frames\":%u,\"flag_usb_overflow_frames\":%u,\"flag_dma_overflow_frames\":%u,"
        "\"status_regressions\":%u,\"stop_ack\":%" PRIu64 ",\"ack_generated\":%" PRIu64
        ",\"ack_dropped\":%" PRIu64 ",\"ack_queued\":%" PRIu64 ",\"ack_stop_reason\":%u,"
        "\"ack_error_code\":%u,\"transport_faults\":%u,\"stalls\":%u,\"errors_rx\":%" PRIu64 "}",
        tag, st->completed, st->timed_out, st->virtual_us / 1e6, st->audio_frames,
        st->samples_received, st->status_frames, st->crc_bad, st->seq_gap_events, st->seq_missing,
        st->seq_dups, st->index_discontinuities, st->index_missing, st->ts_regressions,
        st->min_step, st->max_step, st->payload_errors, st->flag_discont, st->flag_usb_ovf,
        st->flag_dma_ovf, st->status_regress, st->stop_ack, st->ack_generated, st->ack_dropped,
        st->ack_queued, st->ack_stop_reason, st->ack_error, st->transport_faults, st->stalls,
        st->errors_rx);
}

int main(int argc, char **argv) {
    C = (SimConfig){.target_samples = G3_ENDURANCE_MIN_SAMPLES, .mic_queue_blocks = 24};
    for (int i = 1; i < argc; ++i) {
        if (!strcmp(argv[i], "--target") && i + 1 < argc) C.target_samples = strtoull(argv[++i], 0, 10);
        else if (!strcmp(argv[i], "--mic-queue") && i + 1 < argc) C.mic_queue_blocks = (uint32_t)atoi(argv[++i]);
        else if (!strcmp(argv[i], "--stall-period-s") && i + 1 < argc) C.stall_period_s = (uint32_t)atoi(argv[++i]);
        else if (!strcmp(argv[i], "--stall-ms") && i + 1 < argc) C.stall_ms = (uint32_t)atoi(argv[++i]);
        else if (!strcmp(argv[i], "--mic-fault-block") && i + 1 < argc) C.mic_fault_block = (uint32_t)atoi(argv[++i]);
        else if (!strcmp(argv[i], "--usb-fault-s") && i + 1 < argc) C.usb_fault_s = (uint32_t)atoi(argv[++i]);
        else if (!strcmp(argv[i], "--no-stop")) C.no_stop = 1;
        else if (!strcmp(argv[i], "--recover")) C.recover = 1;
        else { fprintf(stderr, "unknown arg %s\n", argv[i]); return 2; }
    }
    if (C.mic_queue_blocks > 64 || !C.mic_queue_blocks) { fprintf(stderr, "mic-queue 1..64\n"); return 2; }
    static const LiveAcquisition adapter = {.start = a_start, .read = a_read, .stop = a_stop};
    acquisition_register_live(&adapter);
    g1_init(&S, 0x3031ULL, 0x53433333U);
    g1_link(&S, 1);
    SimStats a;
    run_session(C.target_samples, &a);
    printf("{\"core\":\"%s\",\"queue_depth\":%u,\"target_samples\":%" PRIu64 ",\"mic_queue_blocks\":%u,",
#ifdef G2_BASELINE
           "g2_frozen",
#else
           "g3_candidate",
#endif
           (unsigned)G1_QUEUE_DEPTH, C.target_samples, C.mic_queue_blocks);
    print_stats("session", &a);
#ifdef G2_BASELINE
    printf(",\"queue_high_water\":null,\"timestamp_clamps\":null,\"sample_model\":\"virtual-time MIC MODEL, G2 baseline core\"");
#else
    printf(",\"queue_high_water\":%u,\"timestamp_clamps\":%u,\"sample_model\":\"virtual-time MIC MODEL, not hardware\"",
           S.queue_high_water, S.timestamp_clamps);
#endif
    if (C.recover) {
        SimStats b; C.mic_fault_block = 0; C.usb_fault_s = 0; C.stall_period_s = 0; C.no_stop = 0;
        uint32_t state_before = S.state;
        run_session(256ULL * 2000ULL, &b);
        printf(",\"state_before_recovery\":%u,", state_before);
        print_stats("recovery", &b);
    }
    printf("}\n");
    return 0;
}
