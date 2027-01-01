// Optional zero-dependency Rust accelerator for Wiz ROP toolchain (rop/libcompiler.py).
// Compile with: python rop/native/build.py
// Pure std only (no Cargo / external crates needed).

use std::collections::HashMap;
use std::fs;
use std::slice;

const DENSE_LIMIT: usize = 0x100000; // 20-bit nX-U8/100 address space (1 MiB)
const EXT_DISAS_LIMIT: usize = 0x200000;

pub struct DisasIndex {
    raw: Vec<u8>,
    dense: Vec<u64>, // 0 = absent; else ((start as u64 + 1) | ((len as u64) << 32))
    overflow: HashMap<u32, (u32, u32)>,
    logical_len: usize,
}

#[inline]
fn parse_hex(bytes: &[u8]) -> Option<u32> {
    if bytes.is_empty() {
        return None;
    }
    let mut val = 0u32;
    for &c in bytes {
        let d = match c {
            b'0'..=b'9' => (c - b'0') as u32,
            b'a'..=b'f' => (c - b'a' + 10) as u32,
            b'A'..=b'F' => (c - b'A' + 10) as u32,
            _ => return None,
        };
        val = val.checked_mul(16)?.checked_add(d)?;
    }
    Some(val)
}

#[inline]
fn find_2(hay: &[u8], a: u8, b: u8) -> Option<usize> {
    if hay.len() < 2 {
        return None;
    }
    let end = hay.len() - 1;
    let mut i = 0;
    while i < end {
        if hay[i] == a && hay[i + 1] == b {
            return Some(i);
        }
        i += 1;
    }
    None
}

#[inline]
fn trim_end_ws(mut s: &[u8]) -> &[u8] {
    while let Some(&last) = s.last() {
        if matches!(last, b' ' | b'\t' | b'\r' | 0x0b | 0x0c) {
            s = &s[..s.len() - 1];
        } else {
            break;
        }
    }
    s
}

#[no_mangle]
pub unsafe extern "C" fn wiz_disas_load(path_ptr: *const u8, path_len: usize) -> *mut DisasIndex {
    if path_ptr.is_null() {
        return std::ptr::null_mut();
    }
    let path_bytes = slice::from_raw_parts(path_ptr, path_len);
    let path_str = match std::str::from_utf8(path_bytes) {
        Ok(s) => s,
        Err(_) => return std::ptr::null_mut(),
    };
    let raw = match fs::read(path_str) {
        Ok(b) => b,
        Err(_) => return std::ptr::null_mut(),
    };
    if raw.len() >= u32::MAX as usize {
        return std::ptr::null_mut();
    }

    let mut dense = vec![0u64; DENSE_LIMIT];
    let mut overflow: HashMap<u32, (u32, u32)> = HashMap::new();
    let mut max_plus_1: usize = 0;

    let mut pos = 0usize;
    let n = raw.len();
    while pos < n {
        let mut end = pos;
        while end < n && raw[end] != b'\n' {
            end += 1;
        }
        let line = &raw[pos..end];
        if line.first() == Some(&b'\t') {
            let mut search_from = 1usize;
            while search_from < line.len() {
                if let Some(rel_sep) = find_2(&line[search_from..], b';', b' ') {
                    let sep = search_from + rel_sep;
                    let after = &line[sep + 2..];
                    if let Some(bar) = find_2(after, b' ', b'|') {
                        if let Some(addr) = parse_hex(&after[..bar]) {
                            let text = trim_end_ws(&line[1..sep]);
                            let start = (pos + 1) as u32;
                            let tlen = text.len() as u32;
                            let a = addr as usize;
                            if a + 1 > max_plus_1 {
                                max_plus_1 = a + 1;
                            }
                            if a < dense.len() {
                                dense[a] = ((start as u64) + 1) | ((tlen as u64) << 32);
                            } else if a < EXT_DISAS_LIMIT {
                                dense.resize(a + 1, 0);
                                dense[a] = ((start as u64) + 1) | ((tlen as u64) << 32);
                            } else {
                                overflow.insert(addr, (start, tlen));
                            }
                            break;
                        }
                    }
                    search_from = sep + 2;
                } else {
                    break;
                }
            }
        }
        pos = end + 1;
    }

    Box::into_raw(Box::new(DisasIndex {
        raw,
        dense,
        overflow,
        logical_len: max_plus_1,
    }))
}

