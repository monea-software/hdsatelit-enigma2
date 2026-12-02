/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 * Procesul 1 pentru alegerea USB o singura data. Nu scrie dispozitive bloc.
 * Gazda pastreaza dev/proc/sys; numai legaturile din oaspete se desfac la esec.
 */
#define _GNU_SOURCE
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define BASE "/media/hds-stick-pornire"
#define REQUEST "/etc/hds-stick-o-data"
#define HOST_INIT "/sbin/init.sysvinit"
static char guest[256];
static int hostfd = -1, bound = 0, mounted = 0, rooted = 0, guest_bound = 0;
static const char *dirs[] = {"dev", "proc", "sys", "run", "tmp"};

static void note(const char *step)
{
    dprintf(STDERR_FILENO, "[hds-stick] %s errno=%d\n", step, errno);
}

/* Folosit numai in binarul separat de proba. Pachetul nu contine injectia. */
static int checkpoint(const char *step)
{
#ifdef HDS_BOOT_TEST
    const char *failure = getenv("HDS_BOOT_FAIL");
    if (failure && !strcmp(failure, step)) { errno = EIO; return -1; }
#else
    (void)step;
#endif
    return 0;
}

static double clock_s(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec / 1e9;
}

static int helper(char *const args[], char *result, size_t size, int timeout)
{
    int p[2], status = 0;
    if (pipe2(p, O_CLOEXEC | O_NONBLOCK)) return -1;
    pid_t child = fork();
    if (child < 0) { close(p[0]); close(p[1]); return -1; }
    if (!child) {
        int flags = fcntl(p[1], F_GETFL);
        fcntl(p[1], F_SETFL, flags & ~O_NONBLOCK);
        dup2(p[1], STDOUT_FILENO);
        close(p[0]); close(p[1]);
        execv(args[0], args);
        _exit(127);
    }
    close(p[1]);
    size_t used = 0;
    double end = clock_s() + timeout;
    int reaped = 0, full = 0;
    while (clock_s() < end) {
        char buf[1024];
        ssize_t n = read(p[0], buf, sizeof(buf));
        if (n > 0) {
            if (used + (size_t)n >= size) { full = 1; break; }
            memcpy(result + used, buf, (size_t)n); used += (size_t)n;
        } else if (n == 0) {
            pid_t w = waitpid(child, &status, WNOHANG);
            if (w == child) { reaped = 1; break; }
        } else if (errno != EAGAIN && errno != EINTR) break;
        struct pollfd fd = {p[0], POLLIN, 0};
        poll(&fd, 1, 30);
    }
    close(p[0]);
    result[used] = 0;
    if (!reaped) { kill(child, SIGKILL); while (waitpid(child, &status, 0) < 0 && errno == EINTR) {} return -1; }
    return !full && WIFEXITED(status) && WEXITSTATUS(status) == 0 ? 0 : -1;
}

