cmake_minimum_required(VERSION 3.13)

# PICO_SDK_PATH is pre-set in the stm32-agent image (=/opt/pico-sdk).
include($ENV{PICO_SDK_PATH}/external/pico_sdk_import.cmake)

project(st7789_demo C CXX ASM)
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 17)

pico_sdk_init()

add_executable(st7789_demo
    main.c
    st7789.c
)

target_include_directories(st7789_demo PRIVATE ${CMAKE_CURRENT_LIST_DIR})
target_link_libraries(st7789_demo
    pico_stdlib
    hardware_spi
    hardware_gpio
)

# printf over UART0 (GP0/GP1); USB stdio off keeps the build lean
pico_enable_stdio_uart(st7789_demo 1)
pico_enable_stdio_usb(st7789_demo 0)

pico_add_extra_outputs(st7789_demo)   # .uf2 / .bin / .hex / .map