#[no_mangle]
pub unsafe extern "C" fn wiz_disas_len(idx: *const DisasIndex) -> usize {
    if idx.is_null() {
        return 0;
    }
    (*idx).logical_len
}

#[no_mangle]
pub unsafe extern "C" fn wiz_disas_get(
    idx: *const DisasIndex,
    addr: u32,
    out_len: *mut usize,
) -> *const u8 {
    if idx.is_null() || out_len.is_null() {
        return std::ptr::null();
    }
    let di = &*idx;
    let a = addr as usize;
    if a < di.dense.len() {
        let packed = di.dense[a];
        if packed == 0 {
            *out_len = 0;
            return std::ptr::null();
        }
        let start = (packed & 0xFFFF_FFFF) as usize - 1;
        let len = (packed >> 32) as usize;
        *out_len = len;
        return di.raw.as_ptr().add(start);
    }
    if let Some(&(start, len)) = di.overflow.get(&addr) {
        *out_len = len as usize;
        return di.raw.as_ptr().add(start as usize);
    }
    *out_len = 0;
    std::ptr::null()
}

#[no_mangle]
pub unsafe extern "C" fn wiz_disas_free(idx: *mut DisasIndex) {
    if !idx.is_null() {
        drop(Box::from_raw(idx));
    }
}

pub struct RomIndex {
    rom: Vec<u8>,
    offsets: Vec<u32>, // length DENSE_LIMIT + 1
    edges: Vec<u32>,
}

#[repr(C)]
pub struct AddrVec {
    pub ptr: *mut u32,
    pub len: usize,
    pub cap: usize,
}

#[inline]
fn branch_target(rom: &[u8], i: usize, n: usize) -> Option<usize> {
    let b0 = rom[i];
    let b1 = rom[i + 1];
    if b1 == 0xCE {
        let off = (b0 as i8) as i32;
        let tgt = (i & 0xF0000) | (((i as i32 + (off + 1) * 2) as usize) & 0xFFFF);
        return Some(tgt);
    }
    if b0 == 0x00 && (b1 & 0xF0) == 0xF0 && i + 3 < n {
        let tgt = ((b1 as usize & 0x0F) << 16) | ((rom[i + 3] as usize) << 8) | rom[i + 2] as usize;
        return Some(tgt);
    }
    if b0 == 0x01
        && (b1 & 0xF0) == 0xF0
        && i + 5 < n
        && rom[i + 4] == 0x8E
        && rom[i + 5] == 0xF2
    {
        let tgt = ((b1 as usize & 0x0F) << 16) | ((rom[i + 3] as usize) << 8) | rom[i + 2] as usize;
        return Some(tgt);
    }
    None
}

#[no_mangle]
pub unsafe extern "C" fn wiz_rom_build(rom_ptr: *const u8, rom_len: usize) -> *mut RomIndex {
    if rom_ptr.is_null() && rom_len > 0 {
        return std::ptr::null_mut();
    }
    let rom = if rom_len == 0 {
        Vec::new()
    } else {
        slice::from_raw_parts(rom_ptr, rom_len).to_vec()
    };
    let n = rom.len();
    let mut counts = vec![0u32; DENSE_LIMIT];
    let mut i = 0usize;
    while i + 1 < n {
        if let Some(tgt) = branch_target(&rom, i, n) {
            if tgt < DENSE_LIMIT {
                counts[tgt] += 1;
            }
        }
        i += 2;
    }

    let mut offsets = vec![0u32; DENSE_LIMIT + 1];
    let mut total = 0u32;
    for k in 0..DENSE_LIMIT {
        offsets[k] = total;
        total += counts[k];
    }
    offsets[DENSE_LIMIT] = total;

    let mut cursor = offsets[..DENSE_LIMIT].to_vec();
    let mut edges = vec![0u32; total as usize];
    let mut j = 0usize;
    while j + 1 < n {
        if let Some(tgt) = branch_target(&rom, j, n) {
            if tgt < DENSE_LIMIT {
                let slot = cursor[tgt] as usize;
                edges[slot] = j as u32;
                cursor[tgt] = (slot + 1) as u32;
            }
        }
        j += 2;
    }

    Box::into_raw(Box::new(RomIndex {
        rom,
        offsets,
        edges,
    }))
}

