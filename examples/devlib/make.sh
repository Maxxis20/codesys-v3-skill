#!/usr/bin/env bash
# make.sh : everything from nothing: library, project, pages, download. About 3 minutes
cd "$(dirname "$0")" && ./build.sh lib && ./build.sh new && ./build.sh load
