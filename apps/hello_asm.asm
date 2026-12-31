; hello_asm.asm - hello viết bằng asm, chạy như app thứ 13 của menu.
; Build: python3 menu_ext.py rop/580vnx/rom.bin out.bin --app games/hello_asm.asm --frame frame_580hexeditor.txt --entry "name=Hello,name_vi=Chào,key=h,app"
; Khung mode lo phím: SHIFT/ALPHA, MENU, SHIFT+AC tắt máy. game_frame chỉ vẽ MỘT khung rồi return.
; game_frame phải giữ nguyên ER14 (con trỏ khung của _enter/_leave).

G_STR    EQU 0EA20h      ; dòng 1: "HELLO"
G_STR2   EQU 0EA30h      ; dòng 2: "ASM TREN 580!"

game_frame:
	push	lr
	push	er14

	mov	r0,	#0
	st	r0,	0D138h
	mov	r0,	#1
	st	r0,	0D139h		;vẽ vào buffer DDD4
	mov	r0,	#0Ah
	st	r0,	0D137h		;chữ nhỏ

	bl	_clear_DDD4

;---- dòng 1: HELLO (x=28, y=12)
	mov	r10,	#BYTE1 G_STR
	mov	r11,	#BYTE2 G_STR
	mov	r0,	#48h		;'H'
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#45h		;'E'
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#4Ch		;'L'
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#4Ch		;'L'
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#4Fh		;'O'
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#0
	st	r0,	[er10]

	mov	r0,	#28
	mov	r1,	#12
	mov	r2,	#BYTE1 G_STR
	mov	r3,	#BYTE2 G_STR
	bl	_line_print

;---- dòng 2: ASM TREN 580! (x=16, y=28)
	mov	r10,	#BYTE1 G_STR2
	mov	r11,	#BYTE2 G_STR2
	mov	r0,	#41h		;'A'
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#53h		;'S'
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#4Dh		;'M'
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#20h		;' '
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#54h		;'T'
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#52h		;'R'
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#45h		;'E'
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#4Eh		;'N'
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#20h		;' '
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#35h		;'5'
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#38h		;'8'
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#30h		;'0'
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#21h		;'!'
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#0
	st	r0,	[er10]

	mov	r0,	#16
	mov	r1,	#28
	mov	r2,	#BYTE1 G_STR2
	mov	r3,	#BYTE2 G_STR2
	bl	_line_print

	bl	_render_DDD4

	pop	er14
	pop	pc
