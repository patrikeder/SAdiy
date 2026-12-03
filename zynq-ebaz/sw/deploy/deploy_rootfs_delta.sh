#!/bin/bash
# Bring a running EBAZ (or its SD card rootfs mounted on the PC) up to date with a new PetaLinux rootfs, WITHOUT reflashing.
#
#   deploy_rootfs_delta.sh <ebaz-ip> [user]                dry run over ssh: lists what the new image has and the board lacks
#   deploy_rootfs_delta.sh <ebaz-ip> [user] --apply        ... and installs it (asks for the sudo password of the board)
#   deploy_rootfs_delta.sh --root <dir>                    same for a rootfs partition mounted on this PC (dry run)
#   SUDO=sudo deploy_rootfs_delta.sh --root <dir> --apply  (root needed for the ownership; SUDO= when <dir> is yours, tests)
# Options: --with-modules  also compare /lib/modules (skipped by default: modules belong to the kernel in image.ub on the boot
#                          partition; update both together)
# Environment: ROOTFS=<rootfs.tar.gz>  default: the PetaLinux project's images/linux/rootfs.tar.gz (the image built last)
#              SSH_OPTS="..."          extra ssh/scp options
#
# What it does (nothing is deleted, nothing outside the system directories is touched):
#   * bin sbin lib usr (programs, libraries, shared data): files missing on the target are added, files that differ are replaced,
#     symlinks that differ are replaced;
#   * etc: only files that do not exist on the target are added (hostname, network, ssh keys, passwd and every other
#     config you changed stay as they are; new init scripts of new packages appear);
#   * home, root, var, opt, mnt, media, boot, dev, proc, sys, run, tmp are never touched (~/sadiy stays).
# Login user of the image is `petalinux` (root is locked); the rootfs may be mounted read-only: --apply remounts it read-write
# first (`sudo mount -o remount,rw /`) and leaves it so, like the README of the board says.
# The boot partition (BOOT.BIN, image.ub, boot.scr) is NOT part of this: copy those files by hand when they changed.
set -e
DEFAULT_ROOTFS=/media/patrik/Workspaces/HW/ZYNQLinux/ebaz4205_sadiy/images/linux/rootfs.tar.gz
ROOTFS=${ROOTFS:-$DEFAULT_ROOTFS}
SUDO=${SUDO-sudo}
SSH_OPTS=${SSH_OPTS:-}
APPLY=0; MODULES=0; IP=""; USER_=petalinux; ROOT_DIR=""
while [ $# -gt 0 ]; do
  case "$1" in
    --apply) APPLY=1 ;;
    --with-modules) MODULES=1 ;;
    --root) ROOT_DIR=${2:?--root needs a directory}; shift ;;
    -h|--help) sed -n 2,24p "$0"; exit 0 ;;
    -*) echo "unknown option $1" >&2; exit 2 ;;
    *) if [ -z "$IP" ]; then IP=$1; else USER_=$1; fi ;;
  esac
  shift
done
[ -n "$IP" ] || [ -n "$ROOT_DIR" ] || { sed -n 2,8p "$0" >&2; exit 2; }
[ -f "$ROOTFS" ] || { echo "rootfs archive not found: $ROOTFS (set ROOTFS=)" >&2; exit 1; }
[ -z "$ROOT_DIR" ] || [ -d "$ROOT_DIR/usr" ] || { echo "$ROOT_DIR does not look like a rootfs (no usr/)" >&2; exit 1; }

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
STAGE=$WORK/new
mkdir -p "$STAGE"
echo "rootfs archive: $ROOTFS ($(date -r "$ROOTFS" '+%Y-%m-%d %H:%M'), $(du -h "$ROOTFS" | cut -f1))"
echo "unpacking the new rootfs ..."
tar -xzpf "$ROOTFS" -C "$STAGE" --no-same-owner \
  --exclude=./dev --exclude=./proc --exclude=./sys --exclude=./run --exclude=./tmp --exclude=./var \
  --exclude=./home --exclude=./root --exclude=./mnt --exclude=./media --exclude=./opt --exclude=./boot 2>/dev/null || true

