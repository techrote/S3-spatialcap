/* Native USB-MIDI + independent UART raw evidence. Physical qualification NOT RUN. */
#include <inttypes.h>
#include <stdio.h>
#include <stdatomic.h>
#include "driver/gpio.h"
#include "driver/touch_sens.h"
#include "esp_check.h"
#include "esp_idf_version.h"
#include "esp_mac.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "tinyusb.h"
#include "tinyusb_default_config.h"
#include "field_core.h"
#include "source_identity.h"

#if !CONFIG_IDF_TARGET_ESP32S3 || ESP_IDF_VERSION != ESP_IDF_VERSION_VAL(5, 5, 2)
#error "Pinned specimen requires ESP32-S3 and ESP-IDF v5.5.2"
#endif
#define CHANNELS 7
#define RAW_DEPTH 16
#define MIDI_PENDING 256
#define CALIBRATION_DEPTH 4

static const float s_positions[CHANNELS][3] = {
    {0,0,0}, {70,0,0}, {35,60.622f,0}, {-35,60.622f,0},
    {-70,0,0}, {-35,-60.622f,0}, {35,-60.622f,0}};
static const uint8_t s_configuration[] = {
    TUD_CONFIG_DESCRIPTOR(1, 2, 0, TUD_CONFIG_DESC_LEN + TUD_MIDI_DESC_LEN, 0, 100),
    TUD_MIDI_DESCRIPTOR(0, 4, 1, 0x81, 64),
};
static char s_serial[13];
static const char *s_strings[] = {(const char[]){0x09,0x04}, "SpatialCap Research",
    "SpatialCap Field MIDI Draft", s_serial, "Direct field MPE"};

typedef struct {
    uint64_t seq, t_us, dropped_total;
    uint32_t raw[CHANNELS], scan_span_us, scan_errors;
    bool valid[CHANNELS];
} raw_frame;
typedef struct {
    uint64_t t_us;
    unsigned epoch;
    const char *state;
    double baseline[CHANNELS];  /* Preserve the core's exact half-count baseline. */
    float noise[CHANNELS];
} calibration_record;
static touch_sensor_handle_t s_sensor;
static touch_channel_handle_t s_channels[CHANNELS];
static QueueHandle_t s_control_queue, s_raw_queue, s_calibration_queue;
static StaticQueue_t s_control_queue_state, s_raw_queue_state, s_calibration_queue_state;
static uint8_t s_control_storage[sizeof(raw_frame)], s_raw_storage[RAW_DEPTH * sizeof(raw_frame)];
static uint8_t s_calibration_storage[CALIBRATION_DEPTH * sizeof(calibration_record)];
static StaticTask_t s_acq_task, s_music_task, s_logger_task;
static StackType_t s_acq_stack[4096 / sizeof(StackType_t)], s_music_stack[8192 / sizeof(StackType_t)],
                   s_logger_stack[6144 / sizeof(StackType_t)];
static sc_field_t s_field;
static sc_mpe_t s_mpe;
static atomic_uint s_midi_backpressure, s_control_skips, s_calibration_drops;

/* Preserve calibration epochs without putting UART writes in the music task. */
static void queue_calibration(unsigned epoch, const char *state, uint64_t t_us) {
    calibration_record record = {.t_us = t_us, .epoch = epoch, .state = state};
    memcpy(record.baseline, s_field.baseline, sizeof(record.baseline));
    memcpy(record.noise, s_field.noise, sizeof(record.noise));
    if (xQueueSend(s_calibration_queue, &record, 0) != pdTRUE)
        atomic_fetch_add(&s_calibration_drops, 1);
}

static void print_metadata(void) {
    printf("{\"record_type\":\"device_info\",\"schema_version\":\"0.2\","
           "\"firmware\":{\"name\":\"spatialcap-usb-midi\",\"git_sha\":\"%s\",\"sdk\":\"%s\"},"
           "\"acquisition\":{\"channel_order\":[4,5,6,7,8,9,10],\"mode\":\"oneshot\","
           "\"requested_period_us\":10000,\"charge_times\":500,\"simultaneous\":false,"
           "\"raw_units\":\"counts\",\"timebase\":\"device_monotonic_us\","
           "\"transport\":\"uart0\",\"uart_baud\":%d,\"usb_role\":\"MIDI-only-OTG\","
           "\"shield\":\"disabled\"},\"baseline\":null,"
           "\"calibration\":\"release-BOOT-after-hold-then-clear-field-for-3-seconds\"}\n",
           SPATIALCAP_SOURCE_SHA, esp_get_idf_version(), CONFIG_ESP_CONSOLE_UART_BAUDRATE);
    fflush(stdout);
}

