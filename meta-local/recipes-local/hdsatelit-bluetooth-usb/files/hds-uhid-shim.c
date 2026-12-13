/* HDSatelit: bluetoothd 5.87 scrie UHID_CREATE2 / UHID_INPUT2, pe care nucleul 3.14 (dm900/dm920) nu le cunoaste.
   Biblioteca (LD_PRELOAD) rescrie la write()/writev() evenimentele in formatul vechi UHID_CREATE / UHID_INPUT. */
#define _GNU_SOURCE
#include <stdint.h>
#include <string.h>
#include <unistd.h>
#include <sys/syscall.h>
#include <sys/uio.h>
#include <errno.h>

static void logh(const char *tag, unsigned a, unsigned b)
{
	char m[48]; int k = 0; const char *h = "0123456789abcdef";
	while (*tag) m[k++] = *tag++;
	m[k++] = h[(a >> 4) & 15]; m[k++] = h[a & 15]; m[k++] = ' ';
	m[k++] = h[(b >> 12) & 15]; m[k++] = h[(b >> 8) & 15]; m[k++] = h[(b >> 4) & 15]; m[k++] = h[b & 15]; m[k++] = '\n';
	syscall(SYS_write, 2, m, k);
}


/* Bluez 5.87 trimite rapoartele fara numarul raportului chiar cand descriptorul are Report ID; il deducem din marime. */
static struct { uint8_t id; uint32_t bytes; } rep[32];
static int nrep, hasid;

static void parse_desc(const unsigned char *d, unsigned n)
{
	unsigned i = 0; uint32_t rsize = 0, rcount = 0; uint8_t cur = 0; uint32_t bits[32]; uint8_t ids[32]; int k, found;
	nrep = 0; hasid = 0; memset(bits, 0, sizeof bits); memset(ids, 0, sizeof ids);
	while (i < n) {
		uint8_t b = d[i]; unsigned sz = b & 3; uint32_t v = 0; unsigned j;
		if (sz == 3) sz = 4;
		if (b == 0xFE) { i += 3 + (i + 1 < n ? d[i + 1] : 0); continue; }
		for (j = 0; j < sz && i + 1 + j < n; j++) v |= (uint32_t)d[i + 1 + j] << (8 * j);
		switch (b & 0xFC) {
		case 0x74: rsize = v; break;
		case 0x94: rcount = v; break;
		case 0x84: cur = (uint8_t)v; hasid = 1; break;
		case 0x80: /* Input */
			found = -1;
			for (k = 0; k < nrep; k++) if (ids[k] == cur) found = k;
			if (found < 0 && nrep < 32) { found = nrep; ids[nrep] = cur; nrep++; }
			if (found >= 0) bits[found] += rsize * rcount;
			break;
		}
		i += 1 + sz;
	}
	for (k = 0; k < nrep; k++) { rep[k].id = ids[k]; rep[k].bytes = (bits[k] + 7) / 8; }
}

/* B12 (BLE): tastele OK, cifrele si culorile vin ca utilizari de consumator pe care nucleul 3.14 nu le leaga de taste.
   OK si cifrele le trimitem ca raport de tastatura (id 1), culorile le mutam pe utilizarile standard, Home pe Menu. */
static int kbd_down;
static int kmap(unsigned u)
{
	if (u == 0x41) return 0x28;                 /* OK -> Enter */
	if (u >= 0x37 && u <= 0x3f) return 0x1e + (int)(u - 0x37); /* 1..9 */
	if (u == 0x0f) return 0x27;                 /* 0 */
	return 0;
}
static unsigned cmap(unsigned u)
{
	switch (u) {
	case 0x09: return 0x69;  /* rosu */
	case 0x0a: return 0x6a;  /* verde */
	case 0x0b: return 0x6c;  /* galben */
	case 0x0c: return 0x6b;  /* albastru */
	case 0x223: return 0x40; /* Home -> Menu */
	}
	return u;
}

ssize_t write(int fd, const void *buf, size_t n)
{
	if (n >= 284 && n <= 8192) {
		uint32_t t;
		memcpy(&t, buf, 4);
		if (t == 11 || t == 12) {
			static unsigned char tmp[8192];
			const unsigned char *in = (const unsigned char *)buf;
			logh("hds-uhid t=", t, (unsigned)n);
			memcpy(tmp, in, n);
			if (t == 11) { /* CREATE2 -> CREATE */
				uint16_t rd_size;
				uint32_t p32;
				memcpy(&rd_size, in + 260, 2);
				t = 0; memcpy(tmp, &t, 4);
				memcpy(tmp + 264, in + 260, 2);   /* rd_size */
				memcpy(tmp + 266, in + 262, 2);   /* bus */
				memcpy(tmp + 268, in + 264, 16);  /* vendor, product, version, country */
				p32 = (uint32_t)(uintptr_t)(in + 280);  /* descriptorul ramane in bufferul lui bluez */
				memcpy(tmp + 260, &p32, 4);
				logh("hds-uhid rd_size=", 0, rd_size);
				if (rd_size <= 4096) parse_desc(in + 280, rd_size);
			} else { /* INPUT2 {u16 size; u8 data[]} -> INPUT {u8 data[4096]; u16 size} */
				uint16_t sz; int k, pre = 0; uint8_t id = 0;
				memcpy(&sz, in + 4, 2);
				if (sz > 4095) sz = 4095;
				if (hasid) {
					int ok = 0;
					for (k = 0; k < nrep; k++) if (rep[k].id && rep[k].bytes + 1 == sz && in[6] == rep[k].id) ok = 1;
					if (!ok) for (k = 0; k < nrep; k++) if (rep[k].id && rep[k].bytes == sz) { id = rep[k].id; pre = 1; break; }
				}
				memset(tmp, 0, 4 + 4096 + 2);
				t = 8; memcpy(tmp, &t, 4);
				if (pre) { tmp[4] = id; memcpy(tmp + 5, in + 6, sz); sz++; }
				else memcpy(tmp + 4, in + 6, sz);
				memcpy(tmp + 4 + 4096, &sz, 2);
				if (hasid && tmp[4] == 2 && sz == 5) { /* raport consumator: 2 utilizari de 16 biti */
					uint16_t u1, u2; int k1, k2;
					memcpy(&u1, tmp + 5, 2); memcpy(&u2, tmp + 7, 2);
					k1 = kmap(u1); k2 = kmap(u2);
					if (k1 || k2 || (kbd_down && !u1 && !u2)) {
						static unsigned char kb[8192];
						uint16_t ksz = 9;
						memset(kb, 0, sizeof kb);
						t = 8; memcpy(kb, &t, 4);
						kb[4] = 1;
						if (k1 || k2) { kb[7] = (unsigned char)k1; kb[8] = (unsigned char)k2; kbd_down = 1; }
						else kbd_down = 0;
						memcpy(kb + 4 + 4096, &ksz, 2);
						syscall(SYS_write, fd, kb, n);
					}
					u1 = k1 ? 0 : (uint16_t)cmap(u1);
					u2 = k2 ? 0 : (uint16_t)cmap(u2);
					memcpy(tmp + 5, &u1, 2); memcpy(tmp + 7, &u2, 2);
				}
			}
			return syscall(SYS_write, fd, tmp, n);
		}
	}
	return syscall(SYS_write, fd, buf, n);
}

ssize_t writev(int fd, const struct iovec *iov, int cnt)
{
	if (cnt == 1) return write(fd, iov[0].iov_base, iov[0].iov_len);
	return syscall(SYS_writev, fd, iov, cnt);
}
