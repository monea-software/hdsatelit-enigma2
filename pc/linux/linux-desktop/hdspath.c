/* hdspath.so (LNX1112A, 11.12.2026): redirectioneaza caile fixe ale lui enigma2 spre un pachet de birou.
 * enigma2 are in cod cai ca /etc/enigma2, /usr/share/enigma2, /media/hdd; un program de birou nu are voie sa scrie
 * acolo si nici sa le gaseasca (AppImage, /opt). LD_PRELOAD=hdspath.so cu:
 *   HDS_APP  = radacina pachetului (are usr/share/enigma2, usr/lib/enigma2 ...), numai citire
 *   HDS_DATA = radacina datelor utilizatorului (are etc/enigma2, media/hdd, var/lib/opkg ...), scriere
 * Fara HDS_APP/HDS_DATA nu face nimic. Compilare: gcc -O2 -shared -fPIC hdspath.c -o hdspath.so -ldl */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <dirent.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/statvfs.h>
#include <unistd.h>
#include <sys/stat.h>
#include <limits.h>
#include <sys/time.h>
#include <sys/xattr.h>
#include <sys/inotify.h>
#include <stdint.h>
#include <utime.h>

struct regula { const char *pref; int rw; };
static const struct regula R[] = {
	{"/usr/share/enigma2", 1}, {"/usr/lib/enigma2", 1}, {"/usr/lib/enigma.info", 0}, {"/usr/share/keymaps", 0},
	{"/usr/share/meta", 0}, {"/usr/share/fonts", 0}, {"/usr/share/hdsatelit", 0}, {"/usr/lib/hds", 0}, {"/usr/share/locale", 0},
	{"/etc/enigma2", 1}, {"/etc/tuxbox", 1}, {"/usr/share/tuxbox", 1}, {"/etc/image-version", 1},
	{"/etc/hdsatelit", 1}, {"/etc/opkg", 1}, {"/etc/network", 1}, {"/media/hdd", 1}, {"/hdd", 1}, {"/home/root", 1}, {"/media/usb", 1},
	{"/var/lib/opkg", 1}, {"/var/lib/hdsatelit", 1}, {"/var/cache/opkg", 1}, {"/etc/softcam.key", 1},
	{"/usr/keys", 1}, {"/var/keys", 1}, {"/usr/emu_keys", 1}, {"/etc/tuxbox/config", 1}, {"/etc/hostname", 1},
	{"/etc/fstab", 1}, {"/etc/inetd.conf", 1}, {"/etc/cron", 1}, {"/etc/enigma2.sh", 1},
	{"/usr", 2}, {"/etc", 1}, {"/var/lib", 1}, {"/var/cache", 1}, {"/var/log", 1}, {"/var/volatile", 1},
	{"/run/opkg.lock", 1}, {NULL, 0}
};
static const char *APP, *DATA, *RFS; static int init;
static void ini(void){ if(init) return; init=1; APP=getenv("HDS_APP"); DATA=getenv("HDS_DATA"); RFS=getenv("HDS_ROOTFS"); }
/* mod rootfs (HDS_ROOTFS=<radacina rootfs-ului HD Satelit OS>): orice cale absoluta sub /usr, /lib, /lib64, /bin, /sbin, /etc/ssl,
 * /usr/share care EXISTA in rootfs se citeste de acolo (Python-ul, biblioteciile si pluginurile imaginii); ce nu exista ramane al gazdei. */
