#!/usr/bin/env bash
set -euo pipefail

# Bridge VPS bootstrap helper (Ubuntu/Debian)
# Ensures 2 GB swap (if not already present) and /data/storage directory.

if ! swapon --show | grep -q '/swapfile\|/swap'; then
  echo "Creating 2G swapfile..."
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
else
  echo "Swap already active:"
  swapon --show
fi

mkdir -p /data/storage
chmod 755 /data/storage
echo "Storage directory ready at /data/storage"
