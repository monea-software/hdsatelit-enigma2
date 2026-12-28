/* E2A2412A, the test of ecran.c: /dev/fb0 opened twice, mapped by both, drawn through both, one closed, a copy made with dup, a thread that opens it again.
 * After each drawing the picture must have gone out: HDS_ECRAN_FISIER is read back. Ends with "FB n of m". Load ecran.so before it. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
static int bune, toate; static unsigned *afara;
static void zi(int da, const char *ce) { toate++; bune += !!da; printf("%s  %s%s%s\n", da ? "OK" : "NO", ce, da ? "" : ": ", da ? "" : strerror(errno)); errno = 0; }
static int bate(int fd, unsigned *m, unsigned v) { m[1280 * 100 + 7] = v; int r = ioctl(fd, _IO('F', 0x22)); return !r && afara[1280 * 100 + 7] == v; }
static void *fir(void *u) { int f = open("/dev/fb0", O_RDWR); struct fb_var_screeninfo v; *(int *)u = f >= 0 && !ioctl(f, FBIOGET_VSCREENINFO, &v) && v.xres == 1280; close(f); return NULL; }
int main(void)
{
	int a = open("/dev/fb0", O_RDWR), n = 1920 * 1080 * 4; struct stat s; struct fb_var_screeninfo v; struct fb_fix_screeninfo x;
	int e = open(getenv("HDS_ECRAN_FISIER"), O_RDONLY); afara = mmap(NULL, n, PROT_READ, MAP_SHARED, e, 0); zi(a >= 0 && e >= 0 && afara != MAP_FAILED, "the first open");
	zi(!ioctl(a, FBIOGET_VSCREENINFO, &v) && !ioctl(a, FBIOGET_FSCREENINFO, &x) && x.smem_len == (unsigned)n, "its questions"); v.yres_virtual = v.yres * 2; zi(ioctl(a, FBIOPUT_VSCREENINFO, &v) < 0, "two pages refused"); errno = 0;
	unsigned *ma = mmap(NULL, x.smem_len, PROT_READ | PROT_WRITE, MAP_SHARED, a, 0); zi(ma != MAP_FAILED && bate(a, ma, 0x11111111), "drawn through the first");
	int b = open64("/dev/fb0", O_RDWR); zi(b >= 0 && b != a && !fstat(b, &s) && s.st_size == n, "the second open, with the size of the memory");
	unsigned *mb = mmap(NULL, n, PROT_READ | PROT_WRITE, MAP_SHARED, b, 0); zi(mb != MAP_FAILED && mb[1280 * 100 + 7] == 0x11111111, "the same memory in the second");
	zi(bate(a, ma, 0x22222222), "the first still draws"); zi(bate(b, mb, 0x33333333) && ma[1280 * 100 + 7] == 0x33333333, "the second draws too");
	int c = dup(a); zi(bate(c, ma, 0x44444444), "through a dup"); close(b); munmap(mb, n); zi(bate(a, ma, 0x55555555), "after the second is closed"); close(a); zi(bate(c, ma, 0x66666666), "after the first is closed, through its dup");
	pthread_t t; int r = 0; pthread_create(&t, NULL, fir, &r); pthread_join(t, NULL); zi(r, "opened again from a thread"); zi(bate(c, ma, 0x77777777), "and still drawn");
	int p = open("/dev/null", O_RDWR); zi(ioctl(p, _IO('F', 0x22)) < 0, "another file is not taken for the screen"); printf("FB %d of %d\n", bune, toate); return bune != toate;
}
