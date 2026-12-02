/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only */
#ifndef HDS_FBC_LEASE_H
#define HDS_FBC_LEASE_H
namespace hdsfbclease {
template<class Node, class Access> bool attach(Node *child, Node *root, Access &a)
{
    if (!child || !root || child == root || a.prev(child) || a.next(child)) return false;
    Node *tail = root;
    for (int n = 0; a.next(tail); ++n) {
        if (n >= 31 || a.next(tail) == child || a.next(tail) == root) return false;
        tail = a.next(tail);
    }
    a.next(tail, child); a.prev(child, tail); a.root(child, a.slot(root));
    return true;
}
template<class Node, class Access> void detach(Node *child, Access &a)
{
    Node *prev = a.prev(child), *next = a.next(child);
    if (prev && a.next(prev) == child) a.next(prev, next);
    if (next && a.prev(next) == child) a.prev(next, prev);
    a.prev(child, 0); a.next(child, 0); a.root(child, -1);
}
struct Route { int connect, link; bool saved; Route(): connect(-1), link(-1), saved(false) {} };
template<class IO> bool restore(IO &io, int id, Route &old)
{
    if (!old.saved) return true;
    bool ok = io.write(id, 1, old.link);
    ok = io.write(id, 0, old.connect) && ok;
    int connect = -1, link = -1;
    ok = io.read(id, 0, connect) && io.read(id, 1, link) && ok
        && connect == old.connect && link == old.link;
    if (ok) old.saved = false;
    return ok;
}
template<class IO> bool route(IO &io, int id, int target, Route &old)
{
    if (target < 0 || target >= 8 || !io.read(id, 0, old.connect) || !io.read(id, 1, old.link)
        || old.connect < 0 || old.connect >= 8 || (old.link != 0 && old.link != 1)) return false;
    old.saved = true;
    int connect = -1, link = -1;
    bool ok = io.write(id, 0, target) && io.write(id, 1, 1)
        && io.read(id, 0, connect) && io.read(id, 1, link) && connect == target && link == 1;
    if (!ok) restore(io, id, old);
    return ok;
}
}
#endif