fn collect_equiv(idx: &RomIndex, seeds: &[u32]) -> Vec<u32> {
    if seeds.is_empty() {
        return Vec::new();
    }
    let mut visited = vec![0u64; DENSE_LIMIT / 64];
    let mut stack: Vec<u32> = Vec::with_capacity(seeds.len() * 2 + 16);
    let mut out: Vec<u32> = Vec::with_capacity(seeds.len() * 2 + 16);
    let mut overflow_seen: HashMap<u32, ()> = HashMap::new();

    for &s in seeds {
        let a = s as usize;
        if a < DENSE_LIMIT {
            let w = a >> 6;
            let bit = 1u64 << (a & 63);
            if (visited[w] & bit) == 0 {
                visited[w] |= bit;
                stack.push(s);
                out.push(s);
            }
        } else if overflow_seen.insert(s, ()).is_none() {
            out.push(s);
        }
    }

    while let Some(cur) = stack.pop() {
        let c = cur as usize;
        if c >= DENSE_LIMIT {
            continue;
        }
        let s = idx.offsets[c] as usize;
        let e = idx.offsets[c + 1] as usize;
        for &src in &idx.edges[s..e] {
            let a = src as usize;
            let w = a >> 6;
            let bit = 1u64 << (a & 63);
            if (visited[w] & bit) == 0 {
                visited[w] |= bit;
                stack.push(src);
                out.push(src);
            }
        }
    }
    out
}

fn into_addr_vec(mut v: Vec<u32>) -> *mut AddrVec {
    let av = Box::new(AddrVec {
        ptr: v.as_mut_ptr(),
        len: v.len(),
        cap: v.capacity(),
    });
    std::mem::forget(v);
    Box::into_raw(av)
}

#[no_mangle]
pub unsafe extern "C" fn wiz_rom_find_eq(
    idx: *const RomIndex,
    query_ptr: *const u32,
    query_len: usize,
) -> *mut AddrVec {
    if idx.is_null() {
        return into_addr_vec(Vec::new());
    }
    let seeds = if query_ptr.is_null() || query_len == 0 {
        &[][..]
    } else {
        slice::from_raw_parts(query_ptr, query_len)
    };
    into_addr_vec(collect_equiv(&*idx, seeds))
}

#[no_mangle]
pub unsafe extern "C" fn wiz_rom_opt_gadget(
    idx: *const RomIndex,
    needle_ptr: *const u8,
    needle_len: usize,
) -> *mut AddrVec {
    if idx.is_null() || needle_ptr.is_null() || needle_len == 0 || (needle_len & 1) != 0 {
        return into_addr_vec(Vec::new());
    }
    let ri = &*idx;
    let needle = slice::from_raw_parts(needle_ptr, needle_len);
    let rom = &ri.rom;
    let n = rom.len();
    let mut seeds = Vec::new();
    if needle_len <= n {
        let last = n - needle_len;
        let first0 = needle[0];
        let first1 = needle[1];
        let mut i = 0usize;
        while i <= last {
            if rom[i] == first0 && rom[i + 1] == first1 && &rom[i..i + needle_len] == needle {
                seeds.push(i as u32);
            }
            i += 2;
        }
    }
    into_addr_vec(collect_equiv(ri, &seeds))
}

#[no_mangle]
pub unsafe extern "C" fn wiz_addrvec_free(av: *mut AddrVec) {
    if !av.is_null() {
        let b = Box::from_raw(av);
        if !b.ptr.is_null() && b.cap > 0 {
            drop(Vec::from_raw_parts(b.ptr, b.len, b.cap));
        }
    }
}

#[no_mangle]
pub unsafe extern "C" fn wiz_rom_free(idx: *mut RomIndex) {
    if !idx.is_null() {
        drop(Box::from_raw(idx));
    }
}
