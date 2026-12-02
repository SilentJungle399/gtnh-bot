
#!/usr/bin/env bash
set -Eeuo pipefail

# ============================================================
# Configuration
# ============================================================

SERVER_ROOT="/var/lib/docker/volumes/ghost-gtnhserver-wgwmua_gtnh-data/_data/"

# Relative to SERVER_ROOT
WORLD_DIR_REL="World"

# ============================================================
# Initialization
# ============================================================

die() {
    echo "[ERROR] $*" >&2
    exit 1
}

[[ -d "$SERVER_ROOT" ]] || die "Server root does not exist: $SERVER_ROOT"

SERVER_ROOT="$(realpath -e -- "$SERVER_ROOT")"

WORLD_DIR_REL="${WORLD_DIR_REL%/}"
WORLD_DIR="$SERVER_ROOT/$WORLD_DIR_REL"
BACKUP_DIR="$SERVER_ROOT/backups"

[[ -d "$BACKUP_DIR" ]] || die "Backup directory not found: $BACKUP_DIR"

# Ask for backup filename
echo
read -r -p "Enter backup ZIP filename (inside backups/): " BACKUP_NAME

[[ -n "$BACKUP_NAME" ]] || die "No backup filename provided"
[[ "$BACKUP_NAME" != */* && "$BACKUP_NAME" != "." && "$BACKUP_NAME" != ".." ]] ||
    die "Enter only the filename, not a path"

BACKUP_ZIP="$(realpath -e -- "$BACKUP_DIR/$BACKUP_NAME")"

[[ "$BACKUP_ZIP" == "$BACKUP_DIR/"* ]] ||
    die "Backup must be inside the backups directory"

[[ -f "$BACKUP_ZIP" ]] || die "Backup ZIP not found"
[[ -d "$WORLD_DIR" && ! -L "$WORLD_DIR" ]] ||
    die "World directory missing or is a symlink"

TIMESTAMP="$(date +'%Y%m%d-%H%M%S')"
ARCHIVED_WORLD="${WORLD_DIR}.pre-restore-${TIMESTAMP}"

[[ ! -e "$ARCHIVED_WORLD" ]] ||
    die "Archive destination already exists: $ARCHIVED_WORLD"

echo
echo "Server root:    $SERVER_ROOT"
echo "Backup:         $BACKUP_ZIP"
echo "World:          $WORLD_DIR"
echo "Current backup: $ARCHIVED_WORLD"

# ============================================================
# Validate archive
# ============================================================

echo
echo "[1/4] Validating backup archive..."

unzip -tq "$BACKUP_ZIP" >/dev/null ||
    die "ZIP integrity check failed"

mapfile -t ZIP_ENTRIES < <(unzip -Z1 "$BACKUP_ZIP")

HAS_WORLD=false
HAS_LEVEL_DAT=false

for entry in "${ZIP_ENTRIES[@]}"; do
    [[ "$entry" != /* ]] || die "Unsafe absolute ZIP entry: $entry"

    [[ ! "$entry" =~ ^[A-Za-z]:/ ]] ||
        die "Unsafe ZIP entry: $entry"

    case "/$entry/" in
        *"/../"*) die "Unsafe ZIP entry: $entry" ;;
    esac

    [[ "$entry" == "$WORLD_DIR_REL/"* ]] && HAS_WORLD=true
    [[ "$entry" == "$WORLD_DIR_REL/level.dat" ]] && HAS_LEVEL_DAT=true
done

[[ "$HAS_WORLD" == true ]] ||
    die "World directory not found in archive: $WORLD_DIR_REL"

[[ "$HAS_LEVEL_DAT" == true ]] ||
    die "World level.dat not found in archive"

# ============================================================
# Prepare staging directory
# ============================================================

STAGING_DIR=""
WORLD_RENAMED=0
RESTORE_COMPLETE=0

cleanup() {
    local status=$?
    trap - EXIT

    # Restore the previous world if installation failed.
    if (( WORLD_RENAMED == 1 && RESTORE_COMPLETE == 0 )) &&
       [[ -d "$ARCHIVED_WORLD" && ! -e "$WORLD_DIR" ]]; then
        echo "[WARN] Restore failed. Rolling back original world..."
        mv -- "$ARCHIVED_WORLD" "$WORLD_DIR" ||
            echo "[ERROR] Manual recovery required: $ARCHIVED_WORLD"
    fi

    if [[ -n "$STAGING_DIR" && -d "$STAGING_DIR" ]]; then
        rm -rf -- "$STAGING_DIR"
    fi

    exit "$status"
}

trap cleanup EXIT

STAGING_DIR="$(mktemp -d "$SERVER_ROOT/.restore-staging.XXXXXX")"

# ============================================================
# Extract backup
# ============================================================

echo
echo "[2/4] Extracting world from backup..."

# Extract only the world directory, ignoring other backup entries.
unzip -q "$BACKUP_ZIP" "$WORLD_DIR_REL/*" -d "$STAGING_DIR"

STAGED_WORLD="$STAGING_DIR/$WORLD_DIR_REL"

[[ -f "$STAGED_WORLD/level.dat" ]] ||
    die "Extracted world failed validation"

# Set ownership for the Minecraft server user
chown -R 1000:1000 "$STAGED_WORLD"

echo "[OK] Extracted world is valid"

# ============================================================
# Archive existing world
# ============================================================

echo
echo "[3/4] Archiving current world..."

read -r -p "Confirm Minecraft server is fully stopped [y/N]: " CONFIRM

[[ "${CONFIRM,,}" == "y" ]] ||
    die "Restore cancelled"

mv -- "$WORLD_DIR" "$ARCHIVED_WORLD"
WORLD_RENAMED=1

echo "[OK] Previous world moved to:"
echo "     $ARCHIVED_WORLD"

# ============================================================
# Install restored world
# ============================================================

echo
echo "[4/4] Installing restored world..."

mv -- "$STAGED_WORLD" "$WORLD_DIR"

RESTORE_COMPLETE=1

echo
echo "============================================================"
echo " Restore completed successfully"
echo "============================================================"
echo " Restored: $WORLD_DIR"
echo " Previous: $ARCHIVED_WORLD"
echo
echo " You can now start your GTNH server."

