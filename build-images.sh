#!/bin/bash

#
# Copyright (C) 2026 Genius Dynamics
# SPDX-License-Identifier: GPL-3.0-or-later
#

# The module image contains imageroot/ and the built Vue UI. Its
# org.nethserver.images label lists the three workload images:
# - open-seo-standalone (celld runtime, init, crawl gateway)
# - nginx (the only published port)
# - rustfs (S3-compatible storage for celld)

set -e

images=()
repobase="${REPOBASE:-ghcr.io/geniusdynamics}"
reponame="openseo"

# renovate: datasource=docker packageName=ghcr.io/every-app/open-seo-standalone
OPENSEO_VERSION=0.1.36
# renovate: datasource=docker packageName=docker.io/library/nginx
# Latest stable (even-numbered) nginx line; 1.31 is mainline.
NGINX_VERSION=1.30.9-alpine
# renovate: datasource=docker packageName=docker.io/rustfs/rustfs
RUSTFS_VERSION=1.1.0
# Multi-arch manifest list digest of the pinned tag.
RUSTFS_DIGEST=sha256:2b7ab5b97481d4670de29826b09999ec809ad94e1825cec39642023477742620
# Node.js 25+ no longer ships Corepack, install it from npm
# renovate: datasource=npm packageName=corepack
corepack_version=0.36.0

container=$(buildah from scratch)

if ! buildah containers --format "{{.ContainerName}}" | grep -q nodebuilder-openseo; then
    echo "Pulling NodeJS runtime..."
    buildah from --name nodebuilder-openseo -v "${PWD}:/usr/src:Z" docker.io/library/node:26.13.1-slim
    buildah run nodebuilder-openseo sh -c "npm install -g corepack@${corepack_version} && corepack enable"
fi

echo "Build static UI files with node..."
buildah run \
    --workingdir=/usr/src/ui \
    --env="NODE_OPTIONS=--openssl-legacy-provider" \
    nodebuilder-openseo \
    sh -c "yarn install && yarn build"

# Normalize executable bits and keep local bytecode out of the module image.
find imageroot -name "__pycache__" -type d -exec rm -rf {} +
find imageroot -name "*.pyc" -delete
find imageroot -type f -exec sed -i 's/\r$//' {} +
shopt -s nullglob
chmod +x imageroot/actions/*/[0-9]* imageroot/bin/* imageroot/update-module.d/*

# Add imageroot directory to the container image
buildah add "${container}" imageroot /imageroot
buildah add "${container}" ui/dist /ui

# rootfull=0: rootless module. tcp-ports-demand=1: the nginx port reached by
# Traefik. volumes: persistent app data, secrets and caches (see
# imageroot/etc/state-include.conf).
buildah config --entrypoint=/ \
    --label="org.nethserver.authorizations=traefik@node:routeadm" \
    --label="org.nethserver.tcp-ports-demand=1" \
    --label="org.nethserver.rootfull=0" \
    --label="org.nethserver.min-core=3.20.1" \
    --label="org.nethserver.volumes=openseo-storage openseo-runtime openseo-config openseo-web-config" \
    --label="org.nethserver.images=docker.io/rustfs/rustfs:${RUSTFS_VERSION}@${RUSTFS_DIGEST} docker.io/library/nginx:${NGINX_VERSION} ghcr.io/every-app/open-seo-standalone:${OPENSEO_VERSION}" \
    "${container}"

buildah commit "${container}" "${repobase}/${reponame}"
buildah rm "${container}"

images+=("${repobase}/${reponame}")

if [[ -n "${CI}" ]]; then
    printf "images=%s\n" "${images[*],,}" >> "${GITHUB_OUTPUT}"
else
    printf "Publish the images with:\n\n"
    for image in "${images[@],,}"; do
        printf "  buildah push %s docker://%s:%s\n" "${image}" "${image}" "${IMAGETAG:-latest}"
    done
    printf "\n"
fi
