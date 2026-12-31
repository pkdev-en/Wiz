; dodge.asm - game né khối rơi, viết bằng asm, dùng hàm có sẵn của firmware (fw_*).
; Build: python3 patch_menu.py rom.bin games/dodge.asm out.bin --frame frame_580hexeditor.txt --dispatch
; Trái/phải (L1/L2) = di chuyển, né 3 khối. 3 mạng. Thua: bấm phím bất kỳ để chơi lại.
; Khung mode lo: SHIFT/ALPHA, MENU (SHIFT+MENU = settings), SHIFT+AC = tắt máy.

; RAM của game: EA00..EA2F. KHÔNG dùng E3D4..E9D3 (buffer màn hình thứ 2: menu chép màn hình vào đây,
; ghi đè biến) và EB07..EB46 / ED00..ED08 (firmware dùng).
G_INIT   EQU 0EA00h
G_OVER   EQU 0EA01h
G_PX     EQU 0EA02h
G_SCORE  EQU 0EA03h
G_LIVES  EQU 0EA04h
G_SPD    EQU 0EA05h
G_PREV   EQU 0EA06h
G_DIR    EQU 0EA07h      ; hướng chốt: bit0 trái, bit1 phải
G_RNG    EQU 0EA08h      ; word
G_KEY    EQU 0EA0Ah      ; 2 byte (đầu ra của _get_keycode)
G_BLK    EQU 0EA10h      ; 3 khối x (x,y)
G_TICK   EQU 0EA0Ch      ; đếm lần gọi giữa hai bước game
G_ANY    EQU 0EA0Dh      ; có phím bất kỳ trong bước vừa rồi
G_STR    EQU 0EA20h      ; buffer chữ
fw_delay_tail EQU 09FB4h  ; phần cuối của delay: bật lại ngắt + cấu hình lại timer (delay bỏ qua nếu bị phím đánh thức)
SLICE_DELAY EQU 08h      ; thời gian chờ mỗi lần gọi (nhỏ = đọc phím dày hơn)
STEPS    EQU 4           ; số lần gọi mỗi bước game: tốc độ game ~ SLICE_DELAY * STEPS (trước: 20h)

game_frame:
	push	lr
	push	er14			;ER14 = con trỏ khung của _enter/_leave của khung mode: phải giữ nguyên
	l	r0,	G_INIT
	cmp	r0,	#0
	gbne	_g_ready
	mov	r0,	#1
	st	r0,	G_INIT
	mov	r0,	#0E1h
	mov	r1,	#0ACh
	st	er0,	G_RNG
	mov	r0,	#0
	st	r0,	G_PREV
	st	r0,	G_DIR
	st	r0,	G_TICK
	st	r0,	G_ANY
	bl	game_reset
_g_ready:
;---- mỗi lần gọi: chờ một lát ngắn rồi đọc phím (khung mode đọc MENU/SHIFT/ALPHA mỗi vòng,
;     nên vòng càng ngắn thì bấm nhanh càng không bị lọt). Cứ STEPS lần gọi mới chạy một bước game.
	mov	r0,	#SLICE_DELAY
	mov	r1,	#0
	bl	game_delay
	bl	read_arrows		;r0: bit0 = trái, bit1 = phải (quét trực tiếp, không bị phím khác che)
	l	r1,	G_DIR
	or	r1,	r0
	st	r1,	G_DIR			;chốt: bấm ngắn hơn một bước vẫn được tính
	mov	r0,	#BYTE1 G_KEY
	mov	r1,	#BYTE2 G_KEY
	bl	_get_keycode		;r0 = 1 nếu có phím bất kỳ
	l	r1,	G_ANY
	or	r1,	r0
	st	r1,	G_ANY
	l	r0,	G_TICK
	add	r0,	#1
	st	r0,	G_TICK
	cmp	r0,	#STEPS
	gbge	_g_step
	gjmp	_g_out
_g_step:
	mov	r0,	#0
	st	r0,	G_TICK
	l	r12,	G_DIR			;r12 = hướng đã chốt
	st	r0,	G_DIR
	l	r14,	G_ANY			;r14 = có phím trong bước vừa rồi
	st	r0,	G_ANY
	mov	r15,	#0			;r15 = 1 nếu phím vừa mới nhấn (không phải đang giữ)
	l	r0,	G_PREV
	st	r14,	G_PREV
	cmp	r14,	#0
	gbeq	_g_edge_done
	cmp	r0,	#0
	gbne	_g_edge_done
	mov	r15,	#1
_g_edge_done:
	l	r0,	G_OVER
	cmp	r0,	#0
	gbeq	_g_play
	cmp	r15,	#0
	gbeq	_g_draw
	bl	game_reset
	gjmp	_g_draw

_g_play:
	mov	r0,	r12			;trái
	and	r0,	#1
	gbeq	_g_noleft
	l	r0,	G_PX
	cmp	r0,	#4
	gblt	_g_px_min
	add	r0,	#-3
	gjmp	_g_left_store
_g_px_min:
	mov	r0,	#1
