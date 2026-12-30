"""
Eigene CUDA-Kernel: Matrix-Vektor-Produkte direkt auf GGUF-Blockdaten für jedes Blockformat
(klassische Q4/Q5/Q8, K-Quants, die IQ-Familie, MXFP4, ternäre und 1-Bit-Formate).  Nichts wird entpackt,
jedes Gewichtsbyte wird einmal gelesen.  Genutzt für ein Token je Schritt: MoE-Experten (auch aus
gepinntem RAM, direkt über PCIe gelesen) und dichte Schichten in Formaten ohne int4-Pfad (IMMER_GEPACKT).

Jedes Format liefert eine Device-Funktion "32 Gewichte eines Blocks mal 32 Eingaben";
ein Kernel-Gerüst je Format macht daraus y[e, row] = W_ids[e][row, :] . x_e, wobei
x_e entweder eine von allen Experten geteilte Eingabe oder die eigene Eingabe jedes Experten ist.
Ein zweites (`mm`) multipliziert eine Matrix mit wenigen Eingabezeilen und liest die Gewichte einmal.

Der CUDA-Quelltext wird zur Laufzeit pro benötigtem Format mit NVRTC übersetzt (Lazy-Compile),
das im PyTorch-Wheel mitkommt (kein Toolkit, kein Host-Compiler), und über die Driver-API auf dem
aktuellen Stream von torch gestartet, sodass sich die Starts in CUDA-Graphs aufzeichnen lassen.
Ohne NVRTC oder bei Fehlern weichen die Aufrufer auf das Entpacken mit torch aus (quant.py).
"""
from __future__ import annotations

import ctypes
import functools
import glob
import os
import threading
import time
from typing import Optional

import torch

from . import debuglog as dbg

THREADS = 256                 # 8 Warps je Block, je Warp eine Ausgabezeile auf einmal
BLOECKE_JE_SM = 2             # mv: Blöcke je Multiprozessor (jeder läuft über mehrere Zeilen)
MM_ZEILEN = 16                # Eingabezeilen eines `mm`-Aufrufs (Gewichte einmal für alle gelesen)
MM_GROESSEN = tuple(range(2, MM_ZEILEN + 1))   # ein Kernel je Zeilenzahl
MM_SPALTEN = 1024             # mm: Spalten von X je Shared-Memory-Tile
MM_JE_WARP = 4                # mm: Zeilen je Warp (ein Tile von X bedient 8 * 4 Zeilen)
_MAX_DYNAMIC_SHARED = 8       # CU_FUNC_ATTRIBUTE_MAX_DYNAMIC_SHARED_SIZE_BYTES


