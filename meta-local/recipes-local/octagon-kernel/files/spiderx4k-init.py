# SPDX-License-Identifier: GPL-2.0-only
"""Spider X /init may read the native slot selection but must not persist it."""
import gzip
import runpy


# A failed preview must never run the first available image with this kernel.
# Use the existing native STARTUP parser, then bind just the requested slot.
# SPC2812A (28.12.2026): also a place on a USB stick or card. The menus of this family of boards make two partitions for each, the
# kernel and the system (place 5 = sda1 and sda2 ... place 10 = sda11 and sda12), without a folder, with kernel= and root= on
# the command line; a folder linuxrootfsN on the stick, also with a kernel of the internal memory, is taken too. The name of the
# disk can be another one here than in the loader, so the same partition number is looked for on the other USB disks as well, but
# only our own image is ever started, and a disk that has something else is only read.
_SLOT = b"""
spx_requested()
{
    [ "$STARTUP_INVALID" = 0 ] || return 1
    case "$ROOTSUBDIR" in
        linuxrootfs[1-4]|rootfs[1-4]) ;;
        *) return 1 ;;
    esac
    SPX_SLOT=$(slot_from_subdir "$ROOTSUBDIR")
    [ "$RESOLVED_ROOT" = /dev/mmcblk0p16 ] || return 1
    case "$KERNEL_DEVICE" in
        ""|/dev/mmcblk0p$((11 + SPX_SLOT))) ;;
        *) return 1 ;;
    esac
}

# The image in this folder is ours, for this receiver, with the drivers that this kernel is made for.
spx_ours()
{
    for SPX_DIR in etc proc sys dev sbin usr usr/share usr/share/hds-spiderx4k; do
        [ -d "$1/$SPX_DIR" ] && [ ! -L "$1/$SPX_DIR" ] || return 1
    done
    SPX_MODEL="$1/etc/hdsatelit-model"
    SPX_TAG="$1/usr/share/hds-spiderx4k/components.json"
    [ -f "$SPX_MODEL" ] && [ ! -L "$SPX_MODEL" ] &&
    [ -f "$SPX_TAG" ] && [ ! -L "$SPX_TAG" ] &&
    grep -qx 'machinebuild=spiderx4k' "$SPX_MODEL" &&
    grep -q '"model": "spiderx4k"' "$SPX_TAG" &&
    grep -q '"kernel": "4.4.176"' "$SPX_TAG" &&
    grep -q '/hds_gx1133.ko"' "$SPX_TAG"
}

spx_selected()
{
    [ "$ACTIVE_DEVICE" = "$RESOLVED_ROOT" ] &&
    [ "$ACTIVE_ROOT" = "$ROOT_BIND" ] &&
    [ "$ACTIVE_SUBDIR" = "$ROOTSUBDIR" ] &&
    [ "$ACTIVE_SLOT" = "$SPX_SLOT" ] && spx_ours "$ACTIVE_ROOT"
}

# True when the loader started a place on a stick or card: its system is a partition of a USB disk.
spx_external()
{
    case "$ROOTSUBDIR" in
        ""|linuxrootfs[1-9]|linuxrootfs[1-9][0-9]|rootfs[1-9]|rootfs[1-9][0-9]) ;;
        *) return 1 ;;
    esac
    SPX_NR=
    case "$KERNEL_DEVICE $REQUESTED_ROOT" in
        "/dev/sd"[a-z][1-9]" UUID="*|"/dev/sd"[a-z][1-9][0-9]" UUID="*) ;;
        "/dev/sd"[a-z][1-9]" /dev/sd"*|"/dev/sd"[a-z][1-9][0-9]" /dev/sd"*|"/dev/mmcblk0p1"[2-5]" /dev/sd"*)
            case "$REQUESTED_ROOT" in
                /dev/sd[a-z][1-9]|/dev/sd[a-z][1-9][0-9]) SPX_NR=${REQUESTED_ROOT#/dev/sd?} ;;
                *) return 1 ;;
            esac
            ;;
        *) return 1 ;;
    esac
    [ "$REQUESTED_ROOT" != "$KERNEL_DEVICE" ]
}

# Only looks: the journal of a file system that may be somebody else's is not replayed. 0 = ours, 1 = not ours, 2 = not readable yet.
spx_probe()
{
    is_linux_filesystem "$1" || return 2
    mkdir -p "$ROOT_MOUNT"
    mount -n -t "$(filesystem_type "$1")" -o ro,noload "$1" "$ROOT_MOUNT" 2>/dev/null || return 2
    SPX_FOUND=1
    SPX_ROOT="$ROOT_MOUNT${ROOTSUBDIR:+/$ROOTSUBDIR}"
    if [ ! -L "$SPX_ROOT" ] && valid_root "$SPX_ROOT" && spx_ours "$SPX_ROOT"; then
        SPX_FOUND=0
    fi
    umount "$ROOT_MOUNT" || return 2
    return "$SPX_FOUND"
}

# The system of the started place, on the disk that has it now. A slow disk has 30 seconds. The other disks are asked when the
# named partition holds something else, or when it has not come in 10 seconds.
spx_find_external()
{
    log "Waiting up to 30 seconds for $REQUESTED_ROOT"
    SPX_TIME=0
    SPX_SEEN=" "
    while :; do
        SPX_STATUS=0
        SPX_NAMED=$(resolve_root_device "$REQUESTED_ROOT") || SPX_STATUS=$?
        if [ "$SPX_STATUS" = 2 ]; then
            log "Root UUID is not unique; refusing external boot"
            return 1
        fi
        SPX_LIST=$SPX_NAMED
        if [ -n "$SPX_NR" ] && { [ "$SPX_STATUS" = 0 ] || [ "$SPX_TIME" -ge 10 ]; }; then
            SPX_LIST="$SPX_LIST $(echo /dev/sd[a-z]"$SPX_NR")"
        fi
        for SPX_DEVICE in $SPX_LIST; do
            case "$SPX_SEEN" in *" $SPX_DEVICE "*) continue ;; esac
            [ -b "$SPX_DEVICE" ] && [ "$SPX_DEVICE" != "$KERNEL_DEVICE" ] || continue
            SPX_STATUS=0
            spx_probe "$SPX_DEVICE" || SPX_STATUS=$?
            case "$SPX_STATUS" in
                0)
                    RESOLVED_ROOT=$SPX_DEVICE
                    log "Resolved root $REQUESTED_ROOT to $RESOLVED_ROOT after $SPX_TIME seconds"
                    return 0
                    ;;
                1)
                    SPX_SEEN="$SPX_SEEN$SPX_DEVICE "
                    log "Not a Spider X image with the drivers of this kernel: $SPX_DEVICE"
                    ;;
            esac
        done
        [ "$SPX_TIME" -lt 30 ] || return 1
        mdev -s 2>/dev/null
        sleep 1
        SPX_TIME=$((SPX_TIME + 1))
    done
}

spx_boot()
{
    touch /dev/.newMB-uuid
    prepare_and_switch_root
}

spx_stop()
{
    log "Spider X: no matching HD Satelit slot in the memory or on the stick. Use the receiver's boot menu to return to the previous image."
    while :; do sleep 60; done
}

"""

