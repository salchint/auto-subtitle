#!/bin/bash
# Build dist/auto-subtitle_<version>_amd64.deb for Ubuntu 24.04 and later.
# Needs uv (https://docs.astral.sh/uv/), dpkg-deb and strip (package binutils).
# MAINTAINER="Name <e-mail>" and VERSION=... can be set in the environment;
# by default, the version is made up from setup.py and the git commit.
#
# The package brings its own Python, so that it doesn't depend on the version
# of the distribution. To update the bundled packages, run in this folder:
#   uv pip compile requirements.in --overrides overrides.txt --upgrade --generate-hashes \
#     --python-version 3.13 --python-platform x86_64-manylinux_2_34 -o requirements.txt
set -euo pipefail
umask 022
PYTHON=3.13.18
here=$(cd "$(dirname "$0")" && pwd)
repo=$(dirname "$here")
# The version from setup.py, plus time and commit, so that every build counts
# as newer than the one before, e.g. 1.0+git202612121940.171e3d0. The time is
# that of the commit (UTC), so that two commits of the same day sort correctly.
if [ -z "${VERSION:-}" ]; then
    commit=$(git -C "$repo" log -1 --format=%h)
    time=$(TZ=UTC git -C "$repo" log -1 --format=%cd --date=format-local:%Y%m%d%H%M)
    VERSION=$(sed -n 's/.*version="\(.*\)".*/\1/p' "$repo/setup.py")+git$time.$commit
    if [ -n "$(git -C "$repo" status --porcelain --untracked-files=no -- auto_subtitle packaging setup.py)" ]; then
        echo "Note: there are uncommitted changes; the package is marked as \"modified\"." >&2
        VERSION=$VERSION.modified
    fi
fi
version=$VERSION
maintainer=${MAINTAINER:-Auto Subtitle packagers <noreply@example.com>}

work=$(mktemp -d "${TMPDIR:-/tmp}/auto-subtitle.XXXXXX")
trap 'rm -rf "$work"' EXIT
root=$work/root
app=$root/usr/lib/auto-subtitle
mkdir -p "$root"/{DEBIAN,usr/bin,usr/lib,usr/share/{applications,icons/hicolor/scalable/apps,doc/auto-subtitle}}

# Python and the packages
uv python install --no-bin --install-dir "$work/python" "$PYTHON"
cp -r "$work"/python/cpython-"$PYTHON"-*/ "$app"
rm -f "$app"/lib/python3.13/EXTERNALLY-MANAGED
uv pip install --python "$app/bin/python3" --link-mode copy --no-deps --require-hashes --only-binary :all: \
    -r "$here/requirements.txt"
site=$app/lib/python3.13/site-packages
mkdir "$site/auto_subtitle"
cp -r "$repo"/auto_subtitle/*.py "$repo"/auto_subtitle/fonts "$site/auto_subtitle/"

# Leave out what is not needed; of Qt, keep only what a plain window uses
(
    cd "$app"
    rm -rf include share lib/pkgconfig lib/itcl* lib/tcl* lib/tk* lib/thread* lib/libtcl* lib/libtk* lib/libpython*
    find bin -mindepth 1 ! -name 'python3' ! -name 'python3.13' -delete
    cd lib/python3.13
    rm -rf idlelib tkinter turtledemo ensurepip lib2to3 test config-3.13-* lib-dynload/_tkinter* \
        site-packages/pip site-packages/pip-*
    cd site-packages/PySide6
    find . -mindepth 1 -maxdepth 1 ! -name '__init__.py' ! -name '_*.py' ! -name 'Qt' ! -name 'support' \
        ! -name 'libpyside6.abi3*' ! -name 'Qt[CGWD]*.abi3.so' -exec rm -rf {} +
    find . -maxdepth 1 -name 'Qt*.abi3.so' ! -name 'QtCore.*' ! -name 'QtGui.*' ! -name 'QtWidgets.*' \
        ! -name 'QtDBus.*' -delete
    cd Qt
    find . -mindepth 1 -maxdepth 1 ! -name lib ! -name plugins ! -name translations -exec rm -rf {} +
    find translations -type f ! -name 'qtbase_*' -delete
    find lib -type f,l -name 'libQt6*' | grep -vE \
        'libQt6(Core|Gui|Widgets|DBus|Svg|XcbQpa|OpenGL|WaylandClient|WlShellIntegration)\.so' | xargs rm -f
    cd plugins
    find . -mindepth 1 -maxdepth 1 | grep -vE \
        '/(platforms|platforminputcontexts|platformthemes|imageformats|iconengines|styles|xcbglintegrations|wayland-.*-client|wayland-decoration.*|wayland-shell.*)$' \
        | xargs rm -rf
    find platforms -type f ! -name 'libqxcb*' ! -name 'libqwayland*' ! -name 'libqoffscreen*' -delete
    find platforminputcontexts -name '*virtualkeyboard*' -delete
    find imageformats -name '*pdf*' -delete
)
find "$app" -name '__pycache__' -prune -exec rm -rf {} +
# The installed files belong to root, so Python can't store its bytecode later
"$app/bin/python3" -W ignore -m compileall -q --invalidation-mode unchecked-hash \
    -s "$root" "$app/lib/python3.13"

# Programs, menu entry, icon
for program in auto_subtitle:cli auto_subtitle_gui:gui; do
    sed "s/@MODULE@/${program#*:}/" "$here/launcher" > "$root/usr/bin/${program%:*}"
    chmod 755 "$root/usr/bin/${program%:*}"
done
cp "$here/auto-subtitle.desktop" "$root/usr/share/applications/"
cp "$here/auto-subtitle.svg" "$root/usr/share/icons/hicolor/scalable/apps/"
{
    cat "$repo/LICENSE"
    printf '\n\nThe font Patrick Hand (usr/lib/auto-subtitle/lib/python3.13/site-packages/auto_subtitle/fonts):\n\n'
    cat "$repo/auto_subtitle/fonts/PatrickHand-OFL.txt"
} > "$root/usr/share/doc/auto-subtitle/copyright"

cat > "$root/DEBIAN/control" <<END
Package: auto-subtitle
Version: $version
Architecture: amd64
Maintainer: $maintainer
Installed-Size: $(du -sk --apparent-size "$root/usr" | cut -f1)
Section: video
Priority: optional
Depends: $(grep -v '^#' "$here/depends.txt" | paste -sd, | sed 's/,/, /g')
Description: create subtitles for your videos automatically
 Recognises the speech in a video on your own computer and shows it as
 subtitles in the picture. A window leads through three steps: choose a video,
 check the text, pick a look. No graphics card is needed.
 .
 The speech recognition (up to 1.6 GB) is downloaded when it is first used.
END
gzip -9n > "$root/usr/share/doc/auto-subtitle/changelog.gz" <<END
auto-subtitle ($version) unstable; urgency=low

  * Built from commit $(git -C "$repo" rev-parse --short HEAD)$([ "${version%.modified}" != "$version" ] && echo " with uncommitted changes").

 -- $maintainer  $(date -R)
END
chmod -R u=rwX,go=rX "$root"
find "$app" -name '*.so*' -type f -exec chmod 644 {} +
strip --strip-unneeded "$app/bin/python3.13"
mkdir -p "$repo/dist"
dpkg-deb --root-owner-group -Zxz --build "$root" "$repo/dist/auto-subtitle_${version}_amd64.deb"
