#!/bin/sh
# Once: makes the key the catalog is signed with, gives the secret half to GitHub Actions
# (the MINISIGN_SECRET_KEY secret of this repository) and prints the public half, for
# deploy/titos-extras.pub in titoetoet/titos.
#
#   tools/setup-signing.sh
#
# Needs minisign and gh (logged in). The secret key is also kept in ~/.config/titos/, off
# the repository: losing it only means making a new one (and a Titos with the new public key).
set -eu
dir="$HOME/.config/titos"
key="$dir/titos-extras.key"
pub="$dir/titos-extras.pub"
mkdir -p "$dir"
if [ -e "$key" ]; then
    echo "$key exists: using it."
else
    # No password: GitHub Actions signs without anyone typing one.
    minisign -G -W -s "$key" -p "$pub"
fi
gh secret set MINISIGN_SECRET_KEY --repo titoetoet/titos-extras < "$key"
echo
echo "Secret set. Put these two lines in titos/deploy/titos-extras.pub, then build Titos:"
echo
cat "$pub"