static int in_rfs(const char *p){ static const char *pf[]={"/usr/","/lib/","/lib64/","/bin/","/sbin/","/etc/ssl/","/etc/ld.so",0}; for(int i=0;pf[i];i++) if(!strncmp(p,pf[i],strlen(pf[i]))) return 1; return 0; }
static const char *map_mode(const char *p, char *buf, int write){
	ini(); if(!p||p[0]!='/'||!APP||!DATA) return p;
	for(const struct regula *r=R; r->pref; r++){
		size_t n=strlen(r->pref);
		if(!strncmp(p,r->pref,n) && (p[n]==0||p[n]=='/')){
			snprintf(buf,PATH_MAX,"%s%s%s",r->rw?DATA:APP,r->rw?"/root":"",p);
			if(r->rw==2 && !write){
				static int (*acc)(const char*,int); if(!acc) acc=dlsym(RTLD_NEXT,"access");
				if(acc && acc(buf,F_OK)==0) return buf;
				snprintf(buf,PATH_MAX,"%s%s",APP,p);
				if(!acc || acc(buf,F_OK)!=0) return p;
			}
			return buf;
		}
	}
	if(RFS && in_rfs(p)){
		static int (*acc)(const char*,int); if(!acc) acc=dlsym(RTLD_NEXT,"access");
		snprintf(buf,PATH_MAX,"%s%s",RFS,p);
		if(acc && acc(buf,F_OK)==0) return buf;
	}
	return p;
}
static const char *map(const char *p, char *buf){ return map_mode(p,buf,0); }
#define REAL(t,n) static t (*real_##n)(); if(!real_##n) real_##n=dlsym(RTLD_NEXT,#n)
#define M(p) char _b[PATH_MAX]; p=map(p,_b)
#define W(p) char _b[PATH_MAX]; p=map_mode(p,_b,1)
int open(const char *p,int f,...){ REAL(int,open); char _b[PATH_MAX]; p=map_mode(p,_b,(f&(O_WRONLY|O_RDWR|O_CREAT))!=0); mode_t m=0; if(f&(O_CREAT|O_TMPFILE)){va_list a;va_start(a,f);m=va_arg(a,mode_t);va_end(a);} return real_open(p,f,m);}
int open64(const char *p,int f,...){ REAL(int,open64); char _b[PATH_MAX]; p=map_mode(p,_b,(f&(O_WRONLY|O_RDWR|O_CREAT))!=0); mode_t m=0; if(f&(O_CREAT|O_TMPFILE)){va_list a;va_start(a,f);m=va_arg(a,mode_t);va_end(a);} return real_open64(p,f,m);}
int openat(int d,const char *p,int f,...){ REAL(int,openat); char _b[PATH_MAX]; p=map_mode(p,_b,(f&(O_WRONLY|O_RDWR|O_CREAT))!=0); mode_t m=0; if(f&(O_CREAT|O_TMPFILE)){va_list a;va_start(a,f);m=va_arg(a,mode_t);va_end(a);} return real_openat(d,p,f,m);}
int openat64(int d,const char *p,int f,...){ REAL(int,openat64); char _b[PATH_MAX]; p=map_mode(p,_b,(f&(O_WRONLY|O_RDWR|O_CREAT))!=0); mode_t m=0; if(f&(O_CREAT|O_TMPFILE)){va_list a;va_start(a,f);m=va_arg(a,mode_t);va_end(a);} return real_openat64(d,p,f,m);}
FILE *fopen(const char *p,const char *m){ REAL(FILE*,fopen); char _b[PATH_MAX]; p=map_mode(p,_b,strpbrk(m,"wa+")!=NULL); return real_fopen(p,m);}
FILE *fopen64(const char *p,const char *m){ REAL(FILE*,fopen64); char _b[PATH_MAX]; p=map_mode(p,_b,strpbrk(m,"wa+")!=NULL); return real_fopen64(p,m);}
FILE *freopen(const char *p,const char *m,FILE *s){ REAL(FILE*,freopen); char _b[PATH_MAX]; p=map_mode(p,_b,strpbrk(m,"wa+")!=NULL); return real_freopen(p,m,s);}
int stat(const char *p,struct stat *s){ REAL(int,stat); M(p); return real_stat(p,s);}
int lstat(const char *p,struct stat *s){ REAL(int,lstat); M(p); return real_lstat(p,s);}
int stat64(const char *p,struct stat64 *s){ REAL(int,stat64); M(p); return real_stat64(p,s);}
int lstat64(const char *p,struct stat64 *s){ REAL(int,lstat64); M(p); return real_lstat64(p,s);}
int fstatat(int d,const char *p,struct stat *s,int f){ REAL(int,fstatat); M(p); return real_fstatat(d,p,s,f);}
int fstatat64(int d,const char *p,struct stat64 *s,int f){ REAL(int,fstatat64); M(p); return real_fstatat64(d,p,s,f);}
int statx(int d,const char *p,int f,unsigned m,struct statx *s){ REAL(int,statx); M(p); return real_statx(d,p,f,m,s);}
int access(const char *p,int m){ REAL(int,access); M(p); return real_access(p,m);}
int faccessat(int d,const char *p,int m,int f){ REAL(int,faccessat); M(p); return real_faccessat(d,p,m,f);}
DIR *opendir(const char *p){ REAL(DIR*,opendir); M(p); return real_opendir(p);}
int mkdir(const char *p,mode_t m){ REAL(int,mkdir); W(p); return real_mkdir(p,m);}
int mkdirat(int d,const char *p,mode_t m){ REAL(int,mkdirat); W(p); return real_mkdirat(d,p,m);}
int rmdir(const char *p){ REAL(int,rmdir); W(p); return real_rmdir(p);}
int unlink(const char *p){ REAL(int,unlink); W(p); return real_unlink(p);}
int unlinkat(int d,const char *p,int f){ REAL(int,unlinkat); W(p); return real_unlinkat(d,p,f);}
int chdir(const char *p){ REAL(int,chdir); M(p); return real_chdir(p);}
int chmod(const char *p,mode_t m){ REAL(int,chmod); W(p); return real_chmod(p,m);}
int truncate(const char *p,off_t l){ REAL(int,truncate); W(p); return real_truncate(p,l);}
ssize_t readlink(const char *p,char *b,size_t n){ REAL(ssize_t,readlink); M(p); return real_readlink(p,b,n);}
int symlink(const char *t,const char *p){ REAL(int,symlink); W(p); return real_symlink(t,p);}
int statfs(const char *p,struct statfs *s){ REAL(int,statfs); M(p); return real_statfs(p,s);}
int statvfs(const char *p,struct statvfs *s){ REAL(int,statvfs); M(p); return real_statvfs(p,s);}
int rename(const char *a,const char *b){ REAL(int,rename); char x[PATH_MAX],y[PATH_MAX]; a=map_mode(a,x,1); b=map_mode(b,y,1); return real_rename(a,b);}
char *realpath(const char *p,char *r){ REAL(char*,realpath); M(p); return real_realpath(p,r);}
void *dlopen(const char *p,int f){ REAL(void*,dlopen); char b[PATH_MAX]; if(p) p=map(p,b); return real_dlopen(p,f);}
int utimensat(int d,const char *p,const struct timespec t[2],int f){ REAL(int,utimensat); W(p); return real_utimensat(d,p,t,f);}
int utimes(const char *p,const struct timeval t[2]){ REAL(int,utimes); W(p); return real_utimes(p,t);}
int utime(const char *p,const struct utimbuf *t){ REAL(int,utime); W(p); return real_utime(p,t);}
ssize_t listxattr(const char *p,char *b,size_t n){ REAL(ssize_t,listxattr); M(p); return real_listxattr(p,b,n);}
ssize_t getxattr(const char *p,const char *n,void *b,size_t z){ REAL(ssize_t,getxattr); M(p); return real_getxattr(p,n,b,z);}
int setxattr(const char *p,const char *n,const void *b,size_t z,int f){ REAL(int,setxattr); W(p); return real_setxattr(p,n,b,z,f);}
/* PCL2412A 24.12.2026: the functions with a path that were still missing (functii_cale.sh compares the root filesystem with this file). Without mkstemp the list of
 * channels was never saved: it is prepared in a temporary file next to it, which could not be made in the real /etc/enigma2. The template is written back with the
 * letters chosen, under the path the program knows, so the rename and the delete after it go through the same rules. */
