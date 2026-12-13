/* Minimal ST7789 TFT driver over SPI0 (pico-sdk, RP2350 / RP2040). */
#pragma once

#include <stdint.h>

/* Default wiring for a Pico 2 + ST7789 module — override via compile defs. */
#ifndef ST7789_SPI_PORT
#define ST7789_SPI_PORT spi0
#endif
#ifndef ST7789_PIN_SCK
#define ST7789_PIN_SCK 18
#endif
#ifndef ST7789_PIN_MOSI
#define ST7789_PIN_MOSI 19
#endif
#ifndef ST7789_PIN_CS
#define ST7789_PIN_CS 17
#endif
#ifndef ST7789_PIN_DC
#define ST7789_PIN_DC 20
#endif
#ifndef ST7789_PIN_RST
#define ST7789_PIN_RST 21
#endif
#define ST7789_PIN_BLK 22

#define ST7789_WIDTH 240
#define ST7789_HEIGHT 240

void st7789_init(void);
void st7789_fill(uint16_t color);
void st7789_blit(int x, int y, int w, int h, const uint16_t *data);
