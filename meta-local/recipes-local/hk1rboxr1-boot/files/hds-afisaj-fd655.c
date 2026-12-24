/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * RBX2212A (23.12.2026): the front display of the HK1 RBOX R1, four digits of 7 segments behind an FD655 on two GPIO lines (GPIO2_C6 clock,
 * GPIO2_C5 data). The kernel has no driver for it; the protocol and the order of the digits were read from the fd628_dev driver in the
 * Android kernel of the box: start, address byte, value byte, stop, most significant bit first, about 1 us a step. 0x48 = on and brightness,
 * 0x6e 0x6c 0x6a 0x68 = the digits from the left, 0x66 = the signs (0x20 taken for the colon).
 * Shows "boot" until the clock is right, then the time; a text of up to 4 characters in /run/hds-afisaj, if there is one, instead of it.
 */
#include <fcntl.h>
#include <linux/gpio.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

#define CIP "/dev/gpiochip2"
#define CEAS 22
#define DATE 21

static int linii = -1;
static struct gpiohandle_data stare;
static volatile sig_atomic_t gata;

static void stop(int s) { (void)s; gata = 1; }

static void pas(int ceas, int date)
{
	struct timespec t = { 0, 1000 };
	stare.values[0] = ceas;
	stare.values[1] = date;
	ioctl(linii, GPIOHANDLE_SET_LINE_VALUES_IOCTL, &stare);
	nanosleep(&t, NULL);
}

static void octet(unsigned char x)
{
	for (int i = 7; i >= 0; --i) {
		int b = x >> i & 1;
		pas(0, b);
		pas(1, b);
		pas(0, b);
	}
	pas(0, 1); /* the ninth clock: the data line is let up (open drain), the chip may pull it down */
	pas(1, 1);
	pas(0, 1);
}

static void trimite(unsigned char adresa, unsigned char valoare)
{
	pas(1, 1);
	pas(1, 0);
	pas(0, 0);
	octet(adresa);
	octet(valoare);
	pas(0, 0);
	pas(1, 0);
	pas(1, 1);
}

static unsigned char forma(char c)
{
	static const char *semne = "0123456789AbCdEFHLPotru-_ ";
	static const unsigned char forme[] = { 0x3f, 0x06, 0x5b, 0x4f, 0x66, 0x6d, 0x7d, 0x07, 0x7f, 0x6f, 0x77, 0x7c, 0x39, 0x5e, 0x79, 0x71,
		0x76, 0x38, 0x73, 0x5c, 0x78, 0x50, 0x1c, 0x40, 0x08, 0x00 };
	const char *p = c ? strchr(semne, c) : NULL;
	if (!p && c >= 'a' && c <= 'z')
		p = strchr(semne, c - 32);
	if (!p && c >= 'A' && c <= 'Z')
		p = strchr(semne, c + 32);
	return p ? forme[p - semne] : 0;
}

static void arata(const char *text, int doua_puncte)
{
	static const unsigned char adrese[4] = { 0x6e, 0x6c, 0x6a, 0x68 };
	size_t n = strlen(text);
	trimite(0x48, 0x01);
	for (size_t i = 0; i < 4; ++i)
		trimite(adrese[i], i < n ? forma(text[i]) : 0);
	trimite(0x66, doua_puncte ? 0x20 : 0x00);
}

int main(void)
{
	struct gpiohandle_request c;
	int cip = open(CIP, O_RDWR | O_CLOEXEC);
	if (cip < 0) {
		perror(CIP);
		return 1;
	}
	memset(&c, 0, sizeof(c));
	c.lineoffsets[0] = CEAS;
	c.lineoffsets[1] = DATE;
	c.lines = 2;
	c.flags = GPIOHANDLE_REQUEST_OUTPUT | GPIOHANDLE_REQUEST_OPEN_DRAIN | GPIOHANDLE_REQUEST_BIAS_PULL_UP;
	c.default_values[0] = c.default_values[1] = 1;
	strcpy(c.consumer_label, "hds-afisaj");
	if (ioctl(cip, GPIO_GET_LINEHANDLE_IOCTL, &c) < 0) {
		perror("GPIO2_C6/C5");
		return 1;
	}
	close(cip);
	linii = c.fd;
	signal(SIGTERM, stop);
	signal(SIGINT, stop);
	char vechi[8] = "?";
	int vechi_puncte = -1, tur = 0;
	while (!gata) {
		char text[8] = "boot";
		int puncte = 0;
		time_t acum = time(NULL);
		tzset(); /* the time zone is chosen later, by the interface */
		struct tm t;
		FILE *f = fopen("/run/hds-afisaj", "r");
		if (f) {
			memset(text, 0, sizeof(text));
			size_t n = fread(text, 1, 4, f);
			fclose(f);
			text[n] = 0;
			text[strcspn(text, "\r\n")] = 0;
		} else if (acum > 1750000000 && localtime_r(&acum, &t)) {
			snprintf(text, sizeof(text), "%02d%02d", t.tm_hour % 100, t.tm_min % 100);
			puncte = 1;
		}
		/* written again now and then, the chip may have lost it */
		if (strcmp(text, vechi) || puncte != vechi_puncte || ++tur >= 30) {
			arata(text, puncte);
			strcpy(vechi, text);
			vechi_puncte = puncte;
			tur = 0;
		}
		sleep(1);
	}
	trimite(0x48, 0x00);
	return 0;
}