_SELECT = b"""
    if [ "$STARTUP_INVALID" = 0 ] && spx_external; then
        SPX_DIRECT=0
        [ -n "$ROOTSUBDIR" ] || SPX_DIRECT=1
        if spx_find_external && mount_root_device "$RESOLVED_ROOT" "$ROOTSUBDIR" "$SPX_DIRECT" &&
           [ "$ACTIVE_DEVICE" = "$RESOLVED_ROOT" ] && [ "$ACTIVE_SUBDIR" = "$ROOTSUBDIR" ] && spx_ours "$ACTIVE_ROOT"; then
            log "Selected Spider X place on $ACTIVE_DEVICE${ACTIVE_SUBDIR:+/$ACTIVE_SUBDIR}, kernel $KERNEL_DEVICE"
            spx_boot
        fi
        spx_stop
    fi
    if [ "$STARTUP_INVALID" = 0 ] && wait_for_root && spx_requested &&
       mount_root_device "$RESOLVED_ROOT" "$ROOTSUBDIR" 0; then
        ACTIVE_SLOT=$(slot_from_subdir "$ACTIVE_SUBDIR")
        if spx_selected; then
            log "Selected native Spider X slot $ACTIVE_SLOT"
            spx_boot
        fi
    fi
    spx_stop
"""