_g_left_store:
	st	r0,	G_PX
_g_noleft:
	mov	r0,	r12			;phải
	and	r0,	#2
	gbeq	_g_blocks
	l	r0,	G_PX
	add	r0,	#3
	cmp	r0,	#167
	gble	_g_right_store
	mov	r0,	#167
_g_right_store:
	st	r0,	G_PX
;---- 3 khối rơi: r10:r11 = con trỏ (x,y), r8 = đếm
_g_blocks:
	mov	r10,	#BYTE1 G_BLK
	mov	r11,	#BYTE2 G_BLK
	mov	r8,	#3
_g_bl:
	l	r0,	01h[er10]
	l	r1,	G_SPD
	add	r0,	r1
	st	r0,	01h[er10]
	cmp	r0,	#53
	gblt	_g_bl_pass
	cmp	r0,	#61
	gbge	_g_bl_pass
	l	r2,	[er10]
	l	r3,	G_PX
	mov	r4,	r2
	add	r4,	#6
	cmp	r4,	r3
	gble	_g_bl_pass
	mov	r4,	r3
	add	r4,	#24
	cmp	r4,	r2
	gble	_g_bl_pass
	l	r1,	G_LIVES			;trúng
	add	r1,	#-1
	st	r1,	G_LIVES
	bl	block_respawn
	gjmp	_g_bl_next
_g_bl_pass:
	l	r0,	01h[er10]
	cmp	r0,	#64
	gblt	_g_bl_next
	l	r1,	G_SCORE			;lọt xuống đáy: +1 điểm
	add	r1,	#1
	st	r1,	G_SCORE
	bl	block_respawn
_g_bl_next:
	add	er10,	#2
	add	r8,	#-1
	gbne	_g_bl
;---- tốc độ theo điểm
	l	r0,	G_SCORE
	mov	r1,	#1
	cmp	r0,	#8
	gblt	_g_spd_set
	mov	r1,	#2
	cmp	r0,	#20
	gblt	_g_spd_set
	mov	r1,	#3
	cmp	r0,	#40
	gblt	_g_spd_set
	mov	r1,	#4
_g_spd_set:
	st	r1,	G_SPD
	l	r0,	G_LIVES
	cmp	r0,	#0
	gbne	_g_draw
	mov	r0,	#1
	st	r0,	G_OVER
;---- vẽ
_g_draw:
	bl	_clear_DDD4
	mov	r0,	#1
	st	r0,	0D139h			;vẽ vào buffer DDD4
	mov	r0,	#0
	st	r0,	0D138h
	mov	r0,	#0Ah
	st	r0,	0D137h			;chữ nhỏ 6 px
	mov	r0,	#0			;viền sân chơi
	mov	r1,	#8
	mov	r2,	#191
	mov	r3,	#8
	bl	fw_line_draw
	mov	r0,	#0
	mov	r1,	#63
	mov	r2,	#191
	mov	r3,	#63
	bl	fw_line_draw
	mov	r0,	#0
	mov	r1,	#8
	mov	r2,	#0
	mov	r3,	#63
	bl	fw_line_draw
	mov	r0,	#191
	mov	r1,	#8
	mov	r2,	#191
	mov	r3,	#63
	bl	fw_line_draw
	l	r4,	G_PX			;thanh của người chơi
	mov	r5,	#58
	mov	r6,	#24
	mov	r7,	#3
	bl	fillrect
	mov	r10,	#BYTE1 G_BLK
	mov	r11,	#BYTE2 G_BLK
	mov	r8,	#3
_g_db:
	l	r4,	[er10]
	l	r5,	01h[er10]
	mov	r6,	#6
	mov	r7,	#6
	bl	fillrect
	add	er10,	#2
	add	r8,	#-1
	gbne	_g_db
;---- chữ: "Score n" và "Lives n"
	mov	r0,	#BYTE1 G_STR
	mov	r1,	#BYTE2 G_STR
	mov	r2,	#BYTE1 s_score
	mov	r3,	#BYTE2 s_score
	bl	copy_rom
	mov	er2,	er0
	l	r0,	G_SCORE
	bl	fw_hex_to_dec
	mov	r0,	#2
	mov	r1,	#0
	mov	r2,	#BYTE1 G_STR
	mov	r3,	#BYTE2 G_STR
	bl	_line_print
	mov	r0,	#BYTE1 G_STR
	mov	r1,	#BYTE2 G_STR
	mov	r2,	#BYTE1 s_lives
	mov	r3,	#BYTE2 s_lives
	bl	copy_rom
	mov	er2,	er0
	l	r0,	G_LIVES
	bl	fw_hex_to_dec
	mov	r0,	#130
	mov	r1,	#0
	mov	r2,	#BYTE1 G_STR
	mov	r3,	#BYTE2 G_STR
	bl	_line_print
	l	r0,	G_OVER
	cmp	r0,	#0
	gbeq	_g_show
	mov	r0,	#BYTE1 G_STR
	mov	r1,	#BYTE2 G_STR
	mov	r2,	#BYTE1 s_over
	mov	r3,	#BYTE2 s_over
	bl	copy_rom
	mov	r0,	#66
	mov	r1,	#22
	mov	r2,	#BYTE1 G_STR
	mov	r3,	#BYTE2 G_STR
	bl	_line_print
	mov	r0,	#BYTE1 G_STR
	mov	r1,	#BYTE2 G_STR
	mov	r2,	#BYTE1 s_again
	mov	r3,	#BYTE2 s_again
	bl	copy_rom
	mov	r0,	#36
	mov	r1,	#40
	mov	r2,	#BYTE1 G_STR
	mov	r3,	#BYTE2 G_STR
	bl	_line_print