static int temporar(int (*f)(char*,int,int), char *t, int s, int fl){
	char b[PATH_MAX]; const char *m=map_mode(t,b,1); if(m==t) return f(t,s,fl);
	size_t n=strlen(t), l=strlen(b); int r=f(b,s,fl); if(l>=n) memcpy(t,b+l-n,n); return r;}
static int tmp_os(char *t,int s,int fl){ static int (*r)(char*,int,int); if(!r) r=dlsym(RTLD_NEXT,"mkostemps"); return r(t,s,fl);}
static int tmp_dir(char *t,int s,int fl){ static char *(*r)(char*); (void)s; (void)fl; if(!r) r=dlsym(RTLD_NEXT,"mkdtemp"); return r(t)?0:-1;}
int mkstemp(char *t){ return temporar(tmp_os,t,0,0);}
int mkstemp64(char *t){ return temporar(tmp_os,t,0,0);}
int mkostemp(char *t,int f){ return temporar(tmp_os,t,0,f);}
int mkostemp64(char *t,int f){ return temporar(tmp_os,t,0,f);}
int mkstemps(char *t,int s){ return temporar(tmp_os,t,s,0);}
int mkstemps64(char *t,int s){ return temporar(tmp_os,t,s,0);}
int mkostemps(char *t,int s,int f){ return temporar(tmp_os,t,s,f);}
int mkostemps64(char *t,int s,int f){ return temporar(tmp_os,t,s,f);}
char *mkdtemp(char *t){ return temporar(tmp_dir,t,0,0)?NULL:t;}
int creat(const char *p,mode_t m){ return open(p,O_WRONLY|O_CREAT|O_TRUNC,m);}
int creat64(const char *p,mode_t m){ return open64(p,O_WRONLY|O_CREAT|O_TRUNC,m);}
int __open_2(const char *p,int f){ return open(p,f);}
int __open64_2(const char *p,int f){ return open64(p,f);}
int remove(const char *p){ REAL(int,remove); W(p); return real_remove(p);}
int link(const char *a,const char *b){ REAL(int,link); char x[PATH_MAX],y[PATH_MAX]; a=map(a,x); b=map_mode(b,y,1); return real_link(a,b);}
int linkat(int d,const char *a,int e,const char *b,int f){ REAL(int,linkat); char x[PATH_MAX],y[PATH_MAX]; a=map(a,x); b=map_mode(b,y,1); return real_linkat(d,a,e,b,f);}
int symlinkat(const char *t,int d,const char *p){ REAL(int,symlinkat); W(p); return real_symlinkat(t,d,p);}
ssize_t readlinkat(int d,const char *p,char *b,size_t n){ REAL(ssize_t,readlinkat); M(p); return real_readlinkat(d,p,b,n);}
int renameat(int d,const char *a,int e,const char *b){ REAL(int,renameat); char x[PATH_MAX],y[PATH_MAX]; a=map_mode(a,x,1); b=map_mode(b,y,1); return real_renameat(d,a,e,b);}
int renameat2(int d,const char *a,int e,const char *b,unsigned f){ REAL(int,renameat2); char x[PATH_MAX],y[PATH_MAX]; a=map_mode(a,x,1); b=map_mode(b,y,1); return real_renameat2(d,a,e,b,f);}
int chown(const char *p,uid_t u,gid_t g){ REAL(int,chown); W(p); return real_chown(p,u,g);}
int lchown(const char *p,uid_t u,gid_t g){ REAL(int,lchown); W(p); return real_lchown(p,u,g);}
int fchownat(int d,const char *p,uid_t u,gid_t g,int f){ REAL(int,fchownat); W(p); return real_fchownat(d,p,u,g,f);}
int fchmodat(int d,const char *p,mode_t m,int f){ REAL(int,fchmodat); W(p); return real_fchmodat(d,p,m,f);}
int truncate64(const char *p,off64_t l){ REAL(int,truncate64); W(p); return real_truncate64(p,l);}
int statfs64(const char *p,struct statfs64 *s){ REAL(int,statfs64); M(p); return real_statfs64(p,s);}
int statvfs64(const char *p,struct statvfs64 *s){ REAL(int,statvfs64); M(p); return real_statvfs64(p,s);}
int mkfifo(const char *p,mode_t m){ REAL(int,mkfifo); W(p); return real_mkfifo(p,m);}
int mkfifoat(int d,const char *p,mode_t m){ REAL(int,mkfifoat); W(p); return real_mkfifoat(d,p,m);}
int inotify_add_watch(int d,const char *p,uint32_t m){ REAL(int,inotify_add_watch); M(p); return real_inotify_add_watch(d,p,m);}
char *__realpath_chk(const char *p,char *r,size_t n){ (void)n; return realpath(p,r);}
long pathconf(const char *p,int n){ REAL(long,pathconf); M(p); return real_pathconf(p,n);}
ssize_t lgetxattr(const char *p,const char *n,void *b,size_t z){ REAL(ssize_t,lgetxattr); M(p); return real_lgetxattr(p,n,b,z);}
ssize_t llistxattr(const char *p,char *b,size_t n){ REAL(ssize_t,llistxattr); M(p); return real_llistxattr(p,b,n);}
int lsetxattr(const char *p,const char *n,const void *b,size_t z,int f){ REAL(int,lsetxattr); W(p); return real_lsetxattr(p,n,b,z,f);}
int removexattr(const char *p,const char *n){ REAL(int,removexattr); W(p); return real_removexattr(p,n);}
int lremovexattr(const char *p,const char *n){ REAL(int,lremovexattr); W(p); return real_lremovexattr(p,n);}

