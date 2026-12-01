/* SpatialCap native-touch raw acquisition. Physical qualification NOT RUN. */
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include "driver/touch_sens.h"
#include "esp_app_desc.h"
#include "esp_check.h"
#include "esp_idf_version.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "sdkconfig.h"
#include "source_identity.h"

#if !CONFIG_IDF_TARGET_ESP32S3
#error "This specimen targets ESP32-S3"
#endif
#if ESP_IDF_VERSION != ESP_IDF_VERSION_VAL(5, 5, 2)
#error "Reproduce this candidate with pinned ESP-IDF v5.5.2"
#endif

#define MAX_CHANNELS 14
#define LOGGER_STACK_BYTES 6144
#define ACQ_STACK_BYTES 4096

typedef struct {
    uint64_t seq;
    int64_t t_us;
    uint32_t scan_span_us;
    uint32_t raw[MAX_CHANNELS];
    bool valid[MAX_CHANNELS];
    uint64_t dropped_total;
    uint64_t deadline_misses;
    uint64_t scan_errors;
    uint32_t queue_high_water;
} raw_frame_t;

static touch_sensor_handle_t s_sensor;
static touch_channel_handle_t s_channels[MAX_CHANNELS];
static int s_gpio[MAX_CHANNELS];
static size_t s_channel_count;
static QueueHandle_t s_queue;
static StaticQueue_t s_queue_control;
static uint8_t s_queue_storage[CONFIG_SPATIALCAP_QUEUE_DEPTH * sizeof(raw_frame_t)];
static StaticTask_t s_logger_task, s_acq_task;
static StackType_t s_logger_stack[LOGGER_STACK_BYTES / sizeof(StackType_t)];
static StackType_t s_acq_stack[ACQ_STACK_BYTES / sizeof(StackType_t)];

static void print_metadata(void)
{
    const esp_app_desc_t *app = esp_app_get_description();
    char elf_sha[65];
    for (size_t i = 0; i < 32; ++i) {
        snprintf(elf_sha + i * 2, 3, "%02x", app->app_elf_sha256[i]);
    }
    char transport[64];
#if CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG
    snprintf(transport, sizeof(transport), "usb-serial-jtag-not-otg-midi");
#elif CONFIG_ESP_CONSOLE_UART
    snprintf(transport, sizeof(transport), "uart%d-%d-8n1", CONFIG_ESP_CONSOLE_UART_NUM, CONFIG_ESP_CONSOLE_UART_BAUDRATE);
#else
#error "Use the documented UART or USB Serial/JTAG raw transport"
#endif
    printf("{\"record_type\":\"device_info\",\"schema_version\":\"0.2\","
           "\"firmware\":{\"name\":\"spatialcap-acquisition\",\"git_sha\":\"%s\","
           "\"elf_sha256\":\"%s\",\"sdk\":\"%s\"},"
           "\"board\":{\"target\":\"esp32s3\",\"profile\":\"ESP32-S3-DevKitC-1 candidate\","
           "\"pinout_verified\":%s},\"acquisition\":{\"mode\":\"oneshot\",\"channel_order\":[",
           SPATIALCAP_SOURCE_SHA, elf_sha, esp_get_idf_version(),
#if CONFIG_SPATIALCAP_PINOUT_AUDITED
           "true"
#else
           "false"
#endif
    );
    for (size_t i = 0; i < s_channel_count; ++i) {
        printf("%s%d", i ? "," : "", s_gpio[i]);
    }
    printf("],\"requested_period_us\":%d,\"charge_times\":%d,"
           "\"scan_timeout_ms\":%d,\"queue_depth\":%d,\"hardware_filter\":false,"
           "\"hardware_proximity_accumulation\":false,\"shield\":\"disabled\","
           "\"raw_units\":\"touch-counter-not-capacitance\",\"timestamp\":\"scan-read-completion\","
           "\"scan_span\":\"upper-bound-start-call-to-last-read\",\"simultaneous\":false,"
           "\"transport\":\"%s\"},\"baseline\":null}\n",
           CONFIG_SPATIALCAP_PERIOD_MS * 1000, CONFIG_SPATIALCAP_CHARGE_TIMES,
           CONFIG_SPATIALCAP_SCAN_TIMEOUT_MS, CONFIG_SPATIALCAP_QUEUE_DEPTH, transport);
    fflush(stdout);
}

static void logger_task(void *arg)
{
    (void)arg;
    raw_frame_t frame;
    while (true) {
        if (xQueueReceive(s_queue, &frame, portMAX_DELAY) != pdTRUE) {
            continue;
        }
        printf("{\"version\":\"0.1\",\"seq\":%" PRIu64 ",\"t_us\":%" PRId64 ",\"raw\":[", frame.seq, frame.t_us);
        for (size_t i = 0; i < s_channel_count; ++i) {
            printf("%s%" PRIu32, i ? "," : "", frame.raw[i]);
        }
        printf("],\"valid\":[");
        for (size_t i = 0; i < s_channel_count; ++i) {
            printf("%s%s", i ? "," : "", frame.valid[i] ? "true" : "false");
        }
        printf("],\"scan_span_us\":%" PRIu32 ",\"dropped_total\":%" PRIu64 "}\n", frame.scan_span_us, frame.dropped_total);
        if (frame.seq % 100 == 0) {
            printf("{\"record_type\":\"status\",\"seq\":%" PRIu64 ",\"t_us\":%" PRId64
                   ",\"deadline_misses\":%" PRIu64 ",\"scan_errors\":%" PRIu64
                   ",\"queue_high_water\":%" PRIu32 ",\"dropped_total\":%" PRIu64 "}\n",
                   frame.seq, frame.t_us, frame.deadline_misses, frame.scan_errors,
                   frame.queue_high_water, frame.dropped_total);
        }
        fflush(stdout);  /* A blocked transport cannot block acquisition. */
    }
}

