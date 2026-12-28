# SPDX-License-Identifier: GPL-2.0-only
# Read by start.sh only in a trial package (package.py --trial), never in one for people: files of /tmp/hds-e2-proba/root/ (RAM) are used instead of those of the package,
# so a change can be seen without installing 200 MB again.
V=/tmp/hds-e2-proba
over() {
    rest=$1; cur=
    while :; do
        case $rest in */*) ;; *) break;; esac
        d=${rest%%/*}; rest=${rest#*/}; cur=${cur:+$cur/}$d
        if [ -L "$cur" ]; then t=$(readlink "$cur"); rm "$cur"; mkdir "$cur"; ln -s "$t"/* "$cur/"; fi
        [ -d "$cur" ] || mkdir "$cur"
    done
    rm -f "$cur/$rest" "$cur/${rest}c"
    ln -s "$V/root/$1" "$cur/$rest"
}
if [ -d "$V/root" ]; then for f in $(cd "$V/root" && find . -type f | cut -c3-); do over "$f"; done; fi
if [ -f "$V/env" ]; then . "$V/env"; fi
