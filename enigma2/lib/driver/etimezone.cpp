#include "etimezone.h"
#include <time.h>
#ifdef _WIN32
#include <stdlib.h>
#endif

void e_tzset()
{
#ifdef _WIN32
	// Un nume de fus IANA nu este o valoare TZ pentru biblioteca Windows.
	_putenv("TZ=");
#endif
	tzset();
}
