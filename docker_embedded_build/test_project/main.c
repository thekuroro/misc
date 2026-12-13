#include <stdio.h>

#include "image.h"
#include "pico/stdlib.h"
#include "st7789.h"

int main(void) {
    stdio_init_all();
    sleep_ms(200); /* let UART/USB settle */

    printf("ST7789 demo starting (%dx%d panel, image %dx%d)\n",
           ST7789_WIDTH, ST7789_HEIGHT, DEMO_IMAGE_W, DEMO_IMAGE_H);

    st7789_init();
    st7789_fill(0x0000);

    int x = (ST7789_WIDTH - DEMO_IMAGE_W) / 2;
    int y = (ST7789_HEIGHT - DEMO_IMAGE_H) / 2;
    st7789_blit(x, y, DEMO_IMAGE_W, DEMO_IMAGE_H, demo_image);

    printf("Image displayed at (%d,%d) — done, idling\n", x, y);

    while (true) {
        tight_loop_contents();
    }
}
