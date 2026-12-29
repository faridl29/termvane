#!/usr/bin/env sh
set -eu

REPO="${TERMVANE_REPO:-faridl29/Termvane}"
BIN_DIR="${TERMVANE_BIN_DIR:-${HOME}/.local/bin}"
APP_DIR="${TERMVANE_APP_DIR:-${HOME}/.local/share/termvane-app}"
VERSION="${TERMVANE_VERSION:-}"
METHOD="${TERMVANE_METHOD:-auto}"
UNINSTALL="${TERMVANE_UNINSTALL:-0}"
SOURCE_DIR="${TERMVANE_SOURCE_DIR:-}"

TMP_DIR=""

cleanup() {
  if [ -n "${TMP_DIR}" ] && [ -d "${TMP_DIR}" ]; then
    rm -rf "${TMP_DIR}"
  fi
}

trap cleanup EXIT HUP INT TERM

usage() {
  cat <<'EOF'
Termvane installer (macOS & Linux)

Usage:
  sh install.sh [options]

Options:
  --version <tag>        Install a specific release tag (e.g. v1.0.0)
  --method <mode>        Install mode: auto (default), binary, or source
  --bin-dir <dir>        Directory for the `termvane` command (default: ~/.local/bin)
  --uninstall            Remove Termvane binary and app files (keeps your SQLite database)
  -h, --help             Show this help text

Environment variables:
  TERMVANE_VERSION, TERMVANE_METHOD, TERMVANE_BIN_DIR,
  TERMVANE_APP_DIR, TERMVANE_UNINSTALL=1, TERMVANE_SOURCE_DIR
EOF
}

die() {
  printf 'Error: %s\n' "$1" >&2
  exit 1
}

info() {
  printf '%s\n' "$1"
}

default_db_location() {
  if [ -n "${TERMVANE_DB:-}" ]; then
    printf '%s\n' "${TERMVANE_DB}"
    return
  fi
  os_name="$(uname -s 2>/dev/null || printf 'unknown')"
  if [ "${os_name}" = "Darwin" ]; then
    printf '%s/Library/Application Support/Termvane/termvane.db\n' "${HOME}"
  else
    data_home="${XDG_DATA_HOME:-${HOME}/.local/share}"
    printf '%s/termvane/termvane.db\n' "${data_home}"
  fi
}

download_file() {
  url="$1"
  dest="$2"
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL "${url}" -o "${dest}"
  elif command -v wget >/dev/null 2>&1; then
    wget -qO "${dest}" "${url}"
  else
    die "Neither curl nor wget is installed. Please install one and retry."
  fi
}

detect_target() {
  raw_os="$(uname -s 2>/dev/null || printf 'unknown')"
  raw_arch="$(uname -m 2>/dev/null || printf 'unknown')"

  case "${raw_os}" in
    Darwin) os="darwin" ;;
    Linux) os="linux" ;;
    *) os="" ;;
  esac

  case "${raw_arch}" in
    arm64|aarch64) arch="arm64" ;;
    x86_64|amd64) arch="x86_64" ;;
    *) arch="" ;;
  esac

  if [ -n "${os}" ] && [ -n "${arch}" ]; then
    TARGET="${os}-${arch}"
  else
    TARGET=""
  fi
}

is_supported_binary_target() {
  case "$1" in
    darwin-arm64|darwin-x86_64|linux-x86_64) return 0 ;;
    *) return 1 ;;
  esac
}

find_python() {
  for candidate in python3 python; do
    if command -v "${candidate}" >/dev/null 2>&1; then
      if "${candidate}" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
        command -v "${candidate}"
        return 0
      fi
    fi
  done
  return 1
}

compute_sha256() {
  file="$1"
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "${file}" | awk '{print $1}'
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "${file}" | awk '{print $1}'
  else
    return 1
  fi
}