static int restore_init(void)
{
    struct stat st;
    if (lstat("/sbin/init", &st) || !S_ISLNK(st.st_mode)) return -1;
    char target[256];
    ssize_t n = readlink("/sbin/init", target, sizeof(target)-1);
    if (n < 0) return -1;
    target[n] = 0;
    const char *name = strrchr(target, '/'); name = name ? name+1 : target;
    if (strcmp(name, "hds-pornire-stick")) return -1;
    unlink("/sbin/init.hds-inapoi");
    if (symlink(HOST_INIT, "/sbin/init.hds-inapoi") || rename("/sbin/init.hds-inapoi", "/sbin/init")) return -1;
    int fd = open("/sbin", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    int ok = fd >= 0 && fsync(fd) == 0;
    if (fd >= 0) close(fd);
    sync();
    return ok ? 0 : -1;
}

static int read_request(char *uuid, char *sub)
{
    int fd = open(REQUEST, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return -1;
    char buf[513];
    ssize_t n = read(fd, buf, sizeof(buf)); close(fd);
    /* Cererea se consuma inclusiv cand e invalida. Niciodata nu e comanda. */
    if (rename(REQUEST, REQUEST ".folosita")) return -1;
    sync();
    if (n <= 0 || n > 512) return -1;
    buf[n] = 0;
    if (memchr(buf, 0, (size_t)n)) return -1;
    char *save = NULL, *word;
    int seen = 0;
    for (word = strtok_r(buf, " \r\n\t", &save); word; word = strtok_r(NULL, " \r\n\t", &save)) {
        if (!strncmp(word, "root=UUID=", 10) && !(seen & 1) && strlen(word+10)==36) {
            strcpy(uuid, word+10); seen |= 1;
        } else if (!strncmp(word, "rootsubdir=", 11) && !(seen & 2) && strlen(word+11)<32) {
            strcpy(sub, word+11); seen |= 2;
        } else if (!strcmp(word, "rootfstype=ext4") && !(seen & 4)) seen |= 4;
        else return -1;
    }
    if (seen != 7) return -1;
    for (int i=0; i<36; i++) {
        if (i==8 || i==13 || i==18 || i==23) { if (uuid[i]!='-') return -1; }
        else if (!isxdigit((unsigned char)uuid[i])) return -1;
        uuid[i] = (char)tolower((unsigned char)uuid[i]);
    }
    if (strncmp(sub, "linuxrootfs", 11) || sub[11]<'1' || sub[11]>'9') return -1;
    if (sub[12] && (sub[12]<'0' || sub[12]>'9' || sub[13])) return -1;
    return 0;
}

static int find_device(const char *uuid, char *device)
{
    char output[32768], needle[64];
    snprintf(needle, sizeof(needle), " UUID=\"%s\"", uuid);
    double end = clock_s() + 15;
    do {
        char *args[] = {"/sbin/blkid", NULL};
        if (access(args[0], X_OK)) args[0] = "/usr/sbin/blkid";
        if (!helper(args, output, sizeof(output), 3)) {
            int matches = 0;
            char *save=NULL;
            for (char *line=strtok_r(output, "\n", &save); line; line=strtok_r(NULL, "\n", &save)) {
                if (strcasestr(line, needle)) {
                    char *colon=strchr(line, ':');
                    if (!colon || strncmp(line, "/dev/", 5) || colon-line > 120) return -1;
                    *colon=0; strcpy(device, line); matches++;
                }
            }
            if (matches > 1) return -1;
            if (matches == 1) {
                struct stat root, disk;
#ifndef HDS_BOOT_TEST
                const char *part=device+7;
                if (strncmp(device,"/dev/sd",7)) return -1;
                while (*part>='a' && *part<='z') part++;
                if (!(*part>='1' && *part<='9')) return -1;
                while (*part>='0' && *part<='9') part++;
                if (*part) return -1;
#endif
                if (stat("/", &root) || stat(device, &disk) || !S_ISBLK(disk.st_mode) || root.st_dev==disk.st_rdev) return -1;
                return 0;
            }
        }
        usleep(200000);
    } while (clock_s() < end);
    return -1;
}

static void fallback(const char *reason, char **argv, char **envp)
{
    note(reason);
    if (rooted) {
        if (fchdir(hostfd) || chroot(".") || chdir("/")) {
            note("revenirea-radacinii-a-esuat");
            /* Nu se executa initul gazdei in radacina gresita. */
            for (;;) pause();
        }
        rooted=0;
    }
    for (int i=bound-1; i>=0; i--) {
        char target[320]; snprintf(target, sizeof(target), "%s/%s", guest, dirs[i]);
        if (umount2(target, MNT_DETACH)) note("desfacerea-legaturii-a-esuat");
    }
    if (guest_bound && umount2(guest, MNT_DETACH)) note("desfacerea-radacinii-a-esuat");
    if (mounted && umount2(BASE, MNT_DETACH)) note("demontarea-usb-a-esuat");
    if (hostfd>=0) close(hostfd);
    argv[0]=(char *)HOST_INIT;
    execve(HOST_INIT, argv, envp);
    note("init-gazda-refuzat");
    for (;;) pause();
}

int main(int argc, char **argv, char **envp)
{
    (void)argc;
    if (getpid()!=1) { fputs("hds-pornire-stick: numai procesul 1\n", stderr); return 2; }
    hostfd=open("/", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (hostfd<0 || restore_init()) fallback("restaurare-init", argv, envp);
    char uuid[37]={0}, sub[32]={0}, device[128]={0};
    if (read_request(uuid, sub)) fallback("cerere-invalida-sau-absenta", argv, envp);
    if (find_device(uuid, device)) fallback("uuid-absent-duplicat-sau-intern", argv, envp);
    if (mkdir(BASE, 0700) && errno!=EEXIST) fallback("dosar-usb", argv, envp);
    struct stat st;
    if (lstat(BASE,&st) || !S_ISDIR(st.st_mode)) fallback("cale-usb",argv,envp);
    if (checkpoint("usb") || mount(device, BASE, "ext4", MS_NOATIME, NULL)) fallback("montare-usb",argv,envp);
    mounted=1;
    snprintf(guest,sizeof(guest),"%s/%s",BASE,sub);
    if (lstat(guest,&st) || !S_ISDIR(st.st_mode)) fallback("radacina-usb",argv,envp);
    char output[2048];
    char *check[] = {"/usr/bin/python3", "/usr/lib/enigma2/python/Components/HdsUsbV20.py", "--check", guest, NULL};
#ifdef HDS_BOOT_TEST
    char *testcheck[] = {"/usr/bin/hds-stick-check-proba", guest, NULL};
    char **checking=testcheck;
#else
    char **checking=check;
#endif
    (void)check;
    if (checkpoint("check") || helper(checking,output,sizeof(output),30)) fallback("compatibilitate",argv,envp);
    if (checkpoint("bind") || mount(guest,guest,NULL,MS_BIND,NULL)) fallback("legatura-radacinii",argv,envp);
    guest_bound=1;
    for (int i=0; i<5; i++) {
        char target[320], source[32];
        snprintf(target,sizeof(target),"%s/%s",guest,dirs[i]);
        snprintf(source,sizeof(source),"/%s",dirs[i]);
        unsigned long flags=i<3 ? MS_BIND|MS_REC : MS_NOSUID|MS_NODEV;
        if (checkpoint(dirs[i]) || mount(i<3?source:"tmpfs",target,i<3?NULL:"tmpfs",flags,i<3?NULL:(i==4?"mode=1777,size=32m":"mode=0755,size=32m"))) {
            fallback("legatura-sistem",argv,envp);
        }
        bound=i+1;
    }
    if (checkpoint("chroot") || chroot(guest)) fallback("schimbare-radacina",argv,envp);
    rooted=1;
    if (chdir("/")) fallback("dosar-radacina",argv,envp);
    note("execut-init-usb");
    argv[0]="/sbin/init";
    if (!checkpoint("exec")) execve("/sbin/init",argv,envp);
    fallback("init-usb-refuzat",argv,envp);
    return 1;
}