def _mm_bytes(m: int) -> int:
    return m * (MM_SPALTEN + MM_SPALTEN // 32) * 4

# Format -> (Werte je Block, Bytes je Block)
FORMATE = {
    "Q2_K": (256, 84), "Q3_K": (256, 110), "IQ1_S": (256, 50), "IQ1_M": (256, 56),
    "IQ2_XXS": (256, 66), "IQ2_XS": (256, 74), "IQ2_S": (256, 82), "IQ3_XXS": (256, 98),
    "IQ3_S": (256, 110), "IQ4_NL": (32, 18), "IQ4_XS": (256, 136), "MXFP4": (32, 17),
    "Q4_0": (32, 18), "Q4_1": (32, 20), "Q5_0": (32, 22), "Q5_1": (32, 24), "Q8_0": (32, 34),
    "Q4_K": (256, 144), "Q5_K": (256, 176), "Q6_K": (256, 210),
    "Q1_0": (128, 18), "Q2_0": (64, 18), "PQ2_0": (128, 34), "TQ2_0": (256, 66), "TQ1_0": (256, 54),
    "PTQ1_0": (128, 28),
}
# Formate ohne int4-Pfad (qlinear): bleiben immer im Blockformat
IMMER_GEPACKT = frozenset(("Q2_K", "Q3_K", "IQ1_S", "IQ1_M", "IQ2_XXS", "IQ2_XS", "IQ2_S", "IQ3_XXS",
                           "IQ3_S", "IQ4_NL", "IQ4_XS", "MXFP4", "Q1_0", "Q2_0", "PQ2_0", "TQ2_0", "TQ1_0",
                           "PTQ1_0"))

# Welche IQ-Gittertabellen ein Format braucht (alle übrigen Formate brauchen keine)
_IQ_TABELLEN_FUER = {
    "IQ2_XXS": (("IQ2XXS_GRID", "u64"),),
    "IQ2_XS": (("IQ2XS_GRID", "u64"),),
    "IQ2_S": (("IQ2S_GRID", "u64"),),
    "IQ3_XXS": (("IQ3XXS_GRID", "u32"),),
    "IQ3_S": (("IQ3S_GRID", "u32"),),
    "IQ1_S": (("IQ1S_GRID", "u64"),),
    "IQ1_M": (("IQ1S_GRID", "u64"),),
}

_GRUNDLAGEN = r'''
typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long long u64;
__device__ __forceinline__ float h2f(unsigned short u) {
    float f; asm("cvt.f32.f16 %0, %1;" : "=f"(f) : "h"(u)); return f;
}
__device__ __forceinline__ float bf2f(unsigned short u) { return __uint_as_float(((u32)u) << 16); }
// blocks of odd size (MXFP4: 17 bytes) are not aligned: read multi-byte fields bytewise
__device__ __forceinline__ u32 ld16(const u8* p) { return p[0] | ((u32)p[1] << 8); }
__device__ __forceinline__ u32 ld32(const u8* p) { return ld16(p) | (ld16(p + 2) << 16); }
__device__ __forceinline__ u32 ksign7(u32 s) { return s | ((__popc(s) & 1) << 7); }
__device__ __forceinline__ float warp_sum(float s) {
    for (int o = 16; o > 0; o >>= 1) s += __shfl_xor_sync(0xffffffffu, s, o);
    return s;
}
// Inputs of the format functions: a float pointer (one row, result float) or XS<M> (M rows
// in shared memory, result V<M>) - each weight is decoded once for all rows.
template <int M> struct V {
    float v[M];
    __device__ __forceinline__ V() {
        #pragma unroll
        for (int m = 0; m < M; ++m) v[m] = 0.f;
    }
};
template <int M> __device__ __forceinline__ V<M> operator*(float a, const V<M>& b) {
    V<M> r;
    #pragma unroll
    for (int m = 0; m < M; ++m) r.v[m] = a * b.v[m];
    return r;
}
template <int M> __device__ __forceinline__ V<M> operator+(const V<M>& a, const V<M>& b) {
    V<M> r;
    #pragma unroll
    for (int m = 0; m < M; ++m) r.v[m] = a.v[m] + b.v[m];
    return r;
}
template <int M> __device__ __forceinline__ V<M> operator-(const V<M>& a, const V<M>& b) {
    V<M> r;
    #pragma unroll
    for (int m = 0; m < M; ++m) r.v[m] = a.v[m] - b.v[m];
    return r;
}
template <int M> __device__ __forceinline__ V<M>& operator+=(V<M>& a, const V<M>& b) {
    #pragma unroll
    for (int m = 0; m < M; ++m) a.v[m] += b.v[m];
    return a;
}
template <int M> struct XS {
    const float* p;
    int stride;
    __device__ __forceinline__ V<M> operator[](int i) const {
        V<M> r;
        #pragma unroll
        for (int m = 0; m < M; ++m) r.v[m] = p[m * stride + i];
        return r;
    }
    __device__ __forceinline__ XS operator+(int o) const { XS r = {p + o, stride}; return r; }
};
template <class X> struct Res { typedef float T; };
template <int M> struct Res<XS<M> > { typedef V<M> T; };
#define RT typename Res<X>::T

// 8 unsigned grid bytes with signs (bit j of sg set: negative) times x[0..7]
template <class X> __device__ __forceinline__ RT grid8(u64 g, u32 sg, X x) {
    RT s = RT();
    #pragma unroll
    for (int j = 0; j < 8; ++j) {
        const float v = (float)((g >> (8 * j)) & 255);
        s += ((sg >> j) & 1 ? -v : v) * x[j];
    }
    return s;
}
template <class X> __device__ __forceinline__ RT grid4(u32 g, u32 sg, X x) {
    RT s = RT();
    #pragma unroll
    for (int j = 0; j < 4; ++j) {
        const float v = (float)((g >> (8 * j)) & 255);
        s += ((sg >> j) & 1 ? -v : v) * x[j];
    }
    return s;
}
template <class X> __device__ __forceinline__ RT iq1_grid(u64 g, X x, RT* sx) {
    RT s = RT(), t = RT();
    #pragma unroll
    for (int j = 0; j < 8; ++j) {
        s += (float)(signed char)((g >> (8 * j)) & 255) * x[j];
        t += x[j];
    }
    *sx = t;
    return s;
}
// 6-bit scale and min of sub-block s from the 12 packed bytes (ggml get_scale_min_k4)
__device__ __forceinline__ void skala_k4(const u8* sc, int s, float* d, float* m) {
    if (s < 4) { *d = (float)(sc[s] & 63); *m = (float)(sc[s + 4] & 63); }
    else {
        *d = (float)((sc[s + 4] & 15) | ((sc[s - 4] >> 6) << 4));
        *m = (float)((sc[s + 4] >> 4) | ((sc[s] >> 6) << 4));
    }
}
// five trits per byte (3^5 = 243 < 256) as a fixed-point fraction: trit n of v = ((v 3^n) & 255) 3 >> 8
__device__ __forceinline__ float trit(u32 v, int n) {
    const u32 p = n == 0 ? 1u : n == 1 ? 3u : n == 2 ? 9u : n == 3 ? 27u : 81u;
    return (float)((((v * p) & 255u) * 3u) >> 8);
}
// qs in two stages of A and B columns (five values per byte each), then QH bytes of four values
template <int A, int B, int QH, class X> __device__ __forceinline__ RT dot_trits(const u8* b, int s, X x) {
    RT r = RT(), ax = RT();
    #pragma unroll
    for (int t = 0; t < 32; ++t) {
        const int e = 32 * s + t;
        int i, n;
        if (e < 5 * A) { i = e % A; n = e / A; }
        else if (e < 5 * (A + B)) { const int f = e - 5 * A; i = A + f % B; n = f / B; }
        else { const int f = e - 5 * (A + B); i = A + B + f % QH; n = f / QH; }
        r += trit(b[i], n) * x[t];
        ax += x[t];
    }
    return r - ax;
}
__constant__ float KV_IQ4NL[16] = {-127, -104, -83, -65, -49, -35, -22, -10, 1, 13, 25, 38, 53, 69, 89, 113};
__constant__ float KV_MXFP4[16] = {0, 1, 2, 3, 4, 6, 8, 12, 0, -1, -2, -3, -4, -6, -8, -12};
'''

# dot_<FORMAT>(Block, Einheit s aus 32 Werten im Block, x dieser 32 Werte, Werttabellen) – einzeln je Format
_FORMAT_CODE = {
    "Q2_K": r'''
template <class X> __device__ __forceinline__ RT dot_Q2_K(const u8* b, int s, X x, const float* kv) {
    const float d = h2f(ld16(b + 80)), dmin = h2f(ld16(b + 82));
    const u8* q = b + 16 + (s >> 2) * 32;
    const int sh = 2 * (s & 3);
    RT r = RT();
    #pragma unroll
    for (int h = 0; h < 2; ++h) {
        const u32 sc = b[2 * s + h];
        RT aq = RT(), ax = RT();
        #pragma unroll
        for (int t = 0; t < 16; ++t) {
            aq += (float)((q[16 * h + t] >> sh) & 3) * x[16 * h + t];
            ax += x[16 * h + t];
        }
        r += d * (float)(sc & 15) * aq - dmin * (float)(sc >> 4) * ax;
    }
    return r;
}
''',
    "Q3_K": r'''
template <class X> __device__ __forceinline__ RT dot_Q3_K(const u8* b, int s, X x, const float* kv) {
    const u8* hm = b;
    const u8* q = b + 32 + (s >> 2) * 32;
    const u8* sc = b + 96;
    const float d = h2f(ld16(b + 108));
    const int sh = 2 * (s & 3);
    RT r = RT();
    #pragma unroll
    for (int h = 0; h < 2; ++h) {
        const int k = 2 * s + h;
        const int lo = k < 8 ? (sc[k] & 15) : (sc[k - 8] >> 4);
        const int hi = (sc[8 + (k & 3)] >> (2 * (k >> 2))) & 3;
        RT a = RT();
        #pragma unroll
        for (int t = 0; t < 16; ++t) {
            const int i = 16 * h + t;
            const int v = ((q[i] >> sh) & 3) - (((hm[i] >> s) & 1) ? 0 : 4);
            a += (float)v * x[i];
        }
        r += d * (float)((lo | (hi << 4)) - 32) * a;
    }
    return r;
}
''',
    "IQ2_XXS": r'''
template <class X> __device__ __forceinline__ RT dot_IQ2_XXS(const u8* b, int s, X x, const float* kv) {
    const u8* q = b + 2 + 8 * s;
    const u32 aux0 = ld32(q), aux1 = ld32(q + 4);
    RT r = RT();
    #pragma unroll
    for (int l = 0; l < 4; ++l)
        r += grid8(IQ2XXS_GRID[(aux0 >> (8 * l)) & 255], ksign7((aux1 >> (7 * l)) & 127), x + 8 * l);
    return h2f(ld16(b)) * (0.125f + 0.25f * (float)(aux1 >> 28)) * r;
}
''',
    "IQ2_XS": r'''
template <class X> __device__ __forceinline__ RT dot_IQ2_XS(const u8* b, int s, X x, const float* kv) {
    const float d = h2f(ld16(b));
    const u32 sc = b[66 + s];
    RT r = RT();
    #pragma unroll
    for (int l = 0; l < 4; ++l) {
        const u32 q = ld16(b + 2 + 2 * (4 * s + l));
        const float db = d * (0.125f + 0.25f * (float)(l < 2 ? sc & 15 : sc >> 4));
        r += db * grid8(IQ2XS_GRID[q & 511], ksign7(q >> 9), x + 8 * l);
    }
    return r;
}
''',
    "IQ2_S": r'''
template <class X> __device__ __forceinline__ RT dot_IQ2_S(const u8* b, int s, X x, const float* kv) {
    const float d = h2f(ld16(b));
    const u8* qs = b + 2; const u8* sg = b + 34; const u32 qh = b[66 + s], sc = b[74 + s];
    RT r = RT();
    #pragma unroll
    for (int l = 0; l < 4; ++l) {
        const u32 g = qs[4 * s + l] | ((qh << (8 - 2 * l)) & 0x300);
        const float db = d * (0.125f + 0.25f * (float)(l < 2 ? sc & 15 : sc >> 4));
        r += db * grid8(IQ2S_GRID[g], sg[4 * s + l], x + 8 * l);
    }
    return r;
}
''',
    "IQ3_XXS": r'''
template <class X> __device__ __forceinline__ RT dot_IQ3_XXS(const u8* b, int s, X x, const float* kv) {
    const u8* qs = b + 2 + 8 * s;
    const u32 aux = ld32(b + 66 + 4 * s);
    RT r = RT();
    #pragma unroll
    for (int l = 0; l < 4; ++l) {
        const u32 sg = ksign7((aux >> (7 * l)) & 127);
        r += grid4(IQ3XXS_GRID[qs[2 * l]], sg, x + 8 * l) + grid4(IQ3XXS_GRID[qs[2 * l + 1]], sg >> 4, x + 8 * l + 4);
    }
    return h2f(ld16(b)) * (0.25f + 0.5f * (float)(aux >> 28)) * r;
}
''',
    "IQ3_S": r'''
template <class X> __device__ __forceinline__ RT dot_IQ3_S(const u8* b, int s, X x, const float* kv) {
    const u8* qs = b + 2 + 8 * s; const u32 qh = b[66 + s]; const u8* sg = b + 74 + 4 * s;
    const u32 sc = (b[106 + (s >> 1)] >> (4 * (s & 1))) & 15;
    RT r = RT();
    #pragma unroll
    for (int l = 0; l < 4; ++l) {
        const u32 g1 = qs[2 * l] | (((qh >> (2 * l)) & 1) << 8);
        const u32 g2 = qs[2 * l + 1] | (((qh >> (2 * l + 1)) & 1) << 8);
        r += grid4(IQ3S_GRID[g1], sg[l], x + 8 * l) + grid4(IQ3S_GRID[g2], sg[l] >> 4, x + 8 * l + 4);
    }
    return h2f(ld16(b)) * (float)(1 + 2 * sc) * r;
}
''',
    "IQ1_S": r'''
template <class X> __device__ __forceinline__ RT dot_IQ1_S(const u8* b, int s, X x, const float* kv) {
    const u32 qh = ld16(b + 34 + 2 * s);
    const float dl = h2f(ld16(b)) * (float)(2 * ((qh >> 12) & 7) + 1);
    const float delta = (qh & 0x8000) ? -0.125f : 0.125f;
    RT r = RT(), ax = RT(), t;
    #pragma unroll
    for (int l = 0; l < 4; ++l) {
        r += iq1_grid(IQ1S_GRID[b[2 + 4 * s + l] | (((qh >> (3 * l)) & 7) << 8)], x + 8 * l, &t);
        ax += t;
    }
    return dl * (r + delta * ax);
}
''',
    "IQ1_M": r'''
template <class X> __device__ __forceinline__ RT dot_IQ1_M(const u8* b, int s, X x, const float* kv) {
    const u32 s0 = ld16(b + 48), s1 = ld16(b + 50), s2 = ld16(b + 52), s3 = ld16(b + 54);
    const u32 dbits = (s0 >> 12) | ((s1 >> 8) & 0xF0) | ((s2 >> 4) & 0xF00) | (s3 & 0xF000);
    const float d = h2f((unsigned short)dbits);
    const u32 sw = ld16(b + 48 + 2 * (s >> 1));
    RT r = RT(), t;
    #pragma unroll
    for (int l = 0; l < 4; ++l) {
        const int g = 4 * s + l, k = 2 * s + (l >> 1);
        const u32 nib = (b[32 + (g >> 1)] >> (4 * (g & 1))) & 15;
        const float dl = d * (float)(2 * ((sw >> (3 * (k & 3))) & 7) + 1);
        const RT v = iq1_grid(IQ1S_GRID[b[g] | ((nib & 7) << 8)], x + 8 * l, &t);
        r += dl * (v + ((nib & 8) ? -0.125f : 0.125f) * t);
    }
    return r;
}
''',
    "IQ4_NL": r'''
template <class X> __device__ __forceinline__ RT dot_IQ4_NL(const u8* b, int s, X x, const float* kv) {
    const u8* q = b + 2;
    RT r = RT();
    #pragma unroll
    for (int j = 0; j < 16; ++j) r += kv[q[j] & 15] * x[j] + kv[q[j] >> 4] * x[j + 16];
    return h2f(ld16(b)) * r;
}
''',
    "IQ4_XS": r'''
template <class X> __device__ __forceinline__ RT dot_IQ4_XS(const u8* b, int s, X x, const float* kv) {
    const u32 sh = ld16(b + 2);
    const int ls = ((b[4 + (s >> 1)] >> (4 * (s & 1))) & 15) | (((sh >> (2 * s)) & 3) << 4);
    const u8* q = b + 8 + 16 * s;
    RT r = RT();
    #pragma unroll
    for (int j = 0; j < 16; ++j) r += kv[q[j] & 15] * x[j] + kv[q[j] >> 4] * x[j + 16];
    return h2f(ld16(b)) * (float)(ls - 32) * r;
}
''',
    "Q8_0": r'''
template <class X> __device__ __forceinline__ RT dot_Q8_0(const u8* b, int s, X x, const float* kv) {
    const signed char* q = (const signed char*)(b + 2);
    RT r = RT();
    #pragma unroll
    for (int j = 0; j < 32; ++j) r += (float)q[j] * x[j];
    return h2f(ld16(b)) * r;
}
''',
    "Q4_0": r'''
template <class X> __device__ __forceinline__ RT dot_Q4_0(const u8* b, int s, X x, const float* kv) {
    const u8* q = b + 2;
    RT r = RT();
    #pragma unroll
    for (int j = 0; j < 16; ++j) r += (float)((q[j] & 15) - 8) * x[j] + (float)((q[j] >> 4) - 8) * x[j + 16];
    return h2f(ld16(b)) * r;
}
''',
    "Q4_1": r'''
template <class X> __device__ __forceinline__ RT dot_Q4_1(const u8* b, int s, X x, const float* kv) {
    const u8* q = b + 4;
    RT r = RT(), ax = RT();
    #pragma unroll
    for (int j = 0; j < 16; ++j) {
        r += (float)(q[j] & 15) * x[j] + (float)(q[j] >> 4) * x[j + 16];
        ax += x[j] + x[j + 16];
    }
    return h2f(ld16(b)) * r + h2f(ld16(b + 2)) * ax;
}
''',
    "Q5_0": r'''
template <class X> __device__ __forceinline__ RT dot_Q5_0(const u8* b, int s, X x, const float* kv) {
    const u32 qh = ld32(b + 2);
    const u8* q = b + 6;
    RT r = RT();
    #pragma unroll
    for (int j = 0; j < 16; ++j) {
        const int lo = (q[j] & 15) | (((qh >> j) & 1) << 4), hi = (q[j] >> 4) | (((qh >> (j + 16)) & 1) << 4);
        r += (float)(lo - 16) * x[j] + (float)(hi - 16) * x[j + 16];
    }
    return h2f(ld16(b)) * r;
}
''',
    "Q5_1": r'''
template <class X> __device__ __forceinline__ RT dot_Q5_1(const u8* b, int s, X x, const float* kv) {
    const u32 qh = ld32(b + 4);
    const u8* q = b + 8;
    RT r = RT(), ax = RT();
    #pragma unroll
    for (int j = 0; j < 16; ++j) {
        const int lo = (q[j] & 15) | (((qh >> j) & 1) << 4), hi = (q[j] >> 4) | (((qh >> (j + 16)) & 1) << 4);
        r += (float)lo * x[j] + (float)hi * x[j + 16];
        ax += x[j] + x[j + 16];
    }
    return h2f(ld16(b)) * r + h2f(ld16(b + 2)) * ax;
}
''',
    "Q4_K": r'''
template <class X> __device__ __forceinline__ RT dot_Q4_K(const u8* b, int s, X x, const float* kv) {
    float sc, mn;
    skala_k4(b + 4, s, &sc, &mn);
    const u8* q = b + 16 + 32 * (s >> 1);
    const int sh = 4 * (s & 1);
    RT r = RT(), ax = RT();
    #pragma unroll
    for (int t = 0; t < 32; ++t) { r += (float)((q[t] >> sh) & 15) * x[t]; ax += x[t]; }
    return h2f(ld16(b)) * sc * r - h2f(ld16(b + 2)) * mn * ax;
}
''',
    "Q5_K": r'''
template <class X> __device__ __forceinline__ RT dot_Q5_K(const u8* b, int s, X x, const float* kv) {
    float sc, mn;
    skala_k4(b + 4, s, &sc, &mn);
    const u8* qh = b + 16;
    const u8* q = b + 48 + 32 * (s >> 1);
    const int sh = 4 * (s & 1);
    RT r = RT(), ax = RT();
    #pragma unroll
    for (int t = 0; t < 32; ++t) {
        r += (float)(((q[t] >> sh) & 15) | (((qh[t] >> s) & 1) << 4)) * x[t];
        ax += x[t];
    }
    return h2f(ld16(b)) * sc * r - h2f(ld16(b + 2)) * mn * ax;
}
''',
    "Q6_K": r'''
template <class X> __device__ __forceinline__ RT dot_Q6_K(const u8* b, int s, X x, const float* kv) {
    const int n = s >> 2, g = s & 3;
    const u8* ql = b + 64 * n + 32 * (g & 1);
    const u8* qh = b + 128 + 32 * n;
    const signed char* sc = (const signed char*)(b + 192) + 8 * n + 2 * g;
    const int shl = 4 * (g >> 1), shh = 2 * g;
    RT r0 = RT(), r1 = RT();
    #pragma unroll
    for (int t = 0; t < 32; ++t) {
        const int q = (((ql[t] >> shl) & 15) | (((qh[t] >> shh) & 3) << 4)) - 32;
        if (t < 16) r0 += (float)q * x[t]; else r1 += (float)q * x[t];
    }
    return h2f(ld16(b + 208)) * ((float)sc[0] * r0 + (float)sc[1] * r1);
}
''',
    "MXFP4": r'''
template <class X> __device__ __forceinline__ RT dot_MXFP4(const u8* b, int s, X x, const float* kv) {
    const u32 e = b[0];
    const float d = __uint_as_float(e < 2 ? 0x00200000u << e : (e - 1) << 23);
    const u8* q = b + 1;
    RT r = RT();
    #pragma unroll
    for (int j = 0; j < 16; ++j) r += kv[16 + (q[j] & 15)] * x[j] + kv[16 + (q[j] >> 4)] * x[j + 16];
    return d * r;
}
''',
    "Q2_0": r'''
template <class X> __device__ __forceinline__ RT dot_Q2_0(const u8* b, int s, X x, const float* kv) {
    const u8* q = b + 2 + 8 * s;                  // value j: byte j / 4, bits 2 * (j % 4)
    RT r = RT(), ax = RT();
    #pragma unroll
    for (int t = 0; t < 32; ++t) { r += (float)((q[t >> 2] >> (2 * (t & 3))) & 3) * x[t]; ax += x[t]; }
    return h2f(ld16(b)) * (r - ax);
}
''',
    "PQ2_0": r'''
template <class X> __device__ __forceinline__ RT dot_PQ2_0(const u8* b, int s, X x, const float* kv) {
    const u8* q = b + 2 + 8 * s;                  // same layout as Q2_0, 128 values per block
    RT r = RT(), ax = RT();
    #pragma unroll
    for (int t = 0; t < 32; ++t) { r += (float)((q[t >> 2] >> (2 * (t & 3))) & 3) * x[t]; ax += x[t]; }
    return h2f(ld16(b)) * (r - ax);
}
''',
    "TQ2_0": r'''
template <class X> __device__ __forceinline__ RT dot_TQ2_0(const u8* b, int s, X x, const float* kv) {
    const u8* q = b + 32 * (s >> 2);
    const int sh = 2 * (s & 3);
    RT r = RT(), ax = RT();
    #pragma unroll
    for (int t = 0; t < 32; ++t) { r += (float)((q[t] >> sh) & 3) * x[t]; ax += x[t]; }
    return h2f(ld16(b + 64)) * (r - ax);
}
''',
    "Q1_0": r'''
template <class X> __device__ __forceinline__ RT dot_Q1_0(const u8* b, int s, X x, const float* kv) {
    const u8* q = b + 2 + 4 * s;                  // bit set: +d, clear: -d
    RT r = RT(), ax = RT();
    #pragma unroll
    for (int t = 0; t < 32; ++t) { r += (float)((q[t >> 3] >> (t & 7)) & 1) * x[t]; ax += x[t]; }
    return h2f(ld16(b)) * (2.f * r - ax);
}
''',
    "TQ1_0": r'''
template <class X> __device__ __forceinline__ RT dot_TQ1_0(const u8* b, int s, X x, const float* kv) {
    return h2f(ld16(b + 52)) * dot_trits<32, 16, 4>(b, s, x);
}
''',
    "PTQ1_0": r'''
template <class X> __device__ __forceinline__ RT dot_PTQ1_0(const u8* b, int s, X x, const float* kv) {
    return h2f(ld16(b + 26)) * dot_trits<16, 8, 2>(b, s, x);
}
''',
}

# y[e, row] = W_ids[e][row, :] . x_e  mit x_e = x + e * x_stride (x_stride 0: geteilte Eingabe).
# Ein Warp je Zeile, ein Block läuft über mehrere Zeilen (x wird einmal je Block geladen); im Shared
# Memory liegt x[i] bei i + i / 32, so treffen die 32 Lanes (je eine 32-Werte-Einheit) 32 Banks.
_GERUEST = r'''
extern "C" __global__ void mv_{F}(const u8* __restrict__ raw, const long long* __restrict__ ids,
        const unsigned short* __restrict__ x, float* __restrict__ y, int n_out, int n_in,
        long long per_expert, int x_stride) {
    extern __shared__ float xs[];
    __shared__ float kv[32];                  // value tables: shared memory, not __constant__
    const int e = blockIdx.y, lane = threadIdx.x & 31, warps = blockDim.x >> 5;
    if (threadIdx.x < 32) kv[threadIdx.x] = threadIdx.x < 16 ? KV_IQ4NL[threadIdx.x] : KV_MXFP4[threadIdx.x - 16];
    const unsigned short* xe = x + (long long)e * x_stride;
    for (int i = threadIdx.x; i < n_in; i += blockDim.x) xs[i + (i >> 5)] = bf2f(xe[i]);
    __syncthreads();
    // per_expert < 0: raw is a table with the address of every expert (VRAM slot or pinned RAM)
    const u8* basis = per_expert >= 0 ? raw + ids[e] * per_expert
                                      : (const u8*)((const long long*)raw)[ids[e]];
    const long long zeile = (long long)(n_in / {BS}) * {TS};
    for (int row = blockIdx.x * warps + (threadIdx.x >> 5); row < n_out; row += gridDim.x * warps) {
        const u8* r = basis + row * zeile;
        float sum = 0.f;
        for (int u = lane; u < n_in / 32; u += 32)
            sum += dot_{F}(r + (long long)(u / ({BS} / 32)) * {TS}, u % ({BS} / 32), (const float*)(xs + u * 33), kv);
        sum = warp_sum(sum);
        if (lane == 0) y[(long long)e * n_out + row] = sum;
    }
}

// Y[m, row] = W[row, :] . X[m] for m < Mreal <= M: each warp takes MM_JE_WARP rows; X (Mreal,
// n_in) bf16 goes through shared memory in tiles of MM_SPALTEN columns (one 32-value unit
// per lane), each weight is decoded once for all M rows.
template <int M> __device__ __forceinline__ void mm_kern_{F}(const u8* __restrict__ raw,
        const unsigned short* __restrict__ x, float* __restrict__ y, int n_out, int n_in, int Mreal) {
    extern __shared__ float xs[];
    __shared__ float kv[32];
    const int lane = threadIdx.x & 31, warps = blockDim.x >> 5;
    if (threadIdx.x < 32) kv[threadIdx.x] = threadIdx.x < 16 ? KV_IQ4NL[threadIdx.x] : KV_MXFP4[threadIdx.x - 16];
    const int row0 = blockIdx.x * warps * MM_JE_WARP + (threadIdx.x >> 5);
    const int stride = MM_SPALTEN + MM_SPALTEN / 32;
    const long long zeile = (long long)(n_in / {BS}) * {TS};
    V<M> sum[MM_JE_WARP];
    for (int c0 = 0; c0 < n_in; c0 += MM_SPALTEN) {
        const int breite = min(MM_SPALTEN, n_in - c0);
        __syncthreads();
        for (int m = 0; m < M; ++m)
            for (int c = threadIdx.x; c < MM_SPALTEN; c += blockDim.x)
                xs[m * stride + c + (c >> 5)] = (m < Mreal && c < breite) ? bf2f(x[(long long)m * n_in + c0 + c]) : 0.f;
        __syncthreads();
        if (lane < breite / 32) {
            const int u = c0 / 32 + lane;
            const XS<M> xa = {xs + lane * 33, stride};
            #pragma unroll
            for (int j = 0; j < MM_JE_WARP; ++j) {
                const int row = row0 + j * warps;
                if (row < n_out)
                    sum[j] += dot_{F}(raw + row * zeile + (long long)(u / ({BS} / 32)) * {TS}, u % ({BS} / 32), xa, kv);
            }
        }
    }
    #pragma unroll
    for (int j = 0; j < MM_JE_WARP; ++j) {
        const int row = row0 + j * warps;
        if (row >= n_out) break;
        #pragma unroll
        for (int m = 0; m < M; ++m) {
            const float v = warp_sum(sum[j].v[m]);
            if (lane == 0 && m < Mreal) y[(long long)m * n_out + row] = v;
        }
    }
}
'''
_MM_HUELLE = r'''
extern "C" __global__ void mm{M}_{F}(const u8* __restrict__ raw, const unsigned short* __restrict__ x,
        float* __restrict__ y, int n_out, int n_in, int Mreal) {
    mm_kern_{F}<{M}>(raw, x, y, n_out, n_in, Mreal);
}
'''


def _tabelle(name: str, typ: str, werte) -> str:
    breite = 16 if typ == "u64" else 8
    zahlen = ",".join(f"0x{v:0{breite}x}" + ("ull" if typ == "u64" else "u") for v in werte)
    return f"__device__ const {typ} {name}[{len(werte)}] = {{{zahlen}}};\n"


def _quelle(fmt: str) -> str:
    """CUDA-Quelle nur für das angeforderte Format `fmt` (samt seiner IQ-Tabelle, falls nötig)."""
    bs, ts = FORMATE[fmt]
    tabellen = ""
    if fmt in _IQ_TABELLEN_FUER:
        from . import iqtabellen as it
        tabellen = "".join(_tabelle(name, typ, getattr(it, name)) for name, typ in _IQ_TABELLEN_FUER[fmt])
    kernel = (_GERUEST.replace("{F}", fmt).replace("{BS}", str(bs)).replace("{TS}", str(ts))
              + "".join(_MM_HUELLE.replace("{F}", fmt).replace("{M}", str(m)) for m in MM_GROESSEN))
    return (f"#define MM_SPALTEN {MM_SPALTEN}\n#define MM_JE_WARP {MM_JE_WARP}\n"
            + _GRUNDLAGEN + tabellen + _FORMAT_CODE[fmt] + kernel)


_SPERRE = threading.Lock()
_MODULE: dict = {}            # (Geräteindex, Format) -> {Name: CUfunction} oder None
_GERAET_INFO: dict = {}       # Geräteindex -> (max_n_in, sm, mm_bis, geteilt)
_cu = None


def _nvrtc_pfad() -> Optional[str]:
    """NVRTC aus torch/lib (ältere Bauten) oder aus den NVIDIA-Paketen daneben (ab torch 2.16:
    nvidia/cu13/bin/x86_64 unter Windows, nvidia/<paket>/lib unter Linux)."""
    torch_dir = os.path.dirname(torch.__file__)
    nvidia = os.path.join(os.path.dirname(torch_dir), "nvidia")
    if os.name == "nt":
        name, orte = "nvrtc64_*.dll", [os.path.join(torch_dir, "lib"), os.path.join(nvidia, "*", "bin"),
                                       os.path.join(nvidia, "*", "bin", "x86_64")]
    else:
        name, orte = "libnvrtc.so*", [os.path.join(torch_dir, "lib"), os.path.join(nvidia, "*", "lib")]
    for ort in orte:
        treffer = [p for p in glob.glob(os.path.join(ort, name)) if "builtins" not in os.path.basename(p)]
        if treffer:
            return sorted(treffer)[-1]
    return None


def _treiber():
    global _cu
    if _cu is None:
        if os.name == "nt":       # voller Pfad: ein bloßer Name wird zuerst im Programmordner gesucht
            cu = ctypes.WinDLL(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "nvcuda.dll"))
        else:
            cu = ctypes.CDLL("libcuda.so.1")
        cu.cuLaunchKernel.argtypes = [ctypes.c_void_p] + [ctypes.c_uint] * 6 + [
            ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        _cu = cu
    return _cu


def _geraet_info(device: torch.device) -> tuple:
    """(max_n_in, sm, mm_bis, geteilt) aus den Geräteeigenschaften – ohne NVRTC-Aufruf."""
    idx = device.index if device.index is not None else torch.cuda.current_device()
    if idx not in _GERAET_INFO:
        eig = torch.cuda.get_device_properties(device)
        # dynamischer Shared Memory über die 48-KiB-Vorgabe hinaus (Opt-in), abzüglich der statischen Tabellen
        geteilt = int(getattr(eig, "shared_memory_per_block_optin", 0) or 49152) - 1024
        max_n_in = geteilt // 4 * 32 // 33 // 256 * 256
        mm_b = max((m for m in MM_GROESSEN if _mm_bytes(m) <= geteilt), default=1)
        _GERAET_INFO[idx] = (max_n_in, int(eig.multi_processor_count), mm_b, geteilt)
    return _GERAET_INFO[idx]


def _cache_ordner() -> Optional[str]:
    """Fertige Kernel (CUBIN) liegen je Format/Quelle/Karte/NVRTC auf der Platte: einmal übersetzen
    (wenige Sekunden je Format), danach nur laden."""
    basis = os.environ.get("LOCALAPPDATA") or os.environ.get("TEMP")
    if not basis:
        return None
    ordner = os.path.join(basis, "NemiCli", "kernel-cache")
    try:
        os.makedirs(ordner, exist_ok=True)
        return ordner
    except OSError:
        return None


def _uebersetzen(device: torch.device, fmt: str) -> dict:
    return bauen(device, _quelle(fmt), functools.partial(_laden, fmt=fmt),
                 functools.partial(_nvrtc_uebersetzen, programm=f"gguf_{fmt}.cu".encode()),
                 f"GGUF-Kernel ({fmt})")


def bauen(device: torch.device, quelle: str, laden, uebersetzen, name: str) -> dict:
    """Quelle -> CUBIN (aus dem Plattencache oder mit NVRTC) -> `laden(device, cubin)`.
    `uebersetzen(pfad, quelle, arch, datei)` übersetzt und legt das Ergebnis in `datei` ab."""
    import hashlib
    pfad = _nvrtc_pfad()
    if pfad is None:
        raise RuntimeError("NVRTC nicht gefunden")
    maj, mi = torch.cuda.get_device_capability(device)
    arch = f"--gpu-architecture=sm_{maj}{mi}"
    schluessel = hashlib.sha256((quelle + arch + os.path.basename(pfad) + str(torch.version.cuda)).encode()).hexdigest()
    ordner = _cache_ordner()
    datei = os.path.join(ordner, schluessel + ".cubin") if ordner else None
    cubin, ohne_summe = _cache_lesen(datei)
    aus_cache = cubin is not None
    if aus_cache:
        dbg.event(f"{name} aus dem Cache: {os.path.basename(datei)}")
    else:
        cubin = uebersetzen(pfad, quelle, arch, datei)
    try:
        fns = laden(device, cubin)
    except _ImageKaputt as exc:
        if not aus_cache:
            raise
        # unbrauchbares Image im Cache: weg damit und einmal neu übersetzen, sonst bliebe es für immer beim torch-Weg
        dbg.event(f"{name} aus dem Cache nicht ladbar ({exc}) – neu übersetzt")
        for weg in (datei, datei + _SUMME):
            try:
                os.remove(weg)
            except OSError:
                pass
        return laden(device, uebersetzen(pfad, quelle, arch, datei))
    if ohne_summe:                                       # älterer Cache ohne Prüfsumme: geladen, jetzt nachtragen
        _summe_schreiben(datei, bytes(cubin.raw))
    return fns


class _ImageKaputt(RuntimeError):
    """Das CUBIN lässt sich nicht laden oder ihm fehlen Funktionen."""


class _SpeicherVoll(RuntimeError):
    """Kein Grafikspeicher für das Modul – das CUBIN ist in Ordnung."""


_CUDA_SPEICHER_VOLL = 2      # CUDA_ERROR_OUT_OF_MEMORY
KNAPP_WARTEN_S = 30.0        # nach „Speicher voll“ so lange der torch-Weg, dann ein neuer Versuch
_KNAPP: dict = {}            # Schlüssel in _MODULE -> neuer Versuch ab (time.monotonic)


def modul_pruefen(fehler: int) -> None:
    """Rückgabewert von cuModuleLoadData: voller Speicher ist kein kaputtes Image."""
    if fehler == _CUDA_SPEICHER_VOLL:
        raise _SpeicherVoll("cuModuleLoadData: Grafikspeicher voll")
    if fehler:
        raise _ImageKaputt(f"cuModuleLoadData: CUDA-Fehler {fehler}")


def speicher_voll(exc: BaseException) -> bool:
    return isinstance(exc, (_SpeicherVoll, torch.cuda.OutOfMemoryError))


_SUMME = ".sha256"           # neben jedem CUBIN im Cache: SHA-256 seines Inhalts


def _summe_schreiben(datei: str, daten: bytes) -> None:
    import hashlib
    try:
        tmp = datei + _SUMME + ".teil"
        with open(tmp, "w", encoding="ascii") as f:
            f.write(hashlib.sha256(daten).hexdigest())
        os.replace(tmp, datei + _SUMME)
    except OSError:
        pass


def _cache_lesen(datei: Optional[str]) -> tuple:
    """(CUBIN-Puffer oder None, ohne Prüfsumme). Weicht die SHA-256 von der daneben abgelegten ab, gilt der
    Eintrag als nicht vorhanden (neu übersetzen). Ein Eintrag ohne Prüfsumme (älterer Cache) wird geladen;
    lässt er sich laden, wird die Summe nachgetragen."""
    import hashlib
    if not datei or not os.path.isfile(datei):
        return None, False
    try:
        with open(datei, "rb") as f:
            daten = f.read()
    except OSError:
        return None, False
    try:
        with open(datei + _SUMME, "r", encoding="ascii") as f:
            soll = f.read().strip()
    except FileNotFoundError:
        soll = None
    except (OSError, UnicodeDecodeError):
        return None, False
    if soll is not None and hashlib.sha256(daten).hexdigest() != soll:
        dbg.event(f"Kernel-Cache {os.path.basename(datei)}: Prüfsumme weicht ab – neu übersetzt")
        return None, False
    return ctypes.create_string_buffer(daten, len(daten)), soll is None


_NVRTC_UNBEKANNTE_OPTION = 5  # NVRTC_ERROR_INVALID_OPTION


def _nvrtc_uebersetzen(pfad: str, quelle: str, arch: str, datei: Optional[str], programm: bytes = b"gguf.cu"):
    """Quelle mit NVRTC zu CUBIN übersetzen und (wenn möglich) mit Prüfsumme in den Cache legen. Verteilt auf
    mehrere Prozessorkerne (zwei bleiben frei); ein NVRTC ohne --split-compile übersetzt auf einem."""
    nvrtc = ctypes.CDLL(pfad)
    prog = ctypes.c_void_p()
    if nvrtc.nvrtcCreateProgram(ctypes.byref(prog), quelle.encode(), programm, 0, None, None):
        raise RuntimeError("nvrtcCreateProgram")
    grund = [arch.encode(), b"--use_fast_math"]
    faeden = max(1, (os.cpu_count() or 1) - 2)
    for optionen in (grund + [f"--split-compile={faeden}".encode()], grund):
        fehler = nvrtc.nvrtcCompileProgram(prog, len(optionen), (ctypes.c_char_p * len(optionen))(*optionen))
        if fehler != _NVRTC_UNBEKANNTE_OPTION:
            break
    if fehler:
        n = ctypes.c_size_t()
        nvrtc.nvrtcGetProgramLogSize(prog, ctypes.byref(n))
        log = ctypes.create_string_buffer(n.value)
        nvrtc.nvrtcGetProgramLog(prog, log)
        raise RuntimeError("NVRTC: " + log.value.decode(errors="replace")[:500])
    n = ctypes.c_size_t()
    nvrtc.nvrtcGetCUBINSize(prog, ctypes.byref(n))
    cubin = ctypes.create_string_buffer(n.value)
    nvrtc.nvrtcGetCUBIN(prog, cubin)
    nvrtc.nvrtcDestroyProgram(ctypes.byref(prog))
    if datei:
        try:
            tmp = datei + ".teil"
            with open(tmp, "wb") as f:
                f.write(cubin.raw[:n.value])
            os.replace(tmp, datei)
            _summe_schreiben(datei, cubin.raw[:n.value])
        except OSError:
            pass
    return cubin


def _laden(device: torch.device, cubin, fmt: str) -> dict:
    """CUBIN als Modul laden und die Funktionen für `fmt` holen; scheitert es, bleibt kein Modul liegen."""
    cu = _treiber()
    max_n_in, sm, mm_b, geteilt = _geraet_info(device)
    with torch.cuda.device(device):
        torch.zeros(1, device=device)                   # der primäre Kontext von torch ist aktuell
        mod = ctypes.c_void_p()
        modul_pruefen(cu.cuModuleLoadData(ctypes.byref(mod), cubin))
        try:
            def holen(name: str, bytes_: int):
                fn = ctypes.c_void_p()
                if cu.cuModuleGetFunction(ctypes.byref(fn), mod, name.encode()):
                    raise _ImageKaputt(f"cuModuleGetFunction {name}")
                if bytes_ > 49152 and cu.cuFuncSetAttribute(fn, _MAX_DYNAMIC_SHARED, ctypes.c_int(bytes_)):
                    raise RuntimeError(f"cuFuncSetAttribute {name}")
                return fn
            fns = {"_max_n_in": max_n_in, "_sm": sm, "_mm_bis": mm_b, "_mod": mod,
                   fmt: holen(f"mv_{fmt}", geteilt)}
            for m in MM_GROESSEN:
                if m <= mm_b:
                    fns[f"mm{m}_{fmt}"] = holen(f"mm{m}_{fmt}", _mm_bytes(m))
        except BaseException:
            cu.cuModuleUnload(mod)
            raise
    fns["_cubin"] = cubin                               # das Image zusammen mit dem Modul am Leben halten
    return fns


def _funktionen(device: torch.device, fmt: str) -> Optional[dict]:
    if device.type != "cuda" or fmt not in FORMATE:
        return None
    idx = device.index if device.index is not None else torch.cuda.current_device()
    key = (idx, fmt)
    if key not in _MODULE:
        with _SPERRE:
            if key not in _MODULE and time.monotonic() >= _KNAPP.get(key, 0.0):
                try:
                    _MODULE[key] = _uebersetzen(torch.device("cuda", idx), fmt)
                    dbg.event(f"GGUF-Kernel ({fmt}) übersetzt (NVRTC)")
                except Exception as exc:                # stattdessen der torch-Weg
                    if speicher_voll(exc):              # nur vorerst: der Speicher wird wieder frei
                        _KNAPP[key] = time.monotonic() + KNAPP_WARTEN_S
                    else:
                        _MODULE[key] = None
                    dbg.event(f"GGUF-Kernel ({fmt}) nicht verfügbar: {exc}")
    return _MODULE.get(key)


def verfuegbar(device, fmt: str, n_in: int) -> bool:
    """Kernel für dieses Format und diese Zeilenlänge auf diesem Gerät."""
    device = torch.device(device)
    if device.type != "cuda" or fmt not in FORMATE or n_in % FORMATE[fmt][0]:
        return False
    if n_in > _geraet_info(device)[0]:
        return False
    return _funktionen(device, fmt) is not None


def zu_lang(device, fmt: str, n_in: int) -> bool:
    """Gäbe es den Kernel für dieses Format, nur ist die Zeile länger als der Shared Memory fasst?"""
    device = torch.device(device)
    if device.type != "cuda" or fmt not in FORMATE or n_in % FORMATE[fmt][0]:
        return False
    return _nvrtc_pfad() is not None and n_in > _geraet_info(device)[0]


def mm_bis(device) -> int:
    """Höchstzahl an Eingabezeilen eines `mm`-Aufrufs auf diesem Gerät (1: keiner)."""
    device = torch.device(device)
    if device.type != "cuda" or _nvrtc_pfad() is None:
        return 1
    return _geraet_info(device)[2]


def _starten(fn, grid: tuple, bytes_: int, args: list) -> None:
    werte = (ctypes.c_void_p * len(args))(*[ctypes.addressof(a) for a in args])
    strom = ctypes.c_void_p(torch.cuda.current_stream().cuda_stream)
    fehler = _treiber().cuLaunchKernel(fn, grid[0], grid[1], 1, THREADS, 1, 1, bytes_, strom, werte, None)
    if fehler:
        raise RuntimeError(f"cuLaunchKernel: CUDA-Fehler {fehler}")


def mv(fmt: str, raw: torch.Tensor, ids: torch.Tensor, x: torch.Tensor, n_out: int, n_in: int,
       adressen: torch.Tensor | None = None) -> torch.Tensor:
    """raw (n_exp, Bytes je Experte) auf der GPU oder in gepinntem RAM (vom Kernel direkt über PCIe
    gelesen), ids (k,): Experten-IDs.  x (n_in,) auf der GPU wird von allen Experten geteilt, x (k, n_in)
    ist die eigene Eingabe jedes Experten.  adressen (n_exp,) int64 auf der GPU: wo die Bytes jedes
    Experten liegen (VRAM-Slot oder RAM) – dann wird raw nicht gelesen.  -> (k, n_out) float32."""
    geraet = x.device
    fns = _funktionen(geraet, fmt)
    ids = ids.to(geraet, torch.int64).contiguous()
    x = x.to(torch.bfloat16).contiguous()
    k = ids.numel()
    y = torch.empty(k, n_out, dtype=torch.float32, device=geraet)
    quelle, per = (raw, raw.shape[1]) if adressen is None else (adressen, -1)
    args = [ctypes.c_void_p(quelle.data_ptr()), ctypes.c_void_p(ids.data_ptr()), ctypes.c_void_p(x.data_ptr()),
            ctypes.c_void_p(y.data_ptr()), ctypes.c_int(n_out), ctypes.c_int(n_in),
            ctypes.c_longlong(per), ctypes.c_int(n_in if x.dim() == 2 else 0)]
    bloecke = min(-(-n_out // (THREADS // 32)), BLOECKE_JE_SM * fns["_sm"])
    _starten(fns[fmt], (bloecke, k), (n_in + n_in // 32) * 4, args)
    return y


def mm(fmt: str, raw: torch.Tensor, x: torch.Tensor, n_out: int, n_in: int) -> torch.Tensor:
    """raw: eine Matrix (n_out Zeilen) im Blockformat auf der GPU, x (M, n_in) mit
    2 <= M <= mm_bis(device) -> (M, n_out) float32; jedes Gewicht wird einmal gelesen und dekodiert."""
    geraet = x.device
    fns = _funktionen(geraet, fmt)
    M = x.shape[0]
    if not 2 <= M <= fns["_mm_bis"]:
        raise ValueError(f"mm: {M} rows (2..{fns['_mm_bis']})")
    x = x.to(torch.bfloat16).contiguous()
    y = torch.empty(M, n_out, dtype=torch.float32, device=geraet)
    args = [ctypes.c_void_p(raw.data_ptr()), ctypes.c_void_p(x.data_ptr()), ctypes.c_void_p(y.data_ptr()),
            ctypes.c_int(n_out), ctypes.c_int(n_in), ctypes.c_int(M)]
    _starten(fns[f"mm{M}_{fmt}"], (-(-n_out // (THREADS // 32 * MM_JE_WARP)), 1), _mm_bytes(M), args)
    return y
