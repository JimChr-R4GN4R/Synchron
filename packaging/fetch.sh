# Shared by the build scripts: download a file and check its SHA-256 (stop if it doesn't match).
# usage: fetch URL OUTPUT SHA256
fetch() {
  curl -sSfL --retry 3 -o "$2" "$1"
  local got
  got="$(python3 -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$2")"
  if [ "$got" != "$3" ]; then
    echo "Checksum mismatch for $1" >&2
    echo "  expected $3" >&2
    echo "  got      $got" >&2
    exit 1
  fi
}

# Stop if an FFmpeg program was built with --enable-nonfree: its license doesn't allow us to share it.
# usage: check_redistributable FILE...
check_redistributable() {
  local f
  for f in "$@"; do
    if LC_ALL=C grep -a -q "nonfree and unredistributable" "$f"; then
      echo "$f is a nonfree FFmpeg build: it may not be redistributed" >&2
      exit 1
    fi
  done
}
