; test_sample.asm - hiện "TEST OK n", n đổi dần khi vòng lặp của khung còn chạy
T_STR    EQU 0EA20h
T_CNT    EQU 0EA40h      ; bộ đếm 16 bit

game_frame:
	push	lr
	push	er14
	mov	r0,	#0
	st	r0,	0D138h
	mov	r0,	#1
	st	r0,	0D139h
	mov	r0,	#0Ah
	st	r0,	0D137h
	bl	_clear_DDD4
	mov	r10,	#BYTE1 T_STR
	mov	r11,	#BYTE2 T_STR
	mov	r0,	#54h
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#45h
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#53h
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#54h
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#20h
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#4Fh
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#4Bh
	st	r0,	[er10]
	add	er10,	#1
	mov	r0,	#20h
	st	r0,	[er10]
	add	er10,	#1
	l	er0,	T_CNT
	add	er0,	#1
	st	er0,	T_CNT
	and	r1,	#7
	add	r1,	#30h
	st	r1,	[er10]
	add	er10,	#1
	mov	r0,	#0
	st	r0,	[er10]
	mov	r0,	#20
	mov	r1,	#20
	mov	r2,	#BYTE1 T_STR
	mov	r3,	#BYTE2 T_STR
	bl	_line_print
	bl	_render_DDD4
	pop	er14
	pop	pc
