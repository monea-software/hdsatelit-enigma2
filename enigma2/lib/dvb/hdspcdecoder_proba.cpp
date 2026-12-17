// Proba pe PC a hdspcdecoder.h (PCX1112A): scrie tabelele PAT+PMT pentru un canal H.264 + AC-3 + AAC intr-un fisier TS.
// g++ -std=c++17 -I<radacina> lib/dvb/hdspcdecoder_proba.cpp -o proba && ./proba iesire.ts
#include <lib/dvb/hdspcdecoder.h>
#include <stdio.h>
int main(int argc, char **argv)
{
	using namespace hdspcdec;
	std::vector<Flux> f;
	f.push_back({ 0x100, tipVideo(1), false });
	f.push_back({ 0x101, tipAudio(1), true });
	f.push_back({ 0x102, tipAudio(3), false });
	uint8_t a = 0, b = 0;
	std::vector<uint8_t> t = tabele(0x100, f, a, b, 0);
	FILE *o = fopen(argc > 1 ? argv[1] : "tabele.ts", "wb");
	if (!o) return 1;
	fwrite(t.data(), 1, t.size(), o);
	fclose(o);
	std::vector<int> p = pidDeCerut(0x100, 0x100, -1);
	printf("pachete %zu pid-uri %zu\n", t.size() / TS, p.size());
	return 0;
}