static void acquisition_task(void *unused) {
    (void)unused;
    uint64_t seq = 0, dropped = 0;
    uint32_t errors = 0;
    TickType_t wake = xTaskGetTickCount();
    while (true) {
        raw_frame frame = {0}; frame.seq = seq++;
        uint64_t begin = (uint64_t)esp_timer_get_time();
        esp_err_t scan = touch_sensor_trigger_oneshot_scanning(s_sensor, 100);
        if (scan != ESP_OK) ++errors;
        for (unsigned i = 0; i < CHANNELS; ++i) {
            esp_err_t read = touch_channel_read_data(s_channels[i], TOUCH_CHAN_DATA_TYPE_RAW, &frame.raw[i]);
            frame.valid[i] = scan == ESP_OK && read == ESP_OK && frame.raw[i] > 0;
        }
        frame.t_us = (uint64_t)esp_timer_get_time();
        uint64_t span = frame.t_us - begin;
        frame.scan_span_us = span > UINT32_MAX ? UINT32_MAX : (uint32_t)span;
        frame.dropped_total = dropped; frame.scan_errors = errors;
        xQueueOverwrite(s_control_queue, &frame);
        if (xQueueSend(s_raw_queue, &frame, 0) != pdTRUE) ++dropped;
        if (xTaskGetTickCount() - wake >= pdMS_TO_TICKS(10)) {
            wake = xTaskGetTickCount(); vTaskDelay(1);
        } else xTaskDelayUntil(&wake, pdMS_TO_TICKS(10));
    }
}

static void logger_task(void *unused) {
    (void)unused; raw_frame frame;
    while (true) {
        if (xQueueReceive(s_raw_queue, &frame, portMAX_DELAY) != pdTRUE) continue;
        printf("{\"version\":\"0.1\",\"seq\":%" PRIu64 ",\"t_us\":%" PRIu64 ",\"raw\":[", frame.seq, frame.t_us);
        for (unsigned i = 0; i < CHANNELS; ++i) printf("%s%" PRIu32, i ? "," : "", frame.raw[i]);
        printf("],\"valid\":[");
        for (unsigned i = 0; i < CHANNELS; ++i) printf("%s%s", i ? "," : "", frame.valid[i] ? "true" : "false");
        printf("],\"scan_span_us\":%" PRIu32 ",\"dropped_total\":%" PRIu64 "}\n", frame.scan_span_us, frame.dropped_total);
        calibration_record calibration;
        for (unsigned i = 0; i < CALIBRATION_DEPTH &&
             xQueueReceive(s_calibration_queue, &calibration, 0) == pdTRUE; ++i) {
            printf("{\"record_type\":\"status\",\"kind\":\"calibration\",\"epoch\":%u,"
                   "\"t_us\":%" PRIu64 ",\"state\":\"%s\",\"baseline\":[",
                   calibration.epoch, calibration.t_us, calibration.state);
            for (unsigned ch = 0; ch < CHANNELS; ++ch) printf("%s%.3f", ch ? "," : "", calibration.baseline[ch]);
            printf("],\"noise_sigma\":[");
            for (unsigned ch = 0; ch < CHANNELS; ++ch) printf("%s%.3f", ch ? "," : "", calibration.noise[ch]);
            printf("]}\n");
        }
        if (frame.seq % 100 == 0)
            printf("{\"record_type\":\"status\",\"scan_errors\":%" PRIu32 ",\"midi_backpressure\":%u,"
                   "\"control_skips\":%u,\"calibration_metadata_drops\":%u}\n",
                   frame.scan_errors, atomic_load(&s_midi_backpressure), atomic_load(&s_control_skips),
                   atomic_load(&s_calibration_drops));
        fflush(stdout);
    }
}

