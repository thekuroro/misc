#include "st7789.h"

#include "hardware/gpio.h"
#include "hardware/spi.h"
#include "pico/stdlib.h"

#define CMD_SWRESET 0x01
#define CMD_SLPOUT  0x11
#define CMD_COLMOD  0x3A
#define CMD_MADCTL  0x36
#define CMD_INVON   0x21
#define CASET      0x2A
#define RASET      0x2B
#define RAMWR      0x2C
#define CMD_NORON   0x13
#define CMD_DISPON  0x29

static spi_inst_t *const port = ST7789_SPI_PORT;

static void write_cmd(uint8_t cmd) {
    gpio_put(ST7789_PIN_DC, 0);
    gpio_put(ST7789_PIN_CS, 0);
    spi_write_blocking(port, &cmd, 1);
    gpio_put(ST7789_PIN_CS, 1);
}

static void write_data(const uint8_t *data, size_t len) {
    gpio_put(ST7789_PIN_DC, 1);
    gpio_put(ST7789_PIN_CS, 0);
    spi_write_blocking(port, data, len);
    gpio_put(ST7789_PIN_CS, 1);
}

static void write_data8(uint8_t v) { write_data(&v, 1); }

static void set_window(int x0, int y0, int x1, int y1) {
    uint8_t buf[4];
    write_cmd(CASET);
    buf[0] = (uint8_t)(x0 >> 8);
    buf[1] = (uint8_t)x0;
    buf[2] = (uint8_t)(x1 >> 8);
    buf[3] = (uint8_t)x1;
    write_data(buf, 4);
    write_cmd(RASET);
    buf[0] = (uint8_t)(y0 >> 8);
    buf[1] = (uint8_t)y0;
    buf[2] = (uint8_t)(y1 >> 8);
    buf[3] = (uint8_t)y1;
    write_data(buf, 4);
    write_cmd(RAMWR);
}

void st7789_init(void) {
    spi_init(port, 32 * 1000 * 1000);
    gpio_set_function(ST7789_PIN_SCK, GPIO_FUNC_SPI);
    gpio_set_function(ST7789_PIN_MOSI, GPIO_FUNC_SPI);
    spi_set_format(port, 16, SPI_CPOL_0, SPI_CPHA_0, SPI_MSB_FIRST);

    gpio_init(ST7789_PIN_CS);
    gpio_set_dir(ST7789_PIN_CS, GPIO_OUT);
    gpio_put(ST7789_PIN_CS, 1);

    gpio_init(ST7789_PIN_DC);
    gpio_set_dir(ST7789_PIN_DC, GPIO_OUT);

    gpio_init(ST7789_PIN_RST);
    gpio_set_dir(ST7789_PIN_RST, GPIO_OUT);

    gpio_init(ST7789_PIN_BLK);
    gpio_set_dir(ST7789_PIN_BLK, GPIO_OUT);
    gpio_put(ST7789_PIN_BLK, 0);

    /* Hardware reset */
    gpio_put(ST7789_PIN_RST, 0);
    sleep_ms(10);
    gpio_put(ST7789_PIN_RST, 1);
    sleep_ms(120);

    write_cmd(CMD_SWRESET);
    sleep_ms(150);
    write_cmd(CMD_SLPOUT);
    sleep_ms(120);

    write_cmd(CMD_COLMOD);
    write_data8(0x55);            /* 16-bit RGB565 */

    write_cmd(CMD_MADCTL);
    write_data8(0x00);            /* portrait, no offset (240x240 panels) */

    write_cmd(CMD_INVON);         /* most ST7789 IPS panels need inversion */
    write_cmd(CMD_NORON);
    sleep_ms(10);
    write_cmd(CMD_DISPON);
    sleep_ms(100);

    gpio_put(ST7789_PIN_BLK, 1);  /* backlight on */
}

void st7789_fill(uint16_t color) {
    set_window(0, 0, ST7789_WIDTH - 1, ST7789_HEIGHT - 1);
    gpio_put(ST7789_PIN_DC, 1);
    gpio_put(ST7789_PIN_CS, 0);
    uint16_t line[ST7789_WIDTH];
    for (int i = 0; i < ST7789_WIDTH; i++) {
        line[i] = color; /* spi_write16_blocking handles byte order */
    }
    for (int y = 0; y < ST7789_HEIGHT; y++) {
        spi_write16_blocking(port, line, ST7789_WIDTH);
    }
    gpio_put(ST7789_PIN_CS, 1);
}

void st7789_blit(int x, int y, int w, int h, const uint16_t *data) {
    if (x < 0 || y < 0 || w <= 0 || h <= 0) return;
    if (x + w > ST7789_WIDTH) w = ST7789_WIDTH - x;
    if (y + h > ST7789_HEIGHT) h = ST7789_HEIGHT - y;

    set_window(x, y, x + w - 1, y + h - 1);
    gpio_put(ST7789_PIN_DC, 1);
    gpio_put(ST7789_PIN_CS, 0);
    spi_write16_blocking(port, data, (size_t)(w * h));
    gpio_put(ST7789_PIN_CS, 1);
}