_g_show:
	bl	_render_DDD4
_g_out:
	pop	er14
	pop	pc

;---- game_delay: _delay(er0) rồi khôi phục ngắt/timer (nếu một phím đánh thức delay sớm, nó return khi ngắt VẪN TẮT:
;     vào menu lúc đó dễ mất phím đầu -> phải nhấn hai lần)
game_delay:
	push	lr
	bl	_delay
	bl	fw_delay_tail
	pop	pc

;---- read_arrows: quét thẳng ma trận phím: r0 bit0 = trái (hàng 04h, cột 40h), bit1 = phải (hàng 08h, cột 80h)
read_arrows:
	push	lr
	mov	r4,	#0
	mov	r1,	#04h
	st	r1,	0F046h
	l	r0,	0F040h
	xor	r0,	#255
	and	r0,	#40h
	beq	_g_ra_r
	mov	r4,	#1
_g_ra_r:
	mov	r1,	#08h
	st	r1,	0F046h
	l	r0,	0F040h
	xor	r0,	#255
	and	r0,	#80h
	beq	_g_ra_done
	or	r4,	#2
_g_ra_done:
	bl	fw_zero_KO
	mov	r0,	r4
	pop	pc

;---- game_reset
game_reset:
	push	lr
	l	er0,	0F022h			;bộ đếm timer -> trộn vào hạt giống ngẫu nhiên
	l	er2,	G_RNG
	add	er0,	er2
	add	er0,	#1
	st	er0,	G_RNG
	mov	r0,	#84
	st	r0,	G_PX
	mov	r0,	#0
	st	r0,	G_SCORE
	st	r0,	G_OVER
	mov	r0,	#3
	st	r0,	G_LIVES
	mov	r0,	#1
	st	r0,	G_SPD
	mov	r10,	#BYTE1 G_BLK
	mov	r11,	#BYTE2 G_BLK
	mov	r8,	#3
	mov	r9,	#9
_g_rs:
	bl	rnd_x
	st	r0,	[er10]
	st	r9,	01h[er10]
	add	r9,	#19
	add	er10,	#2
	add	r8,	#-1
	gbne	_g_rs
	pop	pc

;---- block_respawn: khối ở [er10] về đỉnh, x ngẫu nhiên
block_respawn:
	push	lr
	bl	rnd_x
	st	r0,	[er10]
	mov	r0,	#9
	st	r0,	01h[er10]
	pop	pc

;---- rnd_x: r0 = 2 + ngẫu nhiên(0..181)   (LCG 16 bit: x = x*1029 + 1)
rnd_x:
	l	er4,	G_RNG
	mov	er0,	er4
	mov	er2,	er4
	add	er2,	er2
	add	er2,	er2
	add	er0,	er2
	mov	r2,	r4
	sll	r2,	#2
	mov	r3,	r2
	mov	r2,	#0
	add	er0,	er2
	add	er0,	#1
	st	er0,	G_RNG
	mov	r0,	r1
	mov	r1,	#0
	mov	r2,	#182
	div	er0,	r2
	add	r2,	#2
	mov	r0,	r2
	rt

;---- fillrect: r4=x r5=y r6=w r7=h (giữ nguyên r8..r15)
fillrect:
	push	lr
_g_fr:
	mov	r0,	r4
	mov	r1,	r5
	mov	r2,	r4
	add	r2,	r6
	add	r2,	#-1
	mov	r3,	r5
	bl	fw_line_draw
	add	r5,	#1
	add	r7,	#-1
	bne	_g_fr
	pop	pc

;---- copy_rom: chép chuỗi trong ROM seg 3 (er2) sang RAM (er0); trả er0 = chỗ ký tự kết thúc
copy_rom:
	push	er4
	mov	er4,	er0
_g_cr:
	dsri	3
	l	r0,	[er2]
	st	r0,	[er4]
	add	er2,	#1
	add	er4,	#1
	mov	r0,	r0
	bne	_g_cr
	add	er4,	#-1
	mov	er0,	er4
	pop	er4
	rt

s_score:
	DB	83, 99, 111, 114, 101, 32, 0, 0
s_lives:
	DB	76, 105, 118, 101, 115, 32, 0, 0
s_over:
	DB	71, 65, 77, 69, 32, 79, 86, 69, 82, 0
s_again:
	DB	65, 78, 89, 32, 75, 69, 89, 32, 61, 32, 65, 71, 65, 73, 78, 0
