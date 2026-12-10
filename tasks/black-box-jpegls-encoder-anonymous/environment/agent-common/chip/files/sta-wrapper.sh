#!/bin/sh
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
export TCL_LIBRARY="$root/rootfs/usr/share/tcltk/tcl8.6"
exec "$root/rootfs/usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2" --inhibit-cache --library-path "$root/rootfs/usr/lib/x86_64-linux-gnu" "$root/install/bin/sta" "$@"
