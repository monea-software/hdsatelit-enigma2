// Proba pe PC a hdsentrari.h (PCX1112A): g++ -std=c++17 lib/driver/hdsentrari_proba.cpp -o proba && ./proba
// Scrie linii "tip valoare rezultat": b <buton> <tasta>, a <axa> <valoare> <elibereaza> <apasa> (starea se tine intre apeluri), t <nr> <cod>
#include <lib/driver/hdsentrari.h>
#include <stdio.h>
int main()
{
	using namespace hdsentrari;
	for (int b = 0; b <= B_MAX; ++b)
		printf("b %d %d\n", b, butonTasta(b));
	StareAxe s;
	int seq[][2] = { {A_STICK_ST_X, 5000}, {A_STICK_ST_X, 20000}, {A_STICK_ST_X, 12000}, {A_STICK_ST_X, 3000}, {A_STICK_ST_X, -20000}, {A_STICK_ST_Y, -17000},
		{A_STICK_ST_X, 0}, {A_STICK_ST_Y, 0}, {A_TRAGACI_DR, 20000}, {A_TRAGACI_DR, 1000}, {A_TRAGACI_ST, 20000}, {A_TRAGACI_ST, 0}, {A_STICK_DR_X, 30000} };
	for (unsigned i = 0; i < sizeof(seq) / sizeof(seq[0]); ++i)
	{
		int e, a;
		bool c = axa(s, seq[i][0], seq[i][1], e, a);
		printf("a %d %d %d %d %d\n", seq[i][0], seq[i][1], c ? 1 : 0, e, a);
	}
	for (int i = 0; i < NR_TASTE_PC; ++i)
		printf("t %d %d\n", i, TASTE_PC[i].cod);
	return 0;
}