verify_checksum() {
  archive_path="$1"
  asset_name="$2"
  checksums_path="$3"

  expected="$(awk -v name="${asset_name}" '
    {
      file = $2
      sub(/^\*/, "", file)
      if (file == name) {
        print tolower($1)
        exit
      }
    }
  ' "${checksums_path}")"

  if [ -z "${expected}" ]; then
    info "Warning: ${asset_name} not found in checksums.txt; skipping checksum verification."
    return 0
  fi

  actual="$(compute_sha256 "${archive_path}" | tr '[:upper:]' '[:lower:]')" || {
    info "Warning: neither sha256sum nor shasum found; skipping checksum verification."
    return 0
  }

  if [ "${actual}" != "${expected}" ]; then
    die "SHA256 checksum mismatch for ${asset_name} (expected ${expected}, got ${actual})."
  fi
  info "Checksum verified (${asset_name})."
}

try_install_binary() {
  detect_target
  if [ -z "${TARGET}" ] || ! is_supported_binary_target "${TARGET}"; then
    return 1
  fi

  asset="termvane-${TARGET}.tar.gz"
  if [ -n "${VERSION}" ]; then
    base_url="https://github.com/${REPO}/releases/download/${VERSION}"
  else
    base_url="https://github.com/${REPO}/releases/latest/download"
  fi

  archive_path="${TMP_DIR}/${asset}"
  checksums_path="${TMP_DIR}/checksums.txt"

  info "Checking for prebuilt binary (${TARGET})..."
  if ! download_file "${base_url}/${asset}" "${archive_path}" 2>/dev/null; then
    return 1
  fi

  if download_file "${base_url}/checksums.txt" "${checksums_path}" 2>/dev/null; then
    verify_checksum "${archive_path}" "${asset}" "${checksums_path}"
  else
    info "Warning: checksums.txt unavailable for this release; skipping checksum verification."
  fi

  extract_dir="${TMP_DIR}/binary-extract"
  mkdir -p "${extract_dir}"
  tar -xzf "${archive_path}" -C "${extract_dir}" || die "Failed to extract ${asset}."

  bin_src="${extract_dir}/termvane"
  if [ ! -f "${bin_src}" ]; then
    die "Archive ${asset} did not contain a 'termvane' binary."
  fi

  mkdir -p "${BIN_DIR}"
  cp "${bin_src}" "${BIN_DIR}/termvane"
  chmod 755 "${BIN_DIR}/termvane"
  if [ -d "${APP_DIR}" ]; then
    rm -rf "${APP_DIR}"
  fi
  info "Installed standalone binary to ${BIN_DIR}/termvane"
  if [ "$(uname -s 2>/dev/null || printf '')" = "Darwin" ]; then
    info "Note: On first launch, macOS Gatekeeper may ask to allow this unsigned binary (System Settings -> Privacy & Security)."
  fi
  return 0
}

install_from_source_dir() {
  src_root="$1"
  python_bin="$(find_python)" || die "Python 3.10+ is required for source installation."

  [ -f "${src_root}/app.py" ] || die "Source directory ${src_root} is missing app.py."
  [ -d "${src_root}/termvane" ] || die "Source directory ${src_root} is missing termvane/."

  stage_dir="${TMP_DIR}/app-stage"
  mkdir -p "${stage_dir}"
  cp "${src_root}/app.py" "${stage_dir}/app.py"
  cp -R "${src_root}/termvane" "${stage_dir}/termvane"
  if [ -f "${src_root}/README.md" ]; then
    cp "${src_root}/README.md" "${stage_dir}/README.md"
  fi
  if [ -f "${src_root}/LICENSE" ]; then
    cp "${src_root}/LICENSE" "${stage_dir}/LICENSE"
  fi
  find "${stage_dir}" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
  find "${stage_dir}" -type f -name "*.pyc" -delete 2>/dev/null || true

  parent_app_dir="$(dirname "${APP_DIR}")"
  mkdir -p "${parent_app_dir}"
  rm -rf "${APP_DIR}"
  mv "${stage_dir}" "${APP_DIR}"

  mkdir -p "${BIN_DIR}"
  escaped_python="$(printf '%s' "${python_bin}" | sed "s/'/'\\\\''/g")"
  escaped_app="$(printf '%s' "${APP_DIR}/app.py" | sed "s/'/'\\\\''/g")"
  cat > "${BIN_DIR}/termvane" <<EOF
#!/usr/bin/env sh
exec '${escaped_python}' '${escaped_app}' "\$@"
EOF
  chmod 755 "${BIN_DIR}/termvane"
  info "Installed Termvane (pure Python source) to ${APP_DIR}"
  info "Installed command wrapper to ${BIN_DIR}/termvane"
}

