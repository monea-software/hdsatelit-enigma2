/* HD Satelit Windows (WIN1112C): partile de socket ale portului dvbfals. Scris de noi. */
#ifndef HDSDVB_SOCK_H
#define HDSDVB_SOCK_H
#include <winsock2.h>
#include <ws2tcpip.h>
#include <io.h>
#include <direct.h>
#include "legatura.h"
#include "decodor.h"
#define HDS_VFD_BASE 262144          /* fd-urile virtuale date aplicatiei: sub acest numar sunt CRT/socket */
#define SOCK_SEQPACKET SOCK_DGRAM    /* sectiuni: un datagram pe loopback = un read */
#ifndef O_ACCMODE
#define O_ACCMODE (_O_RDONLY | _O_WRONLY | _O_RDWR)
#endif
#ifdef MSG_DONTWAIT
#undef MSG_DONTWAIT
#endif
#define MSG_DONTWAIT 0x10000000
#define MSG_OOB_HDS 0x20000000
int hds_pereche_socket(int datagrame, SOCKET s[2]);
/* pe Windows conductele CRT nu au O_NONBLOCK: citire care nu blocheaza (-1/EAGAIN cand nu e nimic) */
int hds_pipe_citeste_nb(int fd, void *b, int n);
int hds_recv(SOCKET s, void *b, int n, int fl);
int hds_send(SOCKET s, const void *b, int n, int fl);
#define recv(s, b, n, f) hds_recv((SOCKET)(s), (b), (int)(n), (f))
#define send(s, b, n, f) hds_send((SOCKET)(s), (b), (int)(n), (f))
#endif
