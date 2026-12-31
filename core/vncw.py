"""Mã chữ Việt của font fx-580VN X (font to): mỗi chữ có dấu = 2 byte F4 xx, xx = 10h..95h.
Bảng đọc từ font trong ROM (0:38B2 -> trang F4). python3 vncw.py "chữ" in ra hex."""
import sys
import unicodedata

from font_vn import VN_CHARS

_T = ('ẠẮẰẶẤẦẨẬẼẸẾỀỂỄỆỐ'    # 10
      'ỒỔỖỘỢỚỜỞỊỎỌỈỦŨỤỲ'    # 20
      'Õắằặấầẩậẽẹếềểễệố'     # 30
      'ồổỗỠƠộờởịỰỨỪỬơớƯ'     # 40
      'ÀÁÂÃẢĂẳẵÈÉÊẺÌÍĨỳ'    # 50
      'ĐứÒÓÔạỷừửÙÚỹỵÝỡư'     # 60
      'àáâãảăữẫèéêẻìíĩỉ'     # 70
      'đựòóôõỏọụùúũủýợỮ'     # 80
      'ẲẴẪỶỸỴ')              # 90
_T = unicodedata.normalize('NFC', _T)
assert len(_T) == 134 and set(_T) == set(VN_CHARS), (len(_T), set(VN_CHARS) ^ set(_T))
CODE = {c: 0x10 + i for i, c in enumerate(_T)}


def encode(s):
    out = bytearray()
    for c in unicodedata.normalize('NFC', s):
        if c in CODE:
            out += bytes([0xF4, CODE[c]])
        elif 32 <= ord(c) < 127:
            out.append(ord(c))
        else:
            raise ValueError('ký tự không có trong font máy: %r' % c)
    return bytes(out)


def decode(b):
    out, i = '', 0
    while i < len(b):
        if b[i] == 0xF4 and i + 1 < len(b) and 0x10 <= b[i + 1] <= 0x95:
            out += _T[b[i + 1] - 0x10]
            i += 2
        else:
            out += chr(b[i])
            i += 1
    return out


if __name__ == '__main__':
    print(encode(sys.argv[1]).hex(' '))
