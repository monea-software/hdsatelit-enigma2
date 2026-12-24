/* HD Satelit Windows (WIN1112C): `grab` pentru captura ecranului (asistenta, capturile omului, panoul web), ca pe receptor: `grab -q -s -j CALITATE [-o]` scrie un JPEG
 * pe iesirea standard. Programul HD Satelit Windows deseneaza cadrul (video + meniu) la rezolutia logica si il scrie ca BMP cand gaseste fisierul
 * /tmp/hds-captura-cere (lib/gdi/sdl.cpp); grab cere cadrul, asteapta BMP-ul (cel mult 5 s) si il codifica JPEG (libjpeg). Scris de noi, GPLv2. */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <io.h>
#include <fcntl.h>
#include <jpeglib.h>

int main(int argc, char **argv)
{
	int calitate = 85;
	for (int i = 1; i < argc; i++) if (!strcmp(argv[i], "-j") && i + 1 < argc) calitate = atoi(argv[++i]);
	char bmp[MAX_PATH + 64];
	GetTempPathA(sizeof bmp, bmp);
	strcat(bmp, "hds-grab.bmp");
	DeleteFileA(bmp);
	FILE *f = fopen("/tmp/hds-captura-cere", "wb");
	if (!f) { fprintf(stderr, "grab: programul nu ruleaza (nu gasesc /tmp)\n"); return 1; }
	for (char *c = bmp; *c; c++) if (*c == '\\') *c = '/';
	fputs(bmp, f); fclose(f);
	for (int i = 0; i < 50 && GetFileAttributesA(bmp) == INVALID_FILE_ATTRIBUTES; i++) Sleep(100);
	Sleep(150);
	FILE *b = fopen(bmp, "rb");
	if (!b) { fprintf(stderr, "grab: nu am primit cadrul\n"); return 1; }
	unsigned char h[54];
	if (fread(h, 1, 54, b) != 54 || h[0] != 'B' || h[1] != 'M') { fclose(b); return 1; }
	int off = *(int *)(h + 10), w = *(int *)(h + 18), hh = *(int *)(h + 22), bpp = *(short *)(h + 28);
	int sus = hh < 0; if (sus) hh = -hh;
	if (bpp != 32 && bpp != 24) { fclose(b); fprintf(stderr, "grab: BMP neasteptat\n"); return 1; }
	int bytes = bpp / 8, rand = (w * bytes + 3) & ~3;
	unsigned char *px = (unsigned char *)malloc((size_t)rand * hh);
	fseek(b, off, SEEK_SET);
	if (fread(px, 1, (size_t)rand * hh, b) != (size_t)rand * hh) { fclose(b); free(px); return 1; }
	fclose(b); DeleteFileA(bmp);
	_setmode(_fileno(stdout), _O_BINARY);
	struct jpeg_compress_struct cinfo; struct jpeg_error_mgr jerr;
	cinfo.err = jpeg_std_error(&jerr); jpeg_create_compress(&cinfo);
	jpeg_stdio_dest(&cinfo, stdout);
	cinfo.image_width = w; cinfo.image_height = hh; cinfo.input_components = 3; cinfo.in_color_space = JCS_RGB;
	jpeg_set_defaults(&cinfo); jpeg_set_quality(&cinfo, calitate, TRUE); jpeg_start_compress(&cinfo, TRUE);
	unsigned char *lin = (unsigned char *)malloc((size_t)w * 3);
	while (cinfo.next_scanline < cinfo.image_height) {
		int y = cinfo.next_scanline, src = sus ? y : hh - 1 - y;
		unsigned char *p = px + (size_t)src * rand;
		for (int x = 0; x < w; x++) { lin[x * 3] = p[x * bytes + 2]; lin[x * 3 + 1] = p[x * bytes + 1]; lin[x * 3 + 2] = p[x * bytes]; }
		jpeg_write_scanlines(&cinfo, &lin, 1);
	}
	jpeg_finish_compress(&cinfo); jpeg_destroy_compress(&cinfo);
	free(lin); free(px);
	return 0;
}
