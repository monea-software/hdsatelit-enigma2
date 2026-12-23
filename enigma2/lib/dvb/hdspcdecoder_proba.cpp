// PC test of hdspcdecoder.h (PCX1112A): writes PAT+PMT tables for an H.264 + AC-3 + AAC channel into a TS file.
// g++ -std=c++17 -I<root> lib/dvb/hdspcdecoder_proba.cpp -o test && ./test output.ts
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