install_source_from_github() {
  if [ -n "${VERSION}" ]; then
    tar_url="https://github.com/${REPO}/archive/refs/tags/${VERSION}.tar.gz"
  else
    tar_url="https://github.com/${REPO}/archive/refs/heads/main.tar.gz"
  fi

  src_archive="${TMP_DIR}/termvane-src.tar.gz"
  src_extract="${TMP_DIR}/src-extract"
  mkdir -p "${src_extract}"

  info "Downloading Termvane source from ${tar_url}..."
  download_file "${tar_url}" "${src_archive}" || die "Failed to download Termvane source archive."
  tar -xzf "${src_archive}" -C "${src_extract}" || die "Failed to extract Termvane source archive."

  src_root=""
  for dir in "${src_extract}"/*; do
    if [ -d "${dir}" ] && [ -f "${dir}/app.py" ] && [ -d "${dir}/termvane" ]; then
      src_root="${dir}"
      break
    fi
  done
  [ -n "${src_root}" ] || die "Could not find app.py and termvane/ inside downloaded archive."

  install_from_source_dir "${src_root}"
}

do_uninstall() {
  removed=0
  if [ -e "${BIN_DIR}/termvane" ] || [ -L "${BIN_DIR}/termvane" ]; then
    rm -f "${BIN_DIR}/termvane"
    info "Removed ${BIN_DIR}/termvane"
    removed=1
  fi
  if [ -d "${APP_DIR}" ]; then
    rm -rf "${APP_DIR}"
    info "Removed ${APP_DIR}"
    removed=1
  fi
  if [ "${removed}" -eq 0 ]; then
    info "No Termvane installation found at ${BIN_DIR}/termvane or ${APP_DIR}."
  fi
  info "Your local database was preserved at: $(default_db_location)"
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --uninstall)
      UNINSTALL=1
      shift
      ;;
    --version)
      [ "$#" -ge 2 ] || die "--version requires a value (e.g. v1.0.0)."
      VERSION="$2"
      shift 2
      ;;
    --method)
      [ "$#" -ge 2 ] || die "--method requires one of: auto, binary, source."
      METHOD="$2"
      shift 2
      ;;
    --bin-dir)
      [ "$#" -ge 2 ] || die "--bin-dir requires a directory path."
      BIN_DIR="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      die "Unknown option: $1 (run with --help for usage)"
      ;;
  esac
done

case "${METHOD}" in
  auto|binary|source) ;;
  *) die "Invalid --method '${METHOD}'. Expected auto, binary, or source." ;;
esac

if [ "${UNINSTALL}" = "1" ]; then
  do_uninstall
  exit 0
fi

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/termvane-install.XXXXXX")"

if [ -n "${SOURCE_DIR}" ]; then
  install_from_source_dir "${SOURCE_DIR}"
elif [ "${METHOD}" = "source" ]; then
  install_source_from_github
elif [ "${METHOD}" = "binary" ]; then
  try_install_binary || die "No prebuilt release binary found for this platform/version."
else
  if ! try_install_binary; then
    info "No prebuilt release binary found yet; falling back to zero-dependency Python source install..."
    install_source_from_github
  fi
fi

"${BIN_DIR}/termvane" --version || die "Installation verification failed."

case ":${PATH}:" in
  *:"${BIN_DIR}":*) ;;
  *)
    info ""
    info "Add ${BIN_DIR} to your PATH to run 'termvane' from anywhere:"
    info "  export PATH=\"${BIN_DIR}:\$PATH\""
    info "(Add that line to ~/.zshrc or ~/.bashrc and restart your shell.)"
    ;;
esac

info ""
info "Done! Run 'termvane' to launch at http://127.0.0.1:8000/"
