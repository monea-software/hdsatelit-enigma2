#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Give the files of the slots back to their owners after Android had the card.

The volume daemon of the Android 7 and 8 of these boxes mounts every partition it can read, whatever its type in the
partition table, and on ext4 runs "chown -R media_rw:media_rw" (1023). Then sshd refuses the keys, su lost its setuid
bit (chown clears it) and nothing under /etc belongs to root. New cards carry a file system Android 7 to 9 cannot mount
(amlx3sd-images, large_dir and the label ROOTFS); this is for a card that was hit all the same.

usage: amlx3sd-owner.py DATA_MOUNT
"""
import os
import stat
import sys

ANDROID = 1023  # AID_MEDIA_RW
SLOTS = ("linuxrootfs1", "linuxrootfs2", "linuxrootfs3", "linuxrootfs4")
# "mode uid gid path" of every file that is not root:root or is setuid/setgid, written when the image is made
OWNERS = "usr/lib/amlx3sd/owners"
# a slot without that list (another image): its setuid programs by name
SETUID = ("bin/busybox.suid", "bin/su", "bin/su.shadow", "bin/su.util-linux", "usr/bin/sudo", "usr/bin/passwd",
	"usr/bin/passwd.shadow", "usr/sbin/unix_chkpwd")


def ofAndroid(info):
	return ANDROID in (info.st_uid, info.st_gid)


def taken(data):
	"""True when the top folders of the partition or of a slot belong to Android."""
	for folder in (data, *(os.path.join(data, slot) for slot in SLOTS)):
		try:
			if ofAndroid(os.lstat(folder)):
				return True
			with os.scandir(folder) as entries:
				if any(ofAndroid(entry.stat(follow_symlinks=False)) for entry in entries if entry.name != "Android"):
					return True
		except OSError:
			continue
	return False


def owners(slot):
	try:
		with open(os.path.join(slot, OWNERS), encoding="utf-8", errors="surrogateescape") as source:
			lines = source.read().splitlines()
	except OSError:
		return [(0o4755, 0, 0, name) for name in SETUID]
	result = []
	for line in lines:
		mode, uid, gid, name = line.split(" ", 3)
		if name.startswith("/") or ".." in name.split("/"):
			continue
		result.append((int(mode, 8), int(uid), int(gid), name))
	return result


def give(path):
	"""root:root for one file of Android; 1 when it was changed"""
	info = os.lstat(path)
	if not ofAndroid(info):
		return 0
	os.lchown(path, 0 if info.st_uid == ANDROID else info.st_uid, 0 if info.st_gid == ANDROID else info.st_gid)
	return 1


def repair(data):
	changed = failed = 0
	for folder, folders, files in os.walk(data):
		for name in ("", *folders, *files):
			if not name and folder != data:
				continue  # counted with its parent
			try:
				changed += give(os.path.join(folder, name) if name else folder)
			except OSError as error:
				failed += 1
				print(f"amlx3sd-owner: {error}")
	for slot in (os.path.join(data, name) for name in SLOTS):
		if not os.path.isdir(os.path.join(slot, "etc")):
			continue
		for mode, uid, gid, name in owners(slot):
			path = os.path.join(slot, name)
			try:
				info = os.lstat(path)
				if stat.S_ISLNK(info.st_mode):
					if not os.path.exists(os.path.join(slot, OWNERS)):
						continue
					os.lchown(path, uid, gid)
					continue
				os.chown(path, uid, gid)
				os.chmod(path, mode)  # after chown, which clears setuid
			except FileNotFoundError:
				continue
			except OSError as error:
				failed += 1
				print(f"amlx3sd-owner: {error}")
	os.sync()
	return changed, failed


def main():
	data = sys.argv[1]
	if not taken(data):
		return 0
	print("amlx3sd-owner: Android changed the owner of the files on the card, giving them back", flush=True)
	changed, failed = repair(data)
	print(f"amlx3sd-owner: {changed} files, {failed} errors", flush=True)
	return 1 if failed else 0


if __name__ == "__main__":
	sys.exit(main())