# ---- spec of the new image: F <sha256> <path>, L <target> <path> (system dirs), E <path> (etc: existence only)
cd "$STAGE"
dirs=""
for d in bin sbin lib lib64 usr etc; do [ -e "$d" ] && dirs="$dirs $d"; done
skip_mod="-path lib/modules -prune -o -path usr/lib/modules -prune -o"
[ "$MODULES" = 1 ] && skip_mod=""
# files this user cannot read (sudo is mode 4111): readable in the stage while hashing and packing; their real modes
# are applied again on the target after unpacking (modes.txt)
find . -type f ! -perm -u+r -printf '%m %p\n' > "$WORK/modes.txt"
find . -type f ! -perm -u+r -exec chmod u+r {} +
{
  # shellcheck disable=SC2086
  find $dirs -path 'etc' -prune -o $skip_mod -type f -print0 | xargs -0 -r sha256sum | awk '{h=$1; $1=""; sub(/^ /,""); printf "F\t%s\t%s\n", h, $0}'
  # shellcheck disable=SC2086
  find $dirs -path 'etc' -prune -o $skip_mod -type l -printf 'L\t%l\t%p\n'
  [ -d etc ] && find etc \( -type f -o -type l \) -printf 'E\t%p\n'
} | grep -vE '^(F|L)\t.*\t(usr/lib/opkg/|usr/share/doc/)' > "$WORK/spec.txt" || true
nf=$(grep -c '^F' "$WORK/spec.txt" || true); nl=$(grep -c '^L' "$WORK/spec.txt" || true); ne=$(grep -c '^E' "$WORK/spec.txt" || true)
echo "new image: $nf files, $nl symlinks in the system dirs, $ne entries in /etc (existence check)"

# ---- the check, run where the target root is (cwd = root of the target)
cat > "$WORK/check.sh" <<'CHECK'
#!/bin/bash
# stdin unused; $1 = target root, $2 = spec file; prints "A path" (missing) and "U path" (differs)
cd "$1" || exit 1
spec=$2
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
# regular files: one sha256sum run
awk -F'\t' '$1=="F"{printf "%s  %s\n", $2, $3}' "$spec" > "$tmp/sums"
# files this login user may not read (sudo, mode 4111) cannot be compared: left alone
sha256sum -c "$tmp/sums" 2> "$tmp/err" | grep -v ': OK$' | sed 's/: FAILED.*$//' > "$tmp/bad" || true
sed -n 's/^sha256sum: \(.*\): Permission denied$/\1/p' "$tmp/err" | sort > "$tmp/denied"
sort "$tmp/bad" | comm -23 - "$tmp/denied" > "$tmp/bad2"; mv "$tmp/bad2" "$tmp/bad"
while IFS= read -r p; do
  if [ -e "$p" ] || [ -L "$p" ]; then echo "U $p"; else echo "A $p"; fi
done < "$tmp/bad"
# symlinks: path<TAB>target of the target's tree against the spec
awk -F'\t' '$1=="L"{printf "%s\t%s\n", $3, $2}' "$spec" | sort > "$tmp/want"
dirs=""; for d in bin sbin lib lib64 usr; do [ -e "$d" ] && dirs="$dirs $d"; done
# shellcheck disable=SC2086
find $dirs -type l -printf '%p\t%l\n' 2>/dev/null | sort > "$tmp/have"
comm -13 "$tmp/have" "$tmp/want" | cut -f1 | while IFS= read -r p; do
  if [ -e "$p" ] || [ -L "$p" ]; then echo "U $p"; else echo "A $p"; fi
