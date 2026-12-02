#!/bin/sh
#
# scripts/app-version.sh
#
# Print the version of the checked-out commit, for the footer:
#
#   v1.4.0/31fc1c7      the commit is tagged v1.4.0
#   v1.4.0+2/31fc1c7    two commits after the latest v*.*.* tag
#   31fc1c7             no v*.*.* tag is reachable
#
# The tag is the latest one matching v*.*.* that is reachable from HEAD, and
# the commit is the first 7 characters of HEAD's hash. Run it inside a Git
# checkout that has its tags (the deploy workflows check out with
# fetch-depth: 0). Used by the deploy workflows, which pass the result to
# Cloud Run as APP_VERSION, so the same image can be promoted from staging to
# production without being rebuilt.

set -eu

commit=$(git rev-parse HEAD | cut -c1-7)

# With --long, git always prints <tag>-<commits since tag>-g<hash>, even on the
# tag itself. It fails if no matching tag is reachable.
if described=$(git describe --tags --long --match 'v*.*.*' 2>/dev/null); then
    without_hash=${described%-g*}
    tag=${without_hash%-*}
    ahead=${without_hash##*-}
    if [ "$ahead" = "0" ]; then
        printf '%s/%s\n' "$tag" "$commit"
    else
        printf '%s+%s/%s\n' "$tag" "$ahead" "$commit"
    fi
else
    printf '%s\n' "$commit"
fi
