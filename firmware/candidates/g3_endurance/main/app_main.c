#include "board_config.h"
#include "usb_transport.h"
#include "i2s_source.h"
#include <inttypes.h>
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "esp_heap_caps.h"
#include "esp_task_wdt.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

/* G3 endurance candidate. Compared with G2 (firmware/main/app_main.c):
 *  - session task subscribes to the task watchdog and feeds it every 1 ms loop,
 *    so a stalled owner task reboots the device (host sees a disconnect/recovery)
 *    instead of silently hanging a 30-minute run;
 *  - 1 s UART health line also reports queue high-water, timestamp clamps and
 *    the minimum internal heap seen, to prove bounded memory over the run. */
static G1Session session;

static void session_task(void *arg) {
    (void)arg;
    ESP_ERROR_CHECK(esp_task_wdt_add(NULL));
    TickType_t wake = xTaskGetTickCount();
    G1State previous = G1_BOOT;
    int64_t last_health = 0;
    for (;;) {
        af_usb_poll(&session, (uint64_t)esp_timer_get_time());
        if (session.state != previous) {
            ESP_LOGI("G3", "state=%d session=%" PRIu64 " samples=%" PRIu64 " frames=%" PRIu32,
                (int)session.state, session.telemetry.session_id,
                session.telemetry.generated_samples, session.telemetry.audio_frames_queued);
            previous = session.state;
        }
        int64_t now = esp_timer_get_time();
        if (now-last_health >= 1000000) {
            ESP_LOGI("G3", "health queue=%u/%u hw=%" PRIu32 " ts_clamps=%" PRIu32
                     " drops=%" PRIu64 " min_heap=%u stack_wm=%u",
                session.count, G1_QUEUE_DEPTH, session.queue_high_water, session.timestamp_clamps,
                session.telemetry.dropped_samples,
                (unsigned)heap_caps_get_minimum_free_size(MALLOC_CAP_INTERNAL),
                (unsigned)uxTaskGetStackHighWaterMark(NULL));
            last_health = now;
        }
        esp_task_wdt_reset();
        xTaskDelayUntil(&wake, pdMS_TO_TICKS(1));
    }
}

void app_main(void) {
    uint8_t mac[6];
    ESP_ERROR_CHECK(esp_read_mac(mac, ESP_MAC_BASE));
    uint32_t uid = (uint32_t)mac[2]<<24 | (uint32_t)mac[3]<<16 | (uint32_t)mac[4]<<8 | mac[5];
    uint64_t seed = (uint64_t)esp_random()<<32 | esp_random();
    g1_init(&session, seed, uid);
    esp_err_t microphone = af_i2s_init();
    if (microphone != ESP_OK) ESP_LOGE("G3", "I2S profile rejected: %s; deterministic mode remains available", esp_err_to_name(microphone));
    ESP_ERROR_CHECK(af_usb_init());
    /* UART0 only. Never redirect stdout/logging to the binary CDC interface. */
    ESP_LOGI("G3", "AuscultaForge G3 endurance candidate (target<=%" PRIu64 " samples); I2S supported=%d; physical G3 PENDING",
             (uint64_t)G1_TARGET_SAMPLES, acquisition_supported(0));
    if (xTaskCreate(session_task, "g3_session", 6144, NULL, 6, NULL) != pdPASS) {
        ESP_LOGE("G3", "Cannot start session task");
        ESP_ERROR_CHECK(ESP_ERR_NO_MEM);
    }
}