static void music_task(void *unused) {
    (void)unused;
    static uint8_t pending[MIDI_PENDING][4];
    unsigned read_index = 0, pending_count = 0;
    bool mounted_before = false, recovering = false, button_before = false;
    uint64_t held_since = 0, calibrate_at = 0, last_seq = 0;
    unsigned calibration_epoch = 0;
    bool had_frame = false;
    sc_field_init(&s_field, CHANNELS); sc_mpe_init(&s_mpe);
    while (true) {
        uint64_t now = (uint64_t)esp_timer_get_time();
        bool mounted = tud_midi_mounted();
        sc_events_t events = {0};
        if (mounted != mounted_before) {
            pending_count = read_index = 0; sc_mpe_init(&s_mpe);
            if (mounted) { sc_mpe_panic(&s_mpe, &events); sc_mpe_configure(&s_mpe, &events); recovering = true; }
            mounted_before = mounted;
        }
        bool button = gpio_get_level(GPIO_NUM_0) == 0;
        if (button && !button_before) {
            held_since = now; sc_field_silence(&s_field); s_field.ready = false;
            calibrate_at = 0; s_field.calibrating = false; s_field.collected = 0;
            sc_mpe_release(&s_mpe, &events);
            queue_calibration(calibration_epoch, "unready", now);
        }
        if (!button && button_before && now - held_since >= 300000) calibrate_at = now + 3000000;
        button_before = button;
        if (calibrate_at && now >= calibrate_at) {
            sc_field_request_calibration(&s_field); calibrate_at = 0;
            queue_calibration(++calibration_epoch, "collecting", now);
        }
        raw_frame frame;
        if (xQueueReceive(s_control_queue, &frame, 0) == pdTRUE) {
            if (had_frame && frame.seq > last_seq + 1) atomic_fetch_add(&s_control_skips, (unsigned)(frame.seq - last_seq - 1));
            last_seq = frame.seq; had_frame = true;
            bool ready_before = s_field.ready;
            sc_field_update(&s_field, frame.raw, frame.valid, s_positions, frame.t_us);
            if (s_field.ready && !ready_before) queue_calibration(calibration_epoch, "ready", frame.t_us);
            if (button || calibrate_at) sc_field_silence(&s_field);
            if (mounted && !recovering) sc_mpe_update(&s_mpe, &s_field, frame.t_us, &events);
        }
        if (mounted) sc_mpe_tick(&s_mpe, (uint64_t)esp_timer_get_time(), &events);
        if (mounted && pending_count + events.count > MIDI_PENDING) {
            /* Offer panic before retriggering after discarded obsolete expression. */
            atomic_fetch_add(&s_midi_backpressure, 1);
            pending_count = read_index = 0; events.count = 0;
            sc_mpe_panic(&s_mpe, &events); sc_mpe_configure(&s_mpe, &events); recovering = true;
        }
        if (mounted) {
            for (unsigned i = 0; i < events.count; ++i) {
                memcpy(pending[(read_index + pending_count) % MIDI_PENDING], events.packet[i], 4); ++pending_count;
            }
            for (unsigned sent = 0; sent < 32 && pending_count; ++sent) {
                if (!tud_midi_packet_write(pending[read_index])) break;
                read_index = (read_index + 1) % MIDI_PENDING; --pending_count;
            }
            if (!pending_count) recovering = false;
        }
        uint8_t incoming[4];
        for (unsigned received = 0; received < 32 && tud_midi_available(); ++received)
            if (!tud_midi_packet_read(incoming)) break;
        vTaskDelay(1);
    }
}

void app_main(void) {
    uint8_t mac[6]; ESP_ERROR_CHECK(esp_read_mac(mac, ESP_MAC_BASE));
    snprintf(s_serial, sizeof(s_serial), "%02x%02x%02x%02x%02x%02x", mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
    gpio_config_t button = {.pin_bit_mask = 1ULL << GPIO_NUM_0, .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE, .pull_down_en = GPIO_PULLDOWN_DISABLE, .intr_type = GPIO_INTR_DISABLE};
    ESP_ERROR_CHECK(gpio_config(&button));
    touch_sensor_sample_config_t sample = TOUCH_SENSOR_V2_DEFAULT_SAMPLE_CONFIG(500, TOUCH_VOLT_LIM_L_0V5, TOUCH_VOLT_LIM_H_2V2);
    touch_sensor_config_t controller = TOUCH_SENSOR_DEFAULT_BASIC_CONFIG(1, &sample);
    ESP_ERROR_CHECK(touch_sensor_new_controller(&controller, &s_sensor));
    touch_channel_config_t channel = {.active_thresh = {2000}, .charge_speed = TOUCH_CHARGE_SPEED_7,
                                      .init_charge_volt = TOUCH_INIT_CHARGE_VOLT_DEFAULT};
    for (unsigned i = 0; i < CHANNELS; ++i) ESP_ERROR_CHECK(touch_sensor_new_channel(s_sensor, i + 4, &channel, &s_channels[i]));
    ESP_ERROR_CHECK(touch_sensor_enable(s_sensor));
    for (unsigned i = 0; i < 3; ++i) ESP_ERROR_CHECK(touch_sensor_trigger_oneshot_scanning(s_sensor, 100));
    s_control_queue = xQueueCreateStatic(1, sizeof(raw_frame), s_control_storage, &s_control_queue_state);
    s_raw_queue = xQueueCreateStatic(RAW_DEPTH, sizeof(raw_frame), s_raw_storage, &s_raw_queue_state);
    s_calibration_queue = xQueueCreateStatic(CALIBRATION_DEPTH, sizeof(calibration_record),
                                            s_calibration_storage, &s_calibration_queue_state);
    configASSERT(s_control_queue && s_raw_queue && s_calibration_queue);
    tinyusb_config_t usb = TINYUSB_DEFAULT_CONFIG();
    usb.descriptor.string = s_strings;
    usb.descriptor.string_count = sizeof(s_strings) / sizeof(s_strings[0]);
    usb.descriptor.full_speed_config = s_configuration;
    ESP_ERROR_CHECK(tinyusb_driver_install(&usb));
    print_metadata();
    TaskHandle_t logger = xTaskCreateStatic(logger_task, "raw_log", 6144, NULL, 3, s_logger_stack, &s_logger_task);
    TaskHandle_t music = xTaskCreateStatic(music_task, "field_mpe", 8192, NULL, 5, s_music_stack, &s_music_task);
    TaskHandle_t acquisition = xTaskCreateStatic(acquisition_task, "field_acq", 4096, NULL, 6, s_acq_stack, &s_acq_task);
    configASSERT(logger && music && acquisition);
}
