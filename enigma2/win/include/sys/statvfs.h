#include <hdswin.h>
struct statvfs { unsigned long f_bsize, f_frsize; unsigned long long f_blocks, f_bfree, f_bavail, f_files, f_ffree, f_favail; unsigned long f_flag, f_namemax; };
#ifdef __cplusplus
extern "C" {
#endif
int statvfs(const char *p, struct statvfs *s); int fstatvfs(int fd, struct statvfs *s);
#ifdef __cplusplus
}
#endif
