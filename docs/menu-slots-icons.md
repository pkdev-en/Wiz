# Tạo slot menu và đặt icon (fx-580VN X)

Chưa kiểm chứng trên máy thật: thử trên emulator trước.

## 1. Cú pháp cơ bản
    python3 patch_menu.py rom.bin app.wz out.bin --frame frame_580hexeditor.txt --dispatch --slot N [-m ...]

- `--frame frame_580hexeditor.txt`: app viết kiểu khung, `main()` chạy MỘT khung hình rồi `return`, không dùng `exit()`.
- `--dispatch`: phím ON/reset giữ nguyên app.
- `--slot N`: mục menu sẽ chạy app (1..12 là mục gốc, 13 = D, 14 = E).
- `-m ...`: chỉnh menu. Có thể lặp nhiều lần, mỗi `-m` một mục.

## 2. Tạo slot mới (13, 14)
Menu gốc có 12 mục, thêm được tối đa 2 mục:

    -m slot=13 dup=1          # thêm mục 13, nhân bản icon+tên của mục 1
    --slot 13                 # app chạy ở mục 13

Slot 14: thêm `-m slot=14 dup=1`.

## 3. Đặt icon
Icon 48x23 px, đơn sắc (138 byte). Dùng ảnh PNG bất kỳ:

    -m anh.png slot=13 thr=150 invert nokeep name=CUBE

- `thr=N`: ngưỡng đen/trắng (0-255).
- `invert`: đảo đen/trắng.
- `nokeep`: không giữ khung chung của các icon gốc (mặc định có giữ).
- `name=TEN`: đổi tên, chỉ ASCII không dấu, dài 3..(độ dài tên cũ), và tên cũ không được dùng chung với mục khác.
- `export=icon.png`: xuất icon hiện có ra PNG để xem/sửa.
- `swap=K`: đổi chỗ với mục K, `del`: xoá hẳn mục (các mục sau dồn lên; phải đứng riêng trong một `-m`), `func=N`: gán chức năng.

Lưu ý: `dup=1` dùng chung icon và tên với mục 1, nên `anh.png`/`name=` có thể ghi đè mục 1. Nếu cần icon và tên riêng cho slot 13, dùng `make_cube.py` (mục 4).

## 4. Icon + tên riêng cho slot mới: make_cube.py
Menu chỉ đọc icon trong vùng ROM 0..CFFF và vùng này không còn chỗ trống. `make_cube.py` đặt icon ở 3:F000 và hook 2:BA0C -> stub 3:F800 (chép icon vào RAM EA40 khi con trỏ >= 0xD000).

    python3 make_cube.py rom.bin out.bin [icon.png]

Tên "cube" ghi đè chuỗi "Recursion" (id 14). Muốn đổi app/icon/tên: sửa `examples/cube.wz`, hằng `NAME_*` và truyền PNG riêng. Icon PNG đi qua cùng bộ chuyển đổi như mục 3.

## 5. Lưu ý
- RAM E3D4..E9D3 bị menu ghi đè: đừng giả định biến giữ giá trị sau khi mở menu (mask giá trị, gọi `buffered(1)` mỗi khung).
- Bộ đệm icon EA40..EACB không được app dùng.

## Menu mở rộng (>14 mục): menu_ext.py  (CHƯA kiểm chứng trên máy thật)

Bảng menu được dời sang 3:F100, tối đa 28 mục (12 gốc + 16 mới). Mỗi mục có tên, icon, phím riêng.

    python3 menu_ext.py rom.bin out.bin --app examples/cube.wz --frame frame_580hexeditor.txt \
      --entry "name=cube,key=x,icon=cube.png,app" \
      --entry "name=Calc2,key=div,func=1"

- key = x | div | plus | minus | 0xNN | ký tự. Mã phím (token): × 0xA8, ÷ 0xA9, + 0xA6, − 0xA7. Mã ký tự để in nhãn khác hẳn: × 0x24, ÷ 0x26, + 0x2B, − 0x2D.
- Không dùng được phím firmware đã chiếm: mã 49..57, 64, 66..73.
- icon=a.png (48x23, tuỳ chọn thr=, invert, nokeep); không có icon thì dùng lại icon mục 1.
- app = chạy app Wiz (chỉ 1 app, mode E0); func=K = chạy mode có sẵn K.
- RAM đệm: icon EA40..EACA (chỉ khi icon riêng); tên được chép vào stack tạm (không dùng RAM cố định). (biến app phải nằm dưới EA40).
- Cách sửa nếu lỗi: icon sai -> kiểm tra stub S_icon; phím không ăn -> thử key khác / kiểm tra mã 0xA8.

## Vẽ bằng hàm có sẵn của máy (không dùng back buffer của Wiz) — examples/cube_fw.wz
RAM E000-E7FF (back buffer Wiz) đè lên bitmap của OS -> các mode sau ra màn rác. Trên cwapp `buffered()/flip()` là no-op;
muốn mượt: vẽ vào buffer DDD4 của OS bằng hàm firmware rồi render:
  asm "BL 08C60H"   (xoá DDD4)   poke(0xD139,1); poke(0xD138,0)   (vẽ vào DDD4, không đảo)
  fwline(): nạp R0..R3 = x1,y1,x2,y2 từ RAM EA00..EA03 rồi asm "BL 08E62H" (line_draw)
  asm "BL 0947CH"   (render DDD4 lên LCD)
Hàm firmware khác: char_print_1byte 0:904E (r0 cột, r1 hàng, r2 ký tự), pixel_draw 0:91FC, fill_screen 0:8C0C.

## Nhiều app Wiz trong một ROM (menu_ext.py)
`--app a.wz --app b.wz ...` (tối đa 8, lặp được) → app thứ k chạy ở mode `E0+k-1`; mục menu chọn app bằng `app=N` (1-based).
Mỗi app là một ảnh riêng ở 3:0E40.. (có runtime riêng), nối chuỗi qua `_TRAMP`/`_TRAMP3`; mode lạ rơi xuống ảnh kế rồi mã gốc.
Icon/tên nằm ở segment 3 được copy ra STACK khi vẽ menu (không dùng RAM Wiz).
Ví dụ 16 mục: examples/cube_fw.wz, game_fw.wz, note_fw.wz, info_fw.wz (vẽ bằng hàm firmware, trạng thái dùng cờ magic vì menu xoá E3D4..E9D3).

## Tên tiếng Việt và mục SETUP (chưa kiểm chứng)
- `--entry "name=Cube,name_vi=Khối lập phương,..."`: máy để tiếng Việt (byte D12B = 1) thì hiện name_vi. Chữ có dấu tự đổi sang mã font máy (F4 10..95, bảng trong vncw.py).
- `--setting-name/--setting-name-vi/--setting-line/--setting-line-vi`: thêm mục thứ 15 vào SETUP, mở trang tối đa 4 dòng, bấm phím bất kỳ để về.
- Ô chữ 64 byte `EN\0VI\0`: tên mục menu ở 3:EC00, bảng SETUP 3:E800, tên mục 3:E840, 4 dòng 3:E880. App Wiz phải kết thúc trước 3:E800.
- Lệnh build mẫu: `python3 custom_rom.py examples/mod_test.ini`.

- file nay dc viet boi claude va pkdev-en
- phan lon la claude viet (bo sung them ngon tu :/\ )