#!/bin/bash
set -e

script_dir="$(cd "$(dirname "$0")" && pwd)"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(cygpath -w "$script_dir/scripts/restart-8000.ps1")"
