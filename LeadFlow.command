#!/bin/bash
# =========================================================================
#  LeadFlow • 1-Click Launchpad (DEGITALDEVS v2.4.0 Elite)
#  Double-click to start LeadFlow server & auto-open browser
# =========================================================================

# Resolve project directory dynamically
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

# Clean macOS terminal title
echo -ne "\033]0;LeadFlow • DEGITALDEVS Outreach Engine\007"

# Execute native Apple Silicon ARM64 runner
exec arch -arm64 /bin/bash "$DIR/run.sh"
