#!/bin/bash
# From doc:offsite-rotation (resource-manager, #276/13); sourced by backup.sh.
# prune_offsite: rotate the offsite copies by the BOX'S OWN file list (#276/13). Source it from backup.sh.
# Never mirror ~/backups offsite with `rsync --delete*`: on a rebuilt host that folder starts (nearly) empty, so the
# mirror deletes the whole offsite history just when it is needed. Upload WITHOUT --delete, then call this.
#
#   BOX=(ssh -n -p 23 -i "$HOME/.ssh/id_ed25519" -o BatchMode=yes "$BACKUP_SB_USER@$BACKUP_SB_HOST")
#   if rsync -a -e "ssh -p 23 -i $HOME/.ssh/id_ed25519 -o BatchMode=yes" "$BK/" "$BACKUP_SB_USER@$BACKUP_SB_HOST:myproj/"; then
#     prune_offsite myproj "$stamp" 14 myproj .dump && prune_offsite myproj "$stamp" 14 secrets .tar.gz.age || fail "offsite prune"
#
# prune_offsite DIR STAMP KEEP PREFIX SUFFIX: keeps the newest KEEP files DIR/PREFIX-<stamp>SUFFIX on the box and removes
# older ones with their .sha256/.counts. File names must sort by date. Removes nothing if the box can't be listed or if
# today's file (STAMP) isn't there. Only names that match PREFIX-<digits, T, Z, ->SUFFIX are ever touched.
prune_offsite() {
  local dir=$1 stamp=$2 keep=$3 pre=$4 suf=$5 list kind x y
  [[ "$keep" =~ ^[1-9][0-9]*$ ]] || { echo "prune_offsite: bad KEEP '$keep'" >&2; return 1; }
  list=$("${BOX[@]}" "ls $dir/") || { echo "prune_offsite: can't list $dir/ on the box, nothing removed" >&2; return 1; }
  kind=$(grep -E "^$pre-[0-9TZ-]+${suf//./\\.}\$" <<<"$list" | sort)
  grep -qxF -- "$pre-$stamp$suf" <<<"$kind" || { echo "prune_offsite: $pre-$stamp$suf not on the box, nothing removed" >&2; return 1; }
  for x in $(head -n -"$keep" <<<"$kind"); do
    for y in "$x" "$x.sha256" "$x.counts"; do
      grep -qxF -- "$y" <<<"$list" || continue
      "${BOX[@]}" "rm $dir/$y" || return 1
    done
  done
}
