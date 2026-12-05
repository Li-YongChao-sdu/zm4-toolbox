# -*- coding: utf-8 -*-
"""纯 Python 的 AES-256-CBC（仅用于安卓等没有 pycryptodome 的环境）。

桌面版仍优先用 pycryptodome；这里只在 Crypto 导入失败时兜底，
算法与 OpenSSL 兼容：PKCS#7 填充 + CBC。
"""
import base64


def _rotl8(value, shift):
    return ((value << shift) | (value >> (8 - shift))) & 0xFF


def _xtime(value):
    return ((value << 1) ^ (0x1B if value & 0x80 else 0)) & 0xFF


def _build_sbox():
    sbox = [0] * 256
    p = q = 1
    while True:
        p = p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        value = q ^ _rotl8(q, 1) ^ _rotl8(q, 2) ^ _rotl8(q, 3) ^ _rotl8(q, 4)
        sbox[p] = value ^ 0x63
        if p == 1:
            break
    sbox[0] = 0x63
    return sbox


SBOX = _build_sbox()


def _expand_key(key):
    if len(key) != 32:
        raise ValueError("AES-256 需要 32 字节密钥")
    words = [list(key[4 * i:4 * i + 4]) for i in range(8)]
    rcon = 1
    for i in range(8, 60):
        temp = list(words[i - 1])
        if i % 8 == 0:
            temp = temp[1:] + temp[:1]
            temp = [SBOX[b] for b in temp]
            temp[0] ^= rcon
            rcon = _xtime(rcon)
        elif i % 8 == 4:
            temp = [SBOX[b] for b in temp]
        words.append([words[i - 8][j] ^ temp[j] for j in range(4)])
    return words


def _add_round_key(state, words, round_index):
    for column in range(4):
        word = words[4 * round_index + column]
        for row in range(4):
            state[4 * column + row] ^= word[row]


def _shift_rows(state):
    result = [0] * 16
    for column in range(4):
        for row in range(4):
            result[4 * column + row] = state[4 * ((column + row) % 4) + row]
    return result


def _mix_columns(state):
    result = [0] * 16
    for column in range(4):
        a = state[4 * column:4 * column + 4]
        total = a[0] ^ a[1] ^ a[2] ^ a[3]
        result[4 * column + 0] = a[0] ^ total ^ _xtime(a[0] ^ a[1])
        result[4 * column + 1] = a[1] ^ total ^ _xtime(a[1] ^ a[2])
        result[4 * column + 2] = a[2] ^ total ^ _xtime(a[2] ^ a[3])
        result[4 * column + 3] = a[3] ^ total ^ _xtime(a[3] ^ a[0])
    return result


def encrypt_block(block, words):
    state = list(block)
    _add_round_key(state, words, 0)
    for round_index in range(1, 14):
        state = [SBOX[b] for b in state]
        state = _shift_rows(state)
        state = _mix_columns(state)
        _add_round_key(state, words, round_index)
    state = [SBOX[b] for b in state]
    state = _shift_rows(state)
    _add_round_key(state, words, 14)
    return bytes(state)


def pad(data, block_size=16):
    fill = block_size - len(data) % block_size
    return data + bytes([fill]) * fill


def cbc_encrypt(key, iv, data):
    if len(iv) != 16:
        raise ValueError("IV 必须 16 字节")
    words = _expand_key(key)
    previous = bytes(iv)
    output = bytearray()
    for offset in range(0, len(data), 16):
        block = bytes(a ^ b for a, b in zip(data[offset:offset + 16], previous))
        previous = encrypt_block(block, words)
        output.extend(previous)
    return bytes(output)