/* ---- procese copil in mod rootfs (HDS_ROOTFS + HDS_LDSO + HDS_LIBPATH): un binar ELF din rootfs se porneste cu ld-linux-ul
 * rootfs-ului (nu cu cel al gazdei), iar un script cu #! prin interpretorul lui din rootfs. Acopera execve/execv/execvp si
 * posix_spawn/system/popen (glibc nu trece intern prin wrapperele de mai sus, deci system/popen sunt rescrise aici). */
#include <spawn.h>
#include <sys/wait.h>
#include <errno.h>
extern char **environ;
static int exe_in_rfs(const char *p, char *out){ /* calea reala in rootfs a executabilului, daca exista acolo */
	ini(); if(!RFS||!getenv("HDS_LDSO")) return 0;
	if(p[0]!='/') return 0;
	/* PCL2412A 24.12.2026: a path already inside the rootfs (sys.executable of the program) also needs the loader of the package: Ubuntu has no
	 * /lib/ld-linux-x86-64.so.2, so every reader started as a separate Python process answered "No such file or directory".
	 * The loader itself runs as it is (hds-opkg calls it by its path) */
	if(!strcmp(p,getenv("HDS_LDSO"))) return 0;
	size_t n=strlen(RFS); if(!strncmp(p,RFS,n) && p[n]=='/'){ snprintf(out,PATH_MAX,"%s",p); return 1; }
	char b[PATH_MAX]; const char *m=map(p,b);
	if(m==p) return 0;
	snprintf(out,PATH_MAX,"%s",m); return 1;
}
static char **rescrie(const char *real, char *const argv[], char **buf_free){
	/* ELF: ld.so --library-path LP real args ; script: ld.so --library-path LP interp [arg] real args */
	const char *ld=getenv("HDS_LDSO"), *lp=getenv("HDS_LIBPATH");
	int n=0; while(argv&&argv[n]) n++;
	char **v=malloc(sizeof(char*)*(n+8)); int k=0; v[k++]=(char*)ld; v[k++]="--library-path"; v[k++]=(char*)(lp?lp:"");
	FILE *f=NULL; static FILE *(*rf)(const char*,const char*); if(!rf) rf=dlsym(RTLD_NEXT,"fopen");
	char l[PATH_MAX+64]; l[0]=0; f=rf(real,"r"); if(f){ if(!fgets(l,sizeof l,f)) l[0]=0; fclose(f);}
	if(l[0]=='#'&&l[1]=='!'){
		char *s=l+2; while(*s==' ')s++; char *e=s; while(*e&&*e!=' '&&*e!='\n')e++;
		char *arg=NULL; if(*e==' '){ *e=0; arg=e+1; while(*arg==' ')arg++; char *z=arg; while(*z&&*z!='\n'&&*z!=' ')z++; *z=0; if(!*arg)arg=NULL; } else *e=0;
		char ib[PATH_MAX]; const char *im=map(s,ib); char *ic=strdup(im); v[k++]=ic; if(arg) v[k++]=strdup(arg);
	}
	v[k++]=(char*)real; for(int i=1;i<n;i++) v[k++]=argv[i]; v[k]=NULL; *buf_free=(char*)v; return v;
}
static int ruleaza_real(const char *p, char *const argv[], char *const envp[]){
	char real[PATH_MAX]; static int (*ex)(const char*,char *const[],char *const[]); if(!ex) ex=dlsym(RTLD_NEXT,"execve");
	if(exe_in_rfs(p,real)){ char *fr; char **v=rescrie(real,argv,&fr); const char *ld=getenv("HDS_LDSO"); return ex(ld,v,envp); }
	char b[PATH_MAX]; return ex(map(p,b),argv,envp);
}
int execve(const char *p,char *const a[],char *const e[]){ return ruleaza_real(p,a,e);}
int execv(const char *p,char *const a[]){ return ruleaza_real(p,a,environ);}
static int cauta(const char *f, char *out){ /* PATH: intai rootfs-ul, apoi gazda */
	if(strchr(f,'/')){ snprintf(out,PATH_MAX,"%s",f); return 1; }
	const char *path=getenv("PATH"); if(!path) path="/usr/bin:/bin"; char *c=strdup(path),*sv,*d;
	for(d=strtok_r(c,":",&sv); d; d=strtok_r(NULL,":",&sv)){ snprintf(out,PATH_MAX,"%s/%s",d,f); static int(*ac)(const char*,int); if(!ac) ac=dlsym(RTLD_NEXT,"access"); char b[PATH_MAX]; if(ac(map(out,b),X_OK)==0){ free(c); return 1; } }
	free(c); return 0;
}
int execvp(const char *f,char *const a[]){ char p[PATH_MAX]; if(!cauta(f,p)){errno=ENOENT;return -1;} return ruleaza_real(p,a,environ);}
int execvpe(const char *f,char *const a[],char *const e[]){ char p[PATH_MAX]; if(!cauta(f,p)){errno=ENOENT;return -1;} return ruleaza_real(p,a,e);}
int posix_spawn(pid_t *pid,const char *p,const posix_spawn_file_actions_t *fa,const posix_spawnattr_t *at,char *const a[],char *const e[]){
	static int(*real)(); if(!real) real=dlsym(RTLD_NEXT,"posix_spawn"); char r[PATH_MAX];
	if(exe_in_rfs(p,r)){ char *fr; char **v=rescrie(r,a,&fr); return real(pid,getenv("HDS_LDSO"),fa,at,v,e); }
	char b[PATH_MAX]; return real(pid,map(p,b),fa,at,a,e);}