static void acquisition_task(void *arg)
{
    (void)arg;
    uint64_t seq = 0, dropped = 0, errors = 0, misses = 0;
    uint32_t high_water = 0;
    TickType_t wake = xTaskGetTickCount();
    const TickType_t period = pdMS_TO_TICKS(CONFIG_SPATIALCAP_PERIOD_MS);
    while (true) {
        raw_frame_t frame = {0};
        frame.seq = seq++;
        const int64_t begin = esp_timer_get_time();
        const esp_err_t scan = touch_sensor_trigger_oneshot_scanning(s_sensor, CONFIG_SPATIALCAP_SCAN_TIMEOUT_MS);
        if (scan != ESP_OK) {
            ++errors;
        }
        for (size_t i = 0; i < s_channel_count; ++i) {
            uint32_t raw = 0;
            const esp_err_t read = touch_channel_read_data(s_channels[i], TOUCH_CHAN_DATA_TYPE_RAW, &raw);
            frame.raw[i] = raw;
            frame.valid[i] = scan == ESP_OK && read == ESP_OK && raw > 0;
        }
        frame.t_us = esp_timer_get_time();
        const int64_t span = frame.t_us - begin;
        frame.scan_span_us = span > UINT32_MAX ? UINT32_MAX : (uint32_t)span;
        if (span > CONFIG_SPATIALCAP_PERIOD_MS * 1000LL) {
            ++misses;
        }
        frame.dropped_total = dropped;
        frame.deadline_misses = misses;
        frame.scan_errors = errors;
        uint32_t depth = (uint32_t)uxQueueMessagesWaiting(s_queue) + 1;
        if (depth > CONFIG_SPATIALCAP_QUEUE_DEPTH) {
            depth = CONFIG_SPATIALCAP_QUEUE_DEPTH;
        }
        if (depth > high_water) {
            high_water = depth;
        }
        frame.queue_high_water = high_water;
        if (xQueueSend(s_queue, &frame, 0) != pdTRUE) {
            ++dropped;
        }
        /* No busy catch-up after overruns; the SDK yields while waiting for scans. */
        if ((xTaskGetTickCount() - wake) >= period) {
            wake = xTaskGetTickCount();
            vTaskDelay(1);
        } else {
            xTaskDelayUntil(&wake, period);
        }
    }
}

void app_main(void)
{
    const uint32_t mask = CONFIG_SPATIALCAP_CHANNEL_MASK;
    ESP_ERROR_CHECK((mask & ~0x7ffeU) || mask == 0 ? ESP_ERR_INVALID_ARG : ESP_OK);
#if !CONFIG_SPATIALCAP_ALLOW_STRAP_GPIO3
    ESP_ERROR_CHECK(mask & (1U << 3) ? ESP_ERR_INVALID_ARG : ESP_OK);
#endif
#if CONFIG_SPATIALCAP_RESERVE_SHIELD_GPIO14
    ESP_ERROR_CHECK(mask & (1U << 14) ? ESP_ERR_INVALID_ARG : ESP_OK);
#endif
    touch_sensor_sample_config_t sample = TOUCH_SENSOR_V2_DEFAULT_SAMPLE_CONFIG(
        CONFIG_SPATIALCAP_CHARGE_TIMES, TOUCH_VOLT_LIM_L_0V5, TOUCH_VOLT_LIM_H_2V2);
    touch_sensor_config_t controller = TOUCH_SENSOR_DEFAULT_BASIC_CONFIG(1, &sample);
    ESP_ERROR_CHECK(touch_sensor_new_controller(&controller, &s_sensor));
    touch_channel_config_t channel = {
        .active_thresh = {2000},
        .charge_speed = TOUCH_CHARGE_SPEED_7,
        .init_charge_volt = TOUCH_INIT_CHARGE_VOLT_DEFAULT,
    };
    for (int gpio = 1; gpio <= 14; ++gpio) {
        if (mask & (1U << gpio)) {
            s_gpio[s_channel_count] = gpio;
            ESP_ERROR_CHECK(touch_sensor_new_channel(s_sensor, gpio, &channel, &s_channels[s_channel_count]));
            ++s_channel_count;
        }
    }
    ESP_ERROR_CHECK(touch_sensor_enable(s_sensor));
    /* Warm-up is not baseline calibration and is not labelled verified idle. */
    for (int i = 0; i < 3; ++i) {
        ESP_ERROR_CHECK(touch_sensor_trigger_oneshot_scanning(s_sensor, CONFIG_SPATIALCAP_SCAN_TIMEOUT_MS));
    }
    s_queue = xQueueCreateStatic(CONFIG_SPATIALCAP_QUEUE_DEPTH, sizeof(raw_frame_t), s_queue_storage, &s_queue_control);
    configASSERT(s_queue);
    print_metadata();
    TaskHandle_t logger = xTaskCreateStatic(logger_task, "raw_logger", LOGGER_STACK_BYTES, NULL, 3, s_logger_stack, &s_logger_task);
    TaskHandle_t acquisition = xTaskCreateStatic(acquisition_task, "raw_acquisition", ACQ_STACK_BYTES, NULL, 5, s_acq_stack, &s_acq_task);
    configASSERT(logger && acquisition);
}
