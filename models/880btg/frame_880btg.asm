;khung mode cho fx-880BTG, theo logic frame_580hexeditor.txt

_enter EQU 0919EH
_leave EQU 091A6H
_clear_D654 EQU 18F36H
_line_print EQU 395A6H
_render EQU 42992H
_input EQU 494DCH

org 58000h

_mode_entry:
    push lr
    push er4
    push er6
    bl _hello
    pop er6
    pop er4
    pop pc

_hello:
    push lr
    bl _enter
    add sp, #-8
    mov er12, sp
    mov r0, #03h
    st r0, 91a6h        ;giong mode 1
_loop:
    bl _clear_D654
    mov r0, #0Ah        ;co chu, giong D137=0Ah ben 580
    st r0, 91C7h
    mov r0, #0
    st r0, 91C8h
    st r0, 91C9h
    mov r0, #68h
    st r0, [er12]
    mov r0, #65h
    st r0, 01h[er12]
    mov r0, #6Ch
    st r0, 02h[er12]
    st r0, 03h[er12]
    mov r0, #6Fh
    st r0, 04h[er12]
    mov r0, #0
    st r0, 05h[er12]
    mov r0, #2
    mov r1, #2
    mov er2, er12
    bl _line_print
    mov r0, #0
    st r0, 9208h
    mov r0, #1
    bl _render
    mov r0, #01h        ;co 6001h nhu mode 1: cho phep SETTINGS
    mov r1, #60h
    bl _input           ;tu lo SHIFT, tat may, menu SETTINGS
    cmp r0, #24h
    cmpc r1, #0FCh      ;HOME
    bne _loop           ;phim khac / dong menu xong: ve lai
    mov r0, #1
    st r0, 9208h
    mov r0, #24h
    mov r1, #0FCh
    b _leave

_halt:
    bal _halt