done
# etc: add only what does not exist
awk -F'\t' '$1=="E"{print $2}' "$spec" | while IFS= read -r p; do
  [ -e "$p" ] || [ -L "$p" ] || echo "A $p"
done
CHECK

if [ -n "$ROOT_DIR" ]; then
  echo "checking $ROOT_DIR ..."
  bash "$WORK/check.sh" "$ROOT_DIR" "$WORK/spec.txt" > "$WORK/delta.txt"
else
  S="ssh $SSH_OPTS $USER_@$IP"
  echo "checking $USER_@$IP (hashing the system dirs of the board takes a minute or two) ..."
  $S 'mkdir -p ~/.rootfs-delta' || exit 1
  scp -q $SSH_OPTS "$WORK/check.sh" "$WORK/spec.txt" "$USER_@$IP:.rootfs-delta/"
  $S 'bash ~/.rootfs-delta/check.sh / ~/.rootfs-delta/spec.txt' > "$WORK/delta.txt"
fi
sort -u -o "$WORK/delta.txt" "$WORK/delta.txt"
nA=$(grep -c '^A ' "$WORK/delta.txt" || true); nU=$(grep -c '^U ' "$WORK/delta.txt" || true)
echo
if [ "$nA$nU" = "00" ]; then echo "the target already has everything of this image: nothing to do."; exit 0; fi
echo "to add: $nA, to replace: $nU"
echo "--- programs and libraries (not shared docs):"
grep -E '^[AU] (usr/(bin|sbin)|bin|sbin)/' "$WORK/delta.txt" | head -60
echo "--- everything else (first 40 of $(grep -vcE '^[AU] (usr/(bin|sbin)|bin|sbin)/' "$WORK/delta.txt" || true)):"
grep -vE '^[AU] (usr/(bin|sbin)|bin|sbin)/' "$WORK/delta.txt" | head -40
cp "$WORK/delta.txt" "${TMPDIR:-/tmp}/rootfs_delta_list.txt"
echo "full list: ${TMPDIR:-/tmp}/rootfs_delta_list.txt"
if [ "$APPLY" != 1 ]; then echo; echo "dry run only. Install with the same command plus --apply."; exit 0; fi

# ---- apply: a tar of the listed paths, ownership root, unpacked on the target as root
cut -c3- "$WORK/delta.txt" > "$WORK/paths.txt"
tar -C "$STAGE" --owner=0 --group=0 --numeric-owner --no-recursion -cpf "$WORK/delta.tar" -T "$WORK/paths.txt"
# real modes of the files that were unreadable here, only for the paths that are installed
while read -r m f; do f=${f#./}; grep -qxF -- "$f" "$WORK/paths.txt" && echo "$m $f"; done < "$WORK/modes.txt" > "$WORK/modes.apply" || true
echo "delta archive: $(du -h "$WORK/delta.tar" | cut -f1), $(wc -l < "$WORK/paths.txt") paths"
if [ -n "$ROOT_DIR" ]; then
  $SUDO tar -C "$ROOT_DIR" -xpf "$WORK/delta.tar" --numeric-owner
  while read -r m f; do $SUDO chmod "$m" "$ROOT_DIR/$f"; done < "$WORK/modes.apply"
else
  scp -q $SSH_OPTS "$WORK/delta.tar" "$WORK/modes.apply" "$USER_@$IP:.rootfs-delta/"
  ssh -t $SSH_OPTS "$USER_@$IP" 'sudo sh -c "
    if grep -qE \" / .* ro[ ,]\" /proc/mounts; then echo remounting / read-write; mount -o remount,rw /; fi
    tar -C / -xpf $HOME/.rootfs-delta/delta.tar --numeric-owner &&
    while read m f; do chmod \$m /\$f; done < $HOME/.rootfs-delta/modes.apply;
    ldconfig 2>/dev/null; echo installed"'
fi
echo "done. Check on the board, for example:  strace -V; tcpdump --version; file /bin/ls"
