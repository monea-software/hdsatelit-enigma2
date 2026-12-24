#include <hdswin.h>
struct inotify_event { int wd; unsigned mask, cookie, len; char name[1]; };
#define IN_CLOSE_WRITE 8
#define IN_MOVED_FROM 64
#define IN_MOVED_TO 128
#define IN_CREATE 256
#define IN_DELETE 512
#define IN_MODIFY 2
#define IN_IGNORED 0x8000
#define IN_NONBLOCK 0x800
#define IN_CLOEXEC 0
#ifdef __cplusplus
extern "C" {
#endif
int inotify_init(void); int inotify_init1(int f); int inotify_add_watch(int fd, const char *p, unsigned m); int inotify_rm_watch(int fd, int wd);
#ifdef __cplusplus
}
#endif