def readonly(init):
    first = init.index(b"\nrender_startup()\n")
    last = init.index(b"\nmark_new_multiboot()\n", first)
    call = b'        if [ -n "$ACTIVE_SLOT" ]; then\n            persist_selected_slot "$ACTIVE_SLOT"\n        fi\n'
    if init.count(call) != 1 or b"\npersist_selected_slot()\n" not in init[first:last]:
        raise ValueError("unexpected initramfs slot logic")
    result = (init[:first] + init[last:]).replace(call, b"")
    # Do not search other disks or fall back to slot 1, even after an invalid
    # request. In particular never touch .newMB in someone else's filesystem.
    start = result.index(b"\nfind_renumbered_root()\n")
    keep = result.index(b"\nslot_from_subdir()\n", start)
    end = result.index(b"\nslot_from_partition()\n", keep)
    resume = result.index(b"\nprepare_and_switch_root()\n", end)
    result = result[:start] + result[keep:end] + _SLOT + result[resume:]
    start = result.index(b'\n    ROOT_SELECTED="0"\n', result.index(b"\nmain()\n"))
    end = result.index(b"\n}", start)
    result = result[:start] + _SELECT + result[end:]
    guard = b'    if [ -n "$MR_SUBDIR" ] && valid_root "$ROOT_MOUNT/$MR_SUBDIR"; then'
    if result.count(guard) != 1:
        raise ValueError("unexpected shared-directory logic")
    result = result.replace(guard, guard.replace(b'&& valid_root', b'&& [ ! -L "$ROOT_MOUNT/$MR_SUBDIR" ] && valid_root'))
    result = result.replace(b'    if [ -z "$REQUESTED_ROOT" ]; then\n        REQUESTED_ROOT="$INTERNAL_SLOT1"\n    fi', b'    [ -n "$REQUESTED_ROOT" ] || spx_stop')
    result = result.replace(b"falling back to slot 1", b"no automatic fallback")
    if any(w in result for w in (b"select_internal_fallback", b"find_renumbered_root", b"$ACTIVE_ROOT/.newMB", b'REQUESTED_ROOT="$INTERNAL_SLOT1"')):
        raise ValueError("implicit selection or foreign root write")
    result = result.replace(b" and persists the selected STARTUP", b" and leaves STARTUP unchanged")
    if b"persist_selected_slot" in result or b"render_startup" in result or b".STARTUP.init.new" in result:
        raise ValueError("unexpected STARTUP writer")
    return result


def adapt(base):
    tools = runpy.run_path(str(base / "reface_initramfs.py"))
    path = base / "initramfs-subdirboot.cpio.gz"
    data = gzip.decompress(path.read_bytes())
    init = readonly(tools["init_din"](data)[3])
    output = tools["cu_init"](data, init)
    if tools["init_din"](output)[3] != init:
        raise ValueError("initramfs replacement failed")
    # Replace the unpacked file, never write through a link into the source layer.
    tmp = path.with_suffix(".spx")
    tmp.write_bytes(tools["impacheteaza"](output))
    tmp.replace(path)
