#include "version_info.h"
#include "version.h"

#ifndef ENIGMA2_COMMIT_DATE
#define ENIGMA2_COMMIT_DATE __DATE__
#endif
const char *enigma2_date = ENIGMA2_COMMIT_DATE;

/* fixed build name (crash log): the name of the git branch from which it was built does not enter the executable */
const char *enigma2_branch = "hdsatelit";

#ifndef ENIGMA2_REV
#define ENIGMA2_REV ""
#endif
const char *enigma2_rev = ENIGMA2_REV;