int posix_spawnp(pid_t *pid,const char *f,const posix_spawn_file_actions_t *fa,const posix_spawnattr_t *at,char *const a[],char *const e[]){
	char p[PATH_MAX]; if(!cauta(f,p)) return ENOENT; return posix_spawn(pid,p,fa,at,a,e);}
int system(const char *cmd){
	if(!cmd) return 1; pid_t pid; char *a[]={"sh","-c",(char*)cmd,NULL};
	int r=posix_spawn(&pid,"/bin/sh",NULL,NULL,a,environ); if(r) return -1; int st; while(waitpid(pid,&st,0)<0&&errno==EINTR); return st;}
FILE *popen(const char *cmd,const char *mode){
	int rd=(mode[0]=='r'); int fd[2]; if(pipe(fd)) return NULL; posix_spawn_file_actions_t fa; posix_spawn_file_actions_init(&fa);
	if(rd){ posix_spawn_file_actions_adddup2(&fa,fd[1],1); } else { posix_spawn_file_actions_adddup2(&fa,fd[0],0); }
	posix_spawn_file_actions_addclose(&fa,fd[0]); posix_spawn_file_actions_addclose(&fa,fd[1]);
	char *a[]={"sh","-c",(char*)cmd,NULL}; pid_t pid; if(posix_spawn(&pid,"/bin/sh",&fa,NULL,a,environ)){ close(fd[0]);close(fd[1]); return NULL; }
	posix_spawn_file_actions_destroy(&fa);
	if(rd){ close(fd[1]); return fdopen(fd[0],"r"); } close(fd[0]); return fdopen(fd[1],"w"); }
